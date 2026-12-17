# havadrm — İstanbul kar potansiyeli analizi

İstanbul için 35 günlük kar olasılığı üreten, nedenini açıklayan analiz uygulaması. MGM verisi kullanmaz;
büyük ölçekli atmosfer sinyallerini (AO, NAO, PNA, MJO, stratosferik polar vorteks) ECMWF ve GEFS ensemble
tahminleri ve ERA5 klimatolojisiyle birleştirir.

## Kurulum ve çalıştırma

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

İlk çalıştırmada ERA5 1991–2020 arşivi indirilir (1–2 dk) ve `.cache/` altında kalıcı olarak saklanır.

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
6. **Yedek klimatoloji:** ERA5 indirilemezse uygulama literatüre dayalı yaklaşık değerlere geçer ve bunu açıkça belirtir.

## Test

```bash
python -m pytest -q
```

## Yol haritası

- Diğer iller (konum listesi `havadrm/config.py` içinde)
- Ensemble sonuçlarını geçmiş tahminlerle doğrulayıp olasılıkları kalibre etmek
- Skandinav bloklanması ve EA/WR indeksleri
- Gerçek MJO dinamik tahmini (ECMWF/GEFS RMM)
