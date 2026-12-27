"""Karar ve senaryo: ortalamaya değil, tek tek üyelere bakar ve bir tarihe oynar.

1. Her üyenin İstanbul kar günleri çıkarılır (olay tanımı `snow` ile aynı: herhangi bir noktada ≥ 1 cm).
2. İlk 15 gün için 3, sonrası için 5 günlük bir pencere seçilir: en çok üyenin kar gösterdiği yer (uzakta takvim de katılır).
3. Kar getiren üyeler ötekilerden ayrılır: soğuk ne kadar, hangi yoldan, kaç cm; öteki üyelerde onun yerine ne oluyor.
4. İki grubun birkaç gün ÖNCEKİ 500 hPa haritası kıyaslanır; aralarındaki belirgin fark, izlenecek öncü işarettir.
Üye, günden güne yalnız kendi koşusunda izlenir (`seri`): bir dönemin bütün günleri aynı koşudan okunamıyorsa o model o dönem için söz almaz.
İddianın yanındaki isabet, aynı yöntemin eski kışlardaki sonucudur (`araclar/iddia_olcum.py`; ECMWF o sınamada yok).
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from ..config import AIFS, AIFS_FROM, ECMWF, GEFS, GEM, MAIN_POINT, POINTS, Point
from ..net import FetchError
from ..sources import arsiv, ensemble
from . import anomali, snow, systems
from .climatology import SNOW_EVENT_CM
from .commentary import GUN_VADESI, _aralik, _tarih, pct

# (son vade, [(üye payı alt sınırı, geçmişte tutan pay)]): pencerede en az bir kar günü oldu mu
ISABET = ((5, ((.6, .84), (.3, .41), (0, .04))), (9, ((.6, .78), (.3, .28), (0, .04))),
          (GUN_VADESI, ((.6, .40), (.3, .25), (0, .08))), (99, ((.6, .37), (.3, .25), (0, .22))))
# dönemde hiç kar yağmayanların payı: (ilk gün, son gün, üye payı < %15 iken, %15–30 iken, modele hiç bakmadan); eski GEFS ve GEM tahminleri, aynı dönemler
YOK = ((1, 5, .95, .64, .77), (6, 9, .92, .71, .79), (10, GUN_VADESI, .82, .72, .73))
GEM_FROM = 4      # gün; GEM daha kısa vadede kar tahminine katkı vermedi (araclar/gem_kar_olcum.py)
AD = {"gfs": "GFS", "ecmwf": "ECMWF", "aifs": "AIFS", "gem": "GEM"}
KOD = {"gfs": GEFS, "ecmwf": ECMWF, "aifs": AIFS, "gem": GEM}
BAS = {"gem": GEM_FROM, "aifs": AIFS_FROM}      # bu modeller şu günden önce söz almaz
# bölge: (noktalar, yüksekken ne denir, alçakken ne denir)
BOLGE = {
    "gronland": ([(65, -40), (70, -40), (65, -60)], "Grönland üzerinde yüksek basınç", "Grönland–İzlanda arasında derin alçak"),
    "atlantik": ([(50, -20), (55, -20), (45, -20)], "Atlantik sırtının kuzeye, İrlanda'nın batısına uzanması", "Atlantik'ten Avrupa'ya sokulan alçaklar"),
    "britanya": ([(55, 0), (50, 0)], "Britanya–Kuzey Denizi üzerinde sırt", "Britanya üzerinde alçak"),
    "iskandinavya": ([(60, 20), (65, 20), (70, 20)], "İskandinavya üzerinde yüksek basınç (blok)", "İskandinavya üzerinde alçak"),
    "batirusya": ([(55, 40), (60, 40), (65, 40)], "Batı Rusya üzerinde yüksek basınç (blok)", "Batı Rusya'da soğuk alçak"),
    "ural": ([(60, 60), (65, 60), (55, 60)], "Ural üzerinde yüksek basınç (blok)", "Ural üzerinde soğuk alçak"),
    "ortaavrupa": ([(50, 20), (45, 0), (50, 0)], "Orta Avrupa üzerinde sırt", "Orta Avrupa üzerinde oluk"),
    "balkan": ([(40, 20), (45, 20)], "Balkanlar üzerinde sırt", "Balkanlar üzerinde oluk"),
    "hazar": ([(45, 60), (40, 60)], "Hazar'ın doğusunda sırt", "Hazar'ın doğusunda oluk"),
}
ONCU = ((8, 5), (4, 2))         # öncü dönemler: pencerenin ilk gününden kaç gün önce
YON = (("kuzeydoğudan, Karadeniz üzerinden", 15, 80), ("kuzeyden, Kırım–Karadeniz hattından", 340, 15), ("kuzeybatıdan, Balkanlar üzerinden", 270, 340))


def isabet(lead: int, pay: float) -> float:
    """Ölçülen üç basamağın ortaları arasında doğrusal: %32'lik pay, %58'lik payla aynı iddia sayılmasın."""
    tab = next(t for son, t in ISABET if lead <= son)
    return round(float(np.interp(pay, (.07, .45, .85), [h for _, h in tab[::-1]])), 3)


class Uyeler(dict):
    """`uyeler` çıktısı; ek: aynı modelin, koşu değişen yeri tek koşudan veren ek günleri."""
    ek: list = []


def uyeler(pts: dict, sst) -> dict[date, dict]:
    """{gün: {sonuc: [üye] 1 kar var, 0 yok, −1 bilinmiyor (`snow.gun_uyeleri`; günlük hesapla aynı), kar: [üye] cm (en karlı nokta), nokta: [nokta, üye] cm, t: [üye] en soğuk 850 hPa, yon, mm, deniz, kosu, no: üye numaraları}}"""
    pp = {k: snow.member_day_stats(v["times"], v["data"], sst, snow.biten_gun(v)) for k, v in pts.items()}
    m, out = pp[MAIN_POINT.key], {}
    kosu, no = ensemble.gun_kosulari(pts[MAIN_POINT.key]), pts[MAIN_POINT.key].get("member_ids")
    for d, r in m.items():
        if (g := snow.gun_uyeleri(pp, d)) is not None:
            N = np.stack([x[d]["snow_cm"] for x in pp.values()])
            out[d] = {"sonuc": g[2], "tam": bool(r["saat"][0] >= snow.TAM_GUN), "kar": N.max(axis=0), "nokta": N, "t": r["t850_min"], "tort": r["t850_mean"], "mm": r["precip_mm"],
                      "yon": r.get("wdir850"), "deniz": np.max([x[d]["sea_hours"] for x in pp.values()], axis=0) if all("sea_hours" in x[d] for x in pp.values()) else None,
                      "kosu": kosu.get(d), "no": no}
    return out


def modeller(M: dict[str, dict], today: date, gunler: list[date]) -> dict[str, dict]:
    """O günlerde sözü olan modeller; takvim (report) ile senaryo aynı listeyi kullanır."""
    a, b = ((g - today).days for g in (gunler[0], gunler[-1]))
    return {k: m for k, m in M.items() if (k == "gfs" or b <= GUN_VADESI) and a >= BAS.get(k, 0)}


def seri(m: dict, gunler: list[date]) -> list[dict] | None:
    """Bu günlerin kayıtları, hepsi aynı üyelerden; yoksa None. Model her günü vermeli (iki günle üç günlük oy kullanılmaz) ve günler aynı, bilinen koşudan gelmeli."""
    for x in (m, *getattr(m, "ek", ())):
        L = [x.get(d) for d in gunler]
        if all(r is not None for r in L) and (len(L) == 1 or len(K := {r.get("kosu", ensemble.TEK) for r in L}) == 1 and None not in K):
            return L
    return None


def sonuc(L: list[dict]) -> np.ndarray:
    """[üye]: bu günlerin en az birinde kar gösterdi mi; 1 evet, 0 hayır, −1 bilinmiyor."""
    return snow.donem_uyeleri([r["sonuc"] if "sonuc" in r else (r["kar"] >= SNOW_EVENT_CM).astype(int) for r in L])


def _oran(s: np.ndarray, L: list[dict]) -> float | None:
    """Sonucu bilinen üyelerde kar gösterenlerin payı. Bir günün saati eksikse yalnız gösterenler bilinir, pay söylenmez; bilinenler asgari kapsamın altındaysa da."""
    b = s >= 0
    return float((s[b] == 1).mean()) if all(r.get("tam", True) for r in L) and b.mean() >= snow.KAPSAM else None


def pay(M: dict[str, dict], gunler: list[date]) -> dict[str, float]:
    """Modele göre, bu günlerin en az birinde kar gösteren üye payı; payı söylenemeyen model listede yoktur."""
    return {k: p for k, m in M.items() if (L := seri(m, gunler)) is not None and (p := _oran(sonuc(L), L)) is not None}


def ortak(p: dict[str, float]) -> float:
    w = snow.agirlik(p, ("ecmwf", "aifs"))
    return sum(w[k] * v for k, v in p.items())


def _lg(p: float) -> float:
    p = min(max(p, .02), .98)
    return math.log(p / (1 - p))


def sec(M: dict, today: date, base, lo: int, hi: int, n: int, w: float, haftalik=lambda d: 1.0) -> dict | None:
    """[lo, hi] vadede n günlük en iyi pencere. base: gün → normal kar günü olasılığı."""
    best = None
    if hi <= GUN_VADESI and M.get("ecmwf"):                      # Avrupa modelinin görmediği güne taşan pencere, onu oylamadan düşürürdü
        son = max((k for k in range(lo, hi + 1) if pay({"ecmwf": M["ecmwf"]}, [today + timedelta(q) for q in range(lo, k + 1)])), default=hi)
        hi = son if son - lo + 1 >= n else hi
    for i in range(lo, hi - n + 2):
        g = [today + timedelta(i + k) for k in range(n)]
        p = pay(modeller(M, today, g), g)
        if not p or not (set(p) & {"gfs", "ecmwf"}):
            continue
        # kar günleri kümelenir: n günlük pencerenin normali bağımsız günlerden küçüktür (ERA5: 3 günde ≈ 1.9, 5 günde ≈ 2.6 bağımsız gün)
        b = 1 - (1 - float(np.mean([base(d) for d in g]))) ** {3: 1.9, 5: 2.6}.get(n, n)
        s = w * _lg(ortak(p)) + (1 - w) * _lg(b) + .5 * math.log(haftalik(g[n // 2]))
        if best is None or s > best[0]:
            best = (s, g, p, b)
    if not best:
        return None
    _, g, p, b = best
    return {"g": g, "p": p, "pay": ortak(p), "base": b, "lead": (g[0] - today).days}


def _alan(kod: str, gun: int) -> dict[str, dict[date, np.ndarray]]:
    """{bölge: {gün: [üye] 500 hPa yüksekliğinin normalden farkı, m}}; yalnız sınırsız arşivden."""
    xy = sorted({q for p, *_ in BOLGE.values() for q in p})
    istek = (kod, [Point(f"s{a}_{b}", "", float(a), float(b)) for a, b in xy], gun, ["geopotential_height_500hPa"], True, "UTC")
    ij = lambda q: (int(np.argmin(abs(anomali.LATS - q[0]))), int(np.argmin(abs((anomali.LONS - q[1] + 180) % 360 - 180))))

    def oku(pts):
        gunluk = {q: systems._daily_mean(pts[f"s{q[0]}_{q[1]}"], "geopotential_height_500hPa") for q in xy}
        days = sorted(set.intersection(*(set(v) for v in gunluk.values())))
        nrm, ilk = anomali.normal("z500", days), pts[f"s{xy[0][0]}_{xy[0][1]}"]
        return {k: {d: np.mean([gunluk[q][d] - nrm[i][ij(q)] for q in p], axis=0) for i, d in enumerate(days)} for k, (p, *_) in BOLGE.items()} | {
            "_kosu": ensemble.gun_kosulari(ilk), "_no": ilk.get("member_ids")}
    return oku(arsiv.load(*istek)) | {"_ek": [oku(x) for x in arsiv.kollar(*istek)]}


def _ayni_uye(A: dict, r: str, gunler: list[date], L: list[dict] | None) -> np.ndarray | None:
    """[üye]: bölgenin bu günlerdeki ortalaması, L'nin üyeleriyle aynı koşudan ve aynı sırada; öyle okunamıyorsa None."""
    x0 = (L or [{}])[0]
    for x in (A, *A.get("_ek", ())):
        if not gunler or any(d not in x[r] for d in gunler):
            continue
        if (K := x.get("_kosu")) and "kosu" in x0 and ({K.get(d) for d in gunler} != {x0["kosu"]} or x0["kosu"] is None):
            continue
        v = np.mean([x[r][d] for d in gunler], axis=0)
        if x.get("_no") and x0.get("no"):                          # iki okumada elenen üyeler farklı olabilir: sıra değil numara eşlenir
            yer = {u: i for i, u in enumerate(x["_no"])}
            v = np.array([v[yer[u]] if u in yer else np.nan for u in x0["no"]])
        return v
    return None


def oncu(A: dict[str, dict], K: dict[str, np.ndarray], g0: date, today: date, S: dict[str, list] = {}) -> list[dict]:
    """Kar getiren üyeleri ötekilerden ayıran öncü bölgeler. A: {model: alanlar}, K: {model: [üye] `sonuc`}, S: {model: pencerenin kayıtları (`seri`)}. Sonucu bilinmeyen üye iki gruba da girmez."""
    out = []
    for r, (_, art, eks) in BOLGE.items():
        for a, b in ONCU:
            g = [g0 - timedelta(k) for k in range(a, b - 1, -1) if g0 - timedelta(k) >= today + timedelta(1)]
            if len(g) < 2:
                continue
            x, y, ham = [], [], []
            for m, k in K.items():
                if m in A and (v := _ayni_uye(A[m], r, g, S.get(m))) is not None:
                    ok = np.isfinite(v) & (k.astype(int) >= 0)
                    if not ok.any():
                        continue
                    x.append(v[ok] - v[ok].mean()), y.append(k[ok] == 1), ham.append(v[ok])
            if not x:
                continue
            x, y, ham = map(np.concatenate, (x, y, ham))
            n1, n0 = int(y.sum()), int((~y).sum())
            if n1 < 4 or n0 < 4:
                continue
            s = math.sqrt(x[y].var(ddof=1) / n1 + x[~y].var(ddof=1) / n0) or 1
            t = float((x[y].mean() - x[~y].mean()) / s)
            esik = float((ham[y].mean() + ham[~y].mean()) / 2)
            var = ham >= esik if t > 0 else ham <= esik
            out.append({"bolge": r, "t": round(t, 1), "ad": art if t > 0 else eks, "start": g[0].isoformat(), "end": g[-1].isoformat(), "ust": t > 0, "esik": int(round(esik / 10) * 10),
                        "kar": float(var[y].mean()), "diger": float(var[~y].mean()), "simdi": float(var.mean())})
    out.sort(key=lambda r: -abs(r["t"]))
    sec_, bolge = [], set()
    for r in out:                                             # 18 deneme yapıldığı için eşik yüksek tutulur
        if abs(r["t"]) >= 2.6 and r["bolge"] not in bolge:
            sec_.append(r), bolge.add(r["bolge"])
    return sec_[:2]


def harita(A: dict[str, dict], K: dict[str, np.ndarray], g: list[date], S: dict[str, list] = {}) -> list[dict]:
    """Kar gelen üyelerde o günlerin haritası: ötekilerden en çok ayrılan bölgeler ve normalden farkları (m)."""
    out = []
    for r, (_, art, eks) in BOLGE.items():
        x, y = [], []
        for m, k in K.items():
            if m in A and (v := next((v for a in (A[m], *A[m].get("_ek", ())) if (v := _ayni_uye(a, r, [d for d in g if d in a[r]], S.get(m))) is not None), None)) is not None:
                b = k.astype(int) >= 0
                x.append(v[b]), y.append(k[b] == 1)
        if x:
            x, y = np.concatenate(x), np.concatenate(y)
            if y.sum() >= 4 and (~y).sum() >= 4:
                a, b = float(np.nanmean(x[y])), float(np.nanmean(x[~y]))
                out.append({"bolge": r, "m": int(round(a / 10) * 10), "fark": a - b, "ad": art if a > 0 else eks})
    return sorted((x for x in out if abs(x["m"]) >= 40 and x["m"] * x["fark"] > 0), key=lambda x: -abs(x["fark"]))[:3]


def _yol(yon: np.ndarray) -> list[tuple[str, float]]:
    c = [(ad, float((((yon - a) % 360) < ((b - a) % 360)).mean())) for ad, a, b in YON]
    return sorted(c, key=lambda x: -x[1])


def tarif(M: dict, A: dict, w: dict, today: date) -> dict:
    """Seçilen pencerenin senaryosu: kar getiren üyeler ve ötekiler."""
    g = w["g"]
    S = {k: L for k, m in modeller(M, today, g).items() if (L := seri(m, g)) is not None}          # payı söylenemeyen modelin gösteren ve bilinmeyen üyeleri de sayılır
    K = {k: sonuc(L) for k, L in S.items()}
    H = {k: s == 1 for k, s in K.items()}
    n1, n = sum(int(v.sum()) for v in H.values()), sum(len(v) for v in H.values())
    n0 = sum(int((s == 0).sum()) for s in K.values())
    cat = lambda f: np.concatenate([f(k) for k in S])
    kar, yok = cat(lambda k: H[k]), cat(lambda k: K[k] == 0)
    r = {"start": g[0].isoformat(), "end": g[-1].isoformat(), "ad": _aralik(g[0].isoformat(), g[-1].isoformat()), "lead": w["lead"], "pay": round(w["pay"], 3), "base": round(w["base"], 3),
         "isabet": isabet(w["lead"], w["pay"]), "uye": [n1, n], "m": {k: [int(H[k].sum()), len(H[k])] for k in H},
         "sayim": [n1, n0, n - n1 - n0], "bilinmiyor": {k: b for k, s in K.items() if (b := int((s < 0).sum()))}}       # sayim: gösteren, göstermeyen, bilinmeyen
    toplam = cat(lambda k: np.sum([x["nokta"] for x in S[k]], axis=0).max(axis=0))        # önce aynı noktanın günleri toplanır, sonra en karlı nokta seçilir
    soguk = cat(lambda k: np.fmin.reduce([x["t"] for x in S[k]]))
    ort = cat(lambda k: np.mean([x["tort"] for x in S[k]], axis=0))
    mm = cat(lambda k: np.sum([x["mm"] for x in S[k]], axis=0))
    if n1:
        s = [ortak({k: _oran(sonuc([S[k][i]]), [S[k][i]]) for k in w["p"]}) for i in range(len(g))]
        r["peak"] = g[int(np.argmax(s))].isoformat()
        r["cm"] = [round(float(x), 1) for x in np.percentile(toplam[kar], [25, 50, 75, 100])]
        r["t"] = [round(float(x), 1) for x in np.percentile(soguk[kar], [0, 50, 100])]
        yon, den = [], []
        for k in S:
            if S[k][0]["yon"] is None:
                continue
            i = np.argmax([np.where(x["sonuc"] == 1, x["kar"], -1) if "sonuc" in x else x["kar"] for x in S[k]], axis=0)        # üyenin geçerli günleri içinde en karlısı
            u = np.arange(len(i))
            yon.append(np.array([x["yon"] for x in S[k]])[i, u][H[k]])
            if S[k][0]["deniz"] is not None:
                den.append(np.array([x["deniz"] for x in S[k]])[i, u][H[k]] >= 6)
        yon = np.concatenate(yon) if yon else np.array([])
        if len(yon):
            r["yol"] = [[a, round(b, 2)] for a, b in _yol(yon)[:2]]
            r["deniz"] = round(float(np.concatenate(den).mean()), 2) if den else None
    if n0:
        r["diger"] = {"t": round(float(np.median(ort[yok])), 1), "yagmur": round(float((mm[yok] >= 3).mean()), 2)}
    r["oncu"] = oncu(A, K, g[0], today, S)
    r["harita"] = harita(A, K, [d for d in (g if len(g) <= 5 else [date.fromisoformat(r["peak"]) + timedelta(i) for i in (-1, 0, 1)] if n1 else g)], S)
    return r


def _kac(x: list[int]) -> str:
    return f"{x[1]} üyenin {x[0]} tanesi"


def eksik_uye(r: dict) -> str:
    """Sonucu bilinmeyen üye varsa üç sayı birlikte söylenir; yoksa boş."""
    _, yok, b = r.get("sayim") or (0, 0, 0)
    return f"; {yok} tanesi yağdırmıyor, verisi eksik {b} üye için sonuç bilinmiyor" if b else ""


def _yalniz(r: dict) -> str:
    """Kısa özet: beklenen kar nasıl bir kar."""
    if r["uye"][0] < 4:
        return ""
    y = r.get("yol") or [["", 0]]
    return f"Beklediğim: {y[0][0] + ' soğuk, ' if y[0][1] > .5 else ''}1500 metre {r['t'][1]:.0f}°C, {r['cm'][1]:.0f} cm civarı.".replace("-", "−")


def metin(r: dict, uzak: bool) -> list[dict]:
    """Senaryonun başlıklı, kısa cümleleri. uzak: gün ve santimetre verilmez."""
    out = []
    n1, n = r["uye"]
    mod = " (" + ", ".join(f"{AD[k]} {a}/{b}" for k, (a, b) in r["m"].items()) + ")" if len(r["m"]) > 1 else ""
    out.append({"b": "Kaç üye görüyor", "t": f"{_kac(r['uye'])} bu {(date.fromisoformat(r['end']) - date.fromisoformat(r['start'])).days + 1} günde kar yağdırıyor{mod}{eksik_uye(r)}" + (f"; modellerin ağırlığıyla {pct(r['pay'])}." if n1 and len(r["m"]) > 1 else ".") + (f" En çok işaret edilen gün {_tarih(r['peak'])}." if n1 and not uzak else "")})
    if n1:
        t = f"Kar gelen üyelerde 1500 metre {r['t'][1]:.0f}°C'ye iniyor (en sert üye {r['t'][0]:.0f}°C)."
        if r.get("yol") and r["yol"][0][1] > 0:
            a, b = r["yol"][0]
            t += f" Soğuk çoğunlukla {a} geliyor (%{100 * b:.0f})." if b > .5 else f" Soğuğun yolu üyelerde ayrı ayrı; en sık {a} (%{100 * b:.0f})."
        if r.get("deniz") is not None:
            t += " Karadeniz nemi kar bandı kurabilecek durumda." if r["deniz"] >= .5 else " Deniz etkisi zayıf; kar cephe ya da alçakla gelir."
        out.append({"b": "Nasıl gelir", "t": t})
        if r.get("harita"):
            out.append({"b": "O günlerin haritası", "t": "; ".join(f"{x['ad']}, normalden {'+' if x['m'] > 0 else '−'}{abs(x['m'])} m" for x in r["harita"]) + ". Kar gelen üyelerin ortak yanı bu; haritalar buna benzemeye başlarsa iddia güçlenir."})
        a, o, b, enc = r["cm"]
        if not uzak:                                           # 15. günden sonra miktar söylenmez
            out.append({"b": "Ne kadar", "t": f"Kar gelen üyelerin ortası {o:.0f} cm, çoğu {a:.0f}–{b:.0f} cm arasında; en uç üye {enc:.0f} cm." if n1 >= 4 else f"Kar gelen üyelerde en çok {enc:.0f} cm. Bu kadar az üyeyle miktar konuşulmaz."})
    for x in r["oncu"]:
        esik = f"normalin {abs(x['esik'])} m {'üstü' if x['esik'] >= 0 else 'altı'}"
        out.append({"b": "Öncü işaret: " + _aralik(x["start"], x["end"]), "t": f"{x['ad']}. Üst hava haritasında (500 hPa) eşik {esik}. Kar gelen üyelerin {pct(x['kar'])} kadarında var, ötekilerin {pct(x['diger'])} kadarında. "
                    f"Bu tarihlerde {'yükseklik bu değerin üstündeyse' if x['ust'] else 'yükseklik bu değerin altındaysa'} iddia güçlenir, değilse zayıflar."})
    if n1 >= 4 and not r["oncu"]:
        out.append({"b": "Öncü işaret", "t": "Kar gelen üyelerin önceki günleri ötekilerden belirgin ayrılmıyor. Yani önceden bakılacak tek bir işaret yok; bu, senaryonun en zayıf yanı."})
    if r.get("diger"):
        d = r["diger"]
        out.append({"b": "Tutmazsa ne olur", "t": f"Öteki {r['sayim'][1] if r.get('sayim') else n - n1} üyede 1500 metre ortalama {d['t']:.0f}°C; {pct(d['yagmur'])} kadarında kar yerine yağmur var" + (", kalanı kuru." if d["yagmur"] < .95 else ".")})
    return [{**x, "t": x["t"].replace("-", "−") if "°C" in x["t"] else x["t"]} for x in out]


def kademe(M: dict, today: date, base) -> list[dict]:
    """1–5, 6–9 ve 10–15. günler için kısa hüküm ve o hükmün geçmişteki isabeti (on üzerinden)."""
    out = []
    for (lo, hi, az, orta, tk), ilk in zip(YOK, (1, 6, 10)):
        w = sec(M, today, base, ilk, hi, 3, 1.0)
        if not w:
            continue
        p, h = w["pay"], isabet(w["lead"], w["pay"])
        # "yok" hükmü 1. günden o güne kadar olan bütün dönem için sınandı; önceki günlerde kar varsa kullanılmaz
        s = ("Kar var", h) if h >= .75 else ("Büyük ihtimal", h) if h >= .45 else ("Olası", h) if p >= .3 else ("Zayıf", orta) if p >= .15 else ("Kar yok", az)
        out.append({"lo": ilk, "hi": hi, "ad": _aralik((today + timedelta(ilk)).isoformat(), (today + timedelta(hi)).isoformat()), "s": s[0], "on": min(9, round(10 * s[1])), "tk": round(10 * tk), "var": p >= .3, "pay": round(p, 3)})
    return out


def karar(y: dict | None, u: dict | None, kd: list[dict]) -> dict:
    """Başlık: net bir cümle."""
    if y and y["isabet"] >= .25:
        h = y["isabet"]
        bas = f"Kar geliyor: {y['ad']}" if h >= .75 else f"Kar bekliyorum: {y['ad']}" if h >= .45 else f"Kar ihtimali ciddi: {y['ad']}"
        alt = f"Bu vadede, bu kadar üye buluşunca eski kışlarda 10 iddianın {round(10 * h)} tanesi tuttu."
        return {"baslik": bas, "alt": alt, "hedef": "yakin"}
    yok = [k for k in kd if k["hi"] <= 9 and not k["var"]]
    alt = f"{_tarih((date.fromisoformat(y['start']) + timedelta(yok[-1]['hi'] - y['lead'])).isoformat())} gününe kadar kar beklemiyorum. " if yok and y else ""
    bas = alt.strip(" .") or "Yakın günler için model verisi yok"
    if u:                                                      # bu mesafede üye sayısı takvimden iyi bilmiyor: tarih izlenir, hedef diye sunulmaz
        bas = bas if yok and y else f"İzlediğim dönem: {u['ad']}"
        alt += (f"15. günden sonra en çok üyenin kar gösterdiği dönem {u['ad']}: {pct(u['pay'])}, normali {pct(u['base'])}. "
                "Bu mesafede üye sayısı geçmişte takvimden daha iyi bilemedi; kar sözü değil, izlenecek tarih.")
    alt = alt.strip()
    return {"baslik": bas, "alt": alt, "hedef": "uzak" if u else "yok"}


def baska(gun: list[dict], y: dict) -> str:
    """Seçilen pencere dışında, ilk 9 günde üyelerin çoğunun kar gösterdiği günler: başlık en güçlü dönemi seçer, bunlar gözden kaçmasın."""
    g = [_tarih(x["date"]) for x in gun if 1 <= x["lead"] <= 9 and x["p5"] >= .6 and not y["start"] <= x["date"] <= y["end"]]
    return f"Ayrıca kar beklediğim günler: {', '.join(g)}." if g else ""


def build(today: date, sst, base, haftalik=lambda d: 1.0) -> dict:
    """sst: gün → °C; base: gün → normal kar günü olasılığı; haftalik: gün → EC46 olasılık çarpanı."""
    M, A = {}, {}
    for k, (kod, _, n) in KOD.items():
        try:
            m = Uyeler(uyeler(ensemble.load(kod, points=POINTS, forecast_days=n), sst))
            m.ek = [uyeler(x, sst) for x in ensemble.kollar(kod, points=POINTS, forecast_days=n)]
        except (FetchError, KeyError, ValueError):
            continue
        if m:
            M[k] = m
        if kod in arsiv.MODELS:
            try:
                A[k] = _alan(kod, n)
            except (FetchError, KeyError, ValueError, OSError):
                pass
    if not M:
        raise FetchError("senaryo: üye verisi yok")
    y = sec(M, today, base, 1, GUN_VADESI, 3, 1.0)
    u = sec({k: v for k, v in M.items() if k == "gfs"}, today, base, GUN_VADESI + 1, 33, 5, .6, haftalik)
    out = {}
    for ad, w in (("yakin", y), ("uzak", u)):
        if w:
            r = tarif(M, A, w, today)
            if ad == "uzak":
                r["ec"] = round(float(np.mean([haftalik(d) for d in w["g"]])), 2)
            out[ad] = {**r, "satir": metin(r, ad == "uzak")}
    gun = []
    for i in range(34):
        d = today + timedelta(i)
        p = pay(modeller(M, today, [d]), [d])
        if p:
            gun.append({"date": d.isoformat(), "lead": i, "m": sorted(p), "p5": round(ortak(p), 3), "n5": round(float(base(d)), 3)})
    # takip edilen haftaların kendi senaryosu (GEFS üyeleri, Pazartesi–Pazar)
    hafta, ge = {}, {k: v for k, v in M.items() if k == "gfs"}
    p0 = today + timedelta(GUN_VADESI + 1)
    p0 -= timedelta(p0.weekday())
    for i in range(4):
        g = [p0 + timedelta(7 * i + k) for k in range(7)]
        gv = [d for d in g if ge and d in ge["gfs"]]
        if len(gv) >= 5:
            p = pay(ge, gv)
            if not p:                                         # hafta tek koşudan okunamıyor ya da üyelerin çoğunun sonucu bilinmiyor
                hafta[g[0].isoformat()] = [{"b": "Kaç üye görüyor", "t": "Bu haftanın günleri aynı koşunun yeterli sayıda üyesinden okunamadı; haftalık üye payı söylenmiyor."}]
                continue
            r = tarif(ge, A, {"g": gv, "p": p, "pay": ortak(p), "base": 0.0, "lead": (gv[0] - today).days}, today)
            hafta[g[0].isoformat()] = [x for x in metin(r, True) if x["b"] != "Tutmazsa ne olur" and not x["b"].startswith("Öncü")]
    kd = kademe(M, today, base)
    if "yakin" in out:                                        # uzak dönem için miktar ve yol söylenmez
        out["yakin"]["ozet"] = _yalniz(out["yakin"])
    k = karar(out.get("yakin"), out.get("uzak"), kd)
    if k["hedef"] == "yakin" and "yakin" in out:
        k["ayrica"] = baska(gun, out["yakin"])
        k["alt"] = f"{k['ayrica']} {k['alt']}".strip()
        en = max((g["p5"] for g in gun if out["yakin"]["start"] <= g["date"] <= out["yakin"]["end"]), default=1)
        if en < .5:                                           # üç günlük söz tutabilir ama günlük ikon kar göstermez: neden olduğu söylenir
            k["alt"] += f" Üç günün hangisinde yağacağı belli değil: tek bir günde kar gösteren üye en çok {pct(en)}."
    return {**k, **out, "kademe": kd, "hafta": hafta, "gunler": gun}
