# 7C.2 bulguları: 15–35. günlerde atmosferik hareketlilik

27 Aralık 2026'da geliştirme dalında yapıldı. Yayına alınmadı; hiçbir rapor, takip kaydı ya da bildirim bu araca bağlı değil. 7B.5 veri paylaşımı kapalı. Yeni veri istenmedi, görev çalıştırılmadı.

## Sonuç

- Günlük IFS serisi bittikten sonra da analiz sürüyor. GEFS'in aynı üyesinde iki önceki an ile üç hedef an birlikte okunuyor; beş tarih de çıktıda yazıyor. Hazır kodun üç metni birebir üretildi ve teste bağlandı.
- **27 Aralık (canlı girdi), 14–20 Ocak:** 31 üyeden 7'si sırayı en az bir kez gösteriyor, 24'ü göstermiyor. Model kayması çıkarılırsa 5'e iniyor. Bir önceki koşuda (25 Aralık) aynı tarihlerde 2'ydi; aradaki fark üye oynamasından ayırt edilemiyor.
- **26 Kasım (sonradan kurulan girdi), 14–20 Aralık:** 31 üyeden 13'ü gösteriyor, 18'i göstermiyor. Kayma çıkarılırsa 11.
- Bu sayılar olasılık değildir, tek model ailesinden gelir. Hava gözlemiyle karşılaştırılmadı; kar ya da soğuk için başarısı bilinmiyor.

## Girdi zinciri

26 Aralık 00 UTC koşusu, kayıtlı işlenmiş ham dizilerden, projenin sapma işlevleri kullanılmadan yeniden hesaplandı.

| Denetim | Sonuç |
|---|---|
| Batı Rusya, Balkan T850 ve Z500; 31 gün × 31 üye | en büyük fark yazım yuvarlamasının yarım adımı (0,05 °C, 0,5 m) |
| Tarih ve saat: geçerlilik anı ve koşusu yazılı ayrı saatli dizi | 27 günde aynı koşunun 00 UTC anı bulundu, değerler aynı |
| İşaret | eksi sapma serin ve alçak; ham göstergede ters |
| Üye listesi | 0–30, aynı sırada |
| Veri kesimi | koşunun başlangıcı ve indirme saati kesimden önce; İstanbul günü rapor günüyle aynı |

Öteki üç koşu (24 ve 25 Kasım, 25 Aralık) için ham dizi elde yok; onlarda yalnız dosyadaki değerler, tarih, üye ve kaynak bilgisi denetlendi. GRIB dosyalarının kendisi de yeniden okunmadı.

Normal tablosu yedi günlük ortalamalardan kurulu, model değeri tek andır. Bu fark mevcut kodda da var, düzeltilmedi.

## Kaymada gün sayımı

Kayma tablosu model koşusunun başından sayılarak ölçülmüş (`araclar/vade_olcum.py`). 7C.1 rapor gününden sayıyor. Aynı 7C.1 gruplarında iki sayım:

| Girdi | 35 günlük GEFS: iki sayımda farklı grup | Günlük GEFS |
|---|---|---|
| 25 Kasım sabahı | 775 üye-günde 3 | 341'de 0 |
| 26 Kasım sabahı | 775'te 1 | 341'de 0 |
| 26 Aralık sabahı | 775'te 2 | 341'de 2 |
| 27 Aralık sabahı | 775'te 2 | 341'de 10 |
| 27 Aralık akşamı | 775'te 2 | 372'de 0 (koşu aynı gün) |

7C.1'in "kayma çıkarılırsa kaç üye değişir" sayısı 35 günlük seride en çok 2, günlük seride bir girdide 9 oynuyor (40 yerine 49). Ayrıca 7C.1 tablonun kapsamadığı dört günde (koşudan 9–10. ve 33–34. günlere değenler) uç katsayıyı kullanmış; oradaki 14–25 üye değişikliği ölçülmüş kaymaya dayanmıyor. 7C.1'in ham grupları bundan etkilenmiyor ve çıktısı değiştirilmedi. Bu aşamada vade gerçek koşudan sayılıyor, 11–32. gün dışında düzeltme yapılmıyor.

## Karşı örnekler ve duyarlılık

- 111'in yanında 011, 101 ve 110 da yazılıyor. Örnek, 15–17 Ocak: 3, 1, 3, 2. Tam sırayı 3 üye gösterirken 6 üyede yalnız bir halka eksik.
- 0, koşulun en az bir günde sağlanmadığını söyler. Teknik ek, hangi tarihte hangi alanın kaç üyede koşulu bozduğunu yazar; `--json` tek değer yüzünden dışarıda kalan üyenin değerini de verir.
- **Yuvarlanmış sıfır.** Girdi başına bütün pencerelerde 17–32 değer sıfır görünüyor (örtüşen pencerelerde yinelenir). Hepsi gerçekte eksi olsaydı 111 sayıları pencerelerin toplamında en çok 5 artardı; 27 Aralık'ta hiç değişmezdi.
- **Kayma** çok daha etkili: 15 pencerede üye-pencerelerin %13–19'u grup değiştiriyor.
- Anlatılan dönem baştan belli: 18–24. günler. Sayısı daha yüksek blok seçilmez (27 Aralık'ta 25–31. günler 10 üye).

## Dünle karşılaştırma

Yalnız aynı beş tarih, aynı ürün ve ayrı doğrulanmış iki koşu karşılaştırılır. Üyeler eşleştirilmez. Blokta dün ya da bugün eksik gün varsa yön yazılmaz. 27 Aralık'ta 17 ortak pencerenin ikisi süzgeci aşıp "arttı" yazıldı; dört bloğun hiçbiri aşmadı. Pencereler örtüştüğü için ikisi ayrı kanıt değildir ve güçlenme sayılmaz. 27 Aralık sabahı ile akşamı aynı koşuyu kullanır: sayılar aynıdır, ikinci destek değildir.

Blok sınırını aşan altı pencere bloklara katılmaz, listede işaretli durur. Son blok (32–35) her girdide yarım; orada görülmeyen değil bilinmeyen yazılır.

## EC46

- Haftalık ortalama 2 m sıcaklığı ve deniz seviyesi basıncı. GEFS'in 850 hPa ve 500 hPa anlarıyla aynı değişken değil.
- Kodda işaret ters: Balkan ve Batı Rusya'da artı z normalden soğuk. Araç bunu °C'ye çevirip doğal yönde yazıyor ve oy üretmiyor. EC46 değerleri değiştirildiğinde GEFS bölümünün hiç değişmediği test edildi.
- Kaynağın yaşı, erişimi ya da haftanın kapsamı belirsizse değer yerine nedeni yazılır.
- **Üretimdeki `aile.tutum_ec46` yalnız incelendi, değişmedi.** İşaret yönü tutarlı. Ancak GEFS'in T850 dönemini EC46'nın haftalık 2 m sıcaklığıyla karşılaştırıp Avrupa ailesinin oyu olarak kullanıyor. Bu ayrı bir yöntem kararı; değiştirilecekse kendi ölçümüyle ele alınmalı.

## Örnekler

| Girdi | Koşular | Dosya |
|---|---|---|
| 26 Kasım sabahı, 25 Kasım'a göre | 25 ve 24 Kasım; ikisi de sonradan kuruldu | `kasim_2026-11-26.txt` |
| 27 Aralık sabahı, 26 Aralık'a göre | 26 ve 25 Aralık; ikisi de sonradan kuruldu | `aralik_2026-12-27_sabah.txt` |
| 27 Aralık akşamı, 26 Aralık'a göre | bugünkü canlı alındı; dünkü sonradan kuruldu | `aralik_2026-12-27_aksam.txt` |

`hazir/` klasöründe hazır adımın üç metni var.

Üç cümlelik örnek, 27 Aralık akşamı:

> GEFS'te 31 üyeden 7'si, 14–20 Ocak içinde en az bir kez üç gün üst üste Balkanlar'ı, onlardan önceki iki gün de Batı Rusya'yı normalden serin gösteriyor; o üç günde Balkan–Türkiye hava yüksekliği de düşük.
> 24 üyede bu sıra yok; bilinen model kaymasını çıkarma denemesinde sayı 7 yerine 5 oluyor.
> 31 Ocak ölçülemedi; öteki tarihlere yalnız GEFS bakıyor ve sayım sonraki koşuda yinelenecek; bu bir kar tahmini değildir.

## Komutlar

```
python -m araclar.izlem35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --dun ornek/gunluk35_cift/aralik/2026-12-26_0541Z.girdi.json
python -m araclar.izlem35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --telefon
python -m araclar.izlem35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --json
python -m araclar.izlem35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --vade-olcumu
python -m pytest -q tests/test_uzak35.py tests/test_izlem35.py
```

## Değişen eski test

7C.1'in yalıtım testi yeni modülü üretim dosyası saydığı için ilk koşuda kaldı. İzin listesine yalnız `izlem35.py` eklendi; onu hiçbir üretim dosyasının çağırmadığını yeni test denetliyor. Başka eski test ve hiçbir eski modül değişmedi.

## Sınırlar

- Beş girdi, dört koşu, aynı kışın iki dönemi. Kış dışına ve başka yıllara genellenemez. Kayma tablosu Aralık–Şubat koşularından; Kasım örneklerinde bu sınır metinde yazıyor.
- Haftalık kaymanın tek ana uygulanması sınanmadı; yalnız duyarlılık.
- "Arttı" ve "azaldı" üyeleri bağımsız sayan kaba bir süzgeçtir.
- Sıra, havanın Batı Rusya'dan Balkanlar'a taşındığını göstermez; yalnız koşulların ardışık günlerde birlikte görüldüğünü sayar.

## 7C.3 için: 00 ve 12 UTC kaynakta gerçekten var mı?

7C.1'in günlük Z500 ortalamasında 06 ve 18 UTC ara hesaptır; hedef günün 00 UTC anından pay alabilir. Buradaki 00 UTC serisi onu kullanmıyor. Eski hesap bu aşamada değiştirilmedi. İki anın varlığını şunlar kanıtlar:

1. **Saatli dizideki ham anlar:** `z500_t` (geçerlilik), `z500_r` (koşu), `z500_d` (adım) ve üye başına değer. Eldeki kayıtta:

   | Kaynak | Z500 anları | Son 12 UTC |
   |---|---|---|
   | IFS 27 Aralık 00 UTC | 12 saatte bir, 12–360. saat | 348. saat |
   | GEFS 27 Aralık 06 UTC | 12 saatte bir, 6–378. saat | 366. saat |
   | GEFS 26 Aralık 00 UTC (35 gün) | 396. saate kadar 12, sonra 24 saatte bir | 396. saat |

   Bu kayıtta 17. günden sonra Z500'ün 12 UTC anı yok; T850'nin 828. saate kadar var. Yani 15–35. günlerin çoğu için iki anlı Z500 şu an kurulamaz. Seyreklik projenin indirme adımından geliyor (`arsiv.py`); kaynakta 12 UTC olup olmadığını bu kayıt söylemez.
2. **Kaynağın dizin satırı:** her koşu, üye ve adım için `.idx` satırı (`HGT:500 mb:… hour fcst`) ya da ECMWF `.index` kaydı.
3. **GRIB iletisinin kendi başlığı:** `dataDate`, `dataTime`, `step`, `validityDate`, `validityTime`, `stepType=instant`, `level=500`, üye numarası. Ortalama ya da aralık adımı kabul edilmez.
4. Her üyede iki anın da bulunduğu sayım; eksik üye ve gün ayrı yazılmalı.

Günlük belgedeki tek ortalama sayıdan iki an geri çıkarılamaz. 2. ve 3. madde ayrı izinle yeni veri okumayı gerektirir; bu aşamada yapılmadı.
