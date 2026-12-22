"""CHoCH (karakter değişimi) ile dipten dönüş: düşen yapı bozulunca alım, ödül/risk en az 3, bağımsız strateji testi.

python -m scanner.chochlab        (bulutta: .github/workflows/analyst.yml, modül "chochlab")

Tanım (yalnızca o güne kadarki veriyle; pivot k=5 mum, bir pivot 5 mum sonra doğrulanmış sayılır):
  - Düşen yapı: son doğrulanmış tepe H2, ondan önceki tepe H1 > H2 (alçalan tepe) ve son dip L2 < önceki dip L1 (alçalan dip);
    L2, H2'den sonra oluşmuş (H1 -> L1 -> H2 -> L2 dizisi).
  - CHoCH: günün kapanışı H2'nin üstüne ilk kez çıkıyor (önceki kapanış H2 altında), L2 en çok 60 mum önce oluşmuş.
  - Dip şartı (dip_*): L2, son 120 mumun en düşüğünün en çok %5 üstünde (gerçek dipten dönüş).
  - Plan: giriş bölgesi [H2, max(H2, kapanış) + 0,25 ATR], 5 gün geçerli; stop = L2 - 0,25 ATR; risk (kapanış-stop)/kapanış %2-%15 arası.
    Çıkış: hedef = giriş + N x risk (N: seçenek), en çok 40 gün, iz süren stop yok.
  - Evren: ABD fiyat >= 1$ ve 20 günlük işlem hacmi >= 1 milyon $; BIST fiyat >= 1 TL ve 20 günlük işlem hacmi >= 5 milyon TL;
    veri hatası şüpheli hisseler çıkarılır. Her gün en çok 5 sinyal (en küçük stop uzaklığı olan). Rejim süzgeci YOK
    (dönüş stratejisi zaten zayıf piyasada çalışır). Canlı portföy düzeni (risk, pozisyon sayısı, düşüş freni) aynen.
Seçenekler (iki piyasa ayrı): dip_rr3 (asıl), dip_rr2, dip_rr4 (komşular), hepsi_rr3 (dip şartı yok, yalnızca bilgi).
Kabul (dip_rr3 için hepsi): en az 150 işlem; ort. R >= +0,20; yıllık getiri >= %10; getiri/düşüş oranı >= 0,7;
yılların >= %60'ı pozitif; iki yarıda da (2018-2022, 2023-2026) birleşik getiri pozitif; komşular dip_rr2 ve dip_rr4 de ort. R >= +0,10.
Geçerse yeni bir kurulum türü olarak eklenebilir (ayrı bir PR ve kullanıcı onayı ile); geçmezse eklenmez.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import history as hist
from . import paper
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "chochlab_test.json"
K = 5
RISK_MIN, RISK_MAX = 0.02, 0.15
MAX_AGE = 60
DIP_NEAR, DIP_WINDOW = 1.05, 120
PER_DAY = 5
HOLD = 40
LIQ = {"US": (1.0, 1e6), "BIST": (1.0, 5e6)}
VARIANTS = {"dip_rr3": (3.0, True), "dip_rr2": (2.0, True), "dip_rr4": (4.0, True), "hepsi_rr3": (3.0, False)}
INDEX_LIKE = ("^", "=X")


def _pivot_series(s: pd.Series, kind: str) -> tuple[pd.Series, pd.Series]:
    """Doğrulanmış pivotların değeri ve pozisyonu (pivot + K mum sonra bilinir), her güne ileri taşınmış."""
    w = 2 * K + 1
    is_p = s == (s.rolling(w, center=True).max() if kind == "high" else s.rolling(w, center=True).min())
    pos = pd.Series(np.arange(len(s), dtype=float), index=s.index)
    val = s.where(is_p).shift(K)
    idx = pos.where(is_p).shift(K)
    return val, idx


def choch_signals(b: pd.DataFrame) -> pd.DataFrame:
    """b: tarih sıralı open/high/low/close/volume. Her satır = bir CHoCH günü (sinyal günü)."""
    b = b.reset_index(drop=True)
    hv, hi = _pivot_series(b["high"], "high")
    lv, li = _pivot_series(b["low"], "low")
    hvals, lvals = hv.dropna(), lv.dropna()
    H2 = hvals.reindex(b.index).ffill()
    H1 = hvals.shift(1).reindex(b.index).ffill()
    L2 = lvals.reindex(b.index).ffill()
    L1 = lvals.shift(1).reindex(b.index).ffill()
    H2i = hi.dropna().reindex(b.index).ffill()
    L2i = li.dropna().reindex(b.index).ffill()
    c, pc = b["close"], b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14, min_periods=14).mean()
    pos = pd.Series(np.arange(len(b), dtype=float))
    down = (H1 > H2) & (L1 > L2) & (L2i > H2i)
    fresh = (pos - L2i) <= MAX_AGE
    trigger = (c > H2) & (pc <= H2)
    dip = L2 <= DIP_NEAR * b["low"].rolling(DIP_WINDOW, min_periods=60).min()
    stop = L2 - 0.25 * atr
    risk_pct = (c - stop) / c
    ok = down & fresh & trigger & (risk_pct >= RISK_MIN) & (risk_pct <= RISK_MAX) & atr.notna()
    dv = (c * b["volume"]).rolling(20, min_periods=20).mean()
    out = pd.DataFrame({
        "date": b["date"], "close": c, "entry_low": H2, "entry_high": np.maximum(H2, c) + 0.25 * atr, "stop": stop,
        "atr": atr, "risk_pct": risk_pct, "dip": dip, "dv": dv,
        "vr": b["volume"] / b["volume"].shift().rolling(20, min_periods=10).mean(),  # tetik günü hacim / önceki 20 gün ortalaması
    })
    return out[ok].copy()


def build(prices: pd.DataFrame, market: str) -> pd.DataFrame:
    px = prices[prices["yf_symbol"].str.endswith(".IS")] if market == "BIST" else prices[~prices["yf_symbol"].str.endswith(".IS")]
    px = px[~px["yf_symbol"].str.startswith(INDEX_LIKE[0]) & ~px["yf_symbol"].str.contains(INDEX_LIKE[1], regex=False)]
    bad = paper.anomalies(prices, market)
    min_px, min_dv = LIQ[market]
    parts = []
    for yf, g in px.groupby("yf_symbol"):
        if yf in bad or len(g) < 200:
            continue
        s = choch_signals(g.sort_values("date"))
        if len(s):
            s = s[(s["close"] >= min_px) & (s["dv"] >= min_dv)]
            s["yf"] = yf
            s["symbol"] = yf.removesuffix(".IS")
            parts.append(s)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def make_sig(raw: pd.DataFrame, mult: float, need_dip: bool) -> pd.DataFrame:
    s = raw[raw["dip"]] if need_dip else raw
    s = s.sort_values(["date", "risk_pct", "symbol"])
    s = s.groupby("date").head(PER_DAY)
    rule = {"name": f"choch{mult:g}", "target": mult, "hold": HOLD}
    return pd.DataFrame({
        "date": s["date"], "symbol": s["symbol"], "yf": s["yf"], "entry_low": s["entry_low"], "entry_high": s["entry_high"],
        "stop": s["stop"], "target1": s["entry_high"] + mult * (s["entry_high"] - s["stop"]), "atr": s["atr"],
        "exit_rule": [rule] * len(s), "risk_scale": 1.0, "regime": "",
    })


def compound(years: dict, keep) -> float:
    v = [x for y, x in years.items() if keep(y)]
    return float(np.prod([1 + x / 100 for x in v]) - 1) if v else float("nan")


def judge(rows: dict) -> dict:
    p = rows["dip_rr3"]
    ys = p["years"]
    checks = {
        "islem>=150": p["trades"] >= 150,
        "ort_R>=0.20": (p["avg_r"] or -9) >= 0.20,
        "yillik>=10": p["cagr"] >= 10,
        "oran>=0.7": (p["ratio"] or -9) >= 0.7,
        "yillarin_%60_pozitif": sum(v > 0 for v in ys.values()) / max(len(ys), 1) >= 0.6,
        "iki_yarida_pozitif": compound(ys, lambda y: y <= "2022") > 0 and compound(ys, lambda y: y > "2022") > 0,
        "komsular_ort_R>=0.10": all((rows[k]["avg_r"] or -9) >= 0.10 for k in ("dip_rr2", "dip_rr4")),
    }
    checks = {k: bool(v) for k, v in checks.items()}
    return {"checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        raw = build(prices, market)
        print(f"{market}: CHoCH sinyali {len(raw)} (dipten {int(raw['dip'].sum()) if len(raw) else 0}) [{time.time() - t0:.0f} sn]", flush=True)
        rows = {}
        for key, (mult, need_dip) in VARIANTS.items():
            sig = make_sig(raw, mult, need_dip)
            if sig.empty:
                continue
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **paper._sim_kwargs(market, smap))
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:10} sinyal {len(sig):5}  yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
                  f"işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
        if all(k in rows for k in VARIANTS):
            print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
            j = judge(rows)
            out["markets"][market] = {"variants": rows, **j}
            print(f"{market}: {j['checks']} -> {'GEÇTİ' if j['pass'] else 'GEÇMEDİ'}", flush=True)
        else:
            out["markets"][market] = {"variants": rows, "pass": False, "checks": {}}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
