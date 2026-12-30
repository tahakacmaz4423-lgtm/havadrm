"""7K erken sistem takibi: üye olaylarından (`sinama7k`), yön senaryolarından (`yol7k`) ve denetimden (`denetim7k.json`) `<GÜN>/ye.json` ile `ye-*` haritalarını yazar.

    python -m araclar.takip7k GÜN KLASÖR      # ağ yok, ~15 sn; önce `sinama7k canli` ve `yol7k canli GÜN` çalışmış olmalı

Yalnız o sabah bilinen kullanılır: GÜN 00 UTC GEFS koşusu kesimde yayımlanmış son güne kadar (araştırma günlerinde 16. gün), önceki koşular tam. Tek sabahı `havadrm.sabah35.takip` yürütür. Aday kaydı ve düzeyi `sinama7k`nındır, burada yeniden karar verilmez.

  ye-<kimlik>            adayı bugün gösteren üyelerin (GEFS) ortalaması, gün gün: hedeften `ONCE` gün önce … `SONRA` gün sonra. Üyelerin hepsinin olduğu günler
  ye-<kimlik>-<GGAA>     aynı takvim günleri (hedef ±2), yalnız o koşunun adayı gösteren üyeleri. Hedefe yetişmeyen ya da hiç üyesi göstermeyen koşunun haritası yoktur
  ye-yol-<bölge>         ana dönemde soğuğun en çok o bölgeye yöneldiği üyelerin takvim günlerine göre ortalaması (ikinci dönem: ye-yol2-<bölge>)
Alanlar: z500, t850, msl ve 1991–2020'ye göre sapmaları (z500n, t850n, msln), `b` ızgarası; saat GÜN 00 UTC'den. Üyelerin vadeye bağlı kayması çıkarılmıştır. Bu ortalamalar tahmin değildir: seçilmiş üyelerdir.

ye.json payları 0–1'dir. Sözleşmeden fazlası: alt/ust modelin sıradan günlerdeki %5–95 aralığıdır (`siradan`), payın kendi belirsizliği `pay_aralik`tadır; `gecmis` tek tek koşulardır (her biri 31 üye), o sabahki birleşik kayıt `defter`dedir.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from araclar import olay7k as ao, sinama7k as c, ufuk7i as u7, yol7k as d
from havadrm.analysis import erken7k as e, harita_paket as hp, olay7k as o, rapor7k as r, senaryo7j as sj, ufuk7i_senaryo as s, yol7k as y

KOK, ALAN, G1 = Path(".cache/7k"), ("z500", "t850", "msl"), np.timedelta64(1, "D")
OLCEK = {"z500": 1, "t850": .1, "msl": .1, "z500n": 1, "t850n": .05, "msln": .1}
ONCE, SONRA = 10, 2
KAYNAK = "hesap: yalnız bu gidişi gösteren {n} GEFS üyesinin ortalaması, kayması düzeltilmiş; {k}; tahmin değildir"
SOZ = {"n": "1991–2020'ye göre sapma", "": "mutlak değer"}
BA = o.BA[:5]


def gun_no(t: str) -> int:
    return int(np.datetime64(t).astype(int))


def tarih(g) -> str:
    return str(np.datetime64(int(g), "D"))


def bosalt(x):
    """NaN → None: olağanı bilinmeyen vade."""
    return {k: bosalt(v) for k, v in x.items()} if isinstance(x, dict) else [bosalt(v) for v in x] if isinstance(x, list) else None if isinstance(x, float) and x != x else x


class Takip:
    def __init__(self, gun: str, klasor, denetim: dict | None = None):
        """denetim: {"canli_uye", "deniz_canli"} bu günün üye ve deniz denetimi (`denetim7k.gun_denetimi`); verilmezse `denetim7k.json`daki araştırma günleri."""
        self.gun, self.k, self.D, self.denetim = gun, Path(klasor) / gun, gun_no(gun), denetim
        self.A = json.loads((ao.yer() / f"aday_{gun}.json").read_text(encoding="utf-8"))
        self.E = json.loads(Path("havadrm/analysis/erken7k.json").read_text(encoding="utf-8"))
        X = json.loads((KOK / "ek_sinama7k.json").read_text(encoding="utf-8"))["oynaklik"]
        self.T, self.us = X["tablo"], X["us"]
        self.H, self.EC = c.bilinenler(gun)
        self.C = d.Canli(gun)
        self.K = {k.ad: k for k in self.C.K if k.kay == "gefs"}
        # koşu geçmişi: elde olaylı kaydı olan bütün koşular ve dünden sayılarıyla taşınanlar
        self.kosu = [c.kosu_ac(q) for q in self.A.get("eski_kosu", [])] + [q for k in sorted(self.K.values(), key=lambda k: k.d) if (q := c.canli_kosu("gefs", k.ad, k.son))]
        self.kosu.sort(key=lambda k: k["D"])
        self.goster = {}
        self.L = u7.u.yukle()
        self.yol = json.loads((ao.yer() / f"yol_{gun}.json").read_text(encoding="utf-8"))
        self.yolz = np.load(ao.yer() / f"yol_{gun}.npz")

    # --- üyeler ve ortalamaları -------------------------------------------------------------------------------------

    @staticmethod
    def gosteren(k: dict, b: int, g: int) -> np.ndarray:
        """Koşuda, hedefi g olan beş günlük pencerede asil soğuğu başlayan üyeler."""
        v, O = g - k["D"], k["O"][b]
        if not 0 <= v < c.N or k["n"][v, b] < 2:
            return np.zeros(0, int)
        return np.unique(O["uye"][O["asil"] & (np.abs(O["ilk"] - v) <= o.YARI_PENCERE)])

    def normal(self, a: str, g: np.ndarray) -> np.ndarray:
        for q in g:
            if (a, int(q)) not in self.goster:
                self.goster[a, int(q)] = self.L.gosterim(a, np.array([q]).astype("M8[D]"))[0]
        return np.stack([self.goster[a, int(q)] for q in g])

    def ortala(self, L: list[tuple], g: np.ndarray) -> tuple[np.ndarray, dict]:
        """L: (`yol7k.Kosu`, üyeler); g: takvim günleri. → (üyelerin hepsinin bulunduğu günler, {alan: [gün, 25, 89]})."""
        n, top, say = sum(len(m) for _, m in L), {a: np.zeros((len(g), 25, 89)) for a in ALAN}, np.zeros(len(g), int)
        for k, m in L:
            j = g - int(k.d.astype(int))
            v = (j >= 0) & (j < 36)
            for a in ALAN:
                X = np.full((len(m), len(g), 25, 89), np.nan)
                X[:, v] = k.M[a][m][:, j[v]]
                top[a] += X.sum(0)                                        # eksik gün eksik kalır: o günün ortalaması yazılmaz
            say += np.isfinite(X[:, :, 10, 40]).sum(0)
        ic = say == n
        g = g[ic]
        out = {}
        for a in ALAN:
            out[a] = top[a][ic] / n
            out[a + "n"] = out[a] - self.normal(a, g)
        return g, out

    def ayrilma(self, L: list[tuple], g0: int) -> int | None:
        """Hedeften geriye kesintisiz kaç gün: 500 hPa'da alanın en az %`AYRI`'i aynı koşuların öbür üyelerinden ayrı (yanlış bulgu oranı %10). Ayrılma yoksa None."""
        g = np.arange(g0 - ONCE, g0 + 1)
        S, F = (np.full((sum(len(m) for _, m in L), len(g), 25, 89), np.nan, "f4") for _ in range(2))
        n = 0
        for k, m in L:
            j = g - int(k.d.astype(int))
            v = (j >= 1) & (j < 36)
            for X, Y in ((S, k.S), (F, k.F)):
                X[n:n + len(m), v] = Y["z500"][m][:, j[v]]
            n += len(m)
        if n < y.EN_AZ_UYE:
            return None
        G = y.bilesik(S, F)[2]
        w = (np.cos(np.radians(y.LA)) * y.s7.BOL)[:, None] * np.ones(len(y.LO))
        pay = (G * w).sum((1, 2)) / w.sum()
        i = len(g)
        while i > 0 and pay[i - 1] * 100 >= d.AYRI:
            i -= 1
        return len(g) - 1 - i if i < len(g) else None

    def paket(self, urun: str, g: np.ndarray, Z: dict, n: int, A: dict) -> list[int]:
        saat = [24 * int(q - self.D) for q in g]
        for a in OLCEK:
            A[f"{urun}/{a}"] = hp.yaz(self.k, urun, a, {"b": (saat, Z[a][..., s.IZ_LO])}, KAYNAK.format(n=n, k=SOZ["n" if a[-1] == "n" else ""]), OLCEK[a])
        return saat

    # --- adaylar -----------------------------------------------------------------------------------------------------

    def gecmis(self, b: int, g: int) -> list[dict]:
        """Bugünkü hedefin tek tek koşulardaki hâli."""
        out = []
        for k in self.kosu:
            z = next((q for q in c.satirlar([k], b, k["D"], self.T, self.us) if q["gun"] == g), {"pay": None})
            q = {"kosu": tarih(k["D"]), "vade": g - k["D"], "uye": None, "toplam": k["uye"] if "O" not in k else len(self.K[k["ad"]].M["z500"]), "pay": None, "olagan": None, "alt": None, "ust": None, "siddet": None, "merkez": tarih(g), "son": tarih(k["D"] + min(k["son"], c.N - 1)), "durum": e.durum(z)}
            if "O" not in k:                                              # taşınan koşu: yalnız sayılar
                v = q["vade"]
                if z["pay"] is not None:
                    q |= {x: z[x] for x in ("uye", "toplam", "pay", "olagan", "p")} | {"alt": z["siradan"][0], "ust": z["siradan"][1], "pay_aralik": [z["alt"], z["ust"]], "siddet": round(float(s_), 1) if (s_ := k["siddet"][v, b]) == s_ else None}
                elif 0 <= v < c.N and k["n"][v, b] >= 2:
                    q |= {"uye": int(k["K"]["asil"][v, b]), "toplam": int(k["n"][v, b]), "durum": "sayılmadı"}
            elif z["pay"] is not None:
                m = self.gosteren(k, b, g)
                O = k["O"][b]
                w = O["asil"] & (np.abs(O["ilk"] - q["vade"]) <= o.YARI_PENCERE)
                q |= {x: z[x] for x in ("uye", "toplam", "pay", "olagan", "p")} | {"alt": z["siradan"][0], "ust": z["siradan"][1], "pay_aralik": [z["alt"], z["ust"]], "siddet": round(float(O["siddet"][w].mean()), 1) if w.any() else None}
                if len(m) != z["uye"]:
                    raise ValueError(f"{k['ad']} {BA[b]} {g}: üye sayısı tutmuyor")
            elif 0 <= q["vade"] < c.N and k["n"][q["vade"], b] >= 2:       # koşu günü görüyor, ama bu yakınlıkta olağan sıklık arşivde ölçülmemiş: üye sayısı verilir, pay hesabına girmez
                q |= {"uye": len(self.gosteren(k, b, g)), "toplam": int(k["n"][q["vade"], b]), "durum": "sayılmadı"}
            out.append(q)
        return out

    def birlikte(self, H: list[dict], b: int, g: int) -> dict:
        """Adayı gösteren üyelerin kaçında, kendi soğuğunun başlangıcına en çok 3 gün uzakta başka bölgede de asil soğuk başlıyor."""
        S = {x: 0 for x in BA if x != BA[b]}
        for k in H:
            for m in self.gosteren(k, b, g):
                O = k["O"][b]
                t = O["ilk"][(O["uye"] == m) & O["asil"] & (np.abs(O["ilk"] - (g - k["D"])) <= o.YARI_PENCERE)].min()
                for j, x in enumerate(BA):
                    if j != b:
                        Q = k["O"][j]
                        S[x] += int((np.abs(Q["ilk"][(Q["uye"] == m) & Q["asil"]] - t) <= e.YAKIN).any())
        return S

    def aday(self, a: dict, U: dict, P: dict) -> dict:
        b, g = BA.index(a["bolge"]), gun_no(a.get("olculen") or a["hedef"]["merkez"])
        z = next(q for q in c.satirlar(self.H, b, self.D, self.T, self.us) if q["gun"] == g)
        if (z["pay"], z.get("uye")) != (a["pay"], a.get("uye")):
            raise ValueError(f"{a['kimlik']}: aday kaydı bugünkü hesapla aynı değil")
        H = [k for k in self.H if k["ad"] in {w["kosu"] for w in z["kosular"]}]      # paya giren koşular; olağan sıklığı ölçülmemiş yakın vadeli koşu ortalamaya da girmez
        x = bosalt(c.ayrinti(H, self.EC, b, g))
        L = [(self.K[k["ad"]], m) for k in H if len(m := self.gosteren(k, b, g))]
        n, kb = sum(len(m) for _, m in L), x.get("haftada_kaybolur")
        if n != z["uye"]:
            raise ValueError(f"{a['kimlik']}: ortalamadaki üye sayısı paydakiyle aynı değil")
        gc = self.gecmis(b, g)
        q = {"kimlik": a["kimlik"], "bolge": a["bolge"], "bolge_ad": o.BOLGE_AD[a["bolge"]], "tur": "soguk", "tur_ad": "soğuk girişi", "duzey": a["duzey"], "kaynak": a["kaynak"], "tek_kaynak": len({"ecmwf" if k in ("ifs", "aifs") else k for k in a["kaynak"]}) < 2,
             "durum": a["durum"], "ilk_gorulme": a["ilk_gorulme"], "ilk_kosu": tarih(gun_no(a["ilk_gorulme"]) - (not a["gecmis"][0]["yeni_kosu_goruyor"])),
             "hedef": {"merkez": tarih(g), "ilk": tarih(g - 2), "son": tarih(g + 2)}, "eski_merkez": a["hedef"]["merkez"] if a.get("olculen") and a["olculen"] != a["hedef"]["merkez"] else None, "vade": g - self.D,
             "destek": {"uye": z["uye"], "toplam": z["toplam"], "pay": z["pay"], "olagan": z["olagan"], "etkin": round(z["etkin"]), "aralik": z["siradan"], "pay_aralik": [z["alt"], z["ust"]]}, "kuvvetli": {"uye": z["kuvvetli"], "olagan": z["kuvvetli_olagan"]},
             "siddet": x.get("siddet"), "sure": x.get("sure"), "baslangic": x.get("baslangic"), "eslik": x["eslik"], "ecmwf": x["ecmwf"], "birlikte": self.birlikte(H, b, g), "haftada": kb, "haftada_kaybolur": bool(kb and kb[1] and kb[0] / kb[1] > .5),
             "gecmis": gc, "defter": [{"gun": w["bilgi"], **{k: w[k] for k in ("vade", "uye", "toplam", "pay", "olagan", "p", "durum", "merkez")}} for w in a["gecmis"]], "oynaklik": {"p": z["p"], "anlamli": z["p"] < e.P_ADAY}, "gecmis_basari": a["gecmis_basari"], "harita": None}
        yakin, yon = q["vade"] + 2 <= y.SON_GERCEK, None
        if yakin:                                                          # ancak 15. güne kadar biten pencerede üyelerin rüzgârı izlenir
            yon = self.C.pencere(r.ad_aralik(q["hedef"]["ilk"], q["hedef"]["son"]), q["hedef"]["ilk"], q["hedef"]["son"], a["bolge"], False)[0]["yon"].get(a["bolge"], {}).get("guzergah")
        q["guzergah"] = {"durum": yon["durum"] if yon else "belirlenemedi", "pay": None, "kesin": False, "metin": yon["metin"] if yon else None}
        if a["durum"] == "yok":
            return q | {"gelisim": None}
        ur, gg = f"ye-{a['kimlik']}", np.arange(max(self.D + 1, g - ONCE), g + SONRA + 1)
        gg, Z = self.ortala(L, gg)
        st, ad = self.paket(ur, gg, Z, n, P), f"{r.ad_aralik(q['hedef']['ilk'], q['hedef']['son'])}, {q['bolge_ad']}"
        U[ur] = {"ad": f"{ad}: soğuğu gösteren {n} üyenin ortalaması, tahmin değildir", "tur": "ye", "uye": n}
        h, kos = 24 * (g - self.D), []
        for k in self.kosu:
            m = self.gosteren(k, b, g) if "O" in k else ()
            if len(m):
                w = f"{ur}-{tarih(k['D'])[8:10]}{tarih(k['D'])[5:7]}"
                g2, Z2 = self.ortala([(self.K[k["ad"]], m)], np.arange(max(self.D + 1, g - 2), g + 3))
                if g in g2:
                    self.paket(w, g2, Z2, len(m), P)
                    U[w] = {"ad": f"{ad}: {r.gun(tarih(k['D']))} koşusunun soğuğu gösteren {len(m)} üyesi, tahmin değildir", "tur": "ye", "uye": len(m), "kosu": f"{tarih(k['D'])}T00:00Z"}
                    kos.append(w)
        i = int(np.flatnonzero(gg == g)[0])
        q["harita"] = {"urun": ur, "saat": [st[0], h, st[-1]], "kosular": kos}
        kutu = lambda x: round(float(o.s7.kutu(x[i], o.BOLGE[a["bolge"]], None)), 1)
        q["gelisim"] = {"uye": n, "bolge": [kutu(Z["t850n"]), kutu(Z["z500n"])], "hedef": r.uclar({k: v[i] for k, v in Z.items()}), "ayrilma": self.ayrilma(L, g)}
        return q

    def ortusen(self, AD: list[dict]) -> None:
        """Aynı bölgede beş günlük pencereleri çakışan adaylar: bugün ikisini birden gösteren üye sayısı (ayrı üyeler)."""
        def uyeler(q):
            b, g = BA.index(q["bolge"]), gun_no(q["hedef"]["merkez"])
            ad = {w["kosu"] for w in next(z for z in c.satirlar(self.H, b, self.D, self.T, self.us) if z["gun"] == g).get("kosular", [])}
            return {(k["ad"], int(m)) for k in self.H if k["ad"] in ad for m in self.gosteren(k, b, g)}
        L = [q for q in AD if q["durum"] != "yok"]
        for q in AD:
            q["ortusen"] = [{"kimlik": x["kimlik"], "ilk": x["hedef"]["ilk"], "son": x["hedef"]["son"], "ortak": len(uyeler(q) & uyeler(x))} for x in L if q in L and x is not q and x["bolge"] == q["bolge"] and x["hedef"]["ilk"] <= q["hedef"]["son"] and q["hedef"]["ilk"] <= x["hedef"]["son"]]

    # --- 35 gün, yönler, dönem ------------------------------------------------------------------------------------------

    def zaman(self) -> list[dict]:
        W = {z["tarih"]: z["bolge"] for z in self.A["zaman"]}
        out = []
        for g in range(1, 36):
            B = W.get(tarih(self.D + g), {})
            out.append({"tarih": tarih(self.D + g), "bolge": {b: {"pay": q["pay"], "olagan": q["olagan"], "alt": q["siradan"][0], "ust": q["siradan"][1], "p": q["p"], "pay_aralik": [q["alt"], q["ust"]]} if (q := B.get(b)) else {k: None for k in ("pay", "olagan", "alt", "ust")} for b in BA}})
        return out

    def yollar(self, U: dict, P: dict) -> dict:
        T, out, met = self.C.og["kosul"]["tablo"], {}, []
        for i, ad in enumerate(self.yol["ana"]):
            Q = self.yol["donem"][ad]
            H = self.C.havuz(np.datetime64(Q["ilk"]), np.datetime64(Q["son"]))[0]
            if [k.ad for k, *_ in H] != [k["kosu"] for k in Q["kosu"] if k["havuzda"]]:
                raise ValueError(f"{ad}: havuz yol kaydıyla aynı değil")
            R = []
            for b in BA:
                x, m = Q["yon"][b], self.yolz.get(f"{Q['npz']}/{b}_uye")
                h = None
                if m is not None and x["uye"]:
                    L = [(k, m[m[:, 0] == j, 1]) for j, (k, *_) in enumerate(H) if (m[:, 0] == j).any()]
                    g, Z = self.ortala(L, np.arange(max(self.D + 1, gun_no(Q["ilk"])), gun_no(Q["son"]) + 1))
                    if len(g):
                        h = f"ye-yol{'' if i == 0 else i + 1}-{b}"
                        self.paket(h, g, Z, x["uye"], P)
                        U[h] = {"ad": f"{ad}, {o.BOLGE_AD[b]}: soğuğu en çok bu yöne giden {x['uye']} üyenin ortalaması, tahmin değildir", "tur": "ye", "uye": x["uye"]}
                R.append({"bolge": b, "ad": o.BOLGE_AD[b], "uye": x["uye"], "toplam": x["toplam"], "pay": round(x["pay"] / 100, 3), "olagan": round(x["olagan"] / 100, 3), "belirgin": x["belirgin"], "ulasan": {"uye": x["ulasan"]["uye"], "pay": round(x["ulasan"]["pay"] / 100, 3), "olagan": round(x["ulasan"]["olagan"] / 100, 3)},
                          "guzergah": x.get("guzergah", {}).get("durum", "belirlenemedi"), "kosul": r.yol_kosul(b, x, T.get(b, {})), "harita": h})
            out[ad] = R
            met.append(r.yol_metin(ad, Q))
        return out | {"ayiran": r.ayiran(T, self.C.og["ayirma"]["ERA5 1960–2022"]["ölçü"]), "kesin": False, "metin": " ".join(met)}

    def donem(self) -> list[dict]:
        """Ana dönemler bölge bölge: kayan pencereler, dönemde soğuğu olan üyeler, süre, haftada kaybolan, koşudan koşuya değişim."""
        out = []
        for ad in self.yol["ana"]:
            Q = self.yol["donem"][ad]
            a, b_ = gun_no(Q["ilk"]), gun_no(Q["son"])
            H = [k for k in self.kosu if k["ad"] in {x["kosu"] for x in Q["kosu"] if x["havuzda"] and x["kaynak"] == "gefs"}]
            R = []
            for b, bo in enumerate(BA):
                Z = [z for z in c.satirlar(self.H, b, self.D, self.T, self.us) if a <= z["gun"] <= b_ and z["pay"] is not None]
                en = min(Z, key=lambda z: (z["p"], z["gun"])) if Z else None      # sıradan oynamadan en çok uzaklaşan pencere
                S, kb, bil, sag = [], 0, 0, set()
                for k in H:
                    O = k["O"][b]
                    m = O["asil"] & (O["ilk"] + k["D"] >= a) & (O["ilk"] + k["D"] <= b_)
                    S += [(int(x), float(q), bool(w)) for x, q, w in zip(O["uzun"][m], O["siddet"][m], O["kuvvetli"][m])]
                    sag |= {(k["ad"], int(x)) for x in O["uye"][m]}
                    if k["son"] < c.N - 1:                                  # yarım koşunun haftaları kesimden sonraki günlere uzanır: sayılmaz
                        continue
                    KY = self.kaybolan(k["ad"])
                    for q, t in zip(O["uye"][m], O["ilk"][m]):
                        v = KY.get((int(q), int(t), b), -1)
                        bil, kb = bil + (v >= 0), kb + (v == 1)
                # koşular: hepsinin gördüğü ortak hedef günlerinin ortalaması
                kos = [(k, {z["gun"]: z for z in c.satirlar([k], b, k["D"], self.T, self.us) if a <= z["gun"] <= b_ and z["pay"] is not None}) for k in self.kosu]
                kos = [(k, z) for k, z in kos if z]
                ort = sorted(set.intersection(*(set(z) for _, z in kos))) if kos else []
                if len(ort) < min(5, len(Z)):                               # kısa gören koşu ortak günleri bitirmesin
                    kos = [(k, z) for k, z in kos if len(z) >= 5]
                    ort = sorted(set.intersection(*(set(z) for _, z in kos))) if kos else []
                R.append({"bolge": bo, "ad": o.BOLGE_AD[bo], "en_yuksek": {"merkez": tarih(en["gun"]), "ilk": tarih(en["gun"] - 2), "son": tarih(en["gun"] + 2)} | {k: en[k] for k in ("uye", "toplam", "pay", "olagan", "siradan", "p")} if en else None,
                          "bakilan": len(Z), "ilk_pencere": tarih(Z[0]["gun"]) if Z else None, "son_pencere": tarih(Z[-1]["gun"]) if Z else None, "ayrilan": sum(z["p"] < e.P_ADAY for z in Z),
                          "gorulen": [Q["ilk"], tarih(min(b_, max(k["D"] + min(k["son"], c.N - 1) for k in H)))] if H else None, "kisa": any(k["D"] + min(k["son"], c.N - 1) < b_ for k in H), "soguk_uye": len(sag), "toplam": 31 * len(H), "ulasan_olagan": round(Q["yon"][bo]["ulasan"]["olagan"] / 100, 3) if all(x["kaynak"] == "gefs" for x in Q["kosu"] if x["havuzda"]) else None, "olay": len(S), "kuvvetli": sum(w for *_, w in S), "sure": [sum(min(x, 4) == q for x, *_ in S) for q in (1, 2, 3, 4)],
                          "siddet": [round(float(q), 1) for q in (np.mean([x[1] for x in S]), *np.percentile([x[1] for x in S], (10, 90)))] if S else None, "kaybolan": [kb, bil],
                          "kosu": [{"kosu": tarih(k["D"]), "pay": round(float(np.mean([z[g]["pay"] for g in ort])), 3), "olagan": round(float(np.mean([z[g]["olagan"] for g in ort])), 3)} for k, z in kos] if ort else [], "ortak": [tarih(ort[0]), tarih(ort[-1])] if ort else None,
                          "aday": [q["kimlik"] for q in self.A["aday"] if q["bolge"] == bo and Q["ilk"] <= (q.get("olculen") or q["hedef"]["merkez"]) <= Q["son"]]})
            hf = []
            p = self.k / "yj.json"
            for q in json.loads(p.read_text(encoding="utf-8"))["donem"].values() if p.exists() else ():
                if q["ilk"] >= Q["ilk"] and q["son"] <= Q["son"] and (I := (q.get("yeni") or {}).get("istanbul")):
                    A = q.get("ayrisma") or {}
                    hf.append({"ad": q["ad"], "ilk": q["ilk"], "son": q["son"], "t850n": [I["t850n"][k] for k in ("deger", "p10", "p90")], "ulasan": A.get("ulasan"), "ulasmayan": A.get("ulasmayan")} | {k: ((q.get("butun") or {}).get("guzergah") or {}).get("turkiye", {}).get(k) for k in ("pay", "normal")})
            for q in R:
                q["metin"] = r.bolge_metin(q)
            G = {"ad": ad, "gun": self.gun, "ilk": Q["ilk"], "son": Q["son"], "kosu": [tarih(k["D"]) for k in H], "bolge": R, "haftalik": sorted(hf, key=lambda q: (q["ilk"], q["son"]))}
            out.append(G | {"metin": r.donem_metin(G, self.era), "tablo": r.donem_tablo(G)})
        return out

    @property
    def era(self) -> dict:
        return json.loads(Path("havadrm/analysis/olay7k.json").read_text(encoding="utf-8"))["era5"]["a_"]

    def kaybolan(self, ad: str) -> dict:
        with np.load(ao.olay_dosya("gefs", ad)) as z:
            m = z["o_tur"] == 0
            return {(int(a), int(b), int(q)): int(v) for a, b, q, v in zip(*(z[f"o_{k}"][m] for k in ("uye", "ilk", "bolge", "kaybolur")))}

    def saat(self) -> dict:
        """Kullanılan son koşuların yayın zamanı: GÜN GEFS koşusunun son kullanılan günü, ECMWF kurumunun koşuları; "sayfa": günün öbür haritalarının kesimi."""
        oku = lambda ad: u7.cn.oku(u7.cn.KOK / self.gun / ad)["bilgi"]["yayin"]
        k, p = [q for q in self.kosu if "O" in q][-1], self.k / "yj.json"          # taşınan koşunun dosyası bugün inmemiş olabilir
        ge = oku(f"gefs_{k['ad'][:8]}.npz")[k["son"] - 1]
        ec = []
        for q in self.EC:
            b = u7.cn.oku(u7.cn.KOK / self.gun / f"{q['kay']}.npz")["bilgi"]
            if b["kosu"][:13].replace("-", "").replace("T", "") != q["ad"]:
                raise ValueError(f"{q['kay']}: yayın zamanı başka koşunun ({b['kosu']}, {q['ad']})")
            ec.append(b["yayin"])
        return {"gefs": ge, "sayfa": ao.SABAH.kesim if ao.SABAH else json.loads(p.read_text(encoding="utf-8"))["kesim"] if p.exists() else ge, "son": k["son"] if k["D"] == self.D else 0} | ({"ecmwf": max(ec)} if ec else {})

    def oynar(self) -> dict:
        """Türkiye'ye soğuk ulaşan haftalık üye payının bağımsız üye karşılığı, haftalık raporun kullandığı kayıttan."""
        p = sj.canli_dosya(self.gun, "json")
        return {ad: q["havuz"]["guzergah"]["turkiye"]["etkin"] for ad, q in json.loads(p.read_text(encoding="utf-8"))["donem"].items()} if p.exists() else {}

    # --- belge ------------------------------------------------------------------------------------------------------------

    def uret(self) -> tuple[dict, dict, dict]:
        U, P = {}, {}
        AD = [self.aday(a, U, P) for a in self.A["aday"] if a["pay"] is not None]
        YK = [r.yakinlasan(a) for a in self.A["aday"] if a["pay"] is None]      # yakın vadede olağan sıklık ölçülmemiştir: pay yazılmaz
        ana = [(self.yol["donem"][q]["ilk"], self.yol["donem"][q]["son"]) for q in self.yol["ana"]]
        ic = lambda q: any(a <= q["hedef"]["merkez"] <= b for a, b in ana[-1:])
        self.ortusen(AD)
        AD.sort(key=lambda q: (q["durum"] == "yok", q["durum"] != "var", not ic(q), q["hedef"]["merkez"], q["bolge"]))
        N = self.normal_farki()
        for q in AD:
            q["kayit_basi"] = self.gun if not self.A["aday"] else min(w["bilgi"] for x in self.A["aday"] for w in x["gecmis"])
            r.aday_yaz(q, self.gun, self.E, N)
        Y, dn = self.yollar(U, P), self.donem()
        m, st = json.loads(Path("havadrm/analysis/denetim7k.json").read_text(encoding="utf-8")) | (self.denetim or {}), self.saat()
        J = {"sema": 1, "gun": self.gun, "uretim": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kesim": max(st["gefs"], st.get("ecmwf", "")), "hukum": r.hukum(AD, dn, self.E), "aday": AD, "zaman": self.zaman(), "donem": dn, "yollar": Y,
             "sinama": r.sinama(self.E, self.sistem_sayisi()), "motor": r.motor(m, self.gun, [q["destek"]["etkin"] for q in AD if q["vade"] >= 18], st, self.oynar())}
        if YK:
            J["yakin"] = YK
        if q := r.yasak(J):
            raise ValueError(f"aday ya da yön metninde yasak söz: {q[:3]}")
        return J, U, P

    def sistem_sayisi(self) -> int:
        """Sınama kışlarında Türkiye'de haftalık ortalamada kaybolan ayrı sistem sayısı; boş makinede tohumdan."""
        p = KOK / "sistem_sayisi.json"
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))["kaybolan"]
        a, b = self.E["sinama"]["kis"]
        S = c.Gercek().sistem(3, range(a, b + 1))
        return int((S["ic"] & (S["kaybolur"] == 1)).sum())

    def normal_farki(self) -> dict:
        """Şiddetin normali ısınmayı izler; haritanınki 1991–2020'dir. {bölge: üyelerin gördüğü günlerde ikisinin ortalama farkı, °C}."""
        g = np.arange(self.D + 1, self.D + 36)
        with np.load("havadrm/data/olay7k.npz") as z:
            F = o.normal(z["normal"], g.astype("M8[D]"), int(z["normal_kis"]))
        G = self.normal("t850", g)
        out = {}
        for i, b in enumerate(BA):
            out[b] = round(float((F[:, i] - o.s7.kutu(G, o.BOLGE[b], None)).mean()), 1)
        return out


def kaydet(R: Takip, U: dict, P: dict, J: dict) -> None:
    """Yalnız `ye-*` kayıtları ve klasörleri yenilenir; önceki çalışmadan kalan fazlası silinir. İçerik aynıysa eski yazılma zamanı korunur."""
    bizim = lambda q: q.startswith("ye-")
    K = hp.katalog_oku(R.k)
    hp.ekle(R.k, U, P, sil=tuple(a for a in K.get("alan", {}) if bizim(a) and a not in P))
    if [q for q in K.get("urun", {}) if bizim(q) and q not in U]:
        with hp.kilit(R.k):
            K = hp.katalog_oku(R.k)
            K["urun"] = {q: x for q, x in K["urun"].items() if not bizim(q) or q in U}
            hp._atomik(R.k / "katalog.json", json.dumps(K, ensure_ascii=False, separators=(",", ":")))
    for q in R.k.glob("ye-*"):
        if q.is_dir() and q.name not in U:
            shutil.rmtree(q)
    p = R.k / "ye.json"
    if p.exists():
        ek = json.loads(p.read_text(encoding="utf-8"))
        if {k: v for k, v in ek.items() if k != "uretim"} == {k: v for k, v in json.loads(json.dumps(J)).items() if k != "uretim"}:
            J = J | {"uretim": ek["uretim"]}
    hp._atomik(p, json.dumps(J, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


def uret(gun: str, klasor, denetim: dict | None = None, ek: dict | None = None) -> dict:
    R = Takip(gun, klasor, denetim)
    J, U, P = R.uret()
    J |= ek or {}
    kaydet(R, U, P, J)
    return J


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore", "Mean of empty slice|Degrees of freedom|All-NaN")
    J = uret(sys.argv[1], sys.argv[2])
    print(J["gun"], len(J["aday"]), "aday;", J["hukum"])
