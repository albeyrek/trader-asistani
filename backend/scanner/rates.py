"""TCMB gecelik borç alma faizi: boştaki TL'nin para piyasası fonunda ne getireceğine temkinli bir yaklaşım.

python -m scanner.rates        (tabloyu TCMB'den yeniler)

Kaynak: TCMB'nin herkese açık "Gecelik (O/N)" faiz tablosu (hesap ya da anahtar gerekmez). Depoda bir kopyası durur (SEED_FILE); yenisi
alınamazsa o kullanılır. Bir oran yalnızca ilan tarihinden itibaren geçerlidir, sonraki değişikliğe kadar sürer.
Net getiri = oran x FUND_NET. Gecelik borç alma koridorun en düşük faizidir; FUND_NET fon ücreti, stopaj ve valör kaybı için VARSAYILAN
temkinli paydır, belirli bir fonun gerçek getirisi değildir.
"""
import html
import json
import re
from pathlib import Path

import pandas as pd
import requests

from .config import DATA_DIR, HTTP_HEADERS

URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/"
       "Merkez+Bankasi+Faiz+Oranlari/faiz-oranlari")
FILE = DATA_DIR / "tcmb_on.json"
SEED_FILE = Path(__file__).resolve().parent / "seed" / "tcmb_on.json"  # [["2002-02-20", 57.0], ...]
FUND_NET = 0.75
MIN_ROWS = 100
CHECKED_ON = "2026-12-27"  # depodaki kopyanın elle doğrulandığı gün (10 Aralık 2026 kararı: değişmedi); TCMB sitesi buluttan açılmıyor


def parse(page: str) -> list[list]:
    """Sayfadaki "gg.aa.yy borç-alma borç-verme" satırları -> [ISO tarih, borç alma %], tarihe göre."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S)))
    rows = {}
    for day, month, year, borrow in re.findall(r"(\d{2})\.(\d{2})\.(\d{2})\s+(\d+[.,]\d+)\s+\d+[.,]\d+", text):
        rows[f"20{year}-{month}-{day}"] = float(borrow.replace(",", "."))
    return [[d, rows[d]] for d in sorted(rows)]


def _read(path: Path) -> list[list]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def refresh() -> bool:
    """TCMB'den yeniler. Sayfa değişmiş ya da eksikse eski kopya korunur (False)."""
    r = requests.get(URL, headers=HTTP_HEADERS, timeout=30)
    r.raise_for_status()
    rows, seed = parse(r.text), _read(SEED_FILE)
    if len(rows) < MIN_ROWS or (seed and (rows[-1][0] < seed[-1][0] or len(rows) < len(seed))):
        return False
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(rows), encoding="utf-8")
    return True


def checked_on() -> pd.Timestamp:
    """Tablonun son doğrulandığı gün: elle ya da TCMB'den yenileyerek."""
    fetched = pd.Timestamp(FILE.stat().st_mtime, unit="s").normalize() if FILE.exists() else pd.Timestamp(CHECKED_ON)
    return max(fetched, pd.Timestamp(CHECKED_ON))


def load(net: float = FUND_NET) -> pd.Series:
    """İlan tarihi -> net yıllık faiz (%)."""
    seed, fresh = _read(SEED_FILE), _read(FILE)
    rows = fresh if len(fresh) >= len(seed) else seed
    return pd.Series({pd.Timestamp(d): v * net for d, v in rows}, dtype=float).sort_index()


if __name__ == "__main__":
    print("yenilendi" if refresh() else "yenilenemedi, depodaki kopya kullanılıyor")
    print(load(1.0).tail(5).to_string())
