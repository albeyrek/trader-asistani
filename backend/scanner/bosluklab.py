"""ABD: hacimli yukarı boşluk testi (bilanço sonrası sürüklenme): çok hacimle yukarı boşluk bırakan hisseler yükselmeye devam eder mi?

python -m scanner.bosluklab        (bulutta: .github/workflows/analyst.yml, modül "bosluklab")

Boşluk günü: açılış >= önceki kapanışın %5 üstü ve hacim >= 50 günlük ortalama hacmin 3 katı (o güne kadarki ortalama).
Aday, son 20 iş gününde böyle bir gün yaşadıysa "boşluklu" sayılır. Yalnızca ABD, canlı kurallar ve portföy düzeni aynen:
  bosluk_one  : boşluklu aday o günün sıralamasında öne alınır
  bosluk_siki : aynısı ama %8 boşluk ve 4 kat hacim eşiğiyle (komşu)
  bosluk_sadece: yalnızca boşluklu adaylar kalır (yoksa o hafta aday yok)
Kabul (featlab): exitlab.better şartı, yılların >= %60'ında şimdikinden iyi, komşu seçenek de iyi
(one <-> siki, sadece <-> one).
"""
import numpy as np
import pandas as pd

from . import featlab

FEATS = ["gap_loose", "gap_tight"]
NEIGHBORS = {"bosluk_one": ["bosluk_siki"], "bosluk_siki": ["bosluk_one"], "bosluk_sadece": ["bosluk_one"]}


def feats(b: pd.DataFrame) -> pd.DataFrame:
    gap = b["open"] / b["close"].shift() - 1
    vr = b["volume"] / b["volume"].shift().rolling(50, min_periods=30).mean()
    loose = ((gap >= 0.05) & (vr >= 3)).astype(float)
    tight = ((gap >= 0.08) & (vr >= 4)).astype(float)
    return pd.DataFrame({"gap_loose": loose.rolling(20, min_periods=1).max(), "gap_tight": tight.rolling(20, min_periods=1).max()})


def make(kind):
    def adjust(g, prices):
        g = g.merge(adjust.cache, on=["yf_symbol", "date"], how="left")
        col = "gap_tight" if kind == "bosluk_siki" else "gap_loose"
        has = g[col].fillna(0) > 0
        if kind == "bosluk_sadece":
            g = g[has]
        else:
            g = g.assign(quality=g["quality"] + np.where(has, featlab.BOOST, 0.0))
        return g.drop(columns=FEATS)
    return adjust


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    cache = featlab.per_symbol(prices[prices["yf_symbol"].map(lambda s: not str(s).endswith(".IS"))], feats, FEATS)
    adjusts = {k: make(k) for k in NEIGHBORS}
    for a in adjusts.values():
        a.cache = cache
    featlab.run(adjusts, ("US",), NEIGHBORS, "bosluklab")


if __name__ == "__main__":
    main()
