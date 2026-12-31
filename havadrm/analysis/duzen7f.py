"""7F: atmosferin düzeni, sayı olarak. `alan7f` kaydından vade vade ölçü çıkarır; söz `motor7f`dedir. Ağ, saat, karar yok.

Merkez yerleri üyelerde bulunan kapalı merkezlerdir, sabit nokta değildir. Bir üye-gün, bir üyenin bir günüdür; üye-gün payı olasılık değildir.
"""
from __future__ import annotations

import numpy as np

from . import alan7f as al, analiz35 as a, anomali, hareket, senaryo7f as sn, sentez35, systems

BANT = ((1, 3), (4, 10), (11, 17), (18, 24), (25, 31), (32, 35))
_ix = sn._ix


def bant_ad(x: tuple) -> str:
    return f"{x[0]}–{x[1]}. gün"


def gunleri(K: dict, ad: str, x: tuple) -> list[str]:
    """Vade aralığının bu ailede ölçülen günleri."""
    b = K["bilgi"]["gun"]
    return [g for g in a.gunler(a.kaydir(b, x[0]), a.kaydir(b, x[1])) if g in _ix(K, ad)]


def vade_soz(K: dict, ad: str, x: tuple) -> str:
    """Aralığın bu ailede gerçekten ölçülen günleri: veri 14. günde bitiyorsa 11–17 değil "11–14. gün"."""
    G, b = gunleri(K, ad, x), a.g(K["bilgi"]["gun"])
    return bant_ad(((a.g(G[0]) - b).days, (a.g(G[-1]) - b).days)) if G else bant_ad(x)


def sd(k: str) -> float | None:
    """Göstergenin 1991–2020 oynaması: günlük (`systems`), haftalık (`hareket`, `anomali`). Ölçülmemişse None."""
    D, H, C = systems.coefficients()["daily"]["index"], hareket.tablo()["isaret"], anomali._const()
    return D[k]["sd"] if k in D else H[k]["sd"] if k in H else float(C["sd"][list(C["sd_ad"]).index(k)]) if k in list(C["sd_ad"]) else None


def isaret(K: dict, ad: str, k: str, G: list[str], s_: list[int] | None = None) -> dict | None:
    """Üyelerin G günlerindeki ortalaması: {ort, hata, sd, belirgin}. Belirgin: normalden sapma hem yarım sd'yi (`anomali.ESIK`) hem kendi hatasının iki katını aşıyor."""
    ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
    if not ix:
        return None
    x = sn.oncu(K, ad, k)[:, ix].mean(1)
    x = x[np.isfinite(x)] if s_ is None else x[s_][np.isfinite(x[s_])]
    if len(x) < (2 * sn.EN_AZ if s_ is None else sn.EN_AZ):
        return None
    m, h, s = float(x.mean()), float(x.std(ddof=1) / len(x) ** .5), sd(k)
    return {"ort": round(m, 1), "hata": round(h, 1), "sd": s, "n": len(x), "belirgin": bool(s and abs(m) >= anomali.ESIK * s and abs(m) >= sentez35.HATA_KAT * h)}


def merkezler(K: dict, ad: str, G: list[str]) -> dict[str, dict | None]:
    """{merkez adı: {pay: üye-gün, yer: [enlem, boylam], aralik: boylamın orta yarısı, p, n}}; üye-günlerin yarısından azında bulunuyorsa yer yazılmaz."""
    ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
    out = {}
    for i, k in enumerate(al.MERKEZ):
        M = K[f"{ad}_merkez"][:, ix, i].reshape(-1, 3)
        M = M[K[f"{ad}_gecerli"][:, ix].reshape(-1)]
        v = M[np.isfinite(M[:, 0])]
        if not len(M):
            out[k] = None
            continue
        r = {"pay": round(len(v) / len(M), 2), "n": len(M), "yer": None}
        if len(v) >= len(M) / 2:
            q = np.percentile(v[:, 1], [25, 75])
            r |= {"yer": [round(float(np.median(v[:, 0])), 1), round(float(np.median(v[:, 1])), 1)], "aralik": [round(float(x)) for x in q], "p": round(float(np.median(v[:, 2])))}
        out[k] = r
    return out


def blokaj(K: dict, ad: str, G: list[str]) -> dict[str, float]:
    ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
    x = K[f"{ad}_tm"][:, ix]
    return {k: round(float(x[:, :, i].mean()), 2) for i, k in enumerate(al.KUSAK)} if ix else {}


def jet(K: dict, ad: str, G: list[str]) -> dict | None:
    """Jet vekilinin üye-gün payı: 40° kuzeyde ya da güneyinde, 50° kuzeyde ya da kuzeyinde; hızın ortancası."""
    ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
    x = K[f"{ad}_jet"][:, ix].reshape(-1, 2)
    x = x[np.isfinite(x).all(1)]
    return {"guney": round(float((x[:, 0] <= 40).mean()), 2), "kuzey": round(float((x[:, 0] >= 50).mean()), 2), "hiz": round(float(np.median(x[:, 1])))} if len(x) else None


ATLAMA = 15.0                                                            # derece/gün: bundan hızlı yer değişimi hareket değil, başka bir merkezin öne geçmesidir


def parcala(L: list[tuple]) -> list[list[tuple]]:
    """[(gün, boylam, ...)] → aynı merkezin izlendiği parçalar; bir günde `ATLAMA`dan çok atlarsa ya da gün eksikse yeni parça başlar."""
    out: list[list[tuple]] = []
    for r in L:
        if out and a.kaydir(out[-1][-1][0], 1) == r[0] and abs(r[1] - out[-1][-1][1]) <= ATLAMA:
            out[-1].append(r)
        else:
            out.append([r])
    return out


# soğuk girişin beslendiği düzen: ölçü → fiziksel olarak beklenen işaret (sırt batılı akışı keser, kuzey ve doğudaki yüksek kuzeyli akışı sürdürür, rezerv soğuksa gelen hava soğuktur)
BEKLENEN = {"giren": {"sirt": 1, "blok": 1, "rusya": -1}, "zonal": {"sirt": -1, "azor": 1, "izlanda": -1}}


def uyum(K: dict, R: dict, tur: str, ilk: str) -> tuple[dict, dict]:
    """(beklenen yönde belirgin, ters yönde belirgin) ölçüler, grubun kendi üyelerinde, dönemin başında (±1 gün): {ölçü: {aile: ortalama sapma}}."""
    B = BEKLENEN["giren"] if tur in sn.GIREN else BEKLENEN.get(tur, {})
    art, eksi = {}, {}
    G = a.gunler(a.kaydir(ilk, -1), a.kaydir(ilk, 1))
    for ad, r in R.items():
        if "neden" in r or len(r["tur"].get(tur, [])) < sn.EN_AZ:
            continue
        for k, y in B.items():
            x = isaret(K, ad, k, G, sn._sec(K, ad, r["tur"][tur]))
            if x and x["belirgin"]:
                (art if x["ort"] * y > 0 else eksi).setdefault(k, {})[ad] = x["ort"]
    return art, eksi


def siklon(K: dict, ad: str, G: list[str]) -> dict | None:
    """Akdeniz ile Karadeniz'de belirgin (`senaryo7f.SIKLON_AYRIK`) alçak merkezi bulunan üye-günler ve merkezlerin ortanca yeri, iki havza ayrı."""
    ix = [_ix(K, ad)[g] for g in G if g in _ix(K, ad)]
    if not ix:
        return None
    S = K[f"{ad}_siklon"][:, ix]
    iyi = S[..., 3] >= sn.SIKLON_AYRIK
    kara = iyi & (S[..., 0] > 41) & (S[..., 1] >= 27)
    akd = iyi & ~kara & (S[..., 0] <= 43)
    yer = lambda m: [round(float(np.median(S[m][:, 0]))), round(float(np.median(S[m][:, 1])))] if m.sum() >= sn.EN_AZ else None
    return {"akdeniz": round(float(akd.any(2).mean()), 2), "akdeniz_yer": yer(akd), "karadeniz": round(float(kara.any(2).mean()), 2), "karadeniz_yer": yer(kara)}


def eksen_izi(K: dict, ad: str, G: list[str]) -> list[dict]:
    """Gün gün oluk ve sırt ekseninin 42,5° kuzeydeki ortanca boylamı, orta yarısı ve ekseni olan üye sayısı."""
    out = []
    for g in G:
        i = _ix(K, ad).get(g)
        if i is None:
            continue
        r = {"gun": g}
        for k, c in (("oluk", 0), ("sirt", 2)):
            x = K[f"{ad}_eksen"][:, i, c]
            v = x[np.isfinite(x)]
            r[k] = [round(float(np.median(v))), *(round(float(q)) for q in np.percentile(v, [25, 75])), len(v), len(x)] if len(v) >= len(x) / 2 else None
        out.append(r)
    return out


def girdap(K: dict, ad: str) -> dict | None:
    """60° kuzey zonal rüzgârın ölçülen ilk ve son gündeki ortancası, ters dönen üye; hiç ölçülmediyse None."""
    u, G = K[f"{ad}_u60"], K["bilgi"]["urun"][ad]["gun"]
    w = np.flatnonzero(np.isfinite(u).any(0))
    if not len(w):
        return None
    i, j = int(w[0]), int(w[-1])
    return {"hpa": K["bilgi"]["urun"][ad]["strato_hpa"], "ilk": [G[i], round(float(np.nanmedian(u[:, i])))], "son": [G[j], round(float(np.nanmedian(u[:, j])))],
            "ters": [int((u < 0).any(1).sum()), int(np.isfinite(u).all(1).sum())]}


# öncü → sonuç: (öncü, sonuç, öncü artınca sonucun aynı ailede arttığı/azaldığı sözler)
BAG = (("tm_avrupa", "balkan", "Avrupa blokajı daha uzun süren üyelerde iki gün sonra Balkanlar daha {}", ("ılık", "soğuk")),
       ("sirt", "balkan", "Britanya–Norveç sırtı daha güçlü olan üyelerde iki gün sonra Balkanlar daha {}", ("ılık", "soğuk")),
       ("rusya", "balkan", "Batı Rusya'nın daha soğuk olduğu üyelerde iki gün sonra Balkanlar daha {}", ("soğuk", "ılık")),
       ("gronland", "jet", "Grönland üzerinde yüksekliği fazla olan üyelerde jet vekili iki gün sonra daha {}", ("kuzeyde", "güneyde")))


def baglar(K: dict, x: tuple = (4, 10)) -> list[dict]:
    """Aynı üyede öncü ile iki gün sonraki sonucun ilişkisi, aile aile. Yalnız iki ailede de aynı işaretli ve |r| ≥ 2/√n olan yazılır. Birlikte değişmedir, neden kanıtı değildir."""
    out = []
    for p, q, soz, (arti, eksi) in BAG:
        R = {}
        for ad in sn.aileler(K):
            G = [g for g in gunleri(K, ad, x) if a.kaydir(g, -2) in _ix(K, ad)]
            if len(G) < 3:
                continue
            o = sn.oncu(K, ad, p)[:, [_ix(K, ad)[a.kaydir(g, -2)] for g in G]].mean(1)
            s = (K[f"{ad}_jet"][:, :, 0] if q == "jet" else K[f"{ad}_isaret"][:, :, al.ISARET.index(q)])[:, [_ix(K, ad)[g] for g in G]].mean(1)
            if o.std() > 0 and s.std() > 0:
                R[ad] = [round(float(np.corrcoef(o, s)[0, 1]), 2), len(o)]
        if len(R) == 2 and len({r > 0 for r, _ in R.values()}) == 1 and all(abs(r) >= sentez35.HATA_KAT / n ** .5 for r, n in R.values()):
            out.append({"oncu": p, "sonuc": q, "r": R, "soz": soz.format(arti if next(iter(R.values()))[0] > 0 else eksi)})
    return out


def aile_farki(K: dict, ilk: str, son: str) -> dict[str, list]:
    """İki ailenin aynı geçerli günlerde ayrıldığı ölçüler: {ölçü: [GEFS, ECMWF, hata]}; farkı hatasının iki katını ve ölçünün çeyrek sd'sini (varsa) aşanlar, büyükten küçüğe."""
    if len(sn.aileler(K)) < 2:
        return {}
    G = [g for g in a.gunler(ilk, son) if all(g in _ix(K, ad) for ad in al.AILE)]
    if not G:
        return {}
    out = {}
    for k in (*sn.ONCU, "balkan", "oluk", "jet", "eksen"):
        x = {}
        for ad in al.AILE:
            v = (sn.jet_kuzey(K, ad) if k == "jet" else K[f"{ad}_eksen"][:, :, 0] if k == "eksen" else sn.oncu(K, ad, k))[:, [_ix(K, ad)[g] for g in G]]
            v = np.nanmean(v, 1)
            x[ad] = v[np.isfinite(v)]
        if min(map(len, x.values())) < 2 * sn.EN_AZ:
            continue
        f, h = x["ifs"].mean() - x["gefs"].mean(), sum(v.var(ddof=1) / len(v) for v in x.values()) ** .5
        s = sd(k) if k not in ("jet", "eksen", "tm_avrupa") else None
        if h > 0 and abs(f) >= sentez35.HATA_KAT * h and (s is None or abs(f) >= s / 4):
            out[k] = [round(float(x["gefs"].mean()), 2), round(float(x["ifs"].mean()), 2), round(float(h), 2)]
    return dict(sorted(out.items(), key=lambda r: -abs(r[1][1] - r[1][0]) / r[1][2]))


HAFTALIK = ("balkan", "oluk", "rusya", "sirt", "blok", "ural", "gronland", "azor", "izlanda", "sibirya", "ncp")


def degisim_pencereleri(K: dict) -> list[dict]:
    """GEFS'te 11–17 → 18–24 → 25–31 → 32–35 geçişinde aynı üyelerin ortalama değişimi; hatasının iki katını ve yarım sd'yi geçen ölçüler. Bu vadede sınanmış beceri yoktur."""
    out = []
    if "gefs" not in sn.aileler(K):
        return out
    for x, y in zip(BANT[2:], BANT[3:]):
        gx, gy = gunleri(K, "gefs", x), gunleri(K, "gefs", y)
        if len(gx) < 3 or len(gy) < 3:
            continue
        R = {}
        for k in HAFTALIK:
            v = sn.oncu(K, "gefs", k)
            d = v[:, [_ix(K, "gefs")[g] for g in gy]].mean(1) - v[:, [_ix(K, "gefs")[g] for g in gx]].mean(1)
            d = d[np.isfinite(d)]
            if len(d) >= 2 * sn.EN_AZ and abs(d.mean()) >= sentez35.HATA_KAT * d.std(ddof=1) / len(d) ** .5 and abs(d.mean()) >= anomali.ESIK * sd(k):
                R[k] = [round(float(d.mean()), 1), round(float(d.std(ddof=1) / len(d) ** .5), 1), int((d * d.mean() > 0).sum()), len(d)]
        out.append({"once": [gx[0], gx[-1]], "sonra": [gy[0], gy[-1]], "eksik": len(gy) < y[1] - y[0] + 1, "olcu": R})
    return out
