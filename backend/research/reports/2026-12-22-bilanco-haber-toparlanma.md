# Haftalık analiz – 2026-12-22 (bilanço, tüm haberler, onaylı toparlanma)
**Özet:** Kullanıcının isteğiyle üç fikir sınandı: bilanço verisini modele eklemek, bütün KAP haberlerini analizle aynı modelde kullanmak ve dipten yükselişe geçtiği onaylanan hisseleri toplamak. **Hiçbiri önceden yazılan şartı geçmedi; canlı kurallar, sıralama ve uygulama değişmedi.** En yakın sonuç BIST'te toparlanma: strateji şartlarının altısını geçti, yıllık getiride (%7,8; şart %10) kaldı.

Şartlar sonuçtan önce modüllerde (`bilancolab.py`, `haberlab.py`, `toparlanmalab.py`) ve istek dosyalarında yazıldı, değiştirilmedi.

## 1. Bilanço özellikleri (BIST)
Veri: İş Yatırım mali tabloları, 332 şirket, 11.872 dönem; rakam yalnızca yayınlandığı günden sonra kullanıldı (yayın günlerinin %87'si KAP'tan, kalanı güvenli gecikmeyle). Örneklerin %96'sında veri var.

| Model | İlk 5 ort. R | Kurallara karşı t | Bugünkü modele karşı |
|---|---|---|---|
| doğrusal + sektör (bugünkü şampiyon) | +0,91 | 2,58 | – |
| + bilanço (asıl aday) | +0,88 | 2,13 | -0,03R (t -1,17) |
| + bilanço ve değerleme (bilgi) | +0,84 | 1,48 | -0,07R (t -2,48) |
| + bilanço, ağaç modeli (bilgi) | +0,76 | 0,17 | -0,15R (t -2,62) |

- Karar: **geçmedi.** Veri kapsamı şartı tuttu, sonuç veri eksikliğinden değil. Birkaç haftalık işlemlerde bilanço bilgisi sıralamaya katkı vermiyor.

## 2. Bütün KAP haberleri + analiz (BIST)
269.308 bildirim (2016-11 – 2026-12), 11 özellik: sayı, yoğunluk, 7 ve 28 günlük duygu, geri alım, temettü, pay işlemi, yeni iş, bedelli, bedelsiz, tedbir. Örneklerin %98'inde haber geçmişi var.

| Model | İlk 5 ort. R | Kurallara karşı t | Bugünkü modele karşı |
|---|---|---|---|
| doğrusal + sektör (bugünkü şampiyon) | +0,91 | 2,59 | – |
| + bütün KAP haberleri (asıl aday) | +0,88 | 2,12 | -0,03R (t -0,87) |
| + bütün KAP haberleri, ağaç modeli (bilgi) | +0,81 | 1,03 | -0,10R (t -1,81) |

- Karar: **geçmedi.** 8 yılın yalnızca 3'ünde bugünkü modelden iyi. Öğrenilen ağırlıkların hepsi küçük. Kötü haberli adayı eleme kuralı olduğu gibi kalıyor (bu deney onu sınamadı).
- Sınır: duygu, anahtar kelime kurallarıyla ölçülüyor; bildirimin içeriğini (ör. sözleşmenin şirkete göre büyüklüğü) anlamıyor. Basın haberlerinin geçmişi yoktu; 22 Aralık 2026'dan itibaren arşivleniyor.

## 3. Dipten yükselişe geçtiği onaylanan hisseler
Zirvesinden en az %30 düşmüş, dibi en az 20 gün geride, yükselen 50 günlük ortalamanın üstünde, 20 günlük kırılım yapmış, endeksten güçlü ve zirvesinin en az %15 altında (d25 ve d35 komşular). Hedef 3R, en çok 40 gün.

| Piyasa | Seçenek | Yıllık | En büyük düşüş | Oran | İşlem | Ort. R |
|---|---|---|---|---|---|---|
| BIST | **d30 (asıl)** | %7,8 | %-9,8 | 0,80 | 320 | 0,41 |
| BIST | d25 | %8,1 | %-10,2 | 0,79 | 337 | 0,41 |
| BIST | d35 | %6,0 | %-11,4 | 0,52 | 274 | 0,38 |
| BIST | bugünkü radar (CHoCH) | %6,4 | %-13,4 | 0,48 | 255 | 0,47 |
| ABD | **d30 (asıl)** | %0,4 | %-37,1 | 0,01 | 713 | 0,04 |
| ABD | d25 | %-0,7 | %-45,9 | -0,02 | 713 | 0,02 |
| ABD | d35 | %4,5 | %-34,3 | 0,13 | 700 | 0,10 |
| ABD | bugünkü radar (CHoCH) | %8,3 | %-25,1 | 0,33 | 674 | 0,18 |

- **BIST: geçmedi.** Strateji şartında yalnızca yıllık getiri eksik (%7,8; şart %10). Radar şartında ort. R bugünkü radardan düşük (0,41'e karşı 0,47; şart +0,05 fazlası). Buna karşın düşüşü daha küçük, oranı daha yüksek ve 9 yılın 7'si artıda.
- **ABD: açıkça geçmedi.** Onay beklemek sonucu kötüleştirdi; ilk dönüş işareti (CHoCH) daha iyi.
- Sonuç: dönüş radarı bugünkü tanımıyla kalıyor; "yükselişi onaylı" işareti eklenmedi.

Çoklu test notu: deney sayacı `research/trials.json` içinde güncellendi. Getiriler nominal TL'dir.

## Sıradaki
- BIST toparlanma yeni veriyle (en az 8 hafta, Şubat 2027) aynı tanımla yeniden sınanabilir; şart gevşetilmeyecek.
- Yeni özellik eklemek arka arkaya üç kez katkı vermedi. Öncelik canlı izleme: BIST canlı sonucu beklentinin altında (18 işlemde -0,33R).
