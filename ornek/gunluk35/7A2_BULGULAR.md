# 7A.2 · Motor düzeltmeleri: önce ve sonra

Önce = `4967cf2`, sonra = bu sürüm. Dört sabah (25 ve 26 Kasım, 26 ve 27 Aralık, 05.41 UTC) ham model dosyalarından yeniden okundu; eski sürüm de kendi okuma düzeniyle aynı koşulardan yeniden çalıştırıldı. 27 Aralık 12.40 UTC'de API yanıtları iki sürümde birebir aynıdır. Kayıtlı eski `.girdi.json` dosyaları yeniden metne dökülerek "düzeldi" sayılmadı. `YAPAY` yazmayan her sayı gerçek veridendir. Üye sayıları ve `x/y` değerleri kalibre edilmiş olasılık değildir.

## 1. Kısa sonuç

| Konu | Önce | Sonra | Neden |
|---|---|---|---|
| 27 Aralık 12.40, 8–10 Ocak, kar | özet 32/153; ayrıntı 32 / 33 / 88 | özet ve ayrıntı 32 gösteriyor / 77 göstermiyor / 44 bilinmiyor | IFS'in son saati okunuyor. Kalan 44, AIFS'in kaynakta 23 saat olan 10 Ocak'ı |
| Aynı dönem, model payı | %23,7 | %23,2 | AIFS'in 23 saatlik günü tam gün paydasından çıktı |
| Günlük kar, 10 ve 11 Ocak (27 Aralık 12.40) | %9,5 ve %13,2 | %10,0 ve %14,0 | AIFS'in ve GEM'in 23 saatlik günleri karışıma girmiyor |
| Günlük kar, 10 Aralık (25 Kasım) | %5,2 | %6,2 | gün iki koşudan kuruluyordu, şimdi 24 Kasım 00Z'den |
| Günlük kar, 11 Aralık (26 Kasım) | %11,2 | %8,3 | gün 25 Kasım 00Z'den |
| Günlük kar, 10 Ocak (26 Aralık) | %8,8 | %6,9 | gün 25 Aralık 00Z'den |
| Günlük kar, 11 Ocak (27 Aralık 05.41) | %10,2 | %8,2 | gün 26 Aralık 00Z'den |
| 26 Kasım, kayıt 3 | aynı anda "Zayıflıyor" ve "Güçleniyor" | eşleşme belirsiz, sessiz takip | eşleşmeyen koşunun puanı eğilim sayılıyordu |
| Haber, beş örnek | yalnız 26 Kasım'da kayıt 1 | aynı | haberin metni ve kaydı değişmedi |

Başlık cümlesi, 14/81, 33/81, 8/81 ve 21/81 dönem toplamları, uzak dönem sayıları (13/31, 10/31, 12/31, 13/31) değişmedi: bu dönemler koşu sınırına değmiyordu ve son saatleri tamdı.

## 2. Koşu sınırındaki 4/31'ler (26 Kasım kesimi, "geçiş ve soğuma")

Üye numarası yalnız kendi koşusunda anlamlıdır (0 = kontrol).

| Gün | Önce | Üyeler | Günün koşusu | Sonra | Üyeler | Koşu | Sonuç |
|---|---|---|---|---|---|---|---|
| 11 Aralık | 4/31 | 2, 3, 29, 30 | 25.11 18Z + 25.11 00Z | 3/31 | 6, 14, 20 | 25.11 00Z | eski gün iki koşudan kurulmuştu |
| 12 Aralık | 4/31 | 3, 11, 20, 23 | 25.11 00Z; yalnız ilk saatlerin ara değeri 18Z'ye de değiyordu | 4/31 | aynı dört üye | 25.11 00Z | değer zaten tek koşudandı, doğru çıktı |

11 Aralık'taki dört üyenin olayının **yanlış olduğu kanıtlanmadı**: 25.11 18Z koşusu 11 Aralık'ı ve sonraki 48 saati bütünüyle kapsamıyor, bu yüzden kendi içinde sınanamıyor. Kanıtlanan yalnız şudur: 4/31 tek bir koşunun üye sayısı değildi. Geçiş günü tek koşudan olsa da sonraki 48 saat sınırı aşabilir; 26 Kasım'da 9 ve 10 Aralık (5/31 → 1/31 ve 6/31 → 3/31), 27 Aralık 05.41'de 9 ve 10 Ocak (6/31 → 3/31 ve 6/31 → 4/31) böyledir. Bu günlerin geçiş sayıları şimdi geçişi de sonrasını da kapsayan eski uzun koşudan okunur; rapor koşuyu kaynak satırında yazar.

## 3. Karar izi, 26 Kasım kesimi

| | Kayıt 1 (2–8 Aralık) | Kayıt 3 (9–15 Aralık) |
|---|---|---|
| Gerçek eşleşmeler | 24 Kasım 8, 25 Kasım 7 | 24 Kasım 6 |
| Son koşu (25 Kasım) | eşleşti | eşleşmedi; yakındaki pencere (11 Aralık, puan 9) kayıt 2'ye yazıldı |
| Aynı tarihlerin puanı | – | 8; ayrı alan (`kars`), eğilim değil |
| Haller, önce | destekleniyor, izlemede, ilk işaret | **zayıflıyor**, destekleniyor, **güçleniyor**, izlemede, ilk işaret |
| Haller, sonra | aynı | destekleniyor, ilk işaret |
| Eşleşme alanı | güncel | belirsiz |
| Haber, önce | verilir | verilmez: "sinyal zayıflıyor" |
| Haber, sonra | verilir: dönem 5 Aralık çevresinde, iki ayrı koşuda puan ≥ 4, iki aile, hafta hareketli, kar işaretleri puanı 5 | verilmez: "son koşuda ayrı eşleşme yok (son eşleşme 24 Kasım koşusu, puan 6; aynı tarihlerin şimdiki puanı 8), sistemin yönü belirsiz" |

Yalnız `kacan` denetimi silinseydi kayıt 3'ün 6 → 8'i süreklilik sayılacaktı. `tests/test_eslesme.py` geri gelen kaydı, başka kaydın kullandığı pencereyi, aile değişimini, gerçek zayıflamayı, tekrarı ve susturmayı sınar (kayıtlar YAPAY, işlevler gerçek).

## 4. Son saat sonradan gelince (ayrı deneme)

27 Aralık 14.17 UTC'de API'den bir gün uzun yanıt istendi: 8–10 Ocak 33 gösteriyor / 120 göstermiyor / 0 bilinmiyor. GEM'in ortak saatleri önceki yanıtla birebir aynıydı. **AIFS'in ortak saatleri değişikti; kaynak arada yeni koşuya geçmiş.** Bu yüzden AIFS'teki 7 → 8, son saatin etkisi diye okunamaz ve örnek rapora konmadı. Deneme yalnız eksik son saatin istenince geldiğini gösterir.

## 5. Değişen bütün üye sayıları

`python araclar/gunluk35_fark.py ESKİ.girdi.json YENİ.girdi.json` ile yeniden üretilir. "yok": eksik saatli günün birikimi günlük sayı olarak verilmiyor; görülen olay dönem sayımında kalır.

### 25 Kasım 05.41 UTC

| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |
|---|---|---|---|---|---|---|
| gefs16 | 2026-12-08 | soğuk geçiş | 4/31 | 3/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-08 | geçiş ve soğuma | 3/31 | 2/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-08 | Kırım kapısı | 2/31 | 0/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-09 | soğuk geçiş | 5/31 | 4/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-09 | geçiş ve soğuma | 4/31 | 3/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-09 | Balkan kapısı | 5/31 | 2/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-09 | Kırım kapısı | 1/31 | 3/31 | 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-09 | sırt | 8/31 | 10/31 | 11-24 18Z | 11-24 18Z |
| gefs16 | 2026-12-10 | kar | 2/31 | 3/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | İstanbul'da −8 °C | 4/31 | 3/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | yağış | 13/31 | 16/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | soğuk ve yağış birlikte | 2/31 | 1/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | soğuk geçiş | 3/31 | 6/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | geçiş ve soğuma | 2/31 | 3/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | Balkan kapısı | 3/31 | 4/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | Kırım kapısı | 0/31 | 2/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | blokaj | 2/31 | 4/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | oluk | 1/31 | 6/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-10 | sırt | 7/31 | 10/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-11 | oluk | 3/31 | 4/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-11 | sırt | 7/31 | 9/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |
| gefs16 | 2026-12-11 | kuzeyli | 7/31 | 8/31 | 11-24 00Z + 11-24 18Z | 11-24 00Z |

### 26 Kasım 05.41 UTC

| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |
|---|---|---|---|---|---|---|
| gefs16 | 2026-12-09 | soğuk geçiş | 6/31 | 2/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-09 | geçiş ve soğuma | 5/31 | 1/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-09 | Balkan kapısı | 5/31 | 0/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-10 | soğuk geçiş | 7/31 | 3/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-10 | geçiş ve soğuma | 6/31 | 3/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-10 | Balkan kapısı | 5/31 | 2/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-10 | Kırım kapısı | 3/31 | 1/31 | 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-10 | oluk | 8/31 | 10/31 | 11-25 18Z | 11-25 18Z |
| gefs16 | 2026-12-10 | sırt | 14/31 | 15/31 | 11-25 18Z | 11-25 18Z |
| gefs16 | 2026-12-11 | kar | 8/31 | 5/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | birikme | 2/31 | 1/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | İstanbul'da −8 °C | 10/31 | 3/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | yağış | 16/31 | 20/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | soğuk ve yağış birlikte | 4/31 | 2/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | deniz etkisi | 6/31 | 3/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | soğuk geçiş | 8/31 | 5/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | geçiş ve soğuma | 4/31 | 3/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | Balkan kapısı | 6/31 | 4/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | Kırım kapısı | 3/31 | 1/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | blokaj | 3/31 | 4/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | oluk | 5/31 | 6/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-11 | sırt | 9/31 | 11/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-12 | oluk | 5/31 | 6/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |
| gefs16 | 2026-12-12 | kuzeyli | 10/31 | 11/31 | 11-25 00Z + 11-25 18Z | 11-25 00Z |

### 26 Aralık 05.41 UTC

| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |
|---|---|---|---|---|---|---|
| gefs16 | 2027-01-09 | soğuk geçiş | 2/31 | 0/31 | 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-09 | geçiş ve soğuma | 2/31 | 0/31 | 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-09 | Balkan kapısı | 2/31 | 0/31 | 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-09 | oluk | 6/31 | 8/31 | 12-25 18Z | 12-25 18Z |
| gefs16 | 2027-01-10 | kar | 5/31 | 3/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | İstanbul'da −8 °C | 3/31 | 5/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | yağış | 14/31 | 13/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | soğuk geçiş | 3/31 | 2/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | geçiş ve soğuma | 2/31 | 1/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | Balkan kapısı | 3/31 | 2/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | blokaj | 0/31 | 3/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | oluk | 1/31 | 3/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | sırt | 0/31 | 1/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-10 | kuzeyli | 10/31 | 9/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-11 | İstanbul'da −8 °C | 1/31 | 2/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |
| gefs16 | 2027-01-11 | kuzeyli | 14/31 | 13/31 | 12-25 00Z + 12-25 18Z | 12-25 00Z |

### 27 Aralık 05.41 UTC

| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |
|---|---|---|---|---|---|---|
| gefs16 | 2027-01-09 | soğuk geçiş | 8/31 | 4/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-09 | geçiş ve soğuma | 6/31 | 3/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-09 | Balkan kapısı | 8/31 | 4/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-09 | Kırım kapısı | 0/31 | 1/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-10 | soğuk geçiş | 7/31 | 4/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-10 | geçiş ve soğuma | 6/31 | 4/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-10 | Balkan kapısı | 6/31 | 3/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-10 | Kırım kapısı | 1/31 | 2/31 | 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-10 | oluk | 7/31 | 8/31 | 12-26 18Z | 12-26 18Z |
| gefs16 | 2027-01-10 | sırt | 3/31 | 4/31 | 12-26 18Z | 12-26 18Z |
| gefs16 | 2027-01-11 | kar | 5/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | İstanbul'da −8 °C | 7/31 | 6/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | yağış | 13/31 | 11/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | soğuk ve yağış birlikte | 4/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | deniz etkisi | 4/31 | 6/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | soğuk geçiş | 3/31 | 4/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | geçiş ve soğuma | 2/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | Balkan kapısı | 2/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | Kırım kapısı | 1/31 | 2/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | blokaj | 5/31 | 10/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | oluk | 5/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-11 | sırt | 1/31 | 3/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |
| gefs16 | 2027-01-12 | sırt | 0/31 | 1/31 | 12-26 00Z + 12-26 18Z | 12-26 00Z |

### 27 Aralık 12.40 UTC

| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |
|---|---|---|---|---|---|---|
| aifs | 2027-01-10 | kar | 2/51 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| aifs | 2027-01-10 | birikme | 0/51 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| aifs | 2027-01-10 | yağış | 30/51 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| aifs | 2027-01-10 | soğuk ve yağış birlikte | 4/51 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| gefs16 | 2026-12-27 | yağış | 31/31 | 30/31 | 12-26 12Z + 12-26 18Z + 12-27 00Z + 12-27 06Z | 12-26 18Z |
| gefs16 | 2026-12-27 | kuzeyli | 25/31 | 14/31 | 12-26 12Z + 12-26 18Z + 12-27 00Z + 12-27 06Z | 12-26 18Z |
| gefs16 | 2027-01-10 | soğuk geçiş | 5/31 | 4/31 | 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-10 | Balkan kapısı | 4/31 | 3/31 | 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-10 | Kırım kapısı | 1/31 | 2/31 | 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-10 | oluk | 11/31 | 12/31 | 12-27 06Z | 12-27 06Z |
| gefs16 | 2027-01-11 | birikme | 1/31 | 2/31 | 12-27 06Z | 12-27 06Z |
| gefs16 | 2027-01-11 | soğuk geçiş | 3/31 | 4/31 | 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-11 | Kırım kapısı | 0/31 | 2/31 | 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-11 | oluk | 6/31 | 10/31 | 12-27 06Z | 12-27 06Z |
| gefs16 | 2027-01-11 | sırt | 4/31 | 6/31 | 12-27 06Z | 12-27 06Z |
| gefs16 | 2027-01-12 | kar | 4/31 | 1/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | İstanbul'da −8 °C | 9/31 | 5/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | yağış | 12/31 | 11/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | deniz etkisi | 2/31 | 3/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | soğuk geçiş | 2/31 | 1/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | Balkan kapısı | 2/31 | 1/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | blokaj | 5/31 | 4/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | oluk | 3/31 | 2/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | sırt | 0/31 | 2/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gefs16 | 2027-01-12 | kuzeyli | 12/31 | 11/31 | 12-26 00Z + 12-27 06Z | 12-26 00Z |
| gem | 2027-01-11 | kar | 5/21 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| gem | 2027-01-11 | birikme | 2/21 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| gem | 2027-01-11 | yağış | 5/21 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| gem | 2027-01-11 | soğuk ve yağış birlikte | 1/21 | yok | kaynak bildirmiyor | kaynak bildirmiyor |
| ifs_ens | 2026-12-27 | kuzeyli | 40/50 | 43/50 | 12-26 12Z + 12-27 00Z | 12-26 12Z |

## 6. Yeniden kurulabilen ve kurulamayan

- **Ham girdiden yeniden kuruldu:** dört sabahın GEFS ve IFS'i; 27 Aralık 12.40'ın GEFS ve IFS'i. 35 günlük GEFS, EC46 ve öteki kaynaklar kayıtlı yanıtlardan.
- **Yalnız eldeki yanıttan:** AIFS ve GEM. API gün başına koşu bildirmez; koşu kimliği yalnız bildirilen son koşunun ufkundaki günlere yazılır, öncesi "bilinmiyor" kalır ve başka güne bağlanmaz.
- **Yalnız YAPAY sınav:** eksik üye, bütünüyle geçersiz üye, aile değişimi, geri gelen kayıt.

## 7. Bilinen sınırlar

- Bir gün tek koşudan okunduğu için içinde bulunulan gün, o gün başlamadan önceki koşudan gelir. 27 Aralık 12.40'ta bugünün GEFS'i 06Z yerine 26 Aralık 18Z'dir (yağış 31/31 → 30/31, kuzeyli 25/31 → 14/31).
- Eski takip kayıtlarında yalnız dizinin sonundaki `kacan` satırları ayrılabilir. Daha önce kaybolup geri gelmiş kaydın aradaki satırı eşleşme gibi durur.
- Çok günlük paylarda eksik üye paydadan çıkar; eksik üyeler kar göstermeye daha yatkın değilse sonuç yansızdır, bu ölçülmedi.
- Diyagramda tek üye çizgisi koşu değişen yerde kesilmiyor (görsel tasarım kapsam dışı).
- Koşu değişimi için fazladan gün indirilir; GEFS ara dosyası yaklaşık 12 MB'tan 15 MB'a çıktı.
- Bu düzeltmeler sayımı ve kaydı doğrular. Tahmin başarısının arttığı ölçülmedi.
