"""Devredeki sıralama gerçek portföyde de daha iyi mi? Tek çalıştırma yerine çok tekrarla.

python -m scanner.modelportfoylab        (bulutta: .github/workflows/analyst.yml, modül "modelportfoylab")

Neden? (1) BIST'in şampiyon modeli (doğrusal + sektör) "haftanın ilk 5'i" ölçüsünde sınırı az farkla geçti (t 2,58); yayınlanan portföy
testi ise hâlâ kural sıralamasını kullanıyor. Pozisyon sayısı, sektör sınırı, masraf ve stoplarla model sıralaması hiç ölçülmedi.
(2) ABD testi yalnızca fiyatlar yeniden indirilince bile yıllık birkaç puan oynuyor; tek çalıştırma yanıltıcı.

Tekrar (20 adet, tohum 1-20): adayların geldiği hisselerin rastgele %10'u çıkarılır ve başlangıç 0-25 hafta kaydırılır. Karşılaştırılan
iki düzen her tekrarda AYNI hisseleri ve başlangıcı kullanır (eşli). Tekrar 0 = hiç oynatılmamış veri (yalnızca bilgi).
Tekrarlar yeni veri değildir: hangi adayın tesadüfen yer bulduğuna duyarlılığı ölçer, geleceği kanıtlamaz.

BIST: "model" = kayan pencerede o tarihe kadarki veriyle (embargolu) eğitilmiş şampiyon türünün tahminiyle sıralama; "kural" = eski kural
puanı. İkisi de yalnızca modelin tahmin verebildiği tarihlerde, canlı süzgeç ve portföy düzeniyle.
  KALSIN:        model yıllık getirisi 20 tekrarın >= 14'ünde kuraldan yüksek; ortanca fark > 0; ortanca en büyük düşüş farkı en çok
                 2 puan kötü; 2022 ve öncesi ile 2023 ve sonrasında birleşik getirinin ortanca farkı ayrı ayrı >= 0.
  KURALA DÖN:    model 20 tekrarın >= 14'ünde kuraldan düşük ve ortanca fark <= -1 puan. Kullanıcıya önerilir (ayrı PR ve onay).
  BELİRSİZ:      ikisi de değilse. Haftalık yarışın kararı sürer, izlenir.
ABD: "canli" = kural + sıkışma önceliği (bugünkü düzen); "sade" = sıkışma önceliği olmadan; karşılaştırma ABD endeksi.
  DENEYSEL:      canli, 20 tekrarın >= 14'ünde hem yıllık getiride endeksin altında hem en büyük düşüşte endeksten kötü. O zaman uygulamada
                 ABD önerilerine açıkça "deneysel, testte endeksin gerisinde" yazılması kullanıcıya önerilir.
  Sıkışma önceliğinin sade'yi kaç tekrarda geçtiği yalnızca bilgidir; geri alma kuralı forward.json'daki 15 Şubat 2027 değerlendirmesi.
Bu deney canlıda hiçbir şeyi kendiliğinden değiştirmez.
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
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "modelportfoylab_test.json"
CHAMPION = "sektor_dogrusal"
REPEATS, NEED = 20, 14
DROP, MAX_SHIFT_WEEKS = 0.10, 25


def walk_forward_scores(samples: pd.DataFrame, trades: pd.DataFrame, secs: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Her canlı süzgeçten geçen BIST örneği için, o tarihten önce bitmiş işlemlerle eğitilmiş modelin tahmini. Sonucu belli olmayan ya
    da dolmayan adaylar da puanlanır (canlıda da seçim anında dolup dolmayacağı bilinmez)."""
    d, embargo = research.dataset("BIST", samples, trades, secs, rule)
    s = samples[(samples["market"] == "BIST") & learn.live_like(samples)].copy()
    s[learn.FEATURES] = s[learn.FEATURES].replace([np.inf, -np.inf], np.nan)
    s = s.join(secs, on=["date", "yf_symbol"])
    _, make, kind, target = research.CANDIDATES[CHAMPION]
    parts = []
    for train, test in research.folds(d, embargo):
        f = research.usable(train, research.features_of(kind))
        model = research.fit_model(make, train, f, target)
        part = s[(s["date"] >= test["date"].min()) & (s["date"] <= test["date"].max())]
        parts.append(part[["yf_symbol", "date"]].assign(pred=research._predict(model, part[f], target)))
    return pd.concat(parts, ignore_index=True).drop_duplicates(["yf_symbol", "date"])


def perturb(symbols: list[str], seed: int, first: pd.Timestamp) -> tuple[set[str], pd.Timestamp]:
    """Tohum -> (çıkarılan hisseler, başlangıç). 0: oynatma yok."""
    if seed == 0:
        return set(), first
    rng = np.random.default_rng(seed)
    syms = sorted(symbols)
    dropped = set(rng.choice(syms, int(round(len(syms) * DROP)), replace=False))
    return dropped, first + pd.Timedelta(weeks=int(rng.integers(0, MAX_SHIFT_WEEKS + 1)))


def halves(years: dict) -> tuple[float, float]:
    return (chochlab.compound(years, lambda y: y <= "2022") * 100, chochlab.compound(years, lambda y: y > "2022") * 100)


def decide_bist(pairs: list[dict]) -> dict:
    """pairs: tekrar başına {"model": özet, "kural": özet}."""
    diff = np.array([p["model"]["cagr"] - p["kural"]["cagr"] for p in pairs])
    dd = np.array([p["model"]["max_dd"] - p["kural"]["max_dd"] for p in pairs])
    h = np.array([np.subtract(halves(p["model"]["years"]), halves(p["kural"]["years"])) for p in pairs])
    out = {"wins": int((diff > 0).sum()), "losses": int((diff < 0).sum()), "median_diff": round(float(np.median(diff)), 2),
           "p10_diff": round(float(np.percentile(diff, 10)), 2), "p90_diff": round(float(np.percentile(diff, 90)), 2),
           "median_dd_diff": round(float(np.median(dd)), 2), "median_half_diff": [round(float(x), 1) for x in np.median(h, axis=0)]}
    keep = {"kazanan>=14": out["wins"] >= NEED, "ortanca>0": float(np.median(diff)) > 0, "dusus": float(np.median(dd)) >= -2.0,
            "iki_donem": bool((np.median(h, axis=0) >= 0).all())}
    back = {"kaybeden>=14": out["losses"] >= NEED, "ortanca<=-1": float(np.median(diff)) <= -1.0}
    verdict = "KALSIN" if all(keep.values()) else "KURALA DÖN" if all(back.values()) else "BELİRSİZ"
    return {**out, "keep_checks": keep, "back_checks": back, "verdict": verdict}


def decide_us(pairs: list[dict]) -> dict:
    live, plain = [p["canli"] for p in pairs], [p["sade"] for p in pairs]
    below = sum(r["cagr"] < r["index_cagr"] for r in live)
    deeper = sum(r["max_dd"] < r["index_max_dd"] for r in live)
    both = sum(r["cagr"] < r["index_cagr"] and r["max_dd"] < r["index_max_dd"] for r in live)
    return {"below_index": below, "deeper_dd": deeper, "both": both,
            "squeeze_wins": sum(a["cagr"] > b["cagr"] for a, b in zip(live, plain)),
            "squeeze_median_diff": round(float(np.median([a["cagr"] - b["cagr"] for a, b in zip(live, plain)])), 2),
            "verdict": "DENEYSEL" if both >= NEED else "İŞARET GEREKMEZ"}


def _spread(rows: list[dict]) -> str:
    c, dd = [r["cagr"] for r in rows], [r["max_dd"] for r in rows]
    return (f"yıllık ortanca %{np.median(c):.1f} (en kötü %{min(c):.1f}, en iyi %{max(c):.1f}), düşüş ortanca %{np.median(dd):.1f} "
            f"(en kötü %{min(dd):.1f})")


def fast_paper(prices: pd.DataFrame) -> None:
    """Çok tekrarlı testte aynı fiyatların her seferinde yeniden okunup süzülmesini önler (yalnızca bu süreçte; sonuç değişmez)."""
    hist.load_long = lambda *a, **k: prices
    by_symbol, bars, make_bars = dict(tuple(prices.groupby("yf_symbol"))), {}, paper._bars

    def cached_bars(_prices, yf):
        if yf not in bars:
            bars[yf] = make_bars(by_symbol.get(yf, prices.iloc[:0]), yf)
        return None if bars[yf] is None else bars[yf].copy()

    paper._bars = cached_bars
    paper.anomalies = _cached_anomalies(prices, paper.anomalies)


def main() -> None:
    t0 = time.time()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")
    prices = hist.load_long()
    fast_paper(prices)
    smap = paper._sector_map()

    scores = None
    if "BIST" in markets:
        samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
        rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
        rs = research.sector_map()
        syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: rs[s] for s in syms if s in rs})
        scores = walk_forward_scores(samples, trades, secs, research.selected_rule("BIST", rep))
        print(f"BIST model puanları: {len(scores):,} aday, {scores['date'].min().date()} – {scores['date'].max().date()} "
              f"[{time.time() - t0:.0f} sn]", flush=True)
    sq = make_squeeze("e30")
    if "US" in markets:
        sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in markets:
        arms = ("model", "kural") if market == "BIST" else ("canli", "sade")
        first = scores["date"].min() if market == "BIST" else pd.Timestamp(paper.BACKTEST_START)
        kw = paper._sim_kwargs(market, smap)
        pairs = []
        for seed in range(REPEATS + 1):
            pair = {}
            for arm in arms:
                info = {}

                def adjust(g, m, arm=arm, seed=seed, info=info):
                    if m != market:
                        return g.iloc[:0]
                    if market == "BIST":
                        g = g.merge(scores, on=["yf_symbol", "date"], how="inner")
                    dropped, info["start"] = perturb(g["yf_symbol"].unique().tolist(), seed, first)
                    g = tiebreak(g[~g["yf_symbol"].isin(dropped)], m)
                    if arm == "model":
                        return g.assign(quality=g["pred"])
                    return sq(g, prices) if arm == "canli" else g

                _, inputs = paper.backtest_signals(adjust=adjust)
                res = paper.simulate(inputs[market][0], prices, market, start=info["start"].date().isoformat(), **kw)
                pair[arm] = {**summary(res), "index_cagr": res["index_cagr_pct"], "index_max_dd": res["index_max_dd_pct"], "start": res["start"]}
            pairs.append(pair)
            a, b = (pair[k] for k in arms)
            print(f"{market} tekrar {seed:2} ({a['start']}): {arms[0]} %{a['cagr']:6.2f} / %{a['max_dd']:6.1f} / {a['avg_r']}R   "
                  f"{arms[1]} %{b['cagr']:6.2f} / %{b['max_dd']:6.1f} / {b['avg_r']}R   endeks %{a['index_cagr']:.1f} / %{a['index_max_dd']:.1f}  "
                  f"[{time.time() - t0:.0f} sn]", flush=True)
        verdict = (decide_bist if market == "BIST" else decide_us)(pairs[1:])
        for arm in arms:
            print(f"{market} {arm}: {_spread([p[arm] for p in pairs[1:]])}")
        print(f"{market} KARAR: {verdict['verdict']} {verdict}", flush=True)
        out["markets"][market] = {"variants": {arm: pairs[0][arm] for arm in arms}, "repeats": pairs[1:], "decision": verdict}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


def _cached_anomalies(prices: pd.DataFrame, fn):
    found: dict[str, set[str]] = {}

    def anomalies(_prices, market):
        if market not in found:
            found[market] = fn(prices, market)
        return found[market]
    return anomalies


if __name__ == "__main__":
    main()
