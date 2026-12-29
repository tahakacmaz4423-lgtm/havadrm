"""7F: senaryo hafızası. Her sisteme kalıcı kimlik verir ve her sabahı bir önceki kayıtla karşılaştırır. Ağ, saat, disk yok: kayıt sözlük olarak girer, yenisi döner.

Aynı sistem sayılmak için üç koşul birlikte aranır: dönemlerin kısa olanının en az yarısı ortak, başlangıç ya da zirve en çok `aile.KAYMA` gün kaymış, iki sabahın alan deseninin
ilişkisi en az `aile.BENZER` (`sistem_takip` ile aynı sınırlar). Tutmazsa eşleşmez: yeni olay yeni kimlik alır, eskisine yapay süreklilik yazılmaz.

  görüldü      bugün eşleşti
  ölçülemedi   dönemin günleri bugünkü kayıtta yok ya da sistemi gösteren aile bugün eksik; zayıflama sayılmaz, kaçan sayacı ilerlemez
  görülmedi    aynı günler ölçüldü, ölçüt geçilmedi; art arda iki kez olursa kapanır (`sistem_takip.KACAN`)
  son günü     geriye tek gün kaldı; ölçüt art arda iki gün istediği için yeniden sınanamaz, zayıflama sayılmaz
  birleşti     dönemi bugünkü daha uzun bir sistemin içinde kaldı; iki kimlik tek sisteme yazılmaz, bağı kaydedilir
  ayrıldı      dün tek dönemdi, bugün araya ölçütü geçmeyen günler girdi: bir parça kimliği sürdürür, öteki yeni kimlik alır ve nereden ayrıldığı yazılır
  kapandı      14 gün içinde aynı tarih ve desenle dönerse aynı kimlikle, "yeniden ortaya çıktı" notuyla sürer
  geçti        son günü bugünden önce
"""
from __future__ import annotations

import copy

import numpy as np

from . import aile, alan7f as al, analiz35 as a, senaryo7f as sn, sentez35
from .sistem_takip import GERI, KACAN, SAKLA

SEMA = "hafiza7f/1"
ORTAK = .5
# dönemin aynı günlerinde iki sabah arasında karşılaştırılan ölçüler: ad → (açıklama, birim)
OLCU = {k: v for k, v in sn.ONCU.items()} | {"jet": ("jet vekili 50° kuzeyin kuzeyinde", "üye payı"), "eksen": ("42,5° kuzeyde oluk ekseninin boylamı", "°")}
bos = lambda: {"sema": SEMA, "gun": None, "sira": 0, "sistem": [], "dun": None}


def gozlem(K: dict) -> dict:
    """Yarın karşılaştırmak için bugünün özeti: {aile: {"kosu", "n", "gun": {gün: {ölçü: [ortalama, sd, n]}}}}."""
    out = {}
    for ad in sn.aileler(K):
        B = K["bilgi"]["urun"][ad]
        X = {k: sn.oncu(K, ad, k) for k in sn.ONCU} | {"jet": sn.jet_kuzey(K, ad), "eksen": K[f"{ad}_eksen"][:, :, 0].astype(float)}
        G = {}
        for g, i in sn._ix(K, ad).items():
            if g < K["bilgi"]["gun"]:
                continue
            G[g] = {}
            for k, x in X.items():
                v = x[:, i][np.isfinite(x[:, i])]
                if len(v) >= sentez35.HATA_KAT * sn.EN_AZ:
                    G[g][k] = [round(float(v.mean()), 2), round(float(v.std(ddof=1)), 2), len(v)]
        out[ad] = {"kosu": B["kosu"], "n": len(B["uye"]), "gun": G}
    return out


def _iliski(x, y) -> float:
    return 0.0 if x is None or y is None or len(x) != len(y) else float(np.corrcoef(x, y)[0, 1])


_fark = lambda x, y: (a.g(x) - a.g(y)).days


def _aday(o: dict, s: dict, bugun: str) -> tuple | None:
    """Kayıttaki sistem ile bugünkü sistem aynı olabilir mi → (ilişki, ortak gün); değilse None. Başı geçmişte kalan dönem bugünden başlatılıp karşılaştırılır."""
    ilk = max(o["ilk"], bugun)
    if o["son"] < ilk:
        return None
    n = a.ortak(ilk, o["son"], s["ilk"], s["son"])
    kisa = min(len(a.gunler(ilk, o["son"])), len(a.gunler(s["ilk"], s["son"])))
    if n < ORTAK * kisa or min(abs(_fark(s["ilk"], ilk)), abs(_fark(s["zirve"], o["zirve"]))) > aile.KAYMA:
        return None
    r = _iliski(o.get("desen"), s.get("desen"))
    return (round(r, 2), n) if r >= aile.BENZER else None


def destek(P: dict, ilk: str, son: str) -> dict:
    """{aile: {"pay": en güçlü göstergenin dönem ortalaması, "gun": ölçülen gün, "n"}}; hiç ölçmeyen aile yok."""
    out = {}
    for ad, X in P.items():
        G = [g for g in a.gunler(ilk, son) if g in X]
        if G:
            m = {k: float(np.mean([X[g][k][0] / X[g][k][1] for g in G])) for k in sn.GOSTERGE}
            out[ad] = {"pay": {k: round(v, 3) for k, v in m.items()}, "gun": [G[0], G[-1]], "gun_say": len(G), "n": X[G[0]]["balkan"][1]}
    return out


def degisim(o: dict, P: dict, dun_P: dict | None) -> dict:
    """Kayıttaki dönemin aynı geçerli günlerinde dünkü ve bugünkü üye payı, aile aile: {aile: {gösterge: [dün, bugün, söz]} ya da {"neden"}}. Üyeler eşleştirilmez."""
    out = {}
    for ad in al.AILE:
        X, Y = (dun_P or {}).get(ad) or {}, P.get(ad) or {}
        G = [g for g in a.gunler(o["ilk"], o["son"]) if g in X and g in Y]
        if not X or not Y or not G:
            out[ad] = {"neden": "dünkü kayıt yok" if not X else "bugün alınamadı" if not Y else "ortak gün yok"}
            continue
        n, k = X[G[0]]["balkan"][1], Y[G[0]]["balkan"][1]
        r = {"gun": [G[0], G[-1]], "gun_say": len(G)}
        for q in sn.GOSTERGE:
            x, y = (float(np.mean([Z[g][q][0] / Z[g][q][1] for g in G])) for Z in (X, Y))
            m = (x + y) / 2
            esik = max(a.FARK, sentez35.HATA_KAT * (m * (1 - m) * (1 / n + 1 / k)) ** .5)
            r[q] = [round(x, 3), round(y, 3), "arttı" if y - x >= esik else "azaldı" if x - y >= esik else "benzer"]
        out[ad] = r
    return out


def nedenler(o: dict, bugun: dict, dun: dict | None) -> dict:
    """Aynı geçerli günlerde (dönem ve öncesindeki iki gün) öncü ölçülerin değişimi: {ölçü: {aile: [dün, bugün, hata]}}; farkı hatasının iki katını geçenler."""
    out: dict[str, dict] = {}
    for ad, Y in bugun.items():
        X = (dun or {}).get(ad)
        if not X or X["kosu"] == Y["kosu"]:
            continue
        G = [g for g in a.gunler(a.kaydir(o["ilk"], -2), o["son"]) if g in X["gun"] and g in Y["gun"]]
        for k in OLCU:
            V = [(X["gun"][g][k], Y["gun"][g][k]) for g in G if k in X["gun"][g] and k in Y["gun"][g]]
            if len(V) < 2:
                continue
            x, y = (float(np.mean([v[i][0] for v in V])) for i in (0, 1))
            h = float(np.mean([(v[0][1] ** 2 / v[0][2] + v[1][1] ** 2 / v[1][2]) ** .5 for v in V]))          # günler bağımsız sayılmaz: hata küçültülmez
            if h > 0 and abs(y - x) >= sentez35.HATA_KAT * h:
                out.setdefault(k, {})[ad] = [round(x, 2), round(y, 2), round(h, 2)]
    return out


def _iz(s: dict, gun: str, K: dict) -> dict:
    return {"gun": gun, "kosu": {ad: u["kosu"] for ad, u in K["bilgi"]["urun"].items()}, "ilk": s["ilk"], "son": s["son"], "zirve": s["zirve"], "aile": {ad: v["hal"] for ad, v in s["aileler"].items()},
            "destek": s["destek"], "senaryo": s.get("senaryo")}


def _yaz(o: dict, s: dict, gun: str, K: dict) -> None:
    if s["ilk"] == gun and o["ilk"] < gun:                     # başlangıcı geçmişte kalan dönem: ilk gün korunur, bugünden başlamış sayılmaz
        s = s | {"ilk": o["ilk"]}
    o |= {k: s[k] for k in ("ilk", "son", "zirve", "desen", "gosterge")} | {"kacan": 0, "durum": "açık"}
    o["iz"].append(_iz(s, gun, K))


def _senaryo_gecisi(o: dict) -> str | None:
    """Son iki eşleşmede öne geçen senaryo değiştiyse adı. Ana senaryosu seçilmeyen sabah geçiş üretmez."""
    L = [x["senaryo"] for x in o["iz"][-2:]]
    if len(L) == 2 and all(L) and L[0]["ana"] and L[1]["ana"] and L[0]["ana"] != L[1]["ana"]:
        return f"{sn.TUR[L[0]['ana']]} → {sn.TUR[L[1]['ana']]}"
    return None


def _ayni_gun(K: dict, o: dict) -> float:
    """Kayıttaki dönemin bugünden sonraki günlerinde, bugünkü koşunun aynı günler için verdiği desenle ilişki."""
    return _iliski(o.get("desen"), sn.desen(K, max(o["ilk"], K["bilgi"]["gun"]), o["son"]))


def ilerlet(H: dict | None, K: dict, S: list[dict], P: dict) -> tuple[dict, list[dict]]:
    """(yeni kayıt, bugünün değişim satırları). S: `senaryo7f.sistemler`, her birinde `desen`, `destek`, `senaryo` dolu. Aynı gün ikinci kez işlenirse kayıt değişmez."""
    H = copy.deepcopy(H) if H and H.get("sema") == SEMA else bos()
    gun, dun = K["bilgi"]["gun"], H["dun"]
    if H["gun"] and gun <= H["gun"]:
        return H, H.get("satir", [])
    ardisik = bool(H["gun"]) and _fark(gun, H["gun"]) == 1
    acik = [o for o in H["sistem"] if o["durum"] == "açık"]
    onceki = {o["id"]: (o["ilk"], o["son"]) for o in acik}
    satir = []

    def ekle(o, hal, **k):
        satir.append({"id": o["id"], "hal": hal, "ilk": o["ilk"], "son": o["son"]} | k)
    es = sorted(((*r, -i, -j) for i, o in enumerate(acik) for j, s in enumerate(S) if (r := _aday(o, s, gun))), reverse=True)
    ei, ej = {}, set()
    for _, _, i, j in es:
        if -i not in ei and -j not in ej:
            ei[-i] = -j
            ej.add(-j)
            S[-j]["id"] = acik[-i]["id"]                       # kimlikler önce dağıtılır: aşağıda birleşme aranırken hepsi bilinir
    for i, o in enumerate(acik):
        once = {k: o[k] for k in ("ilk", "son", "zirve")}
        if i in ei:
            s = S[ei[i]]
            D, N = degisim(o, P, dun and dun["pay"]), nedenler(o, gozlem(K), dun and dun["gozlem"])
            _yaz(o, s, gun, K)
            ekle(o, "görüldü", once=once, kayma=[_fark(o["ilk"], once["ilk"]), _fark(o["son"], once["son"]), _fark(o["zirve"], once["zirve"])], degisim=D, neden=N, gecis=_senaryo_gecisi(o), ardisik=ardisik)
            continue
        if o["son"] < gun:
            o["durum"], o["bitti"] = "geçti", gun
            ekle(o, "geçti")
            continue
        G = a.gunler(max(o["ilk"], gun), o["son"])
        if len(G) < 2:                                         # ölçüt iki gün ister: tek günü kalan dönem yeniden sınanamaz
            ekle(o, "son günü")
            continue
        sahip = [ad for ad, h in o["iz"][-1]["aile"].items() if h == "gösteriyor"]
        eksik = {ad: "bugün alınamadı" if ad not in P else "dönemin çoğu bugünkü koşunun dışında" for ad in sahip if ad not in P or sum(g in P[ad] for g in G) < max(1, ORTAK * len(G))}
        if eksik:
            ekle(o, "ölçülemedi", eksik=eksik)
            continue
        if x := next((s for s in S if a.ortak(G[0], G[-1], s["ilk"], s["son"]) >= ORTAK * len(G) and s.get("id") and _ayni_gun(K, o) >= aile.BENZER), None):
            o["durum"], o["bitti"], o["bag"] = "birleşti", gun, x["id"]
            y = next(y for y in H["sistem"] if y["id"] == x["id"])
            y["birlesen"] = [*y.get("birlesen", []), {"id": o["id"], "gorulme": o["gorulme"]}]
            ekle(o, "birleşti", bag=x["id"])
            continue
        o["kacan"] += 1
        if o["kacan"] >= KACAN:
            o["durum"], o["bitti"] = "kapandı", gun
        ekle(o, "kapandı" if o["durum"] == "kapandı" else "görülmedi", degisim=degisim(o, P, dun and dun["pay"]), neden=nedenler(o, gozlem(K), dun and dun["gozlem"]))
    for j, s in enumerate(S):
        if j in ej:
            continue
        eski = [(r[0], o) for o in H["sistem"] if o["durum"] == "kapandı" and _fark(gun, o["bitti"]) <= GERI and (r := _aday(o, s, gun))]
        if eski:
            o = max(eski, key=lambda x: x[0])[1]
            o.pop("bitti", None)
            o.setdefault("geri", []).append(gun)
            s["id"] = o["id"]
            _yaz(o, s, gun, K)
            ekle(o, "yeniden ortaya çıktı", ilk_gorulme=o["gorulme"])
            continue
        H["sira"] += 1
        s["id"] = H["sira"]
        o = {"id": s["id"], "gorulme": gun, "onde": _fark(s["ilk"], gun), "ilk_tarih": [s["ilk"], s["son"]], "ilk": s["ilk"], "son": s["son"], "zirve": s["zirve"], "durum": "açık", "kacan": 0, "iz": []}
        _yaz(o, s, gun, K)
        N = {i: a.ortak(*q, s["ilk"], s["son"]) for i, q in onceki.items()}
        kok = max(N, key=N.get) if N else None
        if kok is not None and N[kok] >= ORTAK * len(a.gunler(s["ilk"], s["son"])) and any(x["id"] == kok and x["durum"] == "açık" and x["kacan"] == 0 and x["iz"][-1]["gun"] == gun for x in H["sistem"]):
            o["ayrilan"] = {"id": kok, "gorulme": next(x["gorulme"] for x in H["sistem"] if x["id"] == kok)}
        H["sistem"].append(o)
        ekle(o, "yeni", yakin=[i for i, n in N.items() if n and i != (o.get("ayrilan") or {}).get("id")], ayrilan=o.get("ayrilan"))
    H["sistem"] = [o for o in H["sistem"] if o["durum"] == "açık" or _fark(gun, o["bitti"]) <= SAKLA]
    return H | {"gun": gun, "dun": {"pay": P, "gozlem": gozlem(K)}, "satir": satir}, satir
