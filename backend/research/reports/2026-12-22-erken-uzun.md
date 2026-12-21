# Haftalık analiz – 2026-12-22 (erken giriş ve BIST uzun vade)
**Özet:** Kullanıcı gözlemi: önerilerin çoğu zaten zirve yapmış. Zirvedekileri elemek ya da zirvenin altındakileri öne almak BIST'te sonucu **iyileştirmedi, kötüleştirdi**; son ayda çok koşmuşları elemek hafif iyi ama sıkı şartı geçmedi. Uzun vade için BIST'te aylık momentum endeksi geçemedi; 52 hafta zirvesine yakınlık portföyü getiride önde ama düşüş ve maliyet şartlarını geçemedi. ABD kısmı (önbellekte ABD verisi olmadığından) gece taramasından sonra çalıştırılacak.

## Deney 1: Erken giriş (BIST)
Önceden yazılan sıkı şart: yıllık +3 puan, oran yüksek, düşüş ≤ 2 puan kötü, yılların %60'ı, iki yarı, en iyi yıl çıkarılınca da; komşu ilk dört şartı geçer.

| Seçenek | Yıllık getiri | En büyük düşüş | Oran | Ort. R |
|---|---|---|---|---|
| şimdiki | %42,2 | %-30,5 | 1,39 | 0,57 |
| z5 (zirveye %5'ten yakınlar elenir) | %36,3 | %-31,8 | 1,14 | 0,49 |
| z10 (zirveye %10'dan yakınlar elenir) | %35,8 | %-31,2 | 1,15 | 0,53 |
| k15 (son ay %15'ten fazla yükselenler elenir) | %44,0 | %-28,6 | 1,54 | 0,65 |
| k10 (son ay %10'dan fazla yükselenler elenir) | %44,2 | %-30,1 | 1,47 | 0,66 |
| o5 (zirvenin ≥ %5 altındakiler öne alınır) | %35,0 | %-31,8 | 1,10 | 0,50 |
| o10 (zirvenin ≥ %10 altındakiler öne alınır) | %42,4 | %-30,7 | 1,38 | 0,57 |

- Karar: **hiçbiri geçmedi.** Zirvedeki adaylar BIST'te daha iyi sonuç veriyor; "zirve yapmış" olmak testte olumsuz değil. Son ayda çok koşanları elemek (k15) yıllık +1,8 puan ve oran +%11 getirdi, +3 puan şartını geçemedi: ileride yeniden bakılabilir.

## Deney 2: BIST uzun vade (aylık yeniden dengeleme)
| Strateji | Yıllık getiri | En büyük düşüş | Sharpe | Endeksi geçtiği yıl |
|---|---|---|---|---|
| XU100 (endeks) | %28,4 | %-25,5 | 0,98 | – |
| mom_20_trend | %18,3 | %-60,7 | 0,66 | 3/9 |
| mom_50_trend | %24,1 | %-48,3 | 0,82 | 3/9 |
| hi52_20_trend | **%36,7** | %-38,0 | 1,09 | 7/9 |

- Karar: **uygulanmadı.** Momentum ailesi endeksin gerisinde. hi52_20_trend getiri, Sharpe, yıl ve iki yarı şartlarını geçti ama düşüşü endeksten 12,5 puan kötü (şart ≤ 5) ve maliyet 2 katında artı +3 puanı koruyamadı. Kanıt olarak yetersiz; ileriye dönük izlemeye değer.
- Not: önceki hacim, sıkışma ve R/R sonuçları gibi bu da nominal TL'dir; enflasyon yüksek olduğundan endeks getirisi zaten yüksektir.

## Uygulananlar (kullanıcı onayıyla, deneysel ve asıl öneriden ayrı)
- **Dönüş radarı:** CHoCH dipten dönüş adayları ayrı bir kartta (stop dibin altında, hedef 3R). Tek başına testte BIST +0,42R, ABD +0,18R; sıkı kabul şartını geçmediği için asıl listeye ve risk hesabına karışmıyor.
- **BIST uzun vade kartı:** kanıtlanmış yaklaşım (endeks fonu) ve deneysel 52 hafta zirvesi liderleri listesi; 22 Aralık 2026'dan itibaren ileriye dönük test (XU100'e karşı). Endeks 200 günlük ortalamanın altındaysa liste boş ("nakitte").
- Veri her gün dışa aktarımla `radar.json` olarak gelir (`scanner/radar.py`).

## Sıradaki
- ABD'de erken giriş testi (önbellekte ABD verisi gelince), LambdaRank karşılaştırması ve öğrenme işi.
- BIST uzun vade ileri testinin 8 haftalık değerlendirmesi (forward.json'a eklendi).
