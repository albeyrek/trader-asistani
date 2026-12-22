"""Stopa (yerel dibe) yakın alım: bugünkü adayı daha aşağıdan almak ya da ara dibinden dönen hisseyi toplamak daha mı kârlı?

python -m scanner.yakinlab        (bulutta: .github/workflows/analyst.yml, modül "yakinlab")

Kullanıcı gözlemi: öneriler tepeye yakın geliyor, stopa kadar düşüş büyük; stopa yakın alınsa kayıp küçük, kazanç oranı büyük olur.
Karşı risk: güçlü hisse çoğu zaman o kadar geri gelmez (en iyi işlemler kaçar), gelen ise zayıfladığı için gelmiş olabilir.

BÖLÜM A, aynı adaylar, daha aşağıdan emir. Planlanan giriş E = bölgenin ortası, S = planın stopu.
  Emir üst sınırı L = S + f x (E - S); stop, hedef, çıkış kuralı, aday seçimi ve portföy düzeni aynen canlıdaki gibi.
  y50 (asıl; f = 0,50), y35 ve y65 (komşular; f = 0,35 / 0,65): emir 10 iş günü bekler. y50_5 (bilgi): 5 gün bekler (bugünkü süre).
  Kabul (piyasa başına; abdlab.passes, erkenlab ile aynı sıkı şart): y50 bugünküne göre yıllık getiri >= +3 puan; getiri/düşüş oranı
  yüksek; en büyük düşüş en çok 2 puan kötü; yılların >= %60'ında iyi; iki yarıda da iyi; en iyi yıl çıkınca da iyi; y35 ve y65 ilk dört
  şartı geçer. Geçerse canlı giriş bölgesi değişikliği ayrı PR ve kullanıcı onayıyla.
  Bilgi: bugünkü işlemler, fiyatı 10 iş günü içinde y50 seviyesine dönenler ve dönmeyenler diye ayrılıp ortalama R'leri yazılır.

BÖLÜM B, yeni liste: yükselen hissede ara dipten dönüş ("ara dip"). Sinyal günü kapanışında, yalnızca o güne kadarki veriyle:
  1) ana trend yukarı: kapanış ve 50 günlük ortalama 200 günlük ortalamanın üstünde, 200 günlük ortalama 20 gün öncesine göre yüksek,
  2) geri çekilme: son 5 günün dibi, son 40 günün zirvesinden en az G ATR aşağıda (d3 asıl G = 3; d2 ve d4 komşular),
  3) yerel dip: o dip son 20 günün en düşüğü ve bugün oluşmamış,
  4) dönüş: kapanış dünün en yükseğinin üstünde ve gün yeşil (son 10 günde aynı sinyal yoksa),
  5) stopa yakın: kapanış dibin en çok 1,5 ATR üstünde.
  Plan: giriş bölgesi [dip ile kapanışın ortası, kapanış + 0,25 ATR]; stop = dip - 0,25 ATR (risk %2-%15); hedef 3R, en çok 40 gün; evren,
  günde en çok 5 sinyal ve portföy düzeni chochlab ile aynı.
  Kabul, iki basamak. STRATEJİ (asıl listeye ekleme; ayrı PR ve kullanıcı onayı): chochlab.judge aynen (>= 150 işlem; ort. R >= +0,20;
  yıllık >= %10; oran >= 0,7; yılların >= %60'ı ve iki yarı pozitif; komşular ort. R >= +0,10).
  RADAR (uygulamada deneysel, ayrı "ara dip" listesi): >= 150 işlem; ort. R >= +0,20; en büyük düşüş %-25'ten iyi; yılların >= %60'ı ve iki
  yarı pozitif; iki komşu ort. R >= +0,15.
Hiçbiri geçmezse canlıda ve uygulamada değişiklik yok.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import chochlab, featlab, paper, squeeze
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .abdlab import passes
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "yakinlab_test.json"
NEAR = {"y50": (0.50, 10), "y35": (0.35, 10), "y65": (0.65, 10), "y50_5": (0.50, 5)}
PULLBACK = {"d3": 3.0, "d2": 2.0, "d4": 4.0}
NEAR_ATR, REPEAT = 1.5, 10


# ------------------------------------------------------------------ A: aynı aday, daha aşağıdan emir

def limit_price(sig: pd.DataFrame, f: float) -> pd.Series:
    middle = (sig["entry_low"] + sig["entry_high"]) / 2
    return sig["stop"] + f * (middle - sig["stop"])


def nearer(sig: pd.DataFrame, f: float) -> pd.DataFrame:
    """Giriş bölgesini stopa yaklaştırır; bölgenin altı stopun hemen üstüdür (stopun altında açılan gün alınmaz)."""
    return sig.assign(entry_low=limit_price(sig, 0.05), entry_high=limit_price(sig, f))


def returned(closed: list[dict], sig: pd.DataFrame, prices: pd.DataFrame, f: float = 0.50, days: int = 10) -> dict:
    """Bugünkü kapanan işlemler: sinyalden sonraki `days` iş gününde fiyat y50 seviyesine indi mi, ortalama R'si ne?"""
    lows = {s: g.set_index("date")["low"].sort_index() for s, g in prices[prices["yf_symbol"].isin(sig["yf"])].groupby("yf_symbol")}
    s = sig.assign(limit=limit_price(sig, f)).sort_values("date")
    by_sym = {k: g for k, g in s.groupby("symbol")}
    groups: dict[str, list[float]] = {"dondu": [], "donmedi": []}
    for c in closed:
        g = by_sym.get(c["symbol"])
        g = g[g["date"] < pd.Timestamp(c["entry_date"])] if g is not None else None
        if g is None or g.empty:
            continue
        last = g.iloc[-1]
        after = lows[last["yf"]]
        after = after[after.index > last["date"]].iloc[:days]
        groups["dondu" if len(after) and after.min() <= last["limit"] else "donmedi"].append(c["r"])
    return {k: {"n": len(v), "avg_r": round(float(np.mean(v)), 3) if v else None, "hit": round(float(np.mean(np.array(v) > 0)), 3) if v else None}
            for k, v in groups.items()}


# ------------------------------------------------------------------ B: ara dipten dönüş

def pullback_signals(b: pd.DataFrame, depth_atr: float) -> pd.DataFrame:
    """b: tarih sıralı open/high/low/close/volume. Her satır bir ara dip dönüşü günü."""
    b = b.reset_index(drop=True)
    c, h, lo, pc = b["close"], b["high"], b["low"], b["close"].shift()
    atr = pd.concat([h - lo, (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1).rolling(14, min_periods=14).mean()
    s50, s200 = c.rolling(50, min_periods=50).mean(), c.rolling(200, min_periods=200).mean()
    dip = lo.rolling(5, min_periods=5).min()
    cond = ((c > s200) & (s50 > s200) & (s200 > s200.shift(20))
            & (h.rolling(40, min_periods=40).max() - dip >= depth_atr * atr)
            & (dip <= lo.rolling(20, min_periods=20).min()) & (lo > dip)
            & (c > h.shift()) & (c > b["open"]) & (c - dip <= NEAR_ATR * atr))
    first = cond & ~cond.shift(fill_value=False).rolling(REPEAT, min_periods=1).max().astype(bool)
    stop = dip - 0.25 * atr
    risk = (c - stop) / c
    ok = first & (risk >= chochlab.RISK_MIN) & (risk <= chochlab.RISK_MAX) & atr.notna()
    out = pd.DataFrame({"date": b["date"], "close": c, "entry_low": (dip + c) / 2, "entry_high": c + 0.25 * atr, "stop": stop, "atr": atr,
                        "risk_pct": risk, "dip": True, "dv": (c * b["volume"]).rolling(20, min_periods=20).mean()})
    return out[ok].copy()


def build(prices: pd.DataFrame, market: str) -> dict[str, pd.DataFrame]:
    """Seçenek -> sinyaller; evren ve likidite chochlab.build ile aynı."""
    is_bist = prices["yf_symbol"].str.endswith(".IS")
    px = prices[is_bist if market == "BIST" else ~is_bist]
    px = px[~px["yf_symbol"].str.startswith("^") & ~px["yf_symbol"].str.contains("=X", regex=False)]
    bad, (min_px, min_dv) = paper.anomalies(prices, market), chochlab.LIQ[market]
    parts: dict[str, list] = {k: [] for k in PULLBACK}
    for yf, g in px.groupby("yf_symbol"):
        if yf in bad or len(g) < 260 or yf == paper.MAIN_INDEX[market]:
            continue
        g = g.sort_values("date")
        for key, depth in PULLBACK.items():
            s = pullback_signals(g, depth)
            s = s[(s["close"] >= min_px) & (s["dv"] >= min_dv)]
            if len(s):
                parts[key].append(s.assign(yf=yf, symbol=yf.removesuffix(".IS")))
    return {k: pd.concat(v, ignore_index=True) if v else pd.DataFrame() for k, v in parts.items()}


# ------------------------------------------------------------------ karar

def judge_near(rows: dict[str, dict]) -> dict:
    checks = {k: passes(rows[k], rows["simdiki"]) for k in NEAR}
    return {"checks": checks, "pass": bool(checks["y50"]["all"] and checks["y35"]["first4"] and checks["y65"]["first4"])}


def judge_pullback(rows: dict[str, dict]) -> dict:
    p, ys = rows["d3"], rows["d3"]["years"]
    r = lambda k: rows[k]["avg_r"] if rows[k]["avg_r"] is not None else -9  # noqa: E731
    radar = {
        "islem>=150": p["trades"] >= 150, "ort_R>=0.20": r("d3") >= 0.20, "dusus>-25": p["max_dd"] > -25,
        "yillarin_%60_pozitif": sum(v > 0 for v in ys.values()) / max(len(ys), 1) >= 0.6,
        "iki_yarida_pozitif": chochlab.compound(ys, lambda y: y <= "2022") > 0 and chochlab.compound(ys, lambda y: y > "2022") > 0,
        "komsular_ort_R>=0.15": r("d2") >= 0.15 and r("d4") >= 0.15,
    }
    radar = {k: bool(v) for k, v in radar.items()}
    return {"strategy": chochlab.judge({"dip_rr3": p, "dip_rr2": rows["d2"], "dip_rr4": rows["d4"]}),
            "radar": {"checks": radar, "pass": all(radar.values())}}


def _line(market: str, key: str, r: dict, extra: str, t0: float) -> str:
    return (f"{market} {key:8} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  işlem {r['trades']:4}  ort. {r['avg_r']}R  "
            f"kazanan %{r['hit'] * 100:.0f}  {extra}  [{time.time() - t0:.0f} sn]")


def _run(sig: pd.DataFrame, prices: pd.DataFrame, market: str, kw: dict, **extra) -> tuple[dict, list[dict]]:
    res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, max_closed=10**6, **kw, **extra)
    row, closed = summary(res), res["closed"]
    row["hit"] = round(float(np.mean([c["r"] > 0 for c in closed])), 3) if closed else 0.0
    row["loss_pct"] = round(float(np.median([c["pnl_pct"] for c in closed if c["r"] <= 0] or [0])), 2)  # kaybedenlerin ortanca kaybı %
    return row, closed


def main() -> None:
    t0 = time.time()
    prices, _ = paper.backtest_signals()
    sq = make_squeeze("e30")
    sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)

    def live(g, m):  # canlı düzen: eşit puanda sabit sıra, ABD'de sıkışma önceliği
        g = tiebreak(g, m)
        return sq(g, prices) if m == "US" else g

    prices, inputs = paper.backtest_signals(adjust=live)
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        kw = paper._sim_kwargs(market, smap)
        sig = inputs[market][0]
        rows = {}
        rows["simdiki"], closed = _run(sig, prices, market, kw)
        print(_line(market, "simdiki", rows["simdiki"], f"ortanca kayıp %{rows['simdiki']['loss_pct']}", t0), flush=True)
        for key, (f, days) in NEAR.items():
            rows[key], _ = _run(nearer(sig, f), prices, market, kw, entry_days=days)
            print(_line(market, key, rows[key], f"ortanca kayıp %{rows[key]['loss_pct']}", t0), flush=True)
        back = returned(closed, sig, prices)
        print(f"{market} bugünkü işlemler: y50 seviyesine 10 günde dönen {back['dondu']}, dönmeyen {back['donmedi']}", flush=True)
        near = judge_near(rows)
        print(pd.DataFrame({k: r["years"] for k, r in rows.items()}).to_string(float_format=lambda v: f"{v:.1f}"))
        print(f"{market} A (stopa yakın emir): {'GEÇTİ' if near['pass'] else 'GEÇMEDİ'} {near['checks']}", flush=True)

        dips = {}
        for key, raw in build(prices, market).items():
            dips[key], _ = _run(chochlab.make_sig(raw, 3.0, True), prices, market, kw)
            print(_line(market, key, dips[key], f"sinyal {len(raw)}, ortanca stop uzaklığı %{raw['risk_pct'].median() * 100:.1f}", t0), flush=True)
        pull = judge_pullback(dips)
        print(pd.DataFrame({k: r["years"] for k, r in dips.items()}).to_string(float_format=lambda v: f"{v:.1f}"))
        for step, name in (("strategy", "STRATEJİ"), ("radar", "RADAR")):
            print(f"{market} B (ara dip) {name}: {'GEÇTİ' if pull[step]['pass'] else 'GEÇMEDİ'} {pull[step]['checks']}", flush=True)
        out["markets"][market] = {"variants": {**rows, **dips}, "returned": back, "near": near, "pullback": pull}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
