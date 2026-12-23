# havadrm — İstanbul kar potansiyeli analizi

İstanbul için kar potansiyeli olan günleri önceden bulan, karın öncüllerini nerede izlemek gerektiğini gösteren ve
radarla saat saat yağış veren kişisel uygulama. Tahminlerde MGM verisi kullanılmaz; MGM'den yalnız İstanbul radar
görüntüsü alınır.

## Uygulama

`uygulama/` klasörü, Claude içinde yalnız sahibine açık bir uygulama olarak çalışır. Dört sekmesi vardır:

- **Şimdi:** 14 ilçe ve Florya için 72 saatlik saat saat hava (ilk 3 saat radar simülasyonu, sonrası kendi modelimiz), 72 saatte kar (başlangıç saati, ilçe ilçe miktar, Karadeniz bandı) ve 7 günlük tahmin. Hafif kardan çok yoğun kara ikonlar: `uygulama/ikon.js`.
- **Radar:** Son 84 dakikanın gözlemi (İstanbul ve Balıkesir radarları birleşik), 3 saatlik simülasyon, Florya için varış saati, süre ve tür, Karadeniz bandının yeri ve kayması, ilçelere varış, simülasyonun karnesi.
- **Kar:** **Tahmin** bölümünde karar, üç kısa neden, karın altı koşulundan hangisinin tamam hangisinin eksik olduğu ve uzak haftalardaki hareket; uzun anlatım, dönem dönem beklenti, güven ve yanılma payı dokununca açılır. **Takvim**de ilk 15 gün için gün gün, sonrası için yalnız haftalık kar olasılığı (16. günden sonra günlük tahminin becerisi yok: `araclar/vade_olcum.py`). **Harita**da 5 haftanın anomali haritası, **Diyagram**da GFS, ECMWF ve GEM üyeleri, **Karne**de geçmiş tahminlerin sonucu.
- **Takip:** Karın öncülleri sırasıyla (vorteks → blok → Sibirya → Kırım/Balkan → İstanbul → Karadeniz).

Veri belgelerini üretmek için:

```bash
python -m havadrm uygulama --parca radar
```

```bash
python -m havadrm uygulama --parca kar
```

Zamanlanmış görevler bu dosyaları uygulamanın veritabanına yazar. Haritalar `uygulama/harita_uret.py` ile üretilir
(`harita.js`); anomali haritasını `uygulama/anomali.js` çizer.

## Kurulum ve çalıştırma (bilgisayar)

```bash
pip install -r requirements.txt
```

Terminal raporu:

```bash
python -m havadrm rapor
```

ERA5 1991–2026 kar günü listesi `havadrm/data/era5_istanbul_snow.json` dosyasında hazır gelir; indirme gerekmez. `araclar/kar_kaydi.py` yeniler.

## Veri kaynakları

| Sinyal | Kaynak | Kullanım |
|---|---|---|
| AO, NAO, PNA (gözlem) | NOAA CPC, CDAS günlük indeksleri | Güncel rejim |
| AO, NAO, PNA (tahmin) | NOAA CPC, GEFS 31 üye, 15 gün | Güncel rejim ve belirsizlik bandı |
| MJO | BoM Wheeler–Hendon RMM | Faz/genlik, 12 gün gecikmeli etki |
| Polar vorteks | GFS 10 hPa rüzgarı, 60°K'de 24 boylam (Open-Meteo) | SSW / zayıf vorteks tespiti |
| İstanbul ensemble | ECMWF IFS ENS 0.25° (51 üye) + NCEP GEFS 0.5° (31 üye) | Gün gün kar olasılığı |
| Saatlik hava | Kendi modelimiz; girdisi ECMWF, ICON-EU, GFS, ARPEGE'nin ham atmosfer alanları | İlçe bazında 72 saat |
| Florya'da anlık ölçüm | MGM "Son Gözlemler" sayfası (tarayıcıyla açılır, yaklaşık 5 dakikada bir yenilenir); olmazsa Atatürk Havalimanı METAR'ı | Şimdi sekmesi, Florya'nın saatlik sıcaklığını ölçüme yaslama |
| Havalimanı gözlemi | METAR (IEM arşivi): LTBA, LTFJ, LTFM | Saatlik modelin karnesi, gerçekleşen kar |
| Radar | MGM İstanbul (Çatalca) PPI ve MAX, MGM Balıkesir PPI, 6 dakikada bir | Yağış gözlemi, hareket takibi, 0–3 saat simülasyon, Karadeniz bandı, bulut tepesi |
| Karadeniz SST | Open-Meteo Marine | Deniz etkili kar kriteri |
| Klimatoloji | ERA5, son 30 kış (Open-Meteo arşivi) | Normal değer |
| Polar vorteks geometrisi | ECMWF ENS 10 hPa (15 gün) + GEFS 50 hPa (35 gün) jeopotansiyel | Bölünme / kayma / SSW olasılığı |
| Soğuk hava boşalması | Ensemble T850, 850 hPa rüzgarı, deniz seviyesi basıncı (Sibirya → Kırım/Balkan → Türkiye) | Sibirya atağı / kutup kaçağı, Türkiye'ye ulaşma olasılığı |
| Bloklama | Ensemble 500 hPa jeopotansiyel, 10–60°D | Tibaldi–Molteni blok olasılığı |

## Veri kaynakları ve sınırlar

| Veri | Birinci kaynak (istek sınırı yok) | Yedek |
|---|---|---|
| ECMWF 50 üye, 15 gün | ECMWF açık verisi, Google Cloud (`sources/arsiv.py`) | Open-Meteo Ensemble API |
| GEFS 31 üye, 35 gün | NOAA açık verisi, AWS (`sources/arsiv.py`) | Open-Meteo Ensemble API |
| ECMWF 46 gün, 10 hPa rüzgarı, ERA5 karı | Open-Meteo açık arşivi, AWS (`sources/om.py`) | Open-Meteo API |
| Saatlik modelin girdisi | Open-Meteo API (az kota) | Open-Meteo açık arşivi |

GRIB dosyalarından yalnız gereken alanlar indirilir; tam kar raporu 4 çekirdekte yaklaşık 5 dakika sürer.

## Haftalık anomali haritası (`forecast/anomali`)

`analysis/anomali.py`, bugünden başlayan 5 haftanın (Pazartesi–Pazar) 500 hPa yüksekliği, deniz seviyesi basıncı ve 850 hPa
sıcaklığının 1991–2020 normalinden sapmasını 2,5° ızgarada (90° K – 30° G) ve normalin kendisini 5° ızgarada verir (yaklaşık 180 KB).

- **Görünümler:** *Soğuk, ılık* (850 hPa sapması, sırt/oluk eksenleri, akış okları, −8° çizgisi), *850 hPa* (gerçek haftalık ortalama sıcaklık), *Sırt, oluk* (500 hPa sapması ve gerçek yükseklik çizgileri), *Basınç* (sapma, 5 hPa eş basınç çizgileri, adlandırılmış merkezler). Kırmızı–mavi yalnız sıcaklıktadır.
- **Katmanlar** (`analysis/akis.py`): eksenler haftalık ortalama gerçek alanın her enlemdeki tepe ve çukurlarından bulunur; normalden en az 25 m sapmayan eksen çizilmez. Oklar 850 hPa jeostrofik ortalama akışı izler, bir hava parçasının gerçek yolu değildir.

- **Tahmin:** kar raporunun zaten indirdiği ECMWF (50 üye, tam kapsadığı ilk haftalar) ve GEFS (31 üye, 35 gün) alanları; ek indirme yoktur. ECMWF üyeleri bitince yer basıncına ECMWF 46 günlük tahmini de yarı ağırlıkla katılır.
- **Normal:** `havadrm/data/iklim.npz` (NCEP/NCAR günlük normalleri, 3 harmonik). Modellerin NCEP'ten kendi seviye farkı 2025–26 kışının analizlerinden ölçülüp çıkarılır. `python araclar/iklim_uret.py` yeniden üretir.
- **Yorum:** her bölge göstergesinde, haftalık doğal oynamanın yarısını aşan üyelerin payı ölçülür (rastgele haftada yaklaşık %31). %45 ve üstü eğilim, %60 ve üstü belirgin sayılır. İstanbul satırı, üyelerin oluk/sırt ve soğuk/ılık durumunun 1991–2020'deki karlı hafta oranına dayanır.
- **Güven:** Avrupa–Atlantik'te üyelerin işarette uzlaşma oranı (%85 yüksek, %70 orta, altı düşük). Haritada üyelerin %75'ten azının uzlaştığı yer soluktur.
- **Sınırlar:** modelin ileri haftalardaki sistematik kayması ayrıca düzeltilmez. Isınma nedeniyle sapmalar hafifçe artıya kayıktır. Yüksek dağlarda (yer basıncı 850 hPa altı) basınç ve sıcaklık gösterilmez.

## Karne ve bildirim

- `forecast/gozlem`: son 120 günün gerçekleşen karı (4 noktanın en yükseği, Open-Meteo arşivi). Uygulama bunu saklanan günlük raporlarla (`history/…`) karşılaştırıp karneyi çıkarır.
- `python -m havadrm uygulama --parca hepsi --gecmis DOSYA`: `DOSYA` önceki raporlardır (history koleksiyonunun `as_file` çıktısı). Çıktıdaki `bildirim` yalnız anlamlı değişimde doludur (`analysis/karne.py: alert`).

## Uzun vadede Türkiye'ye sistem gelişini ne haber veriyor?

1979–2025 NCEP/NCAR yeniden analizi ve ERA5 kar günleriyle (desen: 1991–2020) sınandı (`araclar/desen_egitim.py`):

- **Bölgesel basınç deseni** (`analysis/systems.py`): Türkiye–Balkan oluğu, Balkan soğuğu, Kuzey Denizi–Hazar farkı (NCP), Britanya–Norveç sırtı. Desen bilindiğinde günlük ve haftalık beceri normale göre +0,35 ve +0,31 (kışlar dışarıda bırakılarak). Desenin kendisi ECMWF/GEFS üyelerinden ve 46 günlük ECMWF EC46'dan alınır. EC46 ağırlığı geçmiş tahminlerle sınanmadı.
- **İskandinavya bloğu**: Türkiye 1–10 gün sonra 1,4°C soğur; kar günü 1–10 gün sonra 1,49, 10–20 gün sonra 1,37 kat.
- **Kutup rüzgarının yavaşlaması**: AO 10–20 gün sonra düşer, ama Türkiye 20–40 gün sonra ortalama 1°C **ılık** geçer (kar günü 0,93 kat). Gösterilir, olasılığı değiştirmez.
- **MJO**: faz 7–8'den 20–40 gün sonra kar günü 1,19 kat, faz 5–6'dan sonra 0,91 kat.
- **AO/NAO, stratosfer** tek başına 10 günden sonra İstanbul karı için beceri göstermedi.

Uygulama her zaman bir **potansiyel tarih** verir (`analysis/candidate.py`): en yatkın aralık, gücü, lehine ve aleyhine olanlar.

## Yöntem

1. **Olay tanımı:** İstanbul'daki 4 noktadan (merkez, Çatalca/Arnavutköy, Şile, Sancaktepe/Çekmeköy)
   herhangi birinde günlük kar ≥ 1 cm.
2. **Ensemble olasılığı:** Her üye ve her saat için kar miktarı, iki tahminin ortalamasıdır:
   - modelin kendi kar yağışı,
   - fiziksel faz tanısı: 850 hPa ≤ −3°C ve yüzey ıslak termometre (Stull 2011) ≤ 1°C iken düşen yağış.

   Ayrıca şunlar hesaplanır:
   - 850 hPa ≤ −8°C olasılığı,
   - yerde tutan kar (yüzey sıcaklığı ≤ 0.5°C),
   - 850 hPa rüzgar yönü,
   - deniz etkili kar koşulu: SST − T850 ≥ 13°C ve 850 hPa ≤ −8°C, rüzgar KKB–DKD sektöründe ve ≥ 5 m/s, günde ≥ 6 saat.
   "Yeterli soğuk" eşiği havalimanı gözlemleriyle ölçüldü (`araclar/esik_olcum.py`, 2005–2022, 34 654 yağışlı saat):

   | 850 hPa | kar | karışık | yağmur |
   |---|---|---|---|
   | −9…−8 | %77 | %17 | %7 |
   | −8…−7 | %36 | %28 | %36 |
   | −7…−6 | %13 | %23 | %64 |
   | −6…−5 | %5 | %11 | %84 |

   Faz tanısındaki −3°C bu eşik değildir: ıslak termometre şartı sağlandığında −6…−5'te bile gözlemin %92'si kardı ve
   −3'ü −8'e çekmek hatayı büyüttü (0,086 → 0,099).
3. **Normal değer:** son 30 kışın ERA5 kar günü oranı, kış başına yaklaşık 8 gün. 1981–2026 kışlarında yalnız geçmişe bakılarak
   sınandı (`araclar/kar_kaydi.py sina`): son 5–15 kışa bakmak ya da düşüş eğilimini uzatmak sonraki kışı daha kötü bildi.
   Önceki sürümün kaydı (1991–2020) karnenin kullandığı kayıttan %12 fazla kar günü sayıyordu. AO/NAO/MJO çarpanları gösterilir ama olasılığı
   değiştirmez: 29 kışlık (3516 gün) kış-dışarıda-bırak doğrulamada taban orana göre beceri katmadılar
   (Brier beceri skoru −0.002, %95 GA −0.006…+0.003).
4. **Birleştirme:** `p = w·ensemble + (1−w)·normal`.
   - `w`, 1. günde 0.97'dir ve 15. güne kadar 0.60'a iner; 16–35. günlerde (yalnız GEFS) 0.35'tir.
   - Potansiyel penceresi: 3 günlük ortalama olasılık normalin en az 1.5 katı ve en az %12.
5. **Gerekçe:** Her gün için destekleyen (+) ve sınırlayan (−) etkenler Türkçe olarak yazılır.
6. **Kutup dinamiği:**
   - Polar vorteks: her üyede vorteks momentleri (Seviour vd. 2013). Merkez < 66°K ise kayma, en/boy oranı > 2.4 ise bölünme; 60°K zonal rüzgar < 0 ise SSW. Kaymanın yönü (Avrupa/Batı Rusya, Sibirya, Pasifik, Kanada) raporlanır.
   - Soğuk hava boşalması: kaynak (Sibirya, Urallar, Barents, Batı Rusya) → kapı (Kırım KD kapısı, Balkan kapısı) → hedef (İstanbul/Ankara 850 hPa). KD kapısı + Sibirya yüksek basıncı batı uzantısı ≥ 1035 hPa = Sibirya atağı; Balkan kapısı = kutup kaçağı.
   - Bloklama: Tibaldi–Molteni ölçütü, 10–60°D; Hovmöller diyagramıyla bloğun hareketi izlenir.
7. **Yedek klimatoloji:** ERA5 indirilemezse uygulama literatüre dayalı yaklaşık değerlere geçer ve bunu açıkça belirtir.

## Test

```bash
python -m pytest -q
```

## Uzman tahmini (`forecast/snow` → `uzman`)

`analysis/uzman.py` yeni bir olasılık hesaplamaz; raporun ölçülmüş sayılarını bir tahmincinin sırasıyla okur: hüküm → büyük resim ve soğuğun
yolu → altı koşul (blok, soğuğun Karadeniz'in kuzeyine inmesi, İstanbul üzerinde soğuk, soğukla aynı gün yağış, Karadeniz bandı, yerde tutacak
soğuk) → dönem dönem beklenti → güven → nerede yanılabileceği → fikrini neyin değiştireceği. Koşullar kar bekleniyorsa o döneme, beklenmiyorsa ilk 10 güne bakar.

## Uzak haftalarda hareket (`havadrm/analysis/hareket.py`)

"O gün kar yağacak" demez, hangi haftada hava düzeninin olağanından ayrıldığını izler. Sekiz düzenin (Balkan ve Batı Rusya soğuğu, Türkiye oluğu, kuzeyli akış,
Britanya sırtı, İskandinavya, Ural ve Grönland blokları) haftalık sapması GEFS'in 35 günlük 31 üyesinden alınır; eski tahminlerdeki dağılımın üst %20'sine giren 1, üst %10'una giren
2 puandır. Bugünkü koşu 3 ve 7 gün öncekilerle karşılaştırılır; ECMWF 46 günlük tahmini ikinci görüştür (tutma oranı ölçülmedi).

Eşikler 2000–2019'un 257 eski tahmininden (`araclar/hareket_olcum.py`), sınav o ölçüme girmeyen 2020–2026 kışlarının 78 gerçek tahmininden (`araclar/hareket_sinav.py`):

| Mesafe | İşaret verilen düzen kuruldu (olağanı) | Kar |
|---|---|---|
| 8–14. gün | %33–51 (%14–20) | puan ≥ 6: %57, puan 0: %16 (normal %25); 4–5 puan sınavda karı artırmadı |
| 15–21. gün | %20–37 (%14–19) | söylemiyor |
| 22. günden sonra | ilk ölçümde seçilenler sınavda tutmadı | söylemiyor; yalnız izlenir |

Sıklıklar iki ölçümün birleşimidir; puanı 6 ve üstü olan yalnız 37 hafta var. Haber, puanı iki rapor üst üste yüksek kalan ve ECMWF'nin karşı çıkmadığı yakın hafta için bir kez gider.

## Geçmiş kar provası (`araclar/prova.py`)

2022–2026 arasındaki 6 kar olayının 10, 7, 5, 3 ve 1 gün öncesi ile kar yağmayan 8 dönem, o günün arşivlenmiş ham tahminleriyle baştan sona yeniden çalıştırıldı (38 rapor; gerçek: ERA5, ≥ 1 cm).

| Söylediği | Tutan |
|---|---|
| "Kar geliyor" | 21 iddianın 18'i |
| "Kar bekliyorum" | 8 iddianın 5'i |
| "Kar ihtimali ciddi" | 4 iddianın 2'si |
| "Kar beklemiyorum" | 5 seferin 5'inde kar yağmadı |

Günlük olasılığın hatası (Brier; küçük iyi) ve takvim normalininki: 1–3. gün 0,07 / 0,17, 4–7. gün 0,08 / 0,23, 8–15. gün 0,13 / 0,15. Yani 8. günden sonra kazanç azdır.
Tarihler karlı dönemlerin çevresinden seçildiği için tutma oranları normal bir kıştakinden iyimserdir. Şubat 2024'ten önce ECMWF, hiçbirinde GEM ve radar yoktur.
Bir olayın raporları birbirine bağlıdır; 38 rapor 38 bağımsız sınav değildir.

## Radar arşivi (`havadrm/radar_arsiv.py`)

MGM yalnız son 84 dakikayı saklar. Radar her tazelendiğinde (elle, sabah raporunda, kar nöbetinde) 250 km içinde yeterli yağış varsa iki radarın kareleri
`radar_arsiv` koleksiyonuna yazılır; kuru havada yazılmaz. Kareler 42 dakikalık sabit dilimlere
bölünür; sık güncelleme aynı kareleri ikinci kez saklamaz. Veritabanı 60 MB'ı geçerse arşiv durur (100 MB sınırı uygulamanın kendi verisine kalsın). `araclar/radar_arsiv_ac.py` bunları simülasyon sınavının okuduğu biçime çevirir.

## Kar nöbeti (`havadrm/nobet.py`)

48 saat içinde kar görünüyorsa `python -m havadrm uygulama` çıktısındaki `nobet` bir saat aralığı verir; yoksa boştur ve hiçbir şey çalışmaz.
`python -m havadrm nobet` bu aralıkta radarı 15 dakikada bir tazeler ve kar 90 dakika içinde bir ilçeye ulaşacaksa haber metniyle biter.
Aynı yağış için 6 saat içinde ikinci haber verilmez. Aralık gelene kadar radar da indirilmez. Uygulama açıkken aynı saatlerde ekran da kendi kendine tazelenir.

## Kaynak bozulursa

Her kaynak ve her belge `net.guvenli` içinde çalışır: beklenmedik bir hata yalnız o parçayı düşürür, nedeni uygulamada yazar, ötekiler gelir.
Atmosfer modelleri alınamazsa saatlik tahminin üzerine 3 saatlik radar satırları yazılmaz; önceki tahmin yaşıyla birlikte durur.
Kaynağa ulaşılamayıp önbellekten okunan veri ayrıca bildirilir. Sınamaları `tests/test_dayaniklilik.py` içindedir.

## Gözüm bu haftada (`forecast/snow` → `gozum`)

`havadrm/analysis/gozum.py` Tahmin sayfasının başında tek bir uzak haftayı nedenleri, eksikleri, bakılacak tarihleri ve gidişiyle anlatır. Hareket puanı "hareketli" olan
hafta *kritik*, "kıpırdanma" olan *kıpırdanma*, Avrupa modelinin normalin 1,2 katı üstünde gördüğü *erken işaret* sayılır. Hiçbiri yoksa "Şu an kritik hafta yok" yazar ve
yalnız en yatkın haftayı gösterir.

## Karar ve senaryo (`forecast/snow` → `karar`)

`analysis/senaryo.py` ortalama yerine üyelere bakar ve bir tarihe oynar: ilk 15 günde en çok üyenin kar gösterdiği 3 gün, sonrasında 5 gün.
Yakında kar yoksa başlık bunu söyler; uzak dönem için tarih ve yüzde değil, haftaların hareketi yazılır (aşağıda).
Kar gelen üyelerden soğuğun şiddeti, yolu, kar miktarı, o günlerin haritası ve varsa öncü işaret çıkarılır; öteki üyeler karşı senaryodur.
Her iddianın yanında aynı yöntemin 1999–2020 kışlarındaki isabeti yazar (`araclar/iddia_olcum.py`): üyelerin %60'ı buluşunca 1–5 gün önceden ≈ 8/10,
6–9 gün önceden ≈ 8/10; 10. günden sonra ≈ 4/10. 16. günden sonrası takvimden iyi değil: uzak tarih "hedef" diye sunulmaz. ECMWF bu sınamada yoktur. İddialar `history`de saklanır, Karne'de sonuçlanır.

## Kendi saatlik modelimiz (`havadrm/analysis/kendi.py`)

Hiçbir hazır tahmin (hava kodu, kar tahmini, olasılık) okunmaz. ECMWF, ICON-EU, GFS ve ARPEGE'nin ham alanları (sıcaklık, nem, yağış akısı, 850 hPa
sıcaklık ve rüzgarı, deniz suyu sıcaklığı) alınır; bunların İstanbul'da yağışa, yağmur/sulu kar/kara ve şiddete nasıl döndüğü havalimanı
gözlemlerinden öğrenilir (lojistik regresyon, katsayılar `havadrm/data/kendi_model.json`). Karadeniz bandı ayrı bir özelliktir.

Sınav: her kış, o kış eğitimde yokken tahmin edildi.

| Sınav | Yeni model | Önceki kural |
|---|---|---|
| Gerçek model tahminleri, 4 kış: yağış becerisi | 0,57 | 0,48 |
| Gerçek model tahminleri, 4 kış: kar becerisi | 0,52 | 0,39 |
| 2005–2022 (ERA5 atmosferi), 18 kış: kar becerisi | 0,60 | 0,38 |
| 5° altında yağarken yağmur/kar ayrımı | %91 | %80 |

Kar dediği 532 saatin 379'unda kar ya da sulu kar yağdı; kar yağan 533 saatin 337'sini yakaladı. Sınırlar: arşivdeki model tahminleri kısa vadelidir
(yaklaşık ilk gün), 2. ve 3. günün becerisi daha düşük olacaktır; kar şiddetinin saati zayıf tutar (aşağıda);
ilçe farkları gözlemle doğrulanmamıştır.

Şiddet (`araclar/siddet_olcum.py`): son 4 kışın gerçek tahminlerinde önceki sürüm 539 kar saatinin yalnız 13'üne "kar yağışı", hiçbirine "yoğun" diyordu
(gerçekte 71 ve 4); "şiddetli yağmur"u ise 44 saat yerine 310 saat söylüyordu. Düzeltilince "kar yağışı ve üstü" 69 saat söylenir; tam saatinde %20, ±3 saat içinde %83 tutar
(rastgele %48). Saat yerine gün sorulunca kuvvetlenme (orta ya da yoğun kar) öngörülebilir: 18 kışta beceri 0,38, hiç görülmemiş 4 kışın gerçek tahminlerinde 0,14 (53 gün).
"Yoğun kar" ayrı olarak doğrulanamadı: 4 kışta yalnız 3 gün var ve söylenen 8 saatin hiçbiri tutmadı. Çevre noktaları, 700 hPa nemi, kararsızlık gibi ek alanlar denendi, kazanç vermedi.

Yerde tutan kar (`hourly.tutma`): 1 mm kar suyu 0°'de 0,95; 1°'de 0,6; 2°'de 0,2 cm kalınlık bırakır. Atatürk, Sabiha Gökçen, Sarıyer ve
Kartal'ın ölçülmüş kar kalınlığıyla sınandı (`araclar/kalinlik_olcum.py`, 15 kış, 586 gün, her kış dışarıda):

| | Yeni | Önceki oran |
|---|---|---|
| Ortalama hata | 1,50 cm | 1,73 cm |
| "5 cm ve üstü" deyince tuttu | %68 | %52 |
| 5 cm ve üstü olduğunda önceden demişti | %27 | %35 |

15 kışın 12'sinde daha iyi; kazanç 0,24 cm (%90 aralığı 0,12–0,33). İlçe satırındaki aralık (0,4×−2 … 1,2×+3), ölçülen değeri günlerin
%79'unda içerdi. Sınırlar: atmosferin çoğu ERA5'tir, yani tahmin hatası içermez; 15 cm'nin üstünde örnek azdır; aralık günlük toplamlarla ölçüldü.

Denendi, eklenmedi: Karadeniz bandının yerini düzeltmek. Bant saatlerinde model kıyıya fazla (%51 dedi, %46 oldu), güneye az (%36 dedi, %43 oldu)
yağış veriyor; ama düzeltme doğru yeri seçme oranını havalimanlarında %67,9'dan yalnız %68,1'e çıkardı (%90 aralığı −1,3…+1,8 puan). Yüksek
çözünürlüklü modellere ek ağırlık vermek de ayırt edilebilir bir kazanç getirmedi (%68,7 → %69,5).

Yeniden eğitim: `araclar/model_indir.py`, `araclar/era5_indir.py`, sonra `araclar/model_egitim.py`.

ECMWF'nin kar isabeti (`araclar/ecmwf_kar_olcum.py`, 2016–2024 kışları, havalimanı gözlemine göre beceri): 1. gün 0,62; 5. gün 0,58; 7. gün 0,33;
9. gün 0,34; 12. gün 0,13; 14. gün 0,03. GEFS ile aynı 67 başlangıçta karşılaştırma ağırlığı değiştirmeye yetecek fark göstermedi.

## Radar simülasyonu (0–3 saat)

Ardışık karelerden hareket bulunur, son görüntü ileri taşınır; taşınan yağış, yerinde kalan yağış ve son yarım saatteki büyüme/sönme
birlikte tartılıp olasılığa çevrilir (`analysis/nowcast.py`, katsayılar `data/radar_model.json`).

Sınav (`araclar/radar_topla.py`, `araclar/radar_sinav.py`): 96 yağışlı başlangıç, denenen bölge ayarda yokken. Beceri: 1 kusursuz, 0 hep ortalamayı söylemek.

| Kaç dakika sonrası | Yeni | Yalnız taşıma | Yağış yerinde kalsa |
|---|---|---|---|
| 12 | 0,72 | 0,69 | 0,62 |
| 30 civarı (24–36) | 0,58 | 0,52 | 0,43 |
| 60 | 0,45 | 0,36 | 0,22 |
| 90 | 0,40 | 0,30 | 0,14 |
| 120 | 0,36 | 0,27 | 0,08 |

**Haritadaki kareler** (`nowcast.kareler`): son görüntü boylarına göre altı banda ayrılıp taşınır; küçük parçalar dakikalar, büyük kütleler saatler içinde
aynı dokuda yeni parçalara dönüşür. Alan taşınan yağışınki kadar kalır, yer olasılığın en yüksek olduğu yerdir. Önceden olasılığı %40'ı aşan yer boyanıyordu:
süre uzadıkça olasılık düştüğü için yağış siliniyor, kalanı hiç değişmeyen düz bir leke oluyordu. Sınav (`araclar/radar_cizim.py`, 43 yağışlı başlangıç; 60. dakikada 20, 120. dakikada yalnız 5; tek gün):

| Dakika | Örtüşme: yeni / eski | Alan, gerçeğe oranı, en kötü %10: yeni / eski | Doku, gerçeğe oranı: yeni / eski |
|---|---|---|---|
| 30 | 0,68 / 0,64 | 0,71 / 0,57 | 0,61 / 0,21 |
| 60 | 0,52 / 0,46 | 0,54 / 0,21 | 0,75 / 0,22 |
| 90 | 0,44 / 0,38 | 0,42 / 0,05 | 0,93 / 0,23 |
| 120 | 0,39 / 0,35 | 0,60 / 0,00 | 1,17 / 0,13 |

Yalnız yer isabetine bakılırsa görüntüyü olduğu gibi kaydırmakla aynı düzeydedir (60. dakikada 0,53); kazanç alanın, dokunun ve değişimin gerçekçi olmasıdır.

ARPEGE'nin yağış alanıyla harmanlamak denendi, yer isabetini düşürdüğü için eklenmedi (60. dakikada beceri 0,46 → 0,38; dört bölge, tek gün).

Saatlik tahminde radarın payı bu beceriyle azalır, kalanı kendi modelimizindir: 12. dakikada %61, 1. saatte %44, 2. saatte %40, 3. saatte %36.
Sınırlar: sınav tek bir günün (23.12.2026) yağmurudur, kar yok; 120 dakikanın ötesi ölçülmedi; iki becerinin ölçüldüğü yer ve zaman farklı olduğundan pay yaklaşıktır.
Karadeniz bandının bulunması yalnız yapay bantlarla sınandı.

## İstanbul diyagramları (`forecast/diyagram`)

`analysis/diyagram.py`: GFS (GEFS, 31 üye, 35 gün), ECMWF (50 üye, 15 gün) ve GEM (21 üye, 16 gün) üyelerinin İstanbul merkez noktasındaki
850 hPa sıcaklığı ve 6 saatlik yağışı; `uygulama/diyagram.js` çizer. GFS ve ECMWF açık arşivden, GEM Open-Meteo topluluk API'sinden gelir.
Kar satırı, 850 hPa ≤ −8°C ve yere yakın ıslak termometre ≤ 1,5°C iken yağış (≥ 0,1 mm) gösteren üyelerin payıdır (16 günde günlük, 35 günde üçer günlük).
Modelin kendi kar işareti kullanılmaz: ılık havadaki sulu karı da kar sayıyordu. Havalimanı gözlemiyle GFS günlük isabeti (CSI) 0,50'den 0,61'e çıktı
(22 kar günü, kısa vade); kural gerçek karın yaklaşık %10–25'ini kaçırır. Üstündeki satır günlük ortalama 850 hPa sıcaklığıdır.
Soğuğu (günlük ortalama ≤ −8°C) gören üye payı, günün 1991–2020 olağanıyla (`data/t850_istanbul.json`, `araclar/diyagram_iklim.py`) kıyaslanır.

GEM'in İstanbul isabeti ölçüldü: son 95 günün ana koşularında 850 hPa sıcaklığında GFS'ten iyi, ECMWF ile başa baş (`araclar/gem_olcum.py`);
2001–2016 kışlarında kar gününü GEFS'ten 1–3 gün önceden daha zayıf, 4–9 gün önceden en az onun kadar iyi bildi ve ikisinin ortalaması GEFS'ten iyi çıktı
(`araclar/gem_kar_olcum.py`). Bu yüzden kar yüzdesine 4–15. günlerde ¼ ağırlıkla girer (ECMWF ½, GEFS ¼). 10. günden sonra ölçülebilir katkısı yok.
Bir model alınamazsa diğerleriyle devam edilir.

## Yol haritası

- Diğer iller (konum listesi `havadrm/config.py` içinde)
- Ensemble sonuçlarını geçmiş tahminlerle doğrulayıp olasılıkları kalibre etmek
- EA/WR indeksi ve bloklama/boşalma sinyallerinin ERA5 ile geçmiş kar olaylarına karşı doğrulanması
- Gerçek MJO dinamik tahmini (ECMWF/GEFS RMM)
