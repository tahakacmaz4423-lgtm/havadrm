"""Senaryo haritaları: 7G motorunun senaryolarını üye alanlarından haritaya döker (yayın yapmaz).

  python -m araclar.harita_senaryo GÜN ÇIKTI_KLASÖRÜ MOTOR_KLASÖRÜ     sabah: MOTOR_KLASÖRÜ `motor7g_sabah`ın çıktısıdır; ağ yok, üyeler `sabah35.indir`in dosyalarından okunur
  python -m araclar.harita_senaryo GÜN ÇIKTI_KLASÖRÜ                   GÜN: 2026-11-26 | 2026-12-27 | 2026-12-29; motor kayıtlı örnekle yeniden çalışır, eksik üye alanı iner

ÇIKTI_KLASÖRÜ/GÜN altına paketler, katalog kayıtları ve senaryo.json yazılır; haritası üretilemeyen sistem nedeniyle senaryo.json'un "eksik" listesindedir. Üyelerin senaryosu motorun kendi atamasıdır.
Kullanılan üye alanları: 500 hPa yüksekliği, 850 hPa sıcaklığı ve yer basıncı, 1° düğümlerde, dönemin ve iki gün öncesinin 00 UTC'si. Örnek günlerin alanı `.cache/harita7i/uye` altında durur.
Her gün 1° alan, aynı koşunun kayıtlı 2,5° alanıyla ortak düğümlerde karşılaştırılır. İstekte proje adı ve kişisel bilgi yoktur.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from functools import partial
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from araclar.alan7f_kayit import _basla
from araclar.motor7g import bir
from havadrm.analysis import alan7g, analiz35 as a35, fizik7g as f, harita_alan as ha, harita_paket as hp, harita_senaryo as hs, senaryo7g as sn
from havadrm.sources import arsiv, ek7g

KOK = Path(__file__).resolve().parents[1]
O, HAM, SEKTOR = KOK / "ornek", KOK / ".cache" / "harita7i" / "uye", KOK / ".cache" / "7g" / "canli"
GIRDI = {"2026-11-26": "gunluk35_cift/kasim/2026-11-26_0541Z.girdi.json", "2026-12-27": "gunluk35_buyuk/2026-12-27_1240Z.girdi.json", "2026-12-29": "motor7g/2026-12-29.girdi.json"}


def _oku(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def motor(gun: str, k: Path | None = None) -> tuple[dict, dict, dict | None, dict]:
    """(motorun raporu, alan kaydı, 7G'nin önceki hafızası | None, motorun belgesi). k: o sabahın motor çıktısı."""
    if k:
        A = _oku(k / "harita_girdi.json")
        return A, alan7g.oku(k / f"{gun}.alan7g.npz"), A["h7g"], _oku(k / "motor.json")
    h = _oku(O / f"motor7g/{gun}.onceki_hafiza.json")
    p = O / f"motor7g/{gun}.alan7g.npz"
    A, _, _ = bir(p, O / f"motor7f/{gun}.alan.npz", O / GIRDI[gun], _oku(O / f"motor7f/{gun}.onceki_hafiza.json"), h)
    return A, alan7g.oku(p), h, _oku(O / f"motor7g/{gun}.belge.json")


def uyeler(ad: str, run: datetime, gunler: list[str], ex, ag: bool = True) -> dict[str, np.ndarray]:
    """{alan: [üye, gün, enlem, boylam] °C, hPa, m}; ag=False: yalnız `sabah35.indir`in bıraktığı dosyalar. Ağla alan-gün başına bir dosya saklanır, yalnız bütün üyeleri inen saklanır; ölçümü yanındaki olcum.jsonl'dedir."""
    k = HAM / f"{ad}_{run:%Y%m%d%H}"
    adim = dict(zip(*ek7g.adimlar(ad, run)[::-1]))
    if not ag:
        D, _ = ek7g.indir(ad, run, {adim[g]: dict.fromkeys(hs.ALAN, "harita") for g in gunler}, ex, bitis=1.0)
        bos = np.full((len(ek7g.KOSU[ad][1]), *ek7g.BICIM["harita"]), np.nan, "float32")
        return ek7g.birim({a: np.stack([D.get((a, adim[g]), bos) for g in gunler], 1) for a in hs.ALAN})
    yol = lambda a, g: k / f"{a}_{g}.npy"
    istek = {adim[g]: {a: "harita" for a in hs.ALAN if not yol(a, g).exists()} for g in gunler}
    if istek := {s: w for s, w in istek.items() if w}:
        D, o = ek7g.indir(ad, run, istek, ex, sakla=False)
        k.mkdir(parents=True, exist_ok=True)
        gun = {s: g for g, s in adim.items()}
        for (a, s), x in D.items():
            if np.isfinite(x[:, :hs.GUNEY_SATIR]).all():
                y = k / f"yarim_{os.getpid()}.npy"
                np.save(y, x)
                os.replace(y, yol(a, gun[s]))
        with open(k / "olcum.jsonl", "a", encoding="utf-8") as z:
            z.write(json.dumps({"adim": sorted(istek)} | o) + "\n")
    bos = np.full((len(ek7g.KOSU[ad][1]), *ek7g.BICIM["harita"]), np.nan, "float32")
    X = {a: np.stack([np.load(yol(a, g)) if yol(a, g).exists() else bos for g in gunler], 1) for a in hs.ALAN}
    return ek7g.birim(X)


def olcum(ad: str, run: datetime) -> dict:
    p = HAM / f"{ad}_{run:%Y%m%d%H}" / "olcum.jsonl"
    L = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []
    return {"istek": sum(o["istek"] + o["dizin"] for o in L), "indirilen_bayt": sum(o["bayt"] + o["dizin_bayt"] for o in L), "tam_ileti_bayt": sum(o["tam_bayt"] for o in L), "sn": round(sum(o["sn"] for o in L), 1)}


def sektor(ad: str, run: datetime, alan: tuple) -> dict[str, np.ndarray]:
    """Koşunun kayıtlı 2,5° sektör alanları, [üye, gün, 25, 89], motorun birimleriyle."""
    with np.load(SEKTOR / f"{ad}_{run:%Y%m%d%H}.npz") as z:
        X = {a: z[a] for a in alan if a in z.files}
    if "msl" in alan and "msl" not in X:
        with np.load(SEKTOR / f"{ad}_{run:%Y%m%d%H}.msl.npz") as z:
            X["msl"] = z["msl"]
    return ek7g.birim({a: X[a] for a in alan})


def basinc_tamamla(ad: str, run: datetime, ex) -> None:
    """7H'den beri motor yer basıncını saklamıyor; harita için aynı koşunun aynı 2,5° düğümleri bir kez iner."""
    p, q = (SEKTOR / f"{ad}_{run:%Y%m%d%H}{x}.npz" for x in ("", ".msl"))
    if not p.exists() or q.exists() or "msl" in np.load(p).files:
        return
    D, _ = ek7g.indir(ad, run, {s: {"msl": "sektor"} for s in ek7g.adimlar(ad, run)[0]}, ex, sakla=False)
    y = q.with_suffix(".yarim.npz")
    np.savez(y, **ek7g.dizi(ad, run, D, ["msl"]))
    os.replace(y, q)


def denetle(X: dict, S: dict, sira: list[int]) -> dict:
    """1° ve 2,5° alanların ortak düğümleri (her 5°): {alan: [karşılaştırılan değer, en büyük mutlak fark]}."""
    j, i = np.arange(80, 19, -5), np.arange(-90, 76, 5)
    out = {}
    for a in hs.ALAN:
        d = X[a][:, :, 85 - j][..., i + 90] - S[a][:, sira][:, :, ((80 - j) / 2.5).astype(int)][..., ((i + 90) / 2.5).astype(int)]
        out[a] = [int(np.isfinite(d).sum()), float(np.nanmax(np.abs(d)))]              # 7H'den beri sektör kaydında 30° kuzeyin güneyi yoktur
    return out


def referans(gunler: list[str]) -> tuple[np.ndarray, str]:
    """850 hPa sıcaklığının olağanı (°C, 00 UTC), 1° düğümlerde [gün, enlem, boylam], ve kaynağı. Kaynak 1,5°'dir, düğümlere doğrusal taşınır."""
    x = np.stack([ha.iklim("t850", datetime.fromisoformat(g).replace(tzinfo=timezone.utc)) for g in gunler])
    return hs.tasi(x, *hp.dugum("c")), ha.iklim_bilgi()["kaynak"]


def arazi() -> np.ndarray:
    """GEFS'in kendi arazi yüksekliği (m), 1° düğümlerde (pgrb2b, HGT surface); değişmez alan olduğu için depodadır."""
    with np.load(KOK / "havadrm/data/sabah35/gefs_arazi.npz") as z:
        return z["arazi"]


AY = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def donem(ilk: str, son: str) -> str:
    x, y = date.fromisoformat(ilk), date.fromisoformat(son)
    return f"{x.day}–{y.day} {AY[y.month - 1]}" if x.month == y.month else f"{x.day} {AY[x.month - 1]} – {y.day} {AY[y.month - 1]}"


def _gun(g: str) -> str:
    return f"{int(g[8:])} {AY[int(g[5:7]) - 1]}"


def degisim(gun: str, s: dict, K: dict, H: dict | None, S: dict, G: list[str], saat: list[int], yer: np.ndarray, kimlik: str, koy) -> dict:
    """Bugün − dün: kayıtlı 2,5° üye alanlarından, aynı ürünler ve ağırlıklarla, iki sabahın koşularının da kapsadığı aynı günler."""
    B, V = K["bilgi"]["urun"], list(S)
    dun = next((q for q in reversed((H or {}).get("hafta") or []) if q["gun"] < gun), None)      # aynı sabahın ikinci çalışması da dünle karşılaştırılır
    if not dun:
        return {"urun": None, "dun": None, "bolge": [], "not": ["Karşılaştırılacak önceki kayıt yok."]}
    eski = {ad: datetime.fromisoformat(dun["kosu"][ad]) for ad in V if ad in dun["kosu"]}
    yok = [alan7g.KISA[ad] for ad in V if ad not in eski or not (SEKTOR / f"{ad}_{eski[ad]:%Y%m%d%H}.npz").exists()]
    out = {"urun": None, "dun": dun["gun"], "bolge": [], "not": []}
    if yok:
        return out | {"not": [f"Dünkü koşunun üye alanları yok: {', '.join(yok)}. Fark yazılmadı."]}
    eg = {ad: ek7g.adimlar(ad, eski[ad])[1] for ad in V}
    G2 = [g for g in G if all(g in eg[ad] for ad in V)]
    if not G2:
        return out | {"not": ["Dünkü koşular bu dönemi kapsamıyor. Fark yazılmadı."]}
    E_ = {ad: sektor(ad, eski[ad], hs.ALAN) for ad in V}
    al = lambda x, gunler: x[:, [gunler.index(g) for g in G2], :, :67]                  # 90° batı–75° doğu
    D, E = {}, {}
    for a in hs.ALAN:
        y, e = {ad: al(S[ad][a], B[ad]["gun"]) for ad in V}, {ad: al(E_[ad][a], eg[ad]) for ad in V}
        t = {ad: list(range(x.shape[0])) for ad, x in y.items()}
        D[a] = hs.bilesik(K, y, t) - hs.bilesik(K, e, t)
        E[a] = D[a] / np.maximum(hs.yayilim(y, K), 1e-6)
    s2 = [saat[G.index(g)] for g in G2]
    koy(f"dg-{kimlik}", {a: D[a] for a in ("t850", "z500", "msl")}, "b", s2, "türetilmiş: bugünkü − dünkü koşuların ortalaması", ad=f"{_gun(gun)} − {_gun(dun['gun'])}", tur="fark", uye=sum(len(B[ad]["uye"]) for ad in V))
    sinir = hs.fark_siniri(*[min(len(B[ad]["uye"]) for ad in V)] * 2)
    w = [i for i, g in enumerate(G2) if g >= s["pencere"][0]]
    yk = hs.yuksek(yer, "t850")[np.ix_(np.rint(85 - f.LA).astype(int), np.rint(f.LO[:67] + 90).astype(int))]
    N = {"t850": np.where(yk, np.nan, E["t850"]), "z500": E["z500"]}
    out |= {"urun": f"dg-{kimlik}", "sinir": round(sinir, 2), "bolge": hs.bolgeler(*({a: x[a][w] for a in N} for x in (D, E, N)), f.LA, f.LO[:67], [s2[i] for i in w], sinir)}
    if eksik := [g for g in G if g not in G2]:
        out |= {"eksik": eksik, "not": [f"Dünkü koşuların hepsi şu günleri kapsamıyor, fark yazılmadı: {', '.join(map(_gun, eksik))}."]}
    return out


def sistem(gun: str, s: dict, K: dict, H: dict | None, belge: dict, k: Path, ex, ag: bool = True) -> tuple[dict, dict, dict]:
    """Bir sistemin (ya da izlenen haftanın) bütün haritaları: (senaryo.json kaydı, katalog ürünleri, katalog alanları)."""
    B, R = K["bilgi"]["urun"], sn.gruplar(K, *s["pencere"])
    V = [ad for ad, r in R.items() if "neden" not in r]
    istenen = a35.gunler(a35.kaydir(s["pencere"][0], -2), s["pencere"][1])
    G = [g for g in istenen if all(g in B[ad]["gun"] for ad in V)]
    kosu = {ad: datetime.fromisoformat(B[ad]["kosu"]) for ad in V}
    X = {ad: uyeler(ad, kosu[ad], G, ex, ag) for ad in V}
    eksik = [f"{alan7g.KISA[ad]} {a} {g}" for ad in V for a in hs.ALAN for d, g in enumerate(G) if not np.isfinite(X[ad][a][:, d, :hs.GUNEY_SATIR]).all()]
    if eksik:
        raise ValueError(f"{len(eksik)} üye alanı inmedi: {', '.join(eksik[:3])}")
    saat = [24 * (date.fromisoformat(g) - date.fromisoformat(gun)).days for g in G]
    w = slice(G.index(s["pencere"][0]), len(G))
    S = {ad: sektor(ad, kosu[ad], (*hs.ALAN, "u850", "v850")) for ad in V}
    olc = {ad: denetle(X[ad], S[ad], [B[ad]["gun"].index(g) for g in G]) for ad in V}
    N, normal = referans(G)
    yer = arazi()
    N = np.where(yer >= hs.YER_ALTI, np.nan, N)
    kapali, sicak_yok = hs.yuksek(yer, "msl"), hs.yuksek(yer, "t850")
    Y = {ad: X[ad]["msl"].reshape(-1, *X[ad]["msl"].shape[2:]) for ad in V}
    Y = {ad: list(ex.map(partial(hs.merkezler, kapali=kapali), x, chunksize=16)) for ad, x in Y.items()}                # [üye × gün] merkez listeleri
    kimlik = "izlenen" if s["id"] is None else str(s["id"])
    U, A = {}, {}

    def koy(urun: str, D: dict, iz: str, saat: list[int], kaynak: str, **bilgi) -> None:
        U[urun] = bilgi
        for a, x in D.items():
            A[f"{urun}/{a}"] = hp.yaz(k, urun, a, {iz: (saat, x)}, kaynak=kaynak)

    L = []
    for q in s["yol"]["L"]:
        t = q["tur"]
        sira = {ad: [B[ad]["uye"].index(no) for no in R[ad]["tur"].get(t, [])] for ad in V}
        sira = {ad: i for ad, i in sira.items() if i}
        C = {a: hs.bilesik(K, {ad: X[ad][a] for ad in sira}, sira) for a in hs.ALAN}
        n, urun = sum(map(len, sira.values())), f"s-{kimlik}-{t}"
        koy(urun, C, "k", saat, "türetilmiş: üye ortalaması", ad=q["ad"], tur="senaryo", uye=n)
        T = hs.temsil(X, sira, C, w)
        u, ad, i = T[0]
        tad = f"{alan7g.KISA[ad]} " + (f"üye {B[ad]['uye'][i]}" if B[ad]["uye"][i] else "kontrol üyesi")
        koy(urun + "-uye", {a: X[ad][a][i] for a in hs.ALAN}, "k", saat, "ham", ad=tad, tur="uye", kurum=alan7g.AILE[ad], kosu=kosu[ad].strftime("%Y-%m-%dT%H:%MZ"), uye=1)
        Z = hs.rezerv(C["t850"] - N)
        rez = [[saat[d], r["la"], r["lo"], r["min"], r["alan"]] for d, r in enumerate(Z) if r]
        kenar = [_gun(G[d]) for d, r in enumerate(Z) if r and r["kenar"]]
        yol, neden = hs.yol(K, R, t, {ad: (S[ad]["u850"], S[ad]["v850"]) for ad in V})
        M = {str(h): hs.merkez_say(C["msl"][d], [Y[ad][i * len(G) + d] for ad, q_ in sira.items() for i in q_], kapali) for d, h in enumerate(saat)}
        not_ = [f"Ortalama yalnız bu senaryodaki {n} üyenindir; kurumlar eşit ağırlıklıdır. Üye payı olasılık değildir."]
        yok = [_gun(G[d]) for d, r in enumerate(Z) if not r]
        if yok:
            not_.append("Senaryo ortalamasında 850 hPa sıcaklığı hiçbir gün olağandan 4,3 °C ya da daha çok düşük değil; soğuk rezerv yok." if len(yok) == len(G) else f"Senaryo ortalamasında soğuk rezerv bulunmayan günler: {', '.join(yok)}. Üyelerin zamanlaması ayrıştıkça ortalamadaki soğuk zayıflar.")
        if rez and min(hs.km(r[1], r[2], *f.IST) for r in rez) > hs.UZAK_REZERV:
            not_.append("Yazılan soğuk alan bölgeye yaklaşmadan ortalamadan kayboluyor; " + ("İstanbul'a ulaşan soğuk senaryo ortalamasında izlenemiyor." if t in sn.ULASAN else "Türkiye'yi beslemiyor."))
        if kenar:
            not_.append(f"Soğuk alan haritanın dışına taşıyor, alanı eksik ölçüldü: {', '.join(kenar)}.")
        if neden:
            not_.append(neden)
        L.append({"tur": t, "ad": q["ad"], "pay": q["pay"], "ana": t == s["yol"]["ana"], "uye": q["uye"], "urun": urun, "temsil": {"urun": urun + "-uye", "ad": tad, "uzaklik": round(u, 2), "merkez": {str(h): hs.kutudakiler(Y[ad][i * len(G) + d]) for d, h in enumerate(saat)}}, "rezerv": rez, "yol": yol, "merkez": M, "not": not_})

    # modeller arası: GEFS − ECMWF
    ge, ec = [ad for ad in V if alan7g.AILE[ad] == "NCEP"], [ad for ad in V if alan7g.AILE[ad] == "ECMWF"]
    ay = None
    if ge and ec:
        hepsi = {ad: list(range(len(B[ad]["uye"]))) for ad in V}
        D = {a: hs.bilesik(K, {ad: X[ad][a] for ad in ge}, {ad: hepsi[ad] for ad in ge}) - hs.bilesik(K, {ad: X[ad][a] for ad in ec}, {ad: hepsi[ad] for ad in ec}) for a in hs.ALAN}
        E = {a: D[a] / np.maximum(hs.yayilim({ad: X[ad][a] for ad in V}, K), 1e-6) for a in ("t850", "z500")}
        koy(f"ay-{kimlik}", {a: D[a] for a in ("t850", "z500", "msl")} | {a + "n": x for a, x in E.items()}, "k", saat, "türetilmiş: GEFS ortalaması − ECMWF ortalaması", ad="GEFS − ECMWF", tur="fark", uye=sum(map(len, hepsi.values())))
        S_ = {a: hs.ortak(E[a], E[a] - hs.duzey_farki(a) * E[a] / np.where(D[a] == 0, 1, D[a])) for a in E}      # GEFS–ECMWF düzey farkı motorda da çıkarılır
        S_["t850"] = np.where(sicak_yok, np.nan, S_["t850"])
        sinir = hs.fark_siniri(sum(len(hepsi[ad]) for ad in ge), min(len(hepsi[ad]) for ad in ec))
        ay = {"urun": f"ay-{kimlik}", "sinir": round(sinir, 2), "bolge": hs.bolgeler(*({a: x[a][w] for a in E} for x in (D, E, S_)), hs.LA, hs.LO, saat[w], sinir),
              "not": ["İki kurumun koşu saatleri aynı değildir; GEFS'in vade kayması düzeltilmedi. Bölgeler, modellerin bilinen düzey farkı çıkarıldıktan sonra da belirgin kalan yerlerdir."]}

    dg = degisim(gun, s, K, H, S, G, saat, yer, kimlik, koy)
    for x, y in ((ay, "GEFS ve ECMWF ortalamaları"), (dg, "Bugünkü ve dünkü ortalamalar")):
        if x and x["urun"] and len(x["bolge"]) < 3:
            kac, on = len(x["bolge"]), f"{x['sinir']:.2f}".replace(".", ",")
            x["not"].append(f"{y} arasındaki fark " + (f"yalnız {kac} bölgede üye yayılımına göre belirgin" if kac else "hiçbir bölgede üye yayılımına göre belirgin değil") + f" (sınır: yayılımın {on} katı).")
    kart = next((i for i, c in enumerate(belge["ekran"]["kartlar"]) if (c["id"], c["ilk"], c["son"]) == (s["id"], s["ilk"], s["son"])), None)
    return {"kimlik": kimlik, "baslik": donem(s["ilk"], s["son"]), "sistem": s["id"] is not None, "ilk": s["ilk"], "son": s["son"], "pencere": s["pencere"], "saat": saat, "eksik_gun": [g for g in istenen if g not in G], "karttaki": kart,
            "kosu": {ad: B[ad]["kosu"] for ad in V}, "normal": normal, "denetim": olc, "senaryo": L, "kucuk": s["yol"]["kucuk"], "ayrisma": ay, "degisim": dg}, U, A


def main() -> None:
    gun, cikti, sabah = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None
    A, K, H, belge = motor(gun, sabah)
    k = cikti / gun
    k.mkdir(parents=True, exist_ok=True)
    _basla()
    L, eksik = [], []
    with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn"), initializer=_basla) as ex:
        for K_ in () if sabah else ({ad: u["kosu"] for ad, u in K["bilgi"]["urun"].items()}, H["hafta"][-1]["kosu"]):
            for ad, x in K_.items():
                basinc_tamamla(ad, datetime.fromisoformat(x), ex)
        for s in [*A["sistemler"], *([A["izlenen"]] if A["izlenen"] else [])]:
            if not s["yol"] or not s["yol"]["L"]:
                print(gun, s["id"], "senaryo yok:", s.get("neden") or s["yol"]["neden"], flush=True)
                continue
            try:
                J, U, P = sistem(gun, s, K, H, belge, k, ex, not sabah)
            except (ValueError, OSError, KeyError) as e:                     # bir sistemin haritası öbürlerini düşürmez
                eksik.append({"sistem": s["id"], "ilk": s["ilk"], "son": s["son"], "neden": f"{type(e).__name__}: {e}"[:200]})
                print(gun, s["id"], "harita yok:", eksik[-1]["neden"], flush=True)
                continue
            on = tuple(f"{x}-{J['kimlik']}" for x in ("s", "ay", "dg"))
            hp.ekle(k, U, P, sil=tuple(a for a in hp.katalog_oku(k).get("alan", {}) if a.startswith(on) and a not in P))
            L.append(J)
            print(gun, J["kimlik"], J["baslik"], [(x["tur"], x["pay"], x["temsil"]["ad"]) for x in J["senaryo"]], flush=True)
    o = {} if sabah else {ad: olcum(ad, datetime.fromisoformat(u["kosu"])) for ad, u in K["bilgi"]["urun"].items()}
    (k / "senaryo.json").write_text(json.dumps({"sema": 1, "sistem": L, "olcum": o} | ({"eksik": eksik} if eksik else {}), ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(json.dumps(o))
    if eksik and not L:
        raise SystemExit("hiçbir sistemin haritası üretilemedi")


if __name__ == "__main__":
    main()
