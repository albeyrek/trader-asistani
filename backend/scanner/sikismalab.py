"""Sıkışma sonrası kırılım testi: oynaklığı daralmış hisselerdeki adaylar daha mı sağlam?

python -m scanner.sikismalab        (bulutta: .github/workflows/analyst.yml, modül "sikismalab")

Özellikler (aday gününe kadar olan veriyle): atr_rank = bugünkü ATR(14)/kapanış'ın son 120 günkü yüzdelik sırası;
band_rank = son 20 günün (en yüksek - en düşük)/kapanış değerinin son 120 günkü yüzdelik sırası. Sıkışma: ikisi de <= 0,25.
Genişlemiş: atr_rank > 0,75. Seçenekler (iki piyasa ayrı, canlı kurallar ve portföy düzeni aynen):
  sikisma_one : sıkışmış aday o günün sıralamasında öne alınır
  sikisma_ele : atr_rank > 0,75 (oynaklığı genişlemiş) aday elenir
  sikisma_ikisi: ikisi birden
Kabul (featlab): exitlab.better şartı, yılların >= %60'ında şimdikinden iyi, komşu seçenek de iyi
(one <-> ikisi, ele <-> ikisi).
"""
import numpy as np
import pandas as pd

from . import featlab

FEATS = ["atr_rank", "band_rank"]
NEIGHBORS = {"sikisma_one": ["sikisma_ikisi"], "sikisma_ele": ["sikisma_ikisi"], "sikisma_ikisi": ["sikisma_ele", "sikisma_one"]}


def feats(b: pd.DataFrame) -> pd.DataFrame:
    pc = b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    natr = tr.rolling(14, min_periods=14).mean() / b["close"]
    band = (b["high"].rolling(20, min_periods=20).max() - b["low"].rolling(20, min_periods=20).min()) / b["close"]
    rank = lambda s: s.rolling(120, min_periods=100).rank(pct=True)  # noqa: E731
    return pd.DataFrame({"atr_rank": rank(natr), "band_rank": rank(band)})


def make(kind):
    def adjust(g, prices):
        f = adjust.cache
        g = g.merge(f, on=["yf_symbol", "date"], how="left")
        squeeze = (g["atr_rank"] <= 0.25) & (g["band_rank"] <= 0.25)
        if kind in ("sikisma_ele", "sikisma_ikisi"):
            keep = ~(g["atr_rank"] > 0.75)
            g, squeeze = g[keep], squeeze[keep]
        if kind in ("sikisma_one", "sikisma_ikisi"):
            g = g.assign(quality=g["quality"] + np.where(squeeze, featlab.BOOST, 0.0))
        return g.drop(columns=FEATS)
    return adjust


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    cache = featlab.per_symbol(prices, feats, FEATS)
    adjusts = {k: make(k) for k in NEIGHBORS}
    for a in adjusts.values():
        a.cache = cache
    featlab.run(adjusts, ("BIST", "US"), NEIGHBORS, "sikismalab")


if __name__ == "__main__":
    main()
