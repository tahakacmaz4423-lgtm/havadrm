"""7C.3. Öncü gün örneklemesi ve GEFS kayma vadesi: ayrı, çevrimdışı karşılaştırma. Hiçbir üretim dosyası çağırmaz; 7C.1 ve 7C.2 çıktıları değişmez.

  python -m araclar.ornekleme35 GİRDİ [--arsiv KÜP.npz] [--json]

GİRDİ (kayıtlı işlenmiş girdi) ile yalnız kayma vadesi ölçülür. Örnekleme için ham saatli küp (`arsiv_*.npz`) gerekir; verilmezse "ölçülemedi" yazar. Ağ kullanılmaz.

Eski günlük Z500: 00, 06, 12, 18 UTC ortalaması; 06 ve 18 UTC komşu anlardan ara hesap. 18 UTC, ertesi günün 00 UTC anını kullanır: öncü gün D−1 ise hedef günün.
  eski  T850 ve Z500 dört saat (7C.1 ile aynı)
  z_iki T850 dört saat, Z500 yalnız 00 ve 12 UTC kayıtlı anları: yalnız Z500 örneklemesinin etkisi
  iki   iki alan da yalnız 00 ve 12 UTC kayıtlı anları
İki anlık ortalama tam gün ortalaması değildir. Kayma tablosu haftalıktır; tek günlere uygulanması yalnız duyarlılık denemesidir.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median

import numpy as np

from havadrm.analysis import analiz35 as a, buyuk, dallar35 as m, hareket, senaryo35 as s, systems
from havadrm.sources import arsiv

ALAN = {"balkan": "t850", "oluk": "z500"}                      # 7C.1 gruplarının iki alanı
DORT, IKI = (0, 6, 12, 18), (0, 12)
ORNEKLEME = {"eski": {"balkan": DORT, "oluk": DORT}, "z_iki": {"balkan": DORT, "oluk": IKI}, "iki": {"balkan": IKI, "oluk": IKI}}
MODEL = {"gfs05": "gefs16", "ecmwf_ifs025": "ifs_ens"}
SON_GUN = 15                                                   # 7C.1'in günlük serisi burada biter
Z12_SON = 396                                                  # 26 Aralık 00 UTC kaydında Z500'ün son 12 UTC adımı (7C.2); sonrası doldurulmaz


class Yok(ValueError):
    """Ölçülemedi; mesajı nedenidir."""


_saat = lambda g, h=0: datetime(*date.fromisoformat(g).timetuple()[:3], h, tzinfo=timezone.utc).timestamp() / 3600
_iso = lambda x: datetime.fromtimestamp(x * 3600, timezone.utc).isoformat(timespec="minutes")


# --- kayma: vade model başlangıcından ------------------------------------------------------------------------

def kayma(tur: str, k: str, vade: list[float]) -> float | None:
    """Anların vadelerinde (gün) ayrı ayrı okunan kaymanın ortalaması, °C ya da m. Tablo dışındaki tek an bile sonucu yok eder; uç katsayı uzatılmaz."""
    if tur == "desen":
        x, y, sd = systems.DRIFT_LEAD, systems.DRIFT["gfs05"][k], systems.coefficients()["daily"]["index"][k]["sd"]
    else:
        T = hareket.tablo()
        x, y, sd = T["hafta"], T["isaret"][k]["kayma"], T["isaret"][k]["sd"]
    return None if min(vade) < x[0] or max(vade) > x[-1] else float(np.mean(np.interp(vade, x, y)) * sd)


def ekler(tur: str, R: float, g: list[str], saatler: dict[str, tuple], takvim: bool = False) -> dict[str, list] | None:
    """Koşu başlangıcından ölçülen vadeyle {alan: [iki öncü günün eki]}. takvim: saat yerine 7C.2'deki gibi UTC takvim günü farkı."""
    kos = date.fromisoformat(_iso(R)[:10])
    v = lambda t, h: float((date.fromisoformat(t) - kos).days) if takvim else (_saat(t, h) - R) / 24
    E = {k: [kayma(tur, k, [v(t, h) for h in saatler[k]]) for t in g] for k in ALAN}
    return None if any(x is None for L in E.values() for x in L) else E


def _gruplar(V: dict, E: dict | None = None) -> dict:
    return {u: m.dal(v["balkan"], v["oluk"]) for u, v in (s._kaydir(V, E) if E else V).items()}


def _degisen(p: dict, q: dict) -> list[int]:
    """[grubu değişen, ikisinde de ölçülen]. Yalnız birinde ölçülen üye değişti sayılmaz."""
    ort = [u for u in p if u in q and "eksik" not in (p[u], q[u])]
    return [sum(p[u] != q[u] for u in ort), len(ort)]


def _topla(T: dict, ad: str, x: list[int]) -> None:
    T[ad] = [i + j for i, j in zip(T.get(ad, [0, 0]), x)]


# --- ham küp: örnekleme -----------------------------------------------------------------------------------------

def yukle(yol: Path) -> tuple[dict, str]:
    """`arsiv._build`in sakladığı küp. Yalnız iki alan okunur."""
    with np.load(yol) as z:
        ad = set(z.files)
        model = "ecmwf_ifs025" if "sf" in ad else "gfs05" if "cs" in ad else None
        eksik = {f + e for f in ALAN.values() for e in ("", "_t", "_d", "_r")} | {"parca", "uye"}
        eksik -= ad
        if model is None or eksik:
            raise Yok("dosya ham saatli küp değil, eksik: " + (", ".join(sorted(eksik)) or "model"))
        return {f: (z[f + "_t"], z[f + "_d"], z[f], z[f + "_r"]) for f in ALAN.values()} | {k: z[k] for k in ("parca", "uye")}, model


def _denetle(c: dict) -> None:
    no = [int(x) for x in c["uye"]]
    if len(set(no)) != len(no) or any(c[f][2].shape != (len(no), len(c[f][0]), len(arsiv.all_points())) or len(c[f][3]) != len(c[f][0]) for f in ALAN.values()):
        raise Yok("üye ya da nokta ekseni doğrulanamadı")


def an(c: dict, model: str, f: str, R: float, t: float) -> tuple[int, int]:
    """(satır, adım): R koşusunun t anındaki KAYITLI satırı. Ara değer üretilmez. Küpte adım saklanmaz (`_d` dönem uzunluğudur); geçerlilik − koşu ile bulunur."""
    ix = np.flatnonzero((c[f][0] == t) & (c[f][3] == R))
    if len(ix) != 1:
        raise Yok(f"{f} {_iso(t)} anı bu koşunun kaydında {'yok' if not len(ix) else 'birden çok'}")
    adim, bas = t - R, R % 24
    son = 360 if model == "ecmwf_ifs025" else 840 if bas == 0 else 384
    if bas % (12 if model == "ecmwf_ifs025" else 6) or adim % 6 or not 0 <= adim <= son:
        raise Yok(f"{f} {_iso(t)}: koşu, adım ve geçerlilik zamanı uyuşmuyor")
    return int(ix[0]), int(adim)


def _kosu(c: dict, g: list[str]) -> float:
    R = arsiv._kosu(c["parca"], np.array([_saat(t, h) for t in g for h in DORT]), False)
    if not np.isfinite(R).all() or len(set(R)) != 1:
        raise Yok("öncü günler ve hedef gün aynı koşudan değil")
    return float(R[0])


def sapma(c: dict, model: str, R: float, g: str, k: str, saat: tuple) -> list:
    """Üyelerin sapması, 7C.1 girdisiyle aynı normal, yön ve yuvarlama. saat DORT ise hazır ara değer hesabı, IKI ise yalnız kayıtlı anlar."""
    f, spec = ALAN[k], systems.coefficients()["daily"]["index"][k]
    yer = {(p.lat, p.lon): i for i, p in enumerate(arsiv.all_points())}
    hrs = np.array([_saat(g, h) for h in saat])
    if saat == DORT:
        oku = lambda i: arsiv._state(c, f, i, hrs, np.full(len(hrs), R))
    else:
        satir = [an(c, model, f, R, t)[0] for t in hrs]
        oku = lambda i: c[f][2][:, satir, i].astype(float)
    ort = lambda la, lo: (oku(yer[(float(la), float(lo))]) - (273.15 if f == "t850" else 0)).mean(1)
    ham = sum(w * np.mean([ort(la, lo) for la, lo in P], axis=0) for w, P in spec["terms"]) - spec["clim"][systems._doy(date.fromisoformat(g))]
    return [buyuk.yaz(k, buyuk.ISARET[k][3] * float(x)) for x in ham]


def _hedef(c: dict, model: str, bugun: str, d: str) -> dict:
    g = [a.kaydir(d, -2), a.kaydir(d, -1)]
    r = {"hedef": d, "oncu": g}
    try:
        R = _kosu(c, [*g, d])
        r |= {"kosu": _iso(R), "anlar": {f: [{"gecerli": _iso(_saat(t, h)), "adim": an(c, model, f, R, _saat(t, h))[1]} for t in g for h in IKI] for f in ALAN.values()}}
    except Yok as e:
        return r | {"neden": str(e)}
    X = {(k, q): [sapma(c, model, R, t, k, q) for t in g] for k in ALAN for q in (DORT, IKI)}
    no = [int(x) for x in c["uye"]]
    V = {o: {u: {k: [L[i] for L in X[k, q]] for k, q in S.items()} for i, u in enumerate(no)} for o, S in ORNEKLEME.items()}
    E = {o: {"rapor": None, "saat": None} for o in V}
    if model == "gfs05":                                       # IFS'in kayması ölçülmedi
        E = {o: {"rapor": s._ekler("desen", "NCEP", bugun, g)["kaymasiz"], "saat": ekler("desen", R, g, S)} for o, S in ORNEKLEME.items()}
    Y = {o: {"ham": _gruplar(V[o])} | {v: _gruplar(V[o], e) for v, e in E[o].items() if e} for o in V}
    D = {"ornekleme eski→z_iki": _degisen(Y["eski"]["ham"], Y["z_iki"]["ham"]), "ornekleme eski→iki": _degisen(Y["eski"]["ham"], Y["iki"]["ham"])}
    for o in V:
        for p, q in (("ham", "rapor"), ("ham", "saat"), ("rapor", "saat")):
            if p in Y[o] and q in Y[o]:
                D[f"kayma {p}→{q} ({o})"] = _degisen(Y[o][p], Y[o][q])
    say = lambda L: {k: L.count(k) for k in m.DALLAR}
    return r | {"gruplar": {o: {v: say(list(y.values())) for v, y in z.items()} for o, z in Y.items()}, "uyeler": {o: z["ham"] for o, z in Y.items()}, "degisen": D}


def ornekleme(c: dict, model: str, bugun: str, G: dict | None = None) -> dict:
    """7C.1'in günlük serisinde her hedef gün. G verilirse küpün aynı kayda ait olduğu, eski hesabın kayıtlı değerlerle eşleşmesinden sınanır."""
    out = {"model": MODEL[model], "adim_kaniti": "geçerlilik − koşu başlangıcı; GRIB başlığı bu aşamada okunmadı"}
    try:
        _denetle(c)
        if G is not None:
            out["kayitla_eslesen_gun"] = _esle(c, model, G)
    except Yok as e:
        return out | {"neden": str(e)}
    T, D = {}, {}
    for d in a.gunler(a.kaydir(bugun, 1), a.kaydir(bugun, SON_GUN)):
        D[d] = _hedef(c, model, bugun, d)
        for ad, x in D[d].get("degisen", {}).items():
            _topla(T, ad, x)
    return out | {"gunler": D, "toplam": T}


def _esle(c: dict, model: str, G: dict) -> int:
    B, no, n = ((G.get("buyuk") or {}).get(MODEL[model]) or {}).get("desen") or {}, [int(x) for x in c["uye"]], 0
    for g, r in B.items():
        try:
            R = _kosu(c, [g])
        except Yok:
            continue
        if a.numaralar(r) != no or a.an(r["kosu"]).timestamp() / 3600 != R:
            raise Yok(f"küp bu girdiye ait değil: {g} koşusu ya da üyeleri farklı")
        for k, adim in (("balkan", .1), ("oluk", 1)):          # yazım yuvarlamasının bir adımı
            if any((x is None) != (y is None) or x is not None and abs(x - y) > adim * 1.001 for x, y in zip(sapma(c, model, R, g, k, DORT), r["d"][k], strict=True)):
                raise Yok(f"küp bu girdiye ait değil: {g} {k} değerleri farklı")
        n += 1
    if not n:
        raise Yok("küp ile girdinin ortak günü yok")
    return n


# --- kayıtlı girdi: kayma vadesi ---------------------------------------------------------------------------------

def vade(G: dict) -> dict:
    """7C.1 grupları, üç vade sayımı: rapor günü (7C.1), koşunun takvim günü (7C.2), koşu başlangıcından saat. Örnekleme sabit: kayıtlı günlük değerler.

    `toplam` yalnız üç sayımın da tablo içinde kaldığı günlerdir. Koşu saatine göre tablo dışında kalıp 7C.1'de düzeltilen günler `tablo_disi`nda ayrıdır."""
    out = {}
    for ad in ("gefs16", "gefs35"):
        tur = m.KAYNAK[ad][1]
        S = dict.fromkeys(ALAN, DORT if tur == "desen" else (0,))
        T, dis, F, kos = {}, {"gun": [], "degisen": [0, 0]}, {k: [] for k in ALAN}, set()
        for d in a.gunler(a.kaydir(G["bugun"], 1), a.kaydir(G["bugun"], 35)):
            x = m.gun(G, ad, d)
            if "neden" in x or not (E := {"rapor": s._ekler(tur, "NCEP", G["bugun"], x["oncu"])["kaymasiz"]})["rapor"]:
                continue
            R = a.an(x["kosu"]).timestamp() / 3600
            kos.add(x["kosu"])
            E |= {"takvim": ekler(tur, R, x["oncu"], S, True), "saat": ekler(tur, R, x["oncu"], S)}
            V = s._degerler(G, ad, x["oncu"])
            ham = _gruplar(V)
            if not (E["takvim"] and E["saat"]):
                dis["gun"].append(d)
                dis["degisen"] = [i + j for i, j in zip(dis["degisen"], _degisen(ham, _gruplar(V, E["rapor"])))]
                continue
            Y = {"ham": ham} | {v: _gruplar(V, e) for v, e in E.items()}
            for p, q in (("ham", "rapor"), ("ham", "takvim"), ("ham", "saat"), ("rapor", "saat"), ("takvim", "saat")):
                _topla(T, f"{p}→{q}", _degisen(Y[p], Y[q]))
            for k in ALAN:
                F[k] += [abs(p - q) for p, q in zip(E["rapor"][k], E["saat"][k])]
        out[ad] = {"kosu": sorted(kos), "toplam": T, "tablo_disi": dis, "ek_farki_en_buyuk": {k: round(max(v), 3) if v else None for k, v in F.items()}}
    return out


def pay(G: dict) -> dict:
    """Eski günlük Z500 ile iki anlık ortalamanın farkı cebirle (ertesi 00 UTC − aynı gün 00 UTC)/8'dir. 35 günlük GEFS'in kayıtlı 00 UTC üyelerinden bu farkın büyüklüğü, metre.

    Yalnız büyüklük mertebesidir: 7C.1'in günlük serisi başka koşudur ve grup değişikliği buradan bulunamaz."""
    h = ((G.get("buyuk") or {}).get("gefs16") or {}).get("hareket")
    if not h:
        return {"neden": "00 UTC üye serisi yok"}
    N, R = hareket.tablo()["isaret"]["oluk"]["nrm"], a.an(h["kosu"]).timestamp() / 3600
    ham = lambda g: [None if x is None else x - N[systems._doy(date.fromisoformat(g))] for x in h["gun"][g]["oluk"]]        # doğal yöndeki sapma → yükseklik
    L, gun = [], 0
    for g in sorted(h["gun"]):
        if (e := a.kaydir(g, 1)) in h["gun"] and _saat(g, 12) - R <= Z12_SON:
            gun += 1
            L += [abs(y - x) / 8 for x, y in zip(ham(g), ham(e), strict=True) if x is not None and y is not None]
    return {"kosu": h["kosu"], "gun": gun, "uye_gun": len(L), "ortanca": round(median(L), 1), "yuzde90": round(float(np.quantile(L, .9)), 1), "en_buyuk": round(max(L), 1)} if L else {"neden": "ortak gün yok"}


def analiz(G: dict, kup: Path | None = None) -> dict:
    r = {"sema": 1, "gun": G["bugun"], "kesim": G["kesim"], "vade": vade(G), "z500_payi": pay(G)}
    try:
        r["ornekleme"] = ornekleme(*yukle(kup), G["bugun"], G) if kup else {"neden": "ham saatli küp verilmedi; gerçek etkisi ölçülemedi"}
    except Yok as e:
        r["ornekleme"] = {"neden": str(e)}
    return r


def metin(r: dict) -> str:
    yaz = lambda x: f"{x[0]}/{x[1]}"
    L = [f"7C.3 karşılaştırması · {r['gun']} · kesim {r['kesim']}", "Sayılar grubu değişen üye-gündür; olasılık ya da başarı değildir. 7C.1 ve 7C.2 çıktıları değişmedi.", "", "Örnekleme"]
    o = r["ornekleme"]
    if "neden" in o:
        L.append(f"  Ölçülemedi: {o['neden']}.")
    else:
        L += [f"  {o['model']}; {o['adim_kaniti']}. Kayıtla eşleşen gün: {o['kayitla_eslesen_gun']}."] + [f"  {k}: {yaz(x)}" for k, x in o["toplam"].items()]
        L += [f"  {d}: ölçülemedi, {x['neden']}" for d, x in o["gunler"].items() if "neden" in x]
    p = r["z500_payi"]
    L.append("  Z500 farkının mertebesi: " + (p["neden"] if "neden" in p else f"ortanca {p['ortanca']} m, yüzde 90'ı {p['yuzde90']} m altında, en büyük {p['en_buyuk']} m ({p['uye_gun']} üye-gün, 35 günlük GEFS {p['kosu']}; günlük seriden başka koşu)") + ".")
    for ad, x in r["vade"].items():
        L += ["", f"Kayma vadesi · {s.AD[ad]} · koşu {', '.join(x['kosu']) or 'yok'}"] + [f"  {k}: {yaz(v)}" for k, v in x["toplam"].items()]
        e, t = x["ek_farki_en_buyuk"], x["tablo_disi"]
        if e["balkan"] is not None:
            L.append(f"  Rapor günü ile koşu saati arasında ek farkı en çok {e['balkan']} °C ve {e['oluk']} m.")
        if t["gun"]:
            L.append(f"  Koşu saatine göre tablo dışı, düzeltilmedi: {', '.join(t['gun'])}. 7C.1 burada {yaz(t['degisen'])} üye-günün grubunu değiştirmişti.")
    return "\n".join(L + ["", "Haftalık kayma tek günlere yalnız duyarlılık denemesi olarak uygulandı. IFS'in kayması ölçülmedi. EC46 okunmadı."])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("girdi", type=Path)
    p.add_argument("--arsiv", type=Path, help="aynı raporun ham saatli küpü (arsiv_*.npz)")
    p.add_argument("--json", action="store_true")
    v = p.parse_args()
    r = analiz(json.loads(v.girdi.read_text(encoding="utf-8")), v.arsiv)
    print(json.dumps(r, ensure_ascii=False, allow_nan=False, separators=(",", ":")) if v.json else metin(r))


if __name__ == "__main__":
    main()
