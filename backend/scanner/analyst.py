"""Haftalık Claude analistinin deney koşucusu (bulutta: .github/workflows/analyst.yml).

Analist (her cumartesi çalışan Claude Code bulut oturumu) bir deneyi sonucunu görmeden önce yazar:
backend/research/requests/<id>.json (+ gerekiyorsa backend/scanner/ altında deney modülü) ve claude/... dalına gönderir.
İş akışı, henüz sonucu olmayan her isteği 10 yıllık veriyle çalıştırır; çıktıyı ve canlı özet dosyalarını
backend/research/results/<id>/ altına yazıp aynı dala geri gönderir. Ayrıntı: backend/research/README.md

    python -m scanner.analyst run              # bekleyen istekleri çalıştır
    python -m scanner.analyst pack --out DIR   # canlı özet dosyaları (GitHub Pages) -> DIR

İstek (JSON): {"id": "2026-12-12-giris-zamanlamasi", "title": "...", "module": "entrylab", "args": [],
               "acceptance": "sonuca bakmadan yazılan kabul şartı", "timeout_min": 90}
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from .config import DATA_DIR

ROOT = Path(__file__).resolve().parent.parent  # backend/
REQUESTS = ROOT / "research" / "requests"
RESULTS = ROOT / "research" / "results"
PAGES = "https://albeyrek.github.io/trader-asistani/data"
# Canlı durumun küçük özet dosyaları (asistan, karne, sanal portföy, model yarışı, sağlık, yol haritası)
PACK_FILES = ["health", "assistant", "assistant_score", "scorecard", "paper", "model", "research", "us_strategy",
              "changelog", "roadmap"]
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,59}$")
MODULE_RE = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")
ARG_RE = re.compile(r"^[A-Za-z0-9_.,=:%+-]{1,80}$")
MAX_OUTPUT = 300_000  # çıktı dosyası en çok bu kadar karakter (sonu tutulur)


def validate(req: dict) -> list[str]:
    """İstekteki hatalar (boşsa geçerli). Modül yalnızca scanner paketinin içinden, argümanlar sade metin."""
    errs = []
    if not ID_RE.match(str(req.get("id", ""))):
        errs.append("id küçük harf, rakam ve tire olmalı (3-60 karakter)")
    if not MODULE_RE.match(str(req.get("module", ""))):
        errs.append("module scanner altındaki bir modül adı olmalı (ör. entrylab ya da labs.hacim)")
    args = req.get("args", [])
    if not isinstance(args, list) or not all(isinstance(a, str) and ARG_RE.match(a) for a in args):
        errs.append("args sade metinlerden oluşan bir liste olmalı")
    if not str(req.get("acceptance", "")).strip():
        errs.append("acceptance (sonuca bakmadan yazılan kabul şartı) boş olamaz")
    t = req.get("timeout_min", 90)
    if not isinstance(t, (int, float)) or not 1 <= t <= 130:
        errs.append("timeout_min 1-130 dakika olmalı")
    return errs


def pending(requests_dir: Path = REQUESTS, results_dir: Path = RESULTS) -> list[tuple[Path, dict]]:
    """Sonucu (done.json) henüz yazılmamış istekler, dosya adı sırasıyla."""
    out = []
    for f in sorted(requests_dir.glob("*.json")):
        try:
            req = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            req = {"id": f.stem}
        rid = str(req.get("id") or f.stem)
        if not (results_dir / rid / "done.json").exists() and not (results_dir / f.stem / "done.json").exists():
            out.append((f, req))
    return out


def pack(out: Path) -> list[str]:
    """Canlı özet dosyalarını indirir; ulaşılamayanlar atlanır."""
    out.mkdir(parents=True, exist_ok=True)
    got = []
    for name in PACK_FILES:
        try:
            with urllib.request.urlopen(f"{PAGES}/{name}.json", timeout=30) as r:
                (out / f"{name}.json").write_bytes(r.read())
            got.append(name)
        except Exception as e:  # özet eksik olsa da deney çalışsın
            print(f"  özet alınamadı: {name} ({e})")
    return got


def run_one(f: Path, req: dict) -> dict:
    rid = str(req.get("id") or f.stem)
    if not ID_RE.match(rid):
        rid = re.sub(r"[^a-z0-9-]", "-", f.stem.lower())[:60] or "gecersiz-istek"
    out = RESULTS / rid
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    done = {"id": rid, "request": f.name, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started))}
    errs = validate(req)
    if errs:
        done.update(status="invalid", errors=errs)
    else:
        done["pack"] = pack(out / "pack")
        before = {p: p.stat().st_mtime for p in (DATA_DIR / "model").glob("*_test.json")}
        cmd = [sys.executable, "-m", f"scanner.{req['module']}", *req.get("args", [])]
        env = {**os.environ, "ANALYST_OUT": str(out)}
        try:
            p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True,
                               timeout=float(req.get("timeout_min", 90)) * 60)
            text, code, status = p.stdout + p.stderr, p.returncode, "ok" if p.returncode == 0 else "error"
        except subprocess.TimeoutExpired as e:
            text = ((e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
            code, status = None, "timeout"
        (out / "output.txt").write_text(text[-MAX_OUTPUT:], encoding="utf-8")
        # Laboratuvarların yazdığı test dosyaları (data/model/*_test.json) da sonuca kopyalanır
        copied = []
        for p in (DATA_DIR / "model").glob("*_test.json"):
            if p.stat().st_mtime > before.get(p, 0) and p.stat().st_mtime >= started:
                (out / p.name).write_bytes(p.read_bytes())
                copied.append(p.name)
        done.update(status=status, exit_code=code, files=copied)
    done["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    done["minutes"] = round((time.time() - started) / 60, 1)
    (out / "done.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  {rid}: {done['status']} ({done['minutes']} dk)")
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    pk = sub.add_parser("pack")
    pk.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "pack":
        print(f"özet: {', '.join(pack(Path(a.out)))}")
        return
    todo = pending()
    print(f"bekleyen istek: {len(todo)}")
    for f, req in todo:
        run_one(f, req)


if __name__ == "__main__":
    main()
