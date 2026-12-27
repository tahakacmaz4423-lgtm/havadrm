"""Erken sistem bildiriminin geçmiş sınavı: eski kural ile yeni kural aynı günlerin gerçek tahminleriyle, uygulamanın kendi koduyla yeniden oynatılır.

  python araclar/uyari_indir.py gefs | ecmwf | ec46 | gozlem           # önce veri
  mkdir -p .cache/eski && git archive 1c7de81 havadrm | tar -x -C .cache/eski
  python araclar/uyari_sinav.py                                       # ≈ 1 dk; .cache/uyari_sinav.json ve özet

Her kış günü bir rapor sayılır: o günün 00 UTC GEFS koşusu (3 ve 7 gün öncekilerle), o günün ECMWF topluluğu, 2026 sonbaharında EC46 da.
Kanada topluluğunun ve daha eski EC46'nın açık arşivi yok: "eksik" girer. Gözlem, GEFS'in 0. saat çözümlemesidir.
Gerçekleşen sistem: 7 günlük ortalamada sekiz işaretten en az üçü bir standart sapmayı aşmış (hareket_olcum.py'deki "düzen kuruldu" ölçüsü).
Tahmin tuttu: ortası en çok 3 gün yanındaki pencerede düzen kurulmuş ve söylenen işaretlerden en az biri onların arasında.
Şans payı: aynı söz, aynı takvim gününde öteki kışlarda söylenseydi ne kadar tutardı.
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
C = KOK / ".cache"
DONEM = {"2023/24": (date(2023, 11, 1), date(2024, 2, 28)), "2024/25": (date(2024, 11, 1), date(2025, 2, 28)), "2025/26": (date(2025, 11, 1), date(2026, 2, 28)),
         "2026 sonbahar": (date(2026, 9, 24), date(2026, 12, 26))}
VADE = ((1, 10), (11, 17), (18, 24), (25, 31), (32, 35))
gunler = lambda a, b: [a + timedelta(i) for i in range((b - a).days + 1)]


def oku(ad):
    z = np.load(C / f"uyari_{ad}.npz")
    return dict(zip(z["s"].tolist(), z["a"].astype(float)))


def isaretler(H, A):
    """A: [alan, gün, nokta] → {işaret: [1, gün]}"""
    P = H.noktalar()
    return {k: sum(w * np.mean([A["zt".index("z" if s["alan"] == "z" else "t")][:, P.index((float(a), float(b)))] for a, b in p], axis=0) for w, p in s["terim"])[None]
            for k, s in H.tablo()["isaret"].items()}


# --- oynatma: çağıran, hangi havadrm'nin kullanılacağını PYTHONPATH ile seçer -------------------------

def oynat(donem: str, tek: bool = False) -> dict:
    """tek: yeni kural, ama ikinci aile şartı olmadan; şartın kendi katkısını ayırmak için."""
    from havadrm import app_data
    from havadrm.analysis import hareket as H
    yeni = hasattr(app_data, "uyari")
    if tek:
        app_data.uyari.EN_AZ = 1
    ge, ec, e46 = oku("gefs"), oku("ecmwf"), json.loads((C / "uyari_ec46.json").read_text())
    ham = {}

    def kos(d):
        if d not in ham:
            ham[d] = isaretler(H, ge[str(d)]) if str(d) in ge and np.isfinite(ge[str(d)]).all() else None
        return (d, ham[d], [d + timedelta(i) for i in range(5, 36)]) if ham[d] else None
    a, b = DONEM[donem]
    gec, out = [], []
    for d in gunler(a, b):
        K = [x for n in (0, 3, 7) if (x := kos(d - timedelta(n)))]
        if not K or K[0][0] != d:
            continue
        w = e46.get(str(d), {}).get("w", {})
        weeks = [{"start": s, "end": str(date.fromisoformat(s) + timedelta(6)), "z": z} for s, z in w.items()]
        from havadrm.analysis.sistem_takip import pencereler
        h = H.yaz(K, weeks) | {"pen": [{"kosu": str(r), "P": [x | {"c": str(x["c"])} for x in pencereler(y, r, g)]} for r, y, g in reversed(K)]}
        if yeni:
            from havadrm.analysis import destek
            E = ec.get(str(d))
            G = [d + timedelta(i) for i in range(5, 16)]
            baska = {"ifs_ens": {"kosu": str(d), "P": pencereler(isaretler(H, E), d, G, kayma=False)} if E is not None and np.isfinite(E).all() else {"neden": "arşivde yok"},
                     "gem": {"neden": "arşivi yok"}, "ec46": {"kosu": str(d), "hafta": weeks} if weeks else {"neden": "arşivi yok"}}
            S, _ = app_data.takip(h, weeks, gec, None, d, None, baska)
            n = H.haber(h, gec, (), S, d)
        else:
            S, _ = app_data.takip(h, weeks, gec, None, d)
            n = H.haber(h, gec, (), S)
        doc = {"date": str(d), "kosu": str(d), "hareket": {x["start"]: [x["puan"]] + ([1] if x.get("haber") else []) for x in h["haftalar"]}, "takip": json.loads(json.dumps(S))}
        gec = [x if i < len(gec) - 1 else {k: v for k, v in x.items() if k != "takip"} for i, x in enumerate(gec)][-40:] + [doc]
        r = {"d": str(d), "olay": [{k: o.get(k) for k in ("id", "orta", "p", "durum", "haber", "onay", "sahip", "oylar", "onceki")} | {"ilk_gun": o["iz"][0][0], "puan": o["iz"][-1][1], "hal": (o.get("haller") or [[0, None]])[-1][1]}
                                   for o in S["olay"] if o["durum"] == "açık" or o.get("bitti") == str(d)], "haber": n}
        if n:
            o = next((o for o in S["olay"] if o.get("haber") == str(d)), None)
            x = next((x for x in h["haftalar"] if x.get("haber")), None)
            r["soz"] = {"id": o["id"] if o else None, "orta": o["orta"] if yeni else str(date.fromisoformat(x["start"]) + timedelta(3)),
                        "p": o["p"] if yeni else {i["k"]: i["g"] for i in x["isaret"]}}
        out.append(r)
    return {"donem": donem, "gun": out}


# --- ölçme ---------------------------------------------------------------------------------------------

def gercek(H):
    """{gün: [işaretlerin 7 günlük gözlenen sapması]}"""
    g, T = oku("gozlem"), H.tablo()["isaret"]
    k = {d: isaretler(H, a[:, None, :]) for d, a in g.items()}
    out = {}
    for s in k:
        c = date.fromisoformat(s)
        L = [c + timedelta(i) for i in range(-3, 4)]
        if all(str(d) in k for d in L):
            out[c] = {i: float(np.mean([k[str(d)][i][0, 0] - T[i]["nrm"][H._doy(d)] for d in L]) / T[i]["sd"]) for i in T}
    return out


kurulan = lambda z: [k for k, v in z.items() if v >= 1]


def tuttu(Z, c, p, pay=3):
    """True/False; gözlem yoksa None"""
    L = [Z.get(c + timedelta(i)) for i in range(-pay, pay + 1)]
    if any(z is None for z in L):
        return None
    return any(len(K := kurulan(z)) >= 3 and set(K) & {k for k, v in p.items() if v} for z in L)


def sans(Z, c, p):
    """Aynı sözün öteki kışların aynı gününde tutma payı"""
    L = [tuttu(Z, date(c.year + n, c.month, min(c.day, 28)), p) for n in (-3, -2, -1, 1, 2, 3)]
    L = [x for x in L if x is not None]
    return float(np.mean(L)) if L else None


def olaylar(Z, a, b):
    """Gerçekleşen sistemler: en az 3 işaretin kurulduğu, birbirinden 7 günden uzak tepeler"""
    out = []
    for c in sorted((c for c in Z if a <= c <= b and len(kurulan(Z[c])) >= 3), key=lambda c: (-len(kurulan(Z[c])), -sum(Z[c].values()))):
        if all(abs((c - x).days) > 7 for x in out):
            out.append(c)
    return sorted(out)


def karli(kar, c):
    L = [kar.get(str(c + timedelta(i))) for i in range(-3, 4)]
    return None if any(x is None for x in L) and not any((x or 0) >= 1 for x in L) else any((x or 0) >= 1 for x in L)


ort = lambda L: (sum(1 for x in L if x), sum(x is not None for x in L))
yuz = lambda L: "–" if not (n := ort(L))[1] else f"{n[0]}/{n[1]} (%{100 * n[0] / n[1]:.0f})"
orta = lambda L: "–" if not L else f"{np.median(L):.0f} gün (en az {min(L)}, en çok {max(L)})"


def olc(R: dict) -> dict:
    from havadrm.analysis import aile, hareket as H, sistem_takip as st
    Z, kar = gercek(H), json.loads((C / "uyari_kar.json").read_text())
    D = date.fromisoformat
    out = {"haber": {}, "vade": {}, "olay": {}}
    for sur in R:
        for don, r in R[sur].items():
            L = [(D(g["d"]), g["soz"]) for g in r["gun"] if g.get("soz")]
            out["haber"].setdefault(sur, {})[don] = [{"gun": str(d), "orta": s["orta"], "vade": (D(s["orta"]) - d).days, "tuttu": tuttu(Z, D(s["orta"]), s["p"]),
                                                      "sans": sans(Z, D(s["orta"]), s["p"]), "kar": karli(kar, D(s["orta"])), "p": s["p"], "id": s["id"]} for d, s in L]
    # gerçekleşen her sistem: ilk işaret, ilk bağımsız doğrulama, haber
    for don, (a, b) in DONEM.items():
        T = []
        for c in olaylar(Z, a + timedelta(14), b + timedelta(8)):
            K = set(kurulan(Z[c]))
            x = {"orta": str(c), "isaret": sorted(K), "kar": karli(kar, c)}
            uy = lambda o: abs((D(o["orta"]) - c).days) <= 3 and K & {k for k, v in o["p"].items() if v}
            for sur in R:
                G = R[sur][don]["gun"]
                gor = [D(g["d"]) for g in G if any(uy(o) and o["puan"] >= 4 for o in g["olay"])]
                hab = [D(g["d"]) for g in G if g.get("soz") and uy(g["soz"])]
                x[sur] = {"ilk": (c - gor[0]).days if gor else None, "haber": (c - hab[0]).days if hab else None}
                if sur == "yeni":
                    on = [D(g["d"]) for g in G if any(uy(o) and o["oylar"] and (y := o["oylar"][-1])[0] == g["d"] and y[1].count("+") >= 2 and "−" not in y[1] for o in g["olay"])]
                    x[sur]["onay"] = (c - on[0]).days if on else None
            T.append(x)
        out["olay"][don] = T
    # vadeye göre: GEFS adayları tek başına ve ikinci aileyle
    ge, ec, e46 = oku("gefs"), oku("ecmwf"), json.loads((C / "uyari_ec46.json").read_text())
    V = {v: [] for v in VADE}
    esik = []
    for don, (a, b) in DONEM.items():
        for d in gunler(a, b):
            if str(d) not in ge or not np.isfinite(ge[str(d)]).all():
                continue
            P = st.pencereler(isaretler(H, ge[str(d)]), d, [d + timedelta(i) for i in range(5, 36)])
            E = st.pencereler(isaretler(H, ec[str(d)]), d, [d + timedelta(i) for i in range(5, 16)], kayma=False) if str(d) in ec and np.isfinite(ec[str(d)]).all() else None
            if E and don != "2026 sonbahar":
                esik += [[sum(v >= 1 for v in w["p"].values()) / 8, sum(v >= 1 for v in next(x for x in P if x["c"] == w["c"])["p"].values()) / 8] for w in E]
            W = [{"start": s, "z": z} for s, z in e46.get(str(d), {}).get("w", {}).items()]
            for w in st.adaylar(P):
                o = {"orta": w["c"], "p": w["p"], "z": w["z"]}
                V[next(v for v in VADE if v[0] <= w["lead"] <= v[1])].append({
                    "d": str(d), "don": don, "c": str(w["c"]), "puan": st.toplam(w), "tuttu": tuttu(Z, w["c"], w["p"]), "sans": sans(Z, w["c"], w["p"]), "kar": karli(kar, w["c"]),
                    "ec": aile.tutum(o, E, d, d, "ifs_ens")["oy"] if E else "eksik", "ec46": aile.tutum_ec46(o, W, d, d)["oy"] if W else "eksik"})
    out["vade"] = {f"{a}–{b}": L for (a, b), L in V.items()}
    out["esik"] = np.mean(esik, axis=0).round(3).tolist()
    return out


def ozetle(o: dict) -> None:
    KIS = [d for d in DONEM if "sonbahar" not in d]
    print("ECMWF ve GEFS'te bir işaretin üst %20 eşiğini aşma payı (8–12. gün, beklenen ≈ .20):", o["esik"])
    for ad, Dn in (("üç kış", KIS), ("2026 sonbahar", ["2026 sonbahar"])):
        for s in ("eski", "tek", "yeni"):
            L = [x for d in Dn for x in o["haber"][s][d]]
            S = [x["sans"] for x in L if x["sans"] is not None]
            print(f"{ad} {s}: {len(L)} haber, tutan {yuz([x['tuttu'] for x in L])}, şans payı {'–' if not S else f'%{100 * np.mean(S):.0f}'}, dönemde kar {yuz([x['kar'] for x in L])}, vade {orta([x['vade'] for x in L])}")
        T = [x for d in Dn for x in o["olay"][d]]
        for s in ("eski", "tek", "yeni"):
            print(f"  {s}: gerçekleşen {len(T)} sistemden izlenen {sum(x[s]['ilk'] is not None for x in T)}, haberi verilen {sum(x[s]['haber'] is not None for x in T)}; ilk işaret {orta([x[s]['ilk'] for x in T if x[s]['ilk'] is not None])}, haber {orta([x[s]['haber'] for x in T if x[s]['haber'] is not None])}"
                  + (f", ilk bağımsız doğrulama {sum(x[s]['onay'] is not None for x in T)} sistemde {orta([x[s]['onay'] for x in T if x[s]['onay'] is not None])}" if s == "yeni" else ""))
    for v, L in o["vade"].items():
        for ad, M in (("üç kış", [x for x in L if "sonbahar" not in x["don"]]), ("sonbahar", [x for x in L if "sonbahar" in x["don"]])):
            say = lambda M: f"{yuz([x['tuttu'] for x in M])} şans %{100 * np.mean([x['sans'] for x in M if x['sans'] is not None] or [np.nan]):.0f} · {len({(x['don'], round(date.fromisoformat(x['c']).toordinal() / 7)) for x in M})} ayrı hafta"
            print(f"{v} gün, {ad}: GEFS adayı {len(M)}: {say(M)}")
            for k, n in (("ec", "ECMWF"), ("ec46", "EC46")):
                for oy in ("destek", "kararsız", "karşı"):
                    if N := [x for x in M if x[k] == oy]:
                        print(f"     {n} {oy} {len(N)}: {say(N)}")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "oynat":
        print(json.dumps(oynat(sys.argv[2], len(sys.argv) > 3)))
        sys.exit()

    def is_(x):
        import os
        s, don = x
        r = subprocess.run([sys.executable, __file__, "oynat", don] + (["tek"] if s == "tek" else []), capture_output=True, text=True, env=os.environ | {"PYTHONPATH": str(C / "eski" if s == "eski" else KOK)}, cwd=C)
        if r.returncode:
            raise RuntimeError(r.stderr[-2000:])
        return x, json.loads(r.stdout)
    R = {"eski": {}, "tek": {}, "yeni": {}}
    with ThreadPoolExecutor(4) as ex:
        for (s, don), r in ex.map(is_, [(s, d) for d in DONEM for s in R]):
            R[s][don] = r
    sys.path.insert(0, str(KOK))
    o = olc(R)
    (C / "uyari_sinav.json").write_text(json.dumps({"olcum": o, "oynatma": R}, ensure_ascii=False))
    ozetle(o)
