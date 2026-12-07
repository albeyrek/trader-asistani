"""Zamanlanmış GitHub işlerinde mükerrer çalıştırma denetimi.

İşleri normalde Cloudflare Worker dakikasında başlatır (worker/src/dispatch.ts, "slot" girdisiyle). GitHub'ın kendi
zamanlayıcısı saatlerce gecikebildiği için (Kasım-Aralık 2026'da ortalama 4-6 saat, bazen 15 saat) yalnızca yedektir.
Her çalıştırmanın başında bu denetim, aynı zamanlanmış saatten bu yana aynı başlıkla daha önce başlamış ve sürüyor ya da
başarıyla bitmiş bir çalıştırma var mı diye bakar; varsa iş atlanır. Böylece Worker'ın başlattığı tarama yapıldıysa geç
gelen yedek çalışmaz; Worker başaramadıysa (anahtar yok, GitHub'a ulaşılamadı, tarama çöktü) yedek çalışır.

Elle başlatılan çalıştırma (slot boş) her zaman çalışır. GitHub'a ulaşılamazsa da iş çalışır (taramasız kalmaktansa
iki kez tarama).

Ortam: SLOT (Worker'ın verdiği saat, ISO), CRON (github.event.schedule), GITHUB_REPOSITORY, GITHUB_RUN_ID, GH_TOKEN,
GITHUB_OUTPUT. Yalnızca standart kütüphane kullanır (iş akışında kurulum gerekmez):
    python3 backend/scanner/dispatch_guard.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.parse
import urllib.request

API = "https://api.github.com"


def cron_days(field: str) -> set[int]:
    """cron haftanın günü alanı (0 ve 7 = pazar; '*', '1-5', '6', '0,6') -> Python weekday() kümesi (0 = pazartesi)."""
    if field == "*":
        return set(range(7))
    days: set[int] = set()
    for part in field.split(","):
        a, _, b = part.partition("-")
        days.update((d - 1) % 7 for d in range(int(a), int(b or a) + 1))
    return days


def last_slot(cron: str, now: dt.datetime) -> dt.datetime:
    """'45 15 * * 1-5' gibi sabit dakika/saatli bir ifadenin `now` anından önceki (ya da eşit) en son saati (UTC)."""
    minute, hour, _dom, _mon, dow = cron.split()
    days = cron_days(dow)
    for back in range(8):
        day = (now - dt.timedelta(days=back)).date()
        if day.weekday() not in days:
            continue
        t = dt.datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=dt.timezone.utc)
        if t <= now:
            return t
    raise ValueError(f"cron ifadesi için saat bulunamadı: {cron}")


def parse_slot(slot: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(slot.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def blocking_run(runs: list[dict], own: dict) -> dict | None:
    """Bu çalıştırmayı gereksiz kılan önceki çalıştırma: aynı başlık (ör. "Gunluk tarama BIST"), daha önce başlamış
    (daha küçük numara), sürüyor ya da başarıyla bitmiş. Aynı anda başlayan iki çalıştırmadan yalnızca sonraki atlanır."""
    for r in sorted(runs, key=lambda r: r["id"]):
        if r["id"] >= own["id"] or r.get("display_title") != own.get("display_title"):
            continue
        if r.get("status") != "completed" or r.get("conclusion") == "success":
            return r
    return None


def _get(path: str) -> dict:
    req = urllib.request.Request(API + path, headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "trader-asistani-guard",
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def decide(slot_s: str, cron: str, now: dt.datetime) -> tuple[bool, str]:
    if not slot_s and not cron:
        return True, "elle başlatıldı"
    try:
        slot = parse_slot(slot_s) if slot_s else last_slot(cron, now)
        repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
        own = _get(f"/repos/{repo}/actions/runs/{run_id}")
        q = urllib.parse.urlencode({"created": f">={slot:%Y-%m-%dT%H:%M:%SZ}", "per_page": 100})
        runs = _get(f"/repos/{repo}/actions/workflows/{own['workflow_id']}/runs?{q}")["workflow_runs"]
    except Exception as e:  # denetlenemezse iş çalışsın
        return True, f"denetlenemedi ({e})"
    when = f"{slot:%Y-%m-%d %H:%M} UTC"
    prev = blocking_run(runs, own)
    if prev:
        state = "başarıyla bitti" if prev.get("status") == "completed" else "sürüyor"
        return False, f"{when} için #{prev.get('run_number')} ({prev.get('event')}) {state}"
    return True, f"{when} için önceki çalıştırma yok"


def main() -> None:
    run, why = decide(os.environ.get("SLOT", "").strip(), os.environ.get("CRON", "").strip(),
                      dt.datetime.now(dt.timezone.utc))
    print(f"{'çalıştır' if run else 'atla'}: {why}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"run={'true' if run else 'false'}\n")


if __name__ == "__main__":
    main()
