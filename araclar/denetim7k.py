"""7K denetimi: canlı üye havuzunun bağımlılığı, üye sayısının etkisi, geçmiş sonuçlarda o sabah bilinmeyen girdi, öğrenilen aralığın dışındaki durum. Ağ yok, elle çalışır, üretim çağırmaz.

    python -m araclar.denetim7k canli_indir      art arda 15 canlı GEFS koşusu (20–27 Kasım, 22–28 Aralık) → `.cache/7k/denetim_canli.npz`
    python -m araclar.denetim7k bagimlilik       koşular arası bağımlılık tablosu ve sınaması → `havadrm/analysis/denetim7k.json` "bagimlilik" (~2 dk)
    python -m araclar.denetim7k canli_uye        canlı günlerin 93 üyesi: koşu, vade, ağırlık, etkin sayılar; eski koşu ağırlıklarının denetimi → "canli_uye", "beceri_beklenen", "agirlik"
    python -m araclar.denetim7k gecikme          etkin üye sayısının ERA5'le doğrudan sınanması (ECMWF, GEFS arşivleri) → "gecikme"
    python -m araclar.denetim7k uye              ECMWF'in 50 üyesi 10, 11, 31'e indirilerek beceri, sönüm, 7J kazancı ve 11 → N taşımasının sınaması → "uye" (~10 dk)
    python -m araclar.denetim7k durum            7I durum kaynakları, yalnız o sabah bilinen günlerle → `.cache/7k/oz7i/durum` (~5 dk)
    python -m araclar.denetim7k yedii            7I'nın bütün puan ve kararları, eski ve düzeltilmiş girdiyle → `.cache/7k/yedii_{eski,yeni}.json` (~6 dk)
    python -m araclar.denetim7k nao              ikisinin karşılaştırması, 7J endeks × rejim sınaması, 7D–7G okuması → "nao"
    python -m araclar.denetim7k deniz            canlı günlerde aralık dışı girdi, önceki ve bugünkü motor; daraltılmış aralık deneyi → "deniz_canli", "deniz_deneyi"
    python -m araclar.denetim7k ozet             ekran metinleri → "ozet"

ERKEN AÇILAN İŞLEVLER (öbür adımlar buradan ya da doğrudan `havadrm.analysis.ufuk7j`den alır; ikisi aynıdır)

  etkin_uye(pencere, gecikme=(0, 1, 2), uye=31, agirlik=None, alan="t850", tur="kutu") → sözlük
      pencere   "s17" gibi `ufuk7i.PENCERE` adı, (ilk, son) gün ya da tek gün; EN YENİ koşunun gününe göre
      gecikme   her koşunun en yeni koşudan kaç gün önce başladığı; canlıda 16. günden sonra en yeni koşu D−1'dir, yani (0, 1, 2) = D−1, D−2, D−3
      uye       koşu başına üye (tek sayı ya da liste); agirlik: koşunun BİR üyesinin göreli ağırlığı (yoksa 1)
      tur       "kutu": 850 hPa bölge ortalamaları (Batı Avrupa, İtalya, Balkanlar, Türkiye, Kafkasya); "alan": bütün harita (z500, t850, msl)
      → "sayi" üye sayısı; "esit" 1/Σw² (bugüne kadarki hesap: üyeler bağımsız sayılır);
        "hata"  ORTALAMANIN hatası için: aynı hatayı veren, yalnız en yeni koşudan alınmış üye sayısı. Haritanın yayılımı ve ortalaması buna göredir;
        "pay"   PAYIN SINAMASI için: payın olağan oynaklığı kaç bağımsız üyeninkine eşittir. Olağandan ayrılma buna göre sınanır;
        "katsayi" sönüm katsayısı için: bileşik ortalamanın en iyi katsayısını veren üye sayısı (I/σ² küçükse 1/Σw²'nin üstüne çıkabilir);
        "ic" aynı koşudaki iki üyenin bağıntısı, "ro" [koşu, koşu] koşuların ortak işaretlerinin bağıntısı, "durum" "ölçüldü" | "ara değer" | "uzatma"
  pay_sinamasi(say, uye, gecikme, pencere, olagan, agirlik=None, alan="t850", tur="kutu", tekrar=20000) → sözlük
      say [koşu] olayı gösteren üye sayısı, uye [koşu] üye sayısı, olagan: modelin aynı vadedeki olağan payı (0–1; tek sayı ya da koşu başına)
      → "pay", "olagan", "p" (bu kadar ya da daha büyük pay, sıradan bir günde ne sıklıkla çıkar: tek yanlı), "p_bagimsiz" (üyeler bağımsız sayılsaydı), "p_eksi" (küçük pay için), "alt", "ust" (olağan oynaklığın %5–%95 aralığı), "etkin"
      Sıfır varsayım "olay o gün için olağan sıklıktadır" değil, "bu koşu sıradan bir koşudur"dur: koşudan koşuya değişen gerçek işaret de olağan oynaklığa girer. Doğrulama: `bagimlilik.sinama` (GEFS ve ECMWF yeniden tahminlerinde p < 0,05 payı).
      olagan_dagilim(uye, gecikme, pencere, olagan, ...) → (sıralı paylar, bağımsız sayılsaydı); ust_pay(dağılım, pay) → p: aynı vade ve üye sayısıyla çok koşu sınanacaksa dağılım bir kez kurulur
      Benzetim gizli normal değişkenlidir: üye = √ic·koşu işareti + √(1−ic)·kendi; koşu işaretleri arasındaki bağıntı ro. Tohum sabittir, aynı girdi aynı sonucu verir.
"""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path

import numpy as np

from araclar import denetim7j as dj, sinama7i as s7, sinama7j as s
from havadrm.analysis import fizik7g as f, senaryo7j as sj, ufuk7i as u, ufuk7j as y
from havadrm.analysis.ufuk7i_senaryo import pencere
from havadrm.analysis.ufuk7j import etkin_uye, olagan_dagilim, pay_sinamasi, ust_pay  # noqa: F401  (öbür adımlar buradan da alır)

KOK = Path(__file__).resolve().parents[1]
OZ, CIKTI = KOK / ".cache/7k", KOK / "havadrm/analysis/denetim7k.json"
CANLI = OZ / "denetim_canli.npz"
ALAN = u.ALAN
G1 = np.timedelta64(1, "D")
KUTU = {"batiavrupa": ((45.0, 55.0), (-5.0, 10.0))} | sj.GUZERGAH
yv = lambda x, h=3: round(float(x), h) + 0.0


def yaz(**X) -> dict:
    J = json.loads(CIKTI.read_text(encoding="utf-8")) if CIKTI.exists() else {"sema": 1}
    J |= X
    g = CIKTI.with_suffix(".yarim")
    g.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    g.replace(CIKTI)
    return J


# --- 1. canlı üyeler ve koşular arası bağımlılık -------------------------------------------------------------

def canli_indir() -> None:
    """7F'nin dünya alanlarından art arda canlı koşular, sabit tabanda [koşu, 31, 35, 250]."""
    T, out, K = s7.taban("b"), {a: [] for a in ALAN}, []
    j, i = np.rint((90 - f.LA) / 2.5).astype(int), np.rint((f.LO % 360) / 2.5).astype(int)
    for p in sorted((KOK / ".cache/7f").glob("gefs_*.npz")):
        with np.load(p) as z:
            for a in ALAN:
                x = z[a][:, 1:][:, :, j][..., i]
                out[a].append(s7.indir((x - 273.15 if a == "t850" else x / 100 if a == "msl" else x).astype("f4"), *T).astype("f4"))
        t = p.stem[5:]
        K.append(np.datetime64(f"{t[:4]}-{t[4:6]}-{t[6:8]}"))
    OZ.mkdir(parents=True, exist_ok=True)
    np.savez(CANLI, kosu=np.array(K), **{a: np.stack(v) for a, v in out.items()})


def kutu_agirligi() -> np.ndarray:
    """[250, 5] tabandan `KUTU` ortalamalarına."""
    la, lo = f.LA[:, None], f.LO[None]
    W = []
    for (a, b), (c, d) in KUTU.values():
        w = ((la >= a) & (la <= b) & (lo >= c) & (lo <= d)) * np.cos(np.radians(la))
        W.append((w / w.sum()).ravel())
    return s7.geri() @ np.stack(W, 1)


def _kayma() -> dict[str, np.ndarray]:
    """Canlı motorun vadeye bağlı kayması, tabanda [35, 250]."""
    with np.load(u.VERI) as z:
        return {a: dj.kata(z[f"kayma_{a}"].astype("f4").reshape(35, len(f.LA), len(f.LO))) for a in ALAN}


def _arsiv(tur: str) -> dict:
    """{"D", "K", "A"[alan] sapma [koşu, üye, 35, r], "Y"}: ERA5'in önceki 20 kış normaline göre; canlıda yalnız "D", "A" (mutlak, vadeye bağlı kayması çıkarılmış)."""
    if tur == "canli":
        with np.load(CANLI) as z:
            D = z["kosu"].astype("M8[D]")
            k = _kayma()
            return {"D": D, "kis": u.kis(D), "A": {a: z[a] - k[a] for a in ALAN}}
    E = dict(np.load(s7.OZ / "e00.npz"))
    K = u.kis(E["gun"])
    return s7.hizala(s7.tahmin_oku(tur), E, {a: s7.onceki_normal(E[a], E["gun"], K) for a in ALAN})


def ciftler(D: np.ndarray, K: np.ndarray, gec: int) -> tuple[np.ndarray, np.ndarray]:
    """(yeni, eski) satırlar: aynı kışta tam `gec` gün arayla başlayan koşular."""
    yer = {d: i for i, d in enumerate(D)}
    P = [(i, yer[d - gec * G1]) for i, d in enumerate(D) if d - gec * G1 in yer and K[yer[d - gec * G1]] == K[i]]
    return tuple(np.array(P, int).reshape(-1, 2).T)


BOYLAR, ANAHTAR = (1, 5, 7), (("z500", "alan"), ("t850", "alan"), ("msl", "alan"), ("t850", "kutu"), ("z500", "kutu"))
GEC = {"gefsr": (7,), "ecr": (3, 4, 7), "ec": (7,), "canli": (1, 2, 3, 4, 5, 6, 7)}


def olc(H: dict, a: str, tur: str, boy: int, gecler: tuple, W: np.ndarray) -> dict:
    """Vade başına (pencerenin ilk günü 1..36−boy): σ² (üye yayılımı), I (koşu ortalamalarının gerçek değişintisi), C (gerçekle eş değişinti), D[gecikme]: iki koşunun SONSUZ üyeli ortalamaları arasındaki kareli fark (üye gürültüsü çıkarılmış), hepsi toplam. Vade başına ortalama kayma önce çıkarılır."""
    X, n = H["A"][a], H["A"][a].shape[1]
    c = np.concatenate([np.zeros_like(X[:, :, :1]), np.cumsum(X, 2, dtype="f8")], 2)
    x = ((c[:, :, boy:] - c[:, :, :-boy]) / boy).astype("f4")
    x = x @ W if tur == "kutu" else x                                     # [koşu, üye, vade, k]
    m, s2 = x.mean(1), x.var(1, ddof=1).sum(-1)                           # [koşu, vade, k], [koşu, vade]
    o = {"S2": s2.mean(0), "D": {}, "n": {}}
    if "Y" in H:
        k, Y = m - m.mean(0), H["Y"][a]
        q = np.concatenate([np.zeros_like(Y[:, :1]), np.cumsum(Y, 1, dtype="f8")], 1)
        z = (q[:, boy:] - q[:, :-boy]) / boy
        z = z @ W if tur == "kutu" else z
        z = z - z.mean(0)
        o |= {"I": (k ** 2).sum(-1).mean(0) * len(m) / (len(m) - 1) - o["S2"] / n, "C": (k * z).sum(-1).mean(0), "Vy": (z ** 2).sum(-1).mean(0)}
    for g in gecler:
        i, j = ciftler(H["D"], H["kis"], g)
        L = x.shape[2] - g
        d = m[i, :L] - m[j, g:g + L]
        kat = 1.0
        if "Y" in H:                                                      # vadeye bağlı kayma farkı; canlıda (15 koşu) öğrenilmiş kayma `_arsiv`de çıkarıldı
            d, kat = d - d.mean(0), len(i) / (len(i) - 1)
        o["D"][g] = kat * (d ** 2).sum(-1).mean(0) - (s2[i, :L] + s2[j, g:g + L]).mean(0) / n
        o["n"][g] = len(i)
    return o


def _duz(x: np.ndarray, en: float = 3.0) -> np.ndarray:
    v = np.arange(len(x), dtype=float)
    return u.yumusat(np.asarray(x, float), v, en)


def us_bul(M: dict, boy_orta: np.ndarray, D7: np.ndarray) -> float:
    """D(gecikme) = D(7)·(gecikme/7)^β, bütün vadelerde tek β (vadeyle değiştiği kanıtlanamadı): ECMWF yeniden tahmini (3, 4, 7 gün) ve canlı GEFS (1–5 gün; payda GEFS yeniden tahmininin 7 günü) birlikte, en küçük kareler. 8.–24. gün ortaları."""
    from scipy.optimize import least_squares
    S = []
    for t, gs in (("ecr", (3, 4)), ("canli", (1, 2, 3, 4, 5))):
        if t not in M:
            continue
        for g in gs:
            d = M[t]["D"][g]
            p = M[t]["D"][7] if t == "ecr" else D7 * M["gefsr"]["S2"][:len(D7)]
            for i in range(min(len(d), len(p))):
                if 8 <= boy_orta[i] <= 24:
                    S.append((boy_orta[i], g, d[i] / p[i], 1.0 if t == "ecr" else .5, t))
    v, g, r, w = (np.array([q[k] for q in S], float) for k in range(4))
    return float(least_squares(lambda b: w * ((g / 7) ** b[0] - r), [.8]).x[0])


def bagimlilik() -> dict:
    t0, W = time.time(), kutu_agirligi()
    H = {t: _arsiv(t) for t in GEC}
    out = {"tablo": {}, "olculen": {}, "us": {}}
    for a, tur in ANAHTAR:
        for boy in BOYLAR:
            M = {t: olc(h, a, tur, boy, GEC[t], W) for t, h in H.items() if a in h["A"]}
            n = 36 - boy
            orta = np.arange(1, n + 1) + (boy - 1) / 2
            G = M["gefsr"]
            s = np.maximum(_duz(G["I"] / G["S2"]), 1e-3)
            d7 = _duz(np.maximum(G["D"][7] / G["S2"][:n - 7], 1e-3))
            oran = np.minimum(d7 / s[:n - 7], 1.6)                        # 7 gün geç koşunun kaybettiği işaret / işaretin bütünü
            b0 = us_bul(M, orta, d7)
            if a == "msl":                                                # ECMWF arşivinde yok, 15 canlı koşu tek başına yetmez: öbür iki alanın ortalaması
                b0 = np.mean([out["tablo"][f"{x}/{tur}/{boy}"]["us"] for x in ("z500", "t850")])
            uz = np.concatenate([d7, s[n - 7:] * oran[-5:].mean()])       # 35. günü aşan karşılaştırma yok: son ölçülen oranla uzatılır
            k = f"{a}/{tur}/{boy}"
            out["tablo"][k] = {"orta": orta.tolist(), "s": [yv(q, 4) for q in s], "s2": [yv(q, 4) for q in _duz(G["S2"]) / G["S2"][-1]], "d7": [yv(q, 4) for q in uz], "olculen_son": float(orta[n - 8]), "us": yv(b0)}
            if boy == 7:
                sec = [i for i in range(n) if i % 2 == 0]
                out["olculen"][k] = {t: {"n": {str(g): q for g, q in m["n"].items()}, "orta": [float(orta[i]) for i in sec], **({"I": [yv(m["I"][i] / m["S2"][i]) for i in sec], "C": [yv(m["C"][i] / m["S2"][i]) for i in sec], "Vy": [yv(m["Vy"][i] / m["S2"][i], 2) for i in sec]} if "I" in m else {}),
                                          "D": {str(g): [yv(d[i] / m["S2"][i]) if i < len(d) else None for i in sec] for g, d in m["D"].items()}} for t, m in M.items()}
            print(k, "β", round(b0, 2), round(time.time() - t0), flush=True)
    return out


def sinama_kalibre() -> list[dict]:
    """`pay_sinamasi` tuttuğunu söylediği kadar mı yanılıyor? Olay: 5 günlük pencerenin bölge ortalaması, modelin aynı vadedeki bütün üye değerlerinin alt %10'unda. Sıradan koşularda p < 0,05 çıkan koşu payı; beklenen, dağılımın basamaklı oluşundan 0,05'ten küçüktür ("beklenen").

    Dağılımın ic'si aynı arşivden geldiği için bu bir uyum denetimidir; ECMWF satırları (tablo GEFS'ten) ve gecikmeli birleşim bağımsız denetimdir."""
    W, out = kutu_agirligi(), []
    for t, gs in (("gefsr", (0,)), ("gefsr", (0, 7)), ("ecr", (0,)), ("ecr", (0, 3)), ("ecr", (0, 4)), ("ecr", (0, 3, 7))):
        H = _arsiv(t)
        X = H["A"]["t850"] @ W
        X = np.stack([X[:, :, d:d + 5].mean(2) for d in range(31)], 2)       # [koşu, üye, vade, 5 bölge]
        O = X < np.quantile(X, .1, axis=(0, 1), keepdims=True)
        S, n, yer = O.sum(1), X.shape[1], {d: i for i, d in enumerate(H["D"])}
        for v0, v1 in ((8, 12), (13, 17), (18, 23)):
            k, b, bk, top = 0, 0, 0.0, 0
            for v in range(v0, v1 + 1):
                if v + gs[-1] > 31:
                    continue
                I = np.array([[yer.get(d - g * G1, -1) for g in gs] for d in H["D"]])
                I = I[(I >= 0).all(1)]
                I = I[H["kis"][I[:, 0]] == H["kis"][I[:, -1]]]
                P = np.mean([S[I[:, q], v - 1 + g] for q, g in enumerate(gs)], 0) / n
                A, B = olagan_dagilim(n, gs, (v, v + 4), .1, tekrar=20000)
                k, b, top = k + (ust_pay(A, P) < .05).sum(), b + (ust_pay(B, P) < .05).sum(), top + P.size
                bk += (ust_pay(A, A) < .05).mean() * P.size
            out.append({"arsiv": t, "gecikme": list(gs), "ilk_gun": [v0, v1], "n": int(top), "p05": yv(k / top), "beklenen": yv(bk / top), "bagimsiz_p05": yv(b / top)})
            print(out[-1], flush=True)
    return out


# --- 1b. canlı havuz nasıl kuruluyor -----------------------------------------------------------------------------

def canli_uye(gunler=tuple(dj.GUN), pen=("s8", "s12", "h3", "s17", "s19", "h4", "s24", "s26", "h5"), hazir: dict | None = None) -> dict:
    """Canlı günün üyeleri: koşular, vadeler, ağırlıklar, bugünkü N = 1/Σw² ve bağımlılık hesaba katılınca kalan sayılar; N değişseydi katsayı ve yayılım ne olurdu."""
    out = {}
    for gun in gunler:
        C = (hazir or {}).get(gun) or s.Canli(gun)
        H, L7, G = C.H, C.C.L, {"kesim": C.H.kesim, "kosu": [{"ad": q["ad"], "kosu": q["kosu"], "uye": q["uye"], "gecikme_gun": q["gecikme_gun"], "son_gun": q["son_gun"]} for q in C.H.kosu], "pencere": {}}
        for p in pen:
            a0, b0 = u.PENCERE[p]
            q = {"vade": [a0, b0], "alan": {}}
            for a, tur in (("z500", "alan"), ("t850", "alan"), ("msl", "alan"), ("t850", "kutu")):
                o = C.tahmin(p, a)
                w, X = o["_R"]["agirlik"].get("gefs"), pencere(H.X[a][:124], p)
                if w is None:
                    continue
                g = [i for i in range(4) if w[31 * i] > 0]
                ag = np.array([w[31 * i] for i in g])
                e = y.etkin_uye((a0 + g[0], b0 + g[0]), [i - g[0] for i in g], 31, ag / ag[0], a, tur)      # vade: en yeni yetişen koşununki
                v = dj.bolge_agirligi("harita")
                m = np.stack([X[31 * i:31 * i + 31].mean(0) for i in g]).reshape(len(g), -1)
                ic_ = float((np.mean([X[31 * i:31 * i + 31].var(0, ddof=1) for i in g], 0).ravel() @ v))
                ar = float(m.var(0, ddof=1) @ v) - ic_ / 31 if len(g) > 1 else 0.0
                q["alan"][f"{a}/{tur}"] = {"N": {k: round(x) for k, x in o["N"].items()}, "N_gefs_esit": round(e["esit"]), "N_hata": round(e["hata"]), "N_pay": yv(e["pay"], 1), "N_katsayi": round(min(e["katsayi"], 9999)), "durum": e["durum"],
                                             "ro": e["ro"][0], "kosu_arasi_degisinti": yv(ar / ic_), "kosu_ortalama_bagintisi": yv(np.corrcoef(m)[0, -1]) if len(g) > 1 else None}
                q["gecikme"], q["vadeler"], q["agirlik"] = g, [[a0 + i, b0 + i] for i in g], [yv(x) for x in ag / ag[0]]
                if tur == "alan" and p in y.YENI:
                    q["alan"][f"{a}/{tur}"]["motor_katsayisi"] = {str(n): [yv(x, 2) for x in C.L.katsayi(a, p, n)] for n in dict.fromkeys((round(e["esit"]), round(e["hata"]), min(round(e["katsayi"]), 999)))}
            if "gecikme" not in q:                                       # bu günlere hiçbir koşu yetişmiyor
                continue
            q["uye"], q["eksik_gun"] = sum(H.kosu[i]["uye"] for i in q["gecikme"]), [max(0, b0 - H.kosu[i]["son_gun"]) for i in q["gecikme"]]      # yetişmeyen son günler: o koşunun ortalaması kısa penceredendir
            G["pencere"][p] = q
        out[gun] = G
        print(gun, {p: (q["gecikme"], q["alan"]["t850/alan"]["N_gefs_esit"], q["alan"]["t850/alan"]["N_hata"], q["alan"]["t850/kutu"]["N_pay"]) for p, q in G["pencere"].items()}, flush=True)
    return out


def beceri_beklenen() -> dict:
    """Tablodan: ideal sönümle beklenen beceri [11 üye, 31 üye, 93 bağımsız üye, canlıdaki 93 (D−1, D−2, D−3)], iklim hatasının payı."""
    T = json.loads(CIKTI.read_text(encoding="utf-8"))["bagimlilik"]["olculen"]
    out = {}
    for a in ("z500", "t850"):
        G = T[f"{a}/alan/7"]["gefsr"]
        for p in ("h3", "s17", "s19", "h4", "s24", "h5"):
            o, b = y._vade(p)
            I, C, V = (float(np.interp(o, G["orta"], G[k])) for k in ("I", "C", "Vy"))
            r = [C ** 2 / (I + 1 / N) / V for N in (11, 31, 93)]
            K = y.kosu_bagi(p, (0, 1, 2), a, "alan")
            P, k = np.ones(3) / 3, C / I
            r.append((k * float(P @ np.diag(K["I"]))) ** 2 / (float(P @ K["I"] @ P) + float((P ** 2 * K["v"]).sum()) / 31) / V)
            out[f"{a}/{p}"] = [yv(x) for x in r]
    return out


def agirlik_denetimi() -> dict:
    """Eski koşunun bir üyesinin en iyi ağırlığı: üye sayısına bağlıdır. Ağırlıklar 10 üyeli ECMWF arşivinde ölçülmüştü; bağımlılık tablosu aynı sayıyı 10 üyeyle veriyor mu, 31 üyeyle ne diyor?

    "olculen" 7I'nın öğrenilmiş 3,5 günlük ağırlığı, "kuram": tablodan 10 ve 31 üyeyle; "canli" ve "en_iyi": 0, 1, 2, 3 gün eski koşunun üye ağırlığı; "beceri": en iyi sönümle, iklim hatasının payı [yalnız en yeni koşu, canlı ağırlık, en iyi ağırlık]."""
    from scipy.optimize import nnls
    L7, G, out = u.yukle(), json.loads(CIKTI.read_text(encoding="utf-8"))["bagimlilik"]["olculen"], {}

    def kur(p, g, a, n):
        K = y.kosu_bagi(p, g, a, "alan")
        M, c = K["I"] + np.diag(K["v"]) / n, np.diag(K["I"])
        U = np.linalg.cholesky(M).T
        w = nnls(U, np.linalg.solve(U.T, c))[0]
        return w / w[0], lambda q: float((q @ c) ** 2 / (q @ M @ q))
    for a in ("z500", "t850"):
        for p in ("s8", "o11", "s12", "h3", "s17", "s19", "h4", "s24"):
            r0 = float(L7.V["gecikme"][u._pen[p]])
            w, b = kur(p, (0, 1, 2, 3), a, 31)
            c, X = r0 ** (np.arange(4) / 3.5), G[f"{a}/alan/7"]["gefsr"]
            Vy = float(np.interp(y._vade(p)[0], X["orta"], X["Vy"]))
            out[f"{a}/{p}"] = {"olculen": yv(r0, 2), "kuram": [yv(kur(p, (0, 3.5), a, n)[0][1], 2) for n in (10, 31)], "canli": [yv(x, 2) for x in c], "en_iyi": [yv(x, 2) for x in w], "beceri": [yv(b(q) / Vy) for q in (np.eye(4)[0], c, w)]}
    return out


# --- 2. üye sayısı: doğrudan sınama ------------------------------------------------------------------------------

DENEY = ("s8", "o11", "h3", "s17", "s19", "h4", "s24", "h5")


def uye_deneyi() -> dict:
    """ECMWF'in gerçek zamanlı 50 üyesi (2016–2022) rastgele 10, 11, 31 üyeye indirilir; katsayılar canlıdaki gibi yeniden tahminlerin (10 üye) yalnız önceki kışlarından, üye sayısına taşınarak.

    "olculen" n üyeyle gerçekten çıkan hata; "tasinan" 10 ya da 11 üyeden aynı formülle (`sonum`, `beklenen`) N üyeye taşınan hata: 7I ve 7J'nin 11 → 93 taşımasının sınaması."""
    s.SINIRLI = True
    A, T = s.era(2023), s.kosular("ecr", 2020)
    R = s.kosular("ec", 2023, T)
    say, islec, islt, kat_ = (10, 11, 31, 50), {}, {}, {}
    SET = {"eski": None, "yeni": s.KUL}
    for N in say:                                                         # {(N, alan, küme, kış): katsayı}
        E = s.kaynaklar(T, A, N, True, islec=islt)
        for a in E["S"]:
            G, h = s.toplamlar(E["S"][a], E["Y"][a])
            G = G - (1 / T["n"] - 1 / N) * E["C"][a]
            for ad, j in SET.items():
                j = list(j or s._eski_set(a))
                for w in np.unique(R["K"]):
                    e = E["K"] < w
                    kat_[N, a, ad, int(w)] = s.kat(G[e].sum(0)[:, j][:, :, j], h[e].sum(0)[:, j])
    rng, L = np.random.default_rng(7), {}
    for n in say:
        for tekrar in range({10: 6, 11: 6, 31: 3, 50: 1}[n]):
            i = np.sort(rng.permutation(R["n"])[:n])
            H = R["H"] | {"A": {a: x[:, i] for a, x in R["H"]["A"].items()}}
            Rn = R | {"H": H, "n": n, "O": s7.dinamik(H, R["V"], T["H"], ham=True)}
            for N in ((n,) if n > 11 else (n, 31, 50)):
                Q = s.kaynaklar(Rn, A, N, True, islec=islec)
                for a in Q["S"]:
                    G, h = s.toplamlar(Q["S"][a], Q["Y"][a])
                    G, yy = G - (1 / n - 1 / N) * Q["C"][a], (Q["Y"][a].astype("f8") ** 2).sum(-1)
                    L.setdefault("yy", {})[a], L["K"] = yy, Q["K"]
                    for ad, j in SET.items():
                        j, e2 = list(j or s._eski_set(a)), np.zeros(yy.shape)
                        for w in np.unique(Q["K"]):
                            t, k = Q["K"] == w, kat_[N, a, ad, int(w)]
                            e2[t] = yy[t] - 2 * np.einsum("wi,nwi->nw", k, h[t][..., j]) + np.einsum("wi,nwij,wj->nw", k, G[t][..., j, :][..., j], k)
                        L.setdefault((n, N, a, ad), []).append(e2)
            print("üye", n, tekrar, flush=True)
    K = L["K"]
    out = {"arsiv": "ec", "kis": [int(K.min()), int(K.max())], "kosu": len(K), "tablo": []}
    M = {k: np.mean(v, 0) for k, v in L.items() if isinstance(k, tuple)}
    for a in L["yy"]:
        for p in DENEY:
            i, yy = s.PEN.index(p), L["yy"][a][:, s.PEN.index(p)]
            q = {"alan": a, "pencere": p, "olculen": {}, "tasinan": {}, "tasima_farki": {}, "kazanc_7j": {}, "kazanc_7j_tasinan": {}}
            for (n, N, b, ad), e in M.items():
                if b != a:
                    continue
                if n == N:
                    q["olculen"].setdefault(str(n), {})[ad] = dj.fark(e[:, i], yy, yy, K)
                else:
                    q["tasinan"].setdefault(f"{n}>{N}", {})[ad] = dj.fark(e[:, i], yy, yy, K)
                    q["tasima_farki"].setdefault(f"{n}>{N}", {})[ad] = dj.fark(e[:, i], M[N, N, a, ad][:, i], yy, K)      # artı: taşıma fazla iyimser
                if ad == "yeni":
                    q["kazanc_7j" if n == N else "kazanc_7j_tasinan"][str(n) if n == N else f"{n}>{N}"] = dj.fark(e[:, i], M[n, N, a, "eski"][:, i], yy, K)
            out["tablo"].append(q)
    out["sonum"] = {a: {p: {str(N): np.round(np.mean([kat_[N, a, "yeni", int(w)][s.PEN.index(p)] for w in np.unique(K)], 0), 2).tolist() for N in say} for p in DENEY} for a in L["yy"]}
    return out


def gecikme_deneyi() -> list[dict]:
    """Aynı arşivin farklı günlerde başlayan koşuları tek havuz sayılırsa kaç bağımsız üye eder? Ölçüt ERA5'tir.

    "hata": bileşik ortalamanın hatası, en yeni koşunun kaç bağımsız üyesinin hatası kadar; "katsayi": bileşiğin en iyi sönümünün karşılık geldiği üye sayısı; "beceri": en iyi sönümle [tek koşu, bileşik]. Aralıklar kış öbekli %90 (1/N üzerinden); beklenen: `etkin_uye`."""
    out = []
    for t, gs in (("ecr", (0, 3.5)), ("ecr", (0, 3.5, 7)), ("gefsr", (0, 7)), ("ec", (0, 7))):
        H = _arsiv(t)
        D, K = H["D"], H["kis"]
        yer, L = {x: i for i, x in enumerate(D)}, []
        for i, x in enumerate(D):
            r = [(i, 0)]
            for g in gs[1:]:
                r += [q for c in ((3, 4) if g == 3.5 else (int(g),)) if (q := (yer.get(x - c * G1, -1), c))[0] >= 0 and K[q[0]] == K[i]][:1]
            if len(r) == len(gs):
                L.append(r)
        kk = K[[r[0][0] for r in L]]
        for a in ("z500", "t850"):
            X = H["A"][a]
            n, M = X.shape[1], X.mean(1)
            M = M - M.mean(0)
            for p in ("s8", "o11", "h3", "s17", "s19", "h4"):
                s0, b = u.PENCERE[p]
                if b + gs[-1] > 35:
                    continue
                Y = np.stack([H["Y"][a][r[0][0], s0 - 1:b].mean(0) for r in L])
                Y = Y - Y.mean(0)
                m = [np.stack([M[r[q][0], s0 - 1 + r[q][1]:b + r[q][1]].mean(0) for r in L]) for q in range(len(gs))]
                S2 = np.array([X[r[0][0]][:, s0 - 1:b].mean(1).var(0, ddof=1).sum() for r in L])
                m0, mp = m[0], sum(m) / len(m)
                T = np.stack([(m0 * Y).sum(-1), (m0 ** 2).sum(-1), (mp * Y).sum(-1), (mp ** 2).sum(-1), S2, (Y ** 2).sum(-1)], 1).astype("f8")

                def f_(q):
                    c0, v0, c1, v1, s2, yy = np.moveaxis(q, -1, 0)
                    hata = 1 / n - (v0 - 2 * c0 - v1 + 2 * c1) / s2       # 1/N
                    return np.stack([hata, (c0 * v1 / c1 - (v0 - s2 / n)) / s2, c0 ** 2 / v0 / yy, c1 ** 2 / v1 / yy], -1)
                o, S = f_(T.sum(0)), np.stack([T[kk == w].sum(0) for w in np.unique(kk)])
                B = f_(S[np.random.default_rng(1).integers(0, len(S), (4000, len(S)))].sum(1))
                e, uc = y.etkin_uye(p, gs, n, None, a, "alan"), lambda x: 9999 if x <= 1e-4 else round(float(1 / x))
                ar = lambda j: [uc(o[j]), *(uc(v) for v in np.percentile(B[:, j], (95, 5)))]
                out.append({"arsiv": t, "gecikme": list(gs), "alan": a, "pencere": p, "cift": len(L), "uye": n * len(gs), "hata": ar(0), "hata_beklenen": round(e["hata"]), "katsayi": ar(1), "katsayi_beklenen": round(e["katsayi"]), "beceri": [yv(o[2]), yv(o[3])]})
                print(out[-1], flush=True)
    return out


# --- 3. o sabah bilinmeyen girdiler ----------------------------------------------------------------------------

BILINEN = {k: (-7, -1) for k in ("ao", "nao", "pna", "rmm1", "rmm2")} | {k: (-7, -6) for k in ("n_sst", "n_kar", "nino34")}
"""Durum haftasının (D−7..D−1) canlıda D sabahı gerçekten gelmiş günleri [ilk, son): endekslerin D−1'i, deniz ve karın D−6 ve sonrası henüz yoktur (`canli/<GÜN>/durum.npz`: ERA5T D−7'ye kadar; `araclar.ufuk7i.durum`: endeks D−2'ye kadar)."""
DURUM = OZ / "oz7i"


def oz_kur() -> None:
    """7I ara ürünlerinin bağlantılı kopyası; yalnız `durum` klasörü yenidir. Eski klasöre dokunulmaz."""
    DURUM.mkdir(parents=True, exist_ok=True)
    for p in (KOK / ".cache/7i_ufuk/ogren").iterdir():
        h = DURUM / p.name
        if p.name != "durum" and not h.exists():
            h.symlink_to(p.resolve())
    (DURUM / "durum").mkdir(exist_ok=True)


def bilinen(A: dict, T: dict, gunler: dict = BILINEN) -> dict:
    """T satırlarının durum ortalaması, yalnız o sabah gelmiş günlerden; öbür alanlar aynen."""
    S = dict(T["S"])
    with np.errstate(invalid="ignore"):
        for k, (a, b) in gunler.items():
            S[k] = A[k][T["i"][:, None] + np.arange(a, b)].mean(1)
    return S


_Q: dict = {}


def _kis_is(w: int) -> str:
    """`sinama7i._durum_kis`in aynısı; öğrenme satırları değişmez, sınanan kışın girdisi `bilinen` günlere iner."""
    import pickle
    h = DURUM / "durum" / f"{w}.pkl"
    if h.exists():
        return f"{w} var"
    t, G = time.time(), _Q
    m = G["T"]["kis"] == w
    T = {**G["T"], "S": {k: np.where(m.reshape(-1, *[1] * (v.ndim - 1)), G["TB"][k], v) for k, v in G["T"]["S"].items()}}
    r = s7._durum_kis(w, G["A"], T, G["H"], {**G["Q"], "S": G["QB"]})
    h.with_suffix(".yarim").write_bytes(pickle.dumps(r))
    h.with_suffix(".yarim").rename(h)
    return f"{w} {len(r['D'])} koşu {time.time() - t:.0f} sn"


def durum(ilk: int = s7.ILK_SINAMA, surec: int = 2) -> None:
    from concurrent.futures import ProcessPoolExecutor
    oz_kur()
    A = s7.sapmalar(s7.era_oku())
    T, H, Q = s7.satirlar(A), s7.satirlar(A, 1, "10-20", "03-10", hedef=False), s7.satirlar(A, yalniz=s7.arsiv_gunleri(), hedef=False)
    _Q.update(A=A, T=T, H=H, Q=Q, TB=bilinen(A, T), QB=bilinen(A, Q))
    with ProcessPoolExecutor(int(surec)) as ex:                           # fork: diziler kopyalanmaz
        for r in ex.map(_kis_is, sorted((int(w) for w in np.unique(A["kis"]) if w >= int(ilk)), reverse=True)):
            print(r, flush=True)


class _klasor:
    """Blok içinde `sinama7i.OZ` düzeltilmiş ara ürünleri gösterir."""

    def __init__(self, yol: Path):
        self.yol = yol

    def __enter__(self):
        self.eski, s7.OZ = s7.OZ, self.yol

    def __exit__(self, *a):
        s7.OZ = self.eski


def yedii() -> dict:
    """`sinama7i.ogren`in bütün puan ve kararları, dosya yazmadan (`s7.OZ` neyse onunla)."""
    import warnings
    warnings.simplefilter("ignore")
    t0, c = time.time(), s7.CEZA
    E0 = dict(np.load(s7.OZ / "e00.npz"))
    N0 = {a: s7.onceki_normal(E0[a], E0["gun"], u.kis(E0["gun"])) for a in ALAN}
    T, Lp = s7.satirlar(s7.sapmalar(s7.era_oku())), s7.durum_oku()
    V, BL = {w: r["V"] for w, r in Lp.items()}, [b for b in s7.BLOK if b not in s7.DOLASIM]
    P: dict = {"uzun_kayit": s7.durum_puan(Lp)}
    H = {t: s7.hizala(s7.tahmin_oku(t), E0, N0) for t in ("ecr", "gefsr")}
    O = {t: s7.dinamik(h, V, ham=True) for t, h in H.items()}
    print("model", round(time.time() - t0), flush=True)
    tek = {b: [("dog", f"yalniz_{b}")] for b in BL} | {"dolasim": [("dog", "dolasim")], "hepsi": [("dog", "hepsi")], "benzerler": [("ben", s7.AYAR_SEC)], "son_tahmin_hatasi": ["son_hata"], "butun_tekler": [("dog", f"yalniz_{b}") for b in BL]}
    P["ekleme"] = {t: s7.ekleme(H[t], O[t], Lp, tek, c) for t in O}
    aday = tuple(b for b in BL if f"yalniz_{b}" in s7.TAM and all(P["ekleme"]["ecr"][b]["uzun"][a][1] > 0 for a in ("z500", "t850")))
    GZ = {}
    for t, e in (("ec", "ecr"), ("ge", "gefsr")):
        h = s7.hizala(s7.tahmin_oku(t), E0, N0)
        GZ[t] = (e, h, s7.dinamik(h, V, H[e], ham=True))
    P["denetim"] = s7.denetim(H, O, Lp, GZ, aday)
    acik = s7.kapi(P["ekleme"]["gefsr"], aday, P["denetim"]["ec"]["blok"])
    ks = [("dog", f"yalniz_{b}") for b in aday if any(b in x for x in acik.values())]
    P["secilen_durum"] = {"aday": list(aday), "acik": {a: list(x) for a, x in acik.items()}}
    print("aday", aday, "açık", acik, round(time.time() - t0), flush=True)
    P["arsiv"], P["bagimsiz"], B, OR = {}, {}, {}, {}
    for t in O:
        s7.puan_ogrenme(P, H, O, B, OR, Lp, E0, N0, T, ks, t, acik)
    for t in GZ:
        s7.puan_bagimsiz(P, B, OR, Lp, T, ks, t, *GZ[t], acik)
    P["katsayi"] = {a: {p: np.round(s7.katsayi(b["G"].sum(0), b["hh"].sum(0), s7.sutunlar(ks, acik, a), c)[s7.PEN.index(p)], 2).tolist() for p in ("h3", "h4", "h5")} for a, b in B["gefsr"].items()}
    print("bitti", round(time.time() - t0), flush=True)
    return json.loads(json.dumps(P))


def yedii_ikisi() -> None:
    """Yayımlanmış girdiyle (yeniden üretim denetimi) ve bilinen günlerle → `.cache/7k/yedii_{eski,yeni}.json`"""
    for ad, yol in (("eski", s7.OZ), ("yeni", DURUM)):
        h = OZ / f"yedii_{ad}.json"
        if not h.exists():
            with _klasor(yol):
                h.write_text(json.dumps(yedii(), ensure_ascii=False), encoding="utf-8")


ONCEKI = [("7D.4 endekslerin ek katkısı", "araclar/endeks_katki.py", "temiz", "Endeksler koşudan en az 4 gün öncede biten üç günün ortalaması; 7 günle de yinelenmiş."),
          ("7D.5 endekslerin birlikte işareti", "araclar/endeks_kosul.py", "temiz", "Koşudan 4 ve 11 gün öncesi."),
          ("7D.6 dolaşım göstergesi", "araclar/endeks_duzen.py", "temiz", "AO ve NAO burada hedefin tanımıdır; girdi 7D.5'in gecikmeli satırlarıdır."),
          ("7D.8 bölgesel soğuk", "araclar/endeks_bolge78.py", "temiz", "Son gün 4 ve 11 gün öncesi; koşu gününden yeni değer yoktur."),
          ("7D.9 olasılık düzeltmesi", "araclar/kalibrasyon79.py", "temiz", "7D.8'in girdilerini kullanır."),
          ("MJO'nun önden uyarısı", "araclar/mjo_olcum.py", "tahmin değil", "Fazdan sonraki haftaların bileşimidir; en kısa gecikme 7 gün, uygulamadaki kural 14 ve 21 gündür. Kış kış dışarıda bırakma sınavı sonraki kışları da görür."),
          ("7E SubX bölgesel alanlar", "araclar/alan7e.py", "temiz", "Yalnız model alanları."),
          ("7F motoru", "havadrm/analysis/motor7f.py", "temiz", "Endeksler yalnız bağlam, hiçbir payı değiştirmez."),
          ("7G geçmiş tahmin sınaması", "araclar/sinama7g.py", "temiz", "Girdi yalnız tahmin üyeleri; endeks, kar ya da deniz sıcaklığı girmez. Normaller ve kayma önceki kışlardandır. GEFS satırları (ge) kış dışarıda bırakarak öğrenir, zaman sırası yoktur; bu orada yazılıdır."),
          ("7I yalnız model puanları (ham, kayması çıkarılmış, sönümlü)", "araclar/sinama7i.py", "temiz", "Durum girdisi yok."),
          ("7I dolaşım, vorteks, jet, blokaj, basınç, QBO kaynakları", "araclar/sinama7i.py", "temiz", "D−7..D−1 günlük ortalamaları; canlıda D sabahı çözümlemeden vardır. ERA5 ile GFS çözümlemesinin farkı ayrıca ölçülmedi."),
          ("7J köprüsü", "araclar/sinama7j.py", "temiz", "Vorteks D−5..D−1, deniz D−11..D−7."),
          ("7J rejim tabloları", "araclar/rejim7j.py", "temiz", "Endeksler yalnız tanımların doğrulanmasında; rejim başlangıcı D−3..D−1."),
          ("7J benzerleri", "araclar/sinama7j.py", "temiz", "Son 3 ve 7 günün haritası; endeks yok.")]
"""Endeks ya da geç gelen gözlem kullanan önceki sonuçların okumayla denetimi: (sonuç, dosya, durum, açıklama)."""


def nao_denetimi() -> dict:
    """Yayımlanmış 7I ve 7J sayıları ile o sabah gerçekten bilinen günlerden (`BILINEN`) yeniden hesaplananlar. 7I'nın dosyaları değişmez."""
    E, Y = (json.loads((OZ / f"yedii_{x}.json").read_text(encoding="utf-8")) for x in ("eski", "yeni"))
    P = json.loads(u.PUAN.read_text(encoding="utf-8"))
    yeniden = all(P[k] == E[k] for k in ("uzun_kayit", "ekleme", "denetim", "arsiv", "bagimsiz"))
    B = ("ao", "nao", "pna", "mjo", "enso", "sst", "kar", "hepsi", "butun_tekler", "benzerler")
    out = {"yeniden_uretim": yeniden, "bilinen": {k: list(v) for k, v in BILINEN.items()}, "secilen": {"once": P["secilen_durum"]["acik"], "sonra": Y["secilen_durum"]["acik"]}, "tablo": [], "ozet": {}, "onceki": [dict(zip(("sonuc", "dosya", "durum", "aciklama"), q)) for q in ONCEKI]}
    kanit = lambda q: "artı" if q[1] > 0 else "eksi" if q[2] < 0 else "yok"
    yz = lambda q: [yv(100 * x, 2) for x in q]

    def ekle(ad, blok, p, a, q, r):
        out["tablo"].append({"sonuc": ad, "kaynak": blok, "pencere": p, "alan": a, "once": yz(q), "sonra": yz(r), "degisti": kanit(q) != kanit(r)})
    for t, ad in (("gefsr", "7I ekleme, GEFS yeniden tahmini"), ("ecr", "7I ekleme, ECMWF yeniden tahmini")):
        for b in B:
            for p in ("h3", "h4", "h5", "uzun"):
                for a, q in E["ekleme"][t][b][p].items():
                    ekle(ad, b, p, a, q, Y["ekleme"][t][b][p][a])
    for t in ("ec", "ge"):
        for b, X in E["denetim"][t]["blok"].items():
            for p, q in X.items():
                for a, v in q.items():
                    ekle(f"7I gerçek zamanlı denetim, {t}", b, p, a, v, Y["denetim"][t]["blok"][b][p][a])
    for b in ("hepsi", *(f"yalniz_{x}" for x in B[:7]), *(f"arti_{x}" for x in B[:7])):
        for p in ("h3", "h4", "h5"):
            for a, q in E["uzun_kayit"]["kume"][b][p].items():
                ekle("7I uzun kayıt (1991–2023), yalnız durumdan", b, p, a, q, Y["uzun_kayit"]["kume"][b][p][a])
    for t in ("gefsr", "ecr"):
        for k in ("model", "birlesim", "durum", "benzer"):
            for p in ("h3", "h4", "h5"):
                for a, q in E["arsiv"][t][k].items():
                    ekle(f"7I son motor, {t}", k, p, a, q[p]["mse"], Y["arsiv"][t][k][a][p]["mse"])
    T = out["tablo"]
    for ad in dict.fromkeys(q["sonuc"] for q in T):
        L = [q for q in T if q["sonuc"] == ad]
        f_ = [abs(q["sonra"][0] - q["once"][0]) for q in L]
        out["ozet"][ad] = {"satir": len(L), "en_buyuk_fark": yv(max(f_), 2), "ortalama_fark": yv(np.mean([q["sonra"][0] - q["once"][0] for q in L]), 3), "kaniti_degisen": [[q["kaynak"], q["pencere"], q["alan"], q["once"], q["sonra"]] for q in L if q["degisti"]]}
    out["ogrenilen_katsayi"] = {"once": E["katsayi"], "sonra": Y["katsayi"], "not": "7I'nın yayımlanmış öğrenilen dosyası değiştirilmedi. Yeniden öğrenilse yalnız t850'nin NAO katsayısı değişirdi."}
    # 7J'nin endeks × rejim sınaması
    s.SINIRLI = False                                                     # yayımlandığı motorla; fark yalnız endeks günlerinden gelsin
    X = json.loads(y.PUAN.read_text(encoding="utf-8"))["endeks"]
    R13, R20 = s.kosular("gefsr", 2013), s.kosular("gefsr", 2020)
    Q13, Q20 = s.kaynaklar(R13, s.era(2013)), s.kaynaklar(R20, s.era(2020))
    Z = {}
    for ad, yol in (("once", s7.OZ), ("sonra", DURUM)):
        with _klasor(yol):
            G, K = s.endeks_sina(Q13), s.endeks_sina(Q20, 2020, s.KIL[0], s.KIL[0])
            Z[ad] = s._endeks_ozet(G, K)
    s.SINIRLI = True
    D = {ad: {tuple(q[:5]): q for q in Z[ad]["satir"]} for ad in Z}
    kz = [abs(D["sonra"][k][6] - q[6]) for k, q in D["once"].items()]
    out["endeks_rejim"] = {"yeniden_uretim": Z["once"]["satir"] == X["satir"], "sinama": Z["once"]["sinama"], "anlamli": {k: v["anlamli"] for k, v in Z.items()}, "tekrarlanan": {k: [[q["endeks"], q["rejim"], q["pencere"], q["alan"], {t: v and [*v["kazanc"], v["p"]] for t, v in q["kilitli"].items()}] for q in v["tekrarlanan"]] for k, v in Z.items()},
                           "tekrarlanan_kosullu": {k: v["tekrarlanan_kosullu"] for k, v in Z.items()}, "en_buyuk_fark": yv(max(kz), 2), "ortalama_fark": yv(np.mean(kz), 3)}
    return out


# --- 4. öğrenilen aralığın dışındaki deniz -------------------------------------------------------------------------

ESKI = "266cf57"                                                         # 7J: sınırsız köprünün son işlenmiş öğrenmesi


def deniz_gun(C: s.Canli) -> dict:
    """Bir sabahın deniz girdisi ve sınırın haritadaki etkisi: aynı öğrenme, durum aralığa indirilmeden ve indirilerek. `deniz_canli` ile aynı biçim, yalnız uzun dönemler."""
    A = copy.copy(C)
    A._c, A.z = {}, C.L.kopru_durumu(C.hafta2, C.z0, False)
    q = {"girdi": C.sinir, "deniz": dict(zip(("boy", "en_buyuk"), (yv(x, 2) for x in C.L.deniz_ucu(C.z0)))), "satir": []}
    for p in ("s12", "s15", "h3", "s17", "s19", "h4", "s24", "s26", "h5"):
        for a in ALAN:
            o, n = A.tahmin(p, a), C.tahmin(p, a)
            q["satir"].append({"pencere": p, "alan": a, "fark_rms": yv(dj.rms(n["aday"] - o["aday"]), 2), "fark_en_cok": yv(np.abs(n["aday"] - o["aday"]).max(), 2)})
    return q


def gun_denetimi(gun: str) -> dict:
    """Tek sabahın denetimi; izlenen dosyaya yazmaz. Biri çıkmazsa öbürü yine döner, "hata" nedenini taşır."""
    C, out = s.Canli(gun), {"hata": {}}
    for ad, f_ in (("canli_uye", lambda: canli_uye((gun,), ("h3", "h4", "h5"), {gun: C})[gun]), ("deniz_canli", lambda: deniz_gun(C))):
        try:
            out[ad] = {gun: f_()}
        except (ValueError, KeyError, IndexError) as e:
            out["hata"][ad] = f"{type(e).__name__}: {e}"
    return out


def deniz_canli(gunler=tuple(dj.GUN)) -> dict:
    """Canlı günlerde aralık dışına çıkan girdiler ve sınırın etkisi: önceki yayımlanmış öğrenme (depodaki son işlenmiş dosya, sınırsız) ile bugünkü, yan yana. Değerler gösterilen sapmadır."""
    import io
    import subprocess
    g = lambda yol: subprocess.run(["git", "show", f"{ESKI}:{yol}"], cwd=KOK, capture_output=True, check=True).stdout
    L = y.yukle()
    with np.load(io.BytesIO(g("havadrm/data/ufuk7j.npz"))) as z:
        Vo = {k: z[k] for k in z.files}
    onceki = y.Ogrenilen(Vo | {k: v for k, v in L.V.items() if k.startswith("sinir_")} | {"nao_sinir": np.array([-1e9, 1e9])}, L.L7, json.loads(g("havadrm/analysis/ufuk7j.json")))
    out = {}
    for gun in gunler:
        A, B = s.Canli(gun, onceki), s.Canli(gun, L)
        A.z = onceki.kopru_durumu(A.hafta2, A.z0, False)
        q = {"girdi": B.sinir, "deniz": dict(zip(("boy", "en_buyuk"), (yv(x, 2) for x in L.deniz_ucu(B.z0)))), "satir": []}
        for p in ("s12", "s15", "h3", "s17", "s19", "h4", "s24", "s26", "h5"):
            for a in ALAN:
                o, n = A.tahmin(p, a), B.tahmin(p, a)
                q["satir"].append({"pencere": p, "alan": a, "acik": [bool(o["acik"]), bool(n["acik"])], "istanbul": [yv(X.nokta(p, a, "aday")["deger"], 2) for X in (A, B)], "istanbul_eski_motor": yv(A.nokta(p, a, "eski")["deger"], 2),
                                   "deniz_istanbul": [yv(dj.bolge_agirligi("istanbul") @ x["ic"]["deniz"].ravel(), 2) for x in (o, n)], "deniz_rms": [yv(dj.rms(x["ic"]["deniz"]), 2) for x in (o, n)], "harita_rms": [yv(dj.rms(x["aday"]), 2) for x in (o, n)], "fark_rms": yv(dj.rms(n["aday"] - o["aday"]), 2),
                                   "fark_en_cok": yv(np.abs(n["aday"] - o["aday"]).max(), 2)})
        out[gun] = q
        print(gun, q["girdi"], q["deniz"], *q["satir"], sep="\n", flush=True)
    return out


def deniz_deneyi() -> dict:
    """2007–2020 koşularında deniz durumu hiç aralık dışına çıkmadığından sınır orada sınanamaz. Burada aralık bilerek daraltılır: köprü yalnız deniz sıcaklığı ılımlı kışlardan (sınanan kış dışında, uçluğu en düşük üçte iki) öğrenilir,
    uç deniz sıcaklıklı kışlarda (en yüksek üçte bir) yalnız gözlemden ileri taşınır. Zaman sırası korunmaz: tahmin sınaması değil, sınırın doğrusal uzatmadan iyi olup olmadığının sınamasıdır."""
    A = s.era(2023)
    T, Is = s.Gunler(A, s.gunler(A), (-7, 0)), s.gunler(A, 5, "11-15", "02-20")
    B, K = s.Gunler(A, Is, (-5, 0)), A["kis"][Is]
    kume = y.AYAR["kume"]
    v = y.yuk(T("n_sst"), kume["n_sst"])
    r = np.sqrt(((T("n_sst") @ v) ** 2).sum(1))
    W = np.unique(T.K)
    uc = {int(w): r[T.K == w].max() for w in W}
    sira = sorted(uc, key=uc.get)
    dis, ic_ = sira[-len(sira) // 3:], sira[:-(len(sira) // 3) or None]
    ic_ = [w for w in ic_ if w not in dis]
    m = np.isin(T.K, ic_)
    Tm = s.Gunler(A, T.I[m], (-7, 0))
    I = s.Islec(Tm, 9999)
    te = np.nonzero(np.isin(K, dis))[0]
    z = I.bugun(B, te).astype("f8")
    q, o = y.sinirla(z, I.sinir, I.boy)
    d = o[:, -1] < 1                                                      # denizi aralık dışına çıkan günler
    nd = sum(I.boy[:-1])
    S = {"sınırsız": z, "sınırlı": q, "denizsiz": np.where(np.arange(z.shape[1]) < nd, q, 0)}
    out = {"ogrenme_kisi": len(ic_), "sinama_kisi": len(np.unique(K[te][d])), "gun": int(d.sum()), "toplam_gun": len(te), "kalan_ortanca": yv(np.median(o[d, -1])), "tablo": {}}
    for p in ("h3", "h4", "h5"):
        a_, b_ = u.PENCERE[p]
        U = y.ust(I.G, (a_ + b_) / 2 - y.BAS)
        for a in ALAN:
            Y = A[f"c_{a}"][Is[te][d][:, None] + np.arange(a_, b_ + 1)].mean(1)
            e = {k: ((x[d] @ U.T @ I.M[a] - Y) ** 2).sum(-1) for k, x in S.items()}
            yy, k = (Y ** 2).sum(-1), K[te][d]
            out["tablo"][f"{a}/{p}"] = {ad: dj.fark(e[x], e[t], yy, k) for ad, x, t in (("sınırlı, sınırsıza göre", "sınırlı", "sınırsız"), ("sınırlı, denizsize göre", "sınırlı", "denizsiz"), ("sınırsız, denizsize göre", "sınırsız", "denizsiz"))}
    for k, x in out["tablo"].items():
        print(k, x, flush=True)
    return out


# --- 5. ekranın okuduğu özet ---------------------------------------------------------------------------------------

def ozet() -> dict:
    """`ye.json` "motor" anahtarının metinleri ve sayıları: {"uye": [cümle], "etkin": {pencere: üye}, "nao": [cümle], "deniz": [cümle]}. Sayılar bu dosyanın öbür bölümlerindendir; "etkin" payların sınanmasındaki sayıdır (850 hPa bölge ortalaması)."""
    J = json.loads(CIKTI.read_text(encoding="utf-8"))
    v = lambda x, h=1: f"{x:.{h}f}".replace(".", ",")
    G = J["canli_uye"]["2026-12-29"]["pencere"]
    k, h = ({p: G[p]["alan"]["t850/kutu"][n] for p in G} for n in ("N_pay", "N_hata"))
    A = [q for q in J["uye"]["tablo"] if q["pencere"] in ("h3", "s17", "s19", "h4", "s24", "h5")]
    f_ = lambda a, n: v(np.mean([q["kazanc_7j"][n][0] for q in A if q["alan"] == a]), 2)
    N, E, D = J["nao"], J["nao"]["ozet"]["7I ekleme, GEFS yeniden tahmini"], J["deniz_canli"]["2026-12-29"]
    nt = {(q["sonuc"], q["kaynak"], q["pencere"], q["alan"]): q for q in N["tablo"]}["7I ekleme, GEFS yeniden tahmini", "nao", "uzun", "t850"]
    sst = next(q for q in D["girdi"] if q["blok"] == "n_sst")
    en = max(q["fark_rms"] for q in D["satir"] if q["alan"] == "z500")
    return {"uye": ["16. günden başlayan ve daha sonraki dönemlerin tahminleri 93 üyeden kurulur: 28, 27 ve 26 Aralık'ta başlayan üç GEFS koşusunun 31'er üyesi. 29 Aralık koşusu kesim saatine kadar yalnız 16. güne ulaşmıştı, bu yüzden bu dönemlere girmez. 29–35. günlere yalnız iki koşu yetişir, 62 üye.",
                    "Üç koşu aynı tarihe 1, 2 ve 3 gün daha uzaktan bakar ve birbirinden bağımsız değildir. Eski koşunun üyesi daha az sayılır.",
                    f"16–28. günlerde bu üyelerin ortalaması yaklaşık {h['h3']} ile {h['h4']} bağımsız üyenin ortalaması kadar isabetlidir. Bir olayı gösteren üye payının sıradan oynaklıktan ayrılıp ayrılmadığına bakarken sayı {v(k['h3'], 0)} ile {v(k['h4'], 0)} arasına iner.",
                    f"Geçmiş sınama 11 üyeyle yapıldı. ECMWF arşivinde üye sayısı 11'den 50'ye çıkarılınca geliştirilen tahminin temel tahmine üstünlüğü 15–35. günlerde ortalama olarak 500 hPa yüksekliğinde {f_('z500', '11')} puandan {f_('z500', '50')} puana, 850 hPa sıcaklığında {f_('t850', '11')} puandan {f_('t850', '50')} puana indi. Geliştirilen tahminin kazancının bir bölümü az üyenin gürültüsünü bastırmaktandır; çok üyeyle küçülür."],
            "etkin": {p: round(x) for p, x in k.items()},
            "nao": ["Geçmiş sınamaların bir bölümü, o sabah henüz yayımlanmamış endeks, kar ve deniz sıcaklığı değerlerini de kullanmıştı. Bütün bu sonuçlar yalnız o sabah bilinen günlerle yeniden hesaplandı.",
                    f"Hiçbir karar değişmedi. NAO'nun 16–35. günde 850 hPa sıcaklığına katkısı {v(nt['once'][0], 2)} puandan {v(nt['sonra'][0], 2)} puana indi. 7I tablolarındaki en büyük değişim {v(max(q['en_buyuk_fark'] for q in N['ozet'].values()), 2)} puandır.",
                    "7D–7G aşamalarının sınamaları en az 4 gün eski endeks değerleriyle yapılmıştı; onlarda hata yoktur."],
            "deniz": [f"29 Aralık'ta deniz sıcaklığı düzeni, 1960–2023 kışlarında görülenlerin hepsinden uçtadır ({v(D['deniz']['boy'])}; en büyüğü {v(D['deniz']['en_buyuk'])}). Köprü artık bu girdiyi öğrendiği aralığın kenarına indirir; girdiden kalan pay yüzde {100 * sst['kalan']:.0f}.",
                      f"Bunun haritadaki etkisi küçüktür: 500 hPa yüksekliğinde en çok ortalama {v(en)} metre.",
                      "2007–2020 koşularının hiçbirinde deniz bu aralığın dışına çıkmamıştı. Sınırın tahmini iyileştirdiği kanıtlanmadı; yalnız sınanmamış bir büyümeyi önler."]}


if __name__ == "__main__":
    is_, ek = sys.argv[1], sys.argv[2:]
    if is_ == "canli_indir":
        canli_indir()
    elif is_ == "durum":
        durum(*ek)
    elif is_ == "uye":
        yaz(uye=uye_deneyi())
    elif is_ == "gecikme":
        yaz(gecikme=gecikme_deneyi())
    elif is_ == "canli_uye":
        yaz(canli_uye=canli_uye(), beceri_beklenen=beceri_beklenen(), agirlik=agirlik_denetimi())
    elif is_ == "deniz":
        yaz(deniz_canli=deniz_canli(), deniz_deneyi=deniz_deneyi())
    elif is_ == "nao":
        yaz(nao=nao_denetimi())
    elif is_ == "ozet":
        yaz(ozet=ozet())
    elif is_ == "yedii":
        yedii_ikisi()
    elif is_ == "bagimlilik":
        B = bagimlilik()
        yaz(bagimlilik=B)
        y._bag.cache_clear()
        yaz(bagimlilik=B | {"sinama": sinama_kalibre()})
