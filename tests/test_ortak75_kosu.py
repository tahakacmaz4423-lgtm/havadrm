"""7B.5 | Ortak verinin koşu güvencesi ve çevrimdışı prova. Bütün yanıtlar YAPAY, ağ kullanılmaz."""
import importlib.util
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from havadrm import config, kaynak, net, ortak75 as o
from havadrm.config import POINTS
from havadrm.sources import ensemble, hourly, marine, om, seasonal, stratosphere

KOK = Path(__file__).resolve().parents[1]
AN = datetime(2026, 12, 28, 5, 50, tzinfo=timezone.utc)
SIMDI = AN.timestamp()
INDIRME = SIMDI - 480
AIFS = "ecmwf_aifs025_ensemble"
ESKI, YENI = datetime(2026, 12, 27, 18, tzinfo=timezone.utc), datetime(2026, 12, 28, 0, tzinfo=timezone.utc)
spec = importlib.util.spec_from_file_location("prova_ortak75", KOK / "araclar" / "prova_ortak75.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


def aifs(deger=1.0, gun="2026-12-28", noktalar=None, uye=51, birim=None, kay=0.0, dilim=10800, an=60):
    """YAPAY AIFS yanıtı: her nokta ve üye aynı değeri taşır; içerik hangi koşudan geldiği bu değerden anlaşılır."""
    T = [(datetime.fromisoformat(gun) + timedelta(hours=6 * i)).strftime("%Y-%m-%dT%H:%M") for i in range(an)]
    ad = [f"temperature_850hPa{'' if i == 0 else f'_member{i:02d}'}" for i in range(uye)]
    return [{"latitude": p.lat + kay, "longitude": p.lon, "utc_offset_seconds": dilim, "hourly_units": {"time": "iso8601"} | {k: birim or "°C" for k in ad},
             "hourly": {"time": T} | {k: [deger] * an for k in ad}} for p in noktalar or POINTS]


ISTE = {"latitude": ",".join(str(p.lat) for p in POINTS), "longitude": ",".join(str(p.lon) for p in POINTS), "hourly": "temperature_850hPa", "models": AIFS,
        "timezone": "Europe/Istanbul", "forecast_days": 15, "wind_speed_unit": "ms", "temporal_resolution": "hourly_6"}


@pytest.fixture
def d(tmp_path, monkeypatch):
    for k in [k for k in os.environ if k.lower().endswith("_proxy")]:
        monkeypatch.delenv(k)
    monkeypatch.setenv("HAVADRM_SIMDI", AN.isoformat())
    a = tmp_path / "ana"
    a.mkdir()
    monkeypatch.setattr(net, "CACHE_DIR", tmp_path / "deneme")
    monkeypatch.setattr(net, "_olmadi", {})
    monkeypatch.setattr(net, "STALE", [])
    saat = SimpleNamespace(time=lambda: SIMDI, sleep=lambda s: None)
    monkeypatch.setattr(net, "time", saat)
    monkeypatch.setattr(o, "time", saat)
    kaynak.temizle()
    x = SimpleNamespace(ana=a, meta=(ESKI, AN - timedelta(hours=3)), ag=2.0, istek=[])

    def yanit(self, r):
        x.istek.append(r.url.host)
        if r.url.path.endswith("meta.json"):
            if x.meta is None:
                raise httpx.ConnectError("deneme")
            return httpx.Response(200, json={"last_run_initialisation_time": x.meta[0].timestamp(), "last_run_availability_time": x.meta[1].timestamp()})
        return httpx.Response(200, json=aifs(x.ag) if r.url.host.startswith("ensemble") else {"ag": 1})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", yanit)
    indir = net._indir

    def _indir(url, params, timeout, kontrol, path, host):
        r = indir(url, params, timeout, kontrol, path, host)
        if path.exists():
            os.utime(path, (SIMDI, SIMDI))                       # inen dosya sınama saatini taşır
        return r
    monkeypatch.setattr(net, "_indir", _indir)

    def yaz(veri, url=ensemble.ENS_URL, params=ISTE, bilgi=True):
        f = a / net._yol(url, params).name
        f.write_text(json.dumps(veri))
        if bilgi:
            f.with_suffix(".bilgi").write_text('{"yayin": null}')
        for p in a.iterdir():
            os.utime(p, (INDIRME, INDIRME))
    x.yaz = yaz
    x.pay = lambda **k: o.paylas(a, SIMDI - 700, SIMDI - 400, **({"guvence": o.kosu_guvencesi} | k))
    x.yukle = lambda: ensemble._load_chunk(AIFS, POINTS, 15, ["temperature_850hPa"], True, config.TZ)["merkez"]
    return x


def sonuc(d, **k):
    """(okunan değer, saatlerin koşu etiketi, güvencenin kararı, API isteği sayısı)"""
    with d.pay(**k) as y:
        r = d.yukle()
    return r["data"]["temperature_850hPa"][0, 5], r["kosu"][5], list(y.kararlar.values()), sum(h.startswith("ensemble") for h in d.istek), y.vurus


def test_ayni_kosu_paylasilir_ve_etiket_dogru(d):
    d.yaz(aifs(1.0))
    assert sonuc(d) == (1.0, kaynak.iso(ESKI), ["aynı koşu"], 0, 1)
    assert next(x for x in kaynak.liste() if x["ad"] == ensemble.AD[AIFS])["indirme"] == kaynak.iso(INDIRME)          # asıl indirme saati


@pytest.mark.parametrize("yayin", [SIMDI - 60, INDIRME + 1, INDIRME - 1, INDIRME - o.PAY + 1])
def test_yeni_kosu_cikinca_eski_icerik_kullanilmaz(d, yayin):
    d.yaz(aifs(1.0))
    d.meta = (YENI, datetime.fromtimestamp(yayin, timezone.utc))
    deger, etiket, karar, istek, vurus = sonuc(d)
    assert (deger, istek, vurus) == (2.0, 1, 0) and karar == ["indirmeden sonra ya da hemen önce yeni koşu"]
    assert etiket == kaynak.iso(YENI)                                                                     # yeni içerik, yeni etiket


def test_guvencesiz_paylasim_eski_icerige_yeni_kosuyu_yazabilir(d):
    """Neden gerekli: yalnız dosya yaşına bakan paylaşım, yayın anına çok yakın inen eski yanıtı yeni koşu sanır."""
    d.yaz(aifs(1.0))
    d.meta = (YENI, datetime.fromtimestamp(INDIRME - 60, timezone.utc))
    assert sonuc(d, guvence=None)[:2] == (1.0, kaynak.iso(YENI))
    assert sonuc(d)[:2] == (2.0, kaynak.iso(YENI))


def test_kosu_okunamazsa_paylasilmaz(d):
    d.yaz(aifs(1.0))
    d.meta = None
    deger, etiket, karar, istek, vurus = sonuc(d)
    assert (deger, etiket, karar, istek, vurus) == (2.0, None, ["koşu okunamadı"], 1, 0)


@pytest.mark.parametrize("bozuk", [dict(birim="°F"), dict(kay=1.5), dict(uye=50), dict(gun="2026-12-26"), dict(dilim=0), dict(noktalar=POINTS[:3]), dict(an=1)])
def test_denetimden_gecmeyen_yanit_kaynagi_dusurmez(d, bozuk):
    d.yaz(aifs(1.0, **bozuk))
    deger, _, karar, istek, vurus = sonuc(d)
    assert (deger, istek, vurus) == (2.0, 1, 0) and karar[0] in ("yanıt denetimden geçmedi", "üye eksik")


@pytest.mark.parametrize("url,params", [(marine.MARINE_URL, marine._istek()), (hourly.OM_URL, hourly._istek(POINTS)), (seasonal.URL, seasonal._istek(POINTS)),
                                        (stratosphere.GFS_URL, stratosphere._istek(5)), (ensemble.ENS_URL, ISTE | {"models": "icon_seamless"}), (ensemble.ENS_URL, ISTE | {"models": f"{AIFS},gem_global"})])
def test_kosusu_bilinmeyen_uclar_kapali(d, url, params):
    d.yaz({"ana": 1}, url, params)
    with d.pay() as y:
        assert net.fetch_json(url, params) != {"ana": 1}
    assert y.vurus == 0 and list(y.kararlar.values()) == ["koşu eşlemesi yok"]


def test_ana_surum_bilgi_yazmadigi_icin_paylasilmaz(d):
    """main (d71b699) .bilgi dosyası yazmaz: dosya biçimi aynı olsa da hiçbir yanıt paylaşılmaz."""
    d.yaz(aifs(1.0), bilgi=False)
    deger, _, karar, istek, vurus = sonuc(d)
    assert (deger, karar, istek, vurus) == (2.0, [], 1, 0)


def test_hicbir_komut_paylasimi_acmaz():
    acan = [str(p.relative_to(KOK)) for p in (KOK / "havadrm").rglob("*.py") if p.name != "ortak75.py" and any(k in p.read_text(encoding="utf-8") for k in ("paylas(", "kosu_guvencesi", "say75"))]
    assert acan == [] and o._etkin is None


# --- prova aracı ------------------------------------------------------------------------

def is_kaydi(*x):
    return {"kayit": [["h", str(i), s, ad] for i, (ad, s) in enumerate(x)], "eksik": {}, "eski_onbellek": [], "yedek": [], "s3": {}, "s3_ad": {}, "grib": {}}


def test_hata_ve_kota_tasarruf_sayilmaz():
    ana = is_kaydi(("a", 200))
    kapali = is_kaydi(("a", 200), ("b", 200), ("b", 200))
    acik = is_kaydi(("b", 200), ("b", 200))
    kota = is_kaydi(("b", 429))
    T = lambda x: P.tasarruf(P.tablo(ana, kapali), P.tablo(ana, x), kapali, x)
    assert T(acik) == {"kaynak": {"a": 1, "b": 0}, "toplam": 1}
    assert T(kota) == {"kaynak": {"a": 1, "b": None}, "toplam": None}
    assert T(is_kaydi(("a", "hata"), ("b", 200), ("b", 200)))["kaynak"]["a"] is None
    assert P.tablo(ana, kota)["429"] == {"ana": 0, "deneme": 1}


def test_fark_her_alani_listeler():
    assert P.fark({"a": [1, {"b": 2}], "c": 1}, {"a": [1, {"b": 3}], "d": 1}) == [(".a[1].b", "2", "3"), (".c", "var", "yok"), (".d", "yok", "var")]
    assert P.fark(1, 1.0) and P.fark([1], [1, 2]) and not P.fark({"a": None}, {"a": None})


def test_kayit_yoksa_olcum_yapilmaz(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["prova", "--kayit", str(tmp_path), "--cikti", str(tmp_path / "c")])
    with pytest.raises(SystemExit, match="Kayıt eksik.*Ölçüm yapılmadı"):
        P.main()
    assert not (tmp_path / "c").exists()


def test_prova_bastan_sona_yapay_kayitla(tmp_path):
    """Neredeyse boş YAPAY kayıt: eksikler görünür, ağ kullanılmaz, tek uygun yanıt paylaşılır, ana dosyalar değişmez."""
    from havadrm.analysis import outbreak
    k = tmp_path / "kayit"
    for x in ("yanit", "istek", "s3", "arsiv/ana", "arsiv/deneme"):
        (k / x).mkdir(parents=True)
    (k / "kayit.json").write_text(json.dumps({"an": "2026-12-27T12:40:00+00:00", "son_kosu": {t: {"gefs": "0", "gefs840": "0", "ifs": "0"} for t in ("ana", "deneme")}, "notlar": ["YAPAY"]}))
    meta = {"last_run_initialisation_time": 1798329600, "last_run_availability_time": 1798359000}                    # 27 Aralık 00.00 ve 08.10 UTC
    (k / "yanit" / f"{P._ad(om.META.format(AIFS) + '?{}')}.txt").write_text(json.dumps(meta))
    ist = {"latitude": ",".join(str(p.lat) for p in outbreak.PTS), "longitude": ",".join(str(p.lon) for p in outbreak.PTS), "hourly": ",".join(outbreak.VARS), "models": AIFS,
           "timezone": config.TZ, "forecast_days": 15, "wind_speed_unit": "ms", "temporal_resolution": "hourly_6"}
    Y = aifs(1.0, gun="2026-12-27", noktalar=outbreak.PTS)
    olcu = {"temperature_850hPa": ("°C", 1.0), "wind_direction_850hPa": ("°", 45.0), "wind_speed_850hPa": ("m/s", 5.0), "pressure_msl": ("hPa", 1015.0)}
    for x in Y:
        for v in outbreak.VARS:
            for i in range(51):
                ad = v + (f"_member{i:02d}" if i else "")
                x["hourly"][ad], x["hourly_units"][ad] = [olcu[v][1]] * 60, olcu[v][0]
    (k / "yanit" / f"{net._yol(ensemble.ENS_URL, ist).name}").write_text(json.dumps(Y))
    S = P.prova(k, tmp_path / "c", str(KOK), str(KOK), None, tmp_path / "g")
    assert S["engellenen_ag_denemesi"] == 0
    assert S["istek"]["kapali"]["kayitta_yok"]["ana"] and S["tasarruf"]["acik"]["toplam"] is None              # eksik kayıt sıfır tasarruf diye yazılmaz
    ad = f"ensemble-api.open-meteo.com ensemble {AIFS}"
    assert S["paylasim"]["acik"]["farkli_vurus"] == 1 and "aynı koşu" in S["paylasim"]["acik"]["kararlar"]
    assert (S["istek"]["kapali"]["kaynak"][ad]["deneme"], S["istek"]["acik"]["kaynak"].get(ad, {}).get("deneme", 0)) == (1, 0)
    assert all(S["ana_dosyalar_degismedi"].values()) and S["kesik"] == {"cikis": 3, "sonuc_yazildi": False}
    F = {(k, b): v for k, D in S["deneme_fark"].items() for b, v in D.items() if b != "_yok" and v}
    assert all(not v for D in S["ana_fark"].values() for b, v in D.items() if b != "_yok") and F.keys() == {("acik", "status_kar"), ("defter", "status_kar")}
    for v in F.values():                                                                                  # tek fark: paylaşılan yanıtın korunan asıl indirme saati
        assert len(v) == 1 and v[0][0].endswith(".indirme") and v[0][1:] == ("2026-12-27T12:52+00:00", "2026-12-27T12:40+00:00")
    m = P.metin(S)
    assert "canlı sabahın ölçümü değildir" in m and "latitude" not in json.dumps(S) + m and "41.01" not in m
