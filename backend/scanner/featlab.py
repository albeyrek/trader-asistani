"""Ortak iskelet: aday süzme/öne alma deneyleri (hacimlab, sikismalab, bosluklab, kurlab).

run(adjusts, markets, neighbors, out_file): her seçenek için aday tablosunu değiştiren fonksiyonla (aday tablosu,
fiyatlar) -> aday tablosu canlı portföy düzeninde 2018'den beri test edilir; entrylab.decide ile karar verilir.
Kabul şartı: exitlab.better (oran >= %10 iyi ve getiri kaybı <= 2 puan, ya da getiri >= 3 puan iyi ve oran kötüleşmiyor),
yılların >= %60'ında şimdikinden iyi ve komşu seçenek de iyi.
"""
import json
import os
import time
from pathlib import Path

import pandas as pd

from . import entrylab, paper
from .config import DATA_DIR
from .drawdown import summary

BOOST = 1000.0


def run(adjusts: dict, markets: tuple, neighbors: dict, name: str, base=None, decide=None) -> None:
    """base: tüm seçeneklere (ve "simdiki"ye) uygulanan ortak düzenleme (ör. eşit puan sıralaması); decide: özel karar işlevi."""
    t0 = time.time()
    entrylab.NEIGHBORS = {**entrylab.NEIGHBORS, **neighbors}
    prices, _ = paper.backtest_signals()
    smap = paper._sector_map()
    out_file = DATA_DIR / "model" / f"{name}_test.json"
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in markets:
        rows = {}
        for key in ["simdiki", *adjusts]:
            def adj(g, m, f=None if key == "simdiki" else adjusts[key]):
                g = base(g, m) if base else g
                return f(g, prices) if f else g
            _, inputs = paper.backtest_signals(adjust=adj)
            res = paper.simulate(inputs[market][0], prices, market, start=paper.BACKTEST_START,
                                 **paper._sim_kwargs(market, smap))
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:14} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
                  f"işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
        dec = (decide or entrylab.decide)(rows)
        out["markets"][market] = {"variants": rows, **dec}
        print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
        print(f"{market}: kabul edilen {dec['passed'] or 'yok'} -> seçilen {dec['chosen'] or 'değişiklik yok'}", flush=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / out_file.name).write_text(out_file.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


def per_symbol(prices: pd.DataFrame, fn, cols: list[str]) -> pd.DataFrame:
    """Her hisse için günlük özellikler (yalnızca o güne kadarki veriyle); fn(bars)->DataFrame(cols), bars tarih sıralı."""
    p = prices.sort_values(["yf_symbol", "date"])
    parts = []
    for yf, b in p.groupby("yf_symbol"):
        f = fn(b.reset_index(drop=True))
        f["yf_symbol"], f["date"] = yf, b["date"].values
        parts.append(f[["yf_symbol", "date", *cols]])
    return pd.concat(parts, ignore_index=True)
