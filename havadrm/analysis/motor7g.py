"""7G: 35 günlük deneysel analiz motoru. Kapalı; ağ, saat, bildirim yok. Sistemi 7F bulur ve izler, 7G gerçek rüzgârla yolunu, ayrışmasını ve değişimini ölçer.

  analiz(A7F, G, K7G, H7G) → (rapor, yarına taşınacak 7G hafızası)
  belge(rapor)             → uygulamadaki 35 günlük deneme raporuyla aynı biçim: kısa özet ve açılıp kapanan bölümler

Her sayı kayıttan, her başarı ifadesi `sinama7g.json`dandır (geçmiş tahmin sınaması, `araclar/sinama7g.py`). Sınanmamış vade için olasılık yazılmaz. AO, NAO, MJO, ENSO, QBO ve
polar vorteks yalnız bağlamdır, hiçbir payı değiştirmez. Kaydın kapsamadığı gün boş bırakılır.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import alan7g as al, analiz35 as a, fizik7g as f, senaryo7g as sn

SEMA = "motor7g/1"
HAFIZA = "hafiza7g/1"
GECMIS = 40                                                               # gün: sistem başına saklanan geçmiş
BANT = ((1, 7), (8, 14), (15, 21), (22, 28), (29, 35))
KARA = {"karadeniz": "Karadeniz yolu", "balkan": "Balkan yolu", "karma": "karma yol", "italya": "İtalya'ya iniş", "dogu": "doğuya kayış"}
KUSAK = {"atlantik": "Atlantik", "avrupa": "Avrupa", "ural": "Ural"}
OLCU7 = {"jet_turkiye": "jet_tr"}


@lru_cache(1)
def sinama() -> dict:
    return json.loads((Path(__file__).parent / "sinama7g.json").read_text(encoding="utf-8"))


_tr = lambda x, n=0: (f"{x:.{n}f}").replace("-", "−").replace(".", ",")
_art = lambda x, n=0: ("+" if x > 0 else "") + _tr(x, n)
_yuzde = lambda x: ("−" if round(100 * x) < 0 else "") + f"%{abs(round(100 * x))}"
BECERI = "Beceri günden güne azalır; 15. günden sonrası çok küçük ve iki arşivde birden doğrulanmadı. O günleri olasılık yazmadan izliyorum."
_boy = lambda x: f"{abs(round(x))}° {'doğu' if x >= 0 else 'batı'}"
_kes = lambda S: ", ".join(f"{al.KISA[ad]} {k}/{n}" for ad, (k, n) in S.items())
_kucuk = lambda s: s[0].lower() + s[1:]


def _bant(v: int) -> tuple[int, int] | None:
    return next((b for b in BANT if b[0] <= v <= b[1]), None)


def guvenilir(hedef: str, b: tuple[int, int]) -> bool:
    """Üye payı ile iki bölgesel göstergenin iklimden iyi olduğu iki ayrı arşivde (yeniden tahmin ve yayımlanmış tahmin) gösterildi mi: becerinin %5 alt sınırı ikisinde de sıfırın üstünde."""
    S = sinama()["olasilik"]
    return all(S[f"{t}/{hedef}/{b[0]}-{b[1]}"]["takvime"]["ikisi"][1] > 0 for t in ("ecr", "ec"))


def olasilik_soz(p: float) -> str:
    """Tek puanlık kesinlik gösterilmez: en yakın beş puan, uçlarda sınır."""
    return "%5'ten az" if p < .05 else "%95'ten çok" if p > .95 else f"yaklaşık %{int(p * 20 + .5) * 5}"


def gecmis_karsilik(hedef: str, b: tuple[int, int], p: float) -> list | None:
    """[söylenen yüzde, hafta, gerçekleşen, %5, %95]: geçmişte bu kadar olasılık verilen haftalarda ne olduğu (`sinama7g.guvenirlik`)."""
    c = 0 if p < .05 else 100 if p > .95 else int(p * 20 + .5) * 5
    return next((r for r in sinama()["guvenirlik"].get(f"{hedef}/{b[0]}-{b[1]}", []) if r[0] == c), None)


def karsilik_araligi(c: int) -> str:
    """`gecmis_karsilik` satırının topladığı haftalara söylenmiş olasılık: "%30–50"."""
    return "%5'ten az" if c == 0 else "%95'ten çok" if c == 100 else f"%{max(5, c - 10)}–{min(95, c + 10)}"


# --- haftalık görünüm -----------------------------------------------------------------------------------------

def gem_pay(M: dict | None, ilk: str, son: str) -> dict | None:
    """{"duzen": [üye, n], "soguk": [üye, n]}: GEM üyelerinin dönemdeki payı. Destekleyici sayıdır; rüzgârı olmadığı için yolu yoktur, paylara ve olasılığa girmez."""
    w = [i for i, g in enumerate(M["gun"]) if ilk <= g <= son] if M else []
    if len(w) < 3 or M["gun"][w[0]] != ilk:
        return None
    I, s = f.gosterge(M)
    ok = np.isfinite(M["ist"][:, w]).all(1) & np.isfinite(I["oluk"][:, w]).all(1)
    return {"duzen": [int(s[ok][:, w].any(1).sum()), int(ok.sum())], "soguk": [int((M["ist"][ok][:, w] <= -f.SD).any(1).sum()), int(ok.sum())]} if ok.sum() >= M["uye"] / 2 else None


_gem = lambda p: f"Destekleyici, paylara girmez: GEM düzen {p['duzen'][0]}/{p['duzen'][1]}, soğuk {p['soguk'][0]}/{p['soguk'][1]} üye (rüzgârı açık olmadığı için yolu ölçülemez)"


def haftalar(K: dict, gem: dict | None = None) -> list[dict]:
    """[{gun: [ilk, son], bant, "duzen"/"soguk": {ürün: [üye, n]}, "olculen": {ürün: gün}, "olasilik": {hedef: p | None}}]; bugünün ertesi günü 1. gündür."""
    bugun, out = K["bilgi"]["gun"], []
    for b in BANT:
        G = [a.kaydir(bugun, i) for i in range(b[0], b[1] + 1)]
        x: dict = {}
        h = {"gun": [G[0], G[-1]], "bant": list(b), "duzen": {}, "soguk": {}, "olculen": {}, "olasilik": {}}
        for ad, u in K["bilgi"]["urun"].items():
            w = [u["gun"].index(g) for g in G if g in u["gun"]]
            if not w:
                continue
            I, s = f.gosterge({k: K[f"{ad}.{k}"] for k in f.GOS_SD})
            ist = K[f"{ad}.ist"]
            ok = np.isfinite(ist[:, w]).all(1) & np.isfinite(I["oluk"][:, w]).all(1)
            h["olculen"][ad] = len(w)
            if len(w) >= 5 and ok.sum() >= len(ok) / 2:                    # haftanın iki günden çoğu eksikse pay yazılmaz
                h["duzen"][ad] = [int(s[ok][:, w].any(1).sum()), int(ok.sum())]
                x[ad] = [float(np.nanmean(I[k][:, w])) for k in ("balkan", "oluk")]
                h["soguk"][ad] = [int((ist[ok][:, w] <= -f.SD).any(1).sum()), int(ok.sum())]
        for hd in ("duzen", "soguk"):
            h["olasilik"][hd] = _olasilik(K, hd, b, h[hd], x, G[3]) if h[hd] and guvenilir(hd, b) and all(h["olculen"][ad] == 7 for ad in h[hd]) else None
        h["gem"] = gem_pay(gem, *h["gun"])
        out.append(h)
    return out


def _olasilik(K: dict, hedef: str, b: tuple, S: dict, X: dict, orta: str) -> float:
    k = sinama()["kalibre"][f"{hedef}/{b[0]}-{b[1]}"]
    d = a.g(orta)
    y = d.year if d.month >= 7 else d.year - 1
    t = (d - a.g(f"{y + 1}-01-15")).days / 45
    P = {}
    for ad, (m, n) in S.items():
        x = (np.array([t, t * t, *X[ad], np.log((m + .5) / (n - m + .5))]) - k["m"]) / k["s"]
        P[ad] = float(1 / (1 + np.exp(-(k["b"][0] + x @ np.array(k["b"][1:])))))
    return round(sn.denk(K, P), 2)


# --- sistem ---------------------------------------------------------------------------------------------------

def sistem(K: dict, s: dict) -> dict:
    """7F'nin bulduğu sistemin (ilk, son, id, vade) 7G ölçüleri. Üye yolları 17. güne kadar yazılır."""
    bugun = K["bilgi"]["gun"]
    en_erken = min(u["gun"][0] for u in K["bilgi"]["urun"].values())
    b = max(a.kaydir(s["ilk"], -1), en_erken)
    son = min(s["son"], a.kaydir(bugun, sn.UFUK), a.kaydir(b, 9))          # ilk on gün: daha uzun dönemde yeni bir giriş aynı yola yazılmasın
    out = {"id": s.get("id"), "ilk": s["ilk"], "son": s["son"], "vade": s["vade"], "pencere": [b, son], "yol": None}
    if s["vade"][0] > sn.UFUK or a.g(son) <= a.g(b):
        return out | {"neden": f"{sn.UFUK}. günden sonra başlıyor; üye yolu yazılmadı"}
    R = sn.gruplar(K, b, son)
    if all("neden" in r for r in R.values()):
        return out | {"neden": "hiçbir koşu dönemi yeterince kapsamıyor"}
    D = {}
    for ad, r in R.items():
        if "neden" not in r:
            _, x = f.gosterge({k: K[f"{ad}.{k}"] for k in f.GOS_SD})
            D[ad] = [int(x[:, r["w"]].any(1).sum()), r["n"]]
    out |= {"duzen": D, "turkiye": sn.turkiye(K, b, son), "yol": sn.senaryolar(K, R), "kapsam": {ad: r.get("neden") or r["gun"] for ad, r in R.items()},
            "kanit": _kanit(R), "blokaj": sn.blokajlar(K, b, son), "jet": sn.jetler(K, b, son), "modeller": sn.modeller(K, b, son), "eksen": _eksen(K, b)}
    ulasan, kalan = sn.ULASAN, tuple(t for t in sn.AD if t not in sn.ULASAN)
    out["ayrisma"] = {"ulasma": sn.karsilastir(K, R, ulasan, kalan), "yol": sn.karsilastir(K, R, ("karadeniz",), ("balkan",))}
    out["varis"] = _varis(K, R)
    out["uyeler"] = {ad: r.get("tur") or {"neden": r["neden"]} for ad, r in R.items()}
    return out


def _kanit(R: dict) -> dict:
    """{ürün: {varan, uyusan, biri, celisen}}: varan üyelerde kanıt sayıları."""
    out = {}
    for ad, r in R.items():
        E = [u["kanit"] for u in r.get("uye", {}).values() if u.get("kanit")]
        if E:
            c = [{e for e in x.values() if e} for x in E]
            say = [sum(e is not None for e in x.values()) for x in E]
            out[ad] = {"varan": len(E), "uyusan": sum(len(q) == 1 and n >= 2 for q, n in zip(c, say)), "celisen": sum(len(q) == 2 for q in c)}
    return out


def _varis(K: dict, R: dict) -> dict:
    out = {}
    for ad, r in R.items():
        G = K["bilgi"]["urun"][ad]["gun"]
        V = sorted(u["varis"] for u in r.get("uye", {}).values() if u.get("varis") is not None)
        if V:
            out[ad] = {"n": len(V), "aralik": [G[V[int(.1 * (len(V) - 1))]], G[V[len(V) // 2]], G[V[int(np.ceil(.9 * (len(V) - 1)))]]]}
    return out


def _eksen(K: dict, ilk: str) -> dict:
    """Oluk ve sırtın dönem öncesi ve başındaki ortancaları: yer, güç, eğim, en hızlı günlük derinleşme; üyelerin çoğu aynı yerdeyse."""
    out = {}
    for ad, u in K["bilgi"]["urun"].items():
        if ilk not in u["gun"]:
            continue
        i = u["gun"].index(ilk)
        w = slice(max(i - 3, 0), i + 3)
        r = {}
        for t in ("oluk", "sirt"):
            y, g, e, d = (K[f"{ad}.{t}_{k}"] for k in ("yer", "guc", "egim", "degisim"))
            j = min(i + 1, y.shape[1] - 1)
            m = float(np.nanmedian(y[:, j]))
            with np.errstate(all="ignore"):
                en = np.nanmax(np.where(np.isfinite(d[:, w]), d[:, w], -1e9), 1)
            r[t] = {"yer": m, "toplu": float(np.nanmean(np.abs(y[:, j] - m) <= 7.5)), "guc": float(np.nanmedian(g[:, j])), "egim": float(np.nanmedian(e[:, j])), "en_hizli": float(np.median(en[en > -1e8])) if (en > -1e8).any() else None,
                    "derinlesen": float((en >= 50).mean())}
        out[ad] = r
    return out


def ilerlet(H: dict | None, K: dict, S: list[dict], yerel: dict) -> dict:
    """7G hafızası: sistem kimliği → gün gün [gün, koşular, düzen payı, ulaşma payı, yol payları, kar payı, ana senaryo]. Aynı gün ikinci kez yazılmaz, eski günler değişmez."""
    bugun = K["bilgi"]["gun"]
    H = json.loads(json.dumps(H)) if H and H.get("sema") == HAFIZA else {"sema": HAFIZA, "gun": None, "sistem": {}}
    if H["gun"] and H["gun"] >= bugun:
        return H
    for s in S:
        if s["id"] is None or not s["yol"]:
            continue
        L = H["sistem"].setdefault(str(s["id"]), [])
        L.append({"gun": bugun, "donem": [s["ilk"], s["son"]], "pencere": s["pencere"], "kosu": {ad: u["kosu"] for ad, u in K["bilgi"]["urun"].items()}, "duzen": round(sn.denk(K, {ad: k / n for ad, (k, n) in s["duzen"].items()}), 3),
                  "ulasan": s["yol"]["ulasan_pay"], "yol": {x["tur"]: x["pay"] for x in s["yol"]["L"]}, "kar": yerel.get(s["id"]), "ana": s["yol"]["ana"], "n": min(n for _, n in s["yol"]["ulasan"].values())})
        del L[:-GECMIS]
    H["hafta"] = [*(H.get("hafta") or [])[-2:], {"gun": bugun, "kosu": {ad: u["kosu"] for ad, u in K["bilgi"]["urun"].items()}, "L": [[ilk, son, hafta_say(K, ilk, son)] for b in BANT for ilk, son in [(a.kaydir(bugun, b[0]), a.kaydir(bugun, b[1]))]]}]
    H["sistem"] = {k: L for k, L in H["sistem"].items() if a.g(bugun) <= a.g(a.kaydir(L[-1]["gun"], 14))}
    return H | {"gun": bugun}


def hafta_say(K: dict, ilk: str, son: str) -> dict[str, list[int]]:
    """{ürün: [düzen, soğuk, üye]}: dönemi bütün günleriyle kapsayan ürünlerde en az bir gün gösteren üyeler."""
    out, G = {}, a.gunler(ilk, son)
    for ad, u in K["bilgi"]["urun"].items():
        if set(G) <= set(u["gun"]):
            w = [u["gun"].index(g) for g in G]
            I, s = f.gosterge({k: K[f"{ad}.{k}"] for k in f.GOS_SD})
            ist = K[f"{ad}.ist"]
            ok = np.isfinite(ist[:, w]).all(1) & np.isfinite(I["oluk"][:, w]).all(1)
            if ok.sum() >= len(ok) / 2:
                out[ad] = [int(s[ok][:, w].any(1).sum()), int((ist[ok][:, w] <= -f.SD).any(1).sum()), int(ok.sum())]
    return out


def belirgin(p: float, q: float, n: int) -> bool:
    """İki pay arasındaki fark, üye sayısından gelen oynamanın iki katını aşıyor mu."""
    return abs(q - p) > 2 * (2 * max(p * (1 - p), q * (1 - q), .05) / n) ** .5


def hafta_degisimi(H: dict | None, K: dict) -> dict | None:
    """Önceki sabahın baktığı takvim haftalarına bugünkü koşuyla yeniden bakılır: {"gun", "ayni_kosu", "L": [{ilk, son, urun, duzen: [önce, bugün, belirgin], soguk: ...}]}. Yalnız iki sabahta da haftayı bütünüyle kapsayan ürünler karşılaştırılır."""
    bugun = K["bilgi"]["gun"]
    x = next((q for q in reversed((H or {}).get("hafta") or []) if q["gun"] < bugun), None)
    if not x or (a.g(bugun) - a.g(x["gun"])).days > 7:
        return None
    out = []
    for ilk, son, E in x["L"]:
        Y = {ad: v for ad, v in hafta_say(K, ilk, son).items() if ad in E}
        if Y:
            r = {"ilk": ilk, "son": son, "urun": list(Y)}
            for i, k in enumerate(("duzen", "soguk")):
                p, q = (sn.denk(K, {ad: V[ad][i] / V[ad][2] for ad in Y}) for V in (E, Y))
                r[k] = [round(p, 3), round(q, 3), belirgin(p, q, min(min(E[ad][2], Y[ad][2]) for ad in Y))]
            out.append(r)
    return {"gun": x["gun"], "ayni_kosu": x["kosu"] == {ad: u["kosu"] for ad, u in K["bilgi"]["urun"].items()}, "L": out}


def _pay(K: dict, b: str, son: str) -> dict | None:
    """Bugünkü koşunun düzen ve ulaşma payı, verilen dönemde; bütün ürünler dönemi kapsamıyorsa None."""
    if any(b not in u["gun"] or son not in u["gun"] for u in K["bilgi"]["urun"].values()):
        return None
    R = sn.gruplar(K, b, son)
    if any("neden" in r for r in R.values()):
        return None
    D = {ad: float(f.gosterge({k: K[f"{ad}.{k}"] for k in f.GOS_SD})[1][:, r["w"]].any(1).mean()) for ad, r in R.items()}
    return {"duzen": round(sn.denk(K, D), 3), "ulasan": sn.senaryolar(K, R)["ulasan_pay"]}


def degisim(L: list[dict], K: dict | None = None) -> list[str]:
    """Geçmiş satırları ve yorum: bir önceki kayıtla fark, örnekleme oynamasının iki katını geçmiyorsa "belirgin değişim yok".

    Önceki kaydın dönemi başkaysa bugünkü pay önce o döneme göre yeniden hesaplanır (uzun dönemde pay kendiliğinden artar); hesaplanamıyorsa karşılaştırılmaz."""
    if len(L) < 2:
        return ["Bu sistem için önceki günlerden 7G kaydı yok; değişim bugünden itibaren izlenecek."]
    out = ["Soğuğun İstanbul üstüne ulaştığı üye payı: " + " → ".join(f"{a._tarih(x['gun'])} {_yuzde(x['ulasan'])}" for x in L[-7:]) + "." + (" Dönem uzunluğu günden güne değişti; sayılar doğrudan karşılaştırılmaz." if len({(a.g(x["pencere"][1]) - a.g(x["pencere"][0])).days for x in L[-7:] if x.get("pencere")}) > 1 else "")]
    x, y = L[-2], L[-1]
    if x["kosu"] == y["kosu"]:
        return out + ["Dünden beri yeni koşu yok; değişim değerlendirilmedi."]
    ek = ""
    if x.get("pencere") != y.get("pencere"):
        p = _pay(K, *x["pencere"]) if K and x.get("pencere") else None
        if p is None:
            return out + ["Ölçülen dönem değişti; önceki günle karşılaştırılmadı."]
        y, ek = y | p, f" (aynı dönemde, {a._tarih(x['pencere'][0])} – {a._tarih(x['pencere'][1])})"
    son = lambda k, ad: (lambda d, e: f"{ad} {'güçlendi' if d > 0 else 'zayıfladı'} ({_yuzde(x[k])} → {_yuzde(y[k])})" if abs(d) > e else f"{ad} belirgin değişmedi ({_yuzde(x[k])} → {_yuzde(y[k])})")(y[k] - x[k], 2 * (2 * max(x[k] * (1 - x[k]), y[k] * (1 - y[k]), .05) / min(x["n"], y["n"])) ** .5)
    out.append(f"{a._tarih(x['gun'])} gününe göre{ek} {son('duzen', 'düzen')}, {son('ulasan', 'soğuğun ulaşması')}.")
    if x["ana"] != y["ana"]:
        ad = lambda t: f"“{_kucuk(sn.AD[t])}”" if t else "belirlenememiş"
        out.append(f"Ana senaryo değişti: {ad(x['ana'])} iken {ad(y['ana'])}.")
    return out


# --- söz ------------------------------------------------------------------------------------------------------

def _yerel(G: dict | None, ilk: str, son: str) -> dict:
    """İstanbul'da kar (dört noktanın en az birinde ≥ 1 cm) gösteren üyeler: {ürün adı: {"en": [k, n, gün, merkez], "donem": [k, n, merkez, ilk, son] | None, "kosu"}}.

    en: en kalabalık tek gün. donem: aynı koşudan gelen günlerin en az birinde kar gösteren üyeler; koşular birleştirilmez. Kaynak sabah raporunun İstanbul satırlarıdır."""
    out: dict = {}
    for kod, u in (G or {}).get("urunler", {}).items():
        L = [(q["kar"][0] / q["kar"][1], g, q) for g, q in u["gun"].items() if ilk <= g <= son and q.get("kar") and q["kar"][1]]
        if not L:
            continue
        _, g, q = max(L, key=lambda x: (x[0], x[1]))
        m = ((q.get("kar_nokta") or {}).get("merkez") or [None])[0]
        R: dict = {}
        for h, r in ((G.get("uyeler", {}).get(kod) or {}).get("ist") or {}).items():
            if r and ilk <= h <= son and r.get("kar") is not None and r.get("n"):
                R.setdefault(r.get("kosu"), {})[h] = r
        D = None
        kosu = (((G.get("uyeler", {}).get(kod) or {}).get("ist") or {}).get(g) or {}).get("kosu")
        if R:
            H = max(R.values(), key=len)
            if len(H) >= 3:
                bir = lambda f_: bin(int(np.bitwise_or.reduce([int(f_(r) or "0", 16) for r in H.values()]))).count("1") if all(f_(r) is not None for r in H.values()) else None
                D = [bir(lambda r: r["kar"]), max(r["n"] for r in H.values()), bir(lambda r: (r.get("kar_yer") or {}).get("merkez")), min(H), max(H)]
        out[a.URUN[kod][2]] = {"en": [q["kar"][0], q["kar"][1], g, m], "donem": D, "kosu": kosu}
    return out


def _kar_soz(ad: str, v: dict) -> str:
    k, n, g, m = v["en"]
    en = f"en kalabalık gün {a._tarih(g)}, {k}/{n}" + (f" (merkezde {m})" if m is not None else "")
    if D := v["donem"]:
        return f"{ad} {D[0]}/{D[1]} üye" + (f", merkezde {D[2]}" if D[2] is not None else "") + f" ({a._tarih(D[3])} – {a._tarih(D[4])}); {en}"
    return f"{ad} {en}"


def _kar_kosu(K: dict, kar: dict) -> str:
    """Kar sayısı soğuk sayısından başka koşudan geliyorsa söylenir."""
    ad = {al.KISA[k]: u["kosu"][:13] for k, u in K["bilgi"]["urun"].items()}
    L = [f"{p} karı {a._tarih(v['kosu'][:10])} {v['kosu'][11:13]} UTC koşusundan" for p, v in kar.items() if v["kosu"] and p in ad and v["kosu"][:13] != ad[p]]
    return f" {', '.join(L)}; soğuk sayısıyla aynı koşu değildir." if L else ""


def _duzey(p: float) -> str:
    return "üyelerin neredeyse tamamı" if p >= .9 else "üyelerin çoğu" if p >= .6 else "üyelerin yaklaşık yarısı" if p >= .4 else "üyelerin azınlığı" if p >= .1 else "neredeyse hiçbir üye"


def _donem(s: dict) -> str:
    return f"{a._tarih(s['ilk'])} – {a._tarih(s['son'])}"


def _olcu_soz(o: dict, A: str, B: str) -> str:
    ad, birim, art, azal = sn.ONCU[o["k"]]
    n = 0 if birim in ("m", "m/s", "° boylam", "° enlem", "m/gün") else 1
    yaz = _yuzde if birim == "üye payı" else _boy if birim == "° boylam" else (lambda v: f"{_tr(v, n)} {birim}")
    return f"{ad[0].upper() + ad[1:]}: {A} " + ", ".join(f"{al.KISA[p]} {yaz(v[0])}" for p, v in o["deger"].items()) + f"; {B} " + ", ".join(f"{al.KISA[p]} {yaz(v[1])}" for p, v in o["deger"].items())


def sistem_bolumu(K: dict, s: dict, L: list[dict], kar: dict, W: list[dict]) -> dict:
    ad = f"İZLENEN DÖNEM (sistem değil) · {_donem(s)}" if s.get("izlenen") else f"İZLENEN DÖNEM (yalnız {s['tek']['ad']}, etkin sistem değil) · {_donem(s)}" if s.get("tek") else f"SİSTEM {s['id'] or '?'} · {_donem(s)}"
    if not s["yol"]:
        return {"ad": ad, "satir": [f"Düzen işareti var, ancak {s['neden']}."]}
    Y, S = s["yol"], []
    # üç ayrı sonuç
    S.append("— Üç ayrı sonuç")
    S.append(f"1) Atmosfer düzeni: {_kes(s['duzen'])} üyede kuruluyor.")
    S.append(f"2) Soğuğun 1.500 metrede ulaşması (normalin en az 4,3 °C altı), İstanbul: {_kes(Y['ulasan'])} üye." + (" Varış günü: " + "; ".join(f"{al.KISA[p]} {a._tarih(v['aralik'][1])}" + ("" if v["aralik"][0] == v["aralik"][2] else f" ({a._tarih(v['aralik'][0])} – {a._tarih(v['aralik'][2])})") for p, v in s["varis"].items()) + "." if s["varis"] else ""))
    T = {t: {p: v[t] for p, v in s["turkiye"].items()} for t in ("Batı", "İç Anadolu", "Doğu", "Güney")}
    if s.get("gem"):
        S.append(_gem(s["gem"]) + ".")
    S.append("Türkiye'nin öbür bölgeleri: " + "; ".join(f"{t} {_yuzde(sn.denk(K, {p: k / max(n, 1) for p, (k, n) in v.items()}))}" for t, v in T.items()) + " (kurumlar eşit ağırlıklı üye payı).")
    S.append("3) İstanbul'da kar: " + ("dört noktanın en az birinde 1 cm kar, dönemin en az bir gününde: " + ". ".join(_kar_soz(p, v) for p, v in kar.items()) + "." + _kar_kosu(K, kar) if kar else "o sabahın İstanbul satırları yok; kar değerlendirilmedi."))
    # senaryolar
    S.append("— Ana senaryo ve alternatifler")
    if not Y["ana"]:
        S.append(f"Tek bir ana senaryo yok: {Y['neden']}.")
    for x in Y["L"]:
        S.append(f"{'Ana senaryo' if x['tur'] == Y['ana'] else 'Alternatif'}: {_kucuk(x['ad'])} ({_kes(x['uye'])})." + (" En kalabalık gelişim bu, ama üyelerin yarısına ulaşmıyor." if x["tur"] == Y["ana"] and x["pay"] < .5 else ""))
    if Y["kucuk"]:
        S.append("Senaryo sayılmayacak kadar az üyede: " + "; ".join(_kucuk(sn.AD[t]) for t in Y["kucuk"]) + ".")
    if yok := [t for t in ("karadeniz", "balkan", "italya", "dogu") if t not in {x["tur"] for x in Y["L"]} and t not in Y["kucuk"]]:
        S.append("Fiziksel olarak mümkün, ama bu koşularda hiçbir üyede yok: " + "; ".join(_kucuk(sn.AD[t]) for t in yok) + ".")
    for p, k in s["kanit"].items():
        if k["varan"]:
            S.append(f"{al.KISA[p]}: soğuğun ulaştığı {k['varan']} üyenin {k['uyusan']} tanesinde en az iki kanıt (hava parçasının yolu, soğuk taşınımı, inilen kapı) aynı yolu gösteriyor, hiçbiri karşı çıkmıyor; {k['celisen']} üyede kanıtlar iki yolu birden gösteriyor.")
    if yok := [f"{al.KISA[p]} ({k})" for p, k in s["kapsam"].items() if isinstance(k, str)]:
        S.append("Bu dönemi kapsamayan: " + ", ".join(yok) + ".")
    # ayrışma
    S.append("— Modeller ve üyeler nerede ayrışıyor")
    M = sorted(s["modeller"], key=lambda m: -m["z"])[:2]
    S += [f"Üye yayılımına göre en belirgin ayrılık {m['yer']} çevresinde: {a._tarih(m['gun'])} günü {_model_farki(m)}." for m in M] or ["Model ortalamaları dönemde belirgin ayrılmıyor."]
    if M and len({al.AILE[ad] for m in M for ad in m["cift"]}) > 1:       # haritanın ölçüsü başkadır: `araclar.harita_senaryo` GEFS ve ECMWF ortalamalarını karşılaştırır
        S[-1] += HARITA_AYRI + " başka yerde olabilir: orada modellerin bilinen düzey farkı ve yüksek arazi çıkarılır."
    X = s["ayrisma"]
    for k, A, B in (("ulasma", "ulaşan üyelerde", "ulaşmayanlarda"), ("yol", "Karadeniz yolunda", "Balkan yolunda")):
        x = X[k]
        if x["yer"]:
            g = a.kaydir(x["bitis"], x["yer"]["o"])
            S.append(f"{'Ulaşan ve ulaşmayan üyeler' if k == 'ulasma' else 'Karadeniz ve Balkan yolu'} ilk {a._tarih(g)} günü {x['yer']['yer']} çevresinde ayrılıyor ({x['yer']['alan']}, {A} daha {'yüksek' if x['yer']['d'] > 0 else 'düşük'}).")
    # mekanizma
    S.append("— Eşlik eden atmosferik mekanizma")
    var = False
    for k, A, B in (("ulasma", "ulaşanlarda", "ulaşmayanlarda"), ("yol", "Karadeniz yolunda", "Balkan yolunda")):
        for o in X[k]["olcu"][:3]:
            var = True
            S.append(_olcu_soz(o, A, B) + ".")
    if not var:
        S.append("Üyelerin neredeyse hepsi aynı sonucu verdiği için hangi koşulun sonucu değiştirdiği bu koşudan ölçülemiyor." if all("neden" in X[k] for k in X) else "Üyeler ayrışıyor, ancak onları bütün modellerde aynı yönde ve rastlantıyla açıklanamayacak ölçüde ayıran bir öncü ölçü bulunmadı.")
    else:
        S.append(f"Ölçülen günler: {a._tarih(a.kaydir(X['ulasma'].get('bitis') or X['yol']['bitis'], -sn.ONCU_GUN))} – {a._tarih(X['ulasma'].get('bitis') or X['yol']['bitis'])}. Eşlik etmedir, neden kanıtı değildir.")
    S += _duzen_soz(K, s)
    # güçlendiren, bozan
    S.append("— Güçlendirecek ve bozacak gelişmeler")
    art, boz = _etki(s)
    adli = next((x["tur"] for x in Y["L"] if x["tur"] in KARA), None)
    if art:
        S += ["Bu koşuda soğuğun ulaşmasını güçlendiren yön: " + ", ".join(art) + ".", "Zayıflatan yön: " + ", ".join(boz) + "."]
    else:
        S.append("Bu koşudan ölçülmüş bir gösterge yok.")
    S += _gecmis_etki(K, s, adli)
    if not s.get("izlenen"):
        S.append("— Önceki günlerden bugüne")
        S += degisim(L, K)
    S.append("— Sonraki koşuda izlenecekler")
    S += izlenecek(K, s)
    S.append("— Geçmiş sınama bu vade için ne diyor")
    for i, h in enumerate(W):
        if h["gun"][0] <= s["pencere"][1] and h["gun"][1] >= s["ilk"]:
            S += sinama_soz(BANT[i], h, K)
    return {"ad": ad, "satir": S}


def _model_farki(m: dict) -> str:
    x, y, z = al.KISA[m["cift"][0]], al.KISA[m["cift"][1]], abs(m["fark"])
    yon = ("daha yüksek" if m["fark"] > 0 else "daha alçak") if m["birim"] == "m" else ("daha ılık" if m["fark"] > 0 else "daha soğuk")
    return f"{m['alan']} {x} üyelerinde {y} üyelerinden {_tr(z, 0 if m['birim'] == 'm' else 1)} {m['birim']} {yon}"


def _duzen_soz(K: dict, s: dict) -> list[str]:
    out = []
    for t, isim in (("oluk", "Oluk"), ("sirt", "Batı sırtı")):
        P = []
        for ad, r in s["eksen"].items():
            q = r[t]
            if q["toplu"] < .6:
                P.append(f"{al.KISA[ad]} üyeleri dağınık")
                continue
            e = "kuzeydoğu–güneybatı uzanıyor" if q["egim"] >= .4 else "kuzeybatı–güneydoğu uzanıyor" if q["egim"] <= -.4 else "belirgin eğim yok"
            P.append(f"{al.KISA[ad]} {_boy(q['yer'])}, {_tr(q['guc'])} m, {e}" + (f", üyelerin {_yuzde(q['derinlesen'])} kadarında bir günde en az 50 m derinleşiyor" if t == "oluk" else ""))
        if P:
            out.append(f"{isim}, {a._tarih(a.kaydir(s['pencere'][0], 1))} günü, bütün üyeler: " + "; ".join(P) + ".")
    B = []
    for ad, r in s["blokaj"].items():
        B += [f"{al.KISA[ad]} {KUSAK[k]} {v['n'][0]}/{v['n'][1]} üye, ortanca {v['sure']} gün, {_boy(v['yer'])}, " + ("yerinde" if abs(v["hareket"]) < 2.5 else f"günde {_tr(abs(v['hareket']), 1)}° {'doğuya' if v['hareket'] > 0 else 'batıya'}") for k, v in r.items() if v["n"][0] / v["n"][1] >= .2]
    out.append("Kalıcı blokaj (en az 5 gün): " + ("; ".join(B) if B else "hiçbir modelde üyelerin beşte birinde yok") + ".")
    if s["jet"]:
        out.append("Gerçek jet: " + "; ".join(f"{al.KISA[ad]} {j['hpa']} hPa " + ", ".join(f"{t} kol {_tr(j[k][0])}° K {_tr(j[k][1])} m/s" if j[k] else f"ayrı {t} kol yok" for k, t in (("guney", "güney"), ("kuzey", "kuzey"))) for ad, j in s["jet"].items()) + ".")
    return out


def _etki(s: dict) -> tuple[list[str], list[str]]:
    art, boz = [], []
    for o in s["ayrisma"]["ulasma"]["olcu"][:4]:
        _, _, x, y = sn.ONCU[o["k"]]
        art.append(x if o["fark"] > 0 else y)
        boz.append(y if o["fark"] > 0 else x)
    return art, boz


def _gecmis_etki(K: dict, s: dict, t: str | None) -> list[str]:
    """Bir yolun geçmişte eşlik eden koşulları ve bu koşunun aynı günlerdeki tahmini. Sınamadaki `mekanizma` tablosundandır; soğuğun gelip gelmeyeceğini söylemez."""
    L = sinama()["mekanizma"]["fark"].get(t, {}) if t else {}
    if not L:
        return []
    bitis = next((x["bitis"] for x in s["ayrisma"].values() if x.get("bitis")), s["ilk"])
    X = {ad: sn.oncu(K, ad, bitis) for ad, u in K["bilgi"]["urun"].items() if u["ruzgar"] and bitis in u["gun"]}
    A, C = [], []
    for k, v in list(L.items())[:3]:
        ad, birim, *_ = sn.ONCU[OLCU7.get(k, k)]
        x, y = v["ortalama"]
        n = 1 if birim == "°/° enlem" else 0
        yaz = _yuzde if birim == "üye payı" else _boy if birim == "° boylam" else lambda z: f"{_tr(z, n)} {birim}"
        hiz = k in ("jet_kuzey", "jet_guney")                             # tablo 300 hPa'dan, bugünkü ölçü 250 hPa'dan: hız karşılaştırılmaz
        A.append((ad.replace("en az 5 gün süren blokaj", "blokaj günü payı") + (" (300 hPa)" if hiz else "")) + f" {yaz(x)}, öbürlerinde {yaz(y)}")
        if birim == "üye payı" or hiz or not X:
            continue
        Q = {p: q[OLCU7.get(k, k)][np.isfinite(q[OLCU7.get(k, k)])] for p, q in X.items()}
        Q = {p: q for p, q in Q.items() if len(q) >= 5}
        if not Q:
            continue
        o, m = (x + y) / 2, sn.denk(K, {p: float(np.median(q)) for p, q in Q.items()})
        yan = sn.denk(K, {p: float(((q - o) * (x - y) > 0).mean()) for p, q in Q.items()})
        uzak = abs(m - o) >= abs(x - y) / 4
        C.append(f"{ad} {yaz(m)}: " + ("bu yola uyuyor" if uzak and yan >= 2 / 3 else "öbür yollara uyuyor" if uzak and yan <= 1 / 3 else "arada, ayırt etmiyor"))
    return [f"Geçmişte bölgeye soğuk indiğinde {KARA[t]} ile birlikte görülen: " + "; ".join(A) + ". Eşlik etmedir, neden kanıtı değildir."] + ([f"Bu koşunun {a._tarih(a.kaydir(bitis, -sn.ONCU_GUN))} – {a._tarih(bitis)} tahmini: " + "; ".join(C) + "."] if C else [])


def izlenecek(K: dict, s: dict) -> list[str]:
    out = []
    for k, soz in (("ulasma", "ulaşma"), ("yol", "yol")):
        for o in s["ayrisma"][k]["olcu"][:2]:
            ad, birim, *_ = sn.ONCU[o["k"]]
            m = np.mean([np.mean(v) for v in o["deger"].values()])
            n = 1 if birim in ("üye payı", "°/° enlem") else 0
            out.append(f"{ad[0].upper() + ad[1:]}: iki grubun ortası {_yuzde(m) if birim == 'üye payı' else _boy(m) if birim == '° boylam' else _tr(m, n) + ' ' + birim}; topluluğun hangi yana kaydığı {soz} sorusunu etkiler.")
    p, n = s["yol"]["ulasan_pay"], min(n for _, n in s["yol"]["ulasan"].values())
    e = 2 * (2 * max(p * (1 - p), .05) / n) ** .5
    out.append(f"Soğuğun ulaştığı üye payı: bugün {_yuzde(p)}; {round(100 * e)} puandan küçük değişim üye sayısından gelen oynamadır, güçlenme ya da zayıflama sayılmaz.")
    M = max(s["modeller"], key=lambda m: m["z"], default=None)
    if M:
        out.append(f"{M['yer']} çevresinde modeller arasındaki fark kapanıyor mu: {a._tarih(M['gun'])} günü {_model_farki(M)}.")
    return out


def sinama_soz(b: tuple, h: dict, K: dict) -> list[str]:
    """Bir haftanın payları ve aynı vadenin geçmiş sınaması."""
    S, k, out = sinama(), f"{b[0]}-{b[1]}", []
    bas = f"{b[0]}–{b[1]}. gün ({a._tarih(h['gun'][0])} – {a._tarih(h['gun'][1])})"
    for hd, ad in (("duzen", "düzen"), ("soguk", "soğuğun ulaşması")):
        q = S["olasilik"][f"ec/{hd}/{k}"]["takvime"]["ikisi"]
        if not guvenilir(hd, b):
            out.append(f"{ad}: iklim bilgisinden iyi olduğu gösterilemedi")
            continue
        p = sn.denk(K, {u: x / n for u, (x, n) in h[hd].items()}) if h[hd] else None
        r = next((r for r in S["karsilik_ec"].get(f"{hd}/{k}", []) if p is not None and r[0] <= p < r[1]), None)
        out.append(f"{ad}: hata iklim bilgisine göre {_yuzde(q[0])} az" + (f"; pay {_yuzde(r[0])}–{_yuzde(min(r[1], 1))} iken {r[2]} haftanın {r[3]} tanesinde gerçekleşti" if r and r[2] >= 8 else ""))
    r = S["rota_ec"][k]
    if r["puanlanan"] >= 10:
        out.append(f"yol: Balkan ya da Karadeniz diye ayrılabilen {r['puanlanan']} varışın {r['dogru']} tanesinde öndeki yol doğruydu, hep daha sık olanı söylemek {max(r['hep_karadeniz'], r['puanlanan'] - r['hep_karadeniz'])} doğru verirdi")
    return [f"{bas}: " + ". ".join(x[0].upper() + x[1:] for x in out) + "."]


def haftalik_bolum(K: dict, H: list[dict]) -> dict:
    S = []
    for h in H:
        b = tuple(h["bant"])
        bas = f"{a._tarih(h['gun'][0])} – {a._tarih(h['gun'][1])} ({b[0]}–{b[1]}. gün)"
        if not h["duzen"]:
            S.append(f"{bas}: hiçbir koşu haftayı yeterince kapsamıyor; boş bırakıldı.")
            continue
        q = [f"{al.KISA[ad]} haftanın {n} gününü" for ad, n in h["olculen"].items() if n < 7]
        q += [f"{al.KISA[ad]} payı yazılmadı, haftanın bir bölümü inmedi" for ad, n in h["olculen"].items() if n >= 5 and ad not in h["duzen"]]
        p = h["olasilik"]
        S.append(f"{bas}: soğuk/alçak düzen {_kes(h['duzen'])}; İstanbul üstünde soğuk {_kes(h['soguk'])}."
                 + (" Geçmiş sınamaya göre düzelttiğim olasılık: " + ", ".join(f"{ad} {olasilik_soz(p[k])}" + (f" (geçmişte olasılığı {karsilik_araligi(r[0])} bulunan {r[1]} haftada {r[2]} kez oldu)" if (r := gecmis_karsilik(k, b, p[k])) else "") for k, ad in (("duzen", "düzen"), ("soguk", "soğuk")) if p[k] is not None) + "." if any(v is not None for v in p.values()) else " Bu vadede payın iklimden iyi olduğu gösterilemediği ya da hafta eksik kaldığı için olasılık yazılmadı.")
                 + (f" Ölçülen: {', '.join(q)}." if q else "") + (f" {_gem(h['gem'])}." if h.get("gem") else ""))
    return {"ad": "HAFTA HAFTA", "satir": S}


_kazanc = lambda q: _yuzde(q[0]) if q[1] > 0 else "yok"


def basari_bolumu() -> dict:
    S = sinama()
    B, D = S["bilgi"], S["denetim"]["ec"]
    L = [f"Sınama: {B['ec']['kosu']} yayımlanmış ECMWF tahmini ({B['ec']['kis']}; ilk ve son kış kısa) ve {B['ecr']['kosu']} yeniden tahmin ({B['ecr']['kis']}). İki arşiv dört kışta aynı olayları paylaşır; ortak olmayan kışlarda sonuç aynı çıktı. Gerçek: ERA5 yeniden analizi; kar için ayrıca havalimanı gözlemi."]
    for b in BANT:
        k = f"{b[0]}-{b[1]}"
        s, o, y = S["sistem_ec"][k], S["olasilik"], D["baslangici_tutmayan"][k]
        L.append(f"{b[0]}–{b[1]}. gün: {s['gercek']} sistemin {s['yakalanan']} tanesi yakalandı, {s['gercek'] - s['yakalanan']} kaçtı (rastgele yakalama {_yuzde(s['rastgele_yakalama'])}). {s['ilan']} ilanın {s['yanlis']} tanesi boşa çıktı" + (f"; başlangıç günü de aranırsa {y[1]} tanesi tutmadı" if y[1] != s["yanlis"] else "") + ". "
                 f"İklime göre kazanç: düzen {_kazanc(o[f'ec/duzen/{k}']['takvime']['ikisi']) if guvenilir('duzen', b) else 'gösterilemedi'}, soğuk {_kazanc(o[f'ec/soguk/{k}']['takvime']['ikisi']) if guvenilir('soguk', b) else 'gösterilemedi'}, İstanbul karı {_kazanc(S['kar'][f'ec/metar/{k}']['takvime']['alan']) if S['kar'][f'ecr/era5/{k}']['takvime']['alan'][1] > 0 else 'gösterilemedi'}.")
    L.append(f"Paydalar neden farklı: ilk sayı o haftada başlayan gerçek sistemler, ikincisi o haftada başlayan ilanlar, yol satırlarındaki sayı ise yolu Balkan ya da Karadeniz diye ayrılabilen gerçek soğuk varışlarıdır; birbirine bölünmez. Boşa çıkan ilan, ±2 gün içinde hiçbir gerçek sistemle örtüşmeyendir. Son haftada pencerenin sonunda başlayan {D['gun35_kesilen']} sistem ölçülemedi.")
    L.append(f"Bir hafta diliminde hiçbir sistem iki kez sayılmaz, ama aynı sistem her vadede yeniden sınanır: beş satır birlikte {D['ayri_sistem']} ayrı sistemdir, toplanmaz.")
    L.append("8–14. günde verilen ilanların çoğu tutuyor, ama sistemlerin çoğu kaçıyor ve bu yakalama rastgeleden ayırt edilemiyor. 15. günden sonra ikisinin de rastgeleden iyi olduğu gösterilemedi.")
    P = [(i, [round(100 * q[1]) for h in S["kayan"].values() for v in h.values() for q in v if q[0] == i]) for i in (7, 9, 11)]
    L.append("Beceri bir günde bitmiyor, azalıyor. Takvime göre kazanç: " + ", ".join(f"{i}–{i + 6}. günlerde %{min(v)}–{max(v)}" for i, v in P) + ". 13–19. günlerde yalnız yayımlanmış tahminlerde var, 15–21. günlerde iki arşivde birden gösterilemedi.")
    q = S["olasilik"]["ec/duzen/1-7"]["ikiye"]["ikisi"]
    L.append(f"Yalnız iki noktaya bakan önceki yöntemin aynı ECMWF verisiyle yeniden kurulmuş hâline göre 1–7. günlerde düzenin olasılığı daha isabetli: hata {_yuzde(q[0])} az (%90 aralık {_yuzde(q[1])}–{_yuzde(q[2])}). 8–14. günlerde fark küçük (yaklaşık {_yuzde(S['olasilik']['ec/duzen/8-14']['ikiye']['ikisi'][0])}), sonra işe yarar fark yok. Önceki yöntem İstanbul'a soğuk ulaşmasını tahmin etmek için yapılmadığından o konuda kıyas yazılmaz.")
    L.append("Kazanç üye payından gelir; jet, blokaj, oluk ve taşınım olasılığa girmez, yalnız yolu ve gelişimi açıklar.")
    if g := B.get("ge"):
        s = S["sistem_ge"]
        n = int(g["kis"].split("–")[-1][:4]) - int(g["kis"][:4]) + 1
        L.append(f"GEFS'in geçmiş koşuları ayrıca sınandı, ama yalnız {g['kosu']} koşu ve {n} kış var, kazanç oranı yazılmadı: " + "; ".join(f"{b[0]}–{b[1]}. gün {s[k]['gercek']} sistemin {s[k]['yakalanan']} tanesi yakalandı, {s[k]['ilan']} ilanın {s[k]['yanlis']} tanesi boşa çıktı" for b in BANT[:3] for k in [f"{b[0]}-{b[1]}"]) + ". Haftalık olasılıkta GEFS'e ve AIFS'e de ECMWF'ten öğrenilen ayar uygulanır. AIFS ve GEM geçmişte sınanmadı.")
    else:
        L.append("Sınama ECMWF ile yapıldı; GEFS, AIFS ve GEM geçmişte ayrıca sınanmadı.")
    return {"ad": "GEÇMİŞ BAŞARI", "satir": ["Kısaca: ilk hafta işe yarar, ikinci haftada beceri küçülür, 15. günden sonrası için sınanmış bir beceri yok. Dayanağı aşağıdadır."] + L}


KISALTMA = "AO ve NAO kutup ile Kuzey Atlantik'in basınç salınımları, PNA Pasifik–Kuzey Amerika deseni, MJO tropiklerde doğuya ilerleyen yağış dalgası, ENSO El Niño–La Niña, QBO tropik stratosferin yön değiştiren rüzgârıdır."


def baglam_bolumu(A7: dict | None) -> dict:
    bas = ("Polar vorteks", "Ani stratosfer", "Endeksler", "İzlanda alçağı", "Azor yükseği", "Sibirya yükseği")
    L = [x["s"] for b in (A7 or {}).get("bolumler", []) for x in b["satirlar"] if x["s"].startswith(bas)]
    return {"ad": "BÜYÜK ÖLÇEKLİ BAĞLAM", "satir": ["Kutuplardan tropiklere büyük düzenlerin bugünkü hâli. Bunlar yalnız bağlamdır, hiçbir payı değiştirmez."] + (L or ["O sabahın endeks ve stratosfer girdisi yok."]) + ["AO, NAO, PNA ve MJO sınandı, takvimden fazlasını kattığı gösterilemedi; ENSO ve QBO için sınama yok. " + KISALTMA]}


def sinir_bolumu(K: dict) -> dict:
    S = []
    for ad, u in K["bilgi"]["urun"].items():
        S.append(f"{al.KISA[ad]}: {u['kosu'][:16].replace('T', ' ')} UTC koşusu, {len(u['uye'])} üye, {a._tarih(u['gun'][0])} – {a._tarih(u['gun'][-1])}, günde bir an" + (f"; inmeyen gün: {', '.join(map(a._tarih, u['eksik'][:6]))}" + (" …" if len(u["eksik"]) > 6 else "") if u.get("eksik") else "") + ("" if u["ruzgar"] else "; rüzgâr alanı yok, yol ölçülmedi") + ("" if u["duzey_farki"] else "; düzey farkı ölçülmedi") + ".")
    son, bugun = max(u["gun"][-1] for u in K["bilgi"]["urun"].values()), K["bilgi"]["gun"]
    if son < (g := a.kaydir(bugun, 35)):
        S.append(f"Bu ayrıntılı analiz {a._tarih(son)} gününde biter; sonraki günler burada boş bırakıldı.")
    S += ["AIFS, IFS ile aynı başlangıç bozulmalarını kullanır; ikisi tek kurum sayılır.", "Hava parçasının yolu günde bir alandan hesaplanır: 24 saatte ortanca 120 km, 48 saatte 200 km hata ölçüldü. Yön içindir, yer için değil.",
          "ECMWF'in 46 günlük tahmininin üst seviye alanları açık değil; yalnız yer basıncı ve yer sıcaklığı açık ve bu analizde oyu yoktur.", "İstanbul ve kapılar için soğuk eşiği son 20 kışın (ERA5) normaline göredir, Türkiye'nin öbür bölgeleri 1991–2020 normaline; GEFS'in ölçülmüş vade kayması çıkarılır, ECMWF ve AIFS'inki bugünkü sürümde ölçülmediği için çıkarılmaz. Üye payı olasılık değildir. 17. günden sonra üye yolu yazılmaz."]
    return {"ad": "KAPSAM VE SINIRLAR", "satir": ["Hangi koşunun hangi günleri gördüğü ve ölçülerin nerede eksik kaldığı."] + S}


def _kar_ozet(q: dict) -> str:
    if not q:
        return "İstanbul'da kar bu sabahın girdisinde yok; değerlendirilmedi."
    L = [(p, v["donem"] or v["en"]) for p, v in q.items()]
    m = [(p, v["donem"][2] if v["donem"] else v["en"][3], x[1]) for (p, x), v in zip(L, q.values())]
    return ("İstanbul'da kar ayrı bir soru: " + ("dönemin en az bir gününde " if all(v["donem"] for v in q.values()) else "") + ", ".join(f"{p} {x[0]}/{x[1]}" for p, x in L) + " üyede kentin bir yerinde kar var"
            + ("; merkezde " + ", ".join(f"{p} {k}/{n}" for p, k, n in m) if all(k is not None for _, k, _ in m) else "") + ".")


def ozet(K: dict, S: list[dict], H: list[dict], kar: dict, iz: dict | None = None, iz_kar: dict | None = None) -> list[str]:
    """Telefonda ilk görünen kısa anlatım."""
    L = []
    V = sorted((s for s in S if s["yol"]), key=lambda s: bool(s.get("tek")))      # iki ailenin gösterdiği önce
    for s in V[:2]:
        Y = s["yol"]
        p, d = Y["ulasan_pay"], sn.denk(K, {ad: k / n for ad, (k, n) in s["duzen"].items()})
        L.append(f"{_donem(s)}: " + (f"{_duzey(d)} soğuk hava düzenini ve soğuğun İstanbul'un üstüne ulaştığını gösteriyor." if _duzey(d) == _duzey(p) else f"soğuk hava düzenini {_duzey(d)}, soğuğun İstanbul'un üstüne ulaştığını {_duzey(p)} gösteriyor."))
        if s.get("tek"):
            L.append(f"Bunu yalnız {s['tek']['ad']} gösteriyor, {s['tek']['oteki']}; sessizce izliyorum." if s["tek"]["oteki"] != AILE_YOK else f"{'GEFS' if s['tek']['ad'] == 'ECMWF' else 'ECMWF'} bu analizde yok, karşılaştırılamadı; sessizce izliyorum.")
        L.append((f"Ana senaryo: {_kucuk(sn.AD[Y['ana']])}." if Y["ana"] else f"Tek ana senaryo yok; {Y['neden']}.") + (f" En güçlü alternatif: {_kucuk(x['ad'])}." if (x := next((x for x in Y["L"] if x["tur"] != Y["ana"] and (Y["ana"] or _kucuk(x["ad"]) not in Y["neden"])), None)) else ""))
        L.append(_kar_ozet(kar.get(s["id"]) or {}))
    if not V:
        h = H[1]
        L.append(f"Önümüzdeki {sn.UFUK} günde hiçbir modelde ölçütü geçen bir soğuk hava sistemi yok.")
        if h["olasilik"].get("soguk") is not None:
            L.append(f"{a._tarih(h['gun'][0])} – {a._tarih(h['gun'][1])} haftasında İstanbul'un üstüne soğuk ulaşma olasılığı {olasilik_soz(h['olasilik']['soguk'])}; kış mevsiminin olağan sıklığı {olasilik_soz(sinama()['kalibre']['soguk/8-14']['siklik'])}. Bu, kar olasılığı değildir.")
        if iz:
            L.append(f"O hafta yine de izleniyor: düzen {_kes(iz['duzen'])}, soğuğun İstanbul üstüne ulaşması {_kes(iz['yol']['ulasan'])} üyede var.")
            L.append(_kar_ozet(iz_kar or {}))
    L.append(f"Üye payı olasılık değildir. {BECERI}")
    return L


def izlenen(K: dict, W: list[dict]) -> dict | None:
    """Sistem yokken: 8–14. günde bir kurumun en az beşte bir üyesinde soğuk İstanbul üstüne ulaşıyorsa o hafta ayrıca açıklanır. Sistem ya da uyarı değildir, kimlik ve geçmiş almaz."""
    h = W[1]
    if any(n and k / n >= .2 for k, n in h["soguk"].values()):
        s = sistem(K, {"id": None, "ilk": h["gun"][0], "son": h["gun"][1], "vade": [8, 14]}) | {"izlenen": True}
        return s if s["yol"] else None


AILE_YOK = "öbür model ailesi bu analizde yok"
HARITA_AYRI = " Haritadaki işaretler"                                    # ayrışma sözünün sonundaki harita notu


def tek_aile(K: dict, s: dict, A: dict) -> dict | None:
    """İşareti yalnız bir model ailesi gösteriyorsa {"ad", "oteki": öbür ailenin durumu}; sessiz izlenir. A: 7F'nin aile kararları.

    7F tek günlere ve kendi normaline bakar; buradaki düzen payı öbür kurumda daha azsa karar geçerlidir, değilse iki ölçü ayrışıyor demektir ve "yalnız" denmez."""
    V = [k for k, v in A.items() if v["hal"] == "gösteriyor"]
    if len(V) != 1:
        return None
    k, o = V[0], {"gefs": "ifs", "ifs": "gefs"}[V[0]]
    P = {}
    for ad, (x, n) in s.get("duzen", {}).items():
        P.setdefault(al.AILE[ad], []).append(x / n)
    p, q = (float(np.mean(P[al.AILE[x]])) if al.AILE[x] in P else None for x in (k, o))
    if q is not None and q >= (p if p is not None else .5):
        return None
    hal = A.get(o, {}).get("hal")
    return {"ad": {"ifs": "ECMWF", "gefs": "GEFS"}[k], "oteki": {"göstermiyor": "öbür model ailesi göstermiyor", "ölçemiyor": "öbür model ailesi bu günleri ölçemiyor"}.get(hal, AILE_YOK)}


def analiz(A7: dict | None, G: dict | None, K: dict, H: dict | None = None, gem: dict | None = None) -> tuple[dict, dict]:
    """A7: aynı günün 7F raporu (`motor7f.analiz`), G: sabah raporunun girdisi, K: `alan7g` kaydı, H: önceki 7G hafızası, gem: `alan7g.gem_olcu`."""
    if A7 and A7["gun"] != K["bilgi"]["gun"]:
        raise ValueError("7F raporu ile 7G alanı ayrı günlerin")
    S = [sistem(K, s) for s in (A7 or {}).get("sistemler", [])]
    aile = {s["id"]: s.get("aileler") or {} for s in (A7 or {}).get("sistemler", [])}
    for s in S:
        s["gem"] = gem_pay(gem, *s["pencere"])
        s["tek"] = tek_aile(K, s, aile[s["id"]])
    kar = {s["id"]: _yerel(G, s["ilk"], min(s["son"], a.kaydir(K["bilgi"]["gun"], sn.UFUK))) for s in S}
    enk = {i: round(max((v["donem"] or v["en"])[0] / (v["donem"] or v["en"])[1] for v in q.values()), 3) if q else None for i, q in kar.items()}
    H2 = ilerlet(H, K, S, enk)
    W = haftalar(K, gem)
    B = [sistem_bolumu(K, s, H2["sistem"].get(str(s["id"]), []), kar[s["id"]], W) for s in S]
    iz = None if any(s["yol"] for s in S) else izlenen(K, W)
    iz_kar = _yerel(G, iz["ilk"], iz["son"]) if iz else None
    if iz:
        iz["gem"] = gem_pay(gem, iz["ilk"], iz["son"])
        B.append(sistem_bolumu(K, iz, [], iz_kar, W))
    B += [haftalik_bolum(K, W), baglam_bolumu(A7), basari_bolumu(), sinir_bolumu(K)]
    A = {"sema": SEMA, "gun": K["bilgi"]["gun"], "kesim": K["bilgi"]["kesim"], "ozet": ozet(K, S, W, kar, iz, iz_kar), "bolum": B, "sistemler": S, "izlenen": iz, "haftalar": W, "kar": {str(k): v for k, v in kar.items()}}
    from . import ekran7h
    return A | {"ekran": ekran7h.ekran(A, A7, G, K, H, H2, iz_kar)}, H2


def belge(A: dict, uretim: str) -> dict:
    """Uygulamadaki 35 günlük deneme raporunun belge biçimi: {sema, gun, uretim, kesim, tam, ozet, bolum: [{ad, satir}], gecmis}."""
    return {"sema": 1, "gun": A["gun"], "uretim": uretim, "kesim": A["kesim"], "tam": True, "ozet": A["ozet"], "bolum": A["bolum"], "ekran": A.get("ekran"), "gecmis": {"n": max((len(b) for b in A.get("gecmis_n", [])), default=0), "ilk": None}}


def metin(A: dict) -> str:
    L = [f"35 GÜN ATMOSFER ANALİZİ · 7G deneme · {a._tarih(A['gun'])} {A['gun'][:4]}", "", "ÖZET", *A["ozet"]]
    for b in A["bolum"]:
        L += ["", b["ad"], *(x if x.startswith("— ") else f"• {x}" for x in b["satir"])]
    return "\n".join(L)
