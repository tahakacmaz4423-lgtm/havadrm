"""7G: sistemin üyelerde nasıl geliştiği. Sistemi `senaryo7f` bulur ve `hafiza7f` izler; burada her üyenin soğuğu gerçek rüzgârla izlenir (`fizik7g`), gruplar karşılaştırılır.

Üç sonuç ayrı tutulur: atmosfer düzeni kuruluyor mu, soğuk Türkiye'ye ve İstanbul'a ulaşıyor mu, İstanbul'da kar yağıyor mu. Biri öbürünün yerine yazılmaz.
Rota iki ayrı fizik kanıtı uyuşmadıkça adlandırılmaz; "karma" ve "belirsiz" kendi başına sonuçtur, en yakın senaryoya dağıtılmaz. Üye payı olasılık değildir.
Kurum içinde ürünler ortalanır (IFS ve AIFS tek oy), kurumlar eşit ağırlıklıdır; üyeler toplanmaz.
"""
from __future__ import annotations

import numpy as np

from . import akis, alan7g as al, analiz35 as a, fizik7g as f

EN_AZ = 3
UFUK = 17                                                                 # gün: `senaryo7f.SENARYO_UFUK` ile aynı; sonrasında üye yolu yazılmaz
ONCU_GUN = 3                                                              # gün: ayrışmanın öncesine bakılan süre
P_SINIR = .004                                                            # on üç ölçüye birden bakılıyor: 0,05 / 13
AD = {
    "karadeniz": "Soğuk Karadeniz üzerinden, kuzeyden ulaşıyor",
    "balkan": "Soğuk Balkanlar üzerinden ulaşıyor",
    "karma": "Soğuk karma yoldan ulaşıyor: kanıtlar hem Balkanlar'ı hem Karadeniz'i gösteriyor",
    "belirsiz": "Soğuk ulaşıyor, yolu ayırt edilemiyor",
    "suruyor": "Soğuk dönem başında zaten İstanbul'un üstünde",
    "balkanda": "Soğuk Balkanlar'da kalıyor, İstanbul'a ulaşmıyor",
    "italya": "Soğuk İtalya'ya iniyor, İstanbul'a ulaşmıyor",
    "dogu": "Soğuk Karadeniz'in doğusu ve Kafkasya'ya kayıyor, İstanbul'a ulaşmıyor",
    "daginik": "Soğuk birden çok yere iniyor, İstanbul'a ulaşmıyor",
    "yok": "Çevreye belirgin soğuk inmiyor",
}
ULASAN = ("karadeniz", "balkan", "karma", "belirsiz", "suruyor")
ADLI = ("karadeniz", "balkan", "balkanda", "italya", "dogu", "daginik", "yok")       # ana senaryo olabilenler
# öncü ölçü → (açıklama, birim, artınca, azalınca)
ONCU = {
    "blok_atlantik": ("Atlantik'te en az 5 gün süren blokaj", "üye payı", "blokajın kurulması", "blokajın kurulmaması"),
    "blok_avrupa": ("Avrupa'da en az 5 gün süren blokaj", "üye payı", "blokajın kurulması", "blokajın kurulmaması"),
    "blok_ural": ("Ural'da en az 5 gün süren blokaj", "üye payı", "blokajın kurulması", "blokajın kurulmaması"),
    "sirt_guc": ("Batı Avrupa–Britanya sırtının gücü", "m", "sırtın güçlenmesi", "sırtın zayıflaması"),
    "sirt_yer": ("Batı Avrupa–Britanya sırtının yeri", "° boylam", "sırtın doğuya kayması", "sırtın batıda kalması"),
    "sirt_egim": ("sırtın yönelimi (artı: kuzeydoğu–güneybatı)", "°/° enlem", "sırtın kuzeydoğuya yatması", "sırtın dikleşmesi ya da kuzeybatıya yatması"),
    "oluk_guc": ("Akdeniz–Balkan oluğunun derinliği", "m", "oluğun derinleşmesi", "oluğun sığ kalması"),
    "oluk_yer": ("oluğun yeri", "° boylam", "oluğun doğuya kayması", "oluğun batıda kalması"),
    "oluk_egim": ("oluğun yönelimi (artı: kuzeydoğu–güneybatı)", "°/° enlem", "oluğun kuzeydoğu–güneybatı uzanması", "oluğun kuzeybatı–güneydoğu uzanması"),
    "oluk_degisim": ("oluğun günlük derinleşmesi", "m/gün", "oluğun hızla derinleşmesi", "oluğun dolması"),
    "jet_kuzey": ("kuzey jet kolunun hızı", "m/s", "kuzey kolun hızlanması", "kuzey kolun yavaşlaması"),
    "jet_guney": ("güney jet kolunun hızı", "m/s", "güney kolun hızlanması", "güney kolun yavaşlaması"),
    "jet_tr": ("Türkiye boylamlarında jetin yeri", "° enlem", "jetin kuzeye çekilmesi", "jetin güneye inmesi"),
}


def aileler(K: dict) -> dict[str, list[str]]:
    out: dict = {}
    for ad in K["bilgi"]["urun"]:
        out.setdefault(al.AILE[ad], []).append(ad)
    return out


def denk(K: dict, X: dict[str, float]) -> float:
    """Ürün değerleri → kurum içi ortalama → kurumların eşit ağırlıklı ortalaması."""
    return float(np.mean([np.mean([X[ad] for ad in L if ad in X]) for L in aileler(K).values() if any(ad in X for ad in L)]))


def pencere(K: dict, ad: str, ilk: str, son: str) -> np.ndarray | None:
    """Ürünün [ilk, son] günlerinin sıraları; ilk gün yoksa ya da üç günden azı varsa None."""
    G = K["bilgi"]["urun"][ad]["gun"]
    i = [G.index(g) for g in a.gunler(ilk, son) if g in G]
    return np.array(i) if len(i) >= 3 and ilk in G else None


def yol(M: dict, m: int, w: np.ndarray) -> dict:
    """Bir üyenin dönemdeki yolu. {"tur", "varis": gün sırası | None, "kanit", "kapi", "en_soguk"}; ölçülemeyen üye tur None."""
    ist = M["ist"][m]
    if not np.isfinite(ist[w]).all():
        return {"tur": None}
    v = [k for k in w if k >= 1 and np.isfinite(ist[k - 1]) and ist[k] <= -f.SD < ist[k - 1]]
    r = {"tur": None, "varis": None, "kanit": None, "kapi": [], "en_soguk": float(ist[w].min())}
    if "iz" not in M:                                                    # rüzgârı olmayan ürün: yalnız ulaştı mı
        return r | {"tur": "belirsiz" if v else "suruyor" if ist[w[0]] <= -f.SD else "olculemedi", "varis": v[0] if v else None}
    r["kapi"] = f.cevre_kapi(M, m, slice(w[0], w[-1] + 1))
    if ist[w[0]] <= -f.SD and w[0] not in v:
        return r | {"tur": "suruyor"}
    if v:
        E = f.kanitlar(M, m, int(v[0]), M["iz"][m])
        return r | {"tur": f.rota(E), "varis": int(v[0]), "kanit": E}
    k = set(r["kapi"])
    dogu = k & {"karadeniz", "kafkasya"}
    return r | {"tur": "yok" if not k else "italya" if k == {"italya"} else "balkanda" if "balkan" in k and not dogu else "dogu" if dogu and not k - dogu else "daginik"}


def gruplar(K: dict, ilk: str, son: str) -> dict:
    """{ürün: {"n", "gun", "uye": {no: yol}, "tur": {tür: [no]}, "eksik": [no]}}; dönemin başını ya da en az üç gününü kapsamayan ürün {"neden"}."""
    out = {}
    for ad, b in K["bilgi"]["urun"].items():
        w = pencere(K, ad, ilk, son)
        if w is None:
            out[ad] = {"neden": f"koşu {a._tarih(b['gun'][0])}–{a._tarih(b['gun'][-1])} arasını kapsıyor"}
            continue
        M = al.urun(K, ad)
        U = {no: yol(M, i, w) for i, no in enumerate(b["uye"])}
        T: dict = {}
        for no, u in U.items():
            T.setdefault(u["tur"], []).append(no)
        out[ad] = {"n": len(U) - len(T.get(None, [])), "gun": [b["gun"][w[0]], b["gun"][w[-1]]], "w": w, "uye": U, "tur": {t: L for t, L in T.items() if t}, "eksik": T.get(None, [])}
        if out[ad]["n"] < len(U) / 2:
            out[ad] = {"neden": "üyelerin yarısından çoğu ölçülemedi"}
    return out


def _fark_hatasi(K: dict, A: dict, B: dict) -> float:
    """İki grubun kurumlar eşit ağırlıklı payları arasındaki farkın standart hatası. Aynı kurumun ürünleri tam bağlı sayılır (aynı başlangıç bozulmaları)."""
    V = []
    for L in aileler(K).values():
        s = [((p + q - (p - q) ** 2) / n) ** .5 for ad in L if ad in A and ad in B for n in [A[ad][1]] for p, q in [(A[ad][0] / n, B[ad][0] / n)]]
        if s:
            V.append(np.mean(s) ** 2)
    return float(np.sum(V) ** .5 / len(V))


def senaryolar(K: dict, R: dict) -> dict:
    """{"ulasan": {ürün: [k, n]}, "ulasan_pay", "L": [{tur, ad, uye: {ürün: [k, n]}, pay}] büyükten küçüğe, "ana": tür | None, "neden", "kucuk"}.

    Ana senaryo ancak adlı ve en kalabalık grupsa ve ikinciden, iki payın örnekleme oynamasından çok ayrılıyorsa vardır."""
    V = {ad: r for ad, r in R.items() if "neden" not in r}
    say = lambda t: {ad: [len(r["tur"].get(t, [])), r["n"]] for ad, r in V.items() if K["bilgi"]["urun"][ad]["ruzgar"] or t in ("suruyor",)}
    ul = {ad: [sum(len(r["tur"].get(t, [])) for t in ULASAN), r["n"]] for ad, r in V.items()}
    pay = lambda S: denk(K, {ad: k / n for ad, (k, n) in S.items()}) if S else 0.0
    L = sorted(({"tur": t, "ad": AD[t], "uye": say(t), "pay": round(pay(say(t)), 3)} for t in AD), key=lambda s: -s["pay"])
    buyuk = [s for s in L if any(k >= max(EN_AZ, a.FARK * n) for k, n in s["uye"].values())]
    out = {"ulasan": ul, "ulasan_pay": round(pay(ul), 3) if ul else None, "L": buyuk, "kucuk": {s["tur"]: {ad: k for ad, (k, _) in s["uye"].items()} for s in L if s not in buyuk and s["pay"] > 0}, "ana": None, "neden": ""}
    if not buyuk:
        return out | {"neden": "hiçbir gelişim senaryo sayılacak kadar üyede yok"}
    b = buyuk[0]
    if b["tur"] not in ADLI:
        return out | {"neden": f"en kalabalık grup tek bir yola bağlanamıyor ({b['ad'][0].lower() + b['ad'][1:]})"}
    if len(buyuk) > 1:
        if b["pay"] - buyuk[1]["pay"] < 2 * _fark_hatasi(K, b["uye"], buyuk[1]["uye"]):
            return out | {"neden": "en kalabalık iki grup birbirinden ayrılmıyor"}
    return out | {"ana": b["tur"]}


# --- ayrışma ------------------------------------------------------------------------------------------------

def oncu_bitis(K: dict, R: dict) -> str:
    """Öncü pencerenin son günü: soğuk hangi üründe en erken geliyorsa onda varışların ilk %10'unun tamamlandığı gün. Varış yoksa dönemin ilk günü. İki grup da aynı günlerde ölçülür."""
    V = []
    for ad, r in R.items():
        if "neden" not in r:
            v = sorted(u["varis"] for u in r.get("uye", {}).values() if u.get("varis") is not None)
            V += [K["bilgi"]["urun"][ad]["gun"][v[int(.1 * (len(v) - 1))]]] if len(v) >= EN_AZ else []
    ilk = min(K["bilgi"]["urun"][ad]["gun"][int(r["w"][0])] for ad, r in R.items() if "neden" not in r)
    return max(min(V), ilk) if V else ilk


def oncu(K: dict, ad: str, bitis: str) -> dict[str, np.ndarray]:
    """`bitis` günü ve önceki `ONCU_GUN` günün üye ölçüleri, {ölçü: [üye]}. Blokaj, bu günlere değen kalıcı olaydır."""
    M = al.urun(K, ad)
    son = K["bilgi"]["urun"][ad]["gun"].index(bitis)
    g = np.arange(max(son - ONCU_GUN, 0), son + 1)
    with np.errstate(all="ignore"):
        ort = lambda k, j=None: np.nanmean((M[k] if j is None else M[k][..., j])[:, g], 1) if k in M else None
        X = {k: ort(k) for k in ("sirt_guc", "sirt_yer", "sirt_egim", "oluk_guc", "oluk_yer", "oluk_egim", "oluk_degisim")}
        X |= {"jet_kuzey": ort("jet_kuzey", 1), "jet_guney": ort("jet_guney", 1), "jet_tr": ort("jet_turkiye", 0)}
    for b, (x, y) in al.KUSAK.items():
        X[f"blok_{b}"] = np.array([float(any(e["ilk"] <= g[-1] and e["son"] >= g[0] and any(x <= q <= y for q in e["yer"]) for e in f.blok_olaylari(B))) for B in M["tm"]])
    return {k: v for k, v in X.items() if v is not None}


def _sinama(P: list[tuple[np.ndarray, np.ndarray]], tekrar: int = 2000) -> tuple[float, float]:
    """Ürün içi iki grubun ortalama farkı (ortak oynamaya bölünmüş, ürünlerce ağırlıklı) ve grupları ürün içinde karıştırarak bulunan p."""
    w = np.array([len(x) * len(y) / (len(x) + len(y)) for x, y in P])
    D, S = [], []
    r = np.random.default_rng(7)
    for x, y in P:
        z = np.concatenate([x, y])
        s = max(z.std(), 1e-6)
        ix = np.argsort(r.random((tekrar, len(z))), 1)[:, :len(x)]
        t = z[ix].sum(1)
        D.append((x.mean() - y.mean()) / s)
        S.append((t / len(x) - (z.sum() - t) / len(y)) / s)
    d, q = (w @ np.array(D)) / w.sum(), (w @ np.array(S)) / w.sum()
    return float(d), float((np.abs(q) >= abs(d) - 1e-12).mean() + 1 / tekrar)


def _ayri(K: dict, R: dict, A, B) -> dict[str, tuple[list, list]]:
    """{ürün: (A sıraları, B sıraları)}: iki grupta da en az `EN_AZ` üyesi olan ürünler."""
    out = {}
    for ad, r in R.items():
        if "neden" in r or not K["bilgi"]["urun"][ad]["ruzgar"]:
            continue
        no = K["bilgi"]["urun"][ad]["uye"]
        x, y = ([no.index(m) for t in T for m in r["tur"].get(t, [])] for T in (A, B))
        if min(len(x), len(y)) >= EN_AZ:
            out[ad] = (x, y)
    return out


def karsilastir(K: dict, R: dict, A: tuple, B: tuple) -> dict:
    """İki üye grubunu ayıran öncü ölçüler ve ilk ayrıştıkları bölge.

    Ölçü ancak iki kuralı birden geçerse "ayırıyor" sayılır: ürün içi karıştırmada p ≤ `P_SINIR` ve farkın işareti ölçülebilen bütün ürünlerde aynı. Eşlik eder, nedeni kanıtlamaz."""
    S = _ayri(K, R, A, B)
    if not S:
        return {"neden": "iki grubun ikisi de yeterli üyeyle aynı üründe yok", "olcu": [], "yer": None}
    bitis = oncu_bitis(K, R)
    S = {ad: q for ad, q in S.items() if bitis in K["bilgi"]["urun"][ad]["gun"]}
    X = {ad: oncu(K, ad, bitis) for ad in S}
    L = []
    for k in ONCU:
        P = {}
        for ad, (x, y) in S.items():
            if k in X[ad]:
                u, v = (X[ad][k][i][np.isfinite(X[ad][k][i])] for i in (x, y))
                if min(len(u), len(v)) >= EN_AZ and np.concatenate([u, v]).std() > 0:
                    P[ad] = (u, v)
        if not P:
            continue
        d, p = _sinama(list(P.values()))
        L.append({"k": k, "fark": round(d, 2), "p": round(p, 3), "deger": {ad: [round(float(np.median(q) if "blok" not in k else q.mean()), 2) for q in uv] for ad, uv in P.items()}, "ayni_yon": len({np.sign(u.mean() - v.mean()) for u, v in P.values()}) == 1})
    out = {"n": {ad: [len(x), len(y)] for ad, (x, y) in S.items()}, "olcu": sorted([o for o in L if o["p"] <= P_SINIR and o["ayni_yon"]], key=lambda o: -abs(o["fark"])), "bakilan": len(L), "bitis": bitis, "yer": None}
    # bölge: öncü pencerede farkın bir oynamayı geçtiği ilk gün ve yer
    en = None
    for o in range(-ONCU_GUN, 1):
        for h, ad_h, c in (("h_z", "500 hPa yüksekliği", 1), ("h_t", "850 hPa sıcaklığı", 10)):
            D, W = [], []
            for ad, (x, y) in S.items():
                H, i = K[f"{ad}.{h}"], K["bilgi"]["urun"][ad]["gun"].index(bitis) + o
                if not 0 <= i < H.shape[1]:
                    continue
                q = np.where(H[:, i] == -32768, np.nan, H[:, i] / c)
                D.append((q[x].mean(0) - q[y].mean(0)) / np.maximum(q[x + y].std(0), 1e-6))
                W.append(len(x) * len(y) / (len(x) + len(y)))
            if not D or not np.isfinite(d := np.average(D, axis=0, weights=W)).any():
                continue
            d = np.where(np.isfinite(d), d, 0)
            j, i = np.unravel_index(np.abs(d).argmax(), d.shape)
            z = abs(d[j, i]) * sum(W) ** .5                               # ölçeği kabaca standart hata: çok nokta arandığı için sınır yüksek tutulur
            if z >= 5 and abs(d[j, i]) >= 1 and (en is None or o == en["o"] and abs(d[j, i]) > abs(en["d"])):
                la, lo = float(al.HARITA[0][j]), float(al.HARITA[1][i])
                en = {"o": o, "d": round(float(d[j, i]), 2), "alan": ad_h, "la": la, "lo": lo, "yer": yer_adi(la, lo)}
    out["yer"] = en
    return out


def yer_adi(la: float, lo: float) -> str:
    if lo < -12:
        return "Grönland çevresi" if la >= 60 and lo < -30 else "Kuzey Atlantik" if la >= 45 else "Atlantik'in ortası"
    return akis.yer(la, lo)


def modeller(K: dict, ilk: str, son: str) -> list[dict]:
    """Ürün çiftlerinin ortalamaları dönemde en çok nerede ayrılıyor: [{cift, gun, alan, yer, fark, birim, z}]; ayrılık iki ortalamanın hatasını ve yarım oynamayı geçmiyorsa yazılmaz."""
    AD_ = [ad for ad in K["bilgi"]["urun"]]
    out = []
    for i, x in enumerate(AD_):
        for y in AD_[i + 1:]:
            en = None
            for g in a.gunler(ilk, son):
                gx, gy = K["bilgi"]["urun"][x]["gun"], K["bilgi"]["urun"][y]["gun"]
                for h, ad_h, c, b in (("h_z", "500 hPa yüksekliği", 1, "m"), ("h_t", "850 hPa sıcaklığı", 10, "°C")):
                    if g not in gx or g not in gy or gx.index(g) >= K[f"{x}.{h}"].shape[1] or gy.index(g) >= K[f"{y}.{h}"].shape[1]:
                        continue
                    p, q = (np.where((v := K[f"{u}.{h}"][:, G.index(g)]) == -32768, np.nan, v / c) for u, G in ((x, gx), (y, gy)))
                    s = np.sqrt((np.nanvar(p, 0) + np.nanvar(q, 0)) / 2)
                    d = np.nanmean(p, 0) - np.nanmean(q, 0)
                    z = np.abs(d) / np.maximum(s, 1e-6)
                    z = np.where(al.HARITA[0][:, None] >= 30, z, 0)
                    j, k = np.unravel_index(np.nan_to_num(z).argmax(), z.shape)
                    if np.isfinite(z[j, k]) and z[j, k] >= max(.5, 4 * (1 / len(p) + 1 / len(q)) ** .5) and (en is None or z[j, k] > en["z"]):
                        la, lo = float(al.HARITA[0][j]), float(al.HARITA[1][k])
                        en = {"cift": [x, y], "gun": g, "alan": ad_h, "la": la, "lo": lo, "yer": yer_adi(la, lo), "fark": round(float(d[j, k]), 1), "birim": b, "z": round(float(z[j, k]), 2)}
            if en:
                out.append(en)
    return out


# --- olaylar ------------------------------------------------------------------------------------------------

def blokajlar(K: dict, ilk: str, son: str) -> dict:
    """{ürün: {kuşak: {"n": [üye, toplam], "sure": ortanca gün, "yer": ortanca boylam, "hareket": ortanca derece/gün}}}: döneme ya da öncesindeki 3 güne değen, en az 5 gün süren olaylar."""
    out = {}
    for ad, b in K["bilgi"]["urun"].items():
        G = [i for i, g in enumerate(b["gun"]) if a.kaydir(ilk, -ONCU_GUN) <= g <= son]
        if len(G) < 3:
            continue
        r = {}
        E = [f.blok_olaylari(B) for B in K[f"{ad}.tm"]]
        for k, (x, y) in al.KUSAK.items():
            S = [[e for e in L if e["ilk"] <= G[-1] and e["son"] >= G[0] and x <= np.mean(e["yer"]) <= y] for L in E]
            U = [max(L, key=lambda e: e["son"] - e["ilk"]) for L in S if L]
            if len(U) >= EN_AZ:
                r[k] = {"n": [len(U), len(E)], "sure": int(np.median([e["son"] - e["ilk"] + 1 for e in U])), "yer": round(float(np.median([np.mean(e["yer"]) for e in U])), 0), "hareket": round(float(np.median([e["hareket"] for e in U])), 1)}
        out[ad] = r
    return out


def jetler(K: dict, ilk: str, son: str) -> dict:
    """{ürün: {"hpa", "kuzey": [enlem, m/s] | None, "guney": ..., "turkiye": ...}}: dönemin üye ve gün ortancaları; üye-günlerin yarısından azında ayrı bir kol varsa None."""
    out = {}
    for ad, b in K["bilgi"]["urun"].items():
        G = [i for i, g in enumerate(b["gun"]) if ilk <= g <= son]
        if f"{ad}.jet_guney" in K and G:
            out[ad] = {"hpa": b["jet_hpa"]} | {k: ([round(float(x), 1) for x in np.nanmedian(q, (0, 1))] if np.isfinite(q[..., 0]).mean() >= .5 else None) for k in ("kuzey", "guney", "turkiye") for q in [K[f"{ad}.jet_{k}"][:, G]]}
    return out


def turkiye(K: dict, ilk: str, son: str) -> dict:
    """{ürün: {bölge: [soğuğun ulaştığı üye, n]}}: dönemin en az bir gününde 850 hPa sapması ≤ −1 oynama. Yer sıcaklığı değildir."""
    out = {}
    for ad, b in K["bilgi"]["urun"].items():
        G = [i for i, g in enumerate(b["gun"]) if ilk <= g <= son]
        if len(G) >= 3 and b["gun"][0] <= ilk:
            M = {"İstanbul": K[f"{ad}.ist"]} | {t: K[f"{ad}.tr_{k}"] for k, t in (("bati", "Batı"), ("ic", "İç Anadolu"), ("dogu", "Doğu"), ("guney", "Güney"))}
            out[ad] = {t: [int((x[:, G] <= -f.SD).any(1).sum()), int(np.isfinite(x[:, G]).all(1).sum())] for t, x in M.items()}
    return out
