"""Kaynak bozulunca: yalnız o parça düşer, neden yazılır, eksik veri "kar yok" diye sunulmaz."""
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from havadrm import app_data, net
from havadrm.analysis import nowcast, senaryo, uzman
from havadrm.sources import arsiv, mgm_radar

from .test_core import _firtina, _uzman_gun
from .test_radar import _bant


def _patla(*a, **k):
    raise RuntimeError("beklenmedik")


def _radar(kod="ist"):
    if kod != "ist":
        raise OSError("resim bozuk")
    t0 = datetime.now(timezone.utc) - timedelta(minutes=8)
    st = _bant(60, hiz=-20)
    return [mgm_radar.Frame(t0 - timedelta(minutes=6 * (len(st) - 1 - i)), z) for i, z in enumerate(st)]


def test_her_sey_bozukken_rapor_cokmez(monkeypatch, tmp_path):
    for y, ad in ((app_data.src, "open_meteo"), (app_data.radar, "load"), (app_data.florya, "son"), (app_data, "build_report")):
        monkeypatch.setattr(y, ad, _patla)
    r = app_data.build("hepsi", str(tmp_path))
    assert {f["path"] for f in r["files"]} == {"meta/radar", "meta/kar"} and r["bildirim"] is None
    assert {e.split(":")[0] for e in r["errors"]} >= {"Radar", "Saatlik atmosfer verisi", "Florya ölçümü", "Kar raporu"}


def test_model_yokken_saatlik_tahminin_uzerine_yazilmaz(monkeypatch, tmp_path):
    """Radar çalışır, atmosfer modelleri çalışmaz: 3 saatlik radar satırları 72 saatlik tahmin yerine geçmez, yağış türü uydurulmaz."""
    monkeypatch.setattr(app_data.src, "open_meteo", _patla)
    monkeypatch.setattr(app_data.radar, "load", _radar)
    monkeypatch.setattr(app_data.radar, "bulut_tepesi", _patla)
    monkeypatch.setattr(app_data.radar, "yukari", _patla)
    monkeypatch.setattr(app_data.florya, "son", lambda h: None)
    monkeypatch.setattr(app_data.marine, "load", _patla)
    net.STALE.append(("ornek.org", 7200))
    docs, hata = app_data.radar_docs(e := []), e
    net.STALE.clear()
    assert "radar_info" in docs and "radar_sim" in docs and "hourly" not in docs
    assert (docs["radar_info"].get("florya") or {}).get("tur") is None
    assert any(x.startswith("Balıkesir radarı") for x in hata) and any("2 saat önceki veri" in x for x in hata)


def test_saatlik_belge_sinira_sigar(monkeypatch):
    now = datetime(2026, 1, 10, 9, tzinfo=timezone.utc)
    rows = app_data.hourly.build({"GFS": _firtina(now)}, now, None, None, sst=9.0)
    h = {"districts": {str(i): {"rows": list(rows)} for i in range(3)}}
    monkeypatch.setattr(app_data, "LIMIT", 100)
    app_data.kucult(h)
    assert {len(x["rows"]) for x in h["districts"].values()} == {48}


def test_haftalik_alanlarda_uye_sirasi_kaymaz():
    a, b = np.arange(36.0).reshape(12, 3), np.arange(36.0).reshape(12, 3) + 100
    b[4, 1] = np.nan                                       # bir üyenin tek alanı eksik
    h = {"z500": [(["g"], a), None], "t850": [(["g"], b), None]}
    arsiv.ortak_uyeler(h)
    x, y = h["z500"][0][1], h["t850"][0][1]
    assert x.shape == y.shape == (11, 3) and np.all(y - x == 100) and h["z500"][1] is None
    b[:5] = np.nan
    h = {"z500": [(["g"], a)], "t850": [(["g"], b)]}
    arsiv.ortak_uyeler(h)
    assert h == {"z500": [None], "t850": [None]}


def test_uzak_veri_yokken_kar_ihtimali_ciddi_denmez():
    t = date(2026, 12, 23)
    y = {"start": "2027-01-04", "end": "2027-01-06", "ad": "4–6 Ocak", "lead": 12, "pay": .07, "base": .14, "isabet": .08, "uye": [7, 100], "m": {"ecmwf": [7, 100]}}
    kd = [{"hi": 5, "var": False, "ad": "24–28 Aralık", "on": 9, "tk": 8}, {"hi": 9, "var": False, "ad": "29 Aralık – 1 Ocak", "on": 9, "tk": 7}]
    k = senaryo.karar(y, None, kd)
    assert k["hedef"] == "yok" and k["baslik"] == "1 Ocak gününe kadar kar beklemiyorum"
    u = uzman.build({"days": [_uzman_gun(t, i) for i in range(16)], "karar": k | {"yakin": y, "kademe": kd}, "sst": {"sst": 9.0}})
    assert "ciddi" not in " ".join(u["ozet"]) and "1 Ocak gününe kadar" in " ".join(u["ozet"]) and "takvim tek başına 8" in u["guven"]


def test_yer_adi_ekleri():
    e = nowcast._ek
    assert [e(a, "e") for a in ("Florya", "Şile", "Fatih", "Beykoz", "Kadıköy", "Adalar")] == ["Florya'ya", "Şile'ye", "Fatih'e", "Beykoz'a", "Kadıköy'e", "Adalar'a"]
    assert [e(a, "de") for a in ("Florya", "Beşiktaş", "Fatih", "Silivri")] == ["Florya'da", "Beşiktaş'ta", "Fatih'te", "Silivri'de"]


def test_en_yakin_kucuk_hucre_asil_yagisi_gizlemez():
    y, x = np.mgrid[0:mgm_radar.SIZE, 0:mgm_radar.SIZE]
    cx, cy = mgm_radar.to_xy(41.01, 28.98)
    km = mgm_radar.KM_PER_PX
    z = np.where(np.hypot(x - cx - 100 / km, y - cy - 60 / km) < 5, 20.0, 0) + np.where(np.hypot(x - cx + 190 / km, y - cy) < 60, 25.0, 0)
    F = [mgm_radar.Frame(datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=6 * i), z.astype("float32")) for i in range(8)]
    mv = {"u": np.zeros(z.shape), "v": np.zeros(z.shape), "source": "radar"}
    t = nowcast.interpret(F, mv, {m: np.zeros(z.shape) for m in (10, 20)}, [], (41.01, 28.98), False)["lines"]
    assert "güneydoğu" in t[0] and any("asıl geniş yağış batı" in s for s in t)


@pytest.mark.parametrize("yanit", ([], [{}], None, [{"hourly": {"time": [], "sea_surface_temperature": []}}]))
def test_bos_deniz_yaniti_mevsim_ortalamasina_doner(monkeypatch, yanit):
    monkeypatch.setattr(app_data.marine, "fetch_json", lambda *a, **k: yanit)
    x = app_data.marine.load()
    assert x["yedek"] and 5 < x["sst"] < 27


def test_deniz_verisi_bozulunca_radar_ve_saatlik_tahmin_surer(monkeypatch, tmp_path):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    monkeypatch.setattr(app_data.src, "open_meteo", lambda N: {p.key: {"GFS": _firtina(now)} for p in N})
    monkeypatch.setattr(app_data.radar, "load", _radar)
    monkeypatch.setattr(app_data.radar, "bulut_tepesi", _patla)
    monkeypatch.setattr(app_data.radar, "yukari", _patla)
    monkeypatch.setattr(app_data.florya, "son", lambda h: None)
    monkeypatch.setattr(app_data.marine, "load", _patla)
    r = app_data.build("radar", str(tmp_path))
    assert {"radar/info", "forecast/hourly"} <= {f["path"] for f in r["files"]} and any(e.startswith("Deniz sıcaklığı") for e in r["errors"])
    d = json.loads((tmp_path / "status_radar.json").read_text())
    assert d["radar"] == json.loads((tmp_path / "radar_info.json").read_text())["generated"] == d["saatlik"]


class _Sunucu:
    """Sahte saat ve istemci: `acik(an)` False iken bağlanılamaz; her deneme 0,1 sn sürer."""

    def __init__(self, monkeypatch, acik):
        self.an, self.n, self.acik = 1000.0, 0, acik
        monkeypatch.setattr(arsiv, "_client", self)
        monkeypatch.setattr(arsiv, "_sessiz", {})
        monkeypatch.setattr(arsiv.time, "time", lambda: self.an)
        monkeypatch.setattr(arsiv.time, "sleep", self.gec)

    def gec(self, s):
        self.an += s

    def request(self, *a, timeout, **k):
        import httpx
        self.n, self.an, self.sure = self.n + 1, self.an + .1, timeout
        if not self.acik(self.an - 1000):
            raise httpx.ConnectError("x")
        return httpx.Response(200, content=b"abc")


def test_suresiz_istek_her_zaman_bes_kez_denenir(monkeypatch):
    s = _Sunucu(monkeypatch, lambda t: t > 1000)
    assert [arsiv._get("https://a/x") for _ in range(6)] == [None] * 6 and s.n == 30 and s.sure == 60
    s.an += 1000
    assert arsiv._get("https://a/x").content == b"abc"


def test_sureli_istek_kesintiyi_bekler_ve_suresinde_biter(monkeypatch):
    s = _Sunucu(monkeypatch, lambda t: t > 40)                            # 40 saniyelik kesinti istek kaybettirmez
    assert arsiv._get("https://a/x", bitis=1200).content == b"abc" and s.an < 1050 and not arsiv._sessiz
    s = _Sunucu(monkeypatch, lambda t: False)
    assert arsiv._get("https://a/x", bitis=1020) is None and s.an <= 1021 and s.sure <= 20
    s = _Sunucu(monkeypatch, lambda t: False)                             # hiç açılmayan sunucuda bekleme SESSIZ kadardır, sonraki istekler tek denemedir
    assert arsiv._get("https://a/x", bitis=2000) is None and arsiv.SESSIZ < s.an - 1000 < arsiv.SESSIZ + 10
    n = s.n
    assert arsiv._get("https://a/y", bitis=2000) is None and s.n == n + 1
    assert arsiv._get("https://b/x", bitis=s.an + 5) is None and s.n > n + 3      # öbür sunucunun sayacı ayrıdır
