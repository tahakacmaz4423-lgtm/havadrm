"""7B.5 | HTTPX taşıyıcısı tüm testlerde yapay. Ağ kullanılmaz."""
import json
import os
from contextlib import nullcontext
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest

from havadrm import net, ortak75 as o
from havadrm.config import POINTS
from havadrm.sources import hourly, marine, seasonal, stratosphere

SIMDI = datetime.fromisoformat("2026-12-28T08:50:00+03:00").timestamp()
URL, P = hourly.OM_URL, hourly._istek(POINTS)
ISTEK = [(URL, P), (marine.MARINE_URL, marine._istek()),
         (seasonal.URL, seasonal._istek(POINTS)),
         (stratosphere.GFS_URL, stratosphere._istek(2))]
YAYIN = "2026-12-28T02:00:00+00:00"


@pytest.fixture
def hazir(tmp_path, monkeypatch):
    for k in list(os.environ):
        if k.lower().endswith("_proxy"):
            monkeypatch.delenv(k)
    a, b = tmp_path/"ana", tmp_path/"deneme"
    a.mkdir()
    monkeypatch.setattr(net, "CACHE_DIR", b)
    monkeypatch.setattr(net, "_olmadi", {})
    monkeypatch.setattr(net, "STALE", [])
    saat = SimpleNamespace(time=lambda: SIMDI)
    monkeypatch.setattr(o, "time", saat)
    monkeypatch.setattr(net, "time", saat)
    def cevap(self, request):
        if request.url.path == "/yok":
            raise httpx.ConnectError("deneme")
        if request.url.path == "/kota":
            return httpx.Response(429, json={"error":True, "reason":"daily"})
        if request.url.path == "/yon":
            return httpx.Response(302, headers={"location":"/ok"})
        return httpx.Response(200, json={"test":str(request.url)}, headers={"last-modified":"Mon, 28 Dec 2026 02:00:00 GMT"})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", cevap)
    return a, b


def yaz(a, yas=120, url=URL, params=P, veri='{"ana":1}', bilgi=None):
    f = a/net._yol(url, params).name
    f.write_text(veri)
    m = f.with_suffix(".bilgi")
    m.write_text(bilgi if bilgi is not None else json.dumps({"yayin":YAYIN}))
    for p in [f,m]:
        os.utime(p, (SIMDI-yas,)*2)
    return f


def pay(a):
    return o.paylas(a, SIMDI-600, SIMDI-60)


def test_iki_rapor(hazir, tmp_path, monkeypatch):
    a,b = hazir
    def calis(d, liste, acik=False):
        monkeypatch.setattr(net,"CACHE_DIR",d)
        with o.say() as log, (pay(a) if acik else nullcontext()) as kaynak:
            sonuc = [net.fetch_json(u,p) for u,p in liste]
        return sonuc, log, kaynak
    def durum():
        return {p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in a.iterdir()}
    _,ana,_=calis(a, ISTEK)
    for p in a.iterdir():
        os.utime(p,(SIMDI-120,)*2)
    once=durum()
    farkli=ISTEK[:3]+[(stratosphere.GFS_URL, stratosphere._istek(5))]
    kapali,k,_=calis(b,farkli)
    acik,g,y=calis(tmp_path/"ikinci",farkli,True)
    assert kapali == acik and once == durum()
    assert len(ana)==4 and len(k)==4 and len(g)==1 and y.vurus==3
    assert o.ozet(ana,k)["httpx"]["ortak_adres_aralik"]==3
    assert o.ozet(ana,g)["httpx"]["ortak_adres_aralik"]==0
    print("Yapay HTTP, gerçek istek parametreleri. Kapalı 4 + 4, açık 4 + 1. JSON içerikleri aynı.")


def test_saatler_ve_kapanis(hazir):
    a,b=hazir
    yaz(a)
    with pay(a), o.say() as log:
        assert net.fetch_json(URL,dict(reversed(list(P.items()))))=={"ana":1}
        assert net.bilgi(URL,P)=={"yayin":YAYIN, "indirme":net._an(SIMDI-120)}
        assert not b.exists() and not log
    assert net.bilgi(URL,P)["indirme"] is None
    assert "test" in net.fetch_json(URL,P)


@pytest.mark.parametrize("durum",["eksik","bozuk","hata","zaman","gelecek","onceki","ttl","sifir","gecersiz","bag","sonra","eski","yerel","degisti","baska","anahtar","utc","tr"])
def test_reddet(hazir,durum,monkeypatch):
    a,b=hazir
    if durum in ["utc","tr"]:
        s = datetime.fromisoformat("2026-12-28T00:01:00"+("+00:00" if durum=="utc" else "+03:00")).timestamp()
        monkeypatch.setattr(o.time,"time",lambda:s)
    else:
        s=SIMDI
    p={**P, "apikey":"gizli"} if durum=="anahtar" else P
    url="https://example.org/test" if durum=="baska" else URL
    f=yaz(a,{"gelecek":-10,"onceki":620,"sonra":20,"eski":910}.get(durum,120),url,p)
    m=f.with_suffix(".bilgi")
    if durum=="eksik": m.unlink()
    if durum=="bozuk": f.write_text("{")
    if durum=="hata": f.write_text('{"error":true}')
    if durum=="zaman": m.write_text('{"yayin":"yarın"}')
    if durum=="gecersiz": m.write_text('{"yayin":null')
    if durum=="bag":
        f.rename(a/"hedef")
        f.symlink_to(a/"hedef")
    if durum=="degisti": p={**P,"latitude":"42"}
    if durum=="yerel":
        b.mkdir()
        yaz(b,veri='{"yerel":1}')
    for x in (f,m):
        if x.exists() and durum in ("bozuk","hata","zaman","gecersiz","utc","tr"):
            os.utime(x,(s-120,)*2)
    with o.paylas(a,s-(1200 if durum=="eski" else 600),s-60) as y, o.say() as log:
        r=net.fetch_json(url,p,ttl={"ttl":120,"sifir":0}.get(durum,3600))
        assert y.vurus==0
        assert (r=={"yerel":1} and not log) if durum=="yerel" else ("test" in r and len(log)==1)
        assert not net.STALE


def test_kota(hazir):
    a,b=hazir
    yaz(a)
    with pay(a),o.say() as log:
        with pytest.raises(net.FetchError):
            net.fetch_json("https://api.open-meteo.com/kota",P)
        assert net.fetch_json(URL,P)=={"ana":1}
        with pytest.raises(net.FetchError):
            net.fetch_json(URL, {**P,"forecast_days":77})
        assert len(log)==1 and o.ozet([],log)["httpx"]["deneme_429"]==1
        assert not (a/"kota.json").exists()


def test_aralik_yonlendirme_hata(hazir):
    with httpx.Client() as c:
        u="https://example.org/depo?anahtar=gizli"
        with o.say() as a:
            c.get(u, headers={"Range":"bytes=0-9"})
        with o.say() as b:
            c.get(u, headers={"Range":"bytes=10-19"})
            c.head(u)
            c.get("https://example.org/yon",follow_redirects=True)
            with pytest.raises(httpx.ConnectError):
                c.get("https://example.org/yok")
        r=o.ozet(a,b)
        assert r["httpx"]["ortak_adres_aralik"]==0
        assert len(b)==5 and r["httpx"]["iletim_hatasi"]==1 and "gizli" not in str(r)


def test_es_zamanli(hazir):
    a,b=hazir
    yaz(a)
    with pay(a) as y, o.say() as log, ThreadPoolExecutor(6) as pool:
        assert list(pool.map(lambda _:net.fetch_json(URL,P),range(30)))==[{"ana":1}]*30
        assert y.vurus==30 and not log and not b.exists()


def test_ayri_dizin(hazir):
    a,b=hazir
    b.mkdir()
    with pytest.raises(ValueError), pay(b):
        pass
    with pytest.raises(RuntimeError), pay(a), pay(a):
        pass
    assert o._etkin is None


def test_canli_girdi_metin(tmp_path,hazir):
    from pathlib import Path
    from havadrm import gunluk35
    a,b=hazir
    kaynak = Path("ornek/gunluk35_canli/2026-12-27_1848Z.girdi.json")
    ornek = kaynak.with_name("2026-12-27_1848Z.txt").read_bytes()
    with pay(a),o.say() as log:
        gunluk35.komut(str(tmp_path/"rapor75"),str(kaynak))
        assert not log
    assert (tmp_path/"rapor75/rapor/2026-12-27.txt").read_bytes() == ornek


def test_kaynak_kesilirse(hazir):
    a,b=hazir
    f=yaz(a)
    with pay(a),o.say() as log:
        assert net.fetch_json(URL,P)=={"ana":1}
        f.unlink()
        assert "test" in net.fetch_json(URL,P)
        assert len(log)==1 and net.bilgi(URL,P)["indirme"]!=net._an(SIMDI-120)


def test_paylasim_suresi_doldu(hazir,monkeypatch):
    a,b=hazir
    yaz(a)
    with pay(a),o.say() as log:
        assert net.fetch_json(URL,P,ttl=180)=={"ana":1}
        monkeypatch.setattr(o.time,"time",lambda:SIMDI+60)
        assert "test" in net.fetch_json(URL,P,ttl=180)
        assert len(log)==1 and not net.STALE
