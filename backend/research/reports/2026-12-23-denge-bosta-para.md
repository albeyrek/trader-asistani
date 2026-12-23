# Haftalık analiz – 2026-12-23 (dengeli karışım, boşta duran para)
**Özet:** "Daha fazla ve tutarlı kazanç" için iki yaklaşım 20'şer tekrarla sınandı. **Dengeli karışım** (%25 BIST stratejisi + %75 ABD endeksi) **geçmedi**: 20 tekrarın hepsinde daha sakin çıktı ama üstünlüğü tek yıla (2022) dayanıyor. **Boşta duran TL'nin para piyasası fonunda tutulması geçti**: hisse kuralları aynen kalırken yıllık getiri ortanca +10 puan (TL), düşüş 2–2,5 puan daha küçük. Öneri kuralları değişmedi; boştaki para karşılaştırması Sanal portföy ekranına eklenmek üzere hazırlandı.

Şartlar sonuçtan önce `dengelab.py`, `bostalab.py` ve istek dosyalarında yazıldı, değiştirilmedi. Tekrar: hisselerin rastgele %10'u çıkar, başlangıç 0–25 hafta kayar.

## 1. Dengeli karışım (dolar bazında, üç ayda bir dengeleme, masraflı)
Fikir aynı dönemin ön bakışından sonra yazıldı; bu yüzden şart sıkı tutuldu.

| 20 tekrarın ortancası | Yıllık | En büyük düşüş | Sharpe | En kötü yıl |
|---|---|---|---|---|
| **model sıralaması, Temmuz 2019'dan** | | | | |
| ABD endeksi | %12,9 | %-31,8 | 0,74 | %-19,4 |
| **k25** | %15,3 | %-28,4 | 0,93 | %5,0 |
| k25, BIST endeksiyle | %11,4 | %-32,4 | 0,68 | %-0,5 |
| **kural sıralaması, 2018'den** | | | | |
| ABD endeksi | %12,1 | %-31,8 | 0,72 | %-19,4 |
| **k25** | %12,1 | %-28,6 | 0,80 | %-10,6 |
| k25, BIST endeksiyle | %9,5 | %-32,4 | 0,60 | %-12,9 |

- Karar: **geçmedi.** İki dizide de "en iyi yıl çıkarılınca" şartı tutmadı (Sharpe farkı -0,02 ve -0,12; en iyi yıl 40 tekrarın hepsinde 2022). Kural dizisinde 2023 sonrası da başa baş (-0,01).
- Olumlu bulgu: 20/20 tekrarda endeksten yüksek Sharpe ve daha iyi en kötü yıl; strateji, aynı payı BIST endeksine koymaktan her seferinde iyi. Tek olayla (2022) bunun sigorta etkisi mi şans mı olduğu ayırt edilemez. Uygulamaya kart eklenmedi.

## 2. Boşta duran para (BIST; hisse seçimi, giriş, stop ve pozisyon kuralları aynen)
Faiz: TCMB gecelik borç alma oranı (resmi tablo) x 0,75; yalnızca ilan edilmiş oran, önceki günden devreden nakde.

| 20 tekrarın ortancası | Yıllık TL | Yıllık dolar | En büyük düşüş (TL) |
|---|---|---|---|
| **model sıralaması, Temmuz 2019'dan** | | | |
| nakit, faizsiz (bugünkü test) | %59,0 | %17,8 | %-30,4 |
| **para piyasası fonu yaklaşımı (fon75)** | %69,9 | %25,2 | %-27,9 |
| BIST endeks fonu | %60,9 | %18,9 | %-34,8 |
| **kural sıralaması, 2018'den** | | | |
| nakit, faizsiz | %42,4 | %6,5 | %-29,8 |
| **fon75** | %52,6 | %14,0 | %-27,4 |
| BIST endeks fonu | %47,7 | %10,3 | %-35,5 |

- Karar: **geçti** (iki dizide bütün şartlar). Eşli ortanca fark +10,5 / +10,3 puan; pay 0,60 iken +7,7 / +8,0. İki dönemde de artı; getiri/düşüş oranı 20/20 tekrarda endeks fonundan iyi; işlem sayısı aynı (fark %0,2'den az).
- Büyüklük kontrolü: paranın ortalama %31–36'sı boşta ve dönemin ortalama gecelik oranı %23–25; sonuç bu aritmetikle uyumlu.
- **Sınırlar:** faiz eklemenin getiriyi artırması bir keşif değil, eksik bir kalemin eklenmesidir. 0,75 payı varsayımdır; gerçek fonun ücreti, stopajı ve valörü farklı olabilir. Fon satışının aynı gün nakde döndüğü varsayılır. Faizler düşerse katkı da azalır (2020–2022'de oran %7–17 idi, bugün %34,5). Getiriler nominaldir.
- Uygulama: Sanal portföy ekranına "para piyasası fonunda olsaydı" karşılaştırması (bilgi). Öneriler ve sanal portföyün kendisi değişmez.

Çoklu test notu: deney sayacı `research/trials.json` içinde güncellendi.

## Sıradaki
- BIST portföy testini canlıdaki modelin sıralamasıyla ve dolar karşılığıyla yayınlamak.
