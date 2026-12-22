"""Dipten yükselişe geçtiği ONAYLANAN hisseler: sert düşmüş, dibini geride bırakmış, trendi yukarı dönmüş ama henüz zirve yapmamış.

python -m scanner.toparlanmalab        (bulutta: .github/workflows/analyst.yml, modül "toparlanmalab")

Bugünkü dönüş radarı (CHoCH, chochlab) dönüşün ilk işaretinde sinyal verir; erken ama yanılma payı yüksek. Buradaki tanım daha geç ve
daha seçicidir. Sinyal günü kapanışında, yalnızca o güne kadarki veriyle hepsi birden:
  1) sert düşüş: son 90 günün en düşüğü, son 250 günün en yükseğinden en az D aşağıda (D: seçenek),
  2) dip geride: o en düşük en az 20 işlem günü önce,
  3) trend döndü: kapanış 50 günlük ortalamanın üstünde ve ortalama 10 gün öncesine göre yükseliyor,
  4) kırılım: kapanış önceki 20 günün en yükseğini aşıyor (son 20 günde aynı sinyal yoksa),
  5) endeksten güçlü: son 21 günün getirisi piyasa endeksininkinden yüksek,
  6) zirve yapmamış: kapanış 250 günlük en yükseğin en az %15 altında.
Plan: giriş bölgesi [kırılan seviye, kapanış + 0,25 ATR]; stop = son 20 günün en düşüğü − 0,25 ATR, risk %2–%15; hedef 3R, en çok 40 gün;
evren, günde en çok 5 sinyal (en küçük stop) ve canlı portföy düzeni chochlab ile aynı.
Seçenekler (iki piyasa ayrı): d30 (asıl, D = %30), d25 ve d35 (komşular), choch (karşılaştırma: bugünkü radar, dipten CHoCH 3R).
Kabul, iki ayrı basamak:
  STRATEJİ (asıl listeye yeni kurulum; ayrı PR ve kullanıcı onayı): chochlab.judge ile aynı şart — en az 150 işlem; ort. R >= +0,20;
    yıllık >= %10; getiri/düşüş >= 0,7; yılların >= %60'ı ve iki yarı pozitif; komşular ort. R >= +0,10.
  RADAR (deneysel listede "yükselişi onaylı" ayrı işaret; asıl öneriler değişmez): en az 150 işlem; ort. R >= choch + 0,05 ve >= +0,20;
    yılların >= %60'ı ve iki yarı pozitif; iki komşunun da ort. R'si >= choch.
Geçmezse uygulamada değişiklik yok.
"""
import json
import os
import time
from pathlib import Path

import pandas as pd

from . import chochlab, paper
from . import history as hist
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "toparlanmalab_test.json"
DEPTHS = {"d30": 0.30, "d25": 0.25, "d35": 0.35}
LOW_WINDOW, HIGH_WINDOW, MIN_LOW_AGE, NOT_PEAK, REPEAT = 90, 250, 20, 0.85, 20


def signals(b: pd.DataFrame, index_close: pd.Series, depth: float) -> pd.DataFrame:
    """b: tarih sıralı open/high/low/close/volume; index_close: tarih indeksli piyasa endeksi. Her satır bir sinyal günü."""
    b = b.reset_index(drop=True)
    c, h, lo, pc = b["close"], b["high"], b["low"], b["close"].shift()
    atr = pd.concat([h - lo, (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1).rolling(14, min_periods=14).mean()
    top = h.rolling(HIGH_WINDOW, min_periods=120).max()
    bottom = lo.rolling(LOW_WINDOW, min_periods=60).min()
    recent = lo.rolling(MIN_LOW_AGE).min()
    sma = c.rolling(50, min_periods=50).mean()
    level = h.shift().rolling(20, min_periods=20).max()
    idx = index_close.reindex(pd.DatetimeIndex(b["date"]), method="ffill").reset_index(drop=True)
    cond = ((bottom <= (1 - depth) * top) & (recent > bottom)  # dip son 20 günde değil
            & (c > sma) & (sma > sma.shift(10)) & (c > level)
            & (c / c.shift(21) > idx / idx.shift(21)) & (c <= NOT_PEAK * top))
    first = cond & ~cond.shift(fill_value=False).rolling(REPEAT, min_periods=1).max().astype(bool)
    stop = recent - 0.25 * atr
    risk = (c - stop) / c
    ok = first & (risk >= chochlab.RISK_MIN) & (risk <= chochlab.RISK_MAX) & atr.notna()
    out = pd.DataFrame({"date": b["date"], "close": c, "entry_low": level, "entry_high": c + 0.25 * atr, "stop": stop, "atr": atr,
                        "risk_pct": risk, "dip": True, "dv": (c * b["volume"]).rolling(20, min_periods=20).mean()})
    return out[ok].copy()


def build(prices: pd.DataFrame, market: str) -> dict[str, pd.DataFrame]:
    """Seçenek -> sinyaller; evren ve likidite chochlab.build ile aynı."""
    is_bist = prices["yf_symbol"].str.endswith(".IS")
    px = prices[is_bist if market == "BIST" else ~is_bist]
    px = px[~px["yf_symbol"].str.startswith("^") & ~px["yf_symbol"].str.contains("=X", regex=False)]
    index_close = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index()
    bad, (min_px, min_dv) = paper.anomalies(prices, market), chochlab.LIQ[market]
    parts: dict[str, list] = {k: [] for k in DEPTHS}
    for yf, g in px.groupby("yf_symbol"):
        if yf in bad or len(g) < 200 or yf == paper.MAIN_INDEX[market]:
            continue
        g = g.sort_values("date")
        for key, depth in DEPTHS.items():
            s = signals(g, index_close, depth)
            s = s[(s["close"] >= min_px) & (s["dv"] >= min_dv)]
            if len(s):
                parts[key].append(s.assign(yf=yf, symbol=yf.removesuffix(".IS")))
    return {k: pd.concat(v, ignore_index=True) if v else pd.DataFrame() for k, v in parts.items()}


def judge(rows: dict[str, dict]) -> dict:
    p, base = rows["d30"], rows["choch"]
    # strateji şartı chochlab.judge'ın aynısı: asıl seçenek ve iki komşu onun adlarıyla verilir
    strategy = chochlab.judge({"dip_rr3": p, "dip_rr2": rows["d25"], "dip_rr4": rows["d35"]})
    r = lambda k: rows[k]["avg_r"] if rows[k]["avg_r"] is not None else -9  # noqa: E731
    ys = p["years"]
    radar = {
        "islem>=150": p["trades"] >= 150,
        "ort_R>=choch+0.05": r("d30") >= r("choch") + 0.05,
        "ort_R>=0.20": r("d30") >= 0.20,
        "yillarin_%60_pozitif": sum(v > 0 for v in ys.values()) / max(len(ys), 1) >= 0.6,
        "iki_yarida_pozitif": chochlab.compound(ys, lambda y: y <= "2022") > 0 and chochlab.compound(ys, lambda y: y > "2022") > 0,
        "komsular>=choch": r("d25") >= r("choch") and r("d35") >= r("choch"),
    }
    radar = {k: bool(v) for k, v in radar.items()}
    return {"strategy": strategy, "radar": {"checks": radar, "pass": all(radar.values())}, "choch_avg_r": base["avg_r"]}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        raws = {**build(prices, market), "choch": chochlab.build(prices, market)}
        kw = paper._sim_kwargs(market, smap)
        rows = {}
        for key, raw in raws.items():
            sig = chochlab.make_sig(raw, 3.0, True)
            rows[key] = r = summary(paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **kw))
            print(f"{market} {key:6} sinyal {int(raw['dip'].sum()):6}  yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
                  f"işlem {r['trades']:4}  ort. {r['avg_r']}R  [{time.time() - t0:.0f} sn]", flush=True)
        j = judge(rows)
        years = pd.DataFrame({k: r["years"] for k, r in rows.items()})
        print(years.to_string(float_format=lambda v: f"{v:.1f}"))
        for step, name in (("strategy", "STRATEJİ"), ("radar", "RADAR")):
            print(f"{market} {name}: {'GEÇTİ' if j[step]['pass'] else 'GEÇMEDİ'} {j[step]['checks']}", flush=True)
        out["markets"][market] = {"variants": rows, "judge": j}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
