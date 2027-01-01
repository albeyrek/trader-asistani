# ABD yönetici alımları – 2026-12-27
**Özet:** Yöneticisi son 90 günde kendi parasıyla en az 50.000 $'lık hisse almış ABD adayını listenin başına koymak **geçmedi**: bugünkü listeden iyi (20 tekrarın 17'sinde, ortanca +1,8 puan) ama önceden yazılan +3 puanın altında ve 120 günlük komşusu iyileştirmiyor. İşaret bilgi taşıyor gibi görünüyor (karıştırılmış sahte işareti 18 tekrarda yendi), ama hiçbir tekrarda S&P 500'ü geçemedi. Canlıda bir şey değişmedi.

_1 Ocak 2027 notu: aşağıdaki sayılar sonradan düzeltilen bir sıralama hatası içeriyor; düzeltilmiş tekrar aynı kararı verdi (al90 +1,1 puan). Bkz. 2027-01-01-sira-duzeltme.md._

Veri: SEC'in üç aylık Form 3/4/5 setleri (39 dosya, 2017 - Eylül 2026), 113.899 yönetici/üye piyasa alımı bildirimi. Kontrol: TSLA 15 Eylül 2025 (999.956.968,78 $) ve INTC 7 Ağustos 2024 (251.925 $) verideki tutarla aynı. Ham veri depoda değil.

## Sonuç (20 eşli tekrarın ortancası, 2018 - Ekim 2026)
| Düzen | Yıllık getiri | En büyük düşüş | Ort. R | Canlıdan iyi | Ortanca fark |
|---|---|---|---|---|---|
| canlı (bugünkü) | %5,0 | %-42,0 | 0,08 | – | – |
| **al90 (asıl)** | %6,6 | %-29,9 | 0,15 | 17/20 | +1,8 |
| al60 (komşu) | %9,1 | %-27,1 | 0,16 | 17/20 | +4,1 |
| al120 (komşu) | %4,7 | %-36,9 | 0,10 | 8/20 | -0,3 |
| sahte (karıştırılmış) | %2,7 | %-36,5 | 0,06 | 7/20 | -2,7 |
| S&P 500 | %12,9 | %-33,9 | | | |

Şartlar: kazanan 17 (tamam), **ortanca +1,8 < +3 (kaldı)**, oran 17 (tamam), düşüş (tamam), iki dönem +12,6 / +2,2 (tamam), **komşular 17 ve 8 (kaldı)**, sahteden iyi 18 ve ortanca +4,0 (tamam), alımlı aday 1.459 (tamam). Karar: **GEÇMEDİ.**

## Okurken
- al60 tek başına bakılsa geçerdi. Ama asıl seçenek 90 gün olarak yazıldı; en iyi çıkanı sonradan seçmek şansı bulgu sanmaktır. Bu yüzden yalnızca yeni veriyle sınanacak (`forward.json`: abd-yonetici-al60).
- 2026'da al90 bugünkü listeden belirgin kötü (ortanca %-22,7'ye karşı %-2,0). 2020 ve 2018'de de geride.
- Fiyat verisinde batmış şirketler yok; yöneticisi alım yapıp batanlar eksik olduğu için gerçek sonuç buradakinden kötüdür.
- Hiçbir ABD düzeni endeksi geçmiyor (al90 0/20, al60 1/20). ABD listesinin "Deneysel" işareti doğru yerinde.

## Yol notu
- SEC, 2026'nın 2. çeyreğinden itibaren dosyaları başka klasöre koyuyor. İlk indirmede iki çeyrek "yayınlanmamış" sanıldı; düzeltildi, eksik dönem artık çalışmayı durduruyor.
