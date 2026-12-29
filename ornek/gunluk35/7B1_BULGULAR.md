# 7B.1 · Yerel sonuç ve ona giden gelişim: önce ve sonra

Önce = `ac2e48a`, sonra = bu sürüm. `YAPAY` yazmayan her sayı kayıtlı gerçek veridendir; bu aşamada canlı çalışma ve yeni indirme yapılmadı. Sayılar model üyesi sayısıdır, kalibre edilmiş olasılık değildir. Hava olayının gerçekleşip gerçekleşmediğine bakılmadı.

## 1. Kısa sonuç

- Rapor artık bir dönemde üyelerin altı yerel gruba nasıl ayrıldığını gösteriyor. Gruplar ortak 7A.2 işlevlerinden kuruluyor ve gönderilen bağımsız sayımla (`tests/yerel_7b.py`) beş kayıtta, bütün modellerde, ölçülen her gün ve dönemde aynı.
- Geçiş ile yerel sonuç üye numarasıyla eşleniyor. Eski girdilerde numara yoktu: eşleşen üye 0/31 ve 0/50. Yeni girdilerde 31/31 ve 50/50.
- Kar kararı, haber, önceki kar değerleri ve ağ istekleri değişmedi (742 istek, 719'u farklı; eski ve yeni sürümde aynı liste).

## 2. 27 Aralık 12.40 UTC, 8–10 Ocak

Aktif aday yok; 8–10 Ocak yalnız inceleme penceresidir.

| Model | kar ve birikim | kar, birikim altı | kar, birikim belirsiz | yalnız yağış eşiği | iki eşik de yok | kar belirsiz | Üye |
|---|---|---|---|---|---|---|---|
| GEFS | 2 | 12 | 0 | 14 | 3 | 0 | 31 |
| ECMWF IFS | 1 | 5 | 0 | 34 | 10 | 0 | 50 |
| ECMWF AIFS | 0 | 0 | 7 | 0 | 0 | 44 | 51 |
| GEM | 1 | 4 | 0 | 13 | 3 | 0 | 21 |
| Ham toplam | 4 | 21 | 7 | 61 | 16 | 44 | 153 |

Toplam aile oyu değildir. 7 belirsiz birikim, kar gösteren 32'nin içindedir; 44 belirsiz kar ayrı sayıdır. İkisi de AIFS'in 10 Ocak'ta 23 saat olmasından gelir.

- ECMWF IFS (27.12 00Z, 50/50 eşleşti): 2 üyede geçişe bağlanan soğuma, ikisinde de aynı gün kar. 7 üyede geçiş var ama sonraki 48 saat verinin sonunu aşıyor; bağlantı bilinmiyor. Kar gösteren 6 üyenin 2'sinde iki kapıdan da geçiş yok.
- GEFS: yerel gruplar 27.12 06Z'den. Bu koşu geçişi ve sonrasını birlikte kapsamadığı için bağ 26.12 00Z'den kuruldu (31/31): 5 üyede bağlanan soğuma, 4'ünde aynı gün kar. İki koşunun üyeleri birbirine yazılmadı.
- Bugünün tam günü önceki günün koşularından: GEFS 26.12 18Z, ECMWF IFS 26.12 12Z. Rapor bunu bugünün satırında yazar. AIFS ve GEM için kaynak bugünün koşusunu bildirmiyor; o gün için grup kurulmadı.
- Aynı günün 08.41 raporu 15.40 raporuna "dün" olmaz; test edildi.

## 3. 26 Kasım 05.41 UTC, 2–8 Aralık

| Model | kar ve birikim | kar, birikim altı | yalnız yağış eşiği | iki eşik de yok | geçişe bağlanan soğuma | bunlarda aynı gün kar | geçip bağlanmayan | bağlantı bilinmiyor | geçiş yok |
|---|---|---|---|---|---|---|---|---|---|
| GEFS (31) | 2 | 11 | 18 | 0 | 14 | 9 | 10 | 0 | 7 |
| ECMWF IFS (50) | 19 | 9 | 20 | 2 | 14 | 11 | 22 | 2 | 12 |

İki aile genel düzeni destekliyor. Yerel karda 2 Aralık'ta ayrışıyorlar: GEFS 3/31, ECMWF IFS 21/50.

**Bu farkla birlikte ne değişiyor?**

| 2 Aralık | GEFS | ECMWF IFS |
|---|---|---|
| merkezde yağış ≥ 1 mm | 28/31 | 40/50 |
| İstanbul'da −8 °C | 6/31 | 4/50 |
| 850 hPa ortancası | −5,1 °C | −5,5 °C |
| en düşük ıslak termometre, merkez, üye ortalaması | 3,4 °C | 2,6 °C |
| kar ≥ 1 cm: merkez / Çatalca / Şile / Sancaktepe | 2 / 1 / 2 / 2 | 3 / **20** / 5 / 7 |
| Çatalca'da yağış saatindeki ıslak termometre ortancası (*) | 3,4 °C | 1,4 °C |
| yalnız faz tanısıyla kar (*) | 3 | 23 |
| yalnız modelin kendi karıyla (*) | 5 | 20 |

(*) Raporda yoktur; `araclar/gunluk35_kar_ayrisma.py` ile kayıtlı ham küplerden bir kez ölçüldü.

- Fark yağış miktarıyla ya da −8 °C ile birlikte değişmiyor; ikisi de GEFS'te daha sık.
- Birlikte değişen koşul yere yakın sıcaklık. ECMWF IFS'in 21 üyesinin 20'si eşiği Çatalca noktasında geçiyor; orada ıslak termometre kar hesabının 1 °C sınırına yakın. Merkezde yalnız 3/50.
- Fark modelin kendi karının ortalamaya katılmasından gelmiyor; iki yarı ayrı ayrı da aynı ayrımı veriyor.
- **Hipotez, kanıtlanmadı:** iki modelin Çatalca çevresindeki yüzey ve yükselti temsili farklı olabilir. Bu kayıt bunu sınamıyor. Hangi modelin haklı olduğu da söylenemiyor.

## 4. Eşleşen üyeler

| Kayıt | Dönem | GEFS | ECMWF IFS |
|---|---|---|---|
| 25 Kasım | 1–7 Aralık | 31/31 | 50/50 |
| 25 Kasım | 5–11 ve 9–15 Aralık | 31/31 | dönemin bütün günleri yok |
| 26 Kasım | 2–8 Aralık ve 30 Kasım – 6 Aralık | 31/31 | 50/50 |
| 26 Kasım | 8–14 ve 9–15 Aralık | 31/31 | dönemin bütün günleri yok |
| 26 Aralık | 6–8 Ocak | 31/31, bağ ayrı koşudan | 50/50 |
| 27 Aralık 05.41 | 7–9 Ocak | 31/31, bağ ayrı koşudan | 50/50 |
| 27 Aralık 12.40 | 8–10 Ocak | 31/31, bağ ayrı koşudan | 50/50 |

Bağ kurulamayanlar: numarası olmayan bütün 7A.2 girdileri ("kaynak üye numarası bu girdide kayıtlı değil") ve geçişi okunmayan AIFS ile GEM.

## 5. Girdide ne değişti

Her üye satırına `no` (kaynak üye numaraları, satırdaki sırayla) ve `faz` (merkezde kar koşullarına uyan saatlerde yağış ≥ 1 mm) eklendi. Günlük kayda `kar_nokta` ve `islak` eklendi. Hepsi zaten hesaplanan değerlerdir. Sürüm adı `gunluk35/2` kaldı; bu alanlar olmayan belge okunur, olmayan ölçü yazılmaz.

27 Aralık 12.40 örneğinde `ivt` (nem akısı) saatleri 7A.2'deki kopyadan farklıdır. Eski kod da aynı önbellekte aynı yeni değerleri veriyor; fark bu sürümden değil, saklanan kaynak yanıtından gelir. Öteki dört girdide eklenen alanlar dışında fark yok.

## 6. Sınırlar

- Bağ bir zaman sırasıdır; hava kütlesinin rotası izlenmedi. Aynı gün aynı saat demek değildir.
- "Geçiş yok" yalnız iki kapı ve dönemden önceki iki gün içindir.
- Yağış saatindeki sıcaklıkların üye değerleri raporun girdisinde yok; eşikten ne kadar uzak olunduğu söylenmiyor.
- "Destekleyen" ve "ters düşen" ayrımı, işaretin gruptaki üyelerin yarısından çoğunda bulunup bulunmadığıdır. Yalnız anlatım kuralıdır; karara girmez.
- Tahmin başarısının arttığı gösterilmedi.
