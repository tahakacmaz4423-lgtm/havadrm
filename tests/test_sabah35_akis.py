"""Sabah akışı: adımların bağımlılığı, süre sınırı, yazma planının kesintiye dayanıklılığı. Ağ yok; adımlar ve veritabanı sahtedir."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from havadrm.sabah35 import akis, arsiv, gun as gn, ozet

G = "2026-12-30"
AG = akis.ag_var
AN = datetime(2026, 12, 30, 5, 41, tzinfo=timezone.utc)
SAHTE = """
import json, sys, time
from pathlib import Path
ad, veri = sys.argv[1], json.loads(sys.argv[2])
if ad in veri.get("bozuk", []): print("RuntimeError: sunucu https://x yanıt vermedi"); sys.exit(1)
if ad in veri.get("yavas", []): time.sleep(60)
for yol, x in veri["dosya"].get(ad, {}).items():
    p = Path(yol); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(x))
"""


class Depo:
    """Veritabanı aracının kuralları: çağrı bütündür; var olan belge sürümünü ister, olmayan belgeye sürüm verilmez; belge, çağrı ve işlem sınırları."""

    def __init__(self):
        self.d = {}

    def uygula(self, c: dict) -> bool:
        assert set(c) - {"no", "bayt", "idempotencyKey", "arac"} == {"ops" if c["arac"] == "db_write" else "files"}
        L, yeni, toplam = c.get("ops") or c["files"], dict(self.d), 0
        assert 1 <= len(L) <= 50 and len({x["path"] for x in L}) == len(L) and 16 <= len(c["idempotencyKey"]) <= 128
        for x in L:
            assert set(x) <= {"op", "path", "file_path", "data", "ifVersion"} and not x["path"].endswith(("/rapor", "/gecmis", "/takip"))
            v = yeni.get(x["path"], (0, None))[0]
            if x.get("ifVersion", 0) != v:
                return False
            if x["op"] == "delete":
                yeni.pop(x["path"])
                continue
            m = json.dumps(x["data"]) if "data" in x else Path(x["file_path"]).read_text(encoding="utf-8")
            toplam += len(m.encode())
            assert len(m.encode()) <= 224_000 and ("data" in x or Path(x["file_path"]).is_absolute())
            yeni[x["path"]] = v + 1, json.loads(m)
        assert toplam <= 900_000
        self.d = yeni
        return True

    def dokum(self, yol: Path) -> Path:
        """Koleksiyon dökümü alt yolları göstermez; satırlarda ek alanlar vardır."""
        yol.write_text("\n".join(json.dumps({"id": k[9:], "version": v, "updatedAt": "x", "notice": "y", "data": x}) for k, (v, x) in self.d.items() if k.count("/") == 1), encoding="utf-8")
        return yol

    def oku(self) -> dict:
        return {k[9:]: {"version": v, "data": x} for k, (v, x) in self.d.items() if k.count("/") == 1}

    def saglam(self) -> None:
        """İşaretin gösterdiği takım eksiksiz ve kendi içeriğidir; planın yazdığı takımlar birebir duranlardır."""
        H = {}
        for k in self.d:
            if k.startswith("gunluk35/harita/"):
                s, i = k.split("/")[2:]
                H.setdefault(s, set()).add(int(i))
        if I := self.d.get("gunluk35/isaret", (0, None))[1]:
            assert H[I["surum"]] == set(range(I["n"]))
            assert all(self.d[f"gunluk35/harita/{I['surum']}/{i:02d}"][1]["s"] == I["surum"] for i in range(I["n"]))
        if P := self.d.get("gunluk35/plan", (0, None))[1]:
            assert {s: set(range(*x)) for s, x in P["takim"].items()} == H
        assert len(H) <= 2


def takim(D: Depo, k: Path, gun: str, an: datetime, n: int = 7, boy: int = 100) -> list[dict]:
    """Bir sabahın çağrıları: n harita belgesi ve son çağrının belgeleri."""
    d = D.oku()
    s = akis.yeni_surum(an, d)
    H, son = [], {}
    for i in range(n):
        H.append(k / s / f"{i:02d}.json")
        akis._yaz(H[-1], {"s": s, "i": i, "x": "a" * boy})
    for ad, x in (("motor", {"gun": gun}), ("durum", {"gun": gun}), ("isaret", {"gun": gun, "surum": s, "n": n, "kesim": gn.yaz(an)})):
        son[ad] = k / s / f"{ad}.json"
        akis._yaz(son[ad], x)
    return akis.plan(d, k / s, gun, s, H, son)


def gunun(i: int, dk: int = 0) -> tuple[str, datetime]:
    a = datetime(2026, 12, 1 + i, 5, 41 + dk, tzinfo=timezone.utc)
    return str(a.date()), a


def test_plan_her_noktada_kesilse_isaretin_takimi_tamdir(tmp_path):
    def iki(k: Path) -> Depo:
        D = Depo()
        for i in (0, 1):
            for c in takim(D, k / str(i), *gunun(i)):
                assert D.uygula(c)
                D.saglam()
        return D
    n = len(takim(iki(tmp_path / "x"), tmp_path / "x2", *gunun(2)))
    assert n == 4                                                         # eski takımı sil, 4 + 3 harita, son çağrı
    for kes in range(n + 1):
        D = iki(tmp_path / f"a{kes}")
        for c in takim(D, tmp_path / f"b{kes}", *gunun(2))[:kes]:
            assert D.uygula(c)
            D.saglam()
        assert D.d["gunluk35/isaret"][1]["gun"] == gunun(3 if kes > n else 2 if kes == n else 1)[0]
        for c in takim(D, tmp_path / f"c{kes}", *gunun(2, 7) if kes < n else gunun(3)):      # aynı sabahın yeniden denemesi ya da ertesi gün artığı temizler
            assert D.uygula(c)
            D.saglam()
        assert D.d["gunluk35/isaret"][1]["gun"] == gunun(3 if kes == n else 2)[0]


def test_atlanan_ya_da_reddedilen_cagridan_sonrakiler_de_reddedilir(tmp_path):
    for atla in range(3):
        D = Depo()
        L = takim(D, tmp_path / str(atla), *gunun(0), n=12)
        assert len(L) == 4
        assert [D.uygula(c) for i, c in enumerate(L) if i != atla] == [True] * atla + [False] * (3 - atla)
        assert "gunluk35/isaret" not in D.d
        D.saglam()


def test_ayni_cagri_iki_kez_yapilirsa_bozmaz(tmp_path):
    D = Depo()
    for c in takim(D, tmp_path, *gunun(0)):
        assert D.uygula(c) and not D.uygula(c)
        D.saglam()


def test_ayni_kesimle_yeniden_deneme_ayri_surumdur(tmp_path):
    D = Depo()
    assert D.uygula(takim(D, tmp_path / "a", *gunun(0))[0])
    for c in takim(D, tmp_path / "b", *gunun(0)):
        assert D.uygula(c)
        D.saglam()
    assert D.d["gunluk35/isaret"][1]["surum"] == "20261201-0541-2" and set(D.d["gunluk35/plan"][1]["takim"]) == {"20261201-0541-2"}


def test_cagri_sinirlari(tmp_path):
    D = Depo()
    L = takim(D, tmp_path / "a", *gunun(0), n=60, boy=222_000)
    assert max(len(c["files"]) for c in L[:-1]) == 5 and all(c["bayt"] <= 900_000 for c in L)
    assert all(D.uygula(c) for c in L)
    L = takim(D, tmp_path / "b", *gunun(1), n=1)
    assert all(D.uygula(c) for c in L)
    L = takim(D, tmp_path / "c", *gunun(2), n=1)
    assert [len(c.get("ops", [])) for c in L] == [50, 12, 0, 0]           # 60 silme, her çağrıda plan da
    for c in L:
        assert D.uygula(c)
        D.saglam()


def test_plan_yoksa_isarete_bakilir():
    I = {"isaret": {"version": 3, "data": {"surum": "20261229-0541", "n": 4}}}
    assert akis.takimlar(I) == ("20261229-0541", {"20261229-0541": [0, 4]})
    assert akis.takimlar({}) == (None, {})
    assert akis.takimlar({"isaret": {"version": 1, "data": {"surum": "../rapor", "n": 4}}}) == (None, {})


# --- bütün akış ---------------------------------------------------------------------------------------------

@pytest.fixture
def sahne(tmp_path, monkeypatch):
    """calistir(D, kesim=…, bozuk=…, yavas=…, girdi=…) → komutun sonucu; adımlar küçük sahte dosyalar yazar."""
    monkeypatch.setattr(gn, "YER", tmp_path / "gun")
    monkeypatch.setattr(arsiv, "sahne", lambda gun, k: {"an": None, "gunluk": []})
    monkeypatch.setattr(akis, "ag_var", lambda: True)
    (tmp_path / "s.py").write_text(SAHTE)
    kayit = []

    def calistir(D, kesim=AN, bozuk=(), yavas=(), girdi=True, n=6, rapor=True):
        gun, kes = str(kesim.date()), gn.yaz(kesim)
        k = tmp_path / f"girdi{len(kayit)}"
        if girdi:
            akis._yaz(k / f"gunluk35/girdi/{gun}.json", {"bugun": gun})
        if rapor:
            akis._yaz(k / "gunluk35/yayin_rapor.json", {"gun": gun, "ozet": ["Özet."], "tam": True})

        def komutlar(b):
            h, c, s = b["klasor"] / gun, b["cikti"], b["surum"]
            kayit.append({x: json.loads(Path(b[x]).read_text()) if isinstance(b[x], Path) else b[x] for x in ("onceki_j", "onceki_k", "onceki_gun")})
            kat = {"gun": gun, "alan": {"gfs/z500": {}, "iklim/z500": {}}, "urun": {"gfs": {}}, "olcum": {"indirilen_bayt": 2_000_000}}
            dosya = {"indir": {tmp_path / f"gun/{gun}.json": json.loads(json.dumps(gn.Gun(gun, kes, {"gfs": kes}).__dict__)), tmp_path / f"indirme_{gun}.json": {"bayt": 1_000_000, "blok": {}, "sn": 3}},
                     "motor7g": {b["motor"] / "motor.json": {"gun": gun, "kesim": kes, "ekran": {}}, b["motor"] / "motor_hafiza.json": {"gun": gun, "h7f": None, "h7g": None}},
                     "harita7i": {h / "katalog.json": kat},
                     "yz": {h / "y7j.json": {"gun": gun, "adim": {"durum": "tamam"}, "donem": [{"kimlik": "h3", "kume": []}], "hafta": [], "degisim": {}, "durum": {"y7j": {"gun": gun}, "rejim": {"gun": gun}}}},
                     "erken": {h / "y7k.json": {"gun": gun, "adim": {"durum": "tamam"}, "defter": {"gun": gun, "onceki_oz": "0", "satir": ["{}"]}, "durum": {"gun": gun, "oz": "1"}}},
                     "paket": {c / "gunluk35/isaret.json": {"sema": 1, "gun": gun, "surum": s, "kesim": kes, "taban": "harita/" + s, "n": n, "bayt": 1, "meta": {"katalog": kat}}} | {c / f"gunluk35/harita/{s}/{i:02d}.json": {"s": s, "x": i} for i in range(n)}}
            V = json.dumps({"bozuk": list(bozuk), "yavas": list(yavas), "dosya": {a: {str(p): x for p, x in y.items()} for a, y in dosya.items()}})
            return {a: [sys.executable, str(tmp_path / "s.py"), a, V] for a in akis.ADIM}
        monkeypatch.setattr(akis, "komutlar", komutlar)
        c = tmp_path / f"cikti{len(kayit)}-{len(D.d)}"
        s = akis.komut(D.dokum(tmp_path / "depo.jsonl"), k, None, c, gn.yaz(kesim))
        s["_cagri"] = [json.loads(Path(p).read_text()) for p in s["cagri"]["dosya"]]
        return s
    calistir.kayit = kayit
    return calistir


def uygula(D, s):
    for c in s["_cagri"]:
        assert D.uygula(c)
        D.saglam()


def test_ilk_sabah_ikinci_calisma_ve_ertesi_gun(sahne):
    D = Depo()
    s = sahne(D)
    assert s["durum"] == "hazır" and {x["durum"] for x in s["adim"].values()} == {"tamam"} and len(json.dumps(s)) < 5000
    assert set(s["belge"]) == {f"arsiv/gun/{G}", "arsiv", "durum", "analiz", "isaret", "motor", "motor_hafiza"}
    assert sahne.kayit[-1] == {"onceki_j": None, "onceki_k": "tohum", "onceki_gun": None}
    uygula(D, s)
    v = lambda ad: D.d[f"gunluk35/{ad}"]
    I = v("isaret")[1]
    assert I["surum"] == "20261230-0541" and I["onceki"] is None and set(I["meta"]) == {"katalog", "olgu", "yz", "yj", "ye", "senaryo"} and I["adim"]["yz"]["durum"] == "tamam"
    assert (v("analiz")[1]["gun"], v("analiz")[1]["kesim"]) == (v("motor")[1]["gun"], v("motor")[1]["kesim"]) and v("analiz")[1]["olcum"]["indirme_mb"] == 3
    ilk = v(f"arsiv/gun/{G}")
    assert arsiv.oz(ilk[1]) == ilk[1]["oz"] == v("arsiv")[1]["oz"] and v("arsiv")[1]["adet"] == 1 and s["cagri"]["asil"] == s["cagri"]["n"] - 1

    n = len(sahne.kayit)
    assert sahne(D)["durum"] == "bu sabah zaten tamam" and len(sahne.kayit) == n
    s = sahne(D, kesim=AN.replace(hour=9))                                # aynı gün, daha yeni kesim: arşive dokunmaz, "dün" bugün olmaz
    assert sahne.kayit[-1]["onceki_j"] is None and sahne.kayit[-1]["onceki_k"]["gun"] == G and f"arsiv/gun/{G}" not in s["belge"]
    uygula(D, s)
    assert v(f"arsiv/gun/{G}") == ilk and v("isaret")[1]["onceki"]["surum"] == "20261230-0541" and v("arsiv")[1]["oz"] == ilk[1]["oz"] and v("arsiv")[0] == 1

    y = AN.replace(day=31)
    uygula(D, sahne(D, kesim=y))
    assert sahne.kayit[-1]["onceki_j"]["y7j"]["gun"] == G == sahne.kayit[-1]["onceki_gun"] and v("arsiv/gun/2026-12-31")[1]["onceki"] == {"gun": G, "oz": ilk[1]["oz"]}
    uygula(D, sahne(D, kesim=y.replace(hour=8)))                          # ikinci çalışmada "dün" yine 30'udur
    assert sahne.kayit[-1]["onceki_j"]["y7j"]["gun"] == G and sahne.kayit[-1]["onceki_k"]["gun"] == "2026-12-31"
    assert sahne(D)["durum"] == "hata"                                    # eski gün yeni kaydın üstüne yazılmaz


def test_dusen_adim_yalniz_bagli_olani_dusurur(sahne):
    s = sahne(Depo(), bozuk=("motor7g",))
    assert {a for a, x in s["adim"].items() if x["durum"] != "tamam"} == {"motor7g", "harita_senaryo"} and "motor" not in s["belge"] and "isaret" in s["belge"]
    assert "https" not in json.dumps(s, ensure_ascii=False) and s["adim"]["motor7g"]["neden"] == akis.ADIM["motor7g"][1]
    s = sahne(Depo(), kesim=AN.replace(hour=7), bozuk=("indir",))                                   # günün kaydı yok: 7G, 7J, 7K yok; harita7i kendi koşularını seçer
    assert {a for a, x in s["adim"].items() if x["durum"] == "tamam"} == {"tohum", "harita7i", "harita_iklim", "paket"} and {"isaret", "analiz"} <= set(s["belge"])
    s = sahne(Depo(), bozuk=("yz",))
    assert s["adim"]["erken"]["durum"] == "tamam" and {"motor", "isaret"} <= set(s["belge"])
    s = sahne(Depo(), girdi=False, rapor=False)
    assert s["adim"]["motor7g"]["durum"] == "yok" and s["adim"]["yz"]["durum"] == "tamam" and "isaret" in s["belge"]


def test_harita_yoksa_eski_takim_ve_isaret_kalir(sahne):
    D = Depo()
    uygula(D, sahne(D, kesim=AN.replace(day=29)))
    eski = D.d["gunluk35/isaret"]
    s = sahne(D, bozuk=("harita7i",))
    assert s["durum"] == "hazır" and (s["cagri"]["n"], s["cagri"]["asil"]) == (2, 1) and {"motor", "analiz", "durum"} <= set(s["belge"])
    uygula(D, s)
    assert D.d["gunluk35/isaret"] == eski and D.d["gunluk35/motor"][1]["gun"] == G


def test_hicbir_sey_yoksa_cagri_bostur(sahne, tmp_path):
    s = sahne(Depo(), bozuk=("indir", "harita7i"))
    assert s["durum"] == "hata" and s["cagri"]["n"] == 0 and not s["_cagri"] and s["neden"]
    assert akis.ADIM["indir"][1] in s["neden"] and s["adim"]["harita7i"]["neden"] == akis.MODEL_YOK
    (tmp_path / "bozuk.jsonl").write_text('{"id": "isaret"')
    for depo in ("/yok/depo.jsonl", tmp_path / "bozuk.jsonl"):
        s = akis.komut(depo, None, None, tmp_path / "c", gn.yaz(AN))
        assert s["durum"] == "hata" and s["cagri"] == {"n": 0, "dosya": []}


def test_ag_yoksa_hemen_biter(sahne, monkeypatch):
    import httpx

    def yok(u, timeout):
        denen.append(u)
        raise httpx.ConnectError("x")
    denen, gercek = [], AG
    monkeypatch.setattr(httpx, "head", yok)
    assert not gercek(0) and len(denen) == 6
    monkeypatch.setattr(akis, "ag_var", lambda: False)
    s = sahne(Depo())
    assert s["durum"] == "hata" and s["cagri"]["n"] == 0 and "ulaşılamadı" in s["neden"] and {a for a, x in s["adim"].items() if x["durum"] == "tamam"} == {"tohum"}


def test_ozet_ya_da_arsiv_duserse_gerisi_yazilir(sahne, monkeypatch):
    def pat(*_):
        raise KeyError("x")
    monkeypatch.setattr(ozet, "kur", pat)
    monkeypatch.setattr(arsiv, "kur", pat)
    s = sahne(D := Depo())
    assert s["durum"] == "hazır" and f"arsiv/gun/{G}" not in s["belge"] and len(s["not"]) == 2
    uygula(D, s)
    assert D.d["gunluk35/analiz"][1]["gun"] == G and "gunluk35/arsiv" not in D.d and any(x["ad"] == "Günün arşivi" for x in D.d["gunluk35/analiz"][1]["eksik"])


def test_suresi_dolan_adim_cocuklariyla_kapanir(tmp_path, monkeypatch):
    monkeypatch.setitem(akis.ADIM, "yz", (6, "Olmadı."))
    S = akis.Surecler(tmp_path)
    kod = f"import subprocess,sys,time; p=subprocess.Popen(['sleep','60']); open({str(tmp_path / 'no')!r},'w').write(str(p.pid)); print('başladı', flush=True); time.sleep(60)"
    t = time.monotonic()
    assert not S.kos("yz", [sys.executable, "-c", kod]) and time.monotonic() - t < 12
    o = S.sonuc["yz"]
    assert o["durum"] == "hata" and o["neden"] == "Olmadı. Ayrılan süre yetmedi." and "başladı" in o["ayrinti"] and o["bellek_mb"] and not S.acik
    no = int((tmp_path / "no").read_text())
    time.sleep(.3)
    assert not Path(f"/proc/{no}").exists() or Path(f"/proc/{no}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    S.sinir = 0                                                           # toplam süre dolduysa yeni adım başlamaz
    assert not S.kos("tohum", ["true"]) and S.sonuc["tohum"]["durum"] == "yok"
    S.kapat()


def test_adimin_kendi_durumu_ve_teknik_iletisi(tmp_path):
    S = akis.Surecler(tmp_path)
    for y, bek in (({"durum": "yok", "neden": "ECMWF AIFS bu sabah yok."}, ("yok", "ECMWF AIFS bu sabah yok.")), ({"durum": "hata", "neden": "ValueError: x"}, ("hata", akis.ADIM["yz"][1])), ({"durum": "hata", "neden": None}, ("hata", akis.ADIM["yz"][1]))):
        S.sonuc["yz"] = {"durum": "tamam", "sn": 1, "neden": None}
        akis._arac_durumu(S, "yz", {"adim": y})
        assert (S.sonuc["yz"]["durum"], S.sonuc["yz"]["neden"]) == bek
    S.kapat()


def test_durum_siniri_ve_tasima():
    eski = {"gun": "2026-12-29", "y7j": {"gun": "2026-12-29"}, "rejim": None, "karsi": None, "rapor": None}
    D = {"durum": {"version": 1, "data": {"gun": "2026-12-29", "y7k": {"gun": "2026-12-29"}, "hafiza": {"gun": "2026-12-29"}}}}
    b = akis.durum(G, "s", "k", eski, D, None, None, None, None, None, [])
    assert b["y7j"]["gun"] == b["y7k"]["gun"] == b["hafiza"]["gun"] == "2026-12-29" and akis.onceki({"durum": {"data": b}}, G) == eski
    assert akis.onceki(akis.temizle({"durum": {"version": 1, "data": eski | {"y7j": "bozuk"}}}, G)[0], G) == eski | {"y7j": None}
    bu = {"durum": {"version": 1, "data": {"gun": G, "y7j": {"gun": G}}}}    # aynı günün ikinci çalışması ilkinin bölümünü düne döndürmez
    assert akis.durum(G, "s", "k", eski, bu, None, None, None, None, None, [])["y7j"] == {"gun": G}
    b = akis.durum(G, "s", "k", eski | {"rapor": os.urandom(120_000).hex()}, D, None, None, None, None, None, [])
    assert b["once"] is None and akis.onceki({"durum": {"data": b}}, G) == {}


BOZUK = {"durum gun yok": ("durum", {"gun": None}), "durum gun sayı": ("durum", {"gun": 5}), "durum bölümleri": ("durum", {"y7j": "x", "rejim": 3, "karsi": {"gun": 4}, "rapor": [], "y7k": 1}), "y7j günü sayı": ("durum", {"y7j": {"gun": 5}}),
         "gelecekteki gün": ("durum", {"gun": "2099-01-01"}), "plan çift değil": ("plan", {"takim": {"20261230-0541": 5}}), "plan boş": ("plan", {"takim": {}}), "plan metin": ("plan", {"takim": "x", "kullanilan": 7}),
         "işaret kesimi yok": ("isaret", {"kesim": None}), "işaret n metin": ("isaret", {"n": "6"}), "motor günü": ("motor", {"gun": None}), "arşiv özeti yok": ("arsiv", {"oz": None}), "arşiv gelecekte": ("arsiv", {"gun": "2027-12-30"})}


@pytest.mark.parametrize("ad", BOZUK)
def test_bozuk_alan_sabahi_durdurmaz_ve_ertesi_gun_duzelir(sahne, ad):
    D = Depo()
    uygula(D, sahne(D))
    b, x = BOZUK[ad]
    v, y = D.d[f"gunluk35/{b}"]
    D.d[f"gunluk35/{b}"] = v, y | x
    for i in (1, 2):
        s = sahne(D, kesim=AN.replace(day=30 + i) if i < 2 else AN.replace(year=2027, month=1, day=1))
        g = s["gun"]
        assert s["durum"] == "hazır", s
        for c in s["_cagri"][:s["cagri"]["asil"]]:
            assert D.uygula(c)
        D.saglam()
        for c in s["_cagri"][s["cagri"]["asil"]:]:
            D.uygula(c)
        E = [e["ad"] for e in D.d["gunluk35/analiz"][1]["eksik"]]
        assert ("Saklanan kayıtlar" in E) == (i == 1 and b != "arsiv") and D.d[f"gunluk35/arsiv/gun/{g}"][1]["gun"] == g == D.d["gunluk35/arsiv"][1]["gun"]
    A = {k: v for k, (_, v) in D.d.items() if k.startswith("gunluk35/arsiv/gun/")}
    assert [bool(A[k].get("yeniden")) for k in sorted(A)] == [False, b == "arsiv", False]
    D.saglam()
    assert len({k.split("/")[2] for k in D.d if "/harita/" in k}) == 2


def test_bozuk_hafiza_yedekten_doner(sahne, monkeypatch):
    from havadrm import motor7g_sabah
    monkeypatch.setattr(motor7g_sabah, "hafiza_gecerli", lambda H: "gun" in H)
    D = Depo()
    uygula(D, sahne(D))
    D.d["gunluk35/motor_hafiza"] = 1, {"x": 1}
    H, neden = akis.hafiza_sec(D.oku(), "2026-12-31")
    assert H == {"gun": G} | {k: None for k in ("h7f", "h7g")} and "yedeğinden" in neden
    s = sahne(D, kesim=AN.replace(day=31))
    uygula(D, s)
    assert D.d["gunluk35/motor_hafiza_bozuk"][1] == {"x": 1} and D.d["gunluk35/motor_hafiza"][1]["gun"] == "2026-12-31" and any("yedeğinden" in e["neden"] for e in D.d["gunluk35/analiz"][1]["eksik"])
    D.d["gunluk35/motor_hafiza"], D.d["gunluk35/durum"] = (2, {"x": 1}), (2, D.d["gunluk35/durum"][1] | {"hafiza": 5})
    assert akis.hafiza_sec(D.oku(), "2027-01-01")[0] == {"yok": True} and akis.hafiza_sec({}, G) == ({"yok": True}, None)


def test_ayni_gunun_eksik_ikinci_calismasi_ilkini_bozmaz(sahne):
    D = Depo()
    uygula(D, sahne(D))
    s = sahne(D, kesim=AN.replace(hour=9), bozuk=("yz",))
    assert s["durum"] == "bu sabah zaten tamam" and s["cagri"]["n"] == 0 and "yz" in s["neden"]
    D = Depo()
    uygula(D, sahne(D, bozuk=("yz",)))                                    # ilki eksikse ikincisi yazılır; ilk arşiv değişmez ve bu söylenir
    s = sahne(D, kesim=AN.replace(hour=9))
    uygula(D, s)
    assert s["durum"] == "hazır" and "j7" in " ".join(s["not"]) and f"arsiv/gun/{G}" not in s["belge"]


def test_silinen_takimin_adi_yeniden_verilmez(tmp_path):
    D = Depo()
    for i in range(4):
        assert all(D.uygula(c) for c in takim(D, tmp_path / str(i), *gunun(0))[:2])
    K = D.d["gunluk35/plan"][1]["kullanilan"]
    assert len(set(K)) == len(K) >= 3 and akis.yeni_surum(gunun(0)[1], D.oku()) not in K


def test_oldurulen_akisin_adimlari_da_kapanir(tmp_path):
    import signal
    import subprocess
    kod = f"import sys,threading; sys.path.insert(0,{str(Path(__file__).parents[1])!r}); from pathlib import Path; from havadrm.sabah35 import akis; S=akis.Surecler(Path({str(tmp_path)!r})); S.kos('yz',['sh','-c','echo $$ > {tmp_path}/no; sleep 60 & wait'])"
    p = subprocess.Popen([sys.executable, "-c", kod])
    while not (tmp_path / "no").exists() or not (tmp_path / "no").read_text().strip():
        time.sleep(.05)
    time.sleep(.5)
    p.send_signal(signal.SIGKILL)
    p.wait()
    time.sleep(1)
    no = (tmp_path / "no").read_text().strip()
    acik = [q for q in Path("/proc").glob("[0-9]*") if (x := _stat(q)) and x[3] == no and x[0] != "Z"]
    assert not acik


def _stat(p):
    try:
        return (p / "stat").read_text().rsplit(")", 1)[1].split()
    except OSError:
        return None


def test_komut_satirlari_gercek_modullere_gider(tmp_path):
    import importlib.util
    b = {"gun": G, "kesim": gn.yaz(AN), "kat": 1, "dunya": None, "girdi": tmp_path, "klasor": tmp_path, "motor": tmp_path, "cikti": tmp_path, "surum": "s", "onceki_gun": None, "onceki_j": None, "onceki_k": "tohum"}
    C = akis.komutlar(b)
    assert set(C) == set(akis.ADIM) and all(importlib.util.find_spec(c[4]) for c in C.values())
