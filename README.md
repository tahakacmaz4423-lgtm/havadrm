# havadrm — İstanbul kar potansiyeli analizi

İstanbul için 35 günlük kar olasılığı üreten, nedenini açıklayan analiz uygulaması. MGM verisi kullanmaz;
büyük ölçekli atmosfer sinyallerini (AO, NAO, PNA, MJO, stratosferik polar vorteks) ECMWF ve GEFS ensemble
tahminleri ve ERA5 klimatolojisiyle birleştirir.

## Telefondan kullanım

Panel her 6 saatte bir GitHub Actions'ta otomatik üretilir ve şu adreste yayınlanır:
**https://tahakacmaz4423-lgtm.github.io/havadrm/**

Elle güncellemek için GitHub'da **Actions → Kar raporu (GitHub Pages) → Run workflow** düğmesini kullan.

## Kurulum ve çalıştırma (bilgisayar)

```bash
pip install -r requirements.txt
```

Web paneli (http://127.0.0.1:8000):

```bash
python -m havadrm sunucu
```

Terminal raporu:

```bash
python -m havadrm rapor
```

Statik site üretmek için (GitHub Pages'teki ile aynı):

```bash
python -m havadrm statik --cikti site
```

ERA5 1991–2020 kar günü listesi `havadrm/data/era5_istanbul_snow.json` dosyasında hazır gelir; indirme gerekmez.

## Veri kaynakları

| Sinyal | Kaynak | Kullanım |
|---|---|---|
| AO, NAO, PNA (gözlem) | NOAA CPC, CDAS günlük indeksleri | Güncel rejim |
| AO, NAO, PNA (tahmin) | NOAA CPC, GEFS 31 üye, 15 gün | Rejim olasılığı ve belirsizlik bandı |
| MJO | BoM Wheeler–Hendon RMM | Faz/genlik, 12 gün gecikmeli etki |
| Polar vorteks | GFS 10 hPa rüzgarı, 60°K'de 24 boylam (Open-Meteo) | SSW / zayıf vorteks tespiti |
| İstanbul ensemble | ECMWF IFS ENS 0.25° (51 üye) + NCEP GEFS 0.5° (31 üye) | Gün gün kar olasılığı |
| Karadeniz SST | Open-Meteo Marine | Deniz etkili kar kriteri |
| Klimatoloji | ERA5 1991–2020 (Open-Meteo arşivi) | Taban oran ve koşullu çarpanlar |
| Polar vorteks geometrisi | ECMWF ENS 10 hPa (15 gün) + GEFS 50 hPa (35 gün) jeopotansiyel | Bölünme / kayma / SSW olasılığı |
| Soğuk hava boşalması | Ensemble T850, 850 hPa rüzgarı, deniz seviyesi basıncı (Sibirya → Kırım/Balkan → Türkiye) | Sibirya atağı / kutup kaçağı, Türkiye'ye ulaşma olasılığı |
| Bloklama | Ensemble 500 hPa jeopotansiyel, 10–60°D | Tibaldi–Molteni blok olasılığı |

## Yöntem

1. **Olay tanımı:** İstanbul'daki 4 noktadan (merkez, Çatalca/Arnavutköy, Şile, Sancaktepe/Çekmeköy)
   herhangi birinde günlük kar ≥ 1 cm.
2. **Ensemble olasılığı:** Her üye ve her saat için kar miktarı, iki tahminin ortalamasıdır:
   - modelin kendi kar yağışı,
   - fiziksel faz tanısı: 850 hPa ≤ −3°C ve yüzey ıslak termometre (Stull 2011) ≤ 1°C iken düşen yağış.

   Ayrıca şunlar hesaplanır:
   - 850 hPa ≤ −5°C olasılığı,
   - yerde tutan kar (yüzey sıcaklığı ≤ 0.5°C),
   - 850 hPa rüzgar yönü,
   - deniz etkili kar koşulu: SST − T850 ≥ 13°C, rüzgar KKB–DKD sektöründe ve ≥ 5 m/s, günde ≥ 6 saat.
3. **Rejim olasılığı:** ERA5'ten hesaplanan mevsimsel taban oranı, geçmiş veriden çıkarılan çarpanlarla çarpılır:
   - AO/NAO: aynı gün,
   - MJO: fazdan 8–16 gün sonra.

   Örnek: "AO ≤ −1.5 iken İstanbul'da kar günü sıklığı normalin 2.3 katı (n=… gün)".
   GEFS indeks tahmininin ötesinde AO/NAO sıfıra doğru sönümlenir. MJO, tipik doğuya yayılım hızıyla ileri taşınır.
   SSW ve zayıf vorteks çarpanı (Baldwin & Dunkerton 2001; Domeisen vd. 2020) AO tahmin ufkunun ötesinde eklenir.
4. **Birleştirme:** `p = w·ensemble + (1−w)·rejim`.
   - `w`, 1. günde 0.97'dir ve 15. güne kadar 0.60'a iner.
   - 16–35. günlerde (yalnız GEFS) `w` 0.35'tir.
   - Ensemble ufkunun ötesinde yalnız rejim olasılığı kullanılır.
5. **Gerekçe:** Her gün için destekleyen (+) ve sınırlayan (−) etkenler Türkçe olarak yazılır.
6. **Kutup dinamiği:**
   - Polar vorteks: her üyede vorteks momentleri (Seviour vd. 2013). Merkez < 66°K ise kayma, en/boy oranı > 2.4 ise bölünme; 60°K zonal rüzgar < 0 ise SSW. Kaymanın yönü (Avrupa/Batı Rusya, Sibirya, Pasifik, Kanada) raporlanır.
   - Soğuk hava boşalması: kaynak (Sibirya, Urallar, Barents, Batı Rusya) → kapı (Kırım KD kapısı, Balkan kapısı) → hedef (İstanbul/Ankara 850 hPa). KD kapısı + Sibirya yüksek basıncı batı uzantısı ≥ 1035 hPa = Sibirya atağı; Balkan kapısı = kutup kaçağı.
   - Bloklama: Tibaldi–Molteni ölçütü, 10–60°D; Hovmöller diyagramıyla bloğun hareketi izlenir.
7. **Yedek klimatoloji:** ERA5 indirilemezse uygulama literatüre dayalı yaklaşık değerlere geçer ve bunu açıkça belirtir.

## Test

```bash
python -m pytest -q
```

## Yol haritası

- Diğer iller (konum listesi `havadrm/config.py` içinde)
- Ensemble sonuçlarını geçmiş tahminlerle doğrulayıp olasılıkları kalibre etmek
- EA/WR indeksi ve bloklama/boşalma sinyallerinin ERA5 ile geçmiş kar olaylarına karşı doğrulanması
- Gerçek MJO dinamik tahmini (ECMWF/GEFS RMM)
