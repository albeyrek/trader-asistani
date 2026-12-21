"""Erken giriş testi: zirveye çıkmış / son ayda çok koşmuş adayları elemek ya da erken olanları öne almak sonucu iyileştirir mi?

python -m scanner.erkenlab        (bulutta: .github/workflows/analyst.yml, modül "erkenlab")

Kullanıcı gözlemi: önerilen hisselerin çoğu zaten zirve yapmış oluyor. Özellikler adayın gününe kadar hesaplanır (learn örneklerindeki
dist_high: 52 haftalık zirveye uzaklık %, ret_1m: son 1 ayın getirisi %). Taban = canlı düzen (ABD'de sıkışma öne alma açık, eşit puanlılar
sembole göre sıralı). Seçenekler (iki piyasa ayrı), üç aile ve her ailede komşu:
  zirve:  z5 (asıl) zirveye %5'ten yakın adaylar elenir;   z10 (komşu) %10'dan yakın elenir
  koşu:   k15 (asıl) son ay %15'ten fazla yükselenler elenir;  k10 (komşu) %10'dan fazla yükselenler elenir
  öne al: o5 (asıl) zirvenin en az %5 altındakiler sıralamada öne alınır (elenmez); o10 (komşu) en az %10 altındakiler öne alınır
Kabul (aile için asıl seçenek hepsini, komşu ilk dört şartı geçmeli; abdlab ile aynı sıkı şart): yıllık getiri >= şimdikinden +3 puan; getiri/düşüş
oranı yüksek; en büyük düşüş en çok 2 puan kötü; yılların >= %60'ında şimdikinden iyi; iki yarıda da (2018-2022, 2023-2026) iyi; en iyi yıl
çıkarılınca da iyi. Geçen aile canlıya alınabilir (ayrı PR). Bu, çoklu test nedeniyle (trials.json) sıkı tutulan şarttır.
"""
import sys

import numpy as np

from . import featlab, squeeze
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .abdlab import passes

VARIANTS = {"z5": ("elen", "dist_high", 5), "z10": ("elen", "dist_high", 10), "k15": ("elen", "ret_1m", 15),
            "k10": ("elen", "ret_1m", 10), "o5": ("one", "dist_high", 5), "o10": ("one", "dist_high", 10)}
FAMILIES = {"zirve": ("z5", "z10"), "kosu": ("k15", "k10"), "one": ("o5", "o10")}
NEIGHBORS = {k: [] for k in VARIANTS}


def make(kind):
    how, col, lim = VARIANTS[kind]

    def adjust(g, _prices):
        if col == "dist_high":
            far = g["dist_high"] <= -lim  # zirvenin en az %lim altında
            return g[far] if how == "elen" else g.assign(quality=g["quality"] + np.where(far, featlab.BOOST, 0.0))
        return g[~(g["ret_1m"] > lim)]
    return adjust


def decide(rows: dict) -> dict:
    checks = {k: passes(r, rows["simdiki"]) for k, r in rows.items() if k != "simdiki"}
    for k, c in checks.items():
        rows[k]["checks"] = c
    adopted = [fam for fam, (main, nb) in FAMILIES.items() if checks[main]["all"] and checks[nb]["first4"]]
    return {"chosen": adopted[0] if adopted else None, "passed": [k for k, c in checks.items() if c["all"]], "families": adopted}


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")  # piyasalar ayrı ayrı çalıştırılabilir (önbellekte ABD verisi yoksa)
    sq = make_squeeze("e30")
    if "US" in markets:
        sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)

    def base(g, m):
        g = tiebreak(g, m)
        return sq(g, prices) if m == "US" and hasattr(sq, "cache") else g

    featlab.run({k: make(k) for k in VARIANTS}, markets, NEIGHBORS, "erkenlab", base=base, decide=decide)


if __name__ == "__main__":
    main()
