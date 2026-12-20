"""İlk stop mesafesi testi: stopu daha yakın ya da daha uzak koymak sonucu iyileştirir mi?

python -m scanner.stoplab        (bulutta: .github/workflows/analyst.yml, modül "stoplab")

Yeni stop = giriş bölgesi üst sınırı - k * (üst sınır - planın stopu). Pozisyon büyüklüğü riske göre hesaplandığından uzak stop
daha az lot, yakın stop daha çok lot demektir (işlem başına risk sabit). Hedef, iz süren stop ve çıkış kuralı değişmez.
Seçenekler (iki piyasa ayrı; canlı kurallar ve portföy düzeni aynen; k=1 şimdiki):
  stop080: k = 0,8     stop125: k = 1,25     stop150: k = 1,5
Kabul: exitlab.better (getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı <= 2 puan, ya da yıllık getiri en az 3 puan iyi ve
oran kötüleşmiyor), yılların >= %60'ında şimdikinden iyi, komşu seçenek de iyi (stop125 <-> stop150; stop080 komşusuz).
"""
from . import featlab

K = {"stop080": 0.8, "stop125": 1.25, "stop150": 1.5}
NEIGHBORS = {"stop080": [], "stop125": ["stop150"], "stop150": ["stop125"]}


def make(kind):
    def adjust(g, _prices):
        ref = g["entry_high"]
        new = ref - K[kind] * (ref - g["stop"])
        return g.assign(stop=new)[new > 0]
    return adjust


def main() -> None:
    featlab.run({k: make(k) for k in K}, ("BIST", "US"), NEIGHBORS, "stoplab")


if __name__ == "__main__":
    main()
