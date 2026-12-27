# 7B.2 · Geçiş yolları ve büyük ölçekli düzen: önce ve sonra

Önce = `5999bc2` (7B.1), sonra = bu sürüm. `YAPAY` yazmayan her sayı kayıtlı gerçek model verisindendir. Sayılar model üyesidir, olasılık değildir. Havanın gerçekte nasıl olduğuna bakılmadı; isabet hakkında sonuç çıkmaz.

## 1. Kısa sonuç

- Rapor artık geçiş yapan üyeleri kapıya göre ayırıyor ve her grubun büyük ölçekli düzenini aynı koşunun öteki üyeleriyle karşılaştırıyor.
- Geçişi soğumaya bağlanan üyeler büyük ölçekte de ötekilerden ayrılıyor. Geçiş gününde bu fark dokuz pencerenin hepsinde belirgin. Geçişten önceki iki günde ise pencereye göre değişiyor; 8–10 Ocak'ta rastlantıdan ayrılamıyor (bölüm 4).
- Telefon özeti üç cümle. Ayrıntı teknik bölümde ve JSON'da.
- Kar değerleri, aday kimlikleri, bildirim, harita verisi ve istek listesi eski sürümle aynı.

## 2. Üye bilgisi nerede kayboluyordu?

| Kaynak | Üye değeri nerede ortalamaya iniyordu | Şimdi girdide ne duruyor |
|---|---|---|
| `hareket.kosu` (35 günlük GEFS, 00 UTC koşusu; 500 hPa yüksekliği ve 850 hPa sıcaklığından sekiz işaret) | `sapma()` içindeki `np.nanmean` | günde bir an (00 UTC), koşudan 5 gün sonrasından başlar |
| `systems.analyse` (GEFS ve ECMWF IFS) | günlük üye payları | günün dört saatinin ortalaması, günler arası yumuşatma yok |
| `blocking.daily_blocking` (GEFS ve ECMWF IFS) | `sector[tam].mean()` | üyenin o gün bloklu olup olmadığı |

Kimlik denetimi: kayıtlı iki koşuda (25.11 00Z ve 26.12 00Z) sekiz işaretin değeri, ayrı okunan ham küpten 480. ve 600. saatte yeniden hesaplandı. Her işarette 31 üyenin 31'i aynı numarayla eşleşti; en büyük fark 0,001. Saklanan blokaj üyeleri raporun günlük blokaj sayılarını, nokta üyeleri de günlük kar üyelerini aynen veriyor.

## 3. Kontrol sayıları

| | GEFS | ECMWF IFS |
|---|---|---|
| 2 Aralık kar | 3/31 | 21/50 |
| 2 Aralık nokta nokta (merkez, Çatalca, Şile, Sancaktepe) | 2, 1, 2, 2 | 3, 20, 5, 7 |
| Yalnız Çatalca'da / öteki üç noktanın birleşimi | 1 / 2 | 14 / 7 |
| Çatalca'da yağış ağırlıklı ıslak termometre ortancası | 3,37 °C | 1,36 °C |
| 2–8 Aralık bağlanan: yalnız Balkan, yalnız Kırım, iki kapı (ayraçta soğuma gününde kar) | 5 (3), 2 (0), 7 (6) | 2 (1), 1 (0), 11 (10) |
| 8–10 Ocak bağlanan, aynı sıra | 3 (2), 0 (0), 2 (2) | 1 (1), 1 (1), 0 (0) |

8–10 Ocak kar: 32 gösteriyor, 77 göstermiyor, 44 bilinmiyor. AIFS'te 7 gösteren, 44 belirsiz; birikimde 51'in tamamı belirsiz. GEFS geçişi 26.12 00Z, yerel karı 27.12 06Z koşusundandır; iki koşunun üyeleri birbirine yazılmadı.

Uzak dönem, GEFS 26.12 00Z: 7–13 Ocak 5 + 1 + 2 = 8; 14–20 Ocak 2 + 1 + 3 = 6; 21–27 Ocak 5 + 3 + 5 = 13, bunların 7'sinde soğuma gününde kar. 28–31 Ocak'ın son iki günü ölçülmedi, grup kurulmadı. Bu üç haftanın sayıları aynı sistemin güçlendiğini göstermez.

## 4. Büyük ölçekte ne görülüyor?

Fark, grubun ortalaması eksi aynı gün aynı koşudaki öteki üyelerin ortalamasıdır. ± yaklaşık standart hatadır.

**2–8 Aralık, geçişi soğumaya bağlanan üyeler**

| | GEFS, 14 üye | ECMWF IFS, 14 üye |
|---|---|---|
| Önceki iki gün, Batı Rusya 850 hPa | −2,1 ± 0,8 °C (13 aynı yönde, 1 ters) | −2,1 ± 0,8 °C (12, 2) |
| Önceki iki gün, İskandinavya 500 hPa | +67 ± 24 m (13, 1) | +16 ± 29 m (9, 5); belirsizliğinden büyük değil |
| Geçiş günü, İskandinavya 500 hPa | +104 ± 31 m (13, 1) | +38 ± 26 m (11, 3) |

İki modelde ortak olan, Batı Rusya'nın geçişten önce daha soğuk olması. İskandinavya'daki yüksek basınç GEFS'te belirgin, ECMWF'de değil. Bu, iki ayrı koşuda ayrı ayrı ölçülmüş bir benzerliktir; iki bağımsız oy değildir.

Geçiş yapmayan üyelerde dönem boyunca Türkiye–Balkan 500 hPa yüksekliği daha fazla: GEFS +54 ± 15 m, ECMWF IFS +52 ± 13 m. Bu, dönemin ortalamasıdır, öncü değildir.

**Karşı örnek:** ECMWF IFS'te 2–8 Aralık'ta kar gösteren 28 üyenin 14'ü geçiş yapıp soğumaya bağlanmayan gruptadır, 1'inde iki kapıdan da geçiş yoktur. Yerel kar bu iki kapıya indirgenemez.

**Rastlantı denetimi.** On kadar işaretin en büyüğünü seçmek tek başına büyük sayı üretir. `araclar/gunluk35_rastlanti.py` aynı büyüklükte 300 rastgele üye grubu (YAPAY) kurar ve gerçek gruptaki en büyük farka kaçının ulaştığını sayar:

| Pencere | Model, bağlanan üye | Önceki iki gün | Geçiş günü |
|---|---|---|---|
| 2–8 Aralık | GEFS, 14 | 6/300 | 2/300 |
| 2–8 Aralık | ECMWF IFS, 14 | 10/300 | 0/300 |
| 7–13 Aralık | GEFS, 9 | 2/300 | 1/300 |
| 14–20 Aralık | GEFS, 9 | 23/300 | 0/300 |
| 21–27 Aralık | GEFS, 13 | 31/300 | 0/300 |
| 8–10 Ocak | GEFS, 5 | **56/300** | 0/300 |
| 7–13 Ocak | GEFS, 8 | 6/300 | 0/300 |
| 14–20 Ocak | GEFS, 6 | 4/300 | 0/300 |
| 21–27 Ocak | GEFS, 13 | 0/300 | 0/300 |

Geçiş günündeki fark beklenir: geçişi yapan soğuk hava ile bu düzen aynı anda ve aynı alanlardan ölçülüyor. Asıl bilgi taşıyan sütun "önceki iki gün"dür. 7–13 Ocak ile 8–10 Ocak örtüşür. Pencereler yalnız iki koşudandır; bağımsız dokuz deneme sayılmaz.

## 5. Üyeye bağlanamayanlar

- 35 günlük GEFS haftalık işaretleri, EC46, jet payı ve nem akısı yalnız bağlamdır; rapor her birinin dönemle kaç gün örtüştüğünü ve neden bağlanamadığını yazar. Bu göstergeler dururken üye değerleri çıkarılınca bağ kurulamadığı sınandı.
- AIFS ve GEM'de geçiş ölçüsü yok; karşı kanıt sayılmadı.
- Bir pencerede üye değerleri geçişle aynı koşudan değilse bağ kurulmaz. 2–8 Aralık GEFS geçişi 25.11 18Z koşusundandır, bu yüzden 00Z'nin 35 günlük dizisi değil, 18Z'nin günlük ızgarası kullanıldı. O ızgarada Ural ve Grönland yoktur; rapor bunu yazar.
- Eski 7B.1 girdilerinde üye değeri yoktur. Beş kayıt değiştirilmedi; raporları "üye değerleri bu girdide kayıtlı değil" der.

## 6. Raporda beklenen farklar

Üç kayıtlı JSON'da yalnız `gelisim` bölümü değişti. Metinde:

1. KISA ÖZET üç cümle: dönem ve destek; geçişten soğumaya ve kara bağ; en önemli belirsizlik. Eski özet ve "İSTANBUL'DA NASIL SONUÇLANABİLİR?" bölümü teknik bölümün başına taşındı.
2. Bağlanan üyeler yalnız Balkan, yalnız Kırım ve iki kapı olarak ayrı satırlarda (gönderilen yama).
3. Yeni bölüm: GELİŞİM ALTERNATİFLERİ.
4. Her gün ve dönemde sekiz ayrık geçiş grubu; ölçülmeyen günlerin tarihi; EC46 ile ortak gün sayısı.
5. Eksik saatli üründe "0/7 bilinen" yerine "51 üyenin 0 tanesinde var, 7 tanesinde yok, 44 belirsiz".
6. Yeni girdide: noktaların kar gösteren üyesi ve yalnız o noktada kalanlar.

Örnek, 27 Aralık telefon özeti. Önce üç cümlenin ardından on bir satırlık ikinci özet vardı. Şimdi bütünü:

> Önümüzdeki 35 günde izlemeye alınmış aktif aday yok; 8–10 Ocak yalnız inceleme penceresi.
> Geçişten 6–48 saat sonra İstanbul'da soğuma GEFS 5/31, ECMWF IFS 2/50 üyede; aynı gün kar da gösteren GEFS 4, ECMWF IFS 2.
> En önemli belirsizlik eksik veri: birikimde ECMWF AIFS tüm üyeler belirsiz (51).

## 7. Neyle sınandı?

- **Gerçek, o anın verisi:** 27 Aralık 12.40 UTC. O gün indirilen veriden saat sabitlenerek kuruldu.
- **Gerçek, sonradan kurulmuş:** 26 Kasım 05.41 UTC. Yalnız o saate kadar yayımlanmış ham dosyalarla.
- **YAPAY:** üye sırası karışınca aynı sonuç, başka koşunun reddi, numarasız satırın reddi, sonraki günlerin öncü sayılmaması, eksik değerin karşı kanıt olmaması, ekilen farkın bulunması, fark yokken bunun söylenmesi.

Büyük ölçekli bağ gerçek veride kuruldu. Bu bağın *doğru ayrım yaptığı*, yani bilinen bir farkı bulup olmayanı bulmadığı, yalnız yapay veriyle sınanabildi. Gerçek havayla karşılaştırma yapılmadı.

## 8. Sınırlar

- Geçiş bir zaman sırasıdır; hava kütlesinin yolu izlenmedi.
- 35 günlük dizide günde bir an vardır; gün içindeki kısa olaylar görünmez.
- Üyeler bağımsız sayıldığı için ± gerçekte biraz daha geniş olabilir; birkaç üyelik grupta kendisi de güvenilir değildir.
- Soğuma ve kar aynı gün olabilir, aynı saat olmayabilir.
