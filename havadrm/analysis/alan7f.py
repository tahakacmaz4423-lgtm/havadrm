"""7F'nin alan kaydı: üyelerin gerçek alanlarından ölçülen küçük, yeniden okunabilir dosya. Ağ, saat ve karar yok; indirme `araclar/alan7f_kayit.py`dedir.

Girdi, GEFS'in 35 günlük ve ECMWF IFS'in 15 günlük tek koşusunun üyeleridir: 2,5° dünya ızgarası, günde bir an (00 UTC). Yalnız bu alanlarda çözülebilen şey ölçülür:
  merkez   İzlanda alçağı, Azor ve Sibirya yüksekleri ile Akdeniz–Karadeniz alçakları: her üyede kapalı merkez aranır (`akis.merkezler` ölçütü). Bulunamayan merkez boş kalır,
           sabit koordinat yazılmaz. 2,5°'de yaklaşık 300 km'den küçük siklon görülmez.
  eksen    500 hPa oluk ve sırt eksenleri (`akis.eksenler`): 42,5° kuzeyde geçtiği boylam ve gücü
  tm       Tibaldi–Molteni ölçütü (`blocking` ile aynı eşikler) anlık alanda, üç boylam kuşağında
  jet      500 hPa jeostrofik batı rüzgârının en güçlü olduğu enlem; jetin kendisi (250–300 hPa) değil, vekilidir
  u60      GEFS 50 hPa, IFS 10 hPa'da 60° kuzey zonal rüzgârı (55–65° yükseklik farkından). Düzeyleri ayrı olduğu için iki aile birbirine karşılaştırılmaz
  iz       İstanbul'a gelen 850 hPa jeostrofik akış çizgisi, 400 ve 800 km geride (`akis.iz`): anlık alanın çizgisidir, hava parçasının gerçek yolu değildir
  sapma    normalden sapma: 1991–2020 günlük normali ve modelin kendi düzey farkı çıkarılmış (`anomali`)
Topluluk ortalamasından okunan merkez ve eksenler ayrıdır; uzak vadede ortalama alan yumuşadığı için orada merkez görülmemesi üyelerde olmadığını göstermez.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter

from . import akis, anomali, blocking, hareket, polar, systems

SEMA = "alan7f/1"
LA = np.arange(65, 29.9, -5.0)                 # gruplamanın okuduğu bölge: 30–65° kuzey
LO = np.arange(-15, 60.1, 5.0)                 # 15° batı – 60° doğu
BOLGE_GUN = 20                                 # bölge alanı koşunun ilk bu kadar gününde saklanır; sonrasında üye grubu kurulmaz
AILE = {"gefs": "NCEP", "ifs": "ECMWF"}
MODEL = {"gefs": "gfs05", "ifs": "ecmwf_ifs025"}
STRATO = {"gefs": ("z50", 50), "ifs": ("z10", 10)}
MERKEZ = ("İzlanda alçağı", "Azor yükseği", "Sibirya yükseği")
SIKLON = (30, 47, -5, 45)                      # Akdeniz–Karadeniz: alçak merkezi aranan kutu
EKSEN_KUTU = (-20, 70)
KUSAK = {"atlantik": (-60, -10), "avrupa": (-10, 40), "ural": (40, 90)}
JET = (-10, 40)                                # vekil jetin ölçüldüğü boylamlar
# Wallace ve Gutzler (1981) dört noktası: 20K 160B, 45K 165B, 55K 115B, 30K 85B
PNA = ((1, 20, -160), (-1, 45, -165), (1, 55, -115), (-1, 30, -85))
GUNLUK = ("sirt", "oluk", "ncp", "balkan", "rusya", "poyraz")            # systems günlük göstergeleri; doğal yönde yazılır
KUTU = ("azor", "avrupa", "izlanda", "sibirya")                          # anomali.BOX, deniz seviyesi basıncı
IST = (41.0, 29.0)
IZ_KM = (400, 800)                                                       # İstanbul'a gelen akış çizgisinin geriye doğru okunduğu uzaklıklar
ISARET = (*GUNLUK, "blok", "ural", "gronland", *KUTU, "pna")
TERS = {"oluk", "balkan", "rusya"}
KUZEY = 31                                                               # ilk satırlar (90–15° kuzey): gün bunlar tamsa okunur; ölçülerin hepsi bu kuşaktadır
_j = lambda la: int(round((90 - la) / 2.5))
_i = lambda lo: int(round((lo % 360) / 2.5))


def merkez_bul(p: np.ndarray, dag: np.ndarray, tur: str, kutu=None) -> list[tuple[float, float, float, str, float]]:
    """`akis.merkezler`in aday ölçütü (iki hücrelik komşulukta uç, 11° halkadan en az 2 hPa ayrık), yalnız istenen kutuda: [(enlem, boylam, hPa, ad, ayrıklık)]."""
    s = 1 if tur == "Y" else -1
    a = np.where(dag, -np.inf, s * p)
    m = maximum_filter(a, size=5, mode=("nearest", "wrap"))
    out = []
    w = np.radians(np.arange(0, 360, 30))
    for j, i in np.argwhere((a >= m) & np.isfinite(a)):
        la, lo = akis.LATS[j], float(akis._boy(akis.LONS[i]))
        if not -25 <= la <= 80 or la >= 65 and 285 <= akis.LONS[i] <= 345 or kutu and not (kutu[0] <= la <= kutu[1] and kutu[2] <= lo <= kutu[3]):
            continue
        q = akis.at(s * p, la + 11 * np.cos(w), akis.LONS[i] + 11 * np.sin(w) / np.cos(np.radians(min(la, 75))))
        if a[j, i] - q.mean() < 2.0:
            continue
        ad = next((n for k, (g, u, b, d), n in akis.ADLAR if k == tur and g <= la <= u and (b <= lo <= d or b <= lo + 360 <= d)), "")
        out.append((float(la), lo, float(p[j, i]), ad, float(a[j, i] - q.mean())))
    return sorted(out, key=lambda m: -m[4])


def eksen_yeri(E: list[dict], tur: str) -> tuple[float, float]:
    """42,5° kuzeyden geçen en güçlü eksen: (boylam, güç); yoksa NaN."""
    L = [(e["g"], lo) for e in E if e["t"] == tur for la, lo in e["p"] if la == 42.5 and EKSEN_KUTU[0] <= lo <= EKSEN_KUTU[1]]
    return (max(L)[1], max(L)[0]) if L else (np.nan, np.nan)


def bloklu(z: np.ndarray) -> np.ndarray:
    """[..., enlem, boylam] → [..., kuşak]: kuşakta en az 10° boyunca Tibaldi–Molteni koşulu."""
    a, b, c = (z[..., _j(la), :] for la in blocking.LATS)
    B = ((b - a) / 20 > 0) & ((c - b) / 20 < blocking.GHGN_MAX)
    lo = akis._boy(akis.LONS)
    art = np.stack([np.roll(B, -k, -1) for k in range(5)]).all(0)                # 10°: beş komşu ızgara boylamı
    return np.stack([(art & ((lo >= x) & (lo <= y - 10))).any(-1) for x, y in KUSAK.values()], -1)


def jet(z: np.ndarray) -> np.ndarray:
    """[..., enlem, boylam] → [..., 2]: JET kuşağında 500 hPa jeostrofik batı rüzgârının 30–75° kuzeydeki en güçlü enlemi ve hızı (m/s)."""
    ix = [_i(x) for x in np.arange(JET[0], JET[1] + 1, 2.5)]
    m = z[..., ix].mean(-1)
    la = akis.LATS[1:-1]
    u = -(9.80665 / (2 * polar.OMEGA * np.sin(np.radians(np.where(np.abs(la) < 5, 5, la))))) * (m[..., :-2] - m[..., 2:]) / (5 * akis.KM * 1000)
    ok = np.flatnonzero((la >= 30) & (la <= 75))
    k = u[..., ok].argmax(-1)
    y = np.stack([la[ok][k], np.take_along_axis(u[..., ok], k[..., None], -1)[..., 0]], -1)
    y[~np.isfinite(y[..., 1])] = np.nan                                  # inmeyen alanın enlemi de yoktur
    return y


def isaretler(X: dict[str, np.ndarray], S: dict[str, np.ndarray], gun: list[date]) -> np.ndarray:
    """[üye, gün, ISARET]: normalden sapma, doğal yönde ve ham birimle. X: gerçek alan, S: sapma alanı; ikisi de [üye, gün, enlem, boylam]."""
    D, H, F = systems.coefficients()["daily"]["index"], hareket.tablo()["isaret"], {"z": "z500", "t": "t850", "p": "msl"}
    doy = [systems._doy(d) for d in gun]
    nokta = lambda A, ps: np.mean([A[:, :, _j(la), _i(lo)] for la, lo in ps], axis=0)
    out = []
    for k in ISARET:
        if k in KUTU:
            v = anomali.index(S["msl"], k)
        elif k == "pna":
            v = sum(w * S["z500"][:, :, _j(la), _i(lo)] for w, la, lo in PNA) / 4
        elif k in D:
            v = sum(w * nokta(X[F[D[k]["field"]]], ps) for w, ps in D[k]["terms"]) - np.array([D[k]["clim"][i] for i in doy])
        else:
            v = sum(w * nokta(X["z500"], ps) for w, ps in H[k]["terim"]) - np.array([H[k]["nrm"][i] for i in doy])
        out.append(-v if k in TERS else v)
    return np.stack(out, -1)


def geriye(p: np.ndarray, t: np.ndarray) -> np.ndarray:
    """[IZ_KM, (enlem, boylam)]; akış o uzaklığa varmadan duruyorsa (rüzgâr çok zayıf) NaN."""
    u, v = akis.ruzgar(p, t)
    L = akis.iz(u, v, *IST, IZ_KM[-1], -1)
    return np.array([[L[k // 100][0], akis._boy(L[k // 100][1])] if len(L) > k // 100 else [np.nan, np.nan] for k in IZ_KM])


def _uye(is_: tuple) -> tuple:
    """Bir üyenin günleri: İstanbul'a gelen akış çizgisi, adlı merkezler (enlem, boylam, hPa), en belirgin iki Akdeniz–Karadeniz alçağı (bir de çevresinden ayrıklığı), oluk ve sırt ekseni (boylam, güç)."""
    p, z, s, t, dag = is_
    n = len(p)
    M, A, E = np.full((n, 3, 3), np.nan), np.full((n, 2, 4), np.nan), np.full((n, 4), np.nan)
    Z = np.full((n, 2, 2), np.nan)
    for d in range(n):
        if not all(np.isfinite(x[d, :KUZEY]).all() for x in (p, z, t)):
            continue
        L = merkez_bul(p[d], dag, "A", (30, 72, -50, 45))
        Y = merkez_bul(p[d], dag, "Y", (25, 68, -48, 125))
        for i, ad in enumerate(MERKEZ):
            m = next((m for m in L + Y if m[3] == ad), None)
            if m:
                M[d, i] = m[:3]
        for i, m in enumerate([m for m in L if SIKLON[0] <= m[0] <= SIKLON[1] and SIKLON[2] <= m[1] <= SIKLON[3]][:2]):
            A[d, i] = (*m[:3], m[4])
        e = akis.eksenler(z[d], s[d])
        E[d] = [*eksen_yeri(e, "oluk"), *eksen_yeri(e, "sirt")]
        Z[d] = geriye(p[d], t[d])
    return M, A, E, Z


def kayit(U: dict, gun: str, kesim: str, harita=map) -> dict:
    """U: {"gefs" | "ifs": {kosu, yayin, uye, gun, alan: {alan: [üye, gün, enlem, boylam] ham birimle}}} → {"bilgi": sözlük, dizi adı: dizi}."""
    dag = anomali._const()["dag"]
    out, B = {}, {"sema": SEMA, "gun": gun, "kesim": kesim, "urun": {}}
    kes = np.ix_([_j(x) for x in LA], [_i(x) for x in LO])
    for ad, u in U.items():
        G = [date.fromisoformat(x) for x in u["gun"]]
        X = {f: anomali.to_unit(f, u["alan"][f]) for f in anomali.FIELDS}
        S = {f: X[f] - (anomali.normal(f, G) + anomali._const()[f"fark_{MODEL[ad]}_{f}"])[None] for f in anomali.FIELDS}
        for f, k, c in (("z500", "z", 1), ("t850", "t", 10), ("msl", "p", 10)):
            v = S[f][:, :BOLGE_GUN][:, :, kes[0], kes[1]]
            out[f"{ad}_{k}"] = np.where(np.isfinite(v), np.rint(v * c), -32768).astype("int16")
        R = list(harita(_uye, [(X["msl"][m], X["z500"][m], S["z500"][m], X["t850"][m], dag) for m in range(len(u["uye"]))]))
        for k, a in zip(("merkez", "siklon", "eksen", "iz"), zip(*R)):
            out[f"{ad}_{k}"] = np.stack(a).astype("float32")
        gec = np.all([np.isfinite(X[f][:, :, :KUZEY]).all((2, 3)) for f in ("z500", "msl", "t850")], 0)
        out[f"{ad}_gecerli"] = gec
        out[f"{ad}_isaret"] = isaretler(X, S, G).astype("float32")
        out[f"{ad}_tm"] = bloklu(X["z500"])
        out[f"{ad}_jet"] = jet(X["z500"]).astype("float32")
        st, duzey = STRATO[ad]
        zz = u["alan"][st].mean(-1)
        fc = 2 * polar.OMEGA * np.sin(np.radians(60))
        out[f"{ad}_u60"] = (-(polar.G / fc) * (zz[..., _j(65)] - zz[..., _j(55)]) / (10 * 111_195.0)).astype("float32")
        ort = [{"gun": g, "merkez": akis.merkezler(np.nanmean(X["msl"][:, d], 0), dag), "eksen": akis.eksenler(np.nanmean(X["z500"][:, d], 0), np.nanmean(S["z500"][:, d], 0))} for d, g in enumerate(u["gun"])]
        kir = lambda m: -60 <= m[1] <= 130 and m[0] >= 25
        for o in ort:
            o["merkez"] = [m for m in o["merkez"] if kir(m)]
            o["eksen"] = [e for e in o["eksen"] if any(-60 <= q[1] <= 90 for q in e["p"])]
        B["urun"][ad] = {"kosu": u["kosu"], "yayin": u["yayin"], "uye": list(u["uye"]), "gun": u["gun"], "strato_hpa": duzey, "ortalama": ort}
    return out | {"bilgi": B}


def kaydet(p: Path, K: dict) -> None:
    np.savez_compressed(p, bilgi=np.array(json.dumps(K["bilgi"], ensure_ascii=False)), **{k: v for k, v in K.items() if k != "bilgi"})


def oku(p: Path) -> dict:
    with np.load(p, allow_pickle=False) as z:
        K = {k: z[k] for k in z.files if k != "bilgi"} | {"bilgi": json.loads(str(z["bilgi"]))}
    if K["bilgi"].get("sema") != SEMA:
        raise ValueError(f"alan kaydının sürümü farklı: {K['bilgi'].get('sema')}")
    return K
