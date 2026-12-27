"""35 günlük günlük analizin geriye dönük sınavı: seçilen sabahları (08:41 İstanbul) o ana kadar yayımlanmış ham dosyalarla yeniden kurar.

  python -W ignore araclar/gunluk35_prova.py KLASÖR GÜN [GÜN ...]      # günler sırayla; her biri ayrı süreç
  python -W ignore araclar/gunluk35_prova.py tasima KLASÖR GÜN1 GÜN2      # yerel prova: her gün boş bir klasörde çalışır, aralarında yalnız saklanan kayıt taşınır

Yalnız yayımlanma saati dosyanın kendisinden okunabilen kaynaklar açıktır: ECMWF IFS ENS ve GEFS ham GRIB arşivi (Last-Modified) ile EC46'nın
Open-Meteo kopyası (created_at). Veri kesim anından sonra yayımlanmış dosya yok sayılır. Yayın saati kanıtlanamayan ya da yalnız son hâlini sunan
kaynaklar (GEM, AIFS, AO/NAO, MJO, kutup rüzgarı, deniz sıcaklığı, saatlik model, havalimanı, SSW ölçümü, aylık göstergeler) kapatılır ve raporda eksik görünür.
Sonuç gerçek veriyle kurulmuş bir yeniden canlandırmadır; o sabah üretilmiş kayıt değildir. Haber göndermez, uygulama belgesi yayımlamaz.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SAAT = "05:41:00+00:00"                   # sabah raporunun kayıtlı saati: 08:41 İstanbul


def bir(klasor: str, gun: str, tasinan: str | None = None) -> None:
    os.environ["HAVADRM_SIMDI"] = f"{gun}T{SAAT}"
    os.environ["HAVADRM_GUNLUK35_NOT"] = "o sabahın kesim anına kadar yayımlanmış ham model dosyalarından sonradan kuruldu; o gün üretilmiş rapor değildir."
    if tasinan:                                                    # taşıma provası sabah görevinin yolunu izler; sonradan kurulan raporların ayrı klasörünü değil
        os.environ.pop("HAVADRM_GUNLUK35_NOT")
    sys.path.insert(0, str(KOK))
    from havadrm import app_data, kaynak, net
    from havadrm.analysis import anomali, destek, diyagram, jet, karne, profil, uzman  # noqa: F401  kapatılacak işlevler yüklensin
    from havadrm.config import simdi
    from havadrm.net import FetchError
    from havadrm.sources import arsiv, hourly, om
    kesim, yayin = simdi(), {}

    def kapali(*a, **k):
        raise FetchError("geçmiş saatteki hâli kanıtlanamıyor, kapatıldı")
    for ad, m in list(sys.modules.items()):
        if ad.startswith("havadrm"):
            for f in ("fetch_json", "fetch_text"):
                if hasattr(m, f):
                    setattr(m, f, kapali)
    om.kosu = lambda model: {"baslangic": None, "yayin": None}
    om.series = hourly.open_meteo = karne.observed = karne.havalimani = profil.load = kapali
    anomali.points, anomali.build, diyagram.build = (lambda: ()), kapali, kapali          # harita ve diyagram bu sınavda gerekmez
    arsiv.GLOBAL = ()
    app_data.src.open_meteo = kapali

    asil = arsiv._get

    def get(url, rng=None, head=False):                           # kesimden sonra yayımlanan dosya o sabah yoktu
        r = asil(url, rng, head)
        t = net._zaman(r) if r is not None else None
        if t is None or datetime.fromisoformat(t) > kesim:
            return None
        for ad, parca in (("35 günlük GEFS koşusu", ".f840"), ("ECMWF topluluğu, erken sistem desteği", "-enfo-ef")):
            if parca in url:
                yayin[ad] = max(yayin.get(ad, t), t)
        return r
    arsiv._get = get
    fs = om._fs()

    class Dosya:                                                   # EC46 koşusu yalnız kesimden önce oluşturulduysa görünür
        def exists(self, p):
            if not fs.exists(p):
                return False
            m = json.loads(fs.cat_file((p if p.endswith("meta.json") else p.rstrip("/") + "/meta.json")))
            return datetime.fromisoformat(m["created_at"].replace("Z", "+00:00")) <= kesim

        def __getattr__(self, ad):
            return getattr(fs, ad)
    asil_ac = om._open
    om._fs = lambda: Dosya()

    def ac(p):
        import omfiles
        return omfiles.OmFileReader.from_fsspec(fs, f"{om.BUCKET}/{p}")
    om._open = ac if asil_ac else asil_ac
    yaz = kaynak.yaz

    def kayit(ad, durum, **k):                                     # kaynak kaydında yayın saati yoksa dosyadan okunan saat yazılır
        if k.get("yayin") is None and ad in yayin:
            k["yayin"] = yayin[ad]
        return yaz(ad, durum, **k)
    kaynak.yaz = kayit
    net.CACHE_DIR = KOK / ".cache/gunluk35/onbellek" / gun
    net.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ham = net.CACHE_DIR / "cikti"
    onceki = Path(tasinan or klasor + "/x").with_name("uygulama_gecmisi.jsonl") if klasor != "-" else None          # takip kaydı günden güne taşınır, kimlik değişmez
    if onceki and not onceki.exists():
        onceki.parent.mkdir(parents=True, exist_ok=True)
        onceki.write_text("")
    t = time.time()
    ek = {"gunluk35": klasor, "gunluk35_gecmis": tasinan} if klasor != "-" else {}
    r = app_data.build("kar", str(ham), str(onceki) if onceki else None, arsivle=False, **ek)
    if onceki and (ham / "history.json").exists():
        X = [x for x in onceki.read_text().splitlines() if json.loads(x)["data"]["date"] != gun]
        onceki.write_text("\n".join([*X, json.dumps({"data": json.loads((ham / "history.json").read_text())}, ensure_ascii=False)]) + "\n")
    print("bildirim kararı (gönderilmedi):", r["bildirim"])
    if tasinan:
        Path(tasinan).with_name("sonuc.json").write_text(json.dumps(r["gunluk35"], ensure_ascii=False))
    print(gun, round(time.time() - t), "sn; alınamayan:", r["errors"], "\n  ", r.get("gunluk35"), flush=True)


def tasima(kok: str, *gunler: str) -> None:
    """Depo yerine tek dosya: satır dökümü olarak okunur, yalnız çalıştırmanın verdiği belgeyle yazılır. Son gün üçüncü bir boş klasörde yinelenir."""
    k = Path(kok).resolve()
    k.mkdir(parents=True)                                           # dolu klasörde prova yapılmaz
    depo = k / "depo.jsonl"
    depo.write_text("")
    for i, g in enumerate([*sorted(gunler), max(gunler)], 1):
        subprocess.run([sys.executable, "-W", "ignore", __file__, "bir", str(k / f"makine{i}"), g, str(depo)], cwd=KOK, check=True)
        r = json.loads((k / "sonuc.json").read_text())
        print(f"makine{i}, {g}: {r['durum']}; kayıt {r['tasima']['hal']} {r['tasima']['gun']}", flush=True)
        if r["belge"]:
            depo.write_text(json.dumps({"id": "gecmis", "data": json.loads(Path(r["belge"]["file_path"]).read_text())}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "bir":
        bir(*sys.argv[2:5])
    elif sys.argv[1] == "tasima":
        tasima(*sys.argv[2:])
    else:
        for g in sorted(sys.argv[2:]):
            subprocess.run([sys.executable, "-W", "ignore", __file__, "bir", sys.argv[1], g], cwd=KOK, check=True)
