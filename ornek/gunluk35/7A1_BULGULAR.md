# 7A.1 · Hesap dökümü ve bulgular

Sayılar gerçek kayıtlı veridendir. Üye sayıları `araclar/gunluk35_kontrol.py` ile ham üye değerlerinden ayrıca sayıldı; bu betiğin `say` hesabı `havadrm` paketini kullanmaz. İki 27 Aralık raporu farklı kesim ve kapsamdadır; ayrı klasörlerdedir, biri ötekinin dünü sayılmaz.

## 1. Özetteki toplamlar

**Formül.** Her modelde, dönemin en az bir gününde dört İstanbul noktasından birinde ≥ 1 cm kar gösteren üye bir kez sayılır; modellerin sayıları toplanır. Üç günün toplam karı değildir. Gerçekleşme yüzdesi ya da bağımsız oy değildir. ECMWF IFS ile AIFS tek ailedir.

**14/81 · 7–9 Ocak · kesim 27.12.2026 05.41 UTC**

| Model | 7 Ocak | 8 Ocak | 9 Ocak | Günlük en çok | En az bir gün | Hiçbir gün | Bilinmiyor | Geçersiz üye |
|---|---|---|---|---|---|---|---|---|
| GEFS | 3/31 | 6/31 | 8/31 | 8 | **10** | 21 | 0 | 0 |
| ECMWF IFS | 1/50 | 3/50 | 3/50 | 3 | **4** | 46 | 0 | 0 |
| Toplam | | | | 11 | **14/81** | | 0 | 0 |

**32/153 · 8–10 Ocak · kesim 27.12.2026 12.40 UTC**

| Model | 8 Ocak | 9 Ocak | 10 Ocak | Günlük en çok | En az bir gün | Hiçbir gün | Bilinmiyor | Geçersiz üye |
|---|---|---|---|---|---|---|---|---|
| GEFS | 6/31 | 5/31 | 10/31 | 10 | **14** | 17 | 0 | 0 |
| ECMWF IFS | 2/50 | 4/50 | 4/50 | 4 | **6** | 44 (ham) | 0 (ham) · 44 (rapor) | 0 |
| ECMWF AIFS | 1/51 | 6/51 | 2/51 | 6 | **7** | 0 | 44 | 0 |
| GEM | 1/21 | 4/21 | 3/21 | 4 | **5** | 16 | 0 | 0 |
| Toplam | | | | 24 | **32/153** | | | 0 |

11 ile 14'ün, 24 ile 32'nin farkı buradan gelir: farklı günlerde farklı üyeler kar gösterir. Toplamlar doğruydu, ne saydıkları yazılmamıştı. AIFS'in 10 Ocak günü kaynakta 23 saattir. IFS'in son saati ham dosyada vardır, hesap motoru o saati istemez (5. bölüm, C). Bu yüzden rapor o 44 üyeye "göstermiyor" demez, "bilinmiyor" der.

**26 Kasım, 2–8 Aralık.** Aynı gün (2 Aralık): GEFS 3/31, IFS 21/50. GEFS'in 7/31 değeri 8 Aralık'a aittir. En az bir gün: GEFS 13/31, IFS 28/50.

## 2. −8 °C kar için ön şart mı?

Değil. Kar hesabı yağış saatinde 850 hPa ≤ −3 °C ve ıslak termometre ≤ 1 °C arar, sonucu modelin kendi karıyla ortalar. 2 Aralık'ta kar gösteren 21 IFS üyesinde aynı gün:

| Gösterge | Üye |
|---|---|
| Günün en düşük 850 hPa sıcaklığı ≤ −8 °C (ortanca −6,6 °C) | 4/21 |
| Merkezde ≥ 1 mm yağış | 19/21 |
| Merkezde −8 °C altındaki saatlerde ≥ 1 mm yağış | 1/21 |
| ≥ 1 cm yerde birikim (model hesabı) | 8/21 |

Eski başlık "Birlikte gereken koşullar" yanlıştı; "Ayrı göstergeler" oldu. Birlikte soğuk ve yağış 3/50 iken karın 21/50 olması bu yüzden çelişki değildir.

## 3. Kayıt 1'in haber kararı

| Ölçü | Değer | Kuralın istediği |
|---|---|---|
| Aileler | GEFS ve ECMWF destek; karşı yok | en az 2 destek, karşı yok |
| Takvim haftası | hareketli; kar getirebilen işaretlerin puanı 5 | hareketli ve en az 3 |
| Süreklilik | 24 Kasım koşusu 8, 25 Kasım koşusu 7 | en az iki ayrı koşuda puan 4 ve üstü |
| Eğilim | 8 → 7, son koşuda eşleşme var | zayıflama en az 2 puan düşüştür |

"Tekrarlandı" ifadesi puanın artmasını değil, sinyalin iki ayrı koşuda da eşiğin üstünde kalmasını anlatır. Rapor bu kararı üretmez, `uyari.karar` sonucunu okur.

## 4. Kayıt 3'ün eşleşme izi

| Adım | Değer |
|---|---|
| Son gerçek eşleşme | 24 Kasım koşusu, orta gün 12 Aralık, puan 6 |
| Aynı tarihlerin yeni puanı | 25 Kasım koşusu, 9–15 Aralık, puan 8 |
| Yeni koşunun iki aday penceresi | 5 Aralık (puan 7), 11 Aralık (puan 9) |
| 11 Aralık penceresi, kayıt 3'e göre | 1 gün uzakta, desen benzerliği 0,90; ölçüleri tutuyor |
| Sonuç | Pencere kayıt 2'ye yazıldı; kayıt 3 eşleşmedi (`kacan = 1`) |

Eski metindeki "6 → 8" iki ayrı şeyi, "zayıflıyor" ise eşleşme kaybını anlatıyordu. Yeni metin: "Bu koşuda ayrı eşleşme yok. Aynı tarihlerdeki puan 6 → 8, arttı. Sistemin yönü belirsiz."

Dört kaydın durumu: 1 ve 2 son koşuda ayrı pencerelerle eşleşti. 3 önceki koşudan kalan kayıttır. 4 EC46'dan açıldı ve GEFS penceresiyle desen benzerliği eşiğin altındadır. Ayrı sistem sayısı bilinmediği için "4 takip kaydı" yazılır.

## 5. Karar motorunda bulunan, değiştirilmeyen davranışlar

- **A. Eşleşme kaybı "zayıflıyor" sayılıyor.** Puanı 6'dan 8'e çıkan ama eşleşmeyen kayıt (`kacan = 1`) `uyari.karar` çıktısında "Zayıflıyor" olur ve haber hakkını yitirir. En küçük örnek: `test_motorun_en_kucuk_ornegi_puani_artan_eslesmeyen_kayit_zayifliyor_yazilir`.
- **B. Geçiş–soğuma bağı koşu sınırını aşıyor.** GEFS'in 16. gününden sonrası başka koşudandır, motor aynı numaralı üyeyi aynı üye sayar. 26 Kasım örneğinde sınır 11–12 Aralık'tadır. Rapor bu günlerde bağ kurmaz; motorun `p_reach_ist` değeri değişmedi. Örnek: `test_motorun_gercek_ornegi_gecis_bagi_kosu_sinirini_asiyor`.
- **C. 15 günlük pencerenin son günü 23 saat toplanıyor.** Gece yarısı damgalı son yağış saati istenmiyor. Bu örnekte 10 Ocak'ın IFS üye sayısını değiştirmedi. En küçük örnek: `test_motorun_en_kucuk_ornegi_pencerenin_son_gunu_23_saat`.

## 6. Geçmişin taşınması: yerel prova

Gerçek ham veriyle, yalnız saklanan kayıt taşınarak (`gunluk35_prova.py tasima`):

| Boş klasör | Gün | Yüklenen kayıt | Sonuç |
|---|---|---|---|
| makine1 | 25 Kasım | yok | rapor yazıldı, kayıt başladı |
| makine2 | 26 Kasım | 25 Kasım | rapor yazıldı; "Dünden fark" bölümü tek klasörde kurulanla birebir aynı |
| makine3 | 26 Kasım, yeniden | 25 ve 26 Kasım | ikinci rapor yazılmadı |

Bozuk, yarım, eksik kayıt ile kesilme ve eşzamanlılık YAPAY girdili testlerle sınandı. Gerçek sabah görevinde hiçbir şey açılmadı ve değiştirilmedi; orada çalıştığı sınanmadı. Bugün görevde bu kaydı saklayan bir adım yoktur.

## 7. Sınanamayanlar

- 26 Kasım ve 27 Aralık 08.41 raporlarında GEM, AIFS, AO/NAO, MJO, kutup rüzgârı, jet, deniz sıcaklığı ve dikey profil yok: o sabahki hâlleri kanıtlanamıyor.
- Kasım raporunda kayıt 2 ve 3'ün dönem üye toplamı verilmedi: dönem iki GEFS koşusuna bölünüyor.
- AIFS ve GEM kaynağı gün başına koşu bildirmiyor; koşudan önceki saatlerin kökeni bilinmiyor. Bu iki modelin üyeleri son koşunun ufkundaki günlerde aynı koşudan sayıldı.
- 27 Aralık 15.40 raporunun dünü yok; fark bölümü sınanamadı.
- Tahmin isabeti ölçülmedi.
