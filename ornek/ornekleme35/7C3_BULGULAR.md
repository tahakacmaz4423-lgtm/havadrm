# 7C.3 bulguları: öncü gün örneklemesi ve kayma vadesi

27 Aralık 2026'da geliştirme dalında yapıldı. Yayına alınmadı, ağdan veri istenmedi. 7C.1 ve 7C.2'nin kodu ve çıktıları değişmedi.

## Sonuç

- **Hedef gün etkisi kapandı, yalnız ayrı araçta.** Z500 için ara değer yerine aynı koşunun kayıtlı 00 ve 12 UTC anları okunuyor. Hedef günün bütün değerleri bozulduğunda yeni gruplar aynı kaldı, eski gruplar değişti (yapay küp).
- **Örneklemenin gerçek etkisi ölçülemedi.** Ham saatli Z500 kaydı depoda ve ZIP'te yok. 7C.1'in "1003 üye-günün 27'si" sayısı burada yeniden sınanmadı.
- **Kayma vadesi ölçüldü.** Etkisi çoğu girdide 0–3 üye-gün, en çok 7.

## Sızmanın boyu

18 UTC ara değeri nedeniyle eski günlük Z500'ün sekizde biri ertesi günün 00 UTC anından geliyor. Eski ortalama ile iki anlık ortalamanın farkı tam olarak (ertesi 00 UTC − aynı gün 00 UTC) / 8.

35 günlük GEFS'in kayıtlı 00 UTC üyelerinde bu fark:

| Rapor günü | Ortanca | %90'ı bunun altında | En büyük |
|---|---|---|---|
| 25 Kasım | 2,6 m | 6,9 m | 27,7 m |
| 26 Kasım | 3,1 m | 8,2 m | 23,7 m |
| 26 Aralık | 3,7 m | 10,4 m | 25,6 m |
| 27 Aralık | 4,1 m | 10,8 m | 19,9 m |

Bu yalnız büyüklük mertebesidir. Günlük seri başka bir koşudur; kaç üyenin grup değiştireceği buradan çıkmaz. T850 ilk 16 günde altı saatte bir kayıtlı olduğu için ertesi günden pay almaz.

## Kayma vadesi

Örnekleme sabit, yalnız vade sayımı değişiyor. Sayılar grubu değişen üye-gündür.

| Girdi | Seri | Rapor günü (7C.1) | Takvim günü (7C.2) | Koşu saati | Rapor günü ile koşu saati farklı |
|---|---|---|---|---|---|
| 25 Kasım sabahı | günlük | 53/341 | 53 | 53 | 0 |
| 26 Kasım sabahı | günlük | 35/341 | 35 | 35 | 0 |
| 26 Aralık sabahı | günlük | 39/341 | 40 | 39 | 0 |
| 27 Aralık sabahı | günlük | 40/341 | 49 | 46 | 7 |
| 27 Aralık akşamı | günlük | 43/341 | 43 | 43 | 1 |
| 25 Kasım sabahı | 00 UTC | 73/651 | 74 | 74 | 3 |
| 26 Kasım sabahı | 00 UTC | 82/651 | 81 | 81 | 1 |
| 26 Aralık sabahı | 00 UTC | 98/651 | 98 | 98 | 2 |
| 27 Aralık, sabah ve akşam aynı koşu | 00 UTC | 103/651 | 101 | 101 | 2 |

- Kaymayı çıkarıp çıkarmamak (%10–16), vadeyi nasıl saydığımızdan çok daha etkili.
- 18 UTC koşusunda takvim günü vadeyi 0,375 gün fazla, rapor günü 0,625 gün eksik sayıyor. 00 UTC koşusunun 00 UTC anlarında takvim ile saat aynıdır.
- Tabloya sığmayan günler bu sayıların dışındadır ve düzeltilmez. 7C.1 oralarda uç katsayıyı kullanmıştı: 00 UTC serisinde girdi başına dört gün, 124 üye-günün 14–25'i; akşam girdisinde günlük seride bir gün, 31'in 1'i.
- Tablo haftalıktır. Tek güne uygulanması yalnız duyarlılık denemesidir. IFS'in kayması ölçülmedi, uygulanmadı. EC46 okunmadı.

## Anların doğrulanması

- Her an için tek satır, aynı koşu, 00 ya da 12 UTC geçerlilik ve koşunun verebileceği bir adım aranır. Biri tutmazsa gün nedeniyle "ölçülemedi" yazılır, doldurulmaz.
- **7C.2 notunda düzeltme:** `z500_d` adım değil, dönem uzunluğudur (12 ya da 24 saat). Adım küpte saklanmıyor; geçerlilik eksi koşu başlangıcıyla bulunuyor. GRIB başlığındaki adım indirme sırasında da denetlenmiyor. Bağımsız kanıt için başlık okunmalı.
- 26 Aralık 00 UTC planında Z500'ün son 12 UTC adımı 396. saat. Sonrası ölçülemedi yazılır. Bu, projenin indirme planıdır; kaynakta 12 UTC olmadığını göstermez.
- Verilen küpün girdiye ait olduğu koşu, üye listesi ve eski hesabın kayıtlı değerleriyle eşleşmesinden sınanır. Tutmazsa sonuç üretilmez.

## Sınırlar

- İki anlık ortalama tam gün ortalaması değildir; normal tablosu hâlâ günlük ortalamadandır.
- Beş girdi aynı kışın iki kısa döneminden. Hava gözlemiyle karşılaştırma yok; hangi hesabın daha iyi tahmin ettiği bilinmiyor.

## Komutlar

```
python -m araclar.ornekleme35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json
python -m araclar.ornekleme35 GİRDİ --arsiv arsiv_gfs05_….npz      # aynı raporun ham küpü bulunursa gerçek örnekleme etkisi
python -m pytest -q tests/test_ornekleme35.py
```
