"""Boşta duran TL para piyasası fonunda dursa BIST portföyü ne kadar iyileşir? (20 tekrar; TL ve dolar)

python -m scanner.bostalab        (bulutta: .github/workflows/analyst.yml, modül "bostalab")

Bugünkü testte paranın ortalama üçte biri boşta ve hiç faiz almıyor. Hisse seçimi, giriş, stop ve pozisyon kuralları AYNEN kalır; değişen yalnızca
boştaki nakdin getirisidir. Oran: TCMB gecelik borç alma faizi x pay (rates.py); yalnızca ilan edilmiş oran, önceki günden devreden nakde işler.
  fon75 (asıl; pay 0,75), fon60 ve fon90 (komşular), nakit (bugünkü), endeks (boştaki para BIST endeks fonunda; uygulamadaki mevcut karşılaştırma)
İki sıralama, her biri 20 tekrar (modelportfoylab.perturb): model (canlıdaki, Temmuz 2019'dan) ve kural (2018'den).
Faiz eklemenin getiriyi artırması aritmetik gereğidir, bir keşif değildir. Sınanan: artış masraf ve temkinli paydan sonra kayda değer mi, düşüşü
bozmuyor mu ve endeks fonuna göre daha dengeli mi?
Kabul (HEM model HEM kural dizisinde hepsi):
  1) fon75 - nakit: ortanca yıllık fark >= +3 puan, fon60 ile >= +2 puan   2) ortanca en büyük düşüş nakitten en çok 0,5 puan kötü
  3) 2022 ve öncesi ile 2023 ve sonrasında ortanca birleşik getiri farkı ayrı ayrı > 0 (yalnız yüksek faiz dönemine dayanmasın)
  4) getiri/düşüş oranı >= 14 tekrarda "endeks" seçeneğinden yüksek   5) işlem sayısı ortancası nakittekinden en çok %3 farklı
Geçerse: Sanal portföy ekranına, endeks karşılaştırmasının yanına "para piyasası fonunda olsaydı" satırı eklenir (bilgi; öneriler ve sanal portföyün
kendisi değişmez). Geçmezse eklenmez.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import exits, learn, paper, rates, research
from . import history as hist
from .abdlab import base as tiebreak
from .config import DATA_DIR
from .drawdown import summary
from .modelportfoylab import NEED, REPEATS, fast_paper, halves, perturb, walk_forward_scores

OUT_FILE = DATA_DIR / "model" / "bostalab_test.json"
VARIANTS = {"nakit": ("cash", None), "fon75": ("fund", 0.75), "fon60": ("fund", 0.60), "fon90": ("fund", 0.90), "endeks": ("index", None)}


def usd_cagr(curve: list, fx: pd.Series) -> float:
    a, b = pd.Timestamp(curve[0][0]), pd.Timestamp(curve[-1][0])
    growth = (curve[-1][1] / fx.asof(b)) / (curve[0][1] / fx.asof(a))
    return round((growth ** (365.25 / (b - a).days) - 1) * 100, 2)


def decide(rows: list[dict]) -> dict:
    med = lambda f: float(np.median([f(x) for x in rows]))  # noqa: E731
    gain = {k: round(med(lambda x, k=k: x[k]["cagr"] - x["nakit"]["cagr"]), 2) for k in ("fon75", "fon60", "fon90", "endeks")}
    dd = med(lambda x: x["fon75"]["max_dd"] - x["nakit"]["max_dd"])
    parts = np.median([np.subtract(halves(x["fon75"]["years"]), halves(x["nakit"]["years"])) for x in rows], axis=0)
    ratio = lambda r: r["cagr"] / -r["max_dd"] if r["max_dd"] < 0 else np.inf  # noqa: E731
    wins = sum(ratio(x["fon75"]) > ratio(x["endeks"]) for x in rows)
    trades = med(lambda x: x["fon75"]["trades"] / x["nakit"]["trades"] - 1)
    checks = {"fon75>=+3": gain["fon75"] >= 3.0, "fon60>=+2": gain["fon60"] >= 2.0, "dusus": dd >= -0.5, "iki_donem": bool((parts > 0).all()),
              "endeksten_dengeli>=14": wins >= NEED, "islem_sayisi": abs(trades) <= 0.03}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"median_gain": gain, "median_dd_diff": round(dd, 2), "median_half_diff": [round(float(v), 1) for v in parts],
            "ratio_wins_vs_index": wins, "trade_diff": round(trades, 4), "checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    prices = prices[prices["yf_symbol"].str.endswith(".IS") | prices["yf_symbol"].isin([*paper.MAIN_INDEX.values(), "USDTRY=X"])]
    fast_paper(prices)
    fx = prices[prices["yf_symbol"] == "USDTRY=X"].set_index("date")["close"].sort_index()
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    smap = research.sector_map()
    syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
    secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: smap[s] for s in syms if s in smap})
    scores = walk_forward_scores(samples, trades, secs, research.selected_rule("BIST", rep))
    kw = paper._sim_kwargs("BIST", paper._sector_map())
    print(f"TCMB gecelik borç alma: {len(rates.load())} karar, son {rates.load(1.0).index[-1].date()} %{rates.load(1.0).iloc[-1]}", flush=True)

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for arm in ("model", "kural"):
        first = scores["date"].min() if arm == "model" else pd.Timestamp(paper.BACKTEST_START)
        rows = []
        for seed in range(REPEATS + 1):
            info = {}

            def adjust(g, m, arm=arm, seed=seed, info=info):
                if m != "BIST":
                    return g.iloc[:0]
                if arm == "model":
                    g = g.merge(scores, on=["yf_symbol", "date"], how="inner")
                dropped, info["start"] = perturb(g["yf_symbol"].unique().tolist(), seed, first)
                g = tiebreak(g[~g["yf_symbol"].isin(dropped)], m)
                return g.assign(quality=g["pred"]) if arm == "model" else g

            _, inputs = paper.backtest_signals(adjust=adjust)
            row = {}
            for key, (idle, net) in VARIANTS.items():
                res = paper.simulate(inputs["BIST"][0], prices, "BIST", start=info["start"].date().isoformat(), idle=idle,
                                     idle_rate=rates.load(net) if net else None, **kw)
                row[key] = {**summary(res), "usd_cagr": usd_cagr(res["curve"], fx), "exposure": res["exposure_pct"]}
            rows.append(row)
            print(f"{arm} {seed:2}: " + "  ".join(f"{k} %{r['cagr']:.1f}/%{r['max_dd']:.0f}/${r['usd_cagr']:.1f}" for k, r in row.items())
                  + f"  [{time.time() - t0:.0f} sn]", flush=True)
        j = decide(rows[1:])
        for k in VARIANTS:
            g = lambda f, k=k: float(np.median([x[k][f] for x in rows[1:]]))  # noqa: E731
            print(f"{arm} ortanca {k:7} yıllık TL %{g('cagr'):5.1f}  dolar %{g('usd_cagr'):5.1f}  düşüş TL %{g('max_dd'):6.1f}  hissede %{g('exposure'):.0f}")
        print(f"{arm}: {'GEÇTİ' if j['pass'] else 'GEÇMEDİ'} {j}", flush=True)
        out["markets"][f"BIST ({arm})"] = {"variants": rows[0], "repeats": rows[1:], "decision": j}
    out["pass"] = all(m["decision"]["pass"] for m in out["markets"].values())
    print(f"KARAR: boştaki para fonda {'GEÇTİ' if out['pass'] else 'GEÇMEDİ'}", flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
