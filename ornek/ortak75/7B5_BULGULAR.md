# 7B.5 bulguları: iki raporun ortak verisi

**Sonuç: paylaşımı açmayı önermiyorum.** `main` olduğu gibi kalırsa kazanç sıfır, en iyi durumda deneme sürecinin 20 HTTPX isteğinden 1'i. Asıl tekrar bu yolla paylaşılamayan arşiv okumalarında. Paylaşım kapalı; hiçbir komut açmıyor.

Bu dosyadaki sayılar çevrimdışı provadan. 28 Aralık 08.41 çalışmasının ölçümü değildir.

## 1. İki sürümün karşılaştırılması

Ana `d71b699`, sabah görevindeki deneme `70ee97e`, bu dal.

| Konu | Sonuç |
|---|---|
| Önbellek dizini | Gerçekten ayrı: ikisi de çalıştığı klasörün `.cache` dizini; `HAVADRM_CACHE` bu oturumda ayarlı değil |
| Dosya adı | Aynı: adres ve sıralı parametrelerden SHA-256. `_yol` yalnız yeni sürümde ayrı işlev |
| `.txt` | Aynı biçim. Ana sürüm yazmadan önce JSON'u denetlemiyor |
| `.bilgi` | **Ana sürüm yazmıyor.** Hazır yama bu dosyayı zorunlu tuttuğu için ana sürümün hiçbir yanıtını paylaşamaz |
| Tazelik süresi | İki sürümün ortak isteklerinde aynı |
| Model başlangıcı | Ana sürüm API yanıtına koşu yazmıyor. Deneme, arşivin ayrı `meta.json` kaydından okuyor |

## 2. Kaynak bazında (kayıtlı gerçek veri, 27 Aralık 12.40 UTC)

| Kaynak | Ana | Deneme | Birebir aynı istek | Karar |
|---|---|---|---|---|
| AIFS, 850 hPa ve basınç noktaları | 1 | 1 | 1 | paylaşılabilir |
| AIFS, dört İstanbul noktası | 1 | 1 | 0 | farklı: deneme 1 gün fazla istiyor |
| GEM | 1 | 2 | 0 | farklı: 1 gün fazla ve ek destek isteği |
| GEFS jet ve Ege | 1 | 1 | 1 | `meta` kaydı yoktu, denenemedi. Canlıda 1 ek `meta` isteği gerekir, net kazancı olmaz |
| Saatlik (havalimanı) | 1 | 1 | 1 | kapalı: dört model tek yanıtta, koşu bilinmiyor |
| Deniz | 1 | 1 | 1 | kapalı: koşu bilinmiyor |
| CPC, BOM, havalimanı gözlemi | 10 | 10 | 10 | hazır yamanın kapsamı dışında |
| Koşu kaydı (`meta`) | 0 | 3 | 0 | |
| **Toplam HTTPX** | **16** | **20** | **14** | |

| Koşul | Paylaşılan yanıt | Deneme isteği |
|---|---|---|
| Kapalı | – | 20 |
| Açık, ana sürüm olduğu gibi | 0 | 20 |
| Açık, `.bilgi` dosyasını ana sürümün dışından yazan prova defteriyle | 1 (AIFS) | 19 |

Son satırda GEFS `meta` kaydı eksik olduğundan toplam tasarruf verilmedi; yalnız AIFS'in 1 isteği eksildi. Hiçbir koşulda 429, aktarım hatası, yedek kaynak ya da aynı süreçte tekrar yok. Mevsimsel ve kutup rüzgârı istekleri olağan akışta hiç yapılmıyor; yalnız arşiv düşerse devreye giriyor.

**Arşiv (paylaşılmadı):** iki sürüm S3 arşivinde birebir aynı 650 okumayı yapıyor. Bu işlev çağrısıdır; HTTP isteği sayısı daha yüksek olabilir. İki sürüm GEFS ve ECMWF GRIB arşivini de ayrı ayrı indirip işliyor; bunun ham maliyeti ölçülmedi.

## 3. Koşu güvencesi

Hazır denetim yalnız dosyaya ve saate bakıyordu. Yapay veriyle gösterildi: yeni koşu, eski yanıtın indirilmesinden 60 saniye önce yayımlanmış görünürse eski içerik yeni koşunun adını alıyor. `kosu_guvencesi` şunları istiyor:

- tek model ve bilinen koşu eşlemesi,
- arşivdeki son koşunun, indirmeden en az 15 dakika önce yayımlanmış olması. Sonradan yeni koşu çıktıysa yanıt kullanılmaz. 15 dakika temkinli bir seçim, ölçülmüş değil,
- birim, koordinat, saat dilimi, ilk gün, saat dizisi ve üye sayısının **kullanımdan önce** denetlenmesi. Aksi halde kötü yanıt yeniden indirilmek yerine kaynağı düşürüyordu.

Reddedilen yanıt olağan indirmeye dönüyor. Asıl indirme saati korunuyor.

## 4. Raporlar

- Ana raporun altı belgesi (snow, history, anomali, diyagram, gozlem, status_kar) ve bildirim kararı bütün koşullarda aynı.
- Denemenin 14 belgesi aynı: üyeler, kaynaklar, eksikler, koşular, takip, puan, metin ve iki günlük geçmiş. `70ee97e` ile bu dal da paylaşım kapalıyken aynı.
- Gerçek kayıtta indirme saati farkı görünmedi, çünkü kaynak listesinde AIFS'in son isteği (dört nokta) yazılıyor ve o paylaşılmadı. Yapay uçtan uca testte tek fark beklenen alan: `indirme` 12.52 yerine asıl saat 12.40.
- Deneme, paylaşılan ilk yanıttan sonra zorla kapatıldı. Ana raporun ve önbelleğinin içeriği ve saatleri değişmedi.

## 5. Sınırlar

- **Kayıt:** GEM ve AIFS'in uzun nokta yanıtları, aynı sabahın bir gün kısa gerçek yanıtlarından kopya. GRIB başlık yanıtları kaydedilmemişti; koşunun yayında olduğu, eldeki işlenmiş dosyalardan türetildi. Ana sürümün işlenmiş GEFS arşivi 00Z, denemeninki 06Z.
- **Ana rapor:** ham GRIB kaydı olmadığı için SSW senaryoları eksik. Sabah komutunun radar bölümü provaya girmedi.
- **Tek an:** bir günün kaydı. Koşu değişimi yalnız yapay veriyle sınandı.
- **Süre:** paylaşım 15 dakikayla sınırlı. Akşamki sürelere göre AIFS yanıtı okunurken en çok yaklaşık 12 dakikalık olurdu (tahmin). Sabah yavaşlarsa paylaşım kendiliğinden kapanır.
- **Kalan risk:** API ile `meta` kaydı ayrı anlarda yenilenebilir. Bu, bugünkü motorda da olan bir belirsizlik.
- **Kota:** istek sayısı sağlayıcının kota hesabı değildir. 429 sorununun çözüldüğü söylenemez. Tahmin isabeti sınanmadı.

## 6. Öneri (uygulanmadı)

Paylaşımı bu haliyle bırakmak. Yük gerçekten sorun olursa ölçülecek ilk yer S3 okumaları ve GRIB arşivi. Önce sabah çalışmasında istek sayısını ve süreyi kaydetmek gerekir.
