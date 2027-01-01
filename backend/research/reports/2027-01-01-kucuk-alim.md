# Çok küçük alımlar yer tutmasın mı? – 2027-01-01
**Özet:** Kasada para bitmişken yapılan çok küçük alımları engelleyen kural iki piyasada da **GEÇMEDİ**. ABD'de sonucu kötüleştirdi, BIST'te hafif iyileştirdi ama önceden yazılan şarta yetmedi. Canlıda hiçbir şey değişmedi; kullanıcının yapması gereken bir şey yok.

_Deney ve seçenek sayısı: `research/trials.json`._

## Soru
ABD sanal portföyü 16 Kasım 2026'da kasada 17 dolar varken 1 adet EVC (10 dolar) aldı; bu alım 10 yerden birini dört hafta tuttu. Planlanan adedin belli bir payından azı alınabiliyorsa hiç almamak (emir ömrü bitene dek beklemek) daha mı iyi?

## Önceden yazılan şart
Seçenekler ve şart, sonuçtan önce `d309ab3` ile gönderildi (`scanner/kucukalimlab.py`, `requests/2027-01-01-kucuk-alim.json`). Asıl seçenek m50 (planın en az yarısı), komşular m25 ve m75; 2018'den beri, canlı sıralama ve portföy düzeniyle, 20 eşli tekrar.

## Sonuç (20 tekrarın ortancası)
| | Yıllık | En büyük düşüş | Ort. R | Alım | Yıllıkta şimdikinden iyi | Ortanca fark |
|---|---|---|---|---|---|---|
| BIST şimdiki | %41,9 | %-30,2 | 0,62 | 1440 | | |
| BIST m25 | %44,1 | %-30,3 | 0,61 | 1430 | 15/20 | +1,2 |
| **BIST m50 (asıl)** | %44,4 | %-30,4 | 0,62 | 1394 | 15/20 | **+1,3** |
| BIST m75 | %45,3 | %-29,9 | 0,64 | 1361 | 16/20 | +3,2 |
| ABD şimdiki | %4,2 | %-45,7 | 0,10 | 979 | | |
| ABD m25 | %3,6 | %-50,5 | 0,09 | 984 | 6/20 | -0,5 |
| **ABD m50 (asıl)** | %2,9 | %-49,6 | 0,07 | 956 | 6/20 | **-0,8** |
| ABD m75 | %2,5 | %-52,5 | 0,08 | 922 | 5/20 | -1,4 |

Endeks aynı dönemde: BIST yıllık %30,4, ABD %11,9.

| Şart (m50) | BIST | ABD |
|---|---|---|
| belirgin iyileşme >= 14 tekrar | 6 ✗ | 1 ✗ |
| yılların >= %60'ında iyi | %50 ✗ | %44 ✗ |
| iki dönemde de geride değil | ✓ | ✗ (2023 sonrası -13,0) |
| düşüş en çok 2 puan kötü | -0,3 ✓ | -4,6 ✗ |
| komşular >= 14 tekrar | 15 ve 16 ✓ | 6 ve 5 ✗ |
| **Karar** | **GEÇMEDİ** | **GEÇMEDİ** |

## Ne öğrendik
- Küçük alımlar sanıldığı kadar seyrek değil: planın yarısının altında kalanlar BIST'te %10,9, ABD'de %9,4 (tekrar 0). "ETKİSİZ" çıkması beklenen BIST de eşiğin (%5) üstünde.
- Küçük alımlar hatalı görünse de zararlı değil. ABD'de engellenince düşüş büyüdü; neden ayrıca sınanmadı, muhtemelen aynı para daha az hisseye dağıldığı için.
- Kararlılık (bilgi): başlangıç parası %1 oynatılınca yıllık getirinin gezdiği aralık BIST'te 2,4 puandan 0,1 puana indi, ABD'de inmedi (2,2 -> 2,4). Kural, çıkış noktası olan ABD oynaklığını çözmüyor. ABD sanal portföyünün iki aylık rakamı yarım puan kadar oynak kabul edilerek okunmalı.
- BIST'te m75 asıl seçenekten iyi göründü (+3,2; 16/20). Asıl seçenek değildi, sonuçtan sonra fark edildi: kanıt sayılmaz ve uygulanmaz.

## Önceki rapora düzeltme
`2027-01-01-sira-duzeltme.md`, yayınlanan ABD rakamıyla yeniden oynatma arasındaki farkı temettü düzeltmesi ve zincirleme ayrışmaya bağlamıştı. Asıl neden başka: Yahoo, VRNS'nin fiyat geçmişini silmiş (son günlerde tek fiyat ve sıfır hacim; büyük olasılıkla borsadan çıktı). Bulut eski fiyatları saklıyor, sonradan indirilen veride ise yok. Ham ve temettü düzeltmeli fiyatlar arasındaki fark yalnızca 0,06 puan. Düzeltmeden sonraki ilk taramada iki ekran aynı rakamı verdi: BIST %-1,31, ABD %+0,07.
