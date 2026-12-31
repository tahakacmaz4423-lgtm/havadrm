"""Koşu seçimi ve tek indirme: sabahın bütün üye alanları burada, her ileti bir kez iner; sonraki adımlar dosyadan okur.

  python -m havadrm.sabah35.indir --gun 2026-12-30 --kesim 2026-12-30T05:41Z [--dunya KLASÖR] [--onceki GÜN]

Koşular yalnız kesimde yayımlanmış olanlardan seçilir; her dosyanın yayın anı kendi yanıtından okunur, kesimden sonraki dosya kullanılmaz. `dunya`: ilk komutun bıraktığı 2,5° dünya alanları
(`arsiv.DUNYA`); orada olan (alan, adım) yeniden istenmez, klasör boşsa ya da yoksa günlük alanlar bayt aralığıyla iner. Üretilen dosyalar:

  .cache/7l/gun/<GÜN>.json                       `sabah35.gun.Gun`: koşular, yayın anları, uzandıkları son gün
  .cache/7i_ufuk/canli/<GÜN>/                    gefs_<KOŞU>, gefs1_D, ifs, aifs, durum, ec46, endeks (.npz; biçim `araclar.canli7i`)
  .cache/7g/canli/{gefs,ifs,aifs}_<KOŞU>.npz     2,5° sektör, ham birim [üye, gün, 25, 89]; yer basıncı <...>.msl.npz
  .cache/ek7g/<ürün>_<KOŞU>/                     aynı iletilerin 7F, 7G ve senaryo haritası ızgaraları; motor ve haritalar indirmeden buradan okur
  .cache/7l/indirme_<GÜN>.json                   blok blok istek, bayt, süre, eksik ve neden

Gün kaydı ve ölçüm her bloktan sonra yazılır: komut yarıda kesilse de inen koşular kullanılır (`Gun.tam`). Her bloğun süresi sınırlıdır; süresi dolan ya da inmeyen blok nedeniyle yazılır, koşusu gün kaydında None olur, yerine başka koşu ya da değer konmaz. İkinci çalıştırma tamam olanı yeniden indirmez.
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path
from threading import Thread

import numpy as np

from ..sources import arsiv, ek7g, ek7i
from . import gun as gn

KOK = gn.KOK
CANLI, SEKTOR = KOK / ".cache/7i_ufuk/canli", KOK / ".cache/7g/canli"
G24 = timedelta(days=1)
YOL_GUN = 17                                                              # `senaryo7g.UFUK`: senaryo haritası ve 250 hPa rüzgârı (7G) bundan ileri gün istemez
ANA = ("z500", "t850", "msl")
GEFS = {"gefs_d": 0, "gefs": 1, "gefs2": 2, "gefs3": 3}                   # ad → koşu D'den kaç gün önce
# blok → (bu andan sonra başlamaz, bu andan sonra istek göndermez), sn; öncelik sırasıyla
BUTCE = {"gefs": (30, 240), "ifs": (260, 370), "aifs": (380, 440), "gefs_d": (420, 480), "gefs2": (450, 540), "gefs3": (510, 590)}
SON, SECIM_SN = 600, 60


def _havuz():
    return ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn"))


def _an(s: str | None) -> datetime | None:
    return gn.an(s) if s else None


def _dakika(s: str | None) -> str | None:
    """Yayın anı, dakikaya yukarı yuvarlanmış."""
    return gn.yaz(gn.an(s) + timedelta(seconds=59)) if s else None


# --- koşu seçimi ------------------------------------------------------------------------------------------

def ec_kosu(ad: str, kesim: datetime, bitis: float | None = None) -> tuple[datetime, str] | None:
    """Kesimde son adımının bütün dosyaları yayımlanmış en yeni ECMWF üye koşusu ve o dosyaların yayın anı."""
    ara, _, gun = ek7g.KOSU[ad]
    t = kesim.replace(hour=kesim.hour - kesim.hour % ara, minute=0, second=0, microsecond=0)
    for _ in range(48 // ara + 1):
        Y = [ek7g._an(arsiv._get(u + ek, head=True, bitis=bitis)) for u in ek7g.adres(ad, t, 24 * gun) for ek in (".index", ".grib2")]
        if all(Y) and max(map(datetime.fromisoformat, Y)) <= kesim:
            return t, max(Y, key=datetime.fromisoformat)
        t -= timedelta(hours=ara)
    return None


def gefs_gun(run: datetime, kesim: datetime, bitis: float | None = None) -> int:
    """Kontrol üyesine göre kesimde yayımlanmış kesintisiz son gün; öbür üyeler inerken dosya dosya denetlenir."""
    n = 0
    for y in ek7i.gefs_yayin(run, uyeler=(0,), bitis=bitis):
        if not y or gn.an(y) > kesim:
            break
        n += 1
    return n


# --- ilk komutun bıraktığı alanlar ------------------------------------------------------------------------

def dunya_oku(k: Path | None, ad: str, run: datetime) -> dict[str, dict[int, np.ndarray]]:
    """{alan: {adım: [üye, 61, 144]}}: klasörde duran, üyelerinin en az %90'ı tam olan alan-adımlar; üye sırası `ek7g.KOSU`."""
    from ..analysis import anomali
    p = Path(k or "") / f"{ek7g.MODEL.get(ad)}_{run:%Y%m%d%H}.json"
    if not k or not p.exists():
        return {}
    B, out = json.loads(p.read_text(encoding="utf-8")), {}
    uye = ek7g.KOSU[ad][1]
    yer = [B["uye"].index(m) if m in B["uye"] else None for m in uye]
    for a in B["alan"]:
        z = np.load(p.with_name(f"{p.stem}_{a}.npy"), mmap_mode="r")
        for q, s in enumerate(B["adim"]):
            v = np.stack([np.full(z.shape[-1], np.nan, "f4") if i is None else z[i, q] for i in yer])
            if np.isfinite(v).all(1).mean() >= .9:
                out.setdefault(a, {})[s] = v.reshape(len(uye), *anomali.SHAPE)
    return out


# --- istek listeleri --------------------------------------------------------------------------------------

def istek(ad: str, run: datetime, D: date, var: dict[str, dict]) -> dict[int, dict]:
    """7F, 7G, senaryo haritaları ve 7I–7K'nin bu koşudan okuduğu her şey, ileti başına tek satır: {adım: {alan: ızgaralar}}. var: ilk komuttan kalanlar."""
    from ..analysis import alan7f
    I: dict[int, dict] = {}
    ek = lambda s, a, Z: Z and I.setdefault(s, {}).__setitem__(a, Z)
    for s in ek7g.adimlar(ad, run)[0]:
        g = ((run + timedelta(hours=s)).date() - D).days
        yok = lambda a: s not in var.get(a, {})
        for a in ANA:
            Z = () if ad == "aifs" or not yok(a) else ("dunya",)
            Z += ("b",) if yok(a) else ()
            Z += ("sektor",) if yok(a) and a != "msl" else ()
            ek(s, a, Z + (("harita",) if g <= YOL_GUN else ()))
        if ad in alan7f.STRATO and yok(st := alan7f.STRATO[ad][0]):
            ek(s, st, "dunya")
        for a in ("u850", "v850"):
            ek(s, a, "sektor" if yok(a) else ())
        for a in ("u250", "v250"):
            ek(s, a, "sektor" if g <= YOL_GUN or a == "u250" else ())
    if ad == "gefs":
        for s in range(6, 841, 6):
            ek(s, "yagis", "kutu")
    return I


def istek_yeni(son: int) -> dict[int, dict]:
    """D koşusunun yayımlanmış günleri: 7I–7K'nin 2,5° alanları, 1° ayrıntı, günlük yağış."""
    return {s: {"yagis": "kutu"} | ({a: ("b", "harita") for a in ANA} | {"u250": "sektor"} if s % 24 == 0 else {}) for s in range(6, 24 * son + 1, 6)}


def istek_eski(geri: int) -> dict[int, dict]:
    """D−2 ve D−3: yağış yalnız D+11'den sonra; daha yakın günde hiçbir hesap eski koşunun yağışına bakmaz."""
    return {s: ({"yagis": "kutu"} if s > 24 * (10 + geri) else {}) | (dict.fromkeys(ANA, "b") | {"u250": "sektor"} if s % 24 == 0 else {}) for s in range(6, 841, 6)}


# --- yazma ------------------------------------------------------------------------------------------------

def _dizi(R: dict, a: str, z: str, A: list[int], uye: int, var: dict | None = None) -> np.ndarray:
    """[üye, adım, ...] ham birim; inmeyen NaN. var: ilk komutun dünya alanı, sektöre kesilir."""
    from ..analysis import alan7g
    x = np.full((uye, len(A), *ek7g.BICIM[z]), np.nan, "f4")
    for q, s in enumerate(A):
        v = R.get((a, z, s), R.get((a, s)))
        if v is not None:
            x[:, q] = v
        elif var and s in var:
            x[:, q] = alan7g.sektor(var[s])
    return x


_birim = {"t850": lambda x: x - 273.15, "msl": lambda x: x / 100}


def _yagis(R: dict, uye: int) -> np.ndarray:
    """D+d 00 UTC'de biten 24 saat, mm; altı saatliklerden biri eksikse gün eksiktir."""
    bos = np.full((uye, *ek7g.BICIM["kutu"]), np.nan, "f4")
    return np.stack([sum(R.get(("yagis", 24 * d - k), bos) for k in (18, 12, 6, 0)) for d in ek7i.GUN], 1).astype("f4")


def _sektor_yaz(ad: str, run: datetime, X: dict) -> None:
    SEKTOR.mkdir(parents=True, exist_ok=True)
    for ek, L in (("", [a for a in X if a != "msl"]), (".msl", ["msl"])):
        p = SEKTOR / f"{ad}_{run:%Y%m%d%H}{ek}.npz"
        eski = 0
        if p.exists():
            with np.load(p) as z:
                eski = sum(int(np.isfinite(z[a]).sum()) for a in L if a in z.files)
        if sum(int(np.isfinite(X[a]).sum()) for a in L) > eski:              # duran dosya ancak daha çok değer inmişse yenilenir
            y = p.with_name(f"yarim_{os.getpid()}_{p.name}")
            np.savez(y, **{a: X[a] for a in L})
            os.replace(y, p)


def _bilgi(p: Path) -> dict | None:
    if not p.exists():
        return None
    with np.load(p) as z:
        return json.loads(str(z["bilgi"]))


def _yetisen(yayin: list, kesim: datetime) -> int:
    """Kesimde bütün üyeleriyle yayımlanmış, 1. günden başlayan kesintisiz son vade."""
    return next((i for i, y in enumerate(yayin) if not y or gn.an(y) > kesim), len(yayin))


def _hazir(p: Path, run: datetime, kesim: datetime, *ek: Path) -> dict | None:
    """Aynı koşunun aynı kesimle (ya da bütün günleriyle) yazılmış eksiksiz dosyası; eksik kalan yeniden denenir. Araştırma dosyasının kesimi yazmaz, olduğu gibi kullanılır."""
    b = _bilgi(p)
    ok = b and gn.an(b["kosu"]) == run and all(q.exists() for q in ek) and ("kesim" not in b or not any(b["eksik_alan_gun"].values()) and (b["kesim"] == gn.yaz(kesim) or b.get("son_gun") == 35))
    return b if ok else None


def _eksik(X: dict, ic: dict[str, list[int]]) -> dict[str, int]:
    """{alan: inmesi gerekip eksik kalan üye-gün}; ic: alanın istenen günleri. 1° ızgarada 20° K'nin güneyi hiç inmez."""
    return {a: int((~np.isfinite(X[a][:, g][..., :66, :])).any((-2, -1)).sum()) for a, g in ic.items()}


# --- bloklar ----------------------------------------------------------------------------------------------

def ecmwf(ad: str, run: datetime, gun: str, kesim: datetime, dunya: Path | None, ex, bitis: float) -> dict:
    from araclar import canli7i as cn
    p, s = CANLI / gun / f"{ad}.npz", SEKTOR / f"{ad}_{run:%Y%m%d%H}.npz"
    A, G = ek7g.adimlar(ad, run)
    son = (date.fromisoformat(G[-1]) - date.fromisoformat(gun)).days
    if b := _hazir(p, run, kesim, s, s.with_suffix(".msl.npz")):
        return {"durum": "vardı", "yayin": b["yayin"], "son_gun": son}
    var, n = dunya_oku(dunya, ad, run), len(ek7g.KOSU[ad][1])
    R, o = ek7g.indir(ad, run, istek(ad, run, date.fromisoformat(gun), var), ex, dunya, kesim=kesim, bitis=bitis)
    H = {a: _birim.get(a, lambda x: x)(_dizi(R, a, "harita", A, n)) for a in ANA}
    e = _eksik(H, dict.fromkeys(H, list(range(len(A)))))
    if max(e.values()) == n * len(A):
        raise RuntimeError("hiçbir gün inmedi")
    yayin = _dakika(max((y for y in o.pop("yayin").values() if y), key=datetime.fromisoformat, default=None)) or _dakika(ek7g._an(arsiv._get(ek7g.adres(ad, run, A[-1])[0] + ".index", head=True, bitis=bitis)))
    _sektor_yaz(ad, run, {a: _dizi(R, a, "b" if a in ANA else "sektor", A, n, var.get(a)) for a in (*ek7g.ALAN, "msl")})
    cn.yaz(p, {"gun": gun, "kesim": gn.yaz(kesim), "kosu": gn.yaz(run), "yayin": yayin, "uye": list(ek7g.KOSU[ad][1]), "olcum": o, "eksik_alan_gun": e}, H | {"gecerli": np.array(G)})
    return o | {"durum": "tamam" if not any(e.values()) else "eksik", "eksik": {a: v for a, v in e.items() if v}, "yayin": yayin, "son_gun": son, "ilk_komuttan": sum(map(len, var.values()))}


def gefs(ad: str, gun: str, kesim: datetime, dunya: Path | None, ex, bitis: float) -> dict:
    from araclar import canli7i as cn
    D, geri, n = date.fromisoformat(gun), GEFS[ad], len(ek7i.UYE)
    run = datetime(D.year, D.month, D.day, tzinfo=timezone.utc) - geri * G24
    p, ince = CANLI / gun / f"gefs_{run:%Y%m%d}.npz", CANLI / gun / "gefs1_D.npz"
    s = SEKTOR / f"gefs_{run:%Y%m%d%H}.npz"
    ek = (ince,) if geri == 0 else (s, s.with_suffix(".msl.npz")) if geri == 1 else ()
    if b := _hazir(p, run, kesim, *ek):
        son = _yetisen(b["yayin"], kesim)
        return {"durum": "vardı", "yayin": b["yayin"][son - 1] if son else None, "son_gun": son - geri}
    son = gefs_gun(run, kesim, bitis)
    if not son:
        raise RuntimeError("kesimde yayımlanmış gün yok")
    var = dunya_oku(dunya, "gefs", run) if geri == 1 else {}
    I = istek_yeni(son) if geri == 0 else istek("gefs", run, D, var) if geri == 1 else istek_eski(geri)
    R, o = ek7g.indir("gefs", run, {s: w for s, w in I.items() if s <= 24 * son}, ex, dunya if geri == 1 else None, sakla=geri == 1, kesim=kesim, bitis=bitis)
    A, yay = [24 * d for d in ek7i.GUN], o.pop("yayin")
    yayin = [_dakika(yay.get(a)) for a in A]
    X = {a: _dizi(R, a, "b", A, n, var.get(a)) for a in ANA} | {"u250": _dizi(R, "u250", "sektor", A, n), "yagis": _yagis(R, n)}
    if bos := [d for d, y in zip(ek7i.GUN, yayin) if not y and d <= son and np.isfinite(X["z500"][:, d - 1]).any()]:      # önbellekten ya da ilk komuttan gelen günün anı dosyadan sorulur
        yayin = [y or q for y, q in zip(yayin, ek7i.gefs_yayin(run, bos, bitis=bitis))]
    son = _yetisen(yayin, kesim)
    X = {a: _birim.get(a, lambda x: x)(x) for a, x in X.items()}
    for x in X.values():
        x[:, son:] = np.nan                                               # bir üyesi bile kesimde yayımlanmamış gün yoktur
    ic = {a: [d - 1 for d in range(1, son + 1) if a in I.get(24 * d, {}) or 24 * d in var.get(a, {})] for a in X}
    e = _eksik(X, ic)
    if not son or e["z500"] == n * son:
        raise RuntimeError("hiçbir gün bütün üyeleriyle inmedi")
    b = {"gun": gun, "kesim": gn.yaz(kesim), "kosu": gn.yaz(run), "uye": list(ek7i.UYE), "d": list(ek7i.GUN), "gecerli": [f"{run + d * G24:%Y-%m-%d}" for d in ek7i.GUN], "yayin": yayin, "son_gun": son, "sabah_son_gun": son, "olcum": o,
         "eksik_alan_gun": e, "ilk_yagis": ic["yagis"][0] + 1 if ic["yagis"] else None}
    if geri == 0:
        H = {a: _birim.get(a, lambda x: x)(_dizi(R, a, "harita", A, n)) for a in ANA}
        for x in H.values():
            x[:, son:] = np.nan
        cn.yaz(ince, b, H)
    if geri == 1:
        S = ek7g.adimlar("gefs", run)[0]
        _sektor_yaz("gefs", run, {a: _dizi(R, a, "b" if a in ANA else "sektor", S, n, var.get(a)) for a in (*ek7g.ALAN, "msl")})
    cn.yaz(p, b, X)
    return o | {"durum": "tamam" if not any(e.values()) else "eksik", "eksik": {a: v for a, v in e.items() if v}, "yayin": yayin[son - 1], "son_gun": son - geri, "ilk_komuttan": sum(map(len, var.values()))}


def endeks(gun: str) -> dict:
    """AO, NAO, PNA (NOAA CPC) ve RMM (BoM) günlük değerleri, D−60 … D−2 → canli/<GÜN>/endeks.npz. D−1'in değeri o sabah yayımlanmış olmaz, alınmaz."""
    from .. import net
    from ..sources import mjo, teleconnections as tc
    D, S, neden = date.fromisoformat(gun), {}, {}
    G = [D - k * G24 for k in range(60, 1, -1)]
    for i in tc.INDICES:
        try:
            S[i] = dict(tc.load_observed(i))
        except Exception as e:  # noqa: BLE001  gelmeyen endeks eksiktir, öbürleri sürer
            neden[i] = f"{type(e).__name__}: {e}"[:160]
    try:
        R = mjo.parse_rmm(net.fetch_text(mjo.RMM_URL, ttl=6 * 3600, timeout=60))
        S |= {k: {r["date"]: r[a] for r in R} for k, a in (("rmm1", "rmm1"), ("rmm2", "rmm2"), ("rmm_g", "amp"))}
    except Exception as e:  # noqa: BLE001
        neden["rmm"] = f"{type(e).__name__}: {e}"[:160]
    ad = (*tc.INDICES, "rmm1", "rmm2", "rmm_g")
    p = CANLI / gun / "endeks.npz"
    y = p.with_name(f"yarim_{os.getpid()}_endeks.npz")
    np.savez_compressed(y, gun=np.array([str(g) for g in G]), **{a: np.array([S.get(a, {}).get(g, np.nan) for g in G], "f4") for a in ad})
    os.replace(y, p)
    return {"durum": "eksik" if neden else "tamam", "son": {a: str(max((g for g in G if g in S.get(a, {})), default=None)) for a in ad}} | ({"neden": neden} if neden else {})


def kucukler(gun: str, kesim: datetime, O: dict) -> None:
    """Durum günleri (GFS çözümlemesi, ERA5T), ECMWF 46 gün ve endeksler; birbirinden ve üye bloklarından bağımsız."""
    from araclar import canli7i as cn

    def ec46():
        cn.ec46(gun)
        b = _bilgi(CANLI / gun / "ec46.npz")
        if gn.an(b["yayin"]) > kesim:
            (CANLI / gun / "ec46.npz").unlink()
            raise RuntimeError(f"yayını {b['yayin']}, kesimden sonra")
        return {"durum": "tamam", "kosu": b["kosu"], "yayin": b["yayin"]}

    def durum():
        cn.durum(gun, kesim=kesim)
        return {"durum": "tamam"} | {k: v for k, v in _bilgi(CANLI / gun / "durum.npz").items() if k in ("son_deniz_kar", "eksik")}
    for ad, f in (("durum", durum), ("ec46", ec46), ("endeks", lambda: endeks(gun))):
        t = time.time()
        try:
            O[ad] = f()
        except Exception as e:  # noqa: BLE001  küçük kaynak düşerse nedeni yazılır, öbürleri sürer
            O[ad] = {"durum": "yok", "neden": f"{type(e).__name__}: {e}"[:200]}
        O[ad]["sn"] = round(time.time() - t, 1)


# --- akış -------------------------------------------------------------------------------------------------

def calistir(gun: str, kesim: datetime, dunya: Path | None = None, onceki: str | None = None, kat: float = 1) -> gn.Gun:
    """Gün kaydını döner; bloklar öncelik sırasıyla iner, biri düşerse kalanı sürer. kat: süre sınırlarının katı (yüklü makinede deneme)."""
    from araclar import harita7i
    t0, D0, O = time.time(), gn.an(gun), {}
    (CANLI / gun).mkdir(parents=True, exist_ok=True)
    dunya = Path(dunya) if dunya and Path(dunya).is_dir() else None
    kosu, yayin, son = dict.fromkeys((*GEFS, "ifs", "aifs", "gfs", "hres", "aifs_tek", "ecort", "geort")), {}, {}
    with ThreadPoolExecutor(3) as se:                                     # yanıt vermeyen sunucu öbürünün koşu seçimini bekletmez
        E, KH = {ad: se.submit(ec_kosu, ad, kesim, t0 + SECIM_SN) for ad in ("ifs", "aifs")}, se.submit(harita7i.kosular, D0, kesim)
    T = {ad: x for ad, f in E.items() if (x := f.result())} | {ad: (D0 - g * G24, None) for ad, g in GEFS.items()}
    for u, x in KH.result().items():
        ad = {"ifs": "hres", "aifs": "aifs_tek"}.get(u, u)
        kosu[ad], yayin[ad], son[ad] = gn.yaz(x["kosu"]), gn.yaz(x["yayin"]), (x["kosu"] + timedelta(hours=harita7i.ha.UZUN[u]) - D0).days
    O["secim"] = {"sn": round(time.time() - t0, 1)}
    yan = Thread(target=kucukler, args=(gun, kesim, O), daemon=True)
    yan.start()

    def kaydet(tam: bool) -> tuple[gn.Gun, dict]:
        G = gn.Gun(gun, gn.yaz(kesim), dict(kosu), dict(yayin), dict(son), onceki, tam)
        G.kaydet()
        ENS = [O[a] for a in BUTCE if a in O]
        top = lambda *k: sum(x.get(a, 0) for x in ENS for a in k)
        o = {"gun": gun, "kesim": G.kesim, "tam": tam, "blok": {a: dict(x) for a, x in list(O.items())}, "istek": top("istek", "dizin"), "bayt": top("bayt", "dizin_bayt"), "tam_bayt": top("tam_bayt", "dizin_bayt"), "sn": round(time.time() - t0, 1),
             "bellek_mb": [resource.getrusage(w).ru_maxrss // 1024 for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]}
        (gn.YER.parent / f"indirme_{gun}.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
        return G, o
    with _havuz() as ex:
        for ad, (bas, bit) in BUTCE.items():
            t, bas, bit = time.time(), bas * kat, bit * kat
            try:
                if ad not in T:
                    raise RuntimeError("kesimde tamamlanmış koşu yok")
                if t - t0 > bas + O["secim"]["sn"]:                      # kapalı bir sunucu koşu seçimini uzattıysa öbürünün hakkı yanmaz
                    raise TimeoutError(f"süre doldu ({bas:.0f} sn)")
                O[ad] = ecmwf(ad, T[ad][0], gun, kesim, dunya, ex, t0 + bit) if ad in ("ifs", "aifs") else gefs(ad, gun, kesim, dunya, ex, t0 + bit)
                kosu[ad], yayin[ad], son[ad] = gn.yaz(T[ad][0]), O[ad]["yayin"], O[ad]["son_gun"]
            except Exception as e:  # noqa: BLE001  inmeyen blok nedeniyle yazılır, öbürleri sürer
                O[ad] = {"durum": "yok", "neden": f"{type(e).__name__}: {e}"[:200]}
            O[ad] |= {"kosu": kosu[ad], "blok_sn": round(time.time() - t, 1)}
            print(f"{time.time() - t0:.0f} sn", ad, {k: O[ad].get(k) for k in ("durum", "neden", "kosu", "son_gun", "istek", "dizin", "bayt", "sn") if O[ad].get(k) is not None}, flush=True)
            kaydet(False)
    yan.join(max(5, SON * kat - (time.time() - t0)))
    for ad in ("durum", "ec46", "endeks"):
        O.setdefault(ad, {"durum": "yok", "neden": "süre doldu"})
    G, o = kaydet(True)
    print(f"{o['sn']:.0f} sn bitti: {o['istek']} istek, {o['bayt'] / 1e6:.0f} MB, bellek {o['bellek_mb']} MB", flush=True)
    return G


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--gun", required=True)
    a.add_argument("--kesim", required=True, help="UTC, ör. 2026-12-30T05:41Z")
    a.add_argument("--dunya", type=Path, help="ilk komutun bıraktığı dünya alanları")
    a.add_argument("--onceki", help="durumu geri yüklenen son analiz günü")
    a.add_argument("--sure-kati", type=float, default=1, help="blokların süre sınırı kaç katına çıksın")
    a = a.parse_args()
    calistir(a.gun, gn.an(a.kesim), a.dunya, a.onceki, a.sure_kati)
    sys.stdout.flush()
    os._exit(0)                                                           # yanıt bekleyen küçük kaynak ipliği çıkışı tutmasın


if __name__ == "__main__":
    main()
