"""7B.5 | İki raporun ortak veri provası: çevrimdışı, sabit saatli, tekrarlanabilir. Hiçbir şey yayımlamaz.

    python araclar/prova_ortak75.py --kayit KAYIT --cikti CIKTI [--ana d71b699] [--yayin 70ee97e] [--gecmis DÖKÜM]

Ana rapor `--ana` kaydının, deneme raporu bu klasörün koduyla, ayrı süreçlerde ve ayrı önbelleklerle çalışır; kaynak kodlar geçici klasöre açılır,
değiştirilmez. Dört koşul aynı başlangıçtan yürür:
    kapali   ana → deneme, paylaşım yok
    acik     ana → deneme, paylaşım ve koşu güvencesi açık; ana sürüm olduğu gibi
    defter   acik + ana sürecin DIŞINDAN yüklenen kayıt defteri, ana sürümün yazmadığı .bilgi dosyasını prova dizinine yazar
    kesik    defter + deneme süreci paylaşılan ilk yanıttan sonra öldürülür; ana raporun etkilenmediği sınanır
Ek olarak `--yayin` kaydının denemesi (sabah görevindeki sürüm) paylaşımsız çalışır ve bu klasörünkiyle karşılaştırılır.

KAYIT (salt okunur, depoya konmaz): kayit.json, yanit/ (net önbelleği adlarıyla .txt ve .bilgi), istek/ (öteki HTTP yanıtları), s3/ (arşiv okumaları),
arsiv/ana ve arsiv/deneme (her sürümün KENDİ işlenmiş arşivi; koşular arasında paylaşılmaz). Kayıtta olmayan istek ağa çıkmaz, "eksik" yazılır.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
ANA_SURE, ARA = 338, 740           # saniye: 27 Aralık akşamı ana komutun süresi; denemenin üye isteğine ulaştığı tahminî an (338 + 49 + 353)
BELGE = ("snow", "history", "anomali", "diyagram", "gozlem", "status_kar")
_ad = lambda s: hashlib.sha256(s.encode()).hexdigest()[:24]


# --- tek süreçlik iş ---------------------------------------------------------------------------------

def _modul(yol: Path):
    """Sayaç, ana sürümün klasörüne dokunmadan bu klasörden tek dosya olarak yüklenir."""
    s = importlib.util.spec_from_file_location("sayac75", yol)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def is_(a: dict) -> dict:
    kayit, cikti, an = Path(a["kayit"]), Path(a["cikti"]), a["an"]
    onb = Path(os.environ["HAVADRM_CACHE"])
    B = json.loads((kayit / "kayit.json").read_text())
    sys.path.insert(0, a["kod"])
    ag, eksik, etiket, yerel = Counter(), Counter(), {}, threading.local()
    s3, s3_ad, grib, say_ac = Counter(), Counter(), Counter(), [0]

    import socket
    def kapali(*_, **__):
        ag["engellenen ağ denemesi"] += 1
        raise OSError("provada ağ kapalı")
    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = kapali
    subprocess.Popen.__init__ = kapali
    time.time, time.sleep = (lambda: an), (lambda s: None)

    import httpx
    from havadrm import app_data, net
    from havadrm.sources import arsiv, om
    if not Path(net.__file__).is_relative_to(a["kod"]):
        raise SystemExit("yanlış kod klasörü")

    # HTTP: istek kurulur, taşıyıcıda kayıttan yanıtlanır; sayaç bu yüzden gerçek yolu görür
    def kaynak_adi(url, params):
        u = httpx.URL(url)
        return f"{u.host} {u.path.rsplit('/', 1)[-1] if 'open-meteo.com' in u.host else ''} {(params or {}).get('models', '')}".strip()
    get0 = httpx.get
    def get(url, **k):
        yerel.ad = (_ad(str(url) + "?" + json.dumps(k.get("params") or {}, sort_keys=True, default=str)), _ad(str(url) + json.dumps(k.get("params") or {}, sort_keys=True, default=str)),
                    kaynak_adi(str(url), k.get("params")))
        try:
            return get0(url, **k)
        finally:
            yerel.ad = None
    httpx.get = get
    def yanit(self, istek):
        ad = getattr(yerel, "ad", None)
        kim = ad[2] if ad else kaynak_adi(str(istek.url), dict(istek.url.params))
        etiket[hashlib.sha256(json.dumps([istek.method, str(istek.url), istek.headers.get("range")]).encode()).hexdigest()] = kim
        if ad and (f := kayit / "yanit" / f"{ad[0]}.txt").exists():
            try:
                y = json.loads(f.with_suffix(".bilgi").read_text())["yayin"]
            except (OSError, ValueError, KeyError):
                y = None
            h = {"last-modified": datetime.fromisoformat(y).strftime("%a, %d %b %Y %H:%M:%S GMT")} if y else {}
            return httpx.Response(200, content=f.read_bytes(), headers=h | {"content-type": "text/plain; charset=utf-8"})
        if ad and (f := kayit / "istek" / f"{ad[1]}.json").exists():
            j = json.loads(f.read_text())
            return httpx.Response(j["durum"], content=f.with_suffix(".bin").read_bytes(), headers={"content-type": j["tur"] or "application/octet-stream"})
        eksik[kim] += 1
        raise httpx.ConnectError("kayıtta yok")
    httpx.HTTPTransport.handle_request = yanit

    # net: indirilen dosyanın saati prova saati olur; defter açıksa .bilgi ana sürümün dışından yazılır
    def damga(p: Path, r=None):
        if a.get("defter") and p.exists() and not p.with_suffix(".bilgi").exists() and r is not None:
            p.with_suffix(".bilgi").write_text(json.dumps({"yayin": r}))
        for f in (p, p.with_suffix(".bilgi")):
            if f.exists() and f.stat().st_mtime > an:
                os.utime(f, (an, an))
    ft0 = net.fetch_text
    if hasattr(net, "_fetch"):                                            # bu dalın sürümü
        f0 = net._fetch
        def _fetch(url, params, ttl, timeout, max_stale, kontrol, path):
            try:
                return f0(url, params, ttl, timeout, max_stale, kontrol, path)
            finally:
                damga(path)
        net._fetch = _fetch
    else:                                                                 # ana sürüm: yayın saatini tutmaz
        def fetch_text(url, params=None, **k):
            p = net._cache_path(url + "?" + json.dumps(params or {}, sort_keys=True), "txt")
            yeni = not p.exists()
            try:
                return ft0(url, params, **k)
            finally:
                damga(p)
                if a.get("defter") and yeni and p.exists() and not (b := p.with_suffix(".bilgi")).exists():
                    k0 = kayit / "yanit" / b.name
                    b.write_text(k0.read_text() if k0.exists() else json.dumps({"yayin": None}))
                    os.utime(b, (an, an))
        net.fetch_text = fetch_text
        for m in list(sys.modules.values()):
            if getattr(m, "__name__", "").startswith("havadrm.") and getattr(m, "fetch_text", None) is ft0:
                m.fetch_text = fetch_text

    # S3 ve GRIB: HTTPX dışı ya da alt süreçli yollar; işlev düzeyinde ayrı sayılır, istek sayısı değildir
    import numpy as np
    def oku_s3(ad, tur):
        s3[tur] += 1
        s3_ad[_ad(ad)] += 1
        f = kayit / "s3" / f"{_ad(ad)}.json"
        if not f.exists():
            eksik["openmeteo S3 arşivi"] += 1
            raise FileNotFoundError("kayıtta yok")
        j = json.loads(f.read_text())
        if j["tur"] == "yok":
            raise FileNotFoundError("arşivde yok")
        return {"bayt": lambda: f.with_suffix(".bin").read_bytes(), "dizi": lambda: np.load(f.with_suffix(".npy"), allow_pickle=False),
                "sekil": lambda: tuple(j["deger"]), "var": lambda: j["deger"]}[j["tur"]]()
    class Okur:
        def __init__(self, p):
            self.p = p
            if (kayit / "s3" / f"{_ad('shape ' + p)}.json").exists():
                self.shape
        shape = property(lambda self: oku_s3("shape " + self.p, "açma"))
        __getitem__ = lambda self, k: oku_s3("oku " + self.p + repr(k), "okuma")
    class Depo:
        exists = lambda self, p: oku_s3("var " + p, "var mı")
        cat_file = lambda self, p: oku_s3("cat " + p, "dosya")
    om._open, om._fs = Okur, lambda: Depo()

    son = B["son_kosu"][a["taraf"]]
    def grib_get(url, rng=None, head=False):
        grib["başlık" if head else "içerik"] += 1
        if head and (m := re.search(r"gefs\.(\d{8})/(\d\d)/.*\.f(\d{3})\.idx$", url)):
            return httpx.Response(200) if m[1] + m[2] <= son["gefs840" if m[3] == "840" else "gefs"] else None
        if head and (m := re.search(r"/(\d{8})/(\d\d)z/.*\.index$", url)):
            return httpx.Response(200) if m[1] + m[2] <= son["ifs"] else None
        eksik["ham GRIB (GEFS, ECMWF)"] += 1
        return None
    def havuz(*_, **__):
        eksik["ham GRIB (GEFS, ECMWF)"] += 1
        raise net.FetchError("ham GRIB kayıtta yok")
    arsiv._get, arsiv.ProcessPoolExecutor = grib_get, havuz

    say75 = _modul(KOK / "havadrm" / "ortak75.py")
    ek, k = {}, None
    if a["taraf"] == "deneme":
        from havadrm import gunluk35
        g = cikti / "gunluk35"
        gunluk35.uret(g, json.loads(Path(a["dun"]).read_text(encoding="utf-8")))         # dünün kaydı: ornek/ içindeki gerçek girdi
        ek = {"gunluk35": str(g)}
    if a.get("paylas"):
        from havadrm import ortak75
        guv = ortak75.kosu_guvencesi
        if a.get("kes"):
            oku0 = ortak75.Kaynak.oku
            def oku(self, *x):
                t = oku0(self, *x)
                if t is not None:
                    os._exit(3)
                return t
            ortak75.Kaynak.oku = oku
        ortam = ortak75.paylas(a["ana_onb"], *a["ana_aralik"], guvence=guv)
    else:
        ortam = nullcontext()
    with say75.say() as log, ortam as k:
        r = app_data.build("kar", str(cikti), a["gecmis"], arsivle=False, **ek)
    kal = [x for d in ("snow", "status_kar") if (cikti / f"{d}.json").exists() for x in json.loads((cikti / f"{d}.json").read_text()).get("kaynaklar") or []]
    return {"kayit": [[h, d.hex(), s, etiket.get(d.hex(), h)] for h, d, s in log], "eksik": dict(eksik), "ag": dict(ag), "s3": dict(s3), "s3_ad": dict(s3_ad), "grib": dict(grib),
            "hatalar": r["errors"], "bildirim": r["bildirim"], "partial": r["partial"], "arsiv_hata": r["arsiv_hata"], "eski_onbellek": [h for h, _ in net.STALE],
            "yedek": sorted({x["ad"] for x in kal if x["durum"] == "yedek"}), "gunluk35": (r.get("gunluk35") or {}).get("durum"),
            "vurus": k.vurus if k else 0, "farkli_vurus": len(k.bilgiler) if k else 0, "kararlar": dict(Counter(k.kararlar.values())) if k else {}}


# --- yürütücü ----------------------------------------------------------------------------------------

def kod_ac(surum: str, hedef: Path) -> Path:
    """Git kaydını ya da klasörü geçici kopyaya açar."""
    hedef.mkdir(parents=True)
    if Path(surum).is_dir():
        for d in ("havadrm", "ornek"):
            if (Path(surum) / d).is_dir():
                shutil.copytree(Path(surum) / d, hedef / d, ignore=shutil.ignore_patterns("__pycache__", ".cache"))
        return hedef
    t = subprocess.run(["git", "-C", str(KOK), "archive", surum, "havadrm"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "x", "-C", str(hedef)], input=t, check=True)
    return hedef


def iz(d: Path) -> dict:
    return {str(p.relative_to(d)): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in sorted(d.rglob("*")) if p.is_file()}


def calistir(G: Path, ad: str, a: dict) -> dict:
    onb = G / ad / "onbellek"
    (G / ad / "cikti").mkdir(parents=True)
    onb.mkdir()
    for f in sorted((Path(a["kayit"]) / "arsiv" / a["taraf"]).glob("*")):   # her sürümün kendi işlenmiş arşivi; koşullar arasında aynı
        shutil.copy2(f, onb / f.name)
        if f.stat().st_mtime > a["sifir"]:
            os.utime(onb / f.name, (a["sifir"],) * 2)
    a = a | {"cikti": str(G / ad / "cikti")}
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy") and not k.startswith(("HAVADRM", "PYTHON"))}
    env |= {"HAVADRM_CACHE": str(onb), "HAVADRM_SIMDI": datetime.fromtimestamp(a["an"]).astimezone().isoformat(), "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
            "HAVADRM_GUNLUK35_NOT": "Çevrimdışı prova (7B.5); sabah raporu değildir."}
    p = subprocess.run([sys.executable, "-W", "ignore", str(Path(__file__).resolve()), "--is", json.dumps(a), str(G / ad / "sonuc.json")], cwd=G / ad, env=env, capture_output=True, text=True, timeout=300)
    f = G / ad / "sonuc.json"
    if a.get("kes"):
        return {"cikis": p.returncode, "sonuc_yazildi": f.exists()}
    if not f.exists():
        raise SystemExit(f"{ad}: çalışma tamamlanmadı (çıkış {p.returncode})\n{p.stderr[-2000:]}")
    return json.loads(f.read_text())


def fark(a, b, yol="") -> list:
    """Bütün farklı alanlar: [(alan, soldaki, sağdaki)]."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(a.keys() | b.keys(), key=str) for x in (fark(a[k], b[k], f"{yol}.{k}") if k in a and k in b else [(f"{yol}.{k}", "var" if k in a else "yok", "var" if k in b else "yok")])]
    if isinstance(a, list) and isinstance(b, list):
        return [(yol, f"{len(a)} öğe", f"{len(b)} öğe")] if len(a) != len(b) else [x for i, (p, q) in enumerate(zip(a, b)) for x in fark(p, q, f"{yol}[{i}]")]
    return [] if type(a) is type(b) and a == b else [(yol, str(a)[:160], str(b)[:160])]


def belgeler(d: Path, taraf: str) -> dict:
    O = {k: json.loads((d / f"{k}.json").read_text()) if (d / f"{k}.json").exists() else None for k in BELGE}
    if taraf == "deneme":
        for p in sorted((d / "gunluk35").rglob("*")):
            if p.is_file() and p.suffix in (".json", ".txt"):
                O["35 gün " + str(p.relative_to(d / "gunluk35"))] = json.loads(p.read_text()) if p.suffix == ".json" else p.read_text().split("\n")
    return O


def karsilastir(x: Path, y: Path, taraf: str) -> dict:
    A, B = belgeler(x, taraf), belgeler(y, taraf)
    return {k: fark(A.get(k), B.get(k)) for k in sorted(A.keys() | B.keys())} | {"_yok": [k for k in A if A[k] is None]}


def tablo(ana: dict, den: dict) -> dict:
    """Kaynak başına istekler. Kayıtta bulunmayan yanıtın denemeleri ayrıdır: ne istek ne tasarruf sayılır."""
    say = lambda r: Counter(x[3] for x in r["kayit"] if x[2] != "hata")
    a, d = say(ana), say(den)
    iyi = {x[1] for x in ana["kayit"] if x[2] in (200, 206)}
    return {"kaynak": {k: {"ana": a[k], "deneme": d[k], "ayni_istek": sum(x[1] in iyi for x in den["kayit"] if x[3] == k and x[2] != "hata")} for k in sorted(a | d)},
            "sunucu": {h: {"ana": sum(x[0] == h and x[2] != "hata" for x in ana["kayit"]), "deneme": sum(x[0] == h and x[2] != "hata" for x in den["kayit"])} for h in sorted({x[0] for r in (ana, den) for x in r["kayit"]})},
            "toplam": {"ana": a.total(), "deneme": d.total()},
            "tekrar": {t: sum(v - 1 for v in Counter(x[1] for x in r["kayit"] if x[2] != "hata").values()) for t, r in (("ana", ana), ("deneme", den))},
            "429": {t: sum(x[2] == 429 for x in r["kayit"]) for t, r in (("ana", ana), ("deneme", den))},
            "aktarim_hatasi": {t: sum(x[2] == "hata" for x in r["kayit"]) - sum(v for k, v in r["eksik"].items() if k not in ("openmeteo S3 arşivi", "ham GRIB (GEFS, ECMWF)")) for t, r in (("ana", ana), ("deneme", den))},
            "yedek": {"ana": ana["yedek"], "deneme": den["yedek"]}, "eski_onbellek": {"ana": ana["eski_onbellek"], "deneme": den["eski_onbellek"]},
            "kayitta_yok": {"ana": ana["eksik"], "deneme": den["eksik"]},
            "s3_okuma": {"ana": ana["s3"], "deneme": den["s3"], "ayni_okuma": len(ana["s3_ad"].keys() & den["s3_ad"].keys()), "farkli": {"ana": len(ana["s3_ad"]), "deneme": len(den["s3_ad"])}},
            "grib": {"ana": ana["grib"], "deneme": den["grib"]}}


def tasarruf(kapali: dict, acik: dict, k: dict, d: dict) -> dict:
    """Kaynak başına, iki koşulun denemesi arasındaki istek farkı. Koşullardan birinde 429, aktarım hatası, eski önbellek ya da kayıtta olmayan yanıt varsa
    o kaynakta fark hesaplanmaz (None): eksilen istek tasarruf sayılmaz. Biri bile hesaplanamıyorsa toplam da verilmez."""
    kotu = {x[3] for r in (k, d) for x in r["kayit"] if x[2] not in (200, 206)}
    kotu |= {ad for ad in kapali["kaynak"].keys() | acik["kaynak"].keys() for r in (k, d) if ad.split()[0] in r["eski_onbellek"]}
    K, A = kapali["kaynak"], acik["kaynak"]
    F = {ad: None if ad in kotu else K.get(ad, {}).get("deneme", 0) - A.get(ad, {}).get("deneme", 0) for ad in sorted(K.keys() | A.keys() | kotu)}
    return {"kaynak": F, "toplam": None if None in F.values() else sum(F.values())}


def prova(kayit: Path, cikti: Path, ana_surum: str, yayin_surum: str, gecmis: Path | None, G: Path) -> dict:
    B = json.loads((kayit / "kayit.json").read_text())
    sifir = datetime.fromisoformat(B["an"]).timestamp()
    kod = {"ana": kod_ac(ana_surum, G / "kod_ana"), "yayin": kod_ac(yayin_surum, G / "kod_yayin"), "bu": kod_ac(str(KOK), G / "kod_bu")}
    bos = G / "gecmis_bos.txt"
    bos.write_text("")
    dun = str((datetime.fromisoformat(B["an"]) - timedelta(days=1)).date())
    dun = next((KOK / "ornek" / "gunluk35_cift").rglob(f"{dun}_*.girdi.json"))
    ortak = {"kayit": str(kayit.resolve()), "gecmis": str((gecmis or bos).resolve()), "sifir": sifir}
    ana = lambda ad, **k: calistir(G, ad, ortak | {"taraf": "ana", "kod": str(kod["ana"]), "an": sifir} | k)
    den = lambda ad, surum="bu", **k: calistir(G, ad, ortak | {"taraf": "deneme", "kod": str(kod[surum]), "an": sifir + ARA, "dun": str(dun)} | k)
    paylas = lambda ad: {"paylas": True, "ana_onb": str(G / ad / "onbellek"), "ana_aralik": [sifir, sifir + ANA_SURE]}
    R = {}
    with ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 2) - 1))) as ex:              # önce bütün ana işler biter, sonra denemeler başlar
        for k, f in {k: ex.submit(ana, "ana_" + k, defter=k == "defter") for k in ("kapali", "acik", "defter")}.items():
            R["ana_" + k] = f.result()
        shutil.copytree(G / "ana_defter", G / "ana_kesik")                                   # saatler korunur
        once = {k: iz(G / f"ana_{k}") for k in ("kapali", "acik", "defter", "kesik")}
        F = {"kapali": ex.submit(den, "deneme_kapali"), "yayin": ex.submit(den, "deneme_yayin", "yayin"), "acik": ex.submit(den, "deneme_acik", **paylas("ana_acik")),
             "defter": ex.submit(den, "deneme_defter", **paylas("ana_defter")), "kesik": ex.submit(den, "deneme_kesik", kes=True, **paylas("ana_kesik"))}
        for k, f in F.items():
            R["deneme_" + k] = f.result()
    sonra = {k: iz(G / f"ana_{k}") for k in once}
    C = lambda x, y, t: karsilastir(G / x / "cikti", G / y / "cikti", t)
    M = lambda k: max((json.loads(p.read_text()) for p in (G / f"deneme_{k}" / "cikti" / "gunluk35").rglob("rapor/*.json")), key=lambda A: A["gun"])
    T = {k: tablo(R["ana_" + k], R["deneme_" + k]) for k in ("kapali", "acik", "defter")}
    return {
        "surumler": {"ana": ana_surum, "yayin": yayin_surum, "deneme": subprocess.run(["git", "-C", str(KOK), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "klasör"},
        "kayit": {"an": B["an"], "notlar": B.get("notlar", []), "gecmis": "verildi" if gecmis else "boş"},
        "zaman": {"ana_sure": ANA_SURE, "ara": ARA},
        "istek": T, "tasarruf": {k: tasarruf(T["kapali"], T[k], R["deneme_kapali"], R["deneme_" + k]) for k in ("acik", "defter")},
        "paylasim": {k: {x: R["deneme_" + k][x] for x in ("vurus", "farkli_vurus", "kararlar")} for k in ("acik", "defter")},
        "ana_fark": {k: C("ana_kapali", "ana_" + k, "ana") for k in ("acik", "defter", "kesik")},
        "deneme_fark": {k: C("deneme_kapali", "deneme_" + k, "deneme") for k in ("yayin", "acik", "defter")},
        "karar": {k: {"bildirim": r["bildirim"], "eksik_rapor": r["partial"], "hatalar": r["hatalar"]} for k, r in R.items() if "bildirim" in r},
        "tam": {k: M(k)["tam"] for k in ("kapali", "yayin", "acik", "defter")},
        "ana_dosyalar_degismedi": {k: once[k] == sonra[k] for k in once}, "kesik": R["deneme_kesik"],
        "engellenen_ag_denemesi": sum(sum(r["ag"].values()) for r in R.values() if "ag" in r)}


OLCULMEYEN = ["ProcessPool alt süreçlerindeki GRIB dizin ve parça indirmeleri (GEFS, ECMWF): sayaç ana süreçtedir, ham kayıt da yok",
              "S3 okumaları (s3fs, zaman uyumsuz istemci): işlev çağrısı sayıldı; bir okuma birden çok HTTP isteği olabilir",
              "Sabah komutunun radar bölümü, saatlik tahmin, MGM ve Node alt süreci: prova yalnız kar bölümünü çalıştırır",
              "Sağlayıcının kota hesabı: çok noktalı, çok alanlı tek istek birden çok birim sayılabilir",
              "Canlı sabah: bu dosyadaki hiçbir sayı 28 Aralık 08.41 çalışmasının ölçümü değildir"]


def metin(S: dict) -> str:
    L = ["7B.5 ortak veri provası (çevrimdışı; sayılar canlı sabahın ölçümü değildir)",
         f"Ana {S['surumler']['ana']}, sabahki deneme {S['surumler']['yayin']}, bu klasör {S['surumler']['deneme']}; kayıt anı {S['kayit']['an']}, ana geçmiş {S['kayit']['gecmis']}", ""]
    for k, t in S["istek"].items():
        L.append(f"[{k}] HTTPX isteği: ana {t['toplam']['ana']}, deneme {t['toplam']['deneme']}" + (f"; paylaşılan yanıt {S['paylasim'][k]['farkli_vurus']}, kararlar {S['paylasim'][k]['kararlar'] or 'güvenceye ulaşan yok'}" if k in S["paylasim"] else ""))
        for ad, x in t["kaynak"].items():
            L.append(f"    {ad:62} ana {x['ana']:2}  deneme {x['deneme']:2}  ikisinde aynı {x['ayni_istek']:2}")
        L.append(f"    aynı süreçte tekrar {t['tekrar']}, 429 {t['429']}, aktarım hatası {t['aktarim_hatasi']}, yedek {t['yedek']}, eski önbellek {t['eski_onbellek']}")
        L.append(f"    kayıtta olmayan (istek ya da tasarruf sayılmadı): {t['kayitta_yok']}")
    for k, x in S["tasarruf"].items():
        L.append(f"[{k}] deneme sürecinde eksilen istek: " + (", ".join(f"{a} {n}" for a, n in x["kaynak"].items() if n) or "yok")
                 + (f"; hesaplanamayan kaynak: {', '.join(a for a, n in x['kaynak'].items() if n is None)}, bu yüzden toplam verilmedi" if x["toplam"] is None else f"; toplam {x['toplam']}"))
    t = S["istek"]["kapali"]
    L += ["", f"Arşiv (paylaşılmadı): S3 okuma çağrısı {t['s3_okuma']}", f"Arşiv (paylaşılmadı): GRIB çağrısı, işlenmiş dosyalar hazırken {t['grib']}; ham indirme maliyeti ölçülmedi", ""]
    for bas, F in (("Ana rapor, kapalıya göre", S["ana_fark"]), ("Deneme raporu, kapalıya göre", S["deneme_fark"])):
        for k, D in F.items():
            n = {b: len(v) for b, v in D.items() if b != "_yok" and v}
            L.append(f"{bas} [{k}]: " + (f"{len(D) - 1} belge aynı" if not n else f"farklı alan {n}") + (f"; üretilmeyen belge {D['_yok']}" if D["_yok"] else ""))
            L += [f"    {b}{y}: {p} → {q}" for b, v in D.items() if b != "_yok" for y, p, q in v]
    L += ["", "Bildirim kararı ve tamlık: " + "; ".join(f"{k} {x['bildirim']!r}/{'eksik' if x['eksik_rapor'] else 'tam'}" for k, x in S["karar"].items()), f"35 günlük rapor tam: {S['tam']}",
          f"Denemeden önce ve sonra ana dosyalar aynı: {S['ana_dosyalar_degismedi']}; yarıda kesilen deneme: {S['kesik']}", f"Engellenen ağ denemesi: {S['engellenen_ag_denemesi']}", ""]
    L += ["Kaynak hataları: " + str({k: x["hatalar"] for k, x in S["karar"].items() if k in ("ana_kapali", "deneme_kapali")}), "", "Kayıtla ilgili notlar:"] + ["  - " + x for x in S["kayit"]["notlar"]]
    return "\n".join(L + ["", "Ölçülmeyenler:"] + ["  - " + x for x in OLCULMEYEN]) + "\n"


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "--is":
        r = is_(json.loads(sys.argv[2]))
        Path(sys.argv[3]).write_text(json.dumps(r, ensure_ascii=False))
        return
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kayit", type=Path, required=True)
    p.add_argument("--cikti", type=Path, required=True)
    p.add_argument("--ana", default="d71b699", help="ana raporun git kaydı ya da klasörü")
    p.add_argument("--yayin", default="70ee97e", help="sabah görevindeki deneme sürümü")
    p.add_argument("--gecmis", type=Path, help="ana raporun geçmiş dökümü")
    p.add_argument("--sakla", type=Path, help="çalışma klasörü burada kalsın (ham kayıt içerir)")
    a = p.parse_args()
    if yok := [x for x in ("kayit.json", "yanit", "istek", "s3", "arsiv/ana", "arsiv/deneme") if not (a.kayit / x).exists()]:
        raise SystemExit(f"Kayıt eksik, prova çalışmadı: {', '.join(yok)}. Ölçüm yapılmadı.")
    if a.gecmis and not a.gecmis.exists():
        raise SystemExit("Geçmiş dökümü yok, prova çalışmadı.")
    with tempfile.TemporaryDirectory(prefix="ortak75_", dir=a.sakla) as t:
        S = prova(a.kayit, a.cikti, a.ana, a.yayin, a.gecmis, Path(t))
        a.cikti.mkdir(parents=True, exist_ok=True)
        (a.cikti / "prova.json").write_text(json.dumps(S, ensure_ascii=False, indent=1))
        (a.cikti / "prova.txt").write_text(metin(S))
        if a.sakla:
            shutil.copytree(t, a.sakla / "son", dirs_exist_ok=True)
    print(metin(S))


if __name__ == "__main__":
    main()
