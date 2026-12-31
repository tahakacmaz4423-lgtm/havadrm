# havadrm — İstanbul kar potansiyeli analizi

İstanbul için kar potansiyeli olan günleri önceden bulan, karın öncüllerini nerede izlemek gerektiğini gösteren ve
radarla saat saat yağış veren kişisel uygulama. Tahminlerde MGM verisi kullanılmaz; MGM'den yalnız İstanbul radar
görüntüsü alınır.

## Uygulama

`uygulama/` klasörü, Claude içinde yalnız sahibine açık bir uygulama olarak çalışır. Dört sekmesi vardır:

- **Şimdi:** 14 ilçe ve Florya için 72 saatlik saat saat hava (ilk 3 saat radar simülasyonu, sonrası kendi modelimiz), 72 saatte kar (başlangıç saati, ilçe ilçe miktar, Karadeniz bandı) ve 7 günlük tahmin. Hafif kardan çok yoğun kara ikonlar: `uygulama/ikon.js`.
- **Radar:** Son 84 dakikanın gözlemi (İstanbul ve Balıkesir radarları birleşik), 3 saatlik simülasyon, Florya için varış saati, süre ve tür, Karadeniz bandının yeri ve kayması, ilçelere varış, simülasyonun karnesi.
- **Kar:** **Tahmin** bölümünde karar, üç kısa neden, karın altı koşulundan hangisinin tamam hangisinin eksik olduğu ve uzak haftalardaki hareket; uzun anlatım, dönem dönem beklenti, güven ve yanılma payı dokununca açılır. **Takvim**de ilk 15 gün için gün gün, sonrası için yalnız haftalık kar olasılığı (16. günden sonra günlük tahminin becerisi yok: `araclar/vade_olcum.py`). **Harita**da 5 haftanın anomali haritası, **Diyagram**da GFS, ECMWF ve GEM üyeleri, **Karne**de geçmiş tahminlerin sonucu.
- **Takip:** Kutup vorteksi ve SSW yorumu; karın öncülleri sırasıyla (vorteks → blok → Sibirya → Kırım/Balkan → İstanbul → Karadeniz).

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
| İstanbul ensemble | ECMWF IFS ENS 0.25° (50 üye) + NCEP GEFS 0.5° (31 üye) | Gün gün kar olasılığı |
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
| GFS dikey profili (Skew-T) | Open-Meteo açık arşivi (`analysis/profil.py`) | Open-Meteo API |
| GEFS 300 hPa rüzgarı ve Ege basıncı | Open-Meteo Ensemble API (`analysis/jet.py`) | yok; eksikse rapor bunu yazar |

GRIB dosyalarından yalnız gereken alanlar indirilir; tam kar raporu 4 çekirdekte yaklaşık 5 dakika sürer.

## Görsel indirme (`uygulama/indir.js`)

Her harita ve diyagramın altındaki düğme, başlığı, hükmü, renk açıklaması ve tarihiyle 1080 piksel genişliğinde bir PNG hazırlar; haftalık haritalarda dördü tek görselde de iner.
Kaydetme claude.ai'nin `downloads` yeteneğiyle olur (iPhone'da paylaşma ekranı); yetenek yoksa düğmeler görünmez, kaydetme kapalıysa görsel ekranda açılır.
Görselin içindeki yazılar için Figtree gömülüdür (`figtree-*.woff2`, SIL Open Font License, `figtree-OFL.txt`).

## Haftalık anomali haritası (`forecast/anomali`)

`analysis/anomali.py`, bugünden başlayan 5–6 haftanın (Pazartesi–Pazar) hava haritasını 2,5° ızgarada (90° K – 30° G) verir. Belge 195–230 KB'tır; veritabanı sınırı 256 KiB olduğundan `app_data.LIMIT` (240 KB) testle korunur (`test_anomali_belgesi_en_uzun_takvimde_sigar`). Yeni bir alan eklerken önce buraya bak.

| Alan | İçerik | Kod |
|---|---|---|
| `alan.tmin.t10` | en soğuk günün 850 hPa sıcaklığı (0–90° K) | 0,1 °C, int16, −32768 boş |
| `alan.t850.d`, `.k` | 850 hPa sapması ve adımı | int8 × `k` (0,05–0,2 °C), −128 boş |
| `alan.z500.f1`, `.z1` | 500 hPa sapması (renk) ve gerçek yükseklik (çizgi) | 1 m, int16 |
| `alan.msl.hpa10` | deniz seviyesi basıncı | 0,1 hPa, uint16, 0 boş |
| `kar8`, `yon`, `eg` | uzak hafta: −8 °C payı ve sıklık oranları | uint8 |
| `dag` | yüksek dağ maskesi, bütün haftalar için bir kez | bit |

- **Dört harita, her biri tek soru:** *Kar soğuğu* (haftanın **en soğuk gününün** 850 hPa sıcaklığı, üyelerin ortancası; kalın çizgi −8 °C), *Sıcaklık farkı* (850 hPa sapması), *500 hPa* (renk sapma, çizgi 60 m aralıklı gerçek yükseklik), *Basınç* (gerçek basınç, 5 hPa aralıklı izobar, Y ve A merkezleri).
- **Renk ile sayı aynı değerdendir:** renk sınıfı ekranda yazan yuvarlanmış sayıdan seçilir (`ANOMALI.katman`, `index`). Lejant, imleç, kart ve PNG aynı paleti ve aynı sayıyı kullanır (`tests/harita_ekran.cjs`). Basınç tam hPa'ya yuvarlandığı için renk sınırı, aynı değerin izobarından yarım hPa ayrı olabilir.
- **Gri:** veri yok ya da hesap dışı (yüksek dağ; uzak haftada 80. enlemin kuzeyi ve sıklık haritalarında 30., −8 °C haritasında 20. enlemin güneyi). Dağa komşu ara noktalar da boştur, değer uydurulmaz.
- **İyi / kötü etiketi** haritalarda artık yoktur; hafta için kar hükmü Tahmin bölümündedir. `yorum.maddeler` bölgesel değerlendirme olarak haritanın altında açılır.
- **Eski raporlar** (`normal` ve int8 sapmalarla) açılmaya devam eder; çizimin yaklaşık olduğu yazılır.
- **Tahmin:** kar raporunun zaten indirdiği ECMWF (50 üye, tam kapsadığı ilk haftalar) ve GEFS (31 üye, 35 gün) alanları; ek indirme yoktur. ECMWF üyeleri bitince yer basıncına ECMWF 46 günlük tahmini de yarı ağırlıkla katılır.
- **Normal:** `havadrm/data/iklim.npz` (NCEP/NCAR günlük normalleri, 3 harmonik). Modellerin NCEP'ten kendi seviye farkı 2025–26 kışının analizlerinden ölçülüp çıkarılır. `python araclar/iklim_uret.py` yeniden üretir.
- **Yorum:** her bölge göstergesinde, haftalık doğal oynamanın yarısını aşan üyelerin payı ölçülür (rastgele haftada yaklaşık %31). %45 ve üstü eğilim, %60 ve üstü belirgin sayılır. İstanbul satırı, üyelerin oluk/sırt ve soğuk/ılık durumunun 1991–2020'deki karlı hafta oranına dayanır.
- **Uzak hafta:** ortası 11 günden uzak haftalarda (`KAR_VADESI`, `ANOMALI.erken`) dört harita da **aynı ölçütle** boyanır (`analysis/egilim.py`): bir yerde haftalık sapması doğal oynamanın 0,75 katını geçen üyelerin payı, modelin kendi eski tahminlerindeki olağan payının 1,3 katını aşıyor mu? En az 5 üye gerekir ve öteki yandan %15 çok olmalıdır; iki yan başa başsa boyanmaz. Payda, o alanı veren modellerindir; iki model eşit ağırlık alır. 30–80. enlemlerin dışı gridir. Kart ve harita İstanbul için aynı noktayı okur. Hava yolu, basınç merkezi, derece ve −8° uzaklığı çizilmez. Boyalı yer ne kadar tuttu (`araclar/egilim_olcum.py`, 66 GEFS tahmini × 31 üye, ekrandaki kuralla, kış dışarıda; olağanın katı. Her haftadan dört gün örneklendi; altı kış var, 66 bağımsız olay yok):

  **Kar soğuğu haritası ayrıdır** (`anomali.kar_sogugu`): haftanın en soğuk gününde 1500 metrede −8° ve altını gören üyelerin payı boyanır; kalın çizgi payın yarıyı geçtiği yerdir. GEFS'in uzak vadedeki soğuk kayması (Avrupa'da ortalama −0,7°, İstanbul'da −1,2°) çıkarılır. Ölçüm `araclar/eksi8_olcum.py`: 2020–2025'in 66 tahmini, 31 üye, gerçek GEFS analizi, kayma o kış dışarıda bırakılarak. İlk sürüm kaymayı 5,6°'lik ERA5'e göre −1,8° ölçmüştü; farkın çoğu ızgaradandı ve soğuğu olduğundan uzak gösteriyordu:

  | Gün | %10–25 denen yerde oldu | %25–50 | %50–75 | %75+ | Takvime göre Brier becerisi (%90 aralık) | Sınır hatası / takvim | Sınırın kaydığı yön |
  |---|---|---|---|---|---|---|---|
  | 11–17 | %18 | %35 | %65 | %92 | +0,10 (0,08…0,13) | 636 / 730 km | %69 |
  | 18–24 | %17 | %36 | %65 | %89 | 0,00 (−0,03…0,02) | 748 / 774 km | %65 |
  | 25–31 | %17 | %36 | %68 | %85 | −0,01 (−0,03…0,00) | 782 / 818 km | %50 |

  Paylar tutuyor, ama 18. günden sonra takvimden daha iyi bilmiyor; o haftalarda harita "belirsizlik çok yüksek" yazar.

  | Gün | Soğuk / ılık | Oluk / sırt | Alçak / yüksek |
  |---|---|---|---|
  | 11–17 | 2,0 / 1,7 | 2,1 / 1,9 | 2,1 / 2,1 |
  | 18–24 | 1,4 / 1,4 | 1,6 / 1,5 | 1,5 / 1,5 |
  | 25–31 | 1,2 / 1,2 | 1,4 / 1,3 | 1,5 / 1,3 |

  Basınç kartı Avrupa'nın ortasına (45–55K, 0–30D) bakar: orada alçak varken 1991–2020 kış haftalarının %51'i bizde belirgin ılık, %2'si soğuk; yüksek varken %57'si soğuk, %6'sı ılık geçti (r −0,58; önceki Avrupa–Hazar farkında −0,39). Hüküm kutusu basınçla sıcaklığın birbirini tutup tutmadığını söyler. Dört uzak harita aynı çerçevede açılır.

  18. günden sonra boyalı yerin yarısından azı tuttu (%24–42). Model düzeltmesi (`fark_gfs05`) son kıştan geldiği için sızıntı olabilir diye ayrıca kış dışarıda düzeltmeyle ölçüldü: başarı düşmedi (soğuk 2,0 / 1,6 / 1,4). Üye ortalamasının deseniyle ölçüm (`araclar/harita_olcum.py`, 2020–2025, Avrupa–Atlantik):

  | Gün | Desen uyumu (z500 / t850 / basınç) | Ters çıkan | Güçlü sinyalde yön tutan |
  |---|---|---|---|
  | 4–10 | 0,89 / 0,85 / 0,87 | %0 | %97–98 |
  | 8–14 | 0,70 / 0,65 / 0,67 | %0–2 | %89–92 |
  | 11–17 | 0,52 / 0,48 / 0,51 | %3–6 | %84–87 |
  | 18–24 | 0,26 / 0,29 / 0,23 | %11–32 | %74–80 |
  | 25–31 | 0,21 / 0,20 / 0,22 | %18–23 | %68–77 |

  "Güçlü sinyal", üye ortalamasının doğal oynamanın 0,67 katını aşmasıdır; üyelerin dörtte üçünün uzlaşmasına yaklaşık denktir, üyelerle doğrudan sınanmadı. Vadeye bağlı kayma düzeltmesi de denendi, haritayı iyileştirmedi.
- **Soğuğun yönü** (`analysis/soguk_yon.py`): her hafta, üyelerin kaçında dokuz bölgeden hangisinin belirgin soğuduğu (haftalık sapma ≤ −0,75 sd) ve bunun modelin kendi olağan payının kaç katı olduğu. Ok, soğuğun girdiği üyelerin ortak akışından geriye izlenir; yol daha soğuk yerden gelmiyorsa çizilmez. Uzak haftalarda *Kar soğuğu* haritasının yerini alır; bölge × hafta tablosu her hafta görünür. `araclar/soguk_yon_olcum.py`, 66 GEFS tahmini × 31 üye, kış dışarıda:

  | Gün | "Olağandan sık" (≥1,3 kat) denen yer | "Uzak duruyor" (≤0,6 kat) denen yer |
  |---|---|---|
  | 11–17 | olağanın 2,1 katı sık soğudu | 0,5 katı |
  | 18–24 | 1,3 katı | 0,7 katı |
  | 25–31 | 1,0 katı: bilgi yok | 0,8 katı |

  18. günden sonra ok çizilmez ve tek ton mavi kullanılır: soğuğun doğuda mı batıda mı olacağı 11–17. günde %74–76, 18–24. günde %50 doğru çıktı. 30K'nin güneyi boyanmaz. Üyelerin payı olasılık değildir: en yüksek paylar gerçekleşenin yaklaşık iki katıdır. 1–10. günler ayrıca sınanmadı.
- **Güven:** Avrupa–Atlantik'te üyelerin işarette uzlaşma oranı (%85 yüksek, %70 orta, altı düşük).
- **Sınırlar:** Isınma nedeniyle sapmalar hafifçe artıya kayıktır. Yüksek dağlarda (yer basıncı 850 hPa altı) basınç ve sıcaklık gösterilmez.

## Karne ve bildirim

- `forecast/gozlem`: son 120 günün gerçekleşen karı (4 noktanın en yükseği, Open-Meteo arşivi). Uygulama bunu saklanan günlük raporlarla (`history/…`) karşılaştırıp karneyi çıkarır.
- `python -m havadrm uygulama --parca hepsi --gecmis DOSYA`: `DOSYA` önceki raporlardır (history koleksiyonunun `as_file` çıktısı). Çıktıdaki `bildirim` yalnız anlamlı değişimde doludur (`analysis/karne.py: alert`). 4 gün ve sonrası için kar artışı en az iki güncel model ailesinde görünmelidir; haftalık yüzdenin yükselmesi haber değildir. Uzak dönemin haberi yalnız `analysis/uyari.py` kararından çıkar.
- `meta/kar` ve `meta/radar`, o çalıştırmanın yenilediği belgelerin saatini de taşır (`rapor`, `radar`, `saatlik`; yenilenemediyse boş). Uygulama başarısız denemeyi buradan söyler.
- Bir iddia, dönemde herhangi bir olumlu gözlem varsa (en az 1 cm ya da bir havalimanında 3 saat kar) tuttu sayılır; "tutmadı" için her günün gözlemi gerekir.

## Uzun vadede Türkiye'ye sistem gelişini ne haber veriyor?

1979–2025 NCEP/NCAR yeniden analizi ve ERA5 kar günleriyle (desen: 1991–2020) sınandı (`araclar/desen_egitim.py`):

- **Bölgesel basınç deseni** (`analysis/systems.py`): Türkiye–Balkan oluğu, Balkan soğuğu, Kuzey Denizi–Hazar farkı (NCP), Britanya–Norveç sırtı. Desen bilindiğinde günlük ve haftalık beceri normale göre +0,35 ve +0,32 (normal, ölçek ve katsayılar sınanan kış görülmeden). Desenin kendisi ECMWF/GEFS üyelerinden ve 46 günlük ECMWF EC46'dan alınır. EC46 ağırlığı geçmiş tahminlerle sınanmadı.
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
   "Yeterli soğuk" eşiği havalimanı ve meteoroloji istasyonu gözlemleriyle ölçüldü (`araclar/esik_olcum.py`, 2005–2022, Kasım–Mart, 5 istasyon, 34 654 yağışlı saat).
   Kesin sınır değildir; olasılık hesabında kullanılmaz, "soğuk yeterli mi" göstergesi ve diyagram içindir:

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
   Önceki sürümün kaydı (1991–2020) karnenin kullandığı kayıttan %12 fazla kar günü sayıyordu. AO/NAO/MJO'nun aynı günlere ait çarpanları gösterilir ama olasılığı
   değiştirmez (gecikmeli etkilerden yalnız İskandinavya bloğu ×1,18 değiştirir; MJO yalnız izlenir): 29 kışlık (3516 gün) kış-dışarıda-bırak doğrulamada taban orana göre beceri katmadılar
   (Brier beceri skoru −0.002, %95 GA −0.006…+0.003).
4. **Birleştirme:** `p = w·ensemble + (1−w)·normal`.
   - `w`, 1. günde 0.97, 13. günde 0.67, 14. günde 0.45, 15. günde 0.30, 16. günden sonra 0.10'dur (`report.py`); basınç deseni yarım ağırlıkla katılır. ECMWF +14. günde biter, +15. gün GEFS ve GEM'indir.
   - Potansiyel penceresi: 3 günlük ortalama olasılık normalin en az 1.5 katı ve en az %12.
5. **Gerekçe:** Her gün için destekleyen (+) ve sınırlayan (−) etkenler Türkçe olarak yazılır.
6. **Kutup dinamiği:**
   - Polar vorteks: her üyede vorteks momentleri (Seviour vd. 2013). Merkez < 66°K ise kayma, en/boy oranı > 2.4 ise bölünme; 60°K zonal rüzgar < 0 ise SSW. Kaymanın yönü (Avrupa/Batı Rusya, Sibirya, Pasifik, Kanada) raporlanır.
   - Soğuk hava boşalması: kaynak (Sibirya, Urallar, Barents, Batı Rusya) → kapı (Kırım KD kapısı, Balkan kapısı) → hedef (İstanbul 850 hPa ≤ −8°, Ankara ayrıca). Tek geçiş hesabı `tasinim.py` içindedir (aşağıda). KD kapısı + Sibirya yüksek basıncı batı uzantısı ≥ 1035 hPa = Sibirya atağı; Balkan kapısı = kutup kaçağı.
   - Bloklama: Tibaldi–Molteni ölçütü, 10–60°D. Eksik üye "blok yok" oyu değildir: sayıma girmez, geçerli üye %80'in altındaysa o gün sonuç verilmez; Hovmöller diyagramıyla bloğun hareketi izlenir.
7. **Yedek klimatoloji:** ERA5 indirilemezse uygulama literatüre dayalı yaklaşık değerlere geçer ve bunu açıkça belirtir.

## Test

```bash
python -m pytest -q
node tests/yorum_ekran.cjs
node tests/basinc_ekran.cjs
node tests/harita_ekran.cjs
node tests/veri43_ekran.cjs
```

## SSW yorumu (`forecast/snow` → `ssw`)

Ani stratosferik ısınma (SSW): 10 hPa'da 60°K kuşak ortalama batı rüzgarının kasım–martta ters dönmesi (Charlton ve Polvani 2007; olaylar arası en az 20 gün). `analysis/ssw.py` dört soruyu cevaplar:

1. **Oldu mu?** GFS analizinin rüzgarı mevsim başından izlenir. Olaydan sonra rüzgar bir hafta boyunca normalin üstünde kaldıysa o olay kapanmış sayılır: 40 günde toparlanan 20 olayın 30–60. günleri olağandan ayırt edilmedi.
2. **Olacak mı?** GEFS'in 31 üyesinin 35 günlük 10 hPa rüzgarı. Üye payı doğrudan yazılmaz; `araclar/ssw_tahmin.py` ile 2000–2019'un 370 eski tahmininden 312 uygun olanında o pay görüldüğünde kaç kez gerçekten döndüğü yazılır:

   | Pencere | Olağanı | Hiçbir üye | %20'den az | %20–80 | %80 ve üstü | Brier becerisi |
   |---|---|---|---|---|---|---|
   | 1–15. gün | %11 | %2 | %29 | %58 (12 tahmin) | %94 | +0,62 |
   | 16–25. gün | %16 | %3 | %27 | %42 | %83 | +0,27 |
   | 26–35. gün | %18 | %8 | %14 | %43 | %80 (5 tahmin) | +0,11 |

   Eski tahminler 11, bugünküler 31 üyelidir; oranlar bu yüzden yaklaşıktır.
3. **Aşağı iniyor mu?** 150 hPa'da 60°K kuzeyinin ortalama yüksekliği, olaydan sonraki 3–12. günlerde normalin en az 0,5 sd üstündeyse "indi" denir.
4. **İstanbul için ne demek?** `araclar/ssw_olcum.py`: ERA5, 68 kış, 47 SSW. Rastlantı aralığı başka kışların aynı günleriyle kuruldu.
   - 10–29. günlerde İstanbul ortalama 0,9° daha ılık (p = 0,01; 1959–1990'da +0,5°, 1991–2026'da +1,3°). Karlı gün sayısında ayırt edilebilir bir değişiklik yok. Sonraki dönemlerin farkları rastlantıdan ayrılmıyor.
   - Etki takvimi (`takvim`): 0–7. günlerde etki yere inmez, 8–13. günlerde ilk etkiler, **14–42. günlerde asıl dönem**, 43–60. günlerde sürebilir, sonra söner. Dönemler kaynaklardan alındı (Baldwin ve Dunkerton 2001; Baldwin ve ark. 2021; Hall ve ark. 2021; Met Office: 2–6 hafta), sonra ERA5'te 47 SSW ile sınandı: kutup üstünde yer basıncının sapması sırayla +0,22 (p = 0,12), +0,27 (0,06), **+0,33 (0,001)**, +0,32 sd (0,004). İstanbul'da kar payı yalnız benzer tarihli (±25 gün) SSW'lerden sayılır ve bütün kışlarla yan yana yazılır. Ocak ortasına yakın 23 SSW'nin 17'sinden sonra 45 günde kar yağdı (%74, bütün kışlarda %82); hepsinde ilk kar dört hafta içindeydi. Önceki sürüm 10–29. günlerin ortalama ılıklığını ve 45–60. günlerdeki zayıf kar artışını sıralı bir takvim gibi yazıyordu: bu yanlıştı, ortalama içindeki soğuk dalgaları gizliyordu. Beklenen SSW'nin günü, dönüş gören üyelerin ilk ters döndüğü günlerin ortancasıdır.
   - Belirleyen yüksek basıncın yeri (olaydan sonraki 5–45. günler, 7 günlük ortalama): yalnız İskandinavya'da ise haftaların %59'u belirgin soğuk (iki yarıda %61 ve %59), yalnız Grönland'da ise %5'i (%4 ve %6).

SSW kar yüzdesine katılmaz. Söylenen ihtimaller `history` belgesinde saklanır; kış sonunda ölçülebilir. Yenilemek: `python -m araclar.ssw_indir`, `python -m araclar.ssw_olcum`, `python -m araclar.ssw_tahmin indir`, `python -m araclar.ssw_tahmin`.

## Uzman tahmini (`forecast/snow` → `uzman`)

`analysis/uzman.py` yeni bir olasılık hesaplamaz; raporun ölçülmüş sayılarını bir tahmincinin sırasıyla okur: hüküm → büyük resim ve soğuğun
yolu → altı koşul (blok, soğuğun Karadeniz'in kuzeyine inmesi, İstanbul üzerinde soğuk, soğukla aynı üyede ve aynı saatlerde yağış, Karadeniz bandı, yerde tutacak
soğuk) → dönem dönem beklenti → güven → nerede yanılabileceği → fikrini neyin değiştireceği. Koşullar kar bekleniyorsa o döneme, beklenmiyorsa ilk 10 güne bakar.

## Gün ve hafta yorumu, erken takip (`forecast/snow` → `yorum`, `erken`, `profil`)

Metinler kurallarla, raporu üreten koşunun sayılarından yazılır; kar yüzdesini değiştirmez. Eşikler (%30, %50, 30 m/s, 2 hPa) deneyseldir.

- `yorum.py`: 16 günün her biri ve 6 hafta. Merkezde yağış (≥ 1 mm), kar koşulu (850 hPa ≤ −3°, ıslak termometre ≤ 1°) ve il genelinde kar (dört noktadan biri ≥ 1 cm) ayrı sayılır.
  Haftalık pay aynı üyeyi yedi gün izler ve ham üye payıdır; takvimdeki yüzde ayrıca mevsim normalini ve vadeyi hesaba katar, bu yüzden ikisi aynı çıkmaz.
- `erken.py`: 7–21 gün ötede haftanın durumu `uyari.karar`'dan gelir. AO/NAO/MJO yalnız bağlamdır.
- `tasinim.py` kapılardaki soğuk hava geçişine ve 6–48 saatte İstanbul'a varışına, `jet.py` 25° D boyunca 300 hPa rüzgarı ile Ege alçağına, `profil.py` üç günün en yağışlı saatinin dikey kesitine bakar.
- AIFS'in kuru saatlerdeki −0,05 mm'ye varan yağış gürültüsü sıfır sayılır (`sources/ensemble.py`); yoksa kuru üyeler bozuk veri diye elenir ve model yağışlı tarafa kayar.
- `history` → `yorum1`: Karne'de Brier puanıyla sınanacak günlük, haftalık ve EC46 olasılıkları.

## Deneysel atmosfer göstergeleri (`forecast/snow` → `atmosfer43`)

`python -m havadrm.veri43` sekiz göstergeyi okuyup `HAVADRM_CACHE/atmosfer43.json` dosyasına yazar (`--strict`: biri bile tam değilse kod 2). Aynı önbellekle ardından üretilen kar raporu bunları kart olarak ekler; dosya yoksa alan hiç oluşmaz. **Kar olasılığına, adaya ve bildirime katılmaz** (`decision: false`). `HAVADRM_SIMDI` açıkken çalışmaz. Sabah görevi bu komutu henüz çalıştırmıyor.

| Gösterge | Kaynak | Önbellek / eskime |
|---|---|---|
| ENSO (RONI), QBO 30 ve 50 hPa | NOAA CPC `data/indices` | 24 saat / okuma 72 saat, dönem 62 gün |
| SCAND, EA/WR, EA | NOAA CPC `*_index.tim` | aynı |
| Kar örtüsü (Balkanlar, Karadeniz kuzeyi, Batı Rusya) | USNIC IMS 24 km NetCDF, `pId=231` | 6 saat / okuma 36, geçerlilik 48 saat |
| Nem taşınımı (IVT), İstanbul, 72 saat | Open-Meteo GFS profili | 3 saat / 6 saat |

- IMS dosyasındaki an 00 UTC değildir (ör. 20.00 UTC): saat dosyadan okunur ve `time_coverage_end` ile karşılaştırılır. `pId` numaraları <https://usicecenter.gov/Products/ImsData> sayfasındadır; yanlış numara başka bir ürünün PDF'ini döndürebilir.
- Bağlantı ve 5xx hatası üç kez denenir; 4xx ve biçim hatası denenmez. Neden kartta yazar.
- IMS için `netCDF4`, `cftime`, `pyproj` ve `usicecenter.gov` ağ izni gerekir.

## Uzak haftalarda hareket (`havadrm/analysis/hareket.py`)

"O gün kar yağacak" demez, hangi haftada hava düzeninin olağanından ayrıldığını izler. Sekiz düzenin (Balkan ve Batı Rusya soğuğu, Türkiye oluğu, kuzeyli akış,
Britanya sırtı, İskandinavya, Ural ve Grönland blokları) haftalık sapması GEFS'in 35 günlük 31 üyesinden alınır; eski tahminlerdeki dağılımın üst %20'sine giren 1, üst %10'una giren
2 puandır. Bugünkü koşu 3 ve 7 gün öncekilerle karşılaştırılır; ECMWF 46 günlük tahmini ikinci görüştür (tutma oranı ölçülmedi).

Eşikler 2000–2019'un 257 eski tahmininden (`araclar/hareket_olcum.py`), sınav o ölçüme girmeyen 2020–2026 kışlarının 78 gerçek tahmininden (`araclar/hareket_sinav.py`):

| Mesafe | İşaret verilen düzen kuruldu (olağanı) | Kar |
|---|---|---|
| 8–14. gün | %33–51 (%14–20) | puan ≥ 6: %57 (37 hafta), puan 0: %16 (normal %25) |
| 15–21. gün | %20–37 (%14–19) | söylemiyor |
| 22. günden sonra | ilk ölçümde seçilenler sınavda tutmadı | söylemiyor; yalnız izlenir |

Tablo iki ölçümün **birleşimidir**, bağımsız sınav değildir. Yalnız sınavda (78 tahmin, 8–14. gün): puan ≥ 6 yalnız 4 hafta, 2'sinde kar (normal %35); 4–5 puan 14 hafta, %14;
1–3 puan %11; puan 0 %26. Düzenlerin kendisi sınavda da olağanının 2–6 katı sıklıkta kuruldu; kar için puanın işe yaradığı bağımsız olarak kanıtlanmadı. Haber koşulları "Erken sistem kararı" bölümündedir.

## Geçmiş kar provası (`araclar/prova.py`)

2022–2026 arasındaki 6 kar olayının 10, 7, 5, 3 ve 1 gün öncesi ile kar yağmayan 8 dönem, o günün arşivlenmiş ham tahminleriyle baştan sona yeniden çalıştırıldı (38 rapor; gerçek: ERA5, ≥ 1 cm).

| Söylediği | Tutan |
|---|---|
| "Kar geliyor" | 18 iddianın 16'sı |
| "Kar bekliyorum" | 8 iddianın 5'i |
| "Kar ihtimali ciddi" | 6 iddianın 3'ü |
| "Kar beklemiyorum" | 6 seferin 6'sında kar yağmadı |

Günlük olasılığın hatası (Brier; küçük iyi) ve takvim normalininki: 1–3. gün 0,06 / 0,17, 4–7. gün 0,08 / 0,24, 8–15. gün 0,13 / 0,15. Yani 8. günden sonra kazanç azdır.
Tarihler karlı dönemlerin çevresinden seçildiği için tutma oranları normal bir kıştakinden iyimserdir. Şubat 2024'ten önce ECMWF, hiçbirinde GEM ve radar yoktur.
Bir olayın raporları birbirine bağlıdır; 38 rapor 38 bağımsız sınav değildir. Prova, dosyaların o sabah saat 08:41'de yayımlanmış olup olmadığını bilemez; arşivde yayın saati yok.

## Soğuk hava geçişi sınavı (`araclar/gecis_olcum.py`)

Geçiş = aynı üyede, aynı noktada ve aynı saatte 850 hPa soğuğu, kuzeyli yön ve en az 5 m/s. Eski tanım günün en düşük sıcaklığını günün ortalama yönüyle birleştiriyordu.
ERA5, 18 kış (Kasım 2005 – 10 Ocak 2023), 2.639 gün, 141 kar günü (≥ 1 cm):

| | Eski | Yeni |
|---|---|---|
| Geçiş günü; 0–2 günde kar | 297; %49 | 294; %49 |
| Geçiş + İstanbul'a ulaşma; 0–2 günde kar | 207; %63 | 200; %63 |
| Geçiş var, ulaşma yok; 0–2 günde kar | 90; %17 | 94; %19 |
| Kar gününden önceki 0–2 günde geçiş görülen pay | %90,8 | %90,1 |

84 eski GEFS koşusunda (2020–2026, her aralık–mart haftada bir, 1–9. gün) %25 eşiğini geçen 104 / 103 günün ikisinde de %50'sinde gerçekten geçiş oldu; eşikler değiştirilmedi.
Yeni hesap tutarlıdır ama kar tahminini iyileştirdiği gösterilmedi. Sınırlar: canlı arşivde 850 hPa rüzgârı 12 saatte birdir, 06 ve 18 UTC değerleri ara değerdir; ERA5'te bu düzen
geçiş günlerinin yaklaşık %10'unu kaçırır. Ulaşma, soğuğun izlediği yolu değil saat sırasını ölçer.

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

## Saat, kapsam ve birim denetimi

Her kaynağın dört anı ayrı saklanır (`havadrm/kaynak.py` → `forecast/snow.kaynaklar`): **model başlangıcı**, **yayımlanma**, **indirilme**, **geçerlilik**.
Kaynağın bildirmediği an `null` kalır ve uygulamada "bilinmiyor" yazar. Open-Meteo API yanıtlarında model başlangıcı yoktur; açık arşivde `meta.json` dosyasından okunur.
Durum: `güncel`, `kısmi` (üye ya da saat eksik), `eski`, `yedek`, `eksik`. Uygulamada Kar sekmesindeki "Veri kaynakları" bölümü.

- **Biten gün:** bir UTC günü, saat 24.00 UTC olmadan ve o günü 18 UTC'ye kadar gören bir model koşusu başlamadan geçmiş sayılmaz (`config.gun_bitti`, `stratosphere.gecmis_mi`).
  İstanbul'da 00.00–03.00 arasında "dün" de henüz bitmemiştir. Bitmemiş günün kutup rüzgarı tahmindir; "SSW oldu" dedirtmez, tamamlanmış gün yoksa "şu an" da yazılmaz.
- **Kutup kuşağı:** 24 boylamın her biri günün dört 6 saatlik diliminde ayrı ayrı bulunmalıdır. Biri bile eksikse o günün ortalaması verilmez.
- **API yanıtı** (`havadrm/dogrula.py`): nokta sayısı ve sırası, istenen yere en çok 1° uzaklık, birim, saat dilimi, bütün noktalarda aynı saatler, beklenen ilk gün. Biri uymazsa yanıt kullanılmaz.
- **Açık arşiv ve GRIB:** ızgara boyutu, GRIB birimi ve fiziksel aralık denetlenir. `.om` dosyasında birim yazmadığı için aralık dışı değer %1'i aşarsa alan geri çevrilir, tek tük değer eksik sayılır.
- **AO, NAO, PNA:** başlangıcı 2 günden eski ya da bilinmeyen GEFS tahmini kullanılmaz; 4 günden eski ölçüm "Ölçüm eski" diye yazılır.
- **Deniz sıcaklığı:** ölçüm alınamaz ya da bozuk gelirse iklim normali kullanılır ve sıcaklığın geçtiği bütün metinlerde "iklim normali, güncel ölçüm yok" yazar.
- **Yağış:** ECMWF'nin açık arşivdeki 3 saatlik toplamı saatlere eşit bölünür; saatlik ekranın altında bunun ölçülmüş şiddet olmadığı yazar.
- Eksik değer sıfıra çevrilmez. Ölçülen sıfır geçerlidir.

**İstekler** (`havadrm/net.py`): aynı istek aynı anda iki kez çıkmaz; bozuk yanıt önbelleğe yazılmaz. Günlük ya da saatlik sınır (429) dolunca o sunucuya en çok bir saat yeniden sorulmaz
(`kota.json`, süreçler arasında ortak). Yanıt vermeyen adres 5 dakika boyunca her analizde yeniden beklenmez. Tamamlanmış eski GEFS koşuları değişmediği için bir kez iner (`arsiv.sakla`).
Sınamaları `tests/test_kaynak.py` içindedir.

## Sistem takibi (`forecast/snow` → `takip`, `history` → `takip`)

`havadrm/analysis/sistem_takip.py` uzaktaki hareketli döneme kalıcı kimlik verir. Her koşu 7 günlük kayan pencerelerle taranır; puanı 4 ve üstü olan dönem aday
olur. Sonraki koşuda ortası en çok 3 gün (ilk tarihe göre 5 gün) kaymış ve işaret deseni benzeyen aday aynı kayıtta kalır; iki ayrı koşuda eşleşmeyen kapanır ve nedeni (puan / desen / tarih) yazılır,
silinmez. Aynı koşu iki kez işlenmez. Takip sayfası ilk işareti, kaymayı, aradaki düşüşü, Avrupa modeliyle kaç işaretin karşılaştırılabildiğini ve sonucu gösterir.
Kapanan sistem 14 gün içinde geri gelirse aynı kimlikle sürer; tarihi 5 günden çok kayan sistemin yeni kaydı eskisine bağlanır (`onceki`). Yalnız ECMWF, EC46 ya da GEM'de görünen
sistem de sessizce izlenir (`sahip`). Her raporda ailelerin oyu (`oylar`) ve durum değişimi (`haller`) kayda eklenir.

## Erken sistem kararı (`havadrm/analysis/aile.py`, `destek.py`, `uyari.py`)

Kart, hafta listesi, erken takip, başlık, "Gözüm bu haftada" ve telefon haberi aynı işlevi okur: `uyari.karar`.

**Kim kimden geliyor (`aile.KOKEN`):**

| Aile | Kaynaklar | Oy |
|---|---|---|
| NCEP | 35 günlük GEFS (hareket puanı), GEFS blokaj, soğuk geçişi, jet, SSW, AO/NAO tahmini, GFS | 1 |
| ECMWF | IFS ENS, onun uzatılmışı EC46, IFS çözümlemesinden başlayan AIFS | 1 |
| ECCC | Kanada topluluğu (GEM) | 1 |
| gözlem | ölçülen endeksler, SST, kar örtüsü | yok |

Aileler ortak gözlem kullanır; "yeterince bağımsız" sayılırlar. Aynı modelin sonraki koşusu sürekliliktir, ikinci oy değildir.
Bir aile **destek** verir: koşusu en çok 2 günlük ve başlangıcı biliniyor, aynı dönemde (±3 gün) kendi puanı en az 4, işaret deseni benziyor (ilişki ≥ 0,5), Balkanlar ya da Türkiye üzerindeki
işaretlerden biri ortak. **Karşı**: aynı işaretlerin çoğu olağanın altında. **Eksik**: veri yok, eski, dönemi kapsamıyor ya da başlangıcı bilinmiyor; hiçbir yöne oy değildir.
`destek.py` aynı sekiz işareti ECMWF topluluk ortalamasından (açık veri) ve GEM'den hesaplar; 7 günlük pencere yüzünden ikisi yalnız 8–12 gün ilerideki dönemleri görür. Ötesinde yalnız EC46 vardır.

Durumlar: İlk işaret, İzlemede, Tekrarlanan sinyal (en az 3 gün arayla), Bağımsız modellerle destekleniyor, Güçleniyor, Zayıflıyor, Modeller ayrışıyor, Sona erdi.
**Haber** için hepsi gerekir: en az iki destek, hiç karşı yok; takvim haftası "hareketli" ve kar yağdıran düzenlerin payı en az 3 (önceki eşikler); ayrı bir koşuda tekrar; zayıflamıyor;
o dönemin 5 gün yakınına daha önce haber verilmemiş; susturulmamış. "Hareketli" yalnız 14 güne kadar söylendiğinden daha uzak sistemler sessizce izlenir.

**Geçmiş sınavı** (`araclar/uyari_indir.py`, `araclar/uyari_sinav.py`): eski kod (1c7de81) ile yeni kod, 2023/24–2025/26 kışlarının 360 günü ve 2026 sonbaharının tahminleriyle yeniden oynatıldı.
"Tuttu": o dönemde en az üç düzen gerçekten kuruldu. GEM'in ve eski EC46'nın arşivi yoktur.

| Üç kış | Haber | Tuttu | Dönemde kar | Vade (ortanca) |
|---|---|---|---|---|
| eski kural | 9 | 7 | 3 | 9 gün |
| yeni kural, ikinci aile şartı olmadan | 10 | 8 | 3 | 12 gün |
| yeni kural | 9 | 7 | 3 | 12 gün |

Örnek küçük: isabetin arttığı **kanıtlanmadı**. GEFS adaylarının tutma payı 8–10. gün %75, 11–17 %65, 18–24 %40, 25–31 %32, 32. gün %32; aynı sözün başka kışta tutma payı %15–24. 11–12. günde
ECMWF de destekliyorsa %84 (11 ayrı hafta), kararsızsa %56 (10 ayrı hafta). 18 günden uzakta kış için bağımsız arşiv yoktur; EC46 ile yalnız 2026 sonbaharı ölçülebildi, sonuç çıkmaz.

Sınav (`araclar/takip_sinav.py`): 2000–2019'un 257 haftalık tahmini ve ayara girmeyen 2020–2026'nın 78 tahmini. Her yöntem haftaların %20'sini seçti; tablo seçilen haftalarda kar
yağma sıklığıdır (normali %25–27):

| Yöntem | 8–14. gün (5 / 11 üye) | 15–21. gün | 22–28. gün | Sınav, 8–14 / 15–21. gün |
|---|---|---|---|---|
| Bugünkü hareket puanı | %45 / %47 | %35 / %35 | %25 / %27 | %25 / %25 |
| Puan + önceki koşuda da görünmesi (±3 gün) | %36 / %38 | %23 / %28 | %30 / %28 | %36 / %21 |
| Benzer geçmiş kışlar (8 göstergeden) | %35 / %39 | %25 / %39 | %20 / %24 | %31 / %12 |
| Benzer geçmiş kışlar (haritadan) | %29 / %29 | %20 / %27 | %20 / %22 | – |

- Süreklilik ve benzer kışlar puanı geçmedi, eklenmedi. 22. günden sonra hiçbiri takvim normalini güvenilir biçimde aşmadı.
- 5 yerine 11 üye yakın haftayı yalnız biraz iyileştirdi (%45 → %47); eşikler değişmedi.
- Sınav kışlarında bugünkü puan da normalin üstüne çıkmadı (78 tahmin, %90 aralığı −16…+11 puan): üstünlük bağımsız olarak kanıtlanmış değildir.
- Haber kuralını sıkılaştırmak işe yaramadı: iki koşuda da 6 istemek isabeti artırmadan yakalanan karlı hafta payını düşürdü (yalnız ≥6: %27; önceki ≥4: %10; önceki ≥6: %7).
  Arşiv haftalık olduğundan bu, 7 gün arayla süreklilik demektir; uygulamadaki 1–3 günlük aralık sınanamadı.
- 15–21 gün kala görünen işaretlerin yaklaşık yarısı bir hafta sonra kaybolmuştu (5 üye %54, 11 üye %51, sınavda %56).
- Arşiv yalnız aralık–şubat çıkışlarını içerir; sınama haftada 3 gün, uygulama 7 gün örnekler; kar ERA5'ten türetilmiş vekil ölçümdür.

## 35 günlük günlük analiz, deneme (`havadrm/gunluk35.py`, `havadrm/analysis/analiz35.py`)

Kapalı gelir. Yalnız `--gunluk35 KLASÖR` verilince, sabah raporunun hesapladığı sayılardan günde bir kez kurulur: yeni istek göndermez, haber üretmez, uygulama belgelerini, kar olasılığını, eşikleri, olay kimliklerini ve haritaları değiştirmez. Yeni zamanlanmış görev yoktur.

```bash
python -m havadrm uygulama --parca kar --gecmis gecmis.txt --cikti uygulama_veri --gunluk35 KLASÖR   # sabah çalışmasına eklenen deneme seçeneği
python -m havadrm gunluk35 --klasor KLASÖR                                                          # bugünün metni; yoksa "yok" der, eskisini göstermez
python -m havadrm gunluk35 --klasor KLASÖR --girdi ornek/gunluk35/kasim/2026-11-26_0541Z.girdi.json # kayıtlı girdiden, ağ olmadan
python -W ignore araclar/gunluk35_prova.py KLASÖR 2026-11-25 2026-11-26                             # geçmiş sabahları ham arşivden yeniden kur
python -W ignore araclar/gunluk35_prova.py tasima BOŞ_KLASÖR 2026-11-25 2026-11-26                  # geçmişin taşınması: her gün ayrı boş klasörde
python araclar/gunluk35_kontrol.py say ornek/gunluk35/ham/2026-12-27_1240Z.npz 2027-01-08 2027-01-10 # üye sayıları, ham veriden bağımsız hesapla
python araclar/gunluk35_fark.py ESKİ.girdi.json YENİ.girdi.json                                         # iki sürümün aynı andaki girdisi: değişen sayılar ve kararlar
python araclar/gunluk35_kar_ayrisma.py 2026-11-26 2026-12-02                                            # bir günde GEFS–IFS kar farkı nokta nokta; prova önbelleği ister
python araclar/gunluk35_rastlanti.py ornek/gunluk35_buyuk/2026-11-26_0541Z.girdi.json gefs16 2026-12-02 2026-12-08   # büyük ölçekli fark rastgele üye gruplarında da çıkıyor mu
```

**Günde tek rapor.** Anahtar İstanbul takvim günüdür. Sabah saati kayıtlı görevdeki 08.41'dir (`HAVADRM_GUNLUK35_SAAT` ile değişir); ondan önceki çalıştırma rapor yazmaz. `rapor/GÜN.json` tamamlanmanın tek ölçüsüdür: önce girdi, sonra rapor, sonra metin ve geçmiş yazılır; her dosya yan dosyadan tek adımda yerine geçer. Yarıda kalan adımlar sonraki çalıştırmada rapordan onarılır. Klasörde aynı anda tek süreç yazar. Tam rapor o gün bir daha değişmez; eksik rapor yalnız tam girdiyle, aynı dosyada tamamlanır.

**Geçmiş.** Karşılaştırma yalnız `gecmis.json` dosyasına bakar. Dosya kendi özetini taşır; özeti tutmayan ya da başka sürümle yazılmış kayıt kullanılmaz, `.bozuk` adıyla ayrılır, bir önceki sağlam kayıt (`gecmis.onceki.json`) ve eldeki raporlar okunur. Sonradan kurulan raporlar `yeniden/` altında kendi geçmişiyle durur; canlı kayıtla karşılaştırılmaz.

**Geçmişin sabahlar arasında taşınması (kapalı gelir, sabah görevine eklenmedi).** Sabah çalışması her gün boş bir makinede başlar. `--gunluk35-gecmis DOSYA` depodan alınan dökümü yükler; sonuçtaki `gunluk35.belge` (`path`, `file_path`, `bytes`) saklanacak kayıttır ve uygulama belgelerinin listesi olan `files` içine girmez. Görev açılırsa izleyeceği sıra: `gunluk35` koleksiyonunu dosyaya döker ve sürümünü not eder; çalıştırmayı `--gunluk35 KLASÖR --gunluk35-gecmis DÖKÜM` ile yapar; `belge` varsa aynı sürüm şartıyla (`ifVersion`) yazar.

| Durum | Sonuç |
|---|---|
| Döküm boş (ilk gün) | "karşılaştırma yapılamadı"; kayıt başlar |
| Döküm yok, yarım, özeti tutmuyor, başka sürüm | "karşılaştırma yapılamadı"; `belge` verilmez, depodaki son sağlam kayıt yerinde kalır |
| Aynı gün ikinci çalıştırma | kayıtta bugünün tam raporu varsa yenisi yazılmaz |
| İki makine aynı anda | sürüm şartı ikincinin yazmasını reddeder |

**Zaman.** Veri kesimi UTC'dir. Her kaynağın model başlangıcı, yayımlanma, indirilme ve geçerlilik anları ayrı durur; bilinmeyen boş kalır. Kesimden sonra yayımlanmış kaynak kullanılmaz. Kesim anında elde olduğu gösterilemeyen girdisi olan ya da sonradan kurulan rapor `gecmis_sinavi.uygun: false` taşır.

**Bulgular.** Her bulguda değer, birim, geçerli üye sayısı, aile, kaynak, bölge, geçerlilik aralığı, karşı bulgu ve eksikse nedeni vardır; metindeki `[K12]` JSON'daki numaradır. `rol: karar` mevcut formülün kullandığı değer (kar üyeleri, 35 günlük GEFS işaretleri, EC46 haftası), `bağlam` yalnız açıklamadır. AO, NAO, MJO, ENSO, QBO, kutup girdabı, SSW, jet, blokaj, kapı geçişi ve IVT bağlamdır.

Kaynakta dört bilgi ayrı alandır: `dosya` (alındığı an; arşivden sonradan mı indirildi), `erisim` (kesim anında elde olduğu kanıtlı mı), `kosu` (model koşusu doğrulandı mı), `karar` (karar hesabında mı, yalnız bağlam mı). Geçerlilik koşudan önce başlıyorsa parçaların kökeni `koken` alanındadır.

**Göstergeler.** Kapıda geçiş, İstanbul'da 850 hPa −8 °C, en az 1 mm yağış, soğuk ile yağışın aynı üye ve saatte olması, en az 1 cm kar ve yerde birikim ayrı göstergelerdir; zincir değildir. Kar hesabı −8 °C'yi değil, yağış saatinde 850 hPa ≤ −3 °C ve ıslak termometre ≤ 1 °C'yi arar. Nokta, saat, birim ve eşik `olcutler` alanında ve raporun "ÖLÇÜTLER" bölümündedir. Hepsinin birlikte gerçekleşmesi hesaplanmaz, çünkü ayrı nokta ve saatlerde ölçülürler.

- **Aynı gün.** İki ailenin desteği ancak aynı geçerli günde ölçütü (üye payı %25) geçerlerse birleştirilir. Ayrı günlerin en yüksek değerleri "farklı günlerde" diye yazılır. "Yalnız" sözü öteki aileler dönemi bütünüyle ölçüp hiç göstermiyorsa kullanılır.
- **Aynı üye.** Dönem sayısı üye kimliklerinden gelir (`uyeler`): dönemin en az bir gününde gösteren üye bir kez sayılır. Günü ya da saati eksik olan ve göstermeyen üye "bilinmiyor"dur. Kimlik modeller ve koşular arasında eşlenmez; dönem iki koşudan birleşiyorsa toplam verilmez. Karar bölümünün dönem toplamı bu sayımla doğrulanmazsa özete girmez.
- **Geçişin bağlanması.** Bir geçiş döneme ancak aynı üyede 6–48 saat sonra dönemin bir gününde −8 °C görülürse bağlanır. Önceki iki gün "öncü gün" olarak ayrı yazılır.

Soğuma, yağış ya da kar verisi yoksa kar sonucu "belirsiz" kalır. Aday yoksa 15 günlük tahminin öne çıkardığı dönem "olay değildir" notuyla incelenir.

**Takip kayıtları.** Kimlik, oy, durum ve bildirim günü sistem takibinden okunur. Tarihi örtüşen kayıtlar birleştirilmez; neden ayrı durdukları `kayit_iliskileri` alanındadır. Kayıt son koşuda eşleşmediyse son eşleşen puan ile aynı tarihlerin bugünkü puanı ayrı yazılır ve yön "belirsiz"dir; takibin kendi durumu ve haber kararı `teshis` alanında aynen durur. Kalan süre İstanbul takvimiyle dönemin başına ve sonuna sayılır.

**Günler.** Bugün ayrıdır; 1–10. günler tek tek, 11–17, 18–24, 25–31 ve 32–35. günler dönemdir. EC46 ve hareket haftaları kendi tarihleriyle, ortak gün sayısıyla yazılır; haftalık değer günlere dağıtılmaz.

**Dünden fark.** Yalnız bir önceki takvim gününün satırıyla, aynı geçerli günlerde ve aynı modelde yapılır. Bir model bugün gelmediyse karşılaştırılmaz ve zayıflama sayılmaz. Üye payı 10 puandan az oynadıysa "benzer"dir. Koşu yeni değilse, koşusu bilinmiyorsa ya da üye sayısı değiştiyse yön yazılmaz. Dönemin en yüksek günü değiştiyse iki zirvenin farkı verilmez; tarih kayması ve her iki günün kendi değişimi yazılır.

**Koşu, gün ve üye (7A.2).** Bu kurallar yalnız bu raporu değil, günlük kar olasılığını ve takibi de değiştirir. Önce/sonra tablosu: `ornek/gunluk35/7A2_BULGULAR.md`.

- **Üye yalnız kendi koşusunda aynı üyedir.** Her İstanbul günü bütünüyle tek koşudan okunur. Geçiş ile sonraki 48 saat, çok günlük ortalama ve ardışık gün sayımı koşu sınırını aşmaz; gerekince günler ikisini de kapsayan eski koşudan alınır. Koşusu bilinmeyen gün başka güne bağlanmaz.
- **Gün 24 saattir.** Yağış ve kar 01–24 damgalarındadır, son günün gece yarısı da istenir. Eksik saatli gün tam gün paydasına girmez; o günde görülen kar üye sayımında kalır, görülmemesi "bilinmiyor"dur.
- **Eksik değer sıfır değildir.** Geçersiz üye günlük ve çok günlük payda aynı kuralla dışarıda kalır; özet gösteren, göstermeyen ve bilinmeyeni birlikte verir.
- **Eşleşme yön değildir.** Kaydın eşleşmediği koşuda aynı tarihlerin puanı ayrı alandadır (`kars`). `uyari.karar` eğilimi ve sürekliliği yalnız gerçek eşleşmelerden okur; son koşuda ayrı eşleşme yoksa kayıt nedeniyle birlikte sessiz izlenir.

**Yerel sonuç ve gelişim (7B.1, `havadrm/analysis/gelisim.py`).** Her üye bir dönemde altı gruptan tam birine girer: kar ve birikim; kar, birikim eşiğinin altında; kar, birikim belirsiz; yalnız yağış eşiği; iki eşik de yok; kar belirsiz. Gruplar 7A.2'nin koşu, saat ve geçerli üye işlevlerinden kurulur; `tests/yerel_7b.py` bağımsız denetim sayımıdır, uygulama onu okumaz. GEFS ve IFS'te geçiş → 6–48 saat sonra −8 °C → yerel sonuç, yalnız aynı ürün, aynı koşu ve aynı kaynak üye numarasıyla (`no`) bağlanır; numara yoksa "birlikte ölçülemedi" yazılır. Geçip bağlanmayan, verisi kesildiği için bilinmeyen ve geçişsiz üyeler ayrı sayılır. Hiçbir karar bu bölümü okumaz. Bulgular: `ornek/gunluk35/7B1_BULGULAR.md`.

**Büyük ölçekli düzen ve üye (7B.2, `havadrm/analysis/buyuk.py`).** `hareket`, `systems` ve `blocking` üye değerlerini ortalamaya indirmeden önce, yalnız `--gunluk35` açıkken ve aynı okumadan, kaynak üye numarası ve koşusuyla girdiye de yazar (`buyuk`); yeni istek yoktur. Geçiş grubu ile bu değerler ancak ürün, koşu ve üye numarası aynıysa bağlanır. Her grup, geçişten önceki iki günde ve geçiş gününde aynı koşunun öteki üyeleriyle karşılaştırılır; geçişi olmayan üyede dönem ortalaması yazılır ve öncü sayılmaz. Haftalık ortalama, jet payı, nem akısı ve EC46 yalnız bağlamdır. Eşik yoktur, hiçbir karar bu bölümü okumaz. Telefon özeti en çok üç cümledir; eski uzun özet teknik bölümün başındadır. Bulgular: `ornek/gunluk35/7B2_BULGULAR.md`.

**Dünden bugüne (7B.3, `havadrm/analysis/revizyon35.py`).** İki soru ayrıdır. `pencereler`: aynı tarihler dünkü ve bugünkü koşuda yeniden sayılır; bugün, 1–10. günler ve bugünkü dört dönem iki koşuda da aynı takvim günleridir. Kar, birikim, soğuma bağlantısı ve kapı bileşimi ayrıdır; eksik üyeler sonucu çevirebiliyorsa yön söylenmez. `sistemler`: aynı kimlikli kaydın dönemi ve aile desteği; yalnız iki gün de eşleşen kaydın takipteki yönü aktarılır. `izleme`: dün "yarın yeniden ölçülecek" denen büyük ölçekli işaretin aynı tarihlerdeki bugünkü değeri, sırası ve bugün öne geçen işaret. `uzak`: 20. güne ulaşan sessiz dönemler; aday ve bildirim açmaz. Üyeler koşular arasında eşleştirilmez. Bunun için geçmiş kaydı son iki takvim gününün üye dilimini taşır; dilim ve model değerleri kayıpsız sıkıştırılır, belge 250.000 baytı geçerse önce eski günlerin ayrıntısı bırakılır (uygulama deposunun belge sınırı 256 KiB). Hiçbir karar bu bölümü okumaz. Bulgular: `ornek/gunluk35/7B3_BULGULAR.md`.

**Meteorolojik değerlendirme (7B.4, `havadrm/analysis/sentez35.py`).** Her gün, dönem ve olay penceresi için aynı yapı kurulur (`gelisim.sentez35`): en iyi desteklenen açıklama, karşı senaryo, ikisini ayıran ölçü, yorumu değiştirecek sonraki ölçüm ve eksik veri. Sonuç dört ayrık üye grubundan okunur: kar eşiği, karsız yağış, yağışsız soğuma, yağışsız. Her aile tek ürünle konuşur (AIFS yalnız IFS ölçülemezse); bilinmeyen üyeler sonucu çevirebiliyorsa ya da gün eksikse açıklama seçilmez, aileler ayrılırsa kazanan seçilmez. 850 hPa −8 °C ne gerekli ne yeterlidir ve bu yüzden soğumadan kar gösteren üyeler ayrıca yazılır; faz ölçüsü kar hesabının girdisi olduğu için ayrı kanıt sayılmaz. AO, NAO, MJO, stratosfer, aylık endeksler ve EC46 haftası hiçbir açıklamanın dayanağı değildir. GEFS ile IFS'in kar farkı 10 puanı geçen her tam ölçülmüş günde dört nokta sırayla, GEFS'te aynı 0,5° hücresinden okunan merkez ile Sancaktepe birlikte dışarıda bırakılır; fark tek noktaya bağlıysa nokta adıyla yazılır, değilse merkez yağışı, soğuk saat yağışı ve ıslak termometre karşılaştırılır. Telefon özeti üç cümledir: sonuç, gerekçe, yorumu değiştirecek ölçüm. Yüzde üretilmez; hiçbir karar bu bölümü okumaz. Bulgular: `ornek/gunluk35/7B4_BULGULAR.md`.

**Uygulamadaki yeri (`python -m havadrm gunluk35-yayin`, `havadrm/gunluk35_yayin.py`).** Sabah 08.41 görevi önce ana raporu `main` ile üretir, yazar ve bildirimini verir; bu komut ondan sonra, görevde sabitlenmiş kayıttan ayrı bir klasörde çalışır. Yalnız üç belge üretir: `gunluk35/rapor` (Kar → "35 gün, deneme"), `gunluk35/gecmis` (60 günlük satırlar, son iki günün üye dilimi) ve `gunluk35/takip` (deneyin kendi takip kaydı; ana geçmişteki kayıt yalnız ilk gün okunur). Üçü tek çağrıda ve depodaki sürümleriyle yazılır. Bildirim, nöbet ve ana belgeler çıktıya girmez. Depo dökümü okunamazsa hiçbir şey yazılmaz; geçmiş kaydı bozuksa üzerine yazılmaz. Aynı gün ikinci çalıştırma kaynak okumadan biter.

**İki raporun ortak verisi (`havadrm/ortak75.py`, kapalı).** Ana raporun taze JSON yanıtını denemede yeniden kullanma provası; hiçbir komut açmaz. Koşusu doğrulanamayan yanıt paylaşılmaz. Çevrimdışı ölçüm: `python araclar/prova_ortak75.py --kayit KAYIT --cikti CIKTI` (ham kayıt depoda yok). Kazanç küçük çıktı: `ornek/ortak75/7B5_BULGULAR.md`.

**Kaldırılan ara denemeler (7C, 7H).** `dallar35`, `senaryo35` ve `uzak35`, `izlem35` 7F–7J ile aşıldı; araçları, testleri, örnekleri, `ornekleme35` ve `onizleme35` ile birlikte silindi, kayıt geçmişinde durur (son hâli `f3a815b`). İçlerinden kullanılan iki işlev (`fark_yonu`, `_yerel`) `sentez35` içindedir.

**Örnekler (`ornek/gunluk35/`).** `ornek/gunluk35_cift`: `kasim` ve `aralik` çiftlerinin, büyük ölçekli üye değerlerini de taşıyan girdileri; öncü takibi bunlarda görülür. `ornek/gunluk35_buyuk`: `kasim/2026-11-26` ve `bugun` girdilerinin üye değerleri eklenmiş hâli; öteki alanları aynıdır. `ornek/gunluk35_canli`: uygulamada yayımlanan ilk raporun girdisi (27 Aralık 2026, 21.48). Hepsi gerçek veridir; dosya adında veri kesimi (UTC) vardır. `ham`: üye sayılarını yeniden saymak için dört İstanbul noktasının ham üye değerleri. `bugun`: 27 Aralık 2026, bütün kaynaklar. `aralik` ve `kasim`: art arda iki sabahın, kesim anına kadar yayımlanmış ham dosyalarla sonradan kurulmuş hâli. Bunlarda GEM, AIFS, AO/NAO, MJO, kutup rüzgarı, jet, deniz sıcaklığı ve profil yoktur, çünkü o sabahki hâlleri kanıtlanamıyor.

**Sınırlar.** Gerçekleşme yüzdesi boştur: bu dönemler için doğrulanmış geçmiş yok. Zemin sıcaklığı ve İstanbul'da yerdeki kar akışta yok. Blokaj, oluk ve kapı geçişi AIFS ve GEM'den okunmuyor. Dikey profil üç, IVT iki gün ileri gider. 15. günden sonra günlük değer yalnız GEFS'tendir ve 33. günde biter.

## 35 günlük deneysel analiz motoru, 7F (`havadrm/analysis/motor7f.py`)

Kapalıdır: üretim kodu çağırmaz, haber üretmez, tahmini ve takip kayıtlarını değiştirmez. GEFS ile ECMWF üye alanlarından basınç merkezlerini, blokajı, oluk ve sırtı, soğuk rezervi ve siklonları okur; ölçütü geçen dönemlere kalıcı kimlik verir; üyeleri soğuğun ölçülen yoluna göre senaryolara ayırır; ertesi sabah kayıtla karşılaştırır. Sistem yoksa senaryo yazmaz. Üye sayısı olasılık değildir.

```
python -W ignore -m araclar.alan7f_kayit KLASÖR 2026-11-26                       # üye alanlarını ham arşivden kaydeder; ağ kullanan tek parça, elle çalışır
python -m araclar.motor7f KLASÖR/2026-11-26.alan.npz --girdi GİRDİ.json --hafiza HAFIZA.json --klasor ÇIKTI   # ağsız rapor; GİRDİ 35 günlük deneme raporunun aynı sabahki girdisidir
```

`ornek/motor7f/`: sistemli (26 Kasım) ve sistemsiz (27 Aralık) gerçek örnek, alan kayıtları, bir önceki sabahın hafızası ve ardışık sabahların takibi (`takip.txt`).

## 35 günlük deneysel atmosfer motoru, 7G (`havadrm/analysis/motor7g.py`)

Kapalıdır. 7F sistemi bulur ve kimliğini izler; 7G aynı sistemi gerçek rüzgârla açıklar. Ürünler: GEFS (31 üye, 35 gün), ECMWF IFS (50, 15 gün), ECMWF AIFS (51, 15 gün). IFS ile AIFS aynı başlangıç bozulmalarını kullandığı için tek kurumdur; kurumlar eşit ağırlıklıdır.

| Dosya | İş |
|---|---|
| `analysis/fizik7g.py` | 250 hPa rüzgârından jet kolları; 850 hPa rüzgârıyla sıcaklık taşınımı ve zamanla değişen geri yörünge (24 ve 48 saat); blokaj olayı (en az 5 gün; yer, süre, hareket); oluk ve sırtın yeri, gücü, eğimi, derinleşmesi; kapı ölçüleri; yol kuralı |
| `analysis/alan7g.py` | üye alanlarından küçük kayıt (`GÜN.alan7g.npz`, 2 MB) |
| `analysis/senaryo7g.py` | üyelerin yolu, gruplar, ayrışma bölgesi, ayıran öncü ölçüler |
| `analysis/motor7g.py` | üç ayrı sonuç (düzen, soğuğun ulaşması, İstanbul'da kar), haftalık görünüm, değişim geçmişi, metin |
| `analysis/sinama7g.json` | geçmiş sınamanın sonuçları; rapordaki bütün başarı sözleri buradandır |
| `motor7g_sabah.py` | sabah köprüsü, ayrı süreç |

**Yol kuralı.** Üç kanıta bakılır: hava parçasının geldiği yer, soğuk taşınımını yapan rüzgârın yönü, soğuğun indiği kapı. En az ikisi aynı yolu gösterip hiçbiri karşı çıkmazsa yol adlandırılır. İki yolu birden gösterirse "karma", yetmezse "belirsiz"dir; ikisi de en yakın senaryoya dağıtılmaz. Rüzgâr 320–360° arasındaysa iki yolun sınırıdır, kanıt sayılmaz. Olasılık yalnız sınamada iklimden iyi olduğu iki ayrı arşivde gösterilen vadelerde yazılır; AO, NAO, MJO, ENSO, QBO ve polar vorteks bağlamdır, hiçbir payı değiştirmez.

**Kaynaklar.** GEM'in (GEPS) üye rüzgârları ve alanları açık arşivde yok; beş noktanın 500 hPa yüksekliği ve 850 hPa sıcaklığı tek istekle alınır, yalnız destekleyici sayı yazılır, yolu ve payı yoktur. EC46'nın üst seviye alanı açık değil, yalnız yer basıncı ve yer sıcaklığı var; oy değildir. GEFS 35. günü vermez, o gün boş kalır. Soğuk eşiği sınamayla aynı tanımdadır: ERA5'in son 20 kışı; GEFS'in ölçülmüş vade kayması çıkarılır. ECMWF'in kayması (geçmiş sürümde −0,3…−0,6 °C) bugünkü sürümde ölçülmediği için çıkarılmaz.

```
python -m araclar.alan7g_kayit KLASÖR 2026-11-26                    # ağ kullanan tek parça, elle çalışır
python -m araclar.motor7g KLASÖR/2026-11-26.alan7g.npz --alan7f GÜN.alan.npz --girdi GİRDİ.json --hafiza7f H7F.json --hafiza H7G.json --klasor ÇIKTI
python -m araclar.arsiv7g ec|ecr|era|gefs                           # sınama arşivi (.cache/7g)
python -m araclar.sinama7g ozet && python -m araclar.sinama7g puan  # sınama
python -m havadrm gunluk35-yayin … --motor7g                        # sabah denemesi; seçenek yazılmazsa hiçbir şey değişmez
```

**Geçmiş sınama.** 160 yayımlanmış ECMWF tahmini (2015/16–2022/23, 50 üye) ve 434 yeniden tahmin (2005/06–2018/19, 10 üye). Gerçek: ERA5 (yeniden analiz); kar için METAR (gözlem). Modelin kendi başlangıç analizi gerçek sayılmaz. Normal, sapma ve ayar yalnız tahminden önceki kışlardan öğrenilir. Kazanç, Brier hatasının takvim bilgisine göre azalmasıdır; %90 aralığı sıfırı kapsıyorsa ya da kazanç iki arşivde birden görülmüyorsa "gösterilemedi" yazılır.

| Gün | Düzen | Soğuk | İstanbul karı | İki noktalı yönteme göre düzen | Yakalanan sistem | Boşa çıkan ilan | Yol doğru (hep Karadeniz ya da hep Balkan dense) |
|---|---|---|---|---|---|---|---|
| 1–7 | %65 | %81 | %30 | %38 iyi | 37/45 (rastgele %31) | 5/38 (rastgele %53) | 36/36 (19) |
| 8–14 | %25 | %24 | %19 | %4 iyi | 15/44 (rastgele %27) | 6/25 (rastgele %54) | 25/37 (19) |
| 15–21 | gösterilemedi | gösterilemedi | gösterilemedi | fark yok | 9/45 (rastgele %18) | 10/21 (rastgele %55) | 20/35 (18) |
| 22–28 | gösterilemedi | gösterilemedi | gösterilemedi | fark yok | 3/47 (rastgele %7) | 2/5 (rastgele %61) | 18/34 (18) |
| 29–35 | gösterilemedi | gösterilemedi | gösterilemedi | fark yok | 0/34 (rastgele %4) | 5/6 (rastgele %55) | 15/33 (17) |

Sistemin kesintisiz görülmeye başlaması: 38 dönemde ortanca 5 gün önce; 12 tanesinde en az 8 gün önce, 7 tanesinde hiç. 8–14. günde bir hafta öncesine göre güçlenen 52 haftanın %75 kadarında düzen gerçekleşti, zayıflayan 66 haftanın %39 kadarında; en yeni koşu bilinirken eski koşu ek bilgi katmadı.
GEFS ayrıca 28 koşuyla (2020/21–2022/23) denendi: 1–7. gün 5/7, 8–14. gün 3/8 sistem yakalandı; örnek küçük olduğundan kazanç oranı verilmez. Ayarı öbür kışlardan (sonrakiler dâhil) öğrenildi. AIFS ve GEM geçmişte sınanmadı.
Kazanç üye payından gelir. Jet, blokaj, oluk ekseni, taşınım ve yörünge olasılığa girmez; olasılığa katkıları sınanmadı, yalnız yolu ve gelişimi açıklar. Varışların yaklaşık yarısı "karma" ya da "belirsiz"dir ve yol puanına girmez.

**Tablo nasıl okunur (`denetim`).**
- Paydalar farklıdır, çünkü üç sütun üç ayrı şeyi sayar: o haftada başlayan gerçek sistemler, o haftada başlayan ilanlar, yolu Balkan ya da Karadeniz diye ayrılabilen gerçek soğuk varışları. Birbirine bölünmez.
- Bir hafta diliminde hiçbir sistem iki kez sayılmaz. Aynı sistem her vadede yeniden sınanır: beş satırdaki 215 kayıt 52 ayrı sistemdir (40 tanesi en az bir vadede yakalandı). Satırlar toplanmaz. Son satırdaki 34, pencere sonunda başlayan 11 sistem ölçülemediği için düşüktür.
- "Boşa çıkan" ilan, ±2 gün içinde hiçbir gerçek sistemle örtüşmeyendir. Başlangıç gününün de tutması istenirse 8–14. günde 25 ilanın 11'i, 15–21. günde 21 ilanın 13'ü tutmaz.
- 8–14. günde ilanların %76'sı tutuyor (rastgele yaklaşık %46), ama 15/44 yakalama rastgeleden ayırt edilemiyor (p ≈ 0,13).
- İlk ve son kış kısadır (13 ve 7 koşu). Yol puanında aynı haftanın ikinci koşusu yeniden sayılıyordu (`rota_ecr`), düzeltildi.
- "İki noktalı yöntem", 7E'nin fikrinin aynı ECMWF verisiyle yeniden kurulmuş hâlidir, aynı 160 tahmin ve aynı haftalarla kıyaslanır; asıl 7E başka model ve yıllarla sınanmıştı. Kendi hedefinde ikinci haftada belirgin üstünlük gösterilemedi. O yöntem İstanbul soğuğunu tahmin etmek için yapılmadığından soğuk kıyası kaldırıldı.
- Olasılık karşılığı (`guvenirlik`): 8–14. günde soğuğa %30–50 denen 133 haftada 59 kez soğuk geldi (%44). Yayımlanmış tahminlerde düzen olasılığı yaklaşık 7 puan düşük kalıyor; yeniden tahminlerde %80'in üstü biraz fazla iddialı. Ayar ECMWF'ten öğrenildi; GEFS ve AIFS için ayrıca kanıtlanmadı.
- Beceri 14. günde bitmez, azalır (`kayan`, yedi günlük kayan pencere): 7–13. günlerde %27–32, 9–15'te %18–21, 11–17'de %7–16. 13–19. günlerde yalnız yayımlanmış tahminlerde var, 15–21. günlerde iki arşivde birden doğrulanmadı. Bu yüzden 15–35. günler izlenir ama olasılık yazılmaz.
- Duyarlılık: yeniden tahminlerde yalnız perşembe koşuları alınırsa 8–14. gün kazancı %25 yerine %28–29 çıkar; karar değişmez.

**Sabah köprüsü.** `--motor7g` verilirse sabah küpünün zaten indirdiği dünya alanları ve dizin dosyaları saklanır (`arsiv.DUNYA`) ve ayrı süreç yalnız eksiği ister: uzak GEFS koşusunun ilk günleri, 250 hPa rüzgârları (17. güne kadar; sonrasında üye yolu yazılmaz) ve AIFS. GRIB satırları kuzeyden güneye dizildiği için iletinin yalnız gereken enleme kadar olan başı iner (`sources/kismi.py`); çözülen değer bütün iletidekiyle bit bit aynıdır, her iletinin koşusu, saati, üyesi ve alanı denetlenir. Aynı koşu yeniden istenirse koşu adıyla saklanan önbellek okunur.

29 Aralık 2026 sabahı, aynı girdi ve aynı motorla ölçülen ek yük (7G → 7H):

| Kaynak | İstek | İndirme | Ne kalktı |
|---|---|---|---|
| GEFS | 3.875 → 3.348 | 713 → 276 MB | 17. günden sonraki jet, güney yarıküre, yinelenen dizin okumaları |
| ECMWF IFS | 1.611 → 1.845 | 981 → 405 MB | güney yarıküre, yinelenen dizin; parçalar ayrıldığı için istek arttı |
| ECMWF AIFS | 5.203 → 4.928 | 3.230 → 1.142 MB | kullanılmayan yer basıncı, güney yarıküre |
| GEM | 1 → 1 | küçük | |
| Toplam | 10.690 → 10.122 | 4,92 → 1,82 GB (%63 az) | aynı koşu ikinci kez istenirse yalnız GEM'in 1 isteği |

İndirme 72 → 31 sn, bütün süreç 91 → 47 sn, en yüksek bellek 1,08 → 1,04 GB, işçi başına 616 → 379 MB. Rapor ve hafıza belgeleri birebir aynı çıktı; alan kaydında yalnız kullanılmayan iki basınç eğilimi dizisi ve GEFS'in 17. günden sonraki jeti yoktur. Süreler bulut makinesinin hızındadır, eski sütunun baytına dizin dosyaları girmez.

Süreç çökerse, öldürülürse ya da 10 dakikada bitmezse 35 günlük raporun belgeleri aynen kalır. Belgeler ayrı `motor7g` anahtarında döner: `gunluk35/motor` (rapor ve `ekran`), `gunluk35/motor_hafiza` (ertesi sabaha taşınır). Sabah görevi seçeneği kullanmaz.

**Analiz ekranı (7H, deneme).** `analysis/ekran7h.py` raporun sayılarını yapılı `ekran` belgesine çevirir, `uygulama/ekran35.js` onu çizer; ekran kendisi hüküm vermez. 35 günlük deneme sekmesi `gunluk35/motor` belgesini okur; belge yoksa, bozuksa ya da `gunluk35/rapor` belgesinden eskiyse önceki rapor görünümü kalır. Üye payı olasılık diye yazılmaz, 15. günden sonrası soluk ve olasılıksızdır, verisi olmayan gün sıfır değil "veri yok" görünür. Yalnız bir model ailesinin gösterdiği işaret "etkin sistem" diye sunulmaz, kartında yazılır; IFS ile AIFS tek kurumdur. "Beceri" satırı seçilen ölçünündür: soğuk ve düzende kayan pencerelerin iki arşivdeki ortalaması, karda haftalık METAR sınaması.

```
python -m araclar.onizleme7l ÇIKTI KAYNAK...                        # uygulama kabuğuyla önizleme, ağsız; KAYNAK üretilmiş belge klasörü
node tests/ekran35_ekran.cjs
```

`ornek/motor7g/`: 7F ile aynı iki sabah (26 Kasım, 27 Aralık), alan kayıtları, önceki sabahın hafızası, `fark.txt` (7F ile fark), `GÜN.belge.json` (ekranın okuduğu belge). `ornek/kismi/`: iki gerçek GRIB iletisi (parça okuma testi). `ornek/sinama7g/kar_metar.csv`: 1999–2026 havalimanı kar gözlemi.

## Hava haritaları, 7I (`uygulama/hm_*.js`, `araclar/harita7i.py`)

Kapalı deneme: üretim görevi çağırmaz, bildirim ve radar kullanmaz. Harita verisi (`harita/GÜN/`) yayına konmadıkça uygulamada bölüm görünmez.

**İki ayrı tür.** *Model haritaları* modellerin kendi alanlarıdır. *Yapay zekâ haritaları* kendi motorumuzun (`ufuk7i`, aşağıda) 35 günlük tahmini ve senaryolarıdır; izlenen soğuk sisteminin 7G senaryo haritaları da buradadır.

**Kaynak ve kapsam.** Harita koşunun yayımlanan sonuna kadar gider: ECMWF IFS ve AIFS 360 saat (15 gün), GFS 384 saat (16 gün), ECMWF topluluk ortalaması 360 saat, GEFS ortalaması 840 saat (35 gün). İlk 10 gün 6 saatlik, sonra 12 ve 24 saatliktir. İlk sürüm yalnız kendi seçimimizle 240. saatte kesiliyordu (`harita_kaynak.KOSU`); kaynak da arayüz de daha uzağa izin veriyordu. ECMWF'in 46 günlük tahmini açık arşivde yalnız haftalık fark alanı olarak vardır: üye, 500 ve 850 hPa yoktur.

| Parça | İş |
|---|---|
| `sources/harita_kaynak.py` | koşu seçimi (kesimden önce son adımı da yayımlanmış en yeni koşu), dizinden parça indirme, iletinin kimlik denetimi |
| `analysis/harita_alan.py` | türetilmiş alanlar (IVT, potansiyel vortisite, donma seviyesi, ıslak termometre, deniz etkili kar koşulları, blokaj), basınç merkezleri, izler, jet çekirdekleri |
| `analysis/harita_paket.py` | paket biçimi: 0,5° geniş alan, ilk 10 gün Türkiye çevresinde 0,25°, üst düzeyler ve topluluk 1°; dosya 235 KB'den küçük |
| `araclar/harita_iklim.py` → `data/harita_iklim.npz` | ERA5 1990–2019 normali; 30 ve 10 hPa yoktur. `numcodecs` ister (proje bağımlılığı değildir) |
| `araclar/harita_senaryo.py` | 7G senaryolarının üye alanlarından haritası: her senaryo yalnız kendi üyelerinden, temsilî üye, soğuk rezerv, yol, model farkı, dünden bugüne fark |
| `uygulama/hm_cekirdek.js` | Lambert konformal konik izdüşüm (35/65° K, 10° D), paket çözme, eş değer çizgisi, alan hesapları |
| `uygulama/hm_katman.js`, `hm_yorum.js`, `hm_yz.js`, `hm_ekran.js` | katmanlar ve renkler; haritadan ölçülen yorum; yapay zekâ bölümü; ekran |
| `uygulama/hm_uret.py` → `hm_zemin.js` | kıyı ve ülke sınırları (Natural Earth) |

- İzobarlar ve merkezler basınç alanından hesaplanır. Çizgi için alan komşu düğümlerle hafifçe yumuşatılır; dokununca okunan değer ham alandandır. Senaryo ve haftalık ortalamada izlenen merkez yolu çizilmez.
- Oynatma yalnız gerçek ardışık kareleri gösterir; ara kare üretilmez. Merkezin ilerleyişi ardışık karelerdeki yerinden okunur, rüzgâr yönünden değil.
- Paketler ekrana gelince iner. Kaynakta olmayan alan listede kapalı görünür ve nedeni katalogdadır (IFS ve AIFS'te CIN ve 30 hPa, AIFS'te CAPE ve kar örtüsü).
- Bilinen sınırlar: IFS ve AIFS'te deniz sıcaklığı yüzey sıcaklığından okunur, İstanbul açığında OISST'den 1,5 °C soğuk ölçüldü ve deniz etkili kar koşulunu değiştirebilir. Yüksek arazide 1000–850 hPa alanı modelin uzatmasıdır. GEFS'in uzun vadedeki soğuk kayması model haritalarında düzeltilmez. AIFS'in toplam suyu bulutu da içerir.

```
python -m araclar.harita7i 2026-12-29 14:00 KLASÖR            # GÜN, veri kesimi (UTC); bir gün yaklaşık 2 GB iner, 143 MB paket yazar
python -m araclar.harita_senaryo 2026-12-29 KLASÖR            # izlenen sistemin senaryoları
python -m araclar.harita_dogrula KLASÖR/2026-12-29            # paketleri yeniden inen bütün iletilerle karşılaştırır
python -m araclar.onizleme7i KLASÖR ÇIKTI                     # telefonda açılan önizleme
node tests/hm_ekran.cjs
```

## 35 günlük kendi tahmin haritalarımız, 7I/B (`havadrm/analysis/ufuk7i.py`, `araclar/ufuk7i.py`)

Kapalı deneme: üretim görevi, bildirim ve radar bu bölümü çağırmaz. Harita bir dil modeline çizdirilmez; bütün alanlar tahmin üyelerinden ve geçmiş kayıtlardan hesaplanır.

**Nasıl hesaplanır.** GEFS'in son dört koşusu (124 üyeye kadar) ile ilk 15 gün için IFS ve AIFS üyeleri birleştirilir. Her üyeden modelin geçmiş tahminlerinde ölçülen kayma çıkarılır; ortalama, o uzaklıkta geçmişte işe yaradığı kadar normale çekilir. Bugünkü atmosferin (500, 50 ve 850 hPa, basınç, jet, vorteks, blokaj, deniz sıcaklığı, kar, AO, NAO, PNA, MJO, ENSO, QBO) ek katkısı ayrıca sınanır ve yalnız sınamayı geçen kısım eklenir. Üyeler yarıya bölünüp yeniden kümelendiğinde aynı gruplar çıkıyorsa senaryo yazılır; her senaryo haritası yalnız kendi üyelerindendir.

**Dönemler.** 1–10. gün günlük, 11–15. gün günlük senaryo, 16–21, 22–28 ve 29–35. gün ortalaması; ayrıca ayın 8, 15 ve 22'sinde başlayan takvim haftaları (ör. 15–21 Ocak) ve gün gün kayan haftalar.

**Geçmiş sınama.** Öğrenme ERA5 1960–2022 ve 343 GEFS geçmiş koşusu (2000–2019) iledir; her kış yalnız kendinden önceki kışlarla sınanır (2007–2020 kışları, 231 koşu). Normale göre hata azalması, ayraçta %90 aralık:

| Dönem | 500 hPa yüksekliği | 850 hPa sıcaklığı | Yer basıncı | Hüküm |
|---|---|---|---|---|
| 11–15. gün | %27,5 (24,5–30,5) | %29,0 (26,5–31,5) | %25,4 (21,9–28,6) | kanıtlı |
| 16–21. gün | %10,5 (7,4–13,6) | %12,2 (10,1–14,4) | %10,5 (6,0–14,9) | kanıtlı, küçük |
| 22–28. gün | %3,2 (0,2–6,1) | %5,2 (2,9–7,6) | %3,9 (0,5–7,1) | zayıf |
| 29–35. gün | %0,5 (−2,5–3,2) | %2,3 (−0,2–4,7) | %1,1 (−2,2–4,0) | gösterilemedi |

- **Endeksler:** Kapı blok ve alan başınadır: GEFS geçmiş tahminlerinde 16–35. gün kazancının %90 aralığı sıfırın üstünde, gerçek zamanlı ECMWF koşularında kazanç eksi değilse açılır. Yalnız NAO, yalnız 850 hPa sıcaklığında geçti: yarım puan (0,1–0,8; yalnız o sabah bilinen günlerle 0,45, bkz. 7K). Gerçek zamanlı koşularda bu katkı doğrulanamadı (ECMWF +0,2; GEFS −0,1; ikisinin aralığı da sıfırı içeriyor). AO, MJO, PNA, ENSO, QBO, vorteks, jet, blokaj, basınç düzenleri, deniz sıcaklığı ve kar ek katkı göstermedi; ağırlıkları sıfırdır.
- **Yağış eğilimi:** 232 koşu, 14 kış, yalnız önceki kışlarla: bağıntı 0,20, 0,09, 0,06 ve 0,04 (11–15, 16–21, 22–28, 29–35. gün). Zayıftır.
- **Senaryo sayısı:** Üyelerin 2000 kez ikiye bölünmesiyle sınanır; eşiğe 0,03'ten yakınsa ekranda "senaryo sayısı kesin değil" yazar.
- **Geçmiş benzerler:** Tek başlarına az bilgi taşır (11–15. günde %1, 29–35. günde %0,3), tahminin üstüne bir şey eklemez. Haritaya karışmaz, ayrı gösterilir.
- **26 Kasım örneği:** 7–11 Aralık düzeni tuttu (500 hPa bağıntısı 0,79). 12 Aralık'tan sonraki dolaşım tutmadı (0,12 ve altı); sıcaklık düzeni 12–17 Aralık'ta kısmen tuttu (0,57).
- Üye payı olasılık değildir; 16. günden sonra payların, düzenlerin olağan sıklığından iyi tahmin verdiği gösterilemedi. Kümeler çoğunlukla kesintisiz bir dağılımın bölümleridir.

**Eksik veriler:** ECMWF 46 günlük üyeleri (S2S arşivi, ücretsiz kayıt), 10 Ocak 2023 sonrası ERA5 günlükleri (ARCO-ERA5), 15. günden sonra 850 hPa rüzgârı (GEFS indirmesine eklenir), geçmiş yağışın kalan sekiz üyesi. Ayrıntı `yz.json` → `eksik`.

```
python -m araclar.arsiv7i era && python -m araclar.arsiv7i endeks      # ERA5 ve endeks arşivi (~27 dk, 0,5 GB)
python -m araclar.arsiv7i_gefs hepsi                                   # GEFS geçmiş tahminleri (~1 sa, 57 GB iner, 1,2 GB kalır)
python -m araclar.sinama7i indirge era && python -m araclar.sinama7i indirge gefsr && python -m araclar.sinama7i durum && python -m araclar.sinama7i ogren
python -m havadrm.sabah35.indir --gun 2026-12-29 --kesim 2026-12-29T05:41Z   # günün bütün girdisi, bkz. 7L
python -m araclar.ufuk7i referans && python -m araclar.ufuk7i 2026-12-29 KLASÖR
python -m araclar.harita7i ec46 2026-12-29 KLASÖR                      # ECMWF 46 günlük haftalık sapma haritaları
```

Canlı girdi araçları `numcodecs` ister; proje bağımlılığı değildir.


## Rejim, fiziksel senaryo ve dönem raporu, 7J (`havadrm/analysis/*7j.py`, `araclar/*7j.py`)

Kapalı deneme: üretim görevi, bildirim ve radar bu bölümü çağırmaz. 7I/B hesabı değişmedi (tablolarda "temel tahmin"); 7J onun yanına ("geliştirilen tahmin") sınanmış ek parçalar, rejim izleme ve sayıya dayalı rapor koyar.

**Karar kuralı önceden yazıldı.** Yöntem 2007–2013 kışlarında seçilip donduruldu, 2014–2020 kışlarında bir kez sınandı. Bir parça bir alan ve dönemde ancak kazancın %90 alt sınırı sıfırın üstündeyse açılır. 7I'nın seçimleri bu kışların hepsini görmüştü; sınama yalnız 7J'nin yeni parçaları için el değmemiştir. Yaklaşık 235 biçim denendi.

Normale göre hata azalması, 2014–2020 kışları, 110 koşu (yaklaşık 50 bağımsız örnek), ayraçta %90 aralık:

| Dönem, alan | Ham GEFS | Düzeltilmiş GEFS | Temel tahmin | Geliştirilen tahmin |
|---|---|---|---|---|
| 17–23. gün, 500 hPa | %5,2 | %5,9 | %8,5 | %10,0 (6,7–13,2) |
| 17–23. gün, 850 hPa | %−1,4 | %5,1 | %9,6 (6,7–12,1) | aynı |
| 22–28. gün, 500 hPa | %−2,8 | %−2,4 | %2,0 | %3,9 (0,4–7,2) |
| 24–30. gün, 500 hPa | %−4,8 | %−4,4 | %0,9 (−1,8–3,7) | aynı |
| 24–30. gün, 850 hPa | %−13,4 | %−5,4 | %2,4 | %3,4 (0,5–6,3) |
| 29–35. gün, 500 hPa | %−8,0 | %−7,6 | %−0,5 | %0,2 (−2,3–2,7) |

- **Geliştirilen tahmin:** 500 hPa'da sınanan 9 dönemin 8'inde, 850 hPa'da 4'ünde açık, yer basıncında kapalı. Kazanç 0,7–2,0 puandır ve 11 üyeyle ölçüldü; her sabahki 93 üyeye göre yeniden hesaplanınca 500 hPa'da hiçbir dönemde kanıtlı değildir, 850 hPa'da yalnız 24–30 ve 26–32. günlerde kanıtlıdır.
- **Düzeltme:** İlk karar koşusunda NAO bir gün fazla yeni okunuyordu ve kısa aralıklar rastgele çekilişe bağlıydı. Aday değiştirilmeden yeniden hesaplandı, 24–30. gün 500 hPa kapandı. İki sayı da `ufuk7j.json` içinde durur.
- **%98 GEFS:** Kaynak payıdır, ham GEFS'in haritadaki payı değildir. IFS ve AIFS 15. günde biter; geriye GEFS ile yalnız 850 hPa'ya giren NAO (%7) kalır; üç alanın ortalaması 0,976'dır. İstanbul'da 850 hPa farkının (+0,9 °C) neredeyse tamamı yanlılık düzeltmesi (+0,87) ile iklim dönemi farkıdır (+0,26); ham GEFS −0,17 °C verir.
- **Rejimler:** 14 düzen ve 50 hPa vorteksi, kuruluştan çözülmeye izlenir. Bilinen 17 olayın 11'i bulundu. 50 hPa'da vorteks bölünmelerinin 17/21'i, yer değiştirmelerinin 8/23'ü yakalanır; GEFS'te 50 hPa olmadığı için vorteks tahmini yoktur. GEFS'in rejime bağlı hatası, genel kayması dışında kanıtlanamadı.
- **Benzerler ve endeksler:** Gelişim yönünü eklemek benzerlere ölçülebilir kazanç getirmedi; tahmine girmezler. Rejime bağlı hiçbir endeks katkısı doğrulanmadı.
- **İlk 72 saat:** Türkiye sonucunu ayıran bir yer ne canlı üyelerde ne geçmiş 165 koşuda bulunabildi; ekran bunu yazar.
- **Bilinen sınır:** Aralık 2026'daki deniz sıcaklığı durumu, öğrenilen 1960–2023 kışlarının hepsinden uçtadır (3,2; en çok 2,4); köprü bu girdiyi artık öğrendiği aralığın kenarına indirir (7K). 850 hPa rüzgârı 15. günden sonra basınç ve sıcaklıktan türetilir.

**Harita.** Açılış görünümü Grönland, Kuzey Atlantik, Avrupa ve Türkiye'yi birlikte gösterir. Tarama düğmeyle kapanır. 500 hPa, 850 hPa ve basınç normalleri her yerde 1991–2020'dir (`harita_iklim.donem`). Geçmiş başarı yalnız haritanın kendi günleri için yazılır.

```
python -m araclar.denetim7j kiyas && python -m araclar.denetim7j sinama && python -m araclar.denetim7j canli
python -m araclar.rejim7j klim && python -m araclar.rejim7j gefsr && python -m araclar.rejim7j canli && python -m araclar.rejim7j hata && python -m araclar.rejim7j ozet
python -m araclar.sinama7j ogren && python -m araclar.sinama7j canli   # donmuş aday; kilitli kışlar yeniden sınanmaz, kod özeti denetlenir
python -m havadrm.analysis.senaryo7j referans && python -m havadrm.analysis.senaryo7j canli KLASÖR 2026-12-29
python -m araclar.ufuk7j 2026-12-29 KLASÖR                             # yj.json ve yj paketleri (~25 sn)
```

## Erken sistem takibi, 7K (`havadrm/analysis/{olay7k,erken7k,yol7k,rapor7k}.py`, `araclar/{denetim7k,olay7k,sinama7k,yol7k,takip7k}.py`)

Kapalı deneme: üretim görevi, bildirim ve radar bu bölümü çağırmaz. Tahmin haritalarını değiştirmez; onların yanında tek tek üyelerin gösterdiği kısa soğukları izler.

**Soru.** Haftalık ortalama 24–72 saatlik soğukları yutuyor mu, üyelere tek tek bakılınca bu soğuklar daha erken yakalanır mı? İlkinin yanıtı evet, ikincisininki şimdilik hayır: yeni yöntem eski haftalık tahmini hiçbir uzaklıkta geçemedi. Bu yüzden bütün adaylar "sessiz izleme" düzeyindedir, hiçbirine güvenilir işaret denmez.

**Veri.** ERA5 1960–2022; GEFS yeniden tahminleri (343 koşu, 11 üye), ECMWF yeniden tahminleri (620 koşu, 10 üye), 50 üyeli ECMWF arşivi (165 koşu); canlıda 22–26 Kasım ve 24–29 Aralık 2026 koşuları. Beş bölge: Batı Avrupa, İtalya, Balkanlar, Türkiye, Kafkasya. Günde tek an (00 UTC) okunur.

**Tanımlar** (tahmin sonuçları görülmeden donduruldu, `.cache/7k/tanim_kilit.json`). Soğuk: bölge ortalaması 850 hPa sıcaklığının o günler için en soğuk %10'da olması; kuvvetli soğuk en soğuk %5. Asıl olay en az 48 saat sürer ya da kuvvetlidir; arası 5 günü geçmeyen olaylar tek sistemdir. Üyenin soğuğu modelin kendi geçmiş dağılımıyla ölçülür. Aday, 5 günlük hedefte asıl olay başlatan üyelerin payıdır ve modelin olağan payıyla kıyaslanır. Pay, koşular arası bağımlılık hesaba katılarak olağan oynamayı aşıyorsa (p < 0,05) aday "ayrışan", aşmıyorsa "zayıf" sayılır. Payı olasılık değildir.

**Haftalık ortalamada kaybolan.** Türkiye'de kış başına 3,4 asıl soğuk sisteminin 1,2'si 7 günlük kayan ortalamada, 1,7'si takvim haftasında görünmez olur (2001–2022, 74 sistem). 48 saatlik 28 olaydan 22'si, 72 saatlik 16 olaydan 5'i kaybolur; 96 saat ve üstünde kaybolan yoktur.

**Kilitli sınama.** Yöntem 2007–2013'te 55 yeni ve 20 eski biçim arasından seçilip donduruldu, 2014–2020'de bir kez sınandı. Türkiye'de yakalanan sistem / boşa çıkan işaret; her yöntem kış başına ortalama dört işaret verir (GEFS 28, ECMWF 24):

| Uzaklık (sistem) | Haftalık en iyi tahmin | Haftası soğuk üye payı | Güzergâh payı | Yalnız olay sayımı | Karma | Seçilen yöntem | Seçilen, rastlantıyla |
|---|---|---|---|---|---|---|---|
| GEFS 11–17. gün (13) | 6 / 15 | 9 / 16 | 4 / 18 | 9 / 17 | 8 / 16 | 7 / 14 | 2,5 |
| GEFS 18–24. gün (14) | 4 / 19 | 4 / 21 | 2 / 23 | 4 / 21 | 6 / 18 | 6 / 17 | 2,8 |
| GEFS 25–31. gün (13) | 3 / 22 | 1 / 25 | 3 / 25 | 0 / 25 | 3 / 23 | 2 / 24 | 3,0 |
| ECMWF 8–10. gün (11) | 6 / 11 | 5 / 13 | 6 / 13 | 9 / 12 | 8 / 12 | 6 / 11 | 2,8 |
| ECMWF 11–17. gün (17) | 6 / 13 | 2 / 15 | 7 / 14 | 6 / 16 | 6 / 15 | 5 / 14 | 3,5 |
| ECMWF 18–24. gün (17) | 3 / 19 | 3 / 21 | 3 / 20 | 3 / 19 | 2 / 21 | 5 / 17 | 3,1 |
| ECMWF 25–31. gün (15) | 3 / 19 | 4 / 16 | 2 / 17 | 3 / 16 | 5 / 17 | 4 / 18 | 3,0 |

- **Karar:** Seçilen yöntemin 18–24. gündeki iki sistemlik üstünlüğü iki arşivde de aynı yöndedir, alt sınırı ise sıfırdır; kuralı geçmez. 8–10. günde yalnız olay sayımı 9 sistem yakaladı (haftalık tahmin 6; fark 3, %90 aralık 0–6). O da geçmedi; geliştirme kışlarında haftalık tahmin daha iyiydi. Gelecek kışlarda ayrıca sınanacak bir sorudur.
- **Erkenlik:** GEFS'te seçilen yöntem haftalık tahmine göre hiçbir sistemi daha erken görmedi, 2 sistemi daha geç gördü. İlk kalıcı işaret ortanca 14 gün önce geldi (rastlantıyla 12), haftalık tahminde 16 gün önce (rastlantıyla 15,5). Yalnız olay sayımında 5 sistem daha erken, 4 sistem daha geç.
- **Haftalık ortalamada kaybolan sistemler:** GEFS'te sayılabilen 5 ayrı sistemden seçilen yöntem 3, haftalık tahmin 2 yakaladı; ECMWF'te 7 sistemden ikisi de 3. Fark göstermeye yetmez.
- **Kapsam:** 2014–2020'de Türkiye'de 21 sistem vardı; GEFS arşivinde bunların ancak 13–14 tanesi sayılabildi, 8–10. günde hiçbiri sayılamadı.
- **Üye sayısı:** 10 üyeden 50 üyeye çıkınca ayırt etme alanı 11–17. günde 0,61'den 0,66'ya, 18–24. günde 0,55'ten 0,57'ye çıkar; 25. günden sonra değişmez (0,51).

**Aday kuralının geçmişi.** Aşağıdaki sayımlar kilitten sonra, bütün kışlarla yapıldı; karar vermez. Ayrışan adaylar, beş bölge, iki arşiv birlikte:

| Kaç gün önce | Tutan / aday | Rastgele günlerde | Fark, puan (%90) |
|---|---|---|---|
| 11–13 | 124 / 305 (%41) | %18 | 23,2 (18,9–27,4) |
| 14–15 | 15 / 50 (%30) | %17 | 12,6 (3,3–24,0) |
| 16–17 | 7 / 38 (%18) | %17 | 1,7 (−5,1–9,8) |
| 18–24 | 73 / 438 (%17) | %18 | −0,9 (−3,6–1,8) |
| 25–31 | 73 / 417 (%18) | %17 | 0,7 (−2,2–3,3) |

- Türkiye'de 14–17 gün önceden 14 adaydan 2'si tuttu; bu rastlantı kadardır. Zayıf adaylar 11–13. günde az, sonrasında hiç ayrılmaz.
- Son yedi kışta (2014–2020) 11–17. günde 115 adaydan 36'sı tuttu (%31'e karşı %15). İki arşiv aynı kışları paylaşır: tutan 146 aday 114 ayrı sistemdir.
- Eşit sayıda haftalık tahmin işaretiyle kıyas (2007–2020, 11–17. gün): 275 işaretten adaylar 98, haftalık tahmin 82 tanesini tutturdu; fark 5,8 puan (0,7–12,3). Fark 2014–2020'den gelir (15,3), 2007–2013'te yoktur (0,9). Türkiye'de yoktur: 52 işaretten 17'ye karşı 19.
- Geçmiş koşuların yaklaşık üçte ikisinde beş bölgenin en az birinde ayrışan aday çıkar.

**Yön.** Soğuğun beş bölgeden hangisine yöneldiği, o günkü dolaşımdan olay günü %64, 3 gün önce %32, 5, 7 ve 10 gün önce %24, %21 ve %22 doğrulukla bulunur (rastlantıyla %20). 5 gün öncesi sınırdadır, 7 ve 10 gün öncesi rastlantıdan ayrılmaz. Türetilmiş rüzgârla güzergâh hiçbir bölgede sınırı geçmedi ve "belirlenemedi" yazılır.

**Canlı günler.** Defter (`.cache/7k/defter.jsonl`) yalnız eklenir; her koşu, o sabah bilinen günlere kadar sayılır. Bir günü görmeyen ya da hedefin yalnız bir bölümünü gören koşu sıfır destek sayılmaz.

- **26 Kasım:** 7 ayrışan adaydan 4'ü tuttu, bunlar 3 ayrı soğuktur (rastlantıyla 1,9); 8 zayıf adaydan 1'i tuttu. Tek örnektir, başarı kanıtı değildir.
- **29 Aralık, 15 Ocak–2 Şubat:** Beş bölgenin hiçbirinde pay olağan oynamayı aşmıyor. Türkiye'de en yüksek pay %15,1 (17 Ocak çevresi, olağanı %10,5). 29 Aralık koşusu bu günleri daha görmüyor.

**7I ve 7J için düzeltmeler**

- **Üye sayısı:** 16–28. günler 93 üyeden, yani üç ardışık GEFS koşusundan, 29–35. günler 62 üyeden kurulur. 93 üyenin ortalaması 16–28. günlerde yaklaşık 52–65 bağımsız üyeninki kadar isabetlidir. Türkiye'ye soğuk ulaşan üye payı ise 18–24 bağımsız üyeninki kadar oynar. Paylar artık bu sayıyla sınanır: 7J'de "olağandan farklı" denen satırlar 29 Aralık'ta 105'te 39'dan 8'e, 27 Aralık'ta 175'te 94'ten 37'ye, 26 Kasım'da 175'te 99'dan 59'a indi; düzenlerde 8, 3 ve 2 satırdan 0, 1 ve 1 kaldı. Bu sınır koşular arası bağıntıdan kestirilmiştir, 93 üyeli bir geçmiş arşivle denenemedi.
- **50 üye:** Üye 11'den 50'ye çıkınca geliştirilen tahminin temel tahmine üstünlüğü 500 hPa'da 0,17 puandan −0,03'e iner, yani kaybolur; 850 hPa'da 0,54'ten 0,34'e iner.
- **NAO, kar ve deniz sıcaklığının günü:** 7I sınamalarının bir bölümü o sabah henüz yayımlanmamış değerleri kullanmıştı. Yalnız bilinen günlerle yeniden hesaplandı: NAO'nun 850 hPa katkısı 0,49'dan 0,45 puana indi (0,10–0,77), en büyük değişim 0,17 puan. Hiçbir karar değişmedi; üç satır kanıtlı olmaktan çıktı, biri NAO'nun 29–35. gün 850 hPa katkısıdır. 7I'nın öğrenilen dosyaları değiştirilmedi.
- **Deniz sıcaklığı sınırı:** Köprü, öğrendiği aralığın dışına çıkan girdiyi aralığın kenarına indirir. 29 Aralık'ta denizin payı 0,80 ile çarpılır; 500 hPa haritasındaki ortalama etkisi 0,9 metreyi geçmez. 2007–2020 koşularında deniz hiç aralık dışına çıkmadı: bunun tahmini iyileştirdiği kanıtlanmadı.

**Sınırlar.** Dilim başına 11–17 sistemle küçük bir üstünlük görülemez. 2014–2020 kışları başka bir soru için önceden görülmüştü. Canlıdaki 93 üyeli sayım ve ardışık günlerin koşuları geçmişte aynen denenemedi; GEFS arşivi haftada bir koşudur. Olağan oynamanın büyüklüğü bütün kışlardan ölçüldü. Canlı AIFS ve IFS olay payları geçmişte sınanmadı. Yağış ve soğuk birlikte kar demek değildir.

```
python -m araclar.denetim7k bagimlilik && python -m araclar.denetim7k canli_uye && python -m araclar.denetim7k uye && python -m araclar.denetim7k nao && python -m araclar.denetim7k deniz && python -m araclar.denetim7k ozet
python -m araclar.sinama7j duzelt7k && python -m araclar.sinama7j ogren   # NAO günü ve deniz sınırı; donmuş aday
for k in cikar canli_seri era kilit model canli gercek denetle; do python -m araclar.olay7k $k; done                        # ~15 dk
for k in mevcut gelistir kilitle kilitli ek kirilim canli yaz; do python -m araclar.sinama7k $k; done                      # "kilitli" ikinci kez koşmaz
for k in kilit cikar ruzgar ogren; do python -m araclar.yol7k $k; done && python -m araclar.yol7k canli 2026-12-29 && python -m araclar.yol7k ozetle
python -m araclar.ufuk7j 2026-12-29 KLASÖR && python -m araclar.takip7k 2026-12-29 KLASÖR                                # yj.json, ardından ye.json ve ye paketleri
python -m araclar.onizleme7i KLASÖR ÇIKTI
```

**Her sabah.** Günün 7J çıktısından sonra tek komut çalışır (`havadrm/sabah35/takip.py`):

```
python -m havadrm.sabah35.takip --gun GÜN --klasor KLASÖR [--onceki y7k.json]      # ye.json, ye paketleri ve yarına taşınan durum
```

Yalnız o günün koşuları okunur; başka günün klasöründeki dosya seçilmez. Dünkü durum verilmezse adaylar "ilk görülme bugün" diye başlar; `--onceki tohum` 24–29 Aralık 2026 kayıtlarından sürdürür. Sabah akışı dünkü durumu kendisi verir, ilk sabah tohumu kullanır. Aynı sabah ikinci çalıştırma deftere ikinci kayıt eklemez. Ekim–Nisan dışında ve o kışın normalleri tohumda yoksa (şimdi yalnız 2026–27 kışı var) hesap yapılmaz, nedeni yazılır, öteki bölümler etkilenmez.

Takip sessizdir: aday ne kadar güçlü görünürse görünsün bildirim, uyarı ya da olasılık üretmez, ana raporun hiçbir kararı onu okumaz.

Dosyalar: `havadrm/analysis/{denetim7k,olay7k,erken7k,yol7k}.json`, `havadrm/data/{olay7k,erken7k}.npz`; ekran `uygulama/erken7k.js`, `erken7k.css`, `hm_7k.js`; sınamalar `tests/test_{denetim7k,olay7k,erken7k,yol7k,rapor7k}.py`, `tests/erken7k_ekran.cjs`.

## Sabah akışı, 7L (`havadrm/sabah35/`)

7G, 7I, 7J, 7K ve harita araçları tek akışta çalışır: üye verileri bir kez iner, hesap adımları aynı koşu kaydını okur (`.cache/7l/gun/<GÜN>.json`), sonuçlar uygulamanın veritabanına sığacak belgelere ayrılır. Hesap yöntemi, eşikler ve donmuş tanımlar 7G–7K'deki gibidir. Akış veritabanına kendisi yazmaz, yalnız yazma planını çıkarır; bildirim, radar ve ana rapor bu klasörü çağırmaz.

İki komut ayrıdır. Birincisi bugünkü 35 günlük raporu üretir ve indirdiği dünya alanlarını bırakır; ikincisi çökse de birincinin belgeleri yazılmıştır.

```
python -m havadrm gunluk35-yayin --gecmis GEÇMİŞ --depo DÖKÜM --cikti GİRDİ --dunya DÜNYA [--ana-kup ANA_CACHE]
python -m havadrm sabah35 --depo DÖKÜM --girdi GİRDİ --dunya DÜNYA --cikti ÇIKTI [--kesim 2026-12-30T05:41Z] [--sure 780]
```

İkinci komut arka planda çalıştırılmalıdır. `--sure` komutun en çok süresidir (saniye); görev sistemi komutu 20 dakikada kestiği için varsayılan 780'dir ve süre dolunca eldeki adımlarla biter. Komut dışarıdan öldürülürse açtığı süreçler de kapanır.

`--dunya` rapora dokunmaz: açık ve kapalı çalıştırmada `gunluk35/` belgeleri bayt bayt aynıdır (`tests/test_gunluk35_yayin.py`). `--ana-kup` ana raporun aynı sabah kurduğu ECMWF küpünü kullanır (`<ana klasör>/.cache`). Çeviri yalnız 00.00–08.20 UTC arasında (İstanbul 03.00–11.20) olur, küpün planı ancak o saatlerde tutar; 05.41 UTC'de yılın 365 günü tutuyor. Tutmazsa eskisi gibi indirilir.

Özetteki "ana raporun kar sözü" GİRDİ klasöründeki `snow.json`dan okunur; bu dosyayı birinci komut kendi koşularıyla yazar. Uygulamadaki ana raporla aynı söz isteniyorsa ikinci komuttan önce ana raporun `snow.json` dosyası GİRDİ klasörüne kopyalanır; kod değişmez.

| Sıra | Adım | Ne yapar | Tek başına |
|---|---|---|---|
| 1 | Tohum | Geçmişten öğrenilen küçültülmüş dosyaları `.cache` altına açar | `python -m havadrm.sabah35.tohum ac` |
| 2 | İndirme | Koşuları seçer, bütün girdiyi bir kez indirir | `python -m havadrm.sabah35.indir --gun G --kesim K --dunya DÜNYA` |
| 3a | 7G | Sistemler ve 14. güne kadar sınanmış olasılıklar | `havadrm/motor7g_sabah.py` |
| 3b | Model haritaları | Haritalar, ardından 1991–2020 normalleri | `python -m araclar.harita7i`, `python -m araclar.harita_iklim donem KLASÖR` |
| 3c | 15. günden sonrası | 7I → rejim → 7J, ardından 7K | `python -m havadrm.sabah35.uzak`, `python -m havadrm.sabah35.takip` |
| 4 | Sistem haritaları | 7G'nin bulduğu sistemin senaryoları | `python -m araclar.harita_senaryo` |
| 5 | Paket | Haritaları belgelere böler | `python -m havadrm.sabah35.paket KLASÖR ÇIKTI --surum S` |
| 6 | Özet ve arşiv | Günün özeti, dünden fark, değişmez gün kaydı | `havadrm/sabah35/{ozet,arsiv}.py` |
| 7 | Yazma planı | Hangi belge hangi çağrıda yazılacak; `isaret` son çağrıdadır | `havadrm/sabah35/akis.py` |

3a, 3b ve 4 bir kolda, 3c öbür kolda aynı anda yürür. Sonuç `ÇIKTI/sonuc.json`, yapılacak yazmalar `ÇIKTI/cagri/01.json`, `02.json` … dosyalarındadır: sırayla, teker teker yapılır; biri reddedilirse sonrakiler yapılmaz. `sonuc.cagri.asil` sabah kaydını tamamlayan çağrının sırasıdır; ondan sonrakiler (gün arşivi, eski haritaların silinmesi) düşerse sabahın sonucu geçerlidir. Liste boşsa veritabanı olduğu gibi kalır. Aynı kesimle ikinci çalıştırma "bu sabah zaten tamam" der ve yazma çıkarmaz; birinciden daha az adımı bitiren ikinci çalıştırma da hiçbir şey yazmaz.

**Belgeler.** Hepsi `gunluk35/` altındadır. `harita/<sürüm>/NN` her sabah yeni adla yazılır; `isaret` en son değişir, yazma yarıda kalırsa uygulama önceki sabahı göstermeyi sürdürür. `plan` hangi harita takımının veritabanında durduğunu söyler, onları değiştiren her çağrıda birlikte yazılır; en çok iki takım durur, eskisi sonraki sabah silinir. `analiz` günün özeti ve dünden farkıdır, `motor` 7G'nin ekranıdır. `motor_hafiza` ve `durum` (7J, rejim ve 7K özetleri) ertesi sabaha taşınır. `arsiv/gun/<GÜN>` bir kez, kendi çağrısında yazılır; `arsiv` son günün adını ve özetini tutar.

**Bozuk kayıt.** `motor_hafiza` okunamıyorsa `durum` içindeki yedek kullanılır, bozuk olanın kopyası `motor_hafiza_bozuk`a konur. `plan` okunamıyorsa yeni takım yine yazılır, sahipsiz kalan haritalar en son çağrıda silinir. Erken takibin önceki kaydı okunamıyorsa takip yeniden başlar ve bu, eksikler bölümünde yazılır.

**Koşu seçimi.** Kesim anına kadar yayımlanmış veri kullanılır. 08.41'de GEFS'in o günkü 00Z koşusu daha tamamlanmamıştır; 35 güne uzanan son koşu bu yüzden dünküdür. Eksik koşu doldurulmaz, eski koşu yeni diye gösterilmez. Son günün ölçümü gelmediyse blokaj, siklon ve öteki düzenler için "sürüyor" ya da "bitti" denmez; bilinmediği yazılır.

**İndirme.** 30 Aralık 2026, tek makine. "Önce" sütunu araçların ayrı ayrı indirdiğidir; `gunluk35-yayin`in kendi indirmesi iki sütunda da yoktur.

| | Önce | Şimdi |
|---|---|---|
| 7G | 1,8 GB | ortak indirmeden |
| 7I, 7J, 7K | 3,1 GB | 5,1 GB (ortak indirme, 7G ile birlikte), 155 sn |
| Model haritaları | 2,1 GB | 0,9 GB (kendi indirir), 86 sn |
| Sistem haritaları | 0,6 GB | 0, 14 sn |
| Toplam | 7,6 GB, 68.700 istek | 5,9 GB, 60.800 istek |

Tablo yalnız ikinci komutundur. 7L sabahın toplam indirmesini azaltmaz: birinci komutun 15–16 GB'ına günde 4,6–6,1 GB ekler. Ana rapor, birinci ve ikinci komutun toplamı 30 Aralık 05.41 UTC için (üçü ayrı ayrı ölçüldü; veritabanı yazmaları, bildirim ve radar dışında):

| | `--ana-kup` yok | `--ana-kup` var |
|---|---|---|
| Ana rapor | 14,3 GB, 258 sn | 14,3 GB, 258 sn |
| `gunluk35-yayin` | 15,4 GB, 255 sn | 7,1 GB, 159 sn |
| `sabah35 --dunya` | 4,9 GB, 271 sn | 5,6 GB, 252 sn |
| Toplam | 34,6 GB, 784 sn | 27,0 GB, 669 sn |

`--ana-kup` 50 üyeyle uçtan uca iki kez denendi (30 Aralık 05.41 ve 12Z koşusu): ECMWF küpünün 59 dizisi ve GEFS dizileri aynı çıktı, çeviri 1,9 saniye sürdü. GEFS küpünün tamamı çevrilemez, çünkü ana rapor yakın günleri başka koşudan okur; ortak bölümü aynı yolla çevrilirse yaklaşık 3,6 GB daha azalır, bu yapılmadı.

İnen verinin bir bölümü zaman sınırlıdır: seçim 60 saniyeyi geçmez, kesintide sınır dolana kadar yeniden denenir, 75 saniye susan sunucu geçici olarak bırakılır. İndirme yarıda kalırsa o ana kadar inen bloklar kullanılır, kalanı eksiktir.

**Süre, bellek, depolama.** Boş önbellekle uçtan uca, ölçüm dışarıdan (ağ sayacı, süreç belleği):

| Komut | Süre | İnen | Bellek | Disk |
|---|---|---|---|---|
| `gunluk35-yayin`, 31 Aralık, 1. deneme | 278 sn | 16,1 GB | 2,6 GB | 0,6 GB |
| `gunluk35-yayin`, 31 Aralık, 2. deneme | 210 sn | 12,1 GB | 2,7 GB | 0,3 GB |
| `gunluk35-yayin`, 31 Aralık 05.43 UTC, gerçek sabah saati | 287 sn | 15,4 GB | 2,7 GB | 0,5 GB |
| `sabah35`, 30 Aralık 05.41 UTC, `--dunya` yok, 1. deneme | 322 sn | 6,1 GB | 3,4 GB | 2,6 GB |
| aynısı, son kodla | 254 sn | 6,1 GB | 3,4 GB | 2,6 GB |
| `sabah35`, 31 Aralık, `--dunya` var, 1. deneme | 210 sn | 4,6 GB | 3,4 GB | 2,2 GB |
| `sabah35`, 31 Aralık 01.02 UTC, önceki sabahın kaydıyla, son kodla | 231 sn | 4,6 GB | 3,2 GB | 2,2 GB |
| `sabah35 --dunya`, 31 Aralık 05.53 UTC, gerçek sabah saati, eksik kaynak yok | 342 sn | 4,9 GB | 3,6 GB | 2,3 GB |

30 Aralık'ın en uzun adımları: indirme 155 sn, 7I ve 7J 113 sn, model haritaları 86 sn, 7G 28 sn, 7K 28 sn, paket 21 sn (ilk deneme; son kodla sırasıyla 129, 76, 68, 19, 25, 20 sn). Fark ağın hızındandır. İndirme en çok 10 dakika sürer.

| Sınır | Değer |
|---|---|
| Harita belgeleri | günde en çok 60 belge, 12 MB (30 Aralık: 60 belge, 11,8 MB; 17–19 çağrı) |
| Belge | 224.000 bayt |
| Yazma çağrısı | 50 belge, 900.000 bayt |
| Gün arşivi | 60.000 bayt |
| Veritabanının tümü | 100 MB; yeni belgelere ayrılan pay 35 MB |

İki harita takımı ve gün arşivi veritabanını yaklaşık 6 MB'tan 30 MB'a çıkarır; radar arşivine kalan yer 54 MB'tan 30 MB'a iner. Denemede iki sabah birlikte 23,7 MB, gün arşivi 33 ve 46 KB tuttu. 35 MB aşılırsa `sonuc.json`daki `not` bunu söyler.

Bütçe aşılırsa önce ayrıntı katmanları düşer; düşen katman uygulamada "bu sabah yok" ve nedeniyle görünür.

**Hata olursa.** Her adım ayrı süreçtir ve kendi süresi vardır. Hata yalnız o adımın çıktısını ve ona bağlı olanı düşürür; nedeni raporun eksikler bölümünde yazar. İndirme başarısızsa ilgili kaynağın yerine başka koşu konmaz. 7J kurulamazsa temel tahminin haritaları kalır, 7G kurulamazsa sistem haritaları çıkmaz. Süre dolarsa eldeki adımlarla, gerekirse haritasız çıktı verilir.

**Boş makine ve tohum.** Sabah görevi her gün `.cache`siz bir kopyada başlar. Gereken bütün geçmiş `havadrm/data/sabah35/` içindedir (29 dosya, 33,2 MB): `7j_*` 7I ve 7J, `7k_*` 7K içindir. Tohum, tam araştırma dosyalarından türetilir ve yalnız onların bulunduğu makinede yenilenir:

```
python -m araclar.canli_tohum7j && python -m araclar.canli_tohum7k ilk
python -m havadrm.sabah35.tohum yap [AD PARÇASI]
```

30 Aralık'ta yalnız tohumla kurulan harita normalleri, tam dosyalarla kurulanla bayt bayt aynıdır.

**Doğrulama arşivi.** Her sabah 7G, 7J ve 7K'nin söylediği sayılar, ana raporun haftalık kar olasılığı ve o günün kendi çözümlemesi `arsiv/gun/<GÜN>` belgesine konur. Sabah raporundan (7A) yalnız kesim saati, tam olup olmadığı ve baş cümleleri saklanır; onun tahminleri buradan doğrulanamaz. Her belge öncekinin özetini taşır; sonradan değiştirilen gün zincirde görünür. Önceki gün okunamıyorsa zincir yeniden başlar ve nedeni kayda yazılır. Tahminler ileride yalnız bu belgelerden, ağsız doğrulanır:

```
python -m havadrm.sabah35.dogrula35 DÖKÜM [--bugun GÜN]
```

Bir günün tahmini yalnız sonraki günlerle eşleşir. Örtüşmeyen dönem sayısı 30'a ulaşmadan sonuç "henüz yetersiz örnek" diye yazılır.

**Mevsim.** 15. günden sonrası yaklaşık 10 Ekim–22 Mart sabahlarında hesaplanır; geçmiş sınama kış içindir. 7K Ekim–Nisan'da ve yalnız normalleri tohumda bulunan kışta çalışır, 2027–28 kışından önce tohum yenilenmelidir. Dışarıda kalan bölüm boş ve nedeniyle görünür, akış hata vermez.

**Süren çift hesap.** Kar olasılığı ana raporda ve birinci komutta iki kez hesaplanır; iki sistem takibi (7F, 7G) ve eski haftalık haritalar birlikte sürer; model haritaları 0,8–0,9 GB'ı kendisi indirir. `gunluk35-yayin --motor7g` yolu bu akışın yerini aldığı eski köprüdür, yayından sonra kaldırılmalıdır.

**Kaldırılanlar.** `dallar35`, `senaryo35`, `uzak35`, `izlem35`, araçları, `ornekleme35` ve `onizleme35` silindi (29 dosya, yaklaşık 4.900 satır). Önizleme aracı `araclar/onizleme7l.py`dir.

**Görünen ad.** Bir dönem senaryosunun adı Türkiye'ye "soğuk" derken o üyelerde soğuğun ulaşma payı modelin olağanını en az 3 puan aşmıyorsa raporda ve haritada "Türkiye normalden biraz serin" yazılır (`rapor7j.gorunen_ad`). Adı kuran donmuş kural, paylar ve gruplar değişmez.

**Sınırlar.** Harita renklerindeki normal ile rapor metnindeki normal aynı dönemdir (1991–2020) ama aynı eğri değildir: harita dokuz, metin iki dalgalı yıllık eğri kullanır. 30 Aralık haritalarında fark karesel ortalamayla 9 metre (500 hPa) ve 0,3 °C (850 hPa); İstanbul çevresinde 6–12 metre ve 0,4 °C.

## AIFS: Avrupa'nın yapay zekâ topluluğu

`ecmwf_aifs025_ensemble` (51 üye, 15 gün, Open-Meteo) 3–14. günlerde Avrupa'nın yarım payını IFS ile eşit paylaşır (`snow.agirlik`). Alınamazsa eski düzen sürer.
Karar `araclar/aifs_sinav.py` ile verildi: Aralık 2025–Şubat 2026, gün aşırı 41 koşu, model başına 12 üye, 9 nokta. Hata ölçüsü adil CRPS'tir (küçük iyi);
aralıklar 10 günlük blokların yeniden örneklenmesiyle %90:

| Vade | 1500 m sıcaklığı IFS / AIFS / ikisi | İstanbul yağışı IFS / AIFS / ikisi | Yağışta AIFS − IFS |
|---|---|---|---|
| 3. gün | 0,52 / 0,54 / 0,50 | 1,17 / 1,15 / 1,15 | −0,21 … +0,16 |
| 5. gün | 0,93 / 0,87 / 0,87 | 1,73 / 1,33 / 1,50 | −0,65 … −0,16 |
| 7. gün | 1,54 / 1,61 / 1,54 | 2,39 / 2,04 / 2,19 | −0,60 … −0,05 |
| 10. gün | 2,44 / 2,48 / 2,43 | 1,49 / 1,63 / 1,54 | −0,12 … +0,39 |
| 14. gün | 2,83 / 2,73 / 2,77 | 1,77 / 1,81 / 1,80 | −0,20 … +0,29 |

İkisinin karışımı hiçbir vadede güvenilir biçimde kötüleşmedi. Sınırlar: tek kış, İstanbul'da yalnız 10 soğuk ve yağışlı gün-tahmin çifti; kar isabeti ayrıca
kanıtlanmış değildir. 1500 m gerçeği IFS çözümlemesidir. Her modelin günlük kar payı `history` → `mod` içinde saklanır; kış sonunda gerçek karla yeniden ölçülür.

## Soğuğun yolu (`forecast/snow` → `yollar`)

`analysis/yollar.py` önümüzdeki 14 günde IFS, AIFS ve GEFS üyelerini tek tek beş gruba ayırır: Kırım üzerinden, Balkanlar üzerinden, başka yoldan İstanbul'a inen;
yola çıkıp İstanbul'a inmeyen; kapının hiç açılmadığı. İstanbul'a iniş ilk 48 saatteyse ve öncesinde kapı görülmediyse "yolu ölçülemiyor" denir. Kapı geçişi `tasinim.py` ile aynıdır. Modeller eşit ağırlıklıdır. Olasılığa ayrıca eklenmez.

**Sessize alma:** Takip sayfasındaki düğme dönemi `history/sessiz` belgesine yazar; sabah raporu en az 4 günü o döneme düşen haftanın uzaktan hareket haberini vermez.
Dönem sistemin kimliğiyle saklanır: sistem kayarsa sessizlik de onunla gider. Düğmenin gösterdiği durum aynı kuralla bulunur (`app.js: susar`, `uyari.sessizde`).
Yakın kar haberleri (`karne.alert`) etkilenmez.

**Eklenmeyenler ve nedeni**
- *MJO'dan kar yüzdesi:* (MJO'nun önden uyarısı eklendi, aşağıya bak.) Yayımlanan MJO tahmini yalnız resimdir. 36 kışta (4334 gün) fazı **gözlemden, kusursuz bilerek** yapılan kar tahmini bile 5–30 günlük yedi gecikmenin
  altısında takvimden kötüydü (beceri −0,0036 … +0,0014).
- *Copernicus deniz haritası:* hesap ister. Yerine kuzeydoğu rüzgarının geçtiği hattın dört noktası okunur (`SEA_YOL`). Üç kışta hat ortalaması İstanbul açığından
  yalnız −0,2 … +0,3° farklıydı; bu yüzden hesaba girmez, Takip sayfasında fark varsa yazılır.
- *S2S arşivi:* haftalar sonra açılır, günlük tahminde kullanılamaz.

## MJO'nun önden uyarısı (`forecast/snow` → `mjo`)

`analysis/mjo_uyari.py`, bir haftanın ortasından 14 ve 21 gün önceki **gözlenmiş** MJO'ya bakar; faz 1–4 fren, faz 5–8 destek, genlik < 1 yönsüz sayılır.
Ölçüm `araclar/mjo_olcum.py`: 1990–2025, aralık–şubat haftaları, NCEP yeniden analizi. Rastlantı aralığı, aynı günlere başka yılların MJO'su konularak bulundu (%90):

| O hafta | Normali | MJO fren (faz 1–4) | iki yarı | MJO destek (faz 5–8) | iki yarı |
|---|---|---|---|---|---|
| Türkiye üzerinde oluk | %13 | **0,51 kat** [0,79–1,21] | 0,45 / 0,59 | 1,26 kat [0,72–1,27] | 1,44 / 1,14 |
| Balkanlar'da soğuk | %14 | **0,67 kat** [0,73–1,25] | 0,67 / 0,67 | 1,09 kat [0,75–1,28] | 1,25 / 0,98 |
| Hareketli hafta (puan ≥ 4) | %23 | 0,81 kat [0,85–1,17] | 0,64 / 1,00 | 1,07 kat [0,85–1,15] | 1,23 / 0,95 |
| İstanbul'da kar | %26 | 0,91 kat [0,85–1,12] | 0,95 / 0,85 | 1,06 kat [0,86–1,15] | 1,29 / 0,90 |

- Güvenilir olan fren tarafıdır; destek rastlantı aralığının içindedir ve küçüktür. Kar için kanıt yoktur.
- `araclar/mjo_ek_bilgi.py`: 257 GEFS tahmininde MJO, modelin kendi oluk tahminine 8–14. günde (+0,08; %90 aralığı +0,02…+0,13) ve 15–21. günde (+0,11; +0,02…+0,19) ek bilgi kattı.
- Kış dışarıda bırakılan sınavda günlük oluk becerisi çok küçüktür (14. gün +0,006); bu yüzden puana ve yüzdeye katılmaz, ayrı bir ses olarak gösterilir.
- Fazları 1–4 ve 5–8 diye ikiye ayırmak sonuçlara bakıldıktan sonra seçildi; aralıklar bu seçimi içermez.

**METAR yedeği:** IEM arşivi alınamazsa aynı raporlar `aviationweather.gov`'dan okunur (yaklaşık son 8 gün; üç havalimanının 601 ortak saatinde ikisi birebir aynıydı). İki kaynak birlikte sayılmaz.
Ana kaynak önce üç kez denenir. Yedeğe düşülürse günlük karnenin eski günleri `history` → `hava` kaydından tamamlanır, saatlik karne o rapor için kısa kalır ve uygulama bunu yazar.

## Gözüm bu haftada (`forecast/snow` → `gozum`)

`havadrm/analysis/gozum.py` Tahmin sayfasının başında tek bir uzak haftayı nedenleri, eksikleri, bakılacak tarihleri ve gidişiyle anlatır. Hareket puanı "hareketli" olan
ve en az iki model ailesinin desteklediği hafta *kritik*, tek modelde kalan ya da "kıpırdanma" olan *kıpırdanma*, Avrupa modelinin normalin 1,2 katı üstünde gördüğü *erken işaret* sayılır. Hiçbiri yoksa "Şu an kritik hafta yok" yazar ve
yalnız en yatkın haftayı gösterir.

## Karar ve senaryo (`forecast/snow` → `karar`)

`analysis/senaryo.py` ortalama yerine üyelere bakar ve bir tarihe oynar: ilk 15 günde en çok üyenin kar gösterdiği 3 gün, sonrasında 5 gün.
Yakında kar yoksa başlık bunu söyler; uzak dönem için tarih ve yüzde değil, haftaların hareketi yazılır (aşağıda).
Kar gelen üyelerden soğuğun şiddeti, yolu, kar miktarı, o günlerin haritası ve varsa öncü işaret çıkarılır; öteki üyeler karşı senaryodur.
Her iddianın yanında aynı yöntemin 1999–2020 kışlarındaki isabeti yazar (`araclar/iddia_olcum.py`): üyelerin %60'ı buluşunca 1–5 gün önceden ≈ 8/10,
6–9 gün önceden ≈ 8/10 (GEFS ve GEM'in yeniden tahminleri; kar: yer sıcaklığı ≤ 2° ve yağış ≥ 1 mm, yani uygulamanın kar hesabının sadesi); 10. günden sonra ≈ 4/10. 16. günden sonrası takvimden iyi değil: uzak tarih "hedef" diye sunulmaz. ECMWF bu sınamada yoktur. İddialar `history`de saklanır, Karne'de sonuçlanır.

## Kendi saatlik modelimiz (`havadrm/analysis/kendi.py`)

Hiçbir hazır tahmin (hava kodu, kar tahmini, olasılık) okunmaz. ECMWF, ICON-EU, GFS ve ARPEGE'nin ham alanları (sıcaklık, nem, yağış akısı, 850 hPa
sıcaklık ve rüzgarı, deniz suyu sıcaklığı) alınır; bunların İstanbul'da yağışa, yağmur/sulu kar/kara ve şiddete nasıl döndüğü havalimanı
gözlemlerinden öğrenilir (lojistik regresyon, katsayılar `havadrm/data/kendi_model.json`). Karadeniz bandı ayrı bir özelliktir.

Sınav: her kış, o kış eğitimde yokken tahmin edildi.

| Sınav | Yeni model | Önceki kural |
|---|---|---|
| Gerçek model tahminleri, 3 kış ve 2026/27'nin 23 Aralık'a kadarı: yağış becerisi | 0,57 | 0,48 |
| Aynısı, kar becerisi | 0,52 | 0,39 |
| 2005–2022 (ERA5 atmosferi), 18 kış: kar becerisi | 0,60 | 0,38 |
| 5° altında yağarken yağmur/kar ayrımı | %91 | %80 |

Eşikler de sınanan kış görülmeden seçildi. Kar dediği 500 saatin 372'sinde kar ya da sulu kar yağdı; kar yağan 533 saatin 331'ini yakaladı. Sınırlar: kar şiddetinin saati zayıf tutar
(aşağıda); ilçe farkları gözlemle doğrulanmamıştır.

Kaç gün önceden (`araclar/onceki_indir.py`, `araclar/onceki_olcum.py`; 2024 başından beri 29 026 ortak saat, 6 140'ı yağışlı, 517'si karlı; sınanan kış eğitimde yok):

| | En yeni tahmin | 1 gün önce | 2 gün önce |
|---|---|---|---|
| Yağış becerisi | 0,57 | 0,50 → 0,51 | 0,45 → 0,46 |
| Kar becerisi | 0,53 | 0,47 | 0,44 |
| "Yağış" deyince tuttu | %77 | %75 | %72 |
| "Kar" deyince kar ya da sulu kar yağdı | %74 | %67 | %68 |
| Yağan kar saatinin yakalananı | %64 | %59 | %55 |

Oklar vade düzeltmesidir (`kendi.vadele`): bir iki gün önceden %18 denen saatlerin %32'si yağışlı çıkıyordu. Kazancı küçük ama ölçülebilir (%90 aralığı 1 gün için
+0,003…+0,010, 2 gün için +0,007…+0,017). Kar türüne ayrıca düzeltme ayırt edilebilir kazanç vermedi, eklenmedi. "Tuttu" satırları düzeltmeyle birliktedir. Sınırlar: karlı gün yalnız 25;
850 hPa alanlarının eski tahminleri arşivde olmadığı için taze alana varsayılan bir hata eklendi (1° ve 2 m/s, 1,5° ve 3 m/s).
Kar kalınlığında vade farkı ölçülemedi: iki ucu bildirilmiş yalnız 18 istasyon günü (10 farklı gün) var. Bunlarda hata 2,1–2,2 cm, hep 0 demenin hatası 2,3 cm;
5 cm ve üstü 3 artışın hiçbiri söylenemedi. Yani 2024'ten beri kalınlık tahmini hiçbir vadede kanıtlanmış değildir ve miktarı düşük söylemeye yatkındır.

Şiddet (`araclar/siddet_olcum.py`): katsayılar ve eşikler sınanan kış görülmeden. "Kar yağışı ve üstü" 116 saat söylendi, 69 saat oldu; tam saatinde %17, ±3 saat içinde %72 tuttu
(rastgele %48). "Şiddetli yağmur" 45 saat söylendi, 44 saat oldu (tam saatinde %16, ±3 saatte %51). Kar beklenen günde en az bir saatin orta ya da yoğun geçmesi daha iyi bilinir:
18 kışta (ERA5, 328 istasyon günü, 72 fırtına) beceri 0,41 (%90 aralığı 0,31–0,50). Gerçek tahminlerde yalnız 50 istasyon günü ve **7 fırtına** var: beceri 0,13 (−0,12…+0,23), yani
orada kanıtlanmadı. "Yoğun kar" doğrulanamadı: 3 olay var ve söylenen 16 saatin hiçbiri tutmadı. Çevre noktaları, 700 hPa nemi, kararsızlık gibi ek alanlar kazanç vermedi.

Yerde tutan kar (`hourly.tutma`): 1 mm kar suyu 0°'de 1,1; 1°'de 0,6; 2°'de 0,1 cm kalınlık bırakır. Atatürk, Sabiha Gökçen, Sarıyer ve
Kartal'da 24 saatlik **net örtü artışıyla** sınandı (`araclar/kalinlik_olcum.py`, 339 gün; iki uçtaki kalınlığı da bildirilmiş günler, sınanan kış hiçbir aşamada görülmeden):

| | Yeni | Önceki oran |
|---|---|---|
| Ortalama hata | 1,53 cm | 1,83 cm |
| "5 cm ve üstü" deyince tuttu | %69 | %42 |
| 5 cm ve üstü olduğunda (27 gün) önceden demişti | %33 | %37 |

Kazanç 0,30 cm ama %90 aralığı sıfırı içerir (−0,07…+0,47); 13 kışın 6'sında daha iyi. İlçe satırındaki aralık (0,4×−2 … 1,2×+3), ölçülen değeri günlerin
%83'ünde içerdi. Sınırlar: kar beklenen 250 gün, kalınlığın bir ucu bildirilmediği için dışarıda kaldı; atmosferin çoğu ERA5'tir, yani tahmin hatası içermez;
büyük karların üçte ikisi önceden söylenemedi; aralık bir günden uzun toplamlarda ve ara erimede sınanmadı.

Denendi, eklenmedi: Karadeniz bandının yerini düzeltmek. Bant saatlerinde model kıyıya fazla (%51 dedi, %46 oldu), güneye az (%36 dedi, %43 oldu)
yağış veriyor; ama düzeltme doğru yeri seçme oranını havalimanlarında %67,9'dan yalnız %68,1'e çıkardı (%90 aralığı −1,3…+1,8 puan). Yüksek
çözünürlüklü modellere ek ağırlık vermek de ayırt edilebilir bir kazanç getirmedi (%68,7 → %69,5).

Yeniden eğitim: `araclar/model_indir.py`, `araclar/era5_indir.py`, sonra `araclar/model_egitim.py`.

ECMWF'nin kar isabeti (`araclar/ecmwf_kar_olcum.py`, 2016–2024 kışları, havalimanı gözlemine göre beceri): 1. gün 0,62; 5. gün 0,58; 7. gün 0,33;
9. gün 0,34; 12. gün 0,13; 14. gün 0,03. GEFS ile aynı 67 başlangıçta karşılaştırma ağırlığı değiştirmeye yetecek fark göstermedi.

## Kar haritası (`forecast/karharita`, `kar_guncel`)

Yağan, gelen ya da yerde duran kar varsa (ilin yüzölçümünün en az %1'inde) uygulamanın ilk sekmesinde açılır; kar yokken yalnız bir satır ve Şubat 2025
fırtınasının örneği durur. Üç katman vardır: yerdeki kar, yağan kar (hepsi tutsa) ve tutma (bu yağışın yerde kalan payı).

- **Hesap** (`havadrm/analysis/kar_harita.py`): modellerin ham alanları 31 noktadan 2 km'lik 1607 hücreye taşınır, sıcaklık hücrenin yüksekliğine göre
  düzeltilir, yağış türü ve kar suyu saatlik tahminin modeliyle hücre hücre yeniden hesaplanır. Yağış miktarı yükseklikle artırılmaz.
- **Eksik veri** sıfır kar sayılmaz: verisi olmayan noktanın payı en yakın noktalara geçer (en çok 40 km), saatin verisi hiç yoksa kar değişmemiş sayılır ve
  belgeye yazılır (`bos`). Yüksekliği bilinmeyen nokta deniz seviyesi sayılmaz, sıcaklığı kullanılmaz. Olayın saatlerini kapsamayan model `yarim`da adıyla durur.
- **Yerdeki kar** beş gün öncesinden başlayıp her hücrede kesintisiz yürür: hücreye kar yağmayan her saatte %1 oturma, °C başına 0,04 cm erime, 1 mm yağmura 0,2 cm.
  12 saatten kısa aralar aynı olaydır. Seçilen olaydan önce yerde kar varsa kalınlığa dahildir (`eski`), "yağan" ve "tutma"ya değildir (`kal`).
- **Erime sınavı** (`araclar/erime_olcum.py`; bütün seçenekler aynı gözlem günlerinde, uygulamanın kendi işleviyle): kalınlığı bildirilen 155 günde hata 5,0 cm
  (hiç erimese 7,2), yazılmayan gün sıfır sayılırsa 260 günde 3,4 cm (8,3). Hesap ortalama 1,9–3,9 cm az söyler. Daha yavaş oturma bir listede biraz iyi,
  ötekinde biraz kötü çıktı; sabitler değiştirilmedi.
- **Aralık** (`araclar/tutma_firtina.py`): `0,6h−2 … 6+1,5h` cm. En az 1 cm hesaplanan 58 istasyon-olayın (22 ayrı fırtına, 9 kış, dört istasyon) %88'i bu
  aralıkta; dışarıda kalanların hepsinde ölçülen daha çoktu. Bu aralık aynı olaylara bakılarak seçildi: kışı görmeden seçilen aralık %81 tuttu, asıl beklenti
  budur. Ölçülen 4 cm ve üstü 49 olayın 8'inde hesap 1 cm'yi bulmadı. İlçe ilçe sınanmadı.
- **Örnek** (`uygulama/ornek_kar.js`): o fırtınada ölçülen en yüksek kalınlık / harita, cm: Atatürk 8 / 4,5, Sabiha Gökçen 13 / 9,5, Sarıyer 11 / 9,5, Kartal 6 / 6,5.
- **Güncellemeler**: her çalıştırmada `kar_guncel` koleksiyonuna kayıt düşer: `kar` (ilçe değerleri), `yok` (hesap çalıştı, kar yok) ya da `hata` (hesap yapılamadı).
  Uygulama her kaydı bir öncekine bağlar; saatleri kayan yağışın geçmişi kopmaz.
- **Sınırlar**: açık, düz zemin içindir; yol, çatı ve gölge ayrımı yok. Modellerin göremediği dar Karadeniz bantları haritada da yoktur.
- **Zemin** (`araclar/kar_zemin.py`): ilçe sınırları © OpenStreetMap katkıcıları (ODbL), yükseklik AWS Terrain Tiles.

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

**Hareket** (`nowcast.motion`): hatalı eşleşme, 150 km çevresindeki ölçümlere bakılarak ayıklanır. Önceki sürüm bütün haritanın ortancasına bakıyordu ve büyük, yavaş bir
kütlenin yanındaki hızlı bandı atıyordu: 24 Aralık 2026 gecesi 80 km/sa giden bant 25 km/sa taşındı, ucu bir saatte 49 km geride kaldı (yeni hesapla 4 km). 183 yağışlı başlangıçta
genel beceri değişmedi (30–60. dakikada aynı ya da +0,01). Farklı hızda iki büyük kütle varsa yorum ikisinin hızını ayrı söyler.

**Yukarıdaki yağış** (`mgm_radar.yukari`, `app_data._ust`): MGM'nin birleşik haritası bütün yükseklikleri (MAX) gösterir, alçak tarama (PPI) yalnız yere yakın olanı. İstanbul, Balıkesir ve Bursa
radarlarının MAX görüntülerinde en az 7 dBZ olan yağış, alçak taramayla birlikte kendi hareketiyle yürütülür ve haritada aynı renklerle çizilir; alçak taramada 5 km çevrede bile olmayan yerler çizgilidir
(`radar/ust` belgesi; radarlara 250 km'den uzakta bilinmez). 25 Aralık 2026 gecesi 18 dakika sonrası için MAX haritasıyla örtüşme %50–52'den %74–75'e, 48 dakika sonrası için %42'den %61'e çıktı
(yağış yerinde kalsa %65–67 ve %54). Aynı gece Sabiha Gökçen ve Çorlu'nun üstünde bir buçuk saat yalnız yukarıda yankı vardı ve iki havalimanı da yağış bildirmedi; bu yüzden ilçe tablosu, varış
saatleri ve Florya yorumu alçak taramadan hesaplanır. Yankının sonradan yere inmesi zayıf bir işarettir (bir saat sonra yerde yağış payı: üstünde yankı yokken %24, varken %17–43) ve olasılığı verilmez.
Bu sayılar tek gecenin ölçümüdür.

**Haritadaki kareler** (`nowcast.kareler`): son görüntü boylarına göre altı banda ayrılıp taşınır; küçük parçalar dakikalar, büyük kütleler saatler içinde
aynı dokuda yeni parçalara dönüşür. Alan taşınan yağışınki kadar kalır, yer olasılığın en yüksek olduğu yerdir. Önceden olasılığı %40'ı aşan yer boyanıyordu:
süre uzadıkça olasılık düştüğü için yağış siliniyor, kalanı hiç değişmeyen düz bir leke oluyordu. Sınav (`araclar/radar_cizim.py`, 43 yağışlı başlangıç; 60. dakikada 20, 120. dakikada yalnız 5; tek gün):
Kuvvetli yağışın haritadaki yeri beklenen şiddetten gelir (`_YER`). Önceki sürüm yerini çoğunlukla dokudan alıyordu ve ≥ 1 mm/sa yağışı düz taşımadan kötü yerleştiriyordu; aynı alan ve şiddetle örtüşme 12/30/60. dakikada 0,29/0,18/0,14'ten 0,44/0,30/0,22'ye çıktı (10/7/4 başlangıç), eski 20 başlangıçta 0,31/0,19/0,11'den 0,39/0,27/0,19'a.

| Dakika | Örtüşme: yeni / eski | Alan, gerçeğe oranı, en kötü %10: yeni / eski | Doku, gerçeğe oranı: yeni / eski |
|---|---|---|---|
| 30 | 0,68 / 0,64 | 0,71 / 0,57 | 0,61 / 0,21 |
| 60 | 0,52 / 0,46 | 0,54 / 0,21 | 0,75 / 0,22 |
| 90 | 0,44 / 0,38 | 0,42 / 0,05 | 0,93 / 0,23 |
| 120 | 0,39 / 0,35 | 0,60 / 0,00 | 1,17 / 0,13 |

Yalnız yer isabetine bakılırsa görüntüyü olduğu gibi kaydırmakla aynı düzeydedir (60. dakikada 0,53); kazanç alanın, dokunun ve değişimin gerçekçi olmasıdır.

ARPEGE'nin yağış alanıyla harmanlamak denendi, yer isabetini düşürdüğü için eklenmedi (60. dakikada beceri 0,46 → 0,38; dört bölge, tek gün).

Saatlik tahminde radarın payı bu beceriyle azalır, kalanı kendi modelimizindir: 12. dakikada %61, 1. saatte %44, 2. saatte %40, 3. saatte %36; radarın görmediği dakikalar modelindir. İki saatten sonrası sınanmadığı için varış saati söylenmez, karede "sınanmadı" yazar.
Sınırlar: sınav tek bir günün (23.12.2026) yağmurudur, kar yok; 120 dakikanın ötesi ölçülmedi; iki becerinin ölçüldüğü yer ve zaman farklı olduğundan pay yaklaşıktır.
Karadeniz bandının bulunması yalnız yapay bantlarla sınandı.

## İstanbul diyagramları (`forecast/diyagram`)

`analysis/diyagram.py`: GFS (GEFS, 31 üye, 35 gün), ECMWF (50 üye, 15 gün) ve GEM (21 üye, 16 gün) üyelerinin İstanbul merkez noktasındaki
850 hPa sıcaklığı ve 6 saatlik yağışı; `uygulama/diyagram.js` çizer. GFS ve ECMWF açık arşivden, GEM Open-Meteo topluluk API'sinden gelir.
Kar satırı, 850 hPa ≤ −8°C ve yere yakın ıslak termometre ≤ 1,5°C iken yağış (≥ 0,1 mm) gösteren üyelerin payıdır (16 günde günlük, 35 günde üçer günlük).
Modelin kendi kar işareti kullanılmaz: ılık havadaki sulu karı da kar sayıyordu.
Altındaki satır **kar ya da karla karışığı** sayar: 850 hPa ≤ −3°C ve ıslak termometre ≤ 2°C, ilk 11 gün. İki sınır da `araclar/diyagram_kural.py` ile ölçüldü
(havalimanı gözlemi, 2024–2026 kışları, 2 gün önceden, istasyon-gün):

| kural | gerçek | yakaladı (GFS / ECMWF) | dediğinde yanıldı | isabet (CSI) |
|---|---|---|---|---|
| −8° ve 1,5° (kar satırı) | kar | %60 / %70 | %18 / %10 | 0,53 / 0,65 |
| −6° ve 1,5° | kar | %66 / %74 | %32 / %27 | 0,50 / 0,58 |
| −8° ve 1,5° | kar ya da karla karışık | %43 / %47 | %4 / %2 | 0,42 / 0,47 |
| −3° ve 2° (ikinci satır) | kar ya da karla karışık | %70 / %78 | %16 / %15 | 0,61 / 0,68 |

Yani −8'i gevşetmek karı daha iyi bildirmiyor; kaçan günler çoğunlukla karla karışık. 38 eski günün bütün üyelerinde ikinci satır 1–7. günlerde karla karışığı
belirgin biçimde daha iyi bildi (GEFS Brier 1–3. gün 0,159 → 0,123, 4–7. gün 0,174 → 0,141), 8–11. günde fark belirsiz, 12–15. günde yok. Bu günler kar olaylarının çevresinden seçildi. Üstündeki satır günlük ortalama 850 hPa sıcaklığıdır.
Soğuğu (günlük ortalama ≤ −8°C) gören üye payı, günün 1991–2020 olağanıyla (`data/t850_istanbul.json`, `araclar/diyagram_iklim.py`) kıyaslanır.

GEM'in İstanbul isabeti ölçüldü: son 95 günün ana koşularında 850 hPa sıcaklığında GFS'ten iyi, ECMWF ile başa baş (`araclar/gem_olcum.py`);
2001–2016 kışlarında kar gününü GEFS'ten 1–3 gün önceden daha zayıf, 4–9 gün önceden en az onun kadar iyi bildi ve ikisinin ortalaması GEFS'ten iyi çıktı
(`araclar/gem_kar_olcum.py`). Bu yüzden kar yüzdesine 4–15. günlerde ¼ ağırlıkla girer (ECMWF ½, GEFS ¼). 10. günden sonra ölçülebilir katkısı yok.
Bir model alınamazsa diğerleriyle devam edilir.

## Yol haritası

- Diğer iller (konum listesi `havadrm/config.py` içinde)
- Ensemble sonuçlarını geçmiş tahminlerle doğrulayıp olasılıkları kalibre etmek
- EA/WR indeksi ve bloklama/boşalma sinyallerinin ERA5 ile geçmiş kar olaylarına karşı doğrulanması
