"""BIST: kur ortamı testi: dolar/TL hızla yükselirken (ya da çok sakinken) yeni alım yapmamak kazancı artırır mı?

python -m scanner.kurlab        (bulutta: .github/workflows/analyst.yml, modül "kurlab")

kur20 = USDTRY=X'in 20 iş günlük değişimi (aday gününe kadar). Faiz verisi ücretsiz ve anahtarsız bulunmadığı için yalnızca
kur. Yalnızca BIST, canlı kurallar ve portföy düzeni aynen; seçenekler:
  kur_hizli5 : kur20 >= %5 olan günlerin adayları elenir (hızlı değer kaybı)
  kur_hizli8 : kur20 >= %8 (komşu)
  kur_sakin  : kur20 <= %1 olan günlerin adayları elenir (kur sakin; TL varlıklar için ters yön de denenir)
Kabul (featlab): exitlab.better şartı, yılların >= %60'ında şimdikinden iyi, komşu seçenek de iyi
(hizli5 <-> hizli8; kur_sakin komşusuz).
"""
import pandas as pd

from . import featlab

NEIGHBORS = {"kur_hizli5": ["kur_hizli8"], "kur_hizli8": ["kur_hizli5"], "kur_sakin": []}
LIMITS = {"kur_hizli5": (">=", 0.05), "kur_hizli8": (">=", 0.08), "kur_sakin": ("<=", 0.01)}


def make(kind):
    def adjust(g, prices):
        op, lim = LIMITS[kind]
        g = g.merge(adjust.kur, on="date", how="left")
        bad = (g["kur20"] >= lim) if op == ">=" else (g["kur20"] <= lim)
        return g[~bad.fillna(False)].drop(columns=["kur20"])
    return adjust


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    fx = prices[prices["yf_symbol"] == "USDTRY=X"].set_index("date").sort_index()["close"]
    if len(fx) < 500:
        print(f"USDTRY=X fiyatı yok ya da kısa ({len(fx)} gün): deney yapılamadı")
        raise SystemExit(0)
    kur = (fx / fx.shift(20) - 1).rename("kur20").reset_index()
    adjusts = {k: make(k) for k in NEIGHBORS}
    for a in adjusts.values():
        a.kur = kur
    featlab.run(adjusts, ("BIST",), NEIGHBORS, "kurlab")


if __name__ == "__main__":
    main()
