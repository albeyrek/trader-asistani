"""Sıkışma sonrası kırılım – ABD doğrulaması (yeni, sabit şart).

python -m scanner.sikismadogrulalab        (bulutta: .github/workflows/analyst.yml, modül "sikismadogrulalab")

Neden? 12 Aralık'ta ABD'de sıkışmış adayı öne almak yıllık %-2,4 -> %+7,8 yaptı ama taban (şimdiki kural) zararda olduğu
için exitlab.better oran kıyaslayamadı. Bu deney yalnızca ABD'de, SONUÇ GÖRÜLMEDEN yazılan taban-negatif şartıyla tekrar eder.
Özellikler sikismalab ile aynı (atr_rank, band_rank; aday gününe kadar). Seçenekler (sıkışma eşiği, ikisi de <= eşik; öne alma):
  e20, e25 (12 Aralık'taki sikisma_one ile aynı), e30.
Kabul (hepsi birden): seçenek için
  1) yıllık getiri şimdikinden en az 3 puan iyi, 2) getiri/düşüş oranı şimdikinden yüksek,
  3) en büyük düşüş şimdikinden en çok 2 puan kötü, 4) yılların en az %60'ında şimdikinden iyi,
  5) iki yarıda (2018-2022 ve 2023-2026) yıllık getirilerin ortalaması şimdikinden iyi,
  6) en iyi tek yıl çıkarılınca yıllık getirilerin ortalaması hâlâ şimdikinden iyi.
Devreye alma: yalnızca e25 ve iki komşusu (e20, e30) için 1-2. şartlar da sağlanırsa. Aksi halde değişiklik yok.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import featlab, paper
from .config import DATA_DIR
from .drawdown import summary
from .sikismalab import FEATS, feats

THRESHOLDS = {"e20": 0.20, "e25": 0.25, "e30": 0.30}
MIN_CAGR_GAIN, MAX_DD_WORSE, MIN_YEARS = 3.0, 2.0, 0.6


def make(th, cache):
    def adjust(g, prices):
        g = g.merge(cache, on=["yf_symbol", "date"], how="left")
        squeeze = (g["atr_rank"] <= th) & (g["band_rank"] <= th)
        g = g.assign(quality=g["quality"] + np.where(squeeze, featlab.BOOST, 0.0))
        return g.drop(columns=FEATS)
    return adjust


def check(r: dict, base: dict) -> dict:
    yrs = [y for y in r["years"] if y in base["years"]]
    d = {y: r["years"][y] - base["years"][y] for y in yrs}
    half = lambda lo, hi: [d[y] for y in yrs if lo <= int(y) <= hi]  # noqa: E731
    best = max(yrs, key=lambda y: r["years"][y] - base["years"][y]) if yrs else None
    rest = [d[y] for y in yrs if y != best]
    out = {
        "c1_cagr": bool(r["cagr"] - base["cagr"] >= MIN_CAGR_GAIN),
        "c2_ratio": bool(r["ratio"] is not None and base["ratio"] is not None and r["ratio"] > base["ratio"]),
        "c3_dd": bool(r["max_dd"] - base["max_dd"] >= -MAX_DD_WORSE),
        "years_better": float(round(sum(v > 0 for v in d.values()) / max(len(d), 1), 2)),
        "half1_mean_diff": round(float(np.mean(half(2018, 2022))), 2) if half(2018, 2022) else None,
        "half2_mean_diff": round(float(np.mean(half(2023, 2026))), 2) if half(2023, 2026) else None,
        "without_best_year_mean_diff": round(float(np.mean(rest)), 2) if rest else None,
        "best_year": best,
    }
    out["c4_years"] = bool(out["years_better"] >= MIN_YEARS)
    out["c5_halves"] = bool((out["half1_mean_diff"] or -1) > 0 and (out["half2_mean_diff"] or -1) > 0)
    out["c6_robust"] = bool((out["without_best_year_mean_diff"] or -1) > 0)
    out["passes"] = bool(all(out[k] for k in ("c1_cagr", "c2_ratio", "c3_dd", "c4_years", "c5_halves", "c6_robust")))
    out["weak_pass"] = bool(out["c1_cagr"] and out["c2_ratio"])
    return out


def main() -> None:
    t0 = time.time()
    prices, _ = paper.backtest_signals()
    cache = featlab.per_symbol(prices, feats, FEATS)
    smap = paper._sector_map()
    rows = {}
    for key in ["simdiki", *THRESHOLDS]:
        adj = None if key == "simdiki" else (lambda g, m, f=make(THRESHOLDS[key], cache): f(g, prices))
        _, inputs = paper.backtest_signals(adjust=adj)
        res = paper.simulate(inputs["US"][0], prices, "US", start=paper.BACKTEST_START, **paper._sim_kwargs("US", smap))
        rows[key] = summary(res)
        r = rows[key]
        print(f"US {key:8} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
              f"işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
    base = rows["simdiki"]
    checks = {k: check(rows[k], base) for k in THRESHOLDS}
    chosen = "e25" if checks["e25"]["passes"] and checks["e20"]["weak_pass"] and checks["e30"]["weak_pass"] else None
    print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
    print(json.dumps(checks, ensure_ascii=False, indent=1), flush=True)
    print(f"US: seçilen {chosen or 'değişiklik yok'}", flush=True)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "variants": rows, "checks": checks, "chosen": chosen}
    out_file = DATA_DIR / "model" / "sikismadogrulalab_test.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / out_file.name).write_text(out_file.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
