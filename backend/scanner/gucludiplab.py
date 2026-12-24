"""Güçlü hissenin ara dibi: önce güçlü hisseyi seç, sonra yalnızca onun yerel dipten dönüşünü al.

python -m scanner.gucludiplab [BIST] [US]        (bulutta: .github/workflows/analyst.yml, modül "gucludiplab")

Kullanıcı fikri (23 Aralık 2026): öneriler tepeye yakın; bütün hisselerin dönüşüne bakınca zayıflar düşmeye devam edip ortalamayı bozuyor. Güçlü
hisseler bulunup onların dönüşü yakalanmalı. 22 Aralık'taki "ara dip" testi (yakinlab d3) bunu ölçmedi: her gün stopu en yakın 5 hisseyi aldı.
Dönüş tanımı yakinlab d3 ile AYNEN aynı (yükselen ana trend, 40 günlük zirveden >= 3 ATR geri çekilme, 20 günün dibi, dönüş günü, dibe <= 1,5
ATR; stop dibin 0,25 ATR altı). Eklenen iki şey:
  güç = geri çekilmeden önceki momentum: 126 gün öncesinden 21 gün öncesine getirinin o gün aynı piyasadaki bütün hisseler içindeki yüzdeliği
  seçim: güç >= eşik olanlardan her gün en GÜÇLÜ 5 hisse
Eşik: g80 (asıl, en güçlü %20), komşular g70 ve g90. Çıkış: canlıdaki yıl yıl çıkış kuralı ("plan" hedefi 3R); pozisyon çarpanı piyasa rejiminden.
Düzenler: simdiki (canlıdaki: BIST'te model sıralaması, ABD'de kural + sıkışma), tek (yalnız güçlü dip), karma (simdiki + güçlü dip aynı portföyde).
20 eşli tekrar (modelportfoylab.perturb); BIST Temmuz 2019'dan, ABD 2018'den. İki piyasa ayrı.
Kabul:
  ASIL LİSTE (karma g80, simdiki'ye karşı; hepsi): ortanca yıllık fark >= +3 puan; >= 14 tekrarda iyi; ortanca düşüş en çok 2 puan kötü; 2022 ve
    öncesi ile 2023 ve sonrasında ortanca fark ayrı ayrı >= 0; karma g70 ve g90 da >= 14 tekrarda simdiki'den iyi. Ayrı PR ve kullanıcı onayı.
  YERİNE GEÇME (tek g80, simdiki'ye karşı; hepsi): aynı beş şart (komşular tek g70 ve g90). Ayrı PR ve kullanıcı onayı.
  RADAR (uygulamada deneysel ayrı liste; tek g80, tekrarların ortancası; hepsi): >= 150 işlem; ort. R >= +0,20; en büyük düşüş %-25'ten iyi; iki
    dönemde de getiri pozitif; komşular ort. R >= +0,15. (yakinlab RADAR şartının aynısı.)
Bilgi (karar dayanağı değil): (1) dönüş sinyallerinin 20 günlük endeks üstü getirisi, güç beşte birliklerine göre: güç gerçekten ayırıyor mu?
  (2) bugünkü adayların sonucu, 52 hafta zirvesine uzaklığa göre: tepeye yakın olanlar gerçekten daha mı kötü?
Hiçbiri geçmezse canlıda ve uygulamada değişiklik yok.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import chochlab, exits, featlab, learn, paper, research, squeeze, yakinlab
from . import history as hist
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .assistant import REGIME_LIMITS
from .config import DATA_DIR
from .drawdown import summary
from .modelportfoylab import NEED, REPEATS, fast_paper, halves, perturb, walk_forward_scores

OUT_FILE = DATA_DIR / "model" / "gucludiplab_test.json"
LEVELS = {"g80": 80, "g70": 70, "g90": 90}
FORWARD = 20


def strength(prices: pd.DataFrame, market: str) -> pd.DataFrame:
    """Tarih x hisse: geri çekilmeden önceki momentumun (126 -> 21 gün önce) o günkü yüzdeliği (0-100)."""
    is_bist = prices["yf_symbol"].str.endswith(".IS")
    px = prices[(is_bist if market == "BIST" else ~is_bist) & ~prices["yf_symbol"].str.startswith("^")
                & ~prices["yf_symbol"].str.contains("=X", regex=False) & (prices["yf_symbol"] != paper.MAIN_INDEX[market])]
    wide = px.pivot(index="date", columns="yf_symbol", values="close").sort_index().ffill(limit=3)
    return (wide.shift(21) / wide.shift(126) - 1).rank(axis=1, pct=True) * 100


def add_strength(raw: pd.DataFrame, power: pd.DataFrame) -> pd.DataFrame:
    rows, cols = power.index.get_indexer(raw["date"]), power.columns.get_indexer(raw["yf"])
    val = np.where((rows >= 0) & (cols >= 0), power.to_numpy()[rows, cols], np.nan)
    return raw.assign(guc=val)


def to_signals(raw: pd.DataFrame, level: float, rule_of, scale: pd.Series, name_of: dict[str, str]) -> pd.DataFrame:
    """Her gün en güçlü PER_DAY dönüş -> simulate girdisi. scale: tarih -> rejimin pozisyon çarpanı (o güne kadar bilinen son değer)."""
    s = raw[raw["guc"] >= level].sort_values(["date", "guc", "symbol"], ascending=[True, False, True]).groupby("date").head(chochlab.PER_DAY)
    risk = s["entry_high"] - s["stop"]
    known = scale.asof(pd.DatetimeIndex(s["date"])) if len(s) else pd.Series(dtype=float)
    return pd.DataFrame({
        "date": s["date"], "symbol": [name_of.get(y, x) for y, x in zip(s["yf"], s["symbol"])], "yf": s["yf"], "entry_low": s["entry_low"], "entry_high": s["entry_high"],
        "stop": s["stop"], "target1": s["entry_high"] + 3 * risk, "atr": s["atr"], "exit_rule": [rule_of(d) for d in s["date"]],
        "risk_scale": np.nan_to_num(np.asarray(known, dtype=float), nan=1.0), "regime": "",
    })


def by_strength(raw: pd.DataFrame, prices: pd.DataFrame, market: str) -> list[dict]:
    """Bilgi: güç beşte birliğine göre dönüşten sonraki 20 günün (ertesi gün açılıştan) endeks üstü getirisi."""
    idx = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date").sort_index()
    ix = idx["close"].shift(-FORWARD) / idx["open"].shift(-1) - 1
    parts = []
    for yf, g in prices[prices["yf_symbol"].isin(raw["yf"].unique())].groupby("yf_symbol"):
        g = g.set_index("date").sort_index()
        r = g["close"].shift(-FORWARD) / g["open"].shift(-1) - 1
        parts.append(pd.DataFrame({"yf": yf, "date": r.index, "ex": (r - ix.reindex(r.index)).to_numpy()}))
    m = raw.merge(pd.concat(parts), on=["yf", "date"]).dropna(subset=["guc", "ex"])
    m["dilim"] = np.minimum((m["guc"] // 20).astype(int), 4)
    out = []
    for k, g in m.groupby("dilim"):
        weekly = g.groupby(g["date"].dt.to_period("M"))["ex"].mean()  # aynı ayın sinyalleri birbirine bağlı: ay ortalamalarıyla t
        out.append({"guc": f"{k * 20}-{k * 20 + 20}", "n": int(len(g)), "ort_%": round(float(g["ex"].clip(-0.5, 1.0).mean() * 100), 2),
                    "ortanca_%": round(float(g["ex"].median() * 100), 2), "kazanan_%": round(float((g["ex"] > 0).mean() * 100), 1),
                    "t": round(float(weekly.mean() / weekly.std() * np.sqrt(len(weekly))), 2) if weekly.std() > 0 else 0.0})
    return out


def by_distance(d: pd.DataFrame) -> list[dict]:
    """Bilgi: bugünkü süzgeçten geçen adayların canlı çıkış kuralıyla sonucu, 52 hafta zirvesine uzaklığa göre."""
    bins = pd.cut(-d["dist_high"], [-1000, 3, 10, 20, 1000], labels=["%0-3", "%3-10", "%10-20", "%20+"])
    return [{"zirveden": str(k), "n": int(len(g)), "ort_R": round(float(g["r_rule"].mean()), 3), "kazanan_%": round(float((g["r_rule"] > 0).mean() * 100), 1)}
            for k, g in d.groupby(bins, observed=True)]


def versus(pairs: list[dict], new: str, neighbors: tuple[str, str]) -> dict:
    """Yeni düzen, simdiki'ye karşı: beş şart."""
    diff = lambda k: np.array([p[k]["cagr"] - p["simdiki"]["cagr"] for p in pairs])  # noqa: E731
    dd = float(np.median([p[new]["max_dd"] - p["simdiki"]["max_dd"] for p in pairs]))
    parts = np.median([np.subtract(halves(p[new]["years"]), halves(p["simdiki"]["years"])) for p in pairs], axis=0)
    wins = {k: int((diff(k) > 0).sum()) for k in (new, *neighbors)}
    checks = {"ortanca>=+3": float(np.median(diff(new))) >= 3.0, "kazanan>=14": wins[new] >= NEED, "dusus": dd >= -2.0,
              "iki_donem": bool((parts >= 0).all()), "komsular>=14": all(wins[k] >= NEED for k in neighbors)}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"median_diff": round(float(np.median(diff(new))), 2), "wins": wins, "median_dd_diff": round(dd, 2),
            "median_half_diff": [round(float(x), 1) for x in parts], "checks": checks, "pass": all(checks.values())}


def judge_radar(pairs: list[dict]) -> dict:
    med = lambda k, f: float(np.median([p[k][f] if p[k][f] is not None else -9 for p in pairs]))  # noqa: E731
    parts = np.median([halves(p["tek_g80"]["years"]) for p in pairs], axis=0)
    checks = {"islem>=150": med("tek_g80", "trades") >= 150, "ort_R>=0.20": med("tek_g80", "avg_r") >= 0.20, "dusus>-25": med("tek_g80", "max_dd") > -25,
              "iki_donem_pozitif": bool((parts > 0).all()), "komsular_ort_R>=0.15": min(med("tek_g70", "avg_r"), med("tek_g90", "avg_r")) >= 0.15}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")
    prices = hist.load_long()
    fast_paper(prices)
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else {}
    names = samples.dropna(subset=["symbol"]).drop_duplicates("yf_symbol").set_index("yf_symbol")["symbol"].to_dict()
    port_map, sec_map = paper._sector_map(), research.sector_map()
    sq = make_squeeze("e30")
    if "US" in markets:
        sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in markets:
        syms = samples.loc[samples["market"] == market, "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: sec_map[s] for s in syms if s in sec_map})
        rule = research.selected_rule(market, rep)
        d, _ = research.dataset(market, samples, trades, secs, rule)
        near = by_distance(d[d["live"]])
        print(f"{market} bugünkü adaylar, 52 hafta zirvesine uzaklığa göre: {near}", flush=True)
        scores = walk_forward_scores(samples, trades, secs, rule) if market == "BIST" else None
        first = scores["date"].min() if market == "BIST" else pd.Timestamp(paper.BACKTEST_START)
        last = scores["date"].max() if market == "BIST" else prices["date"].max()  # iki düzen aynı döneme sinyal versin

        raw = add_strength(yakinlab.build(prices, market)["d3"], strength(prices, market))
        quint = by_strength(raw[raw["date"] >= first], prices, market)
        print(f"{market} dönüş sinyali {len(raw):,}; güce göre 20 günlük endeks üstü getiri:", flush=True)
        print(pd.DataFrame(quint).to_string(index=False), f" [{time.time() - t0:.0f} sn]", flush=True)

        kw, pairs = paper._sim_kwargs(market, port_map), []
        for seed in range(REPEATS + 1):
            info = {}

            def adjust(g, m, seed=seed, info=info):
                if m != market:
                    return g.iloc[:0]
                if market == "BIST":
                    g = g.merge(scores, on=["yf_symbol", "date"], how="inner")
                info["dropped"], info["start"] = perturb(sorted(set(g["yf_symbol"]) | set(raw["yf"])), seed, first)
                info["scale"] = g.drop_duplicates("date").set_index("date")["regime"].sort_index()
                g = tiebreak(g[~g["yf_symbol"].isin(info["dropped"])], m)
                return g.assign(quality=g["pred"]) if market == "BIST" else sq(g, prices)

            _, inputs = paper.backtest_signals(adjust=adjust)
            sig, wf, _ = inputs[market]
            scale = info["scale"].map(lambda r: REGIME_LIMITS[r][1])
            rule_of = lambda day, wf=wf: {"name": wf[day.year], **exits.POLICIES[wf[day.year]][1]} if day.year in wf else None  # noqa: E731
            left = raw[~raw["yf"].isin(info["dropped"]) & (raw["date"] >= info["start"]) & (raw["date"] <= last)]
            row = {"simdiki": sig}
            for key, level in LEVELS.items():
                dips = to_signals(left, level, rule_of, scale, names)
                row[f"tek_{key}"], row[f"karma_{key}"] = dips, pd.concat([sig, dips], ignore_index=True)
            pairs.append({k: summary(paper.simulate(s, prices, market, start=info["start"].date().isoformat(), **kw)) for k, s in row.items()})
            print(f"{market} {seed:2}: " + "  ".join(f"{k} %{r['cagr']:.1f}/%{r['max_dd']:.0f}/{r['avg_r']}R/{r['trades']}" for k, r in pairs[-1].items())
                  + f"  [{time.time() - t0:.0f} sn]", flush=True)
        reps = pairs[1:]
        for k in reps[0]:
            g = lambda f, k=k: float(np.median([p[k][f] for p in reps]))  # noqa: E731
            print(f"{market} ortanca {k:10} yıllık %{g('cagr'):5.1f}  düşüş %{g('max_dd'):6.1f}  ort. {g('avg_r'):.2f}R  işlem {g('trades'):.0f}")
        j = {"asil_liste": versus(reps, "karma_g80", ("karma_g70", "karma_g90")), "yerine_gecme": versus(reps, "tek_g80", ("tek_g70", "tek_g90")),
             "radar": judge_radar(reps)}
        for k, v in j.items():
            print(f"{market} {k.upper()}: {'GEÇTİ' if v['pass'] else 'GEÇMEDİ'} {v}", flush=True)
        out["markets"][market] = {"variants": pairs[0], "repeats": reps, "decision": j, "by_strength": quint, "by_distance": near}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
