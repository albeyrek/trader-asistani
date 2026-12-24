"""Salınan hissede bant konumu: tepede olanı eleme (A) ve salınanı bandın dibinden alma (B).

python -m scanner.bantlab [BIST] [US]        (bulutta: .github/workflows/analyst.yml, modül "bantlab")

Kullanıcı gözlemi (24 Aralık 2026, BIMAS): önerilen hisse belli bir bantta inip çıkıyor ve bandın tepesinde öneriliyor; dibinde alınmalı.
Tanımlar (yalnızca o günün kapanışına kadar, 40 iş günü): konum = (kapanış - en düşük) / (en yüksek - en düşük); verim = |40 günlük değişim| / günlük
değişimlerin mutlak toplamı (1 = dümdüz trend, 0 = yönsüz salınım). SALINAN: verim <= 0,15.
KEŞİF NOTU: eşikler yalnızca 2018-2022 adaylarına bakılarak seçildi (BIST'te salınan + üst çeyrek ~0,53R, bütün adaylar 0,74R; aynı yerdeki trendli
hisseler 0,77R ve üstü). 2023 ve sonrasına bakılmadı: doğrulama dönemi odur.

A) ELEME: salınan ve konum >= 0,75 olan aday listeye alınmaz. e75 (asıl); komşular e70 (konum >= 0,70) ve e80 (>= 0,80).
   Bugünkü düzene (BIST: model sıralaması; ABD: kural + sıkışma) karşı 20 eşli tekrar. Kural adayların küçük bir kısmına dokunduğu için getiri eşiği
   +3 değil +1 puandır; karşılığında hiç bakılmamış dönemde doğrulama şarttır. Kabul (hepsi):
   1) ortanca yıllık fark >= +1 puan ve >= 14 tekrarda iyi      2) ortanca en büyük düşüş en çok 1 puan kötü
   3) 2023 ve sonrasında ortanca birleşik getiri farkı >= 0       4) 2023 ve sonrasındaki adaylarda elenenlerin ort. R'si kalanlardan >= 0,10 düşük
   5) iki komşu da >= 14 tekrarda iyi
   Geçerse canlı süzgece eklenmesi ayrı PR ve kullanıcı onayıyla.
B) BANT DİBİ (yeni liste): salınan hisse; konum <= 0,25 iken dönüş günü (kapanış dünün en yükseğinin üstünde ve yeşil); ana trend çökmüyor (kapanış >
   200 günlük ortalamanın %95'i); bant genişliği %10-%40; son 10 günde aynı sinyal yok. Giriş bölgesi [bant dibi ile kapanışın ortası, kapanış + 0,25
   ATR]; stop = bant dibi - 0,25 ATR (risk %2-%15); hedef bandın %90'ı, en çok 40 gün; ödül/risk >= 1,5. Günde en çok 5 (en yüksek ödül/risk).
   d25 (asıl); komşular d20 ve d30. Kabul (tekrarların ortancası; önceki deneysel liste şartlarının aynısı): >= 150 işlem; ort. R >= +0,20; en büyük
   düşüş %-25'ten iyi; 2022 ve öncesi ile 2023 ve sonrası pozitif; komşular ort. R >= +0,15. Geçerse uygulamada deneysel ayrı liste önerilir.
İki piyasa ayrı. Hiçbiri geçmezse canlıda değişiklik yok.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import chochlab, exits, featlab, learn, paper, research, squeeze
from . import history as hist
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .assistant import REGIME_LIMITS
from .config import DATA_DIR
from .drawdown import summary
from .liverank import walk_forward_scores
from .modelportfoylab import NEED, REPEATS, fast_paper, halves, perturb

OUT_FILE = DATA_DIR / "model" / "bantlab_test.json"
WINDOW, SWING, CONFIRM = 40, 0.15, pd.Timestamp("2023-01-01")
DROP_AT = {"e75": 0.75, "e70": 0.70, "e80": 0.80}
BUY_AT = {"d25": 0.25, "d20": 0.20, "d30": 0.30}
REPEAT, MIN_RR, WIDTH = 10, 1.5, (0.10, 0.40)


def band(b: pd.DataFrame) -> pd.DataFrame:
    """b: tarih sıralı open/high/low/close. konum, verim ve bant sınırları."""
    c = b["close"]
    hi, lo = b["high"].rolling(WINDOW, min_periods=WINDOW).max(), b["low"].rolling(WINDOW, min_periods=WINDOW).min()
    path = c.diff().abs().rolling(WINDOW, min_periods=WINDOW).sum()
    return pd.DataFrame({"date": b["date"], "tepe": hi, "dip_": lo, "konum": (c - lo) / (hi - lo).where(hi > lo), "verim": (c - c.shift(WINDOW)).abs() / path.where(path > 0)})


def last_band(daily: pd.DataFrame) -> dict | None:
    """Uygulamadaki bilgi: hissenin 40 günlük bandı, içindeki yeri (%) ve yönsüz salınıp salınmadığı."""
    if len(daily) <= WINDOW:
        return None
    x = band(daily.sort_values("date").tail(WINDOW + 1).reset_index(drop=True)).iloc[-1]
    if not (np.isfinite(x["konum"]) and np.isfinite(x["verim"])):
        return None
    return {"low": round(float(x["dip_"]), 4), "high": round(float(x["tepe"]), 4), "pos_pct": round(float(x["konum"]) * 100), "swinging": bool(x["verim"] <= SWING)}


def features(prices: pd.DataFrame, symbols) -> pd.DataFrame:
    parts = [band(g.sort_values("date")).assign(yf_symbol=yf)[["yf_symbol", "date", "konum", "verim"]]
             for yf, g in prices[prices["yf_symbol"].isin(set(symbols))].groupby("yf_symbol")]
    return pd.concat(parts, ignore_index=True)


def swinging_top(d: pd.DataFrame, at: float) -> pd.Series:
    return (d["verim"] <= SWING) & (d["konum"] >= at)


def bottom_signals(b: pd.DataFrame, at: float) -> pd.DataFrame:
    b = b.reset_index(drop=True)
    c, h, lo, pc = b["close"], b["high"], b["low"], b["close"].shift()
    atr = pd.concat([h - lo, (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1).rolling(14, min_periods=14).mean()
    x = band(b)
    width = x["tepe"] / x["dip_"] - 1
    entry_high, stop = c + 0.25 * atr, x["dip_"] - 0.25 * atr
    target = x["dip_"] + 0.9 * (x["tepe"] - x["dip_"])
    risk, rr = (c - stop) / c, (target - entry_high) / (entry_high - stop)
    cond = ((x["verim"] <= SWING) & (x["konum"] <= at) & (c > h.shift()) & (c > b["open"]) & (c > 0.95 * c.rolling(200, min_periods=200).mean())
            & width.between(*WIDTH) & (rr >= MIN_RR))
    first = cond & ~cond.shift(fill_value=False).rolling(REPEAT, min_periods=1).max().astype(bool)
    ok = first & (risk >= chochlab.RISK_MIN) & (risk <= chochlab.RISK_MAX)
    out = pd.DataFrame({"date": b["date"], "close": c, "entry_low": (x["dip_"] + c) / 2, "entry_high": entry_high, "stop": stop, "target": target, "atr": atr,
                        "rr": rr, "dv": (c * b["volume"]).rolling(20, min_periods=20).mean()})
    return out[ok].copy()


def build(prices: pd.DataFrame, market: str) -> dict[str, pd.DataFrame]:
    """Evren ve likidite chochlab.build ile aynı."""
    is_bist = prices["yf_symbol"].str.endswith(".IS")
    px = prices[(is_bist if market == "BIST" else ~is_bist) & ~prices["yf_symbol"].str.startswith("^") & ~prices["yf_symbol"].str.contains("=X", regex=False)]
    bad, (min_px, min_dv) = paper.anomalies(prices, market), chochlab.LIQ[market]
    parts: dict[str, list] = {k: [] for k in BUY_AT}
    for yf, g in px.groupby("yf_symbol"):
        if yf in bad or len(g) < 260 or yf == paper.MAIN_INDEX[market]:
            continue
        g = g.sort_values("date")
        for key, at in BUY_AT.items():
            s = bottom_signals(g, at)
            s = s[(s["close"] >= min_px) & (s["dv"] >= min_dv)]
            if len(s):
                parts[key].append(s.assign(yf=yf, symbol=yf.removesuffix(".IS")))
    empty = pd.DataFrame(columns=["date", "yf", "symbol", "entry_low", "entry_high", "stop", "target", "atr", "rr"])
    return {k: pd.concat(v, ignore_index=True) if v else empty for k, v in parts.items()}


def to_signals(raw: pd.DataFrame, scale: pd.Series) -> pd.DataFrame:
    s = raw.sort_values(["date", "rr", "symbol"], ascending=[True, False, True]).groupby("date").head(chochlab.PER_DAY)
    known = np.asarray(scale.asof(pd.DatetimeIndex(s["date"])), dtype=float) if len(s) else np.array([])
    rule = {"name": "bant", "target": "plan", "hold": 40}
    return pd.DataFrame({"date": s["date"], "symbol": s["symbol"], "yf": s["yf"], "entry_low": s["entry_low"], "entry_high": s["entry_high"], "stop": s["stop"],
                         "target1": s["target"], "atr": s["atr"], "exit_rule": [rule] * len(s), "risk_scale": np.nan_to_num(known, nan=1.0), "regime": ""})


def groups(d: pd.DataFrame) -> list[dict]:
    """Adayların sonucu: salınan + üst bant (elenen), salınan + diğer, salınmayan + üst bant, kalan; keşif ve doğrulama dönemi ayrı."""
    swing, top = d["verim"] <= SWING, d["konum"] >= DROP_AT["e75"]
    kind = np.select([swing & top, swing, top], ["salınan-tepede", "salınan-diğer", "trendli-tepede"], "trendli-diğer")
    out = []
    for period, part in (("2018-2022 (keşif)", d["date"] < CONFIRM), ("2023+ (doğrulama)", d["date"] >= CONFIRM)):
        for k, g in d[part].groupby(kind[part.to_numpy()]):
            out.append({"dönem": period, "tür": k, "n": int(len(g)), "ort_R": round(float(g["r_rule"].mean()), 3), "kazanan_%": round(float((g["r_rule"] > 0).mean() * 100), 1)})
    return out


def decide_drop(pairs: list[dict], d: pd.DataFrame) -> dict:
    diff = lambda k: np.array([p[k]["cagr"] - p["simdiki"]["cagr"] for p in pairs])  # noqa: E731
    dd = float(np.median([p["e75"]["max_dd"] - p["simdiki"]["max_dd"] for p in pairs]))
    late = float(np.median([halves(p["e75"]["years"])[1] - halves(p["simdiki"]["years"])[1] for p in pairs]))
    new = d[d["date"] >= CONFIRM]
    cut = swinging_top(new, DROP_AT["e75"])
    gap = float(new.loc[cut, "r_rule"].mean() - new.loc[~cut, "r_rule"].mean()) if cut.any() else 0.0
    wins = {k: int((diff(k) > 0).sum()) for k in DROP_AT}
    checks = {"ortanca>=+1": float(np.median(diff("e75"))) >= 1.0, "kazanan>=14": wins["e75"] >= NEED, "dusus": dd >= -1.0, "2023+_portfoy": late >= 0,
              "2023+_elenen_kotu": gap <= -0.10, "komsular>=14": wins["e70"] >= NEED and wins["e80"] >= NEED}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"median_diff": round(float(np.median(diff("e75"))), 2), "wins": wins, "median_dd_diff": round(dd, 2), "late_diff": round(late, 1),
            "late_gap_R": round(gap, 3), "late_dropped": int(cut.sum()), "checks": checks, "pass": all(checks.values())}


def decide_bottom(pairs: list[dict]) -> dict:
    med = lambda k, f: float(np.median([p[k][f] if p[k][f] is not None else -9 for p in pairs]))  # noqa: E731
    parts = np.median([halves(p["d25"]["years"]) for p in pairs], axis=0)
    checks = {"islem>=150": med("d25", "trades") >= 150, "ort_R>=0.20": med("d25", "avg_r") >= 0.20, "dusus>-25": med("d25", "max_dd") > -25,
              "iki_donem_pozitif": bool((parts > 0).all()), "komsular_ort_R>=0.15": min(med("d20", "avg_r"), med("d30", "avg_r")) >= 0.15}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")
    prices = hist.load_long()
    fast_paper(prices)
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else {}
    port_map, sec_map, sq = paper._sector_map(), research.sector_map(), make_squeeze("e30")
    if "US" in markets:
        sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in markets:
        syms = samples.loc[samples["market"] == market, "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: sec_map[s] for s in syms if s in sec_map})
        rule = research.selected_rule(market, rep)
        feats = features(prices, syms)
        d, _ = research.dataset(market, samples, trades, secs, rule)
        d = d[d["live"] & (d["date"] >= paper.BACKTEST_START)].merge(feats, on=["yf_symbol", "date"], how="left").dropna(subset=["konum", "verim"])
        table = groups(d)
        print(f"== {market} [{time.time() - t0:.0f} sn]")
        print(pd.DataFrame(table).to_string(index=False), flush=True)
        scores = walk_forward_scores(samples, trades, secs, rule) if market == "BIST" else None
        first = scores["date"].min() if market == "BIST" else pd.Timestamp(paper.BACKTEST_START)
        last = scores["date"].max() if market == "BIST" else prices["date"].max()
        raws, kw, pairs = build(prices, market), paper._sim_kwargs(market, port_map), []
        for seed in range(REPEATS + 1):
            row, info = {}, {}
            for key in ("simdiki", *DROP_AT):
                def adjust(g, m, seed=seed, key=key, info=info):
                    if m != market:
                        return g.iloc[:0]
                    if market == "BIST":
                        g = g.merge(scores, on=["yf_symbol", "date"], how="inner")
                    info["dropped"], info["start"] = perturb(sorted(set(g["yf_symbol"])), seed, first)
                    info["scale"] = g.drop_duplicates("date").set_index("date")["regime"].sort_index().map(lambda r: REGIME_LIMITS[r][1])
                    g = tiebreak(g[~g["yf_symbol"].isin(info["dropped"])], m)
                    g = g.assign(quality=g["pred"]) if market == "BIST" else sq(g, prices)
                    if key in DROP_AT:
                        g = g.merge(feats, on=["yf_symbol", "date"], how="left")
                        g = g[~swinging_top(g, DROP_AT[key])]
                    return g

                _, inputs = paper.backtest_signals(adjust=adjust)
                row[key] = summary(paper.simulate(inputs[market][0], prices, market, start=info["start"].date().isoformat(), **kw))
            for key, raw in raws.items():
                left = raw[~raw["yf"].isin(info["dropped"]) & (raw["date"] >= info["start"]) & (raw["date"] <= last)]
                row[key] = summary(paper.simulate(to_signals(left, info["scale"]), prices, market, start=info["start"].date().isoformat(), **kw))
            pairs.append(row)
            print(f"{market} {seed:2}: " + "  ".join(f"{k} %{r['cagr']:.1f}/%{r['max_dd']:.0f}/{r['avg_r']}R/{r['trades']}" for k, r in row.items()) + f"  [{time.time() - t0:.0f} sn]", flush=True)
        reps = pairs[1:]
        for k in reps[0]:
            g = lambda f, k=k: float(np.median([p[k][f] for p in reps]))  # noqa: E731
            print(f"{market} ortanca {k:8} yıllık %{g('cagr'):5.1f}  düşüş %{g('max_dd'):6.1f}  ort. {g('avg_r'):.2f}R  işlem {g('trades'):.0f}")
        j = {"eleme": decide_drop(reps, d), "bant_dibi": decide_bottom(reps)}
        for k, v in j.items():
            print(f"{market} {k.upper()}: {'GEÇTİ' if v['pass'] else 'GEÇMEDİ'} {v}", flush=True)
        out["markets"][market] = {"variants": pairs[0], "repeats": reps, "groups": table, "decision": j}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
