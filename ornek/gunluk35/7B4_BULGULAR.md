# 7B.4 · Kısa meteorolojik değerlendirme: önce ve sonra

Önce = `4441173` (7B.3), sonra = bu sürüm. `YAPAY` yazmayan her sayı kayıtlı gerçek model verisindendir. Sayılar model üyesidir, olasılık değildir. Havanın gerçekte nasıl olduğuna bakılmadı; isabet hakkında sonuç çıkmaz.

## 1. Kısa sonuç

- Rapor her gün, dönem ve olay penceresi için aynı yapıyı kuruyor: en iyi desteklenen açıklama, karşı senaryo, ikisini ayıran ölçü, sonraki ölçüm, eksik veri.
- Değerlendirme telefon özetinin hemen altında; uzun teknik döküm sonra geliyor. Metin ile JSON aynı yapıyı (`gelisim.sentez35`) okuyor.
- Kar değerleri, adaylar, puanlar, takip kararları, bildirim ve 742 isteklik liste değişmedi. JSON'da yalnız `gelisim.ozet` ve `gelisim.sentez35` farklı.

## 2. KONTROL.txt

| Denetim | Sonuç |
|---|---|
| 2 Aralık kar eşiği | GEFS 3/31, IFS 21/50. Çatalca çıkınca 2/31 ve 7/50; fark 32,3 puandan 7,5'e iniyor. Merkezde 2/31 ve 3/50 |
| 9 Ocak kar eşiği | GEFS 8/31, IFS 3/50. Hangi nokta çıkarsa çıksın fark GEFS yönünde 16,6–21,8 puan |
| 9 Ocak, merkez | ≥1 mm yağış 17/31 ve 28/50; soğuk saate denk gelen yağış 6/31 ve 1/50; faz koşuluna uyan yağış 4/31 ve 1/50 |
| 21–27 Ocak | GEFS soğuma bağı 5/31 (1 belirsiz) → 13/31; soğuma gününde kar 2 → 7 üye; bütün dönemde kar 10 → 11 |
| Hazır adım tek başına | 763 Python testi, dört ekran |

## 3. Fizik denetiminde bulunanlar

1. **8 Ocak farkı da tek noktadanmış.** Hazır adım yalnız öne çıkan günü sınıyordu. Bütün günler sınanınca 1, 2 ve 3 Aralık'ta farkı Çatalca'nın, 8 Ocak'ta Şile'nin taşıdığı görüldü. 9 Ocak ile 8 Aralık'taki farklar ise sürüyor; 8 Aralık'ta yön ters.
2. **GEFS'te merkez ile Sancaktepe aynı hücre.** İki nokta 0,5° ızgarada 41,0° K – 29,0° D değerinden okunuyor. Tek tek çıkarmak bu hücreye bağımlılığı gösteremiyordu; artık birlikte de çıkarılıyorlar.
3. **−8 °C kar şartı değil.** 27 Aralık 15.40 örneğinde kar gösteren 14 GEFS üyesinin 6'sı, 6 IFS üyesinin 4'ü, 5 GEM üyesinin 1'i −8 °C'ye hiç inmiyor. Rapor bu sayıyı yazıyor.
4. **Faz ölçüsü bağımsız kanıt değil.** Kar hesabının girdisi olduğu için kar üyelerini zaten ayırır; rapor bunu söylüyor.
5. **"Yağmur" denmiyor.** Kar eşiğini geçmeyen yağışlı üye "karsız yağış"tır; eşik altında kar ya da karla karışık yağmur da olabilir.
6. **Batı Rusya soğuğu yalnız bir pencerede ortak.** 2–8 Aralık'ta geçişten önceki iki günde iki model de −2,1 °C (GEFS 13/14, IFS 12/14 üye). Ocak penceresinde GEFS günlük değeri, IFS hareket farkını verdiği için ortaklık kurulmuyor.
7. **AIFS ikinci oy sayılmıyor.** ECMWF ailesi tek ürünle konuşuyor.

8. **İlk canlı rapor (27 Aralık 21.48).** `ornek/gunluk35_canli`. 8 Ocak'ta kar eşiği GEFS 6/31, IFS 2/50; fark hiçbir noktaya bağlı değil. Merkezdeki yağış, soğuk saat yağışı ve faz ölçüleri iki modelde yakın, bu yüzden rapor "farkın kaynağı bu kayıttan söylenemiyor" diyor. Pencerede iki aile aynı sonucu gösterdiği için bu fark ilk metinde hiç yazılmamıştı; düzeltildi.

## 4. Aynı girdide önceki ve sonraki özet

26 Kasım (gerçek çift):

- Önce: `En önemli belirsizlik: GEFS ile ECMWF IFS 2 Aralık gününde yerel karda ayrışıyor (3/31 ve 21/50 üye).`
- Sonra: `Yorumu değiştirecek ölçüm: Çatalca / Arnavutköy dışındaki noktalarda kar eşiği; 2 Aralık için şimdi GEFS 2/31, ECMWF IFS 7/50.`

27 Aralık 15.40:

- Önce: `En önemli belirsizlik eksik veri: birikimde ECMWF AIFS tüm üyeler belirsiz (51).`
- Sonra: `Gerekçe: ölçülen ailelerde öne çıkan sonuç karsız yağış; en az bir noktada kar eşiği GEFS 14/31, ECMWF IFS 6/50, GEM 5/21; GEFS içinde kar eşiği buna yakın.`

Dünden bugüne değişim özetten değerlendirme bölümüne indi; her gün yeniden kurulan yapıya yazılmıyor, `revizyon35`ten okunuyor.

## 5. Yorumu değiştiren karşı örnekler

`tests/test_sentez35_yorum.py`; elle kurulanlar YAPAY.

| Durum | Yorum | Karşı örnek |
|---|---|---|
| İki aile karsız yağışta | ortak açıklama | IFS'te 36/50 kar: ayrışma, kazanan yok |
| Yalnız GEFS | tek aile, ikinci aile isteniyor | GEM eklenince ortak |
| AIFS IFS'e ters | açıklama değişmiyor, aile içi ayrılık yazılıyor | IFS yoksa aile AIFS ile konuşuyor, ayrışma |
| 14/30 – 14/30 | açıklama seçilmiyor | IFS 38/50 ayırınca seçiliyor, GEFS'teki eşitlik yazılı kalıyor |
| 23 saatlik gün | yetersiz | 24 saat olunca "yağışsız" |
| Yinelenen üye numarası, üç günlük koşu, kesimden sonraki yayın | o ürün kullanılmıyor | düzgün satırda kullanılıyor |
| Farkı tek nokta taşıyor | "İstanbul geneline yaymıyorum" | merkez de gösterince fark sürüyor |
| Farkı ortak GEFS hücresi taşıyor | duyarlı | Şile de gösterince değil |
| Soğuma modellerde ters yönde | ölçü ayırıcı sayılmıyor | aynı yönde olunca sayılıyor |
| Karlı üye 4 | "az üye" | 5 üye olunca karşılaştırılıyor |
| Uzak göstergeler tersine çevriliyor | hiçbir yorum değişmiyor | IFS yerel satırı değişince değişiyor |

## 6. Yayında bulunan hata

İlk canlı kayıt depodan geri okununca "tutarsız" sayıldı. Depo belgenin alanlarını başka sırayla döndürüyor; kaydın bütünlük özeti ise alan sırasına bağlıydı. Düzeltilmeseydi geçmiş ertesi güne hiç taşınmayacaktı. Önceki taşıma provaları dosyayı olduğu gibi kopyaladığı için bunu göstermedi. Özet artık sıradan ve `1` / `1.0` yazımından bağımsız; içerik değişirse kayıt yine reddediliyor. Canlı kayıt yenilendi ve depodan geri okunarak yüklendi.

## 7. Sınırlar

- Doğrulanmış geçmiş yok; hangi ailenin daha iyi bildiği söylenmiyor, yüzde verilmiyor.
- Nokta değerleri 7B.2'den beri kaydediliyor. Daha eski girdilerde nokta denetimi atlanıyor ve bu yazılıyor.
- 0,25°–0,5° ızgara İstanbul'un deniz etkisini ve tepelerini çözmez. Aynı gün içindeki ölçüler aynı saate bağlanamıyor; rapor bunu üç ayrı üye grubu olarak veriyor.
- Beş üyelik alt sınır ve farkın hatanın iki katı olması koşulu anlatım sınırlarıdır; eşik ya da karar değildir.
- 15. günden sonra günlük değer yalnız GEFS'ten geliyor. Son dönem 33. günde kesildiği için açıklama seçilmiyor.
