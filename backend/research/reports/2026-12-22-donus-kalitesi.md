# Haftalık analiz – 2026-12-22 (dipten dönüş kalitesi)
**Özet:** Dipten dönüş (CHoCH) sinyallerini daha sağlam yapacak ek şart arandı: tetik günü hacmi yüksek olanlar ve stopu dar olanlar. **İki piyasada da hiçbiri geçmedi**, dolayısıyla "kaliteli dönüş" işareti eklenmedi. Yalnızca bilgi amaçlı bakılan "zayıf piyasada dönüş" iki piyasada da daha iyi görünüyor; bu sonuçtan sonra fark edilmiş bir gözlem olduğu için karar dayanağı sayılmadı, ileriye dönük izleneceğiz.

Taban: dipten CHoCH, hedef 3R, en çok 40 gün, günde en çok 5 sinyal, canlı portföy düzeni, tek başına (BIST ve ABD ayrı). Şartlar sonuçtan önce `donuslab.py` ve istek dosyasında yazıldı ve değiştirilmedi.

## Sonuçlar
| Seçenek | BIST yıllık | BIST ort. R | BIST işlem | ABD yıllık | ABD ort. R | ABD işlem |
|---|---|---|---|---|---|---|
| taban | %6,5 | 0,47 | 257 | %8,5 | 0,18 | 685 |
| hacim15 (hacim ≥ 1,5 kat) | %5,5 | 0,51 | 184 | %3,8 | 0,10 | 550 |
| hacim20 (komşu, ≥ 2 kat) | %3,4 | 0,44 | 133 | %0,2 | 0,04 | 396 |
| dar8 (stop ≤ %8) | %0,7 | 0,42 | 30 | %5,8 | 0,21 | 522 |
| dar5 (komşu, ≤ %5) | %-0,1 | -1,0 | 1 | %2,8 | 0,23 | 175 |
| zayıf piyasa (bilgi) | %3,9 | 0,92 | 69 | %4,9 | 0,33 | 159 |
| güçlü piyasa (bilgi) | %3,2 | 0,34 | 203 | %6,4 | 0,17 | 602 |

## Karar
- **Hacim şartı: geçmedi (iki piyasada).** Ort. R tabana göre +0,10 artmadı (BIST +0,04, ABD -0,08), yıllık getiri tabanın altında kaldı, komşu da tutmadı. Yüksek hacimli dönüş daha iyi değil.
- **Dar stop şartı: geçmedi (iki piyasada).** BIST'te sadece 30 işlem (şart ≥ 120), dar5'te 1 işlem; ABD'de dar8 ort. R +0,03 (şart +0,10), yıllık getiri düştü. Yalnızca ABD komşusu (dar5) kendi küçük şartını geçti, bu karar için yetmez.
- **Sonuç:** "Kaliteli dönüş" işareti radara ve filtreye **eklenmedi**; uygulamada değişiklik yok.

## Zayıf piyasa gözlemi (bilgi, karar yok)
- Endeks 200 günlük ortalamanın altındayken verilen dönüşler iki piyasada da daha iyi: BIST 0,92R (taban 0,47R, 69 işlem), ABD 0,33R (taban 0,18R, 159 işlem). Yön tutarlı, mantıklı da (düşüşten dönüş, düşen piyasada daha belirgin) ama bu seçenek önceden "yalnızca bilgi" diye yazıldığı için ve sonuç görüldükten sonra öne çıktığı için kabul sayılmaz; üstelik BIST'te işlem sayısı az.
- Çoklu test uyarısı: bugüne dek 24 deney, en az 111 seçenek x piyasa denendi; şans eseri parlayan bir dilim olma ihtimali gerçek.
- Yapılacak: yeni veri birikince (en az 8 hafta, Şubat 2027) bu veride hiç görülmemiş dönemde aynı dilimi test etmek. O zamana kadar uygulamaya girmez.

## Sıradaki
- ABD erken giriş, LambdaRank karşılaştırması ve öğrenme işi aynı gece akışında çalıştı/çalışıyor; sonuçları ayrı raporlanacak.
