# 7C.1 bulguları: atmosferik senaryolar

27 Aralık 2026'da geliştirme dalında yapıldı. Yayına alınmadı; hiçbir rapor, takip kaydı ya da bildirim bu araca bağlı değil. 7B.5 veri paylaşımı kapalı. Yeni ağ isteği yok.

## Sonuç

- Araç, üyeleri İstanbul'daki sonucu görmeden iki öncü günün havasına göre gruplar; kar sonucu sonra bağlanır. Hazır kodun iki örnek metni birebir üretildi.
- **8 Ocak (27 Aralık akşamı girdisi):** GEFS ile IFS sıcaklıkta ayrılıyor, yükseklikte değil. 6–7 Ocak'ta Balkanlar'ı iki gün de normalden serin gösterenler GEFS'te 31 üyeden 17'si, IFS'te 50 üyeden 10'u. Bu ayrılık GEFS'in bilinen kayması çıkarılınca da sürüyor.
- **2 Aralık (26 Kasım sabahı, sonradan kurulan girdi):** ayrılık yükseklikte (30/31 ile 36/50). Kayma çıkarılınca 28/31 oluyor ve fark yazım sınırının altına iniyor; iki modelin havayı gerçekten ayrı gördüğü bundan çıkarılamaz.
- "Serin ve düşük" grup karı ne gerektiriyor ne dışlıyor: 8 Ocak'ta GEFS'te bu gruptaki 15 üyenin 11'inde kar eşiği geçilmiyor, grubun dışındaki 2 üyede geçiliyor.
- Tahmin başarısı bilinmiyor. Hava gözlemiyle karşılaştırma yapılmadı.

## Girdi zinciri

Kayıtlı işlenmiş ham dizilerden (27 Aralık 12.40 UTC), projenin sapma işlevleri kullanılmadan yeniden hesaplandı: Balkan T850 ve Türkiye–Balkan Z500, GEFS 16 gün, IFS 15 gün, 35 günlük GEFS 31 gün, bütün üyeler. En büyük fark yazım yuvarlamasının yarım adımı (0,05 °C ve 0,5 m). İşaret, birim ve üye sırası doğru: eksi sapma serin ve alçak demek.

Eşdeğer olmayan yerler:

| | GEFS ve IFS günlük | GEFS 00 UTC (35 gün) |
|---|---|---|
| Örnekleme | İstanbul gününün 00, 06, 12, 18 UTC ortalaması | günde bir an, İstanbul 03.00 |
| Normal | desen.json: günlük ortalama, 21 günlük pencere | hareket.json: yedi günlük ortalamadan |

1. **İki normal tablosu ayrı.** İkisi de NCEP/NCAR 1991–2020 ama yıl boyunca 0,24 °C'ye ve 5,6 m'ye kadar ayrılıyor. Öteki tabloyla üye-günlerin %0,5–5'i grup değiştirirdi.
2. **Z500 günlük ortalamasının yarısı ara hesap.** Kaynakta 12 saatte bir değer var; 06 ve 18 UTC komşu iki andan hesaplanıyor. Bu yüzden öncü ikinci günün Z500'ünde hedef günün 00 UTC anının sekizde bir payı var. Yalnız gerçek anlarla (00 ve 12 UTC) 1003 üye-günün 27'si grup değiştirirdi. Hedef günün yerel sonucu gruba girmiyor.
3. **GEFS'in vadeyle büyüyen kayması çıkarılmamış.** Projenin kendi ölçümüne göre 6–14. günlerde yaklaşık 0,4–0,8 °C soğuk ve 6–9 m alçak. Çıkarılsa ölçülebilen üye-günlerin %10–16'sı grup değiştirirdi. IFS'in kayması ölçülmedi. Kayma 00 UTC anlarından ölçüldü; günlük ortalamaya uygulanması yaklaşıktır.
4. Değerler 0,1 °C ve 1 m'ye yuvarlı kayıtlı. Yuvarlanınca sıfır olan üye "işareti değişen ya da sıfır" grubunda kalır.

Gruplar bu düzeltmelerle değiştirilmedi; etkisi teknik ekte her gün için yazıyor.

## Ne eklendi

- `havadrm/analysis/senaryo35.py`, `araclar/senaryo35.py`: 1–10. günler tek tek, sonra 11–17, 18–24, 25–31, 32–35. Her aralıkta ölçülen ve nedeniyle ölçülemeyen günler. Açık adaylar ile inceleme aralığı ayrı; kapanmış kayıt olay diye anlatılmıyor.
- **İki model** yalnız günlük serilerde ve aynı tarihte karşılaştırılır; sıcaklık ve yükseklik ayrı sayılır, ikisi de yazılır.
- **"Ayrılıyor" sınırı.** Projenin 10 puanlık anlatım sınırı 31 ve 50 üyede rastlantı büyüklüğünde: 23/31 ile 31/50 ayrılık sayılıyordu. Projedeki iki standart hata koşulu da eklendi. Üyeler bağımsız sayıldığı için kaba bir süzgeçtir, sınanmadı.
- **Tek nokta duyarlılığı.** Örnek: 8 Ocak'ta IFS'in serin ve düşük grubundaki tek kar üyesi yalnız Şile'den geliyor. GEFS'te merkez ile Sancaktepe aynı model hücresi olduğu için birlikte de çıkarılıyor.
- **Dünden fark** yalnız aynı hedef gün, aynı ürün, eşit üye sayısı ve daha yeni koşuda, grup büyüklüğü olarak. Üye eşleştirilmez, eksik kapsam azalma sayılmaz. Tek aileyle ölçülen günlerde yön yazılmaz.
- **Telefon örneği** en çok üç cümle. Tarih sonuca bakılmadan seçilir: inceleme aralığının, yoksa en yakın açık adayın, iki modelin birlikte ölçüldüğü ilk günü.

## Örnekler

| Girdi | Dosya |
|---|---|
| 26 Kasım sabahı, 25 Kasım'a göre (sonradan kuruldu) | `kasim_2026-11-26.txt` |
| 27 Aralık sabahı, 26 Aralık'a göre (sonradan kuruldu) | `aralik_2026-12-27_sabah.txt` |
| 27 Aralık akşamı (canlı alındı), 26 Aralık'a göre (sonradan kuruldu) | `aralik_2026-12-27_aksam.txt` |

2 Aralık'ta GEFS 00 UTC serisinin aynı koşudan İstanbul kaydı yok; o sonuç "bilinmiyor" yazıyor.

## Kontroller

- 970 Python testi (868 eski, 30 hazır, 72 yeni) ve 5 ekran betiği temiz klasörde, ağ kapalı geçti.
- 16 bilinçli bozmanın 16'sı testlerce yakalandı: yanlış işaret, gün kayması, koşu karışması, ters düzeltme ve benzerleri.
- `f490598`'den beri `havadrm/` içinde değişen eski dosya yok, yalnız iki yeni dosya eklendi. Haritalar, ekranlar, takip ve bildirim kodu aynı dosyalar.
- 27 Aralık 12.40 UTC kayıtlarıyla `f490598` ve bu dal aynı 14 deneme belgesini üretti. Ana raporun 6 belgesi ve bildirim kararı da paylaşım koşulları arasında aynı.

## Sınırlar

- Uzak dönem: günlük seriler 14. ya da 15. günde bitiyor. Sonrası yalnız GEFS olduğu için senaryo anlatılmıyor. 1. gün ve 35. gün ölçülemiyor.
- 850 hPa ve 500 hPa sapması blokaj, soğuk hava taşınımı, kar ya da neden göstermez. Dört nokta bütün şehir değildir.
- Girdilerden dördü sonradan kuruldu; biri canlı. Beş girdi iki kısa dönemden geldiği için genelleme yapılamaz.
- Kayıtlı provada bazı uzun yanıtlar kopyaydı, ana raporun SSW senaryoları eksikti, radar bölümü yoktu (7B.5 sınırları). Harita çıktısı ayrıca yeniden üretilip karşılaştırılmadı.
- 28 Aralık sabah raporunun kontrolü bu işin parçası değildir.

## Tekrarlama

```
python -m pytest -q tests/test_dallar35.py tests/test_senaryo35.py
python -m araclar.dallar35_prova ornek/gunluk35_cift/kasim/2026-11-26_0541Z.girdi.json --gun 2026-12-02
python -m araclar.dallar35_prova ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --gun 2027-01-08
python -m araclar.senaryo35 ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json --dun ornek/gunluk35_cift/aralik/2026-12-26_0541Z.girdi.json
```

`--telefon` yalnız kısa örneği, `--json` bütün günleri verir. Ham diziyle yapılan zincir hesabı ve kayıtlı prova, ham kayıt paylaşılmadığı için yalnız bu depodan yinelenemez.
