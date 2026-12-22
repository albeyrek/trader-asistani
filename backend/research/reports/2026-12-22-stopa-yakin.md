# Haftalık analiz – 2026-12-22 (stopa yakın alım, ara dip, ABD sıkışma kuralının tekrarı)
**Özet:** Kullanıcının fikri sınandı: öneriyi tepeye yakın değil, stopa (yerel dibe) yakın fiyattan almak. **Geçmedi**; kayıplar küçülüyor ama en iyi hisseler o fiyata çoğunlukla geri dönmüyor. "Ara dipten dönen hisseler" listesi de geçmedi. Deney sırasında ABD testinin veri yenilenince çok oynadığı görüldü; canlıdaki ABD sıkışma kuralı aynı şartlarla tekrarlandı ve **yine geçti**, ama ABD stratejisinin beklenen getirisi daha önce yazılandan düşük, düşüşü daha büyük. Canlı kurallar değişmedi.

Şartlar sonuçtan önce `yakinlab.py` ve istek dosyalarında yazıldı, değiştirilmedi.

## 1. Aynı aday, stopa yakın emir
Emir üst sınırı = stop + f x (planlanan giriş − stop); y50: f = 0,50 (asıl), y35 ve y65 komşu; 10 iş günü beklenir. y50_5: 5 gün (bilgi).

| Piyasa | Seçenek | Yıllık | En büyük düşüş | Oran | İşlem | Kazanan | Ort. R | Zarar edenlerin ortanca kaybı |
|---|---|---|---|---|---|---|---|---|
| BIST | bugünkü | %37,4 | %-30,7 | 1,22 | 1581 | %41 | 0,56 | %-8,6 |
| BIST | **y50** | %19,8 | %-31,1 | 0,64 | 1024 | %27 | 0,63 | %-4,8 |
| BIST | y35 | %6,6 | %-38,1 | 0,17 | 913 | %20 | 0,61 | %-3,5 |
| BIST | y65 | %25,0 | %-33,8 | 0,74 | 1163 | %30 | 0,56 | %-6,0 |
| BIST | y50_5 | %20,9 | %-30,5 | 0,69 | 891 | %28 | 0,77 | %-4,8 |
| ABD | bugünkü | %3,6 | %-53,8 | 0,07 | 1021 | %35 | 0,10 | %-7,2 |
| ABD | **y50** | %0,2 | %-39,6 | 0,00 | 764 | %22 | 0,10 | %-4,0 |
| ABD | y35 | %5,9 | %-31,3 | 0,19 | 692 | %19 | 0,23 | %-2,9 |
| ABD | y65 | %4,3 | %-33,9 | 0,13 | 830 | %26 | 0,12 | %-4,8 |
| ABD | y50_5 | %4,6 | %-25,5 | 0,18 | 609 | %23 | 0,19 | %-3,8 |

- Karar: **geçmedi (iki piyasada).** BIST'te yıllık getiri yarıya indi. ABD'de düşüş küçüldü ama getiri şartı (+3 puan) hiçbir seçenekte tutmadı; ABD tabanı da oynak (bölüm 3).
- Neden: bugünkü düzende kazanan işlemlerin BIST'te %76'sı, ABD'de %67'si 10 iş günü içinde y50 fiyatına hiç dönmedi. (Zarar eden işlemler stopa giderken o fiyattan geçtiği için "dönenlerin" ortalaması tanım gereği düşüktür; tek başına kanıt sayılmaz.)

## 2. Ara dipten dönüş (yükselen hissede yerel dibe yakın alım)
| Piyasa | Seçenek | Yıllık | En büyük düşüş | İşlem | Ort. R | Ortanca stop uzaklığı |
|---|---|---|---|---|---|---|
| BIST | **d3** | %11,4 | %-30,4 | 1389 | 0,30 | %6,5 |
| BIST | d2 / d4 | %11,2 / %13,6 | %-32,5 / %-29,8 | 1412 / 1244 | 0,30 / 0,30 | %6,5 |
| ABD | **d3** | %2,2 | %-39,5 | 2061 | 0,01 | %4,5 |
| ABD | d2 / d4 | %0,8 / %-1,4 | %-35,7 / %-35,5 | 2037 / 2066 | 0,01 / 0,06 | %4,5 |

- Karar: **strateji de radar da geçmedi (iki piyasada).** BIST'te getiri ve ort. R şartları tuttu; getiri/düşüş oranı (0,37; şart 0,7), düşüş (şart %-25) ve 2023 sonrası (toplamda ekside) tutmadı.

## 3. ABD sıkışma kuralının tekrarı ve test oynaklığı
Aynı kurallarla ABD tabanı 22 Aralık'ta yıllık %7,46 / düşüş %-35,4'ten %3,56 / %-53,8'e geldi. Çıkış kuralları ve çıkarılan hisseler aynıydı; değişen, her çalıştırmada yeniden indirilen fiyat geçmişi ve son 10 haftanın adaylarıydı. Küçük farklar portföyde hangi adayın yer bulduğunu değiştiriyor, etkisi yıllara yayılıyor.

| ABD (abdlab, aynı şartlar) | 20 Aralık | 22 Aralık tekrarı |
|---|---|---|
| kuralsız | %-2,0 / %-44,4 | %-3,6 / %-53,8 |
| **e30 (canlıdaki kural)** | %7,8 / %-36,2 | %3,6 / %-54,4 |
| e25 (komşu) | %3,2 / %-46,2 | %5,2 / %-43,0 |
| e35 (komşu) | %10,4 / %-32,9 | %5,5 / %-33,5 |

- **Üstünlük tekrarlandı:** e30 yine bütün şartları geçti (+7,1 puan), komşuları da. Kural canlıda kalıyor.
- **Düşüşü azaltma etkisi tekrarlanmadı** (%-54,4'e karşı %-53,8). Önceki raporda ve uygulamada yazan "düşüş %-44 -> %-36" ifadesine güvenilmemeli.
- **Mutlak seviye zayıf:** aynı dönemde ABD endeksi yıllık %11,9, en büyük düşüşü %-33,9. ABD hisse önerileri testte endeks fonunun gerisinde.
- Ders: ABD'de birkaç puanlık tek çalıştırma farkı gürültü olabilir. Bundan sonraki ABD deneyleri birden çok çalıştırmayla (ör. küçük veri oynatmalarıyla) değerlendirilmeli; yol haritasına eklendi. BIST tabanı daha durağan (aynı günlerde %37-42).

Çoklu test notu: deney sayacı `research/trials.json` içinde güncellendi. Getiriler BIST'te nominal TL'dir.

## Sıradaki
- ABD testini sağlamlaştırmak: aynı deneyi küçük veri oynatmalarıyla birkaç kez çalıştırıp dağılımı raporlamak.
- ABD sıkışma kuralının canlı değerlendirmesi 15 Şubat 2027'de, önceden yazılmış geri alma kuralıyla (değişmedi).
