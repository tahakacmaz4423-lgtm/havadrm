# 7B.3 · Dünden bugüne ne değişti: önce ve sonra

Önce = `1ddfae2` (7B.2), sonra = bu sürüm. `YAPAY` yazmayan her sayı kayıtlı gerçek model verisindendir. Sayılar model üyesidir, olasılık değildir. Havanın gerçekte nasıl olduğuna bakılmadı; isabet hakkında sonuç çıkmaz.

## 1. Kısa sonuç

- Rapor iki soruyu ayrı yanıtlıyor: aynı tarihlerde üye dağılımı nasıl değişti, aynı kimlikli sistem ne oldu?
- Eski DÜNDEN FARK bölümü iki ayrı günün zirvesini çıkarıp yön üretiyordu. Artık tarih kayması yazıyor ve her günü kendi içinde karşılaştırıyor.
- Dünkü raporun "yarın yeniden ölçülecek" dediği işaret, sıralamadan düşse de ertesi gün bildiriliyor. İki gerçek ardışık çiftte denendi.
- Geçmiş kaydı düz yazılsaydı iki tam günde depo sınırını aşacaktı. Kayıpsız sıkıştırma eklendi.
- Uygulama belgeleri, kar değerleri, adaylar, puanlar, bildirim ve istek listesi eski sürümle aynı.

## 2. KONTROL.txt

Paketteki sayıların hepsi çıktı.

| Denetim | Sonuç |
|---|---|
| Batı Rusya sıcaklığı, 2–8 Aralık | GEFS −2,074 °C (13/14 aynı yönde), IFS −2,098 °C (12/14) |
| İskandinavya yüksekliği | GEFS +66,75 m, IFS +15,55 m |
| Rastlantı, geçişten önceki iki gün | GEFS 2–8 Aralık 6/300, IFS 10/300; GEFS 8–10 Ocak 56/300, 21–27 Ocak 0/300. Hepsinde 300 deneme geçerli |
| Tek üyeli IFS, 8 Ocak | önce 0,0 ve 300/300; sonra "ölçülemedi" |
| 25 → 26 Kasım, 2–8 Aralık | GEFS kar 4/31 → 13/31; 2 Aralık 2 → 3, 8 Aralık 1 → 7. IFS kar 25/50 → 28/50, bağ 13/50 (6 belirsiz) → 14/50 (2 belirsiz), yönü belirsiz |
| 26 → 27 Aralık, 21–27 Ocak | GEFS bağ 5/31 (1 belirsiz) → 13/31; yalnız Balkan 2 → 5, yalnız Kırım 1 → 3, iki kapı 2 → 5; kar 10/31 → 11/31 |
| Hazır adım tek başına | 706 Python testi, dört ekran |

## 3. Aynı girdide eski ve yeni metin

26 Kasım, kayıt 1, GEFS kar göstergesi:

- Önce: `kar 2/31 (2 Aralık) → 7/31 (8 Aralık)`
- Sonra: `kar en yüksek günü 2 Aralık → 8 Aralık, 6 gün ileri (aynı günler: 2 Aralık 2/31 → 3/31, 8 Aralık 1/31 → 7/31)`

Telefon özetinin ikinci cümlesi, yalnız iki sabahın kaydı varsa ve fark eksik üyelere rağmen 10 puanı geçiyorsa değişimi söylüyor:

- 26 Kasım: `Dünden bugüne, aynı tarihlerde (2–8 Aralık): GEFS en az bir noktada kar eşiği 4/31 → 13/31.`
- 27 Aralık: `Dünden bugüne, aynı tarihlerde (7–9 Ocak): GEFS soğuma bağlantısı 0/31 → 6/31, en az bir noktada kar eşiği 4/31 → 10/31.`

Yerinden çıkan cümlenin sayıları teknik bölümde duruyor. 10 puan yeni bir eşik değil; raporun "benzer" dediği mevcut anlatım sınırı.

## 4. Sistemler (25 → 26 Kasım)

| Kayıt | Durum | Söylenen |
|---|---|---|
| 1 | iki gün de eşleşti | 1–7 → 2–8 Aralık, 1 gün ileri; 6 ortak gün; destek aynı; GEFS puanı 8 → 7 |
| 2 | iki gün de eşleşti | 5–11 → 8–14 Aralık, 3 gün ileri; 4 ortak gün; GEFS puanı 8 → 9 |
| 4 | yeni | yön yok |
| 3 | bugün ayrı eşleşmesi yok | yön yok |

Kesişen kayıtlar (1 ile 2: 8 Aralık; 1 ile 4: 2–6 Aralık; 2 ile 3: 9–14 Aralık) ortak günleriyle yazılıyor, toplanmıyor. 26–27 Aralık'ta takip kaydı yok; inceleme penceresi olay sayılmıyor. Kapanan, geri gelen ve yeniden eşleşen kayıt bu iki çiftte olmadığından YAPAY kayıtla sınandı.

Toplam ile bileşim ayrı: 8–14 Aralık'ta GEFS bağı 10/31 → 10/31 kaldı, yalnız Balkan 4 → 5, yalnız Kırım 2 → 1 oldu. Kapı sınırları, eksik üyenin alabileceği her değer tek tek denenerek doğrulandı (YAPAY, 400 rastgele durum).

## 5. Öncü işaretler

İki gerçek ardışık sabah kullanıldı; büyük ölçekli üye değerleri 05.41 UTC'de yayımlanmış ham dosyalardan kuruldu (`ornek/gunluk35_cift`). Her işaret iki koşuda aynı kaynaktan, aynı örneklemeyle ve aynı tarih penceresi için okunuyor.

| Çift | Dün izlenecek denen | Bugün ölçülen | Yönü aynı | ± aralığı örtüşmeyen | Bugün de ilk sırada | Büyüklüğü azalan |
|---|---|---|---|---|---|---|
| 25 → 26 Kasım | 12 | 12 | 10 | 4 | 3 | 11 |
| 26 → 27 Aralık | 1 | 1 | 1 | 0 | 1 | 0 |

27 Aralık'ta üç üye grubu ilk kez oluştu; işaretleri "dün bu grupta izlenecek işaret yoktu" diye ayrı yazılıyor.

Örnek, GEFS, 1–7 Aralık, soğumaya bağlanan grup: Britanya–Norveç yüksekliği +55 ± 33 m (6 üye) → +24 ± 21 m (15 üye), 7 işaret içinde 7. sırada. Öne geçen Batı Rusya sıcaklığı −1,2 ± 0,8 °C → −2,0 ± 0,8 °C.

Okurken dikkat: dünün işareti o günkü en büyük fark olduğu için seçildi. Böyle seçilen değerin ertesi gün küçülmesi, hava değişmese de beklenir. Üye grubu da değişiyor. Rapor bu yüzden neden söylemiyor.

## 6. Geçmiş kaydının boyutu

Depo bir belgede en çok 256 KiB (262.144 bayt) kabul ediyor. Kod 250.000 baytta duruyor.

| Durum | Bayt |
|---|---|
| Tam kaynaklı bir günün üye dilimi (27 Aralık 12.40 UTC), düz | 136.233 |
| İki günün dilimi, düz: sığmıyor | 272.466 |
| Aynı dilim sıkıştırılmış | 43.647 |
| 25–26 Kasım ve 26–27 Aralık kaydı, iki gün | 93.176 ve 85.874 |
| 60 günlük kayıt, 27 Aralık satırıyla (YAPAY tekrar) | 175.240 |
| 60 günlük kayıt, her gün dört takip kaydıyla (YAPAY tekrar) | 243.772 |

Sınır yine aşılırsa sırayla eski günlerin model değerleri, dünkü üye dilimi ve en eski günler bırakılır. Bugünün dilimi kalır; yarının karşılaştırması onu okur. Bozuk, yarım, eski biçimli ya da üye dilimi olmayan 14 kayıt türünde rapor yazılmaya devam ediyor ve ayrıntılı karşılaştırma yapmıyor.

## 7. Değişen ve değişmeyen

27 Aralık 12.40 UTC verisiyle uygulama dört kez çalıştırıldı: eski ve yeni kod, seçenek kapalı ve açık.

- Aynı kalan: uygulamanın altı belgesi (`snow`, `history`, `anomali`, `diyagram`, `gozlem`, `status_kar`), bildirim kararı (yok) ve istekler (742 istek, 719 farklı adres).
- Seçenek açıkken raporda değişen: `gelisim.revizyon35`. Dünkü kaydı olan örneklerde ayrıca `fark` ve `gelisim.ozet`.
- `gecmis.json` biçimi değişti; eski biçim okunuyor. 7B.2 kodu yeni dosyayı okumaya kalkarsa sıkışık değerleri çözemez. Seçenek kapalı ve canlı kayıt olmadığı için bugün etkisi yok.
- Paketteki `ornekleri_yenile.py` yalnız hazır adımda çalışır. Tamamlanan bölüm `fark` ve `ozet` alanlarını da değiştirdiğinden son sürümde bilerek durur.

## 8. Sınırlar

- Yalnız iki ardışık çift var ve ikisi de sonradan kuruldu. AIFS ve GEM o sabahlar için kanıtlanamadığından çiftlerde yok; tam kaynaklı ardışık çift henüz yok.
- 20. günden sonra üye üye yalnız GEFS ölçüyor. 28–31 Ocak'ta 30 ve 31 Ocak ölçülmüyor; dönem karşılaştırılmıyor.
- ± aralığı kaba bir belirsizliktir, istatistiksel sınama değildir. Birçok işaret aynı anda bakıldığı için bazıları rastlantıyla öne geçer.
- Alt ve üst sınırlar yalnız eksik verinin etkisini gösterir.
- Gerçekleşme yüzdesi verilmiyor; gözlemle kalibrasyon yok.
