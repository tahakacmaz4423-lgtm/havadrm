"""7I/7J canlı zincirinin tohumları (`tohum.Tohum` listesi). Paketleri `araclar/canli_tohum7j.py` üretir, buradakiler açar; hangi sayının ne kadar yuvarlandığı orada yazılıdır.

  7i_ufuk/senaryo_referans.npz   modelin kendi geçmişi, koşu koşu yerine TAKVİM GÜNÜ toplamı: gun, say [G] (o takvim gününün koşu sayısı), blok_gun, blok_per, rez, t2, yagis toplamları (`ufuk7i.Ref` ikisini de okur)
  7i_ufuk/canli_iklim.npz        gun, u50_60; yilgun, u250 [G, 25, 89]; donem_{z500,t850,msl} (`harita_iklim.donem_farki`)
  7i_ufuk/benzer_alan.npz        bütün arşiv günlerinin sapması, temel bileşenlerle: gun, v_*, c_*, adim_*; ist_* İstanbul serisi, tam (`benzer_sapma`)
  7i_ufuk/endeks.npz             son 60 günün AO, NAO, PNA, RMM'i; o sabah yenilenen seri canli/GÜN/endeks.npz'dedir (`sabah35.indir`), o varsa o okunur
  7j/senaryo_ref.npz, rejim_gefsr.npz, rejim_era.npz    tam dosyayla aynı anahtarlar, yalnız canlıda okunanlar; rejim_gefsr'de ek_v yalnız var/yok ve "karadeniz" işaretidir
  7j/benzer_ist.npz              gun, z500, t850, msl: arşiv günlerinin İstanbul sapması
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from .tohum import Tohum

REF_KOK = {"yagis": 1.5, "t2": 2}                                         # yağış (0,01 mm/gün) ve sıcaklık karesi (0,1 °C²) toplamı karekökünün bu katıyla saklanır: kurak yerin küçük değeri de aynı oranda doğru kalsın
OLCU_ADIM = {"C": .001, "K": .001, "o": .002}
U250 = .01
YOK = -32768


def tam(x: np.ndarray, adim: float) -> np.ndarray:
    """Değer → tam sayı, eksik YOK. Sığmayan değer hatadır."""
    x = np.asarray(x, "f8")
    v = np.isfinite(x)
    q = np.where(v, np.rint(np.where(v, x, 0) / adim), YOK).astype("i8")
    if v.any() and np.abs(q[v]).max() >= -YOK:
        raise ValueError("değer 16 bite sığmıyor")
    return q


def geri(q: np.ndarray, adim: float) -> np.ndarray:
    return np.where(q == YOK, np.nan, q * adim).astype("f4")


def ayir(q: np.ndarray, eksen: int | None = None) -> np.ndarray:
    """Tam sayılar → [2, ...] bayt düzlemleri; `eksen` boyunca komşu farkı (mod 65536), sıkışsın diye."""
    q = np.asarray(q).astype("i8").astype("u2")
    if eksen is not None:
        q = np.diff(q, axis=eksen, prepend=np.zeros_like(np.take(q, [0], eksen)))
    return np.stack([(q & 255).astype("u1"), (q >> 8).astype("u1")])


def birlestir(b: np.ndarray, eksen: int | None = None) -> np.ndarray:
    q = b[0].astype("u2") | (b[1].astype("u2") << 8)
    return (q if eksen is None else np.cumsum(q, eksen, dtype="u2")).astype("i2")


def gunluk_sapma(L, a: str, X: np.ndarray, g: np.ndarray) -> np.ndarray:
    """`Ogrenilen.gecmis_sapma`nın iki günü ortalamadan önceki hâli; g tek kışın günleri."""
    from ..analysis import ufuk7i as u
    y, E = float(np.clip(u.kis(g[0]), L.V["cag"][0], L.V["cag"][-1])), L.V["cag"].astype(float)
    j = min(int(np.searchsorted(E, y, side="right")) - 1, len(E) - 2)
    w = (y - E[j]) / (E[j + 1] - E[j])
    N = L.V[f"cag_{a}"]
    return X - (u.harmonik(g) @ (N[j] * (1 - w) + N[j + 1] * w)).reshape(X.shape)


def benzer_sapma(yol: Path, gunler: list[str], n: int = 38) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Arşiv gününden sonraki n günün `gecmis_sapma`sı → ({alan: [gün, n, 25, 89]}, {alan: [gün, n]} İstanbul). Harita temel bileşenlerdendir, İstanbul serisi tamdır; harita dışı ve kış sonrası NaN."""
    from ..analysis.ufuk7i_senaryo import IZ_LO
    X, S = {}, {}
    with np.load(yol) as z:
        G = z["gun"]
        I = [int(np.searchsorted(G, np.datetime64(g, "D"))) for g in gunler]
        M = [int((G[i:i + n + 1] - G[i] == np.arange(len(G[i:i + n + 1])).astype("m8[D]")).sum()) for i in I]      # kış sonunda durur
        for a in ("z500", "t850", "msl"):
            c, v, s = z[f"c_{a}"], z[f"v_{a}"], z[f"ist_{a}"]
            X[a], S[a] = np.full((len(I), n, 25, 89), np.nan, "f4"), np.full((len(I), n), np.nan, "f4")
            for k, (i, m) in enumerate(zip(I, M)):
                y = (c[i:i + m] @ v).reshape(m, 25, -1) * z[f"adim_{a}"]
                X[a][k, :m - 1][..., IZ_LO], S[a][k, :m - 1] = (y[1:] + y[:-1]) / 2, (s[i + 1:i + m] + s[i:i + m - 1]) / 2
    return X, S


# --- açanlar ----------------------------------------------------------------------------------------------

def _kayit(h: Path, **X) -> None:
    np.savez(h, **X)


def _bit(b: np.ndarray, boy) -> np.ndarray:
    return np.unpackbits(b, count=int(np.prod(boy))).reshape([int(x) for x in boy]).astype(bool)


def _referans(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, gun=z["gun"].astype("M8[D]").astype(str), say=z["say"], pencere=z["pencere"], yagis_puan=z["yagis_puan"], **{a: birlestir(z[a]) for a in ("blok_gun", "blok_per", "rez")},
               **{a: np.rint((birlestir(z[a], -1) / k) ** 2).astype("i4") for a, k in REF_KOK.items()})


def _ref(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, **{k: z[k] for k in ("kosu", "bolge", "olcu", "sst")}, **{k: geri(birlestir(z[k], 2), q) for k, q in OLCU_ADIM.items()})


def _rejim_gefsr(p: Path, h: Path) -> None:
    with np.load(p) as z:
        boy, i = z["boy"], [str(x) for x in z["ek"]].index("karadeniz")
        e = np.where(_bit(z["dolu"], (*boy[:3], len(z["ek"]))), 0, np.nan).astype("f4")
        e[..., i] += _bit(z["alcak"], boy[:3])
        _kayit(h, **{k: z[k] for k in ("kosu", "kis", "tur", "ek", "gecerli")}, var=_bit(z["var"], boy), suren=_bit(z["suren"], boy), ek_v=e)


def _rejim_era(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, gun=z["gun"], kis=z["kis"].astype("i8"), tur=z["tur"], var=_bit(z["var"], z["boy"][::-1]).T)


def _iklim(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, u250=geri(birlestir(z["u250"], 0), U250), **{k: z[k] for k in z.files if k != "u250"})


def _benzer(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, **{k: birlestir(z[k]).T if k[:2] == "c_" else z[k] for k in z.files})


def _duz(p: Path, h: Path) -> None:
    with np.load(p) as z:
        _kayit(h, **{k: z[k] for k in z.files})


def _yaz(ad: str, *ek):
    def calistir(c: Path, p: Path) -> None:
        from araclar import canli_tohum7j as a
        (getattr(a, ad)(*ek) if ek else getattr(a, ad))(c, p)
    return calistir


DOSYA = [Tohum("7j_referans.npz", "7i_ufuk/senaryo_referans.npz", _yaz("referans"), _referans),
         Tohum("7j_iklim.npz", "7i_ufuk/canli_iklim.npz", _yaz("iklim"), _iklim),
         Tohum("7j_benzer.npz", "7i_ufuk/benzer_alan.npz", _yaz("benzer"), _benzer),
         Tohum("7j_endeks.npz", "7i_ufuk/endeks.npz", _yaz("endeks"), _duz),
         Tohum("7j_ref.npz", "7j/senaryo_ref.npz", _yaz("ref"), _ref),
         Tohum("7j_rejim_gefsr.npz", "7j/rejim_gefsr.npz", _yaz("rejim_gefsr"), _rejim_gefsr),
         Tohum("7j_rejim_era.npz", "7j/rejim_era.npz", _yaz("rejim_era"), _rejim_era),
         Tohum("7j_benzer_ist.npz", "7j/benzer_ist.npz", _yaz("benzer_ist"), _duz)]
DOSYA += [Tohum(f"7j_{a}", f"7j/{a}", _yaz("kopya", f"7j/{a}"), lambda p, h: shutil.copyfile(p, h) and None) for a in ("senaryo_isinma.npz", "rejim_hata.npz", "senaryo_gecmis.json", "rapor_kiyas.json")]
