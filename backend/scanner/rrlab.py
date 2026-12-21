"""Risk/ödül en az 3 kuralı: planın ödül/risk oranı (rr) 3'ün altındaki adaylar elenirse sonuç iyileşir mi?

python -m scanner.rrlab        (bulutta: .github/workflows/analyst.yml, modül "rrlab")

rr = adayın planındaki ödül/risk (hedef 1'e uzaklık / stopa uzaklık; learn örneklerindeki "rr"). Seçenekler (iki piyasa ayrı,
canlı kurallar ve portföy düzeni aynen; eşit puanlı adaylar sembole göre sıralanır):
  rr25: rr < 2,5 elenir     rr30: rr < 3,0 elenir (istenen kural)     rr35: rr < 3,5 elenir
Kabul: exitlab.better (getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı <= 2 puan, ya da yıllık getiri en az 3 puan iyi ve
oran kötüleşmiyor), yılların >= %60'ında şimdikinden iyi, komşu seçenek de iyi (rr25 <-> rr30 <-> rr35: rr30'un komşuları rr25 ve rr35).
"""
from . import featlab
from .abdlab import base

MIN_RR = {"rr25": 2.5, "rr30": 3.0, "rr35": 3.5}
NEIGHBORS = {"rr25": ["rr30"], "rr30": ["rr25", "rr35"], "rr35": ["rr30"]}


def make(kind):
    def adjust(g, _prices):
        return g[g["rr"] >= MIN_RR[kind]]
    return adjust


def main() -> None:
    featlab.run({k: make(k) for k in MIN_RR}, ("BIST", "US"), NEIGHBORS, "rrlab", base=base)


if __name__ == "__main__":
    main()
