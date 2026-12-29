"""35 günlük rapordaki üye sayılarının bağımsız kontrolü: raporun ve kar raporunun hesap kodunu kullanmaz, ham üye değerlerinden baştan sayar.

  python araclar/gunluk35_kontrol.py say HAM.npz BAŞLANGIÇ BİTİŞ          # döküm (JSON); ağ ve paket gerekmez, yalnız numpy
  python -W ignore araclar/gunluk35_kontrol.py kes ÇIKTI.npz BAŞLANGIÇ BİTİŞ ARŞİV.npz … [API.json …]      # önbellekten dört noktayı ayırır

HAM.npz içinde dört İstanbul noktasının modelden geldiği hâliyle değerleri durur: yağış ve kar dönem toplamı, sıcaklıklar anlık.
Ölçütler (İstanbul günü, saat +03.00): anlık değerler 00–23, yağış ve kar 01–24 damgalı saatlerden (damga biten saatindir).
  kar        her noktada günlük toplam; dört noktanın en yükseği ≥ 1 cm. Saatlik kar = modelin kendi karı ile faz tanısının (850 hPa ≤ −3 °C ve ıslak termometre ≤ 1 °C iken 0,7 cm/mm) ortalaması
  birikme    aynı kar, yalnız 2 m sıcaklığı ≤ 0,5 °C olan saatler; dört noktanın en yükseği ≥ 1 cm
  soguma     merkezde günün en düşük 850 hPa sıcaklığı ≤ −8 °C
  yagis      merkezde günlük toplam ≥ 1 mm
  birlikte   merkezde, 850 hPa ≤ −8 °C olan saatlerde düşen yağışın toplamı ≥ 1 mm
Bir gün tek koşudan okunur: dosyadaki "parca" satırı günün koşusunu verir, "_r" her satırın koşusunu. İkisi de yoksa (eski dosya) satırların koşusu bilinmez ve öyle yazılır.
En az 20 saati olan ama 24 saati tam olmayan gün "kısmi"dir: kar gösteren üye sayılır, göstermeyen üyenin o günü bilinmiyor kalır.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone

import numpy as np

NOKTA = ("merkez", "catalca", "sile", "anadolu")
DZ = {"ecmwf_ifs025": (14, -22, 146, 34), "gfs05": (20, -62, 106, -65)}      # model hücresi − gerçek yükseklik, m
AD = {"ecmwf_ifs025": "ECMWF IFS", "gfs05": "GEFS", "aifs": "ECMWF AIFS", "gem": "GEM"}
AILE = {"ecmwf_ifs025": "ECMWF", "aifs": "ECMWF", "gfs05": "GEFS", "gem": "GEM"}
BAS = lambda g: datetime.combine(date.fromisoformat(g), datetime.min.time(), timezone(timedelta(hours=3))).timestamp() / 3600
KONU = ("kar", "birikme", "soguma", "yagis", "birlikte")


def islak(t, td):
    """Stull (2011) ıslak termometre, çiy noktasından"""
    e = lambda x: np.exp(17.625 * x / (243.04 + x))
    r = np.clip(100 * e(td) / e(t), 5, 99)
    return t * np.arctan(0.151977 * np.sqrt(r + 8.313659)) + np.arctan(t + r) - np.arctan(r - 1.676331) + 0.00391838 * r ** 1.5 * np.arctan(0.023101 * r) - 4.686035


def gunluk(Z, m: str, g: str) -> dict:
    """Bir modelin bir günü: {konu: [üye] doğru/yanlış, gecerli: [üye], tmin, mm, cm}; o gün dosyada bütünüyle yoksa None."""
    b = BAS(g)
    an, top = b + np.arange(24), b + np.arange(1, 25)
    if f"{m}_saat" in Z:                                                      # API: saatlik değerler
        s = {round(x): i for i, x in enumerate(Z[f"{m}_saat"])}
        i, j = [s[round(h)] for h in an if round(h) in s], [s[round(h)] for h in top if round(h) in s]
        if min(len(i), len(j)) < 20:
            return None
        saat = min(len(i), len(j))
        al = lambda f, ix: Z[f"{m}_{f}"][:, ix].astype(float)
        t850, t2, td = ({k: al(f, ix) for k, ix in (("an", i), ("top", j))} for f in ("t850", "t2", "td"))
        mm, sf = al("tp", j), al("sf", j)
    else:
        saat, kosu = 24, None                                                 # GRIB: 6–24 saatlik dönemler ve anlar
        if f"{m}_parca" in Z:
            kosu = next((r for r, lo, hi in Z[f"{m}_parca"] if lo <= b and b + 24 <= hi), None)
            if kosu is None:                                                  # iki koşuya bölünen gün sayılmaz
                return None

        def oku(f, *ek):
            s = Z[f"{m}_{f}_r"] == kosu if kosu is not None else np.ones(len(Z[f"{m}_{f}_t"]), bool)
            return (Z[f"{m}_{f}_t"][s], Z[f"{m}_{f}_d"][s], Z[f"{m}_{f}"].astype(float)[:, s], *(Z[f"{m}_{e}"].astype(float)[:, s] for e in ek))

        def ara(f, h):
            t, _, a = oku(f)
            if len(t) < 2 or h[0] < t[0] or h[-1] > t[-1]:
                return None
            k = np.clip(np.searchsorted(t, h, "right") - 1, 0, len(t) - 2)
            w = ((h - t[k]) / (t[k + 1] - t[k]))[None, :, None]
            return np.where(w == 0, a[:, k], a[:, k] * (1 - w) + a[:, k + 1] * w)

        def pay(f):
            t, d, a = oku(f)
            k = np.searchsorted(t, top, "left")
            return None if k.max() >= len(t) or (top - t[k] + d[k] <= 0).any() else a[:, k] / d[k][None, :, None]
        dz = 0.0065 * np.array(DZ[m])
        ham = {f: {"an": ara(f, an), "top": ara(f, top)} for f in ("t850", "t2", "td", "rh") if f"{m}_{f}" in Z}
        mm = pay("tp")
        if mm is None or any(x is None for r in ham.values() for x in r.values()):
            return None
        t850 = {k: v - 273.15 for k, v in ham["t850"].items()}
        t2 = {k: v - 273.15 + dz for k, v in ham["t2"].items()}
        if "td" in ham:
            td = {k: v - 273.15 + dz for k, v in ham["td"].items()}
            mm, sf = mm * 1000, pay("sf") * 700
        else:
            g_ = {k: np.log(np.clip(ham["rh"][k], 1, 100) / 100) + 17.625 * t2[k] / (243.04 + t2[k]) for k in t2}
            td = {k: 243.04 * v / (17.625 - v) for k, v in g_.items()}
            t, _, _, cs = oku("tp", "cs")
            sf = mm * np.clip(cs[:, np.searchsorted(t, top, "left")], 0, 1) * 0.7
    gecerli = np.isfinite(mm).all((1, 2)) & np.logical_and.reduce([np.isfinite(x[k]).all((1, 2)) for x in (t850, t2, td) for k in ("an", "top")])
    faz = np.where((t850["top"] <= -3) & (islak(t2["top"], td["top"]) <= 1), 0.7 * mm, 0)
    kar = np.where(np.isfinite(sf), (sf + faz) / 2, faz)
    cm, tut = kar.sum(1).max(1), np.where(t2["top"] <= 0.5, kar, 0).sum(1).max(1)
    soguk = t850["top"][:, :, 0] <= -8
    return {"saat": saat, "gecerli": gecerli, "kar": cm >= 1, "birikme": tut >= 1, "soguma": t850["an"][:, :, 0].min(1) <= -8, "yagis": mm[:, :, 0].sum(1) >= 1,
            "birlikte": np.where(soguk, mm[:, :, 0], 0).sum(1) >= 1, "tmin": t850["an"][:, :, 0].min(1), "mm": mm[:, :, 0].sum(1), "cm": cm}


def donem(gunler: list) -> dict:
    """gunler: her gün için (gecerli, olay, günün 24 saati tam mı) ya da None. Bir üye bir kez sayılır; eksik günü olan ve hiçbir gün göstermeyen üye "bilinmiyor"dur."""
    var = [x for x in gunler if x is not None]
    if not var:
        return {"gosteren": 0, "gostermeyen": 0, "bilinmiyor": 0, "uye": 0}
    E = np.array([ok & o for ok, o, _ in var]).any(0)
    T = np.array([ok & t for ok, _, t in var]).all(0) & (len(var) == len(gunler))
    return {"gosteren": int(E.sum()), "gostermeyen": int((~E & T).sum()), "bilinmiyor": int((~E & ~T).sum()), "uye": len(E)}


def _kosu(Z, m: str, g: str) -> str | None:
    if f"{m}_parca" not in Z:
        return None
    return next((f"{datetime.fromtimestamp(int(r) * 3600, timezone.utc):%Y-%m-%d %HZ}" for r, lo, hi in Z[f"{m}_parca"] if lo <= BAS(g) and BAS(g) + 24 <= hi), None)


def say(dosya: str, a: str, b: str) -> dict:
    Z = np.load(dosya)
    G = [str(date.fromisoformat(a) + timedelta(i)) for i in range((date.fromisoformat(b) - date.fromisoformat(a)).days + 1)]
    out = {"donem": [a, b], "modeller": {}}
    for m in Z["modeller"]:
        X = {g: gunluk(Z, str(m), g) for g in G}
        r = {"aile": AILE[str(m)], "kosu": str(Z[f"{m}_kosu"]), "gunun_saati": {g: x and x["saat"] for g, x in X.items()}, "gunun_kosusu": {g: _kosu(Z, str(m), g) for g in G}, "konu": {}}
        for k in KONU:
            gun = {g: None if x is None else [int((x["gecerli"] & x[k]).sum()), int(x["gecerli"].sum()), int((~x["gecerli"]).sum())] for g, x in X.items()}
            r["konu"][k] = {"gun [gösteren, geçerli, geçersiz]": gun, "gunluk_zirve": max((v[:2] for v in gun.values() if v), key=lambda v: v[0] / max(v[1], 1), default=None),
                            "donemde_en_az_bir": donem([None if x is None else (x["gecerli"], x[k], x["saat"] == 24) for x in X.values()])}
        # kar gösteren üyelerde öteki göstergeler: aynı üye, aynı gün. Kar için −8 °C'nin ön şart olup olmadığını gösterir
        r["kar_gosterenlerde"] = {g: {"kar": int(x["kar"].sum()), "en_dusuk_850_ortanca": round(float(np.median(x["tmin"][x["kar"]])), 1), **{k: int((x["kar"] & x[k]).sum()) for k in ("soguma", "yagis", "birlikte", "birikme")}}
                                  for g, x in X.items() if x is not None and x["kar"].any()}
        out["modeller"][AD[str(m)]] = r
    M = out["modeller"].values()
    t = [r["konu"]["kar"]["donemde_en_az_bir"] for r in M]
    out["kar_toplami"] = {"gosteren": sum(x["gosteren"] for x in t), "bilinmiyor": sum(x["bilinmiyor"] for x in t), "uye": sum(x["uye"] for x in t),
                          "gunluk_zirvelerin_toplami": sum((r["konu"]["kar"]["gunluk_zirve"] or [0])[0] for r in M),
                          "formul": "her modelde dönemin en az bir gününde kar ≥ 1 cm gösteren üye bir kez sayılır, sonra modeller toplanır; oy ya da yüzde değildir"}
    return out


def kes(cikti: str, a: str, b: str, *dosyalar: str) -> None:
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from havadrm.config import POINTS
    from havadrm.sources import arsiv
    P = arsiv.all_points()
    ix = [next(i for i, p in enumerate(P) if (p.lat, p.lon) == (q.lat, q.lon)) for q in POINTS]
    lo, hi = BAS(a) - 24, BAS(b) + 48
    out, adlar = {}, []
    for d in dosyalar:
        if d.endswith(".npz"):
            m = "gfs05" if "gfs05" in d else "ecmwf_ifs025"
            z = np.load(d)
            for f in ("tp", "t850", "t2", "td", "rh", "sf", "cs"):
                if f in z:
                    s = (z[f + "_t"] >= lo) & (z[f + "_t"] <= hi)
                    out |= {f"{m}_{f}": z[f][:, s][:, :, ix], f"{m}_{f}_t": z[f + "_t"][s], f"{m}_{f}_d": z[f + "_d"][s], **({f"{m}_{f}_r": z[f + "_r"][s]} if f + "_r" in z else {})}
            if "parca" in z:
                out[f"{m}_parca"] = z["parca"]
            out[f"{m}_kosu"] = Path(d).name.split("_")[-4 if m == "gfs05" else -4]
        else:
            L = json.loads(Path(d).read_text())
            n = sorted({k.split("_member")[1] if "_member" in k else "00" for k in L[0]["hourly"] if k != "time"})
            m = "gem" if len(n) < 30 else "aifs"
            t = np.array([datetime.fromisoformat(x).replace(tzinfo=timezone(timedelta(hours=3))).timestamp() / 3600 for x in L[0]["hourly"]["time"]])
            s = (t >= lo) & (t <= hi)
            for f, v in (("tp", "precipitation"), ("t850", "temperature_850hPa"), ("t2", "temperature_2m"), ("td", "dew_point_2m"), ("sf", "snowfall")):
                A = np.array([[[np.nan if x is None else x for x in p["hourly"][v if i == "00" else f"{v}_member{i}"]] for p in L] for i in n], "float32").transpose(0, 2, 1)[:, s]
                out[f"{m}_{f}"] = np.where((A < 0) & (A >= -.1), 0, A).astype("float32") if f == "tp" else A          # AIFS'in kuru saatlerdeki sayısal gürültüsü
            out |= {f"{m}_saat": t[s], f"{m}_kosu": "kaynak gün başına köken bildirmiyor"}
        adlar.append(m)
    np.savez_compressed(cikti, modeller=adlar, noktalar=NOKTA, **out)


if __name__ == "__main__":
    if sys.argv[1] == "kes":
        kes(*sys.argv[2:])
    else:
        print(json.dumps(say(*sys.argv[2:5]), ensure_ascii=False, indent=1))
