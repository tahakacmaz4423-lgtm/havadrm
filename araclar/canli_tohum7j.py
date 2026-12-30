"""7I/7J canlı zincirinin tohum paketleri: tam araştırma dosyalarından, zincirin gerçekten okuduğu en küçük kayıtlar → `havadrm/data/sabah35/7j_*`.

  python -m havadrm.sabah35.tohum yap [hedef parçası]      paketleri üretir (tam `.cache` ister, ~6 dk)

Açılan dosyaların adları ve anahtarları `havadrm/sabah35/tohum7j.py`dedir. Paketler LZMA'lı npz'dir; tam sayılar bayt düzlemlerine ayrılır. Kayıp olan yerler:
  referans   blokaj ve soğuk sayıları birebir; yağış ve sıcaklık karesi toplamları karekök adımıyla (30 günlük çevrenin ortalamasında binde birkaç)
  ref        850 hPa kutuları 0,001 °C, taşınım ve rüzgâr 0,002
  iklim      250 hPa rüzgâr normali 0,01 m/s
  benzer     benzer günlerin haritası BILESEN temel bileşen; katsayı adımı aşağıda; İstanbul serisi tam
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np

from havadrm.analysis import durum7i as d7, fizik7g as f, ufuk7i as u, ufuk7i_senaryo as s
from havadrm.sabah35 import tohum7j as t

BILESEN, ADIM = 90, {"z500": 25.0, "t850": 1.0, "msl": 1.0}                # katsayı adımı: alan biriminde, düğüm başına ortalama hata bunun binde biri kadardır


def paketle(p: Path, **X) -> None:
    """np.load'un açtığı LZMA'lı npz."""
    with zipfile.ZipFile(p, "w", zipfile.ZIP_LZMA) as z:
        for k, v in X.items():
            with z.open(f"{k}.npy", "w", force_zip64=True) as h:
                np.lib.format.write_array(h, np.asarray(v), allow_pickle=False)


def takvim_sirasi(gun: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(ekimden başlayan takvim günleri, her birinden bir tarih)"""
    y = u.yilgun(gun)
    K = np.unique(y)
    K = K[np.argsort((K + 92) % 366)]
    return K, np.array([gun[y == k][-1] for k in K])


def referans(c: Path, p: Path) -> None:
    with np.load(c / "7i_ufuk/senaryo_referans.npz") as z:
        g = z["gun"].astype("M8[D]")
        y, (K, G) = u.yilgun(g), takvim_sirasi(g)
        top = lambda a: np.stack([a[y == k].astype("i8").sum(0) for k in K])
        X = {a: t.ayir(top(z[a])) for a in ("blok_gun", "blok_per", "rez")}
        X |= {a: t.ayir(np.where((v := top(z[a])) > 0, np.maximum(np.rint(np.sqrt(np.maximum(v, 0)) * k), np.ceil(k)), 0), -1) for a, k in t.REF_KOK.items()}      # 0 yalnız gerçek sıfırdır: sıcaklıkta "o gün yok" demektir
        paketle(p, gun=G.astype("i8").astype("i4"), say=np.array([(y == k).sum() for k in K], "i2"), pencere=z["pencere"], yagis_puan=z["yagis_puan"], **X)


def ref(c: Path, p: Path) -> None:
    with np.load(c / "7j/senaryo_ref.npz") as z:
        paketle(p, kosu=z["kosu"], bolge=z["bolge"], olcu=z["olcu"], sst=z["sst"], **{k: t.ayir(t.tam(z[k], q), 2) for k, q in t.OLCU_ADIM.items()})


def rejim_gefsr(c: Path, p: Path) -> None:
    with np.load(c / "7j/rejim_gefsr.npz") as z:
        i, e = [str(x) for x in z["ek"]].index("karadeniz"), z["ek_v"]
        paketle(p, kosu=z["kosu"], kis=z["kis"], tur=z["tur"], ek=z["ek"], gecerli=z["gecerli"], boy=np.array(z["var"].shape), var=np.packbits(z["var"]), suren=np.packbits(z["suren"]),
                dolu=np.packbits(np.isfinite(e)), alcak=np.packbits(np.nan_to_num(e[..., i]) > 0))


def rejim_era(c: Path, p: Path) -> None:
    with np.load(c / "7j/rejim_era.npz") as z:
        paketle(p, gun=z["gun"], kis=z["kis"].astype("i2"), tur=z["tur"], boy=np.array(z["var"].shape), var=np.packbits(z["var"].T))


def benzer_ist(c: Path, p: Path) -> None:
    """Benzer tablosunun okuduğu üç İstanbul serisi; `sinama7j.benzer_tablo` ile aynı işlem."""
    from araclar import sinama7j as s7j
    paketle(p, **s7j.ist_seri(s7j.era(2023)))


def iklim(c: Path, p: Path) -> None:
    """u50_60 günlük seri (1981–2023 kışları), 250 hPa batı rüzgârının ±10 günlük normali (2004–2023), harita normalinin dönem farkı."""
    from araclar import harita_iklim as hi
    E, S, N = [], np.zeros((366, 25, 89)), np.zeros(366)
    for w in range(1981, 2024):
        x = d7.oku(c / f"7i_ufuk/era/{w}.npz", ("gun", "u50_60", *(("u250",) if w >= 2004 else ())))
        E.append((np.asarray(x["gun"], "M8[D]"), x["u50_60"]))
        if w >= 2004:
            y = u.yilgun(E[-1][0])
            np.add.at(S, y, u.b_kes(x["u250"]).astype("f8"))
            np.add.at(N, y, 1)
    Q = np.r_[273:366, 0:166]                                              # 1 ekim–15 haziran
    m = np.abs((np.arange(366)[None] - Q[:, None] + 183) % 365.25 - 183) <= 10
    with np.errstate(invalid="ignore"):
        T = np.tensordot(m.astype("f8"), S, 1) / (m @ N)[:, None, None]
    F = hi.donem_farki(c / "7i_ufuk/era")
    paketle(p, gun=np.concatenate([q[0] for q in E]), u50_60=np.concatenate([q[1] for q in E]), yilgun=Q.astype("i2"), u250=t.ayir(t.tam(T, t.U250), 0), **{f"donem_{a}": x.astype("f4") for a, x in F.items()})


def benzer(c: Path, p: Path) -> None:
    """Bütün arşiv günlerinin o yılın normalinden sapması, harita alanında temel bileşenlerle."""
    L, G, X, I = u.yukle(), [], {a: [] for a in u.ALAN}, {a: [] for a in u.ALAN}
    for h in sorted((c / "7i_ufuk/era").glob("????.npz")):
        Z = d7.oku(h, ("gun", *u.ALAN))
        g = np.asarray(Z["gun"], "M8[D]")
        G.append(g)
        for a in u.ALAN:                                                  # gecmis_sapma iki günün ortalamasını verir; burada günün kendisi gerekir
            y = t.gunluk_sapma(L, a, u.b_kes(Z[a]), g)
            X[a].append(y[..., s.IZ_LO].reshape(len(g), -1).astype("f4"))
            I[a].append(f.nokta(y, *f.IST).astype("f4"))
    w = np.sqrt(np.repeat(np.cos(np.radians(f.LA)), s.IZ_LO.sum()))
    w /= np.sqrt((w ** 2).mean())
    out = {}
    for a in u.ALAN:
        x = np.concatenate(X.pop(a)) * w
        C = x.T.astype("f8") @ x / len(x)
        v = np.linalg.eigh(C)[1][:, ::-1][:, :BILESEN]
        q = np.rint(x @ v / ADIM[a])
        y = (q * ADIM[a]) @ v.T
        print(a, "açıklanan", round(float((y ** 2).sum() / (x ** 2).sum()), 4), "hata", round(float(np.sqrt(((y - x) ** 2).mean())), 3), "sapma", round(float(np.sqrt((x ** 2).mean())), 2), flush=True)
        out |= {f"v_{a}": (v.T / w).astype("f4"), f"c_{a}": t.ayir(q.T), f"adim_{a}": np.float32(ADIM[a]), f"ist_{a}": np.concatenate(I[a])}
    paketle(p, gun=np.concatenate(G), **out)


def endeks(c: Path, p: Path, n: int = 60) -> None:
    with np.load(c / "7i_ufuk/endeks.npz") as z:
        paketle(p, **{k: z[k][-n:] for k in z.files})


def kopya(yol: str):
    return lambda c, p: p.write_bytes((c / yol).read_bytes()) and None
