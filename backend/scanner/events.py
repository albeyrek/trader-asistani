"""Bilanço takvimi: python -m scanner.events

- ABD: Nasdaq bilanço takvimi (kesin tarih, açıklama zamanı, beklenen EPS). Nasdaq cevap vermezse aynı günler Yahoo'nun takviminden
  alınır ve tarih "tahmini" sayılır; ikisi de vermezse önceki dosyadaki tarihler korunur (asistan bilançosu yaklaşan hisseyi bunlarla eler).
- BIST: KAP'ta kesin takvim olmadığı için tahmin: şirketin geçen yıl aynı dönem finansal raporunu yayınladığı
  tarih + 1 yıl. Bu dönemin raporu son günlerde zaten yayınlandıysa "açıklandı" olarak işaretlenir.

Çıktı data/events.json: { "PİYASA:KOD": {"date", "status", "source", ...} }
  status: "expected" (ABD, kesin) | "estimated" (BIST ve Yahoo, tahmini) | "reported" (son günlerde açıklandı)
data/events_status.json: { "US"|"BIST": {"at", "source", "days", "missing", "count", "last_ok"} } (sağlık kontrolü okur)
"""
import json
import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

from .config import DATA_DIR, HTTP_HEADERS
from .news_sources import KAP_URL, REQUEST_PAUSE_SEC
from .retry import retry

EVENTS_FILE = DATA_DIR / "events.json"
STATUS_FILE = DATA_DIR / "events_status.json"
NASDAQ_URL = "https://api.nasdaq.com/api/calendar/earnings?date={d}"
NASDAQ_HEADERS = {**HTTP_HEADERS, "Accept": "application/json",
                  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/141.0 Safari/537.36"}
US_AHEAD_DAYS = 21
US_BACK_DAYS = 5
NASDAQ_GIVE_UP = 2      # üst üste bu kadar gün cevap gelmezse Nasdaq bırakılır (her deneme 15 sn'ye kadar bekletir)
YAHOO_PAGE, YAHOO_MAX_PAGES = 100, 20
BIST_AHEAD_DAYS = 45
BIST_BACK_DAYS = 10


def _days(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def _nasdaq_day(d: date) -> dict[str, dict]:
    r = requests.get(NASDAQ_URL.format(d=d.isoformat()), headers=NASDAQ_HEADERS, timeout=15)
    r.raise_for_status()
    out = {}
    for x in (r.json().get("data") or {}).get("rows") or []:
        sym = (x.get("symbol") or "").strip().replace("/", ".")
        if sym:
            out[f"US:{sym}"] = {
                "date": d.isoformat(),
                "status": "expected",
                "source": "Nasdaq",
                "time": {"time-pre-market": "açılış öncesi", "time-after-hours": "kapanış sonrası"}.get(x.get("time") or ""),
                "eps_forecast": (x.get("epsForecast") or "").strip() or None,
                "period": (x.get("fiscalQuarterEnding") or "").strip() or None,
            }
    return out


def _yahoo_day(d: date, today: date | None = None) -> dict[str, dict]:
    """Yahoo hangi tarihin şirketçe onaylandığını söylemediği için hepsi "tahmini" sayılır; geçmiş günlerde yalnızca sonucu gelenler
    alınır (yoksa açıklanmamış bilanço "açıklandı" görünür). Hesap ya da anahtar gerekmez."""
    import yfinance as yf
    out: dict[str, dict] = {}
    for page in range(YAHOO_MAX_PAGES):
        df = retry(lambda: yf.Calendars(start=d.isoformat(), end=(d + timedelta(days=1)).isoformat()).get_earnings_calendar(
            limit=YAHOO_PAGE, offset=page * YAHOO_PAGE, filter_most_active=False), tries=2)
        if df is None or df.empty:
            break
        day = pd.to_datetime(df["Event Start Date"], utc=True).dt.tz_convert("America/New_York").dt.date
        for sym, on, timing, eps, actual in zip(df.index, day, df["Timing"], df["EPS Estimate"], df["Reported EPS"]):
            if on == d and isinstance(sym, str) and (d >= (today or date.today()) or pd.notna(actual)):
                out[f"US:{sym.replace('-', '.')}"] = {
                    "date": d.isoformat(), "status": "estimated", "source": "Yahoo",
                    "time": {"BMO": "açılış öncesi", "AMC": "kapanış sonrası"}.get(timing),
                    "eps_forecast": f"${eps:.2f}" if pd.notna(eps) else None, "period": None}
        if len(df) < YAHOO_PAGE:
            break
    return out


def _collect(days: list[date], fetch, name: str, give_up: int) -> dict[date, dict[str, dict]]:
    """Gün -> o günün kayıtları; üst üste give_up gün hata veren kaynak bırakılır. Boş ama hatasız gün de cevap sayılır."""
    out: dict[date, dict[str, dict]] = {}
    failed = 0
    for d in days:
        try:
            out[d] = fetch(d)
            failed = 0
        except Exception as exc:
            print(f"  ! {name} {d}: {exc}")
            failed += 1
            if failed >= give_up:
                print(f"  ! {name} cevap vermiyor, bırakıldı")
                break
        time.sleep(REQUEST_PAUSE_SEC)
    return out


def us_calendar(today: date, old: dict[str, dict] | None = None) -> tuple[dict[str, dict], dict]:
    """(olaylar, durum). Sıra: Nasdaq, eksik günler için Yahoo, onda da olmayan günler için önceki dosya."""
    days = [d for d in _days(today - timedelta(days=US_BACK_DAYS), US_BACK_DAYS + US_AHEAD_DAYS) if d.weekday() < 5]
    got = _collect(days, _nasdaq_day, "Nasdaq", NASDAQ_GIVE_UP)
    if not any(got.values()):  # haftalarca tek bilanço yok: cevap var gibi görünse de kullanılamaz
        got = {}
    n_nasdaq = len(got)
    rest = [d for d in days if d not in got]
    yahoo = _collect(rest, lambda d: _yahoo_day(d, today), "Yahoo takvimi", NASDAQ_GIVE_UP)
    if any(yahoo.values()) or len(rest) <= NASDAQ_GIVE_UP:  # günlerce hep boş gelen cevap güvenilmez; bir iki gün (tatil) boş olabilir
        got.update(yahoo)
    missing = [d for d in days if d not in got]
    out: dict[str, dict] = {}
    for d in sorted(got):  # aynı hisse iki kez geçerse en yakın gelecek tarih, gelecek yoksa en son geçmiş tarih kalır
        for k, v in got[d].items():
            if k not in out or date.fromisoformat(out[k]["date"]) < today:
                out[k] = v
    gone = {d.isoformat() for d in missing}
    for k, v in (old or {}).items():
        if k.startswith("US:") and k not in out and v["date"] in gone:
            out[k] = v
    for k, v in out.items():
        if v["date"] < today.isoformat():
            out[k] = {**v, "status": "reported"}
    names = [n for n, c in (("Nasdaq", n_nasdaq), ("Yahoo", len(got) - n_nasdaq)) if c]
    return out, {"source": " + ".join(names) or None, "days": len(days), "missing": len(missing)}


def _kap_reports(day: date) -> list[dict]:
    """O gün yayınlanan finansal raporlar (sadece FR sınıfı: 2000 kayıt sınırına takılmasın)."""
    r = requests.post(KAP_URL, json={"fromDate": day.isoformat(), "toDate": day.isoformat(), "disclosureClass": "FR"},
                      headers=HTTP_HEADERS, timeout=60)
    r.raise_for_status()
    return [x for x in r.json() if (x.get("subject") or "").strip() == "Finansal Rapor" and x.get("stockCodes")]


def bist_calendar(today: date, bist_symbols: set[str]) -> dict[str, dict]:
    def collect(days: list[date]) -> dict[str, tuple[date, int, int]]:
        found: dict[str, tuple[date, int, int]] = {}
        for d in days:
            if d.weekday() >= 5:
                continue
            try:
                rows = _kap_reports(d)
            except Exception as exc:
                print(f"  ! KAP {d}: {exc}")
                continue
            for x in rows:
                pub = datetime.strptime(x["publishDate"], "%d.%m.%Y %H:%M:%S").date()
                for s in (c.strip() for c in x["stockCodes"].split(",")):
                    if s in bist_symbols and s not in found:
                        found[s] = (pub, int(x.get("year") or 0), int(x.get("period") or 0))
            time.sleep(REQUEST_PAUSE_SEC)
        return found

    # Bu dönem zaten açıklayanlar (son günler) ve geçen yılın aynı penceresi
    recent = collect(_days(today - timedelta(days=BIST_BACK_DAYS), BIST_BACK_DAYS + 1))
    last_year = collect(_days(today - timedelta(days=364), BIST_AHEAD_DAYS))
    out: dict[str, dict] = {}
    for s, (pub, year, period) in recent.items():
        out[f"BIST:{s}"] = {"date": pub.isoformat(), "status": "reported", "source": "KAP",
                            "period": f"{year}/{period * 3} ay" if period else None}
    for s, (pub, year, period) in last_year.items():
        key = f"BIST:{s}"
        if key in out:
            continue
        est = pub + timedelta(days=364)  # aynı haftanın günü
        if est >= today:
            out[key] = {"date": est.isoformat(), "status": "estimated", "source": "KAP (geçen yılın tarihine göre)",
                        "period": f"{year + 1}/{period * 3} ay" if period else None, "last_year": pub.isoformat()}
    return out


def _read(path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def build(scan_symbols: dict[str, set[str]], today: date | None = None) -> dict[str, dict]:
    today = today or date.today()
    old, prev = _read(EVENTS_FILE), _read(STATUS_FILE)
    us, info = us_calendar(today, old)
    us = {k: v for k, v in us.items() if k.split(":", 1)[1] in scan_symbols.get("US", set())}
    bist = bist_calendar(today, scan_symbols.get("BIST", set()))
    status = {"US": info, "BIST": {"source": "KAP" if bist else None, "days": 1, "missing": 0 if bist else 1}}
    if not bist:  # KAP hiç cevap vermedi: önceki tarihler kalsın
        bist = {k: v for k, v in old.items() if k.startswith("BIST:")}
    now = datetime.now(timezone.utc).isoformat()
    for m, ev in (("US", us), ("BIST", bist)):
        ok = bool(ev) and not status[m]["missing"]
        status[m].update({"at": now, "count": len(ev), "last_ok": now if ok else (prev.get(m) or {}).get("last_ok")})
    events = {**us, **bist}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EVENTS_FILE.write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    return events


def load() -> dict[str, dict]:
    return _read(EVENTS_FILE)


def load_status() -> dict[str, dict]:
    return _read(STATUS_FILE)


def days_until(ev: dict | None, today: date | None = None) -> int | None:
    if not ev:
        return None
    return (date.fromisoformat(ev["date"]) - (today or date.today())).days


TR_MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
SOON_DAYS = 14


def _tr_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {TR_MONTHS[d.month - 1]}"


def event_note(ev: dict | None, today: date | None = None) -> str | None:
    """Asistan notu: yaklaşan ya da yeni açıklanmış bilanço."""
    n = days_until(ev, today)
    if n is None:
        return None
    when = _tr_date(ev["date"])
    if ev["status"] == "reported":
        return f"Bilanço {when} tarihinde açıklandı; fiyatın bilançoya tepkisi izlenmeli." if n >= -7 else None
    if n > SOON_DAYS or n < 0:
        return None
    est = "" if ev["status"] != "estimated" else " (tahmini; şirket değiştirebilir)" if ev.get("source") == "Yahoo" else " (geçen yılın tarihine göre tahmini)"
    t = f", {ev['time']}" if ev.get("time") else ""
    day = "bugün" if n == 0 else "yarın" if n == 1 else f"{n} gün sonra"
    return (f"Bilanço {day}: {when}{t}{est}. Açıklama öncesi ve sonrası sert fiyat hareketleri olabilir; "
            "yeni pozisyonda dikkatli ol.")


def main() -> None:
    from .scan import RESULTS_FILE
    t0 = time.time()
    scan = pd.read_parquet(RESULTS_FILE)
    syms = {m: set(g["symbol"]) for m, g in scan.groupby("market")}
    ev = build(syms)
    by = {}
    for k, v in ev.items():
        by.setdefault((k.split(":")[0], v["status"]), 0)
        by[(k.split(":")[0], v["status"])] += 1
    print(f"{len(ev)} olay ({time.time() - t0:.0f} sn): {by} | {load_status()}")


if __name__ == "__main__":
    main()
