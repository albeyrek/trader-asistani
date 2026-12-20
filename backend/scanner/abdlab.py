"""ABD sıkışma kırılımı: eşit puan sorunu giderilmiş, sıkı şartlı yeniden test + ABD zayıf rejim molası.

python -m scanner.abdlab        (bulutta: .github/workflows/analyst.yml, modül "abdlab")

Neden? 19 Aralık'ta ABD'de komşu eşikler (e20, e30) iyiydi ama aynı veriyle iki çalıştırmada e30 farklı çıktı: eşit puanlı
adayların sıralaması rastgeleydi. Burada TÜM seçeneklerde (şimdiki dahil) eşit puan sembole göre sıralanır (belirlenimli).
Özellik (aday gününe kadar): atr_rank, band_rank (sikismalab ile aynı). Sıkışma = ikisi de <= eşik.
Seçenekler (yalnızca ABD, canlı kurallar ve portföy düzeni aynen):
  e25, e30, e35: sıkışmış aday sıralamada öne alınır (eşik 0,25 / 0,30 / 0,35). Seçilecek olan e30; e25 ve e35 komşu.
  rejim_mola: rejim Zayıf ya da Ayı iken yeni alım yok (komşusuz; yalnızca ek bilgi, devreye alma için aşağıdaki şartların
  hepsi gerekir).
Kabul (bir seçenek için hepsi): yıllık getiri >= şimdikinden +3 puan; getiri/düşüş oranı şimdikinden yüksek; en büyük
düşüş şimdikinden en çok 2 puan kötü; yılların >= %60'ında şimdikinden iyi; iki yarıda da (2018-2022, 2023-2026)
yıllık getiri şimdikinden iyi; en iyi yıl (şimdikine göre en büyük fark) çıkarılınca birleşik yıllık getiri hâlâ iyi.
Devreye alma: yalnızca e30 hepsini geçer VE e25, e35 ilk dört şartı geçerse. rejim_mola tek başına hepsini geçerse.
"""
import numpy as np
import pandas as pd

from . import featlab
from .sikismalab import FEATS, feats

NEIGHBORS = {"e25": [], "e30": [], "e35": [], "rejim_mola": []}
LIMITS = {"e25": 0.25, "e30": 0.30, "e35": 0.35}


def base(g: pd.DataFrame, _m: str) -> pd.DataFrame:
    """Belirlenimli sıralama: eşit puanlı adaylar sembole göre (sabit, rastgele değil)."""
    key = g["symbol"].fillna(g["yf_symbol"]).astype(str)
    order = key.rank(method="dense")
    return g.assign(quality=g["quality"] + order / (order.max() + 1) * 1e-6)


def make(kind):
    def adjust(g, prices):
        if kind == "rejim_mola":
            return g[~g["regime"].isin(["Zayıf", "Ayı"])]
        g = g.merge(adjust.cache, on=["yf_symbol", "date"], how="left")
        lim = LIMITS[kind]
        squeeze = (g["atr_rank"] <= lim) & (g["band_rank"] <= lim)
        g = g.assign(quality=g["quality"] + np.where(squeeze, featlab.BOOST, 0.0))
        return g.drop(columns=FEATS)
    return adjust


def _years(r):
    return r["years"]


def passes(r: dict, base_r: dict) -> dict:
    yrs = [y for y in r["years"] if y in base_r["years"]]
    diff = {y: r["years"][y] - base_r["years"][y] for y in yrs}
    better_share = sum(v > 0 for v in diff.values()) / max(len(yrs), 1)
    half = lambda ys: bool(np.prod([1 + r["years"][y] / 100 for y in ys]) > np.prod([1 + base_r["years"][y] / 100 for y in ys]))  # noqa: E731
    h1 = [y for y in yrs if y <= "2022"]
    h2 = [y for y in yrs if y > "2022"]
    best = max(diff, key=diff.get) if diff else None
    rest = [y for y in yrs if y != best]
    out = {
        "cagr": bool(r["cagr"] - base_r["cagr"] >= 3.0),
        "ratio": bool(r["ratio"] is not None and base_r["ratio"] is not None and r["ratio"] > base_r["ratio"]),
        "dd": bool(r["max_dd"] - base_r["max_dd"] >= -2.0),
        "years": bool(better_share >= 0.6),
        "halves": bool(h1 and h2 and half(h1) and half(h2)),
        "without_best": bool(rest and half(rest)),
    }
    out["all"] = all(out.values())
    out["first4"] = all(out[k] for k in ("cagr", "ratio", "dd", "years"))
    return out


def decide(rows: dict) -> dict:
    base_r = rows["simdiki"]
    checks = {k: passes(r, base_r) for k, r in rows.items() if k != "simdiki"}
    for k, c in checks.items():
        rows[k]["checks"] = c
    adopt = None
    if checks.get("e30", {}).get("all") and checks["e25"]["first4"] and checks["e35"]["first4"]:
        adopt = "e30"
    elif checks.get("rejim_mola", {}).get("all"):
        adopt = "rejim_mola"
    return {"chosen": adopt, "passed": [k for k, c in checks.items() if c["all"]]}


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    cache = featlab.per_symbol(prices[prices["yf_symbol"].map(lambda s: not str(s).endswith(".IS"))], feats, FEATS)
    adjusts = {k: make(k) for k in NEIGHBORS}
    for a in adjusts.values():
        a.cache = cache
    featlab.run(adjusts, ("US",), NEIGHBORS, "abdlab", base=base, decide=decide)


if __name__ == "__main__":
    main()
