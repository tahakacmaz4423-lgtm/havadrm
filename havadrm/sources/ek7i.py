"""7I/B'nin canlı girdileri: GEFS üyeleri (iki ızgara, günlük yağış), GFS çözümlemesi, ERA5/ERA5T anları, EC46 haftalık sapmaları. Kapalı 35 günlük motor dışında kimse çağırmaz.

Her ileti kendi başlığından denetlenir (koşu, saat, üye, alan, düzey); inmeyen NaN kalır. GEFS'in 35 günü iki parçada yayımlanır: 384 saate kadar koşu günü sabah 06.30 UTC'de, kalanı
ertesi gün 01–03.30 UTC'de. Bu yüzden D sabahında D koşusunun yalnız 16 günü vardır; `yayin` her vadenin yayın anını taşır.
`arco` numcodecs ister: yalnız işlev içinde yüklenir.
"""
from __future__ import annotations

import struct
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import numpy as np

from ..analysis import fizik7g as f
from . import arsiv, ek7g, kismi

GUN = tuple(range(1, 36))
UYE = ek7g.KOSU["gefs"][1]
ALAN = ("z500", "t850", "msl", "u250")
B_NOKTA = tuple((float(a), float(o)) for a in f.LA for o in f.LO)
H_NOKTA = ek7g._nokta("harita", 20.0)                                     # 1°: 85–20° K, 90° B–75° D; daha güneyi NaN kalır
KUTU = tuple(np.arange(-1, 1.01, .5))                                     # 0,5° düğümler 2,5°'lik kutuyu tam örter
KUTU_NOKTA = tuple((float(a + y), float(o + x)) for a in f.LA for o in f.LO for y in KUTU for x in KUTU)
KUTU_AGIR = np.array([np.cos(np.radians(a + y)) for a in f.LA for _ in f.LO for y in KUTU for _ in KUTU]).reshape(-1, 25)
KUTU_AGIR /= KUTU_AGIR.sum(1, keepdims=True)
PAY_YAGIS = .52
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
ARCO = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
ARCO_DUZEY = (1, 2, 3, 5, 7, 10, 20, 30, 50, 70, 100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 775, 800, 825, 850, 875, 900, 925, 950, 975, 1000)


def kutu(x: np.ndarray) -> np.ndarray:
    """`KUTU_NOKTA` değerleri → [25, 89] kutu ortalaması."""
    return (x.reshape(-1, 25) * KUTU_AGIR).sum(1).reshape(len(f.LA), len(f.LO))


def birikim_kimlik(b: bytes) -> dict:
    """Aralık birikimi (ürün şablonu 4.8 tek koşu, 4.11 topluluk): `kismi.kimlik` anahtarları, "saat" aralığın sonu, "sure" saat; tek koşuda üye 0."""
    S = kismi._bolumler(b)
    p, q = S[1][0], S[4][0]
    u = lambda o, n: int.from_bytes(b[q + o - 1:q + o - 1 + n], "big")
    k = {8: 0, 11: 3}.get(u(8, 2))
    if k is None or u(18, 1) != 1 or u(23, 1) != 1 or u(42 + k, 1) != 1 or u(47 + k, 1) != 1 or u(49 + k, 1) != 1:      # saat birimi, yer yüzeyi, tek aralık, birikim, süre birimi saat
        raise kismi.Tam("birikim şablonu")
    kosu = datetime(int.from_bytes(b[p + 12:p + 14], "big"), *b[p + 14:p + 19], tzinfo=timezone.utc)
    son = datetime(u(35 + k, 2), *b[q + 36 + k:q + 41 + k], tzinfo=timezone.utc)
    return {"kosu": kosu, "saat": round((son - kosu).total_seconds() / 3600), "uye": b[q + 35] if k else 0, "alan": (b[6], b[q + 9], b[q + 10]), "sure": u(50 + k, 4)}


def yagis_coz(b: bytes, run: datetime, saat: int, uye: int, nokta: tuple = KUTU_NOKTA) -> np.ndarray:
    """Altı saatlik birikim, mm; başlığı tutmuyorsa ValueError."""
    k = birikim_kimlik(b)
    if (k["kosu"], k["saat"], k["uye"], k["alan"], k["sure"]) != (run, saat, uye, (0, 1, 8), 6):
        raise ValueError(f"istenen birikim değil: {k}")
    return kismi.coz(b, nokta)


# --- GEFS üyeleri -----------------------------------------------------------------------------------------

def _gefs_dosya(gorev) -> list[tuple]:
    """(koşu, adım, üye, alanlar, 1° de mi) → [((alan, ızgara, üye, adım), değer)], ölçüm ("#", istek, bayt)."""
    run, s, m, alan, ince = gorev
    url = arsiv._ge_url(run, s, m)
    r = arsiv._get(url + ".idx")
    if r is None:
        return [("#", 1, 0)]
    out, ist, bay = [], 1, len(r.content)
    X = [x.split(":") for x in r.text.splitlines() if x]
    ad = {ek7g._GE[a]: a for a in alan if a != "yagis"} | ({("APCP", "surface"): "yagis"} if "yagis" in alan else {})
    for i, x in enumerate(X):
        a = ad.get((x[3], x[4]))
        if a is None or a == "yagis" and x[5] != f"{s - 6}-{s} hour acc fcst":
            continue
        o, son = int(x[1]), int(X[i + 1][1]) if i + 1 < len(X) else None
        if son is None:                                                   # dosyanın son iletisi (yer basıncı): boyu dizinde yazmaz
            h, ist = arsiv._get(url, head=True), ist + 1
            if h is None:
                continue
            son = int(h.headers["content-length"])
        n = son - o
        w = min(n, int(n * (PAY_YAGIS if a == "yagis" else ek7g.PAY["ge"][a, 20.0])) + 300)
        q = arsiv._get(url, (o, o + w))
        ist, bay = ist + 1, bay + w
        if q is None:
            continue
        b = q.content
        while True:
            try:
                if a == "yagis":
                    out.append(((a, "b", m, s), kutu(yagis_coz(b, run, s, m)).astype("f4")))
                else:
                    par, duzey = ek7g.KIMLIK[a]
                    kim = {"kosu": run, "saat": s, "uye": m, "alan": (0, 3, 1) if a == "msl" else par, "duzey": duzey}
                    ikiz = ince and a != "u250"
                    v = kismi.coz(b, B_NOKTA + H_NOKTA if ikiz else B_NOKTA, kim)
                    out.append(((a, "b", m, s), v[:len(B_NOKTA)]))
                    if ikiz:
                        out.append(((a, "h", m, s), v[len(B_NOKTA):]))
            except kismi.Kisa:
                if len(b) < n and (q := arsiv._get(url, (o + len(b), o + n))) is not None:
                    ist, bay, b = ist + 1, bay + n - len(b), b + q.content
                    continue
            except (kismi.Tam, ValueError):                               # başka koşuya ait ya da bozuk ileti eksik kalır
                pass
            break
    return out + [("#", ist, bay)]


def gefs(run: datetime, ex, alan=(*ALAN, "yagis"), ince: bool = False, gunler=GUN) -> tuple[dict, dict]:
    """→ ({alan: [31, 35, 25, 89]; ince ise "h_" + alan: [31, 35, 71, 166]}, ölçüm). z500 m, t850 °C, msl hPa, u250 m/s; yagis: D+d 00 UTC'de biten 24 saat, mm."""
    I = [(run, 24 * d, m, tuple(alan), ince) for d in gunler for m in UYE]
    if "yagis" in alan:
        I += [(run, 24 * d - k, m, ("yagis",), False) for d in gunler for m in UYE for k in (18, 12, 6)]
    R = arsiv._parallel(ex, _gefs_dosya, I)
    B = {a: np.full((len(UYE), len(GUN), len(f.LA) * len(f.LO)), np.nan, "f4") for a in alan if a != "yagis"}
    H = {a: np.full((len(UYE), len(GUN), int(np.prod(ek7g.BICIM["harita"]))), np.nan, "f4") for a in B if a != "u250"} if ince else {}
    Y = np.full((len(UYE), len(GUN), 4, len(f.LA), len(f.LO)), np.nan, "f4")
    olc = {"istek": 0, "bayt": 0, "alan": 0}
    for x in R:
        if x[0] == "#":
            olc["istek"], olc["bayt"] = olc["istek"] + x[1], olc["bayt"] + x[2]
            continue
        (a, z, m, s), v = x
        olc["alan"] += 1
        j = UYE.index(m)
        if a == "yagis":
            Y[j, (s - 1) // 24, ((s - 1) % 24) // 6] = v
        elif z == "b":
            B[a][j, s // 24 - 1] = v
        else:
            H[a][j, s // 24 - 1, :len(v)] = v
    cev = {"t850": lambda q: q - 273.15, "msl": lambda q: q / 100}
    out = {a: cev.get(a, lambda q: q)(x).reshape(len(UYE), len(GUN), len(f.LA), len(f.LO)) for a, x in B.items()}
    out |= {"h_" + a: cev.get(a, lambda q: q)(x).reshape(len(UYE), len(GUN), *ek7g.BICIM["harita"]) for a, x in H.items()}
    if "yagis" in alan:
        out["yagis"] = Y.sum(2)                                           # altı saatliklerden biri eksikse gün eksiktir
    return out, olc


def gefs_yayin(run: datetime, gunler=GUN, uyeler=UYE, bitis: float | None = None) -> list[str | None]:
    """d = 1..35 vadesinin 31 üyesinden SON yazılanın yayın anı (UTC, yukarı yuvarlanmış dakika); bir üyesi bile yoksa None.

    Üyeler sırayla yazılmaz: 26 Kasım 2026'nın 11. gününde 30. üye 05.39'da, 25. üye 05.47'de çıktı. Yalnız son numaralı üyeye bakmak kesimden sonraki alanı içeri alırdı."""
    def an(x):
        r = arsiv._get(arsiv._ge_url(run, 24 * x[0], x[1]) + ".idx", head=True, bitis=bitis)
        return parsedate_to_datetime(r.headers["last-modified"]) if r is not None else None
    with ThreadPoolExecutor(16) as ex:
        T = list(ex.map(an, [(d, m) for d in gunler for m in uyeler]))
    out = dict.fromkeys(GUN)
    for i, d in enumerate(gunler):
        L = T[i * len(uyeler):(i + 1) * len(uyeler)]
        out[d] = f"{max(L) + timedelta(seconds=59):%Y-%m-%dT%H:%MZ}" if all(L) else None
    return [out[d] for d in GUN]


# --- GFS çözümlemesi (durumun ERA5T'nin yetişmediği günleri) ------------------------------------------------

_GFS = {"z500": ("HGT", "500 mb"), "z50": ("HGT", "50 mb"), "t850": ("TMP", "850 mb"), "msl": ("PRMSL", "mean sea level"), "u250": ("UGRD", "250 mb"), "u50": ("UGRD", "50 mb")}
_GFS_KIM = {"z500": ((0, 3, 5), 500), "z50": ((0, 3, 5), 50), "t850": ((0, 0, 0), 850), "msl": ((0, 3, 1), 0), "u250": ((0, 2, 2), 250), "u50": ((0, 2, 2), 50), "tp": ((0, 1, 8), 0)}


def _gec(r, kesim: datetime | None) -> bool:
    """Dosya kesimden sonra yayımlanmış ya da yayın anı yazmıyor."""
    return bool(kesim) and ((y := ek7g._an(r)) is None or datetime.fromisoformat(y) > kesim)


def gfs_ileti(an: datetime, alan: str, kesim: datetime | None = None) -> np.ndarray | None:
    """GFS'in 0,5° küresel alanı [361, 720] (90→−90, 0→359,5): çözümleme anı; "tp": aynı koşunun 0–6 saatlik yağışı (mm). Bütün ileti iner, eccodes çözer; başlık denetlenir. Kesimden sonra yayımlanmışsa None."""
    import eccodes as ec
    url = f"{GFS}/gfs.{an:%Y%m%d}/{an:%H}/atmos/gfs.t{an:%H}z.pgrb2.0p50.f{6 if alan == 'tp' else 0:03d}"
    r = arsiv._get(url + ".idx")
    if r is None or _gec(r, kesim):
        return None
    X = [x.split(":") for x in r.text.splitlines() if x]
    for i, x in enumerate(X[:-1]):
        if ((x[3], x[4]) == _GFS.get(alan) and x[5] == "anl") or (alan == "tp" and (x[3], x[4], x[5]) == ("APCP", "surface", "0-6 hour acc fcst")):
            q = arsiv._get(url, (int(x[1]), int(X[i + 1][1])))
            if q is None:
                return None
            h = ec.codes_new_from_message(q.content)
            try:
                g = lambda k: ec.codes_get(h, k)
                par, duzey = _GFS_KIM[alan]
                k = (f"{g('dataDate')}{g('dataTime') // 100:02d}", g("endStep"), (g("discipline"), g("parameterCategory"), g("parameterNumber")), g("level") if duzey else 0, g("Ni"), g("Nj"), g("latitudeOfFirstGridPointInDegrees"))
                if k != (f"{an:%Y%m%d%H}", 6 if alan == "tp" else 0, par, duzey, 720, 361, 90.0):
                    raise ValueError(f"istenen GFS iletisi değil: {k}")
                v = ec.codes_get_values(h).reshape(361, 720).astype("f4")
            finally:
                ec.codes_release(h)
            return v - 273.15 if alan == "t850" else v / 100 if alan == "msl" else v
    return None


# --- ERA5 / ERA5T (ARCO) -----------------------------------------------------------------------------------

def _blosc_ara(url: str, bas: int, boy: int, b0: bytes) -> bytes:
    """Blosc parçasının açılmış halinde [bas, bas+boy) baytlarını taşıyan öbeklerden kurulan küçük parça açılır: 37 düzeylik ~75 MB yerine bir düzeyin öbekleri iner."""
    from numcodecs import Blosc
    acik, blok, sikisik = struct.unpack("<III", b0[4:16])
    n = -(-acik // blok)
    if b0[2] & 2:                                                         # sıkıştırılmadan saklanmış parça
        return arsiv._get(url, (16 + bas, 16 + bas + boy)).content
    if len(b0) < 16 + 4 * n:
        raise ValueError("blosc başlığı")
    S = np.frombuffer(b0, "<i4", count=n, offset=16).astype("i8")
    sira = np.sort(np.append(S, sikisik))
    k0, k1 = bas // blok, (bas + boy - 1) // blok
    K = range(k0, k1 + 1)
    son = [int(sira[np.searchsorted(sira, S[k], "right")]) for k in K]
    a, z = int(min(S[k0:k1 + 1])), max(son)
    p = arsiv._get(url, (a, z)).content
    G = [p[S[k] - a:e - a] for k, e in zip(K, son)]
    yer = 16 + 4 * len(G) + np.concatenate([[0], np.cumsum([len(g) for g in G])])
    acik2 = min(acik, (k1 + 1) * blok) - k0 * blok
    return Blosc().decode(b0[:4] + struct.pack("<III", acik2, blok, int(yer[-1])) + np.asarray(yer[:-1], "<i4").tobytes() + b"".join(G))[bas - k0 * blok:bas - k0 * blok + boy]


def arco(ad: str, an: datetime, duzey: int | None = None, kesim: datetime | None = None) -> np.ndarray | None:
    """ERA5/ERA5T'nin bir saati [721, 1440] (90→−90, 0→359,75), deponun kendi birimiyle; yoksa, bütünüyle boşsa ya da kesimden sonra yazılmışsa None. `an` UTC."""
    from numcodecs import Blosc
    t = int((an.replace(tzinfo=None) - datetime(1900, 1, 1)).total_seconds() // 3600)
    url = f"{ARCO}/{ad}/{t}.{'0.' if duzey else ''}0.0"
    n = 721 * 1440 * 4
    if duzey is None:
        r = arsiv._get(url)
        b = Blosc().decode(r.content) if r is not None and not _gec(r, kesim) else None
    else:
        r = arsiv._get(url, (0, 16384))
        b = _blosc_ara(url, n * ARCO_DUZEY.index(duzey), n, r.content) if r is not None and not _gec(r, kesim) else None
    if b is None:
        return None
    x = np.frombuffer(b, "<f4").reshape(721, 1440)
    return x if np.isfinite(x).any() else None


# --- EC46 --------------------------------------------------------------------------------------------------

EC46_ALAN = {"msl": "pressure_msl_anomaly", "t2m": "temperature_2m_anomaly", "yagis": "precipitation_anomaly", "msl_p": "pressure_msl_anomaly_gt0", "t2m_p": "temperature_2m_anomaly_gt0", "yagis_p": "precipitation_anomaly_gt0"}


def _o320_sira(P: tuple) -> np.ndarray:
    """`om.o320_index`in dizi karşılığı."""
    from . import om
    la, n, first = (np.asarray(x) for x in om._o320())
    q = np.array(P)
    y, geri = np.unique(q[:, 0], return_inverse=True)
    j = np.array([int(np.argmin(np.abs(la - k))) for k in y])[geri]
    return (first[j] + np.rint((q[:, 1] % 360) / 360 * n[j]).astype(int) % n[j]).astype(int)


def ec46(gun: date) -> dict:
    """D sabahında yayımlanmış son EC46 koşusunun haftalık sapmaları, `b` ızgarası [hafta, 25, 89]; düğümün çevresindeki 2,5°'lik kutunun 25 noktalı ortalaması.

    00 UTC koşusu 20 UTC'de yayımlanır: D'nin kendi koşusu D sabahında yoktur, aramaya D−1'den başlanır. "_p": sapmanın sıfırdan büyük olduğu üye payı (%)."""
    import omfiles
    from . import om
    kosu, hafta = om._ec46_run(gun - timedelta(days=1))
    X, ix = {}, _o320_sira(KUTU_NOKTA)
    for a, ad in EC46_ALAN.items():
        def oku():
            with tempfile.NamedTemporaryFile(suffix=".om") as g:          # dosya bütün iner (1–2 MB): parça parça okuma onlarca küçük istektir
                g.write(om._fs().cat_file(f"{om.BUCKET}/{kosu}/{ad}.om"))
                g.flush()
                r = omfiles.OmFileReader.from_path(g.name)
                om._o320_mi(r, len(hafta))
                return np.array(r[0:1, 0:r.shape[1], 0:r.shape[2]]).reshape(r.shape[1], r.shape[2])[ix]
        v = om._guard(oku)
        if not a.endswith("_p"):                                          # payın birimi yüzdedir: `om`un sapma aralığı ona uymaz
            v = om._birim(ad, v)
        elif not (np.nanmin(v) >= 0 and 1 < np.nanmax(v) <= 100):
            raise ValueError(f"EC46: {ad} yüzde değil")
        X[a] = np.stack([kutu(v[:, k]) for k in range(v.shape[1])]).astype("f4")
    return X | {"hafta": np.array([str(w) for w in hafta]), "kosu": f"{om.EC46['baslangic']:%Y-%m-%dT%H:%MZ}", "yayin": f"{om.EC46['yayin']:%Y-%m-%dT%H:%MZ}"}
