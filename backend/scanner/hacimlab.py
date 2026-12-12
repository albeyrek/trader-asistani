"""Hacim birikimi testi: son 50 günde yükselen günlerin hacmi düşen günlerinkinden belirgin fazla olan adaylar daha mı iyi?

python -m scanner.hacimlab        (bulutta: .github/workflows/analyst.yml, modül "hacimlab")

oran = (son 50 iş gününde kapanışı bir önceki günden yüksek günlerin toplam hacmi) / (düşen günlerin toplam hacmi);
yalnızca aday gününe kadar olan veriyle hesaplanır (en az 40 gün veri gerekir; yoksa aday nötr sayılır).
Seçenekler ve kabul şartı sonuca bakmadan önce sabitlendi (canlı kurallar ve portföy düzeni aynen; iki piyasa ayrı):
  hacim_ele  : oran < 1,0 olan (düşen günlerin hacmi baskın) aday elenir
  hacim_one  : oran >= 1,3 olan aday o günün sıralamasında öne alınır
  hacim_ikisi: ikisi birden
  kabul: exitlab.better (getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı <= 2 puan, ya da yıllık getiri en
  az 3 puan iyi ve oran kötüleşmiyor), yılların en az %60'ında şimdikinden iyi ve komşu seçenek de iyi
  (hacim_ele <-> hacim_ikisi, hacim_one <-> hacim_ikisi).
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import entrylab, paper
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "hacimlab_test.json"
WINDOW, MIN_DAYS = 50, 40
ELE_BELOW, ONE_ABOVE = 1.0, 1.3
BOOST = 1000.0
VARIANTS = ["hacim_ele", "hacim_one", "hacim_ikisi"]
NEIGHBORS = {"hacim_ele": ["hacim_ikisi"], "hacim_one": ["hacim_ikisi"], "hacim_ikisi": ["hacim_ele", "hacim_one"]}


def accumulation(prices: pd.DataFrame) -> pd.DataFrame:
    p = prices.sort_values(["yf_symbol", "date"])[["yf_symbol", "date", "close", "volume"]].copy()
    chg = p.groupby("yf_symbol")["close"].diff()
    p["up"] = p["volume"].where(chg > 0, 0.0)
    p["dn"] = p["volume"].where(chg < 0, 0.0)
    roll = lambda c: p.groupby("yf_symbol")[c].transform(lambda s: s.rolling(WINDOW, min_periods=MIN_DAYS).sum())  # noqa: E731
    p["vol_ratio"] = roll("up") / roll("dn").replace(0, np.nan)
    return p[["yf_symbol", "date", "vol_ratio"]]


def main() -> None:
    t0 = time.time()
    entrylab.NEIGHBORS = {**entrylab.NEIGHBORS, **NEIGHBORS}
    prices, _ = paper.backtest_signals()
    acc = accumulation(prices)
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        rows = {}
        for key in ["simdiki", *VARIANTS]:
            def adjust(g, _m, key=key):
                if key == "simdiki":
                    return g
                g = g.merge(acc, on=["yf_symbol", "date"], how="left")
                v = g["vol_ratio"]
                if key in ("hacim_ele", "hacim_ikisi"):
                    g = g[~(v < ELE_BELOW)]
                    v = g["vol_ratio"]
                if key in ("hacim_one", "hacim_ikisi"):
                    g = g.assign(quality=g["quality"] + np.where(v >= ONE_ABOVE, BOOST, 0.0))
                return g
            _, inputs = paper.backtest_signals(adjust=adjust)
            sig = inputs[market][0]
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **paper._sim_kwargs(market, smap))
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:12} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
                  f"işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
        dec = entrylab.decide(rows)
        out["markets"][market] = {"variants": rows, **dec}
        print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
        print(f"{market}: kabul edilen {dec['passed'] or 'yok'} -> seçilen {dec['chosen'] or 'değişiklik yok'}", flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
