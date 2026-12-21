# Haftalık analiz – 2026-12-21 (model güncelliği)
**Özet:** Kullanıcı olasılık modelinin 16 gündür güncellenmediğini fark etti. Sebep: haftalık öğrenmede yeni model güvenilirlik testini (haftalık fark t ≥ 2) iki haftadır geçemiyor, kurala göre eski güvenilir model korunuyor. "Bayat model pahalı mı?" diye önceden yazılan şartla test edildi: **hayır**, eski model taze modelden anlamlı biçimde kötü değil; kural değişmedi.

## Soru ve önceden yazılan şart
7 hafta eski bir olasılık modeli, güncel eğitilmiş modelden kazanma olasılığını daha mı kötü tahmin ediyor? BAYAT PAHALI = (a) taze Brier blokların ≥ %60'ında daha iyi, (b) ortalama göreli iyileşme ≥ %0,5, (c) son 12 ayda da (a), ve taze model blokların ≥ %90'ında taban oranından iyi. 2021'den bu yana 8 haftalık 38 blokta, geleceği görmeden.

## Sonuç
- Taze model yalnızca blokların %47'sinde daha iyi (şart %60); ortalama göreli iyileşme %0,33 (şart %0,5); son 12 ayda %50 (şart %60).
- Model, "hep taban oranı" tahminini blokların %89'unda geçiyor: olasılığın bilgi katkısı küçük ama var (şart %90, 1 puan kaldı).
- Karar: **değişiklik yok.** Bayat model korunur; yenisini göstermek için gerekçe yok. Dolayısıyla önerdiğim ikinci düzeltme (iki başarısız denemeden sonra eski modelin işaretini kaldırmak) uygulanmadı.

## Yapılan
Model kartında artık "Son deneme: tarih, yeni model testi geçemedi (t, gereken eşik), eski model korundu" yazıyor (ayrı PR). Yeni alan bir sonraki haftalık öğrenmede gelir.

## Sıradaki
Olasılığın bilgi katkısı taban oranına çok yakın (89%). İlerde olasılığı kartta daha az öne çıkarmak ya da yalnızca sıralamada kullanılan getiri tahminine odaklanmak değerlendirilebilir; şimdilik öneri yok.
