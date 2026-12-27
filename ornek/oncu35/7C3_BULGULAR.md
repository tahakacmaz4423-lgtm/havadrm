# 7C.3 bulguları: öncü günlerde örnekleme ve kayma vadesi

28 Aralık 2026'da geliştirme dalında yapıldı. Yayına alınmadı; rapor, takip ve bildirim bu araca bağlı değil. Yeni hava verisi istenmedi. 7C.1 ve 7C.2'nin kodu ve çıktıları değişmedi.

## Sonuç

- **Hedef gün sızması doğrulandı ve ayrı hesapta kapatıldı.** 7C.1'de D−1 gününün Z500 ortalamasının sekizde biri hedef günün 00 UTC anından geliyor. Yapay sınamada hedef gün 400 m değişince eski ortalama 50 m oynuyor; 00 ve 12 UTC anlarıyla kurulan örnek ve grupları hiç değişmiyor.
- **Örneklemenin gerçek etkisi ölçülemedi.** Z500'ün ayrı anlarını taşıyan ham arşiv depoda yok. `ornek/gunluk35/ham/` yalnız dört İstanbul noktasını ve yüzey ile 850 hPa alanlarını içeriyor. 7C.1'in "1003 üye-günün 27'si" sayısı burada yinelenemedi.
- **Vade sayımının etkisi küçük.** Beş kayıtlı girdide günlük GEFS'te 341 üye-günün 0–7'si, 00 UTC serisinde 620'nin 1–3'ü grup değiştiriyor. Kaymayı çıkarmanın kendisi çok daha etkili: 35–53 ve 69–96.

Sayılar grubu değişen üye-gündür; olasılık ya da tahmin başarısı değildir.

## Vade: rapor günü ile koşu başlangıcı

| Girdi | Günlük GEFS: rapor / koşu / iki sayım farklı (341) | GEFS 00 UTC: rapor / koşu / iki sayım farklı (620) |
|---|---|---|
| 25 Kasım sabahı | 53 / 53 / 0 | 69 / 70 / 3 |
| 26 Kasım sabahı | 35 / 35 / 0 | 77 / 76 / 1 |
| 26 Aralık sabahı | 39 / 39 / 0 | 93 / 93 / 2 |
| 27 Aralık sabahı | 40 / 46 / 7 | 96 / 94 / 2 |
| 27 Aralık akşamı (canlı alındı) | 43 / 43 / 1 | 96 / 94 / 2 |

İlk iki sayı, o vadeyle kayma çıkarılınca kaymasız gruba göre değişen üye-gündür. Üçüncüsü iki vadenin birbirinden farklı grup verdiği üye-gündür. Sabah girdileri sonradan kuruldu.

- Vade, koşu başlangıcından örneğin ortasına geçen saattir: dört saatlik ortalamada 09, iki anlık örnekte 06, 00 UTC serisinde 00 UTC. Sabah raporunda günlük GEFS 18 UTC koşusundan geldiği için fark 1 gün değil 0,625 gündür. 7C.2 koşunun UTC gününü saydığı için 27 Aralık sabahında 10 bulmuştu; saatle sayınca 7.
- Tablonun ölçtüğü aralığın dışındaki günlere düzeltme uygulanmadı (günlük seride 62, 00 UTC serisinde 279 üye-gün). 7C.1 bunların bir bölümünde uç katsayıyı kullanıyor.
- Kayma tablosu 00 UTC anlarından ölçüldü; günlük seride ve iki anlık örnekte kullanımı yaklaşıktır. 00 UTC serisinin tablosu haftalıktır. İkisi de yalnız duyarlılık. IFS'in kayması ölçülmediği için boş kalır. EC46 bu hesaba girmez.

## İki anlık örnek

- `iki_z` yalnız Z500'ü, `iki` iki alanı da 00 ve 12 UTC anlarından okur. İki anın ortalamasıdır, tam gün değildir; normal tablosu ise günlük ortalamadandır, bu fark düzeltilmedi.
- Her an için geçerlilik, koşu ve adım denetlenir. An yoksa, yalnız başka koşuda varsa ya da iki kez yazılıysa gün ölçülemez; ara hesapla doldurulmaz. Bir anı eksik üye bütün örneklerden birlikte çıkar.
- **Düzeltme:** 7C.2 bulgularında `z500_d` "adım" diye yazılı. `arsiv.py`'ye göre bu dizi dönem uzunluğudur (12 ya da 24 saat). Adım, `z500_t` eksi `z500_r` ile bulunur.
- **396. saat.** Bugünkü indirme planıyla kurulan yapay arşivde 26 Aralık 00 UTC koşusunun Z500 için son 12 UTC adımı 396. T850'de 828'e kadar sürüyor. İki anlık örnekte son ölçülebilen hedef gün 12 Ocak; 13–30 Ocak "12 UTC anı arşivde yok" diye kalır. Bu, indirme adımının sonucudur; kaynakta 12 UTC olmadığını göstermez. 7C.2'nin 00 UTC izlemesine dokunulmadı.
- Z500'ün yalnız 24 saatte bir indiği uzak günlerde sızma payı sekizde üçe çıkar.

## Gerçek etkiyi ölçmek için

Üretim makinesinde önbellekteki `arsiv_gfs05_*.npz` ya da `arsiv_ecmwf_ifs025_*.npz` dosyasının bir kopyası yeter. Araç onu yalnız okur; örnekleme ve kayma etkisini ayrı satırlarda verir.

```
python -m araclar.oncu35 --kup arsiv_gfs05_….npz --model gfs05 --bugun 2026-12-28
python -m araclar.oncu35 --girdi ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json
python -m pytest -q tests/test_oncu35.py
```

## Kontroller

- 28 yeni test ağ kullanmadan geçti; 10 bilinçli bozmanın 10'u yakalandı (koşu karışması, yanlış saat, hedef günü okuma, ters işaret, tablo dışına uzatma ve benzerleri).
- Yapay arşivde dört saatlik hesap, üretimin kendi okuma ve yazma yoluyla her gün birebir aynı değeri veriyor.
- `havadrm/` içinde hiçbir dosya değişmedi; hiçbir dosya yeni aracı çağırmıyor.

## Sınırlar

Beş girdi iki kısa kış döneminden geliyor, genellenemez. Yapay arşivdeki değişen üye sayıları yöntemi sınar, gerçek hava için bir büyüklük vermez. Tahmin başarısı ölçülmedi.
