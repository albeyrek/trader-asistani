"""Temel veriler: python -m scanner.fundamentals

- BIST: İş Yatırım "Temel Değerler ve Oranlar" (F/K, FD/FAVÖK, FD/Satışlar, PD/DD, piyasa değeri, halka açıklık)
- ABD: Nasdaq hisse tarayıcısı (sektör, endüstri, piyasa değeri, ülke); cevap vermezse Yahoo hisse tarayıcısı (piyasa değeri, F/K, PD/DD;
  hesap ya da anahtar gerekmez, sektör vermez: sektör önceki kayıttan ya da depodaki listeden gelir).

Çıktı data/fundamentals.json: { "PİYASA:KOD": {...} }
"""
import io
import json
import math
import time
from pathlib import Path

import pandas as pd
import requests

from . import skips
from .config import DATA_DIR, HTTP_HEADERS
from .retry import retry
from .universe import BIST_URL

FUND_FILE = DATA_DIR / "fundamentals.json"
SEED_FILE = Path(__file__).resolve().parent / "seed" / "us_sectors.json"  # depoda: {"US:KOD": {"sector", "industry"}}
NASDAQ_SCREENER = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true"
NASDAQ_HEADERS = {"Accept": "application/json",
                  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/141.0 Safari/537.36"}

YAHOO_PAGE, YAHOO_MAX_PAGES, YAHOO_MIN = 250, 40, 1000   # YAHOO_MIN'den az hisse gelirse cevap eksik sayılır
YAHOO_EXCHANGES = ["NMS", "NYQ", "NGM", "NCM", "ASE"]     # Nasdaq (üç kademe), NYSE, NYSE American
KEEP = ("sector", "industry", "country")                  # yeni kaynak vermezse önceki kayıttan taşınır

# Basit risk eşikleri (tek başına al/sat gerekçesi değildir; sadece dikkat çeker)
HIGH_PE = 50
HIGH_PB = 10
LOW_FREE_FLOAT = 15         # %
SMALL_CAP = {"BIST": 1_000, "US": 300}  # BIST: mn TL, ABD: mn $


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def bist() -> dict[str, dict]:
    html = requests.get(BIST_URL, headers=HTTP_HEADERS, timeout=60).text
    tables = pd.read_html(io.StringIO(html), decimal=",", thousands=".")
    summary = next(t for t in tables if any("Halka" in str(c) for c in t.columns))
    ratios = next(t for t in tables if "F/K" in [str(c) for c in t.columns])
    summary.columns = ["symbol", "name", "sector", "close", "mcap_try", "mcap_usd", "free_float", "capital"][:len(summary.columns)]
    ratios.columns = ["symbol", "close", "pe", "ev_ebitda", "ev_sales", "pb", "period"][:len(ratios.columns)]
    df = summary.merge(ratios.drop(columns=["close"]), on="symbol", how="left")
    out = {}
    for r in df.itertuples():
        out[f"BIST:{str(r.symbol).strip()}"] = {
            "pe": _num(r.pe), "ev_ebitda": _num(r.ev_ebitda), "ev_sales": _num(r.ev_sales), "pb": _num(r.pb),
            "market_cap": _num(r.mcap_try), "market_cap_usd": _num(r.mcap_usd), "cap_unit": "mn TL",
            "free_float": _num(r.free_float), "period": str(r.period) if isinstance(r.period, str) else None,
        }
    return out


def us() -> dict[str, dict]:
    rows = requests.get(NASDAQ_SCREENER, headers=NASDAQ_HEADERS, timeout=30).json()["data"]["rows"]
    out = {}
    for x in rows:
        sym = (x.get("symbol") or "").strip().replace("/", ".")
        cap = _num(x.get("marketCap"))
        out[f"US:{sym}"] = {
            "sector": (x.get("sector") or "").strip() or None,
            "industry": (x.get("industry") or "").strip() or None,
            "market_cap": round(cap / 1e6, 1) if cap else None, "cap_unit": "mn $",
            "country": (x.get("country") or "").strip() or None,
        }
    return out


def us_yahoo() -> dict[str, dict]:
    import yfinance as yf
    q = yf.EquityQuery("and", [yf.EquityQuery("eq", ["region", "us"]), yf.EquityQuery("is-in", ["exchange", *YAHOO_EXCHANGES]),
                               yf.EquityQuery("gte", ["intradaymarketcap", 1])])
    out: dict[str, dict] = {}
    for page in range(YAHOO_MAX_PAGES):
        # 24 sayfadan birinde bağlantı kopunca hepsi kaybolmasın (28 Aralık 2026 akşamı ABD şirket verisi bu yüzden boş kaldı)
        rows = retry(lambda: yf.screen(q, size=YAHOO_PAGE, offset=page * YAHOO_PAGE, sortField="intradaymarketcap", sortAsc=False)).get("quotes") or []
        for x in rows:
            cap = _num(x.get("marketCap"))
            if x.get("symbol") and x.get("quoteType") == "EQUITY":
                out[f"US:{x['symbol'].replace('-', '.')}"] = {
                    "market_cap": round(cap / 1e6, 1) if cap else None, "cap_unit": "mn $",
                    "pe": _num(x.get("trailingPE")), "pb": _num(x.get("priceToBook"))}
        if len(rows) < YAHOO_PAGE:
            break
        time.sleep(0.3)
    if len(out) < YAHOO_MIN:
        raise ValueError(f"Yahoo hisse tarayıcısı yalnızca {len(out)} hisse verdi")
    return out


def us_any() -> dict[str, dict]:
    try:
        return us()
    except Exception as exc:
        print(f"  Nasdaq cevap vermedi, Yahoo kullanılıyor: {exc}")
        return us_yahoo()


def flags(f: dict | None, market: str) -> list[str]:
    """Temel verilerden dikkat edilmesi gerekenler."""
    if not f:
        return []
    out = []
    pe, pb, ff, cap = f.get("pe"), f.get("pb"), f.get("free_float"), f.get("market_cap")
    if pe is not None and pe < 0:
        out.append("Şirket son 12 ayda zarar etmiş (F/K negatif).")
    elif pe is not None and pe > HIGH_PE:
        out.append(f"F/K {pe:.0f}: kârına göre pahalı fiyatlanıyor; beklentiler karşılanmazsa düşüş sert olabilir.")
    if pb is not None and pb > HIGH_PB:
        out.append(f"PD/DD {pb:.1f}".replace(".", ",") + ": piyasa değeri defter değerinin çok üzerinde.")
    if ff is not None and ff < LOW_FREE_FLOAT:
        out.append(f"Halka açıklık %{ff:.0f}: dolaşımdaki pay az; fiyat oynak ve yönlendirmeye açık olabilir.")
    if cap is not None and cap < SMALL_CAP.get(market, 0):
        out.append("Küçük ölçekli şirket: likidite ve oynaklık riski daha yüksek.")
    return out


def build() -> dict[str, dict]:
    out: dict[str, dict] = {}
    failed: list[str] = []
    prev = _read(FUND_FILE)
    for name, fn, prefix in (("BIST", bist, "BIST:"), ("ABD", us_any, "US:")):
        try:
            part = fn()
            out.update({k: {**{c: (prev.get(k) or {}).get(c) for c in KEEP if (prev.get(k) or {}).get(c)}, **v} for k, v in part.items()})
            print(f"  {name}: {len(part)} hisse")
        except Exception as exc:  # bir kaynak çalışmazsa diğeri yine yazılsın
            skips.note(f"{name} şirket verileri", exc)
            failed.append(prefix)
    if failed:  # alınamayan piyasanın önceki kayıtları silinmez (Nasdaq bulutta sık zaman aşımı verir; sektör verisi kaybolmasın)
        for key, val in prev.items():
            if key.startswith(tuple(failed)):
                out.setdefault(key, val)
    if out:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        FUND_FILE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def _read(path) -> dict[str, dict]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def load() -> dict[str, dict]:
    """Temel veriler. ABD'de Nasdaq buluttan çoğu zaman yanıt vermediği için depodaki sektör listesi (SEED_FILE, yalnızca sektör ve
    endüstri; değerleme ya da piyasa değeri yok) eksik kayıtları tamamlar: sektör özellikleri ve sektör gösterimi ABD'de de çalışsın."""
    out = _read(FUND_FILE)
    for key, val in _read(SEED_FILE).items():
        cur = out.get(key)
        if cur is None:
            out[key] = dict(val)
        elif not cur.get("sector") and val.get("sector"):
            out[key] = {**cur, **{k: v for k, v in val.items() if not cur.get(k)}}
    return out


def main() -> None:
    t0 = time.time()
    out = build()
    print(f"{len(out)} hisse için temel veri ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
