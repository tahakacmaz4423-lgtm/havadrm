# 7L yayınından geri dönüş (31 Aralık 2026)

Bu klasördeki altı dosya, yayından önce canlı sayfada duran dosyalardır (sayfa sürümü 1798397391-ede3). `app.js`in bu hâli başka hiçbir kayıtta yoktur.
Yayından sonraki sürüm 1798698339-c523. Radar, radar arşivi, geçmiş ve ana kar raporu bu yayında değişmedi; geri dönüşte de dokunulmaz.

## A. Yalnız ayrıntılı analiz sorunluysa
Sabah görevinden 6B çıkarılır. Hemen kapatmak için `gunluk35/isaret` ve `gunluk35/motor` güncel sürümleriyle silinir; ekran sabah raporuna döner. `durum`, `motor_hafiza`, `arsiv` ve `arsiv/gun` silinmez.

## B. Sabah görevi eskiye dönecekse
6B çıkarılır, 6A ve 8 aşağıdaki eski metinle değiştirilir. Veri dönüşümü gerekmez.

```
6A. 35 günlük deneme raporu. 1–6. adımlar bittikten sonra başlar ve onlardan ayrıdır: burada ne olursa olsun ana belgelere dokunma, bildirim gönderme (6. adımdaki arıza bildirimi dahil) ve 7. adımı bekletme.
   a. "gunluk35" koleksiyonunu db_list ile as_file:true ve limit:1000 vererek listele, kaydedilen dosyanın yolunu not et. Liste alınamazsa ya da count 0 ise bu adımı bırak.
   b. Şu komutu Bash aracıyla run_in_background:true ve timeout:1200000 vererek çalıştır (<HISTORY> 2. adımdaki history dosyası, <DEPO> a'daki dosya):
      cd /home/user/havadrm && SHA=70ee97e5fe58322fe2172dc4f9d1daad31446dad && git fetch -q origin claude/magical-sagan-25orad && { [ -d ../havadrm35 ] || git worktree add -q --detach ../havadrm35 $SHA; } && cd ../havadrm35 && git checkout -q --detach $SHA && python3 -m venv --system-site-packages .venv && .venv/bin/pip install -q -r requirements.txt && .venv/bin/python -m havadrm gunluk35-yayin --gecmis <HISTORY> --depo <DEPO> --cikti /home/user/havadrm/uygulama_veri/deneme35
      "nobet" doluysa bitmesini bekleme, 7. adıma geç ve c'yi komut bitince yap. "nobet" boşsa bitmesini bekle.
   c. Çıktıdaki "files" boşsa hiçbir şey yazma ("durum" nedenini söyler; bugünün raporu zaten yayındaysa bu normaldir). Doluysa ve bütün path değerleri "gunluk35/" ile başlıyorsa hepsini TEK db_write_files çağrısıyla, her birinin op, path ve file_path değerini ve varsa ifVersion değerini aynen vererek yaz (shared_live 4. adımdaki gibi). ifVersion'ı olmayan belgeye sonradan ifVersion ekleme. "version_mismatch" gelirse yeniden deneme, üzerine yazma, bırak.
```

```
8. Tek cümleyle bitir: rapor yazıldı mı, bildirim gönderildi mi, nöbet tutuldu mu, 35 günlük deneme raporu yazıldı mı, hangi kaynaklar alınamadı.
```

## C. Sayfa eskiye dönecekse
Buradaki altı dosya yama (patch) olarak yayımlanır; aynı çağrıda şu 13 dosya çıkarılır: ekran35.js, erken7k.css, erken7k.js, hm.css, hm_7j.js, hm_7k.js, hm_cekirdek.js, hm_ekran.js, hm_katman.js, hm_kaynak.js, hm_yorum.js, hm_yz.js, hm_zemin.js.
Sonuç 16 dosya olmalıdır. Veritabanına dokunmak gerekmez: eski sayfa yalnız `gunluk35/rapor` okur.
