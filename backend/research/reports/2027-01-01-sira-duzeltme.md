# Sanal portföyde gün içi sıralama hatası – 2027-01-01
**Özet:** `paper.simulate` aynı günün adaylarını kararsız (unstable) bir sıralamayla diziyordu: yer dolduğunda listenin üstündekiler değil, rastgele birileri alınıyordu ve geçmişe ilgisiz bir liste eklemek bile sonucu değiştiriyordu. Düzeltildi. Günlük öneriler etkilenmedi (hata yalnızca sanal portföyde ve geçmiş testlerdeydi). Canlıdaki iki karar aynı şartlarla yeniden sınandı: **ABD'de sıkışma önceliği doğrulandı; BIST'te model sıralaması "KALSIN"dan "BELİRSİZ"e düştü** (model daha iyi, ama iki dönem şartı tutmuyor). Önceden yazıldığı gibi BELİRSİZ'de canlı düzen değişmez.

## Nasıl bulundu
31 Aralık gecesi aynı taramada ABD portföyü sağlık ekranında %-2,67, portföy ekranında %-3,70 çıktı. Gerçek fiyatlarla yeniden oynatınca: eski kodla son günün listesi varken %-2,09, yokken %-1,02; düzeltilmiş kodla ikisi de %-1,07. Gün içi sıra 40 kez rastgele karıştırılınca ABD %-2,1 ile %-1,0 arasında oynuyor; BIST hep %-1,31 (yer sınırına takılmıyor, yayınlanan rakam doğru). Yayınlanan ABD rakamıyla kalan fark, 10 yer dolunca zincirleme ayrışan işlemlerden ve indirilen fiyatların temettüye göre düzeltilmiş olmasından geliyor.

## 1. Canlı kararlar (modelportfoylab, 23 Aralık'takiyle aynı düzen ve şart; fiyatlar güncel)
| 20 tekrarın ortancası | 23 Aralık (hatalı) | 1 Ocak (düzeltilmiş) |
|---|---|---|
| BIST model: yıllık / düşüş / ort. R | %58,6 / %-30,3 / 0,80 | %58,0 / %-30,2 / 0,83 |
| BIST kural | %56,2 / %-29,5 / 0,70 | %53,6 / %-29,5 / 0,70 |
| model kuraldan iyi | 14/20, +2,0 puan | **16/20, +4,0 puan** |
| iki dönem farkı (2022 ve öncesi / 2023 ve sonrası, birleşik) | +57,6 / +14,4 | **-3,4** / +36,3 |
| BIST kararı | KALSIN | **BELİRSİZ** (iki dönem şartı) |
| ABD canlı (kural + sıkışma) | %3,9 / %-41,8 | %4,3 / %-45,7 |
| ABD sade | %-1,0 / %-49,7 | %-1,8 / %-52,6 |
| sıkışma sadeden iyi | 18/20, +5,3 puan | **19/20, +6,1 puan** |
| ABD hem getiride hem düşüşte endeksten kötü | 18/20 | 19/20 → DENEYSEL kalır |

BIST'te modelin üstünlüğü son yıllardan geliyor; 2019-2022'de kuralla başa baş. Fiyat verisi de iki test arasında yenilendiği için farkın tamamı sıralama düzeltmesine bağlanamaz.

## 2. Yönetici alımları (27 Aralık deneyi, aynı veri ve şart)
| 20 tekrarın ortancası | Hatalı | Düzeltilmiş |
|---|---|---|
| canlı | %5,0 | %3,8 |
| al90 (asıl) | %6,6 (17/20, +1,8) | %5,1 (17/20, **+1,1**) |
| al60 / al120 (komşu) | %9,1 / %4,7 | %8,2 / %2,4 |
| sahte | %2,7 | %2,7 |

Karar yine **GEÇMEDİ** (ortanca +1,1 < +3; al120 5/20; sahteye karşı ortanca +1,99 < +2). Hiçbir düzen hiçbir tekrarda S&P 500'ü (%12,9) geçmedi.

## Önceki deneyler
Aynı hesabı kullanan önceki portföy deneylerinde bu gürültü iki kola da eşit karışıyordu; tek çalıştırmalı olanlar daha çok etkilenmiştir. Hepsi yeniden çalıştırılmadı. Sonucu sınırda kalan bir fikir yeniden açılırsa düzeltilmiş hesapla ve aynı şartla sınanmalı.
