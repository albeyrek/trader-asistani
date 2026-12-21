"""ABD: risk/ödül >= 3 filtresi, şimdiki canlı düzene (sıkışma öne alma + belirlenimli sıralama) göre.

python -m scanner.abdrrlab        (bulutta: .github/workflows/analyst.yml, modül "abdrrlab")

21 Aralık rrlab testinde ABD'de rr30 (rr < 3 elenir) yıllık %-1,3 -> %+5,1 yaptı ama taban zararda olduğundan şart kıyaslayamadı.
Bu yeni test tabanı artık canlıdaki ABD düzeni yapar: sıkışmış (e30) adaylar öne alınır, eşit puanlılar sembole göre sıralanır.
Seçenekler (yalnızca ABD): rr30 (asıl), rr25 ve rr35 (komşular): planın rr değeri eşiğin altındaki aday elenir.
Kabul (abdlab ile aynı sıkı şart; rr30 için hepsi): yıllık getiri >= şimdikinden +3 puan; getiri/düşüş oranı yüksek; en büyük düşüş
en çok 2 puan kötü; yılların >= %60'ında şimdikinden iyi; iki yarıda da (2018-2022, 2023-2026) iyi; en iyi yıl çıkarılınca da iyi.
Devreye alma: rr30 hepsini geçer VE rr25 ile rr35 ilk dört şartı (getiri, oran, düşüş, yıl) geçer.
"""
from . import featlab, squeeze
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .abdlab import passes

MIN_RR = {"rr25": 2.5, "rr30": 3.0, "rr35": 3.5}
NEIGHBORS = {k: [] for k in MIN_RR}


def make(kind):
    def adjust(g, _prices):
        return g[g["rr"] >= MIN_RR[kind]]
    return adjust


def decide(rows: dict) -> dict:
    checks = {k: passes(r, rows["simdiki"]) for k, r in rows.items() if k != "simdiki"}
    for k, c in checks.items():
        rows[k]["checks"] = c
    ok = checks["rr30"]["all"] and checks["rr25"]["first4"] and checks["rr35"]["first4"]
    return {"chosen": "rr30" if ok else None, "passed": [k for k, c in checks.items() if c["all"]]}


def main() -> None:
    from . import paper
    prices, _ = paper.backtest_signals()
    us = prices[~prices["yf_symbol"].str.endswith(".IS")]
    sq = make_squeeze("e30")
    sq.cache = featlab.per_symbol(us, squeeze.feats, squeeze.FEATS)

    def base(g, m):
        g = tiebreak(g, m)
        return sq(g, prices)  # e30: sıkışmış adaylar öne (canlı düzen)

    featlab.run({k: make(k) for k in MIN_RR}, ("US",), NEIGHBORS, "abdrrlab", base=base, decide=decide)


if __name__ == "__main__":
    main()
