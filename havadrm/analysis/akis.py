"""Haftalık haritanın okunur katmanları: sırt ve oluk eksenleri, adlandırılmış basınç merkezleri, soğuk/ılık akış okları.

Hepsi haftalık ortalama *gerçek* alandan (normal + sapma) çıkarılır; sapma yalnız eksenlerin gücünü tartmak içindir.
Akış, yaklaşık 1500 m'nin (850 hPa) jeostrofik rüzgarıdır: yükseklik, yer basıncı ve 850 hPa sıcaklığından hipsometrik
olarak hesaplanır. Oklar haftalık ortalama akışı izler, tek bir hava parçasının gerçek yolu değildir.
"""
from __future__ import annotations

import numpy as np

from ..config import MAIN_POINT

LATS = np.arange(90, -60.1, -2.5)
LONS = np.arange(0, 360, 2.5)
KM = 111.2                       # km / enlem derecesi
EKSEN_GENLIK = 30.0              # m; eksenin iki yanına (1700 km) göre kabarıklık ya da çukurluk
EKSEN_SAPMA = 25.0               # m; eksen boyunca normalden sapma en az bu kadar ve aynı işaretli olmalı
EKSEN_BOY = 5                    # enlem satırı (≥ 10°)
RUZGAR = 3.0                     # m/s; altında "belirgin akış yok"

ADLAR = (("Y", (25, 52, -48, -9), "Azor yükseği"), ("Y", (38, 68, 62, 125), "Sibirya yükseği"), ("Y", (54, 72, 5, 50), "İskandinavya yükseği"),
         ("A", (50, 72, -50, -5), "İzlanda alçağı"), ("A", (30, 46, 5, 38), "Akdeniz alçağı"), ("A", (40, 62, 150, 225), "Aleut alçağı"))
YERLER = (("Orta Avrupa", 49, 13), ("Balkanlar", 43.5, 21), ("Baltık", 57, 22), ("İskandinavya", 64, 16), ("Batı Rusya", 56, 40), ("Ukrayna", 49, 32),
          ("Karadeniz'in kuzeydoğusu", 47, 42), ("Kafkasya", 42.5, 45), ("Hazar", 42, 52), ("Sibirya'nın batısı", 56, 60), ("Karadeniz", 43.3, 34),
          ("Orta Akdeniz", 37, 16), ("Batı Akdeniz", 40, 5), ("Ege", 38.5, 25), ("Libya", 30, 18), ("Mısır", 29, 31), ("Suriye", 34.5, 38),
          ("Batı Avrupa", 48, 2), ("İber Yarımadası", 40, -5), ("Britanya", 54, -3), ("Kuzey Afrika", 32, 3), ("Doğu Anadolu", 39, 41), ("İran", 34, 51))


YON = ("kuzeyden", "kuzeydoğudan", "doğudan", "güneydoğudan", "güneyden", "güneybatıdan", "batıdan", "kuzeybatıdan")


def at(a: np.ndarray, la, lo):
    """Izgarada iki doğrusal ara değer; a: [..., enlem, boylam]"""
    y = np.clip((90 - np.asarray(la, float)) / 2.5, 0, a.shape[-2] - 1.001)
    x = (np.asarray(lo, float) % 360) / 2.5
    j, i = y.astype(int), x.astype(int) % a.shape[-1]
    t, u, k = y - j, x - np.floor(x), (i + 1) % a.shape[-1]
    return (1 - t) * ((1 - u) * a[..., j, i] + u * a[..., j, k]) + t * ((1 - u) * a[..., j + 1, i] + u * a[..., j + 1, k])


def _boy(x):
    return (np.asarray(x) + 180) % 360 - 180


def _km(a, b) -> float:
    """İki [enlem, boylam] arası büyük daire, km"""
    p, q = np.radians(a), np.radians(b)
    return float(6371 * np.arccos(np.clip(np.sin(p[0]) * np.sin(q[0]) + np.cos(p[0]) * np.cos(q[0]) * np.cos(p[1] - q[1]), -1, 1)))


# --- sırt ve oluk ------------------------------------------------------------------------

def eksenler(z: np.ndarray, sapma: np.ndarray) -> list[dict]:
    """500 hPa'da her enlemde yüksekliğin batı–doğu tepe ve çukurları; komşu enlemdekiler birleşip ekseni verir."""
    out = []
    for s, ad in ((1, "sirt"), (-1, "oluk")):
        acik, bitti = [], []
        for j in np.flatnonzero((LATS <= 75) & (LATS >= 27.5)):
            r, la = s * z[j], LATS[j]
            yan = 1700 / (KM * np.cos(np.radians(la)))
            tepe = np.flatnonzero((r > np.roll(r, 1)) & (r >= np.roll(r, -1)))
            nokta = []
            for i in tepe:
                a, b, c = r[i - 1], r[i], r[(i + 1) % len(r)]
                lo = LONS[i] + 2.5 * 0.5 * (a - c) / min(a - 2 * b + c, -1e-6)
                g = b - (at(s * z, la, lo - yan) + at(s * z, la, lo + yan)) / 2
                if g >= EKSEN_GENLIK:
                    nokta.append((la, float(lo), float(g), float(s * at(sapma, la, lo))))
            yeni = []
            for n in nokta:                              # en yakın açık ekseni uzat
                ad_ = [(abs(_boy(e[-1][1] - n[1])) * np.cos(np.radians(la)), k) for k, e in enumerate(acik)]
                u = min(ad_, default=(99, -1))
                if u[0] <= 4.5:
                    e = acik.pop(u[1])
                    e.append(n)
                    yeni.append(e)
                else:
                    yeni.append([n])
            bitti += acik
            acik = yeni
        for e in bitti + acik:
            sap = np.array([n[3] for n in e])
            if len(e) < EKSEN_BOY:
                continue
            ok = np.flatnonzero(sap > 0)                 # uçlarda sapması ters olan parça kırpılır
            if not len(ok):
                continue
            e = e[ok[0]:ok[-1] + 1]
            if len(e) < EKSEN_BOY or np.mean([n[3] for n in e]) < EKSEN_SAPMA:
                continue
            lo = np.unwrap([n[1] for n in e], period=360)
            pad = np.pad(lo, 1, mode="reflect", reflect_type="odd")
            lo = (pad[:-2] + 2 * pad[1:-1] + pad[2:]) / 4
            out.append({"t": ad, "g": round(float(np.mean([n[2] + n[3] for n in e]))),
                        "p": [[round(float(n[0]), 1), round(float(_boy(x)), 1)] for n, x in zip(e, lo)]})
    return sorted(out, key=lambda e: -e["g"] * len(e["p"]))[:12]


# --- basınç merkezleri -------------------------------------------------------------------

def merkezler(p: np.ndarray, dag: np.ndarray) -> list[list]:
    """Gerçek yer basıncının yüksek ve alçak merkezleri: [enlem, boylam, hPa, 'Y' | 'A', ad ya da '']"""
    out = []
    for s, h in ((1, "Y"), (-1, "A")):
        a = np.where(dag, -np.inf, s * p)
        for j in np.flatnonzero((LATS <= 80) & (LATS >= -25)):
            for i in range(len(LONS)):
                v = a[j, i]
                yan = a[max(j - 2, 0):j + 3][:, np.arange(i - 2, i + 3) % len(LONS)]
                if not np.isfinite(v) or v < yan.max() or (LATS[j] >= 65 and 285 <= LONS[i] <= 345):   # Grönland buzulu: indirgenmiş basınç
                    continue
                w = np.radians(np.arange(0, 360, 30))
                q = at(s * p, LATS[j] + 11 * np.cos(w), LONS[i] + 11 * np.sin(w) / np.cos(np.radians(min(LATS[j], 75))))
                if v - q.mean() < 2.0:
                    continue
                lo = float(_boy(LONS[i]))
                ad = next((n for k, (g, u, b, d), n in ADLAR if k == h and g <= LATS[j] <= u and (b <= lo <= d or b <= lo + 360 <= d)), "")
                out.append([float(LATS[j]), lo, round(float(p[j, i])), h, ad, float(v - q.mean())])
    out.sort(key=lambda m: -m[5])
    son, gor = [], set()
    for m in out:                                        # aynı ad bir kez; çok yakın aynı cins merkez bir kez
        if any(n[3] == m[3] and _km(n[:2], m[:2]) < 1500 for n in son):
            continue
        son.append(m[:4] + ["" if m[4] in gor else m[4]])
        gor.add(m[4])
    return son[:14]


# --- akış --------------------------------------------------------------------------------

def ruzgar(msl: np.ndarray, t850: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """850 hPa jeostrofik rüzgar (u, v), m/s; [..., enlem, boylam]. 20° enlemin güneyinde tanımsız (0)."""
    z = 287.05 * (t850 + 273.15 + 4.9) / 9.80665 * np.log(np.maximum(msl, 900) / 850)
    f = 2 * 7.292e-5 * np.sin(np.radians(LATS))[:, None]
    dy = 2.5 * KM * 1000
    dzdy = -np.gradient(z, dy, axis=-2)                  # enlem kuzeyden güneye azalır
    dzdx = (np.roll(z, -1, -1) - np.roll(z, 1, -1)) / (2 * dy * np.maximum(np.cos(np.radians(LATS)), .1)[:, None])
    k = np.where(LATS[:, None] >= 20, 9.80665 / np.where(np.abs(f) < 1e-5, 1e-5, f), 0)
    return -k * dzdy, k * dzdx


def iz(u, v, la: float, lo: float, km: float, yon: int = 1, adim: float = 100.0) -> list[tuple[float, float]]:
    """(la, lo)'dan akış boyunca (yon=1) ya da akışın geldiği yöne (−1) km kadar iz; rüzgar 1,5 m/s altına inerse durur."""
    p = [(la, lo)]
    for _ in range(int(km / adim)):
        a, b = p[-1]
        x, y = float(at(u, a, b)), float(at(v, a, b))
        h = np.hypot(x, y)
        if h < 1.5:
            break
        a2, b2 = a + yon * y / h * adim / 2 / KM, b + yon * x / h * adim / 2 / KM / np.cos(np.radians(a))
        x, y = float(at(u, a2, b2)), float(at(v, a2, b2))
        h = max(np.hypot(x, y), .1)
        a, b = a + yon * y / h * adim / KM, b + yon * x / h * adim / KM / np.cos(np.radians(a2))
        if not 24 <= a <= 80:
            break
        p.append((a, b))
    return p


def _nokta(p) -> list[list[float]]:
    q = p[::3] + ([p[-1]] if (len(p) - 1) % 3 else [])
    return [[round(float(a), 1), round(float(_boy(b)), 1)] for a, b in q]


def gelen_cumle(g: dict) -> str:
    """Harita altındaki "hava nereden geliyor" cümlesi."""
    pay = f"Üyelerin %{round(100 * g['pay'])} kadarı benzer yönü gösteriyor."
    if not g["ad"]:
        return "Bu hafta Türkiye'ye belirgin bir hava akışı görünmüyor."
    if g["pay"] < 0.6:
        return f"Türkiye'ye havanın nereden geleceği belirsiz: üyelerin yalnız %{round(100 * g['pay'])} kadarı benzer yönü gösteriyor."
    ne = {-1: "Bu hava İstanbul'un mevsim normalinden soğuk", 1: "Bu hava İstanbul'un mevsim normalinden ılık", 0: "Bu hava İstanbul'un mevsim normaline yakın"}[g["c"]]
    return f"Haftalık ortalama akış Türkiye'ye ağırlıkla {YON[g['yon']]}, {g['ad']} yönünden. {ne}. {pay}"


def oklar(u, v, t: np.ndarray, dag: np.ndarray, uzak: list | None = None, n: int = 3) -> list[dict]:
    """Avrupa–Atlantik'te sıcaklığı en çok taşıyan akışlar: c = −1 soğuk (kuzeyden iner), +1 ılık. uzak: çakışmaması gereken iz."""
    aday = []
    for la in np.arange(32.5, 70.1, 2.5):
        for lo in np.arange(-45, 60.1, 5):
            if np.hypot(at(u, la, lo), at(v, la, lo)) < 4:
                continue
            g, i = iz(u, v, la, lo, 900, -1), iz(u, v, la, lo, 900)
            p = g[::-1] + i[1:]
            if len(p) < 15 or min(_km(q, (39.5, 33)) for q in p[::2]) < 1000:      # Türkiye'nin üstü gelen hava okuna kalır
                continue
            if any(at(dag.astype(float), *q) > 0.3 for q in p[::2]):
                continue
            dt = float(at(t, *p[-1]) - at(t, *p[0]))     # akış ılığa gidiyorsa soğuk taşıyordur
            if abs(dt) >= 5:
                aday.append((abs(dt), -1 if dt > 0 else 1, p))
    aday.sort(key=lambda a: -a[0])
    out, say = [], {-1: 0, 1: 0}
    dolu = [uzak] if uzak else []
    for g, c, p in aday:
        if say[c] >= n or any(_km(a, b) < 900 for q in dolu for a in p[::3] for b in q[::3]):
            continue
        dolu.append(p)
        say[c] += 1
        out.append({"c": c, "p": _nokta(p)})
    return out


def yer(la: float, lo: float) -> str:
    return min(YERLER, key=lambda y: _km((la, lo), y[1:]))[0]


def gelen(uye: list[tuple[np.ndarray, np.ndarray]], u, v, t, tn) -> dict:
    """Türkiye'nin kuzeybatısına haftalık ortalama akış nereden geliyor? uye: model başına (u, v)[üye, …]."""
    I = (MAIN_POINT.lat, MAIN_POINT.lon)
    kutu = [(a, b) for a in (38.5, 41, 43.5) for b in (26, 29, 32)]
    ort = lambda x: np.mean([at(x, *k) for k in kutu], axis=0)
    U, V = float(ort(u)), float(ort(v))
    h = np.hypot(U, V)
    pay = float(np.mean([np.mean((ort(a) * U + ort(b) * V) / np.maximum(np.hypot(ort(a), ort(b)) * h, 1e-6) >= np.cos(np.radians(60))) for a, b in uye]))
    p = iz(u, v, *I, 1500, -1)
    if h < RUZGAR or len(p) < 8:
        return {"ad": None, "c": 0, "hiz": round(float(h), 1), "pay": round(pay, 2), "p": []}
    bas = p[-1]
    fark = float(np.mean([at(t, *q) for q in p[5:]]) - np.mean([at(tn, *k) for k in kutu]))   # yol boyunca hava − İstanbul normali
    return {"ad": yer(*bas), "c": -1 if fark <= -2 else 1 if fark >= 2 else 0, "fark": round(fark, 1), "hiz": round(float(h), 1),
            "iz": p, "yon": int(round((np.degrees(np.arctan2(-U, -V)) % 360) / 45)) % 8, "pay": round(pay, 2), "p": _nokta(p[::-1])}
