"""7I 35 günlük tahmin ve senaryo haritaları (kapalı, elle çalışır; ağ kullanmaz, yayın yapmaz).

  python -m araclar.ufuk7i referans                    GEFS yeniden tahminlerinden modelin kendi geçmişi (blokaj, soğuk alan payı, yağış normali, yayılım) ve yağış sınaması; bir kez, ~3 dk
  python -m araclar.ufuk7i GÜN KLASÖR                  KLASÖR/GÜN altına yz, yz-*, yzb (ve olmuş günler varsa yzg) paketleri, katalog kayıtları, yz.json

Gün, kesim ve koşular `havadrm.sabah35.gun` kaydındandır; kaydı olmayan (araştırma) günde kesim katalogdaki `kesim`, o da yoksa D 12 UTC'dir. Girdi `.cache/7i_ufuk/canli/GÜN` (`araclar/canli7i.py`) ve `.cache/7g/canli` (IFS ile AIFS'in 75° doğuya kadar değil bütün sektörü ve 850 hPa rüzgârı). Kesimden sonra yayımlanan vade kullanılmaz.
Saat anahtarları: günlük kare 24·d; h3, h4, h5 dönem başının saati (24·ilk gün); kayan ve takvim pencereleri 24·s + 6 (günlük karelerle çakışmasın diye; saat değil, anahtardır). `yz` tek ızgaradadır (1°): 15. günden sonrası 2,5° hesaptan ara değerdir.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from araclar import arsiv7i_gefs as ar, canli7i as cn
from havadrm.sabah35 import gun as gn, tohum7j as t7
from havadrm.analysis import durum7i as d7, fizik7g as f, harita_alan as ha, harita_paket as hp, harita_senaryo as hs, ufuk7i as u, ufuk7i_senaryo as s

KOK = Path(__file__).resolve().parents[1]
ERA, REF, SEKTOR = KOK / ".cache/7i_ufuk/era", KOK / ".cache/7i_ufuk/senaryo_referans.npz", KOK / ".cache/7g/canli"
ALAN = u.ALAN
REF_PEN = ["o11", "h3", "h4", "h5", *(f"s{k}" for k in range(8, 30))]
G1 = np.timedelta64(1, "D")
AY = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
DIS = {"B1": "g1", "B2": "g2"}
BANT_AD = {"g1": "1–10. gün, günlük tahmin", "g2": "11–15. gün, günlük senaryolar", "h3": "16–21. gün, atmosferik gelişim", "h4": "22–28. gün, haftalık senaryolar", "h5": "29–35. gün, uzun vadeli dolaşım"}
AD = {"gefs": "GEFS", "ifs": "ECMWF IFS", "aifs": "ECMWF AIFS"}


def gunler(D, a: int, b: int) -> np.ndarray:
    return np.datetime64(D, "D") + np.arange(a, b + 1).astype("m8[D]")


def tarih(a, b) -> str:
    x, y = date.fromisoformat(str(a)), date.fromisoformat(str(b))
    return f"{x.day} {AY[x.month - 1]}" if x == y else f"{x.day}–{y.day} {AY[y.month - 1]}" if x.month == y.month else f"{x.day} {AY[x.month - 1]}–{y.day} {AY[y.month - 1]}"


# --- modelin kendi geçmişi --------------------------------------------------------------------------------

def _ref_kosu(ad: str) -> dict:
    """Bir yeniden tahmin koşusu: 11 üyeden blokaj sayıları, pencere ortalaması −4,3 °C'nin altındaki üye sayısı, günlük sapma kareleri; 3 üyeden yağış."""
    L, D = u.yukle(), np.datetime64(f"{ad[:4]}-{ad[4:6]}-{ad[6:]}")
    with np.load(ar.KOK / f"{ad}.npz", allow_pickle=False) as z:
        X = {a: ar.ac(z, a) for a in ("z500", "t850", "yagis")}
    G, k = gunler(D, 1, 35), {a: L.V[f"kayma_{a}"][:35].reshape(35, 25, 89).astype("f4") for a in ("z500", "t850")}
    Z = X["z500"] - k["z500"]
    B, K = (np.stack(q) for q in zip(*(s.blok(m) for m in Z)))
    T = X["t850"] - k["t850"] - L.gosterim("t850", G)
    p = [u.PENCERE[a] for a in REF_PEN]
    with np.errstate(invalid="ignore"):
        rez = np.stack([(T[:, a - 1:b].mean(1) <= s.SOGUK).sum(0) for a, b in p])
    return {"gun": str(D), "blok_gun": B.sum(0).astype("u1"), "blok_per": np.stack([K[:, a - 1:b].any(1).sum(0) for a, b in p]).astype("u1"), "rez": rez.astype("u1"),
            "t2": (T ** 2).mean(0).astype("f4"), "yagis": X["yagis"].astype("f4")}


def referans() -> None:
    """Üye başına sayılar koşu koşu saklanır; `Ref` D'nin çevresindeki ±30 takvim gününü toplar."""
    t0, L = time.time(), sorted(p.stem for p in ar.KOK.glob("*.npz"))
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as ex:
        R = list(ex.map(_ref_kosu, L, chunksize=8))
    gun = np.array([r["gun"] for r in R], "M8[D]")
    Y = np.stack([r["yagis"] for r in R])                                 # [koşu, 3, 25, 25, 89]
    P = yagis_sina(gun, Y)
    out = {"gun": gun.astype(str), "pencere": np.array(REF_PEN), "yagis_puan": json.dumps(P, ensure_ascii=False), "yagis": np.rint(Y.mean(1) * 100).clip(0, 32767).astype("i2"),
           "t2": np.rint(np.stack([r["t2"] for r in R]) * 10).clip(0, 32767).astype("i2")} | {a: np.stack([r[a] for r in R]) for a in ("blok_gun", "blok_per", "rez")}
    g = REF.with_name(f"yarim_{REF.stem}.npz")
    np.savez_compressed(g, **out)
    g.replace(REF)
    print(f"{len(R)} koşu, {REF.stat().st_size / 1e6:.0f} MB, {time.time() - t0:.0f} sn")
    print(json.dumps(P, ensure_ascii=False, indent=1))


YAGIS_ILK = 2007


def yagis_sina(gun: np.ndarray, Y: np.ndarray) -> dict:
    """Yağış oranının (normalin yüzdesi) geçmiş sınaması: 3 üyeli GEFS yeniden tahmini ile ERA5, pencere ortalaması. Normaller her ikisinde de yalnız sınanan kıştan ÖNCEKİ kışların ±30 günlük takvimindendir; 2007 ve sonrası sınanır (sıcaklık ve basıncın sınandığı kışlar). Bölge 30–70° K, 30° B–60° D, normali 0,25 mm/gün üstü.

    acc [değer, %5, %95] kış öbekli; "sonum": 3 üyeyle ölçülen eş değişintiden, kalabalık havuz için oranın 100'e çekilme çarpanı."""
    KIS, yg = u.kis(gun), u.yilgun(gun)
    O = np.full((len(gun), 25, 25, 89), np.nan, "f4")
    for k in np.unique(KIS):
        E = d7.oku(ERA / f"{k}.npz", ("gun", "tp"))
        eg = np.asarray(E["gun"], "M8[D]")
        for i in np.nonzero(KIS == k)[0]:
            j = int((gun[i] - eg[0]).astype(int)) + 10                    # d. günün 24 saati D+d−1 takvim günüdür
            O[i] = E["tp"][j:j + 25]
    m, sonuc = s.kesik(((30.0, 70.0), (-30.0, 60.0))), {}
    w = np.broadcast_to(s.W[m[0]], (len(m[0]), m[1].shape[1])).ravel()
    for ad in ("o11", "h3", "h4", "h5"):
        a, b = u.PENCERE[ad]
        F, o = Y[:, :, a - 11:b - 10].mean(2)[..., m[0], m[1]].reshape(len(gun), 3, -1).astype("f8"), O[:, a - 11:b - 10].mean(1)[:, m[0], m[1]].reshape(len(gun), -1).astype("f8")
        iyi = np.isfinite(F).all((1, 2)) & np.isfinite(o).all(1)
        sinanan, T = np.nonzero(iyi & (KIS >= YAGIS_ILK))[0], []
        for i in sinanan:
            c = iyi & u.egitim_maskesi(KIS, KIS[i]) & (np.abs((yg - yg[i] + 183) % 365.25 - 183) <= 30)
            nf, no = F[c].mean((0, 1)), o[c].mean(0)
            t = (nf >= s.KURAK) & (no >= s.KURAK)
            q = np.where(t, F[i] / np.maximum(nf, 1e-6) - 1, 0)
            x, y = q.mean(0), np.where(t, o[i] / np.maximum(no, 1e-6) - 1, 0)
            T.append([(w * x * y).sum(), (w * x * x).sum(), (w * y * y).sum(), (w * q.var(0, ddof=1)).sum()])
        T, K = np.array(T), KIS[sinanan]
        t = T.sum(0)
        acc = lambda S: S[..., 0] / np.sqrt(S[..., 1] * S[..., 2])
        I = max(t[1] - t[3] / 3, .1 * t[1])
        sonum = float(np.clip(t[0] / (I + t[3] / 60), 0, 1))
        ar_ = [round(float(acc(t)), 3), *(round(q, 3) for q in u.aralik(T, K, acc))]
        sonuc[ad] = {"acc": ar_, "sonum": round(sonum, 2), "n": len(sinanan), "kis": int(len(np.unique(K))), "ilk_kis": int(K.min()), "son_kis": int(K.max()), "durum": "kanıtlı" if ar_[1] > 0 and ar_[0] >= .3 else "zayıf" if ar_[1] > 0 else "gösterilemedi"}
    return sonuc


class Ref:
    """D'nin çevresindeki ±30 takvim gününde modelin kendi geçmişi. Dosya koşu koşudur ya da (boş makinede) takvim günü toplamlarıdır; ikincisinde "say" o günün koşu sayısıdır."""

    def __init__(self, D):
        with np.load(REF, allow_pickle=False) as z:
            gun = z["gun"].astype("M8[D]")
            m = np.abs((u.yilgun(gun) - u.yilgun(np.array([D], "M8[D]"))[0] + 183) % 365.25 - 183) <= 30
            say = z["say"][m] if "say" in z.files else np.ones(m.sum())
            self.n, self.pen = int(say.sum()), [str(a) for a in z["pencere"]]
            al = lambda a: z[a][m].astype("f4").mean(0) if "say" not in z.files else (z[a][m].astype("f8").sum(0) / self.n).astype("f4")
            self.blok_gun, self.blok_per, self.rez = (100 / 11 * al(a) for a in ("blok_gun", "blok_per", "rez"))
            t2 = z["t2"][m]
            var = say[:, None, None, None] * (t2 > 0)
            with np.errstate(invalid="ignore", divide="ignore"):          # yeniden tahminde 2., 4. ve 6. gün yok
                self.sd = np.sqrt((t2 / 10).sum(0) / var.sum(0))
            y = al("yagis") / 100                                         # [d = 11..35]; komşu vadelerle düzgünleştirilir: tek günün normali 500 örnekle %10'dan çok oynar
            y = np.stack([y[max(0, k - 3):k + 4].mean(0) for k in range(len(y))])
            self.yagis = np.concatenate([np.full((10, 25, 89), np.nan, "f4"), y])
            self.puan = json.loads(str(z["yagis_puan"]))

    def al(self, a: str, ad: str) -> np.ndarray:
        return getattr(self, a)[self.pen.index(ad)]

    def yagis_sonum(self, ilk: int, son: int) -> float:
        x = {"o11": 13, "h3": 18.5, "h4": 25, "h5": 32}
        return float(np.interp((ilk + son) / 2, list(x.values()), [self.puan[k]["sonum"] for k in x]))

    def yagis_durum(self, ilk: int) -> str:
        return self.puan["h5" if ilk >= 26 else "h4" if ilk >= 20 else "h3" if ilk >= 14 else "o11"]["durum"]


# --- girdi -----------------------------------------------------------------------------------------------

def yetisen(b: dict, kesim: str) -> int:
    """Kesimde bütün üyeleriyle yayımlanmış, 1. günden başlayan kesintisiz son vade."""
    n = 0
    for y in b["yayin"]:
        if not y or y > kesim:
            break
        n += 1
    return n


class Hazne:
    """Bütün üyeler: X[alan] [üye, 35, 25, 89] kayması düzeltilmiş sapma (çalışma normaline göre), D'ye göre vadelenmiş; `dilim` kaynağın sıraları, `bilgi` üyenin kimliği."""

    def __init__(self, gun: str, L: u.Ogrenilen, kesim: str):
        self.gun, self.D, self.L, self.kesim = gun, np.datetime64(gun, "D"), L, kesim
        k, X, self.bilgi, self.kosu, Y, NY = cn.KOK / gun, {a: [] for a in ALAN}, [], [], [], []
        self.dilim, self.ham1, self.dolgu = {}, {}, []
        for g in range(4):
            D0 = self.D - g * G1
            yol = k / f"gefs_{str(D0).replace('-', '')}.npz"
            if not yol.exists() and gn.oku(gun):                          # o sabah inmeyen koşu: üyelerinin yeri boş kalır, başka koşu konmaz
                for L_ in (*X.values(), Y):
                    L_.append(np.full((31, 35, 25, 89), np.nan, "f4"))
                self.bilgi += [{"kaynak": "gefs", "kosu": f"{D0}T00:00Z", "uye": n, "gecikme": g} for n in range(31)]
                self.kosu.append({"kaynak": "gefs", "ad": "NOAA GEFS", "kosu": f"{D0}T00:00Z", "uye": 0, "son_gun": 0, "gecikme_gun": g})
                continue
            Z = cn.oku(yol)
            b = Z["bilgi"]
            son = yetisen(b, kesim)
            for a in ALAN:
                A = L.sapma("gefs", a, Z[a], D0)
                A[:, son:] = np.nan
                X[a].append(np.concatenate([A[:, g:], np.full((31, g, 25, 89), np.nan, "f4")], 1))
            y = Z["yagis"].copy()
            y[:, son:] = np.nan
            Y.append(np.concatenate([y[:, g:], np.full((31, g, 25, 89), np.nan, "f4")], 1))
            self.bilgi += [{"kaynak": "gefs", "kosu": b["kosu"], "uye": n, "gecikme": g} for n in b["uye"]]
            self.kosu.append({"kaynak": "gefs", "ad": "NOAA GEFS", "kosu": b["kosu"], "uye": 31, "son_gun": max(0, min(35, son - g)), "gecikme_gun": g})
        self.dilim["gefs"] = slice(0, 124)
        G = [str(x) for x in gunler(self.D, 1, 35)]
        for ad in ("ifs", "aifs"):
            if not (k / f"{ad}.npz").exists():
                continue
            Z = cn.oku(k / f"{ad}.npz")
            b, run = Z["bilgi"], datetime.fromisoformat(Z["bilgi"]["kosu"].replace("Z", "+00:00"))
            if not b["yayin"] or b["yayin"] > kesim or gn.oku(gun) and not (SEKTOR / f"{ad}_{run:%Y%m%d%H}.npz").exists():
                continue
            gec, yol = [str(x) for x in Z["gecerli"]], SEKTOR / f"{ad}_{run:%Y%m%d%H}"
            with np.load(f"{yol}.npz") as z:
                H = {a: z[a] for a in z.files if a in ALAN}
            if "msl" not in H:
                with np.load(f"{yol}.msl.npz") as z:
                    H["msl"] = z["msl"]
            H["t850"], H["msl"] = H["t850"] - 273.15, H["msl"] / 100
            fark = max(float(np.nanmax(np.abs(H[a][:, :, ::2][..., :67:2] - Z[a][:, :, 5:66:5][..., ::5])) / q) for a, q in (("z500", .6), ("t850", .006), ("msl", .012)))
            if not fark <= 1:                                             # iki kayıt aynı koşunun aynı düğümleri olmalı
                raise ValueError(f"{ad}: sektör kaydı ile 1° kayıt aynı değil ({fark:.1f})")
            sr, n0 = [gec.index(g) for g in G if g in gec], len(self.bilgi)
            if [gec[q] for q in sr] != G[:len(sr)]:
                raise ValueError(f"{ad}: günler kesintili")
            m = len(H["z500"])
            for a in ALAN:
                bos = ~np.isfinite(H[a])
                if bos.any():                                             # 29 Aralık AIFS'inin sektör kaydında 27,5° K'nin güneyi inmemiş: harita içi 1° kayıttan, 75° D'nin doğusu (haritanın dışı) yalnız izdüşüm için IFS ortalamasından
                    ic = np.zeros_like(H[a])
                    ic[..., s.IZ_LO] = s.ikibucuga(Z[a])
                    ic[..., ~s.IZ_LO] = np.nanmean(self._ifs[a], 0)[None][:, :, :, ~s.IZ_LO] if hasattr(self, "_ifs") and self._ifs[a].shape[1] == H[a].shape[1] else np.nan
                    H[a] = np.where(bos, ic, H[a])
                    self.dolgu.append({"kaynak": ad, "alan": a, "satir": [float(q) for q in f.LA[bos.any((0, 1, 3))]]})
                X[a].append(np.concatenate([L.sapma(ad, a, H[a][:, sr], self.D), np.full((m, 35 - len(sr), 25, 89), np.nan, "f4")], 1))
            if ad == "ifs":
                self._ifs = H
            self.ham1[ad] = {a: Z[a][:, sr[:15]] for a in ALAN}
            self.dilim[ad] = slice(n0, n0 + m)
            self.bilgi += [{"kaynak": ad, "kosu": b["kosu"], "uye": n, "gecikme": 0} for n in b["uye"]]
            self.kosu.append({"kaynak": ad, "ad": AD[ad], "kosu": b["kosu"], "uye": m, "son_gun": len(sr), "gecikme_gun": 0})
        if (k / "gefs1_D.npz").exists():
            Z = cn.oku(k / "gefs1_D.npz")
            son = yetisen(Z["bilgi"], kesim)
            self.ham1["gefs"] = {a: np.where((np.arange(1, 16) <= son)[None, :, None, None], Z[a][:, :15], np.nan).astype("f4") for a in ALAN}
        self.X = {a: np.concatenate(v) for a, v in X.items()}
        self.yagis = np.concatenate(Y)                                    # [124, 35, 25, 89] mm/gün, yalnız GEFS
        self.g = np.array([b["gecikme"] for b in self.bilgi])
        self.n = len(self.bilgi)
        self.fk = {a: L.normal(a, gunler(self.D, 1, 35)) - L.gosterim(a, gunler(self.D, 1, 35)) for a in ALAN}      # hesap sapması + fk = gösterilen sapma
        self.goster = {a: L.gosterim(a, gunler(self.D, 1, 35)) for a in ALAN}
        self.detay, self._ni = {}, {}

    def pen(self, x: np.ndarray, ad: str) -> np.ndarray:
        a, b = u.PENCERE[ad]
        return x[a - 1:b].mean(0)

    def uye_agirlik(self, ad: str) -> np.ndarray:
        return np.array([self.L.gecikme_agirligi(ad, g) for g in self.g])

    def tahmin(self, ad: str, p: dict) -> dict:
        """Pencerenin en iyi tahmini. → {"orta", "sd": {alan}, "uye": {alan: [n, 25, 89]} (çalışma normaline göre), "w" [n] toplamı 1, "kaynak"}"""
        w0, O = self.uye_agirlik(ad), {"orta": {}, "sd": {}, "uye": {}, "wa": {}, "kaynak": {}}
        g0 = min((g for g in range(4) if np.isfinite(s.pencere(self.X["z500"][31 * g:31 * g + 1], ad)[0, 0, 0])), default=0)
        for a in ALAN:
            P = s.pencere(self.X[a], ad)
            dyn = {k: P[q] for k, q in self.dilim.items()}
            ag = {"gefs": np.array([self.L.gecikme_agirligi(ad, max(g - g0, 0)) for g in self.g[self.dilim["gefs"]]])}      # en yeni yetişen koşu 1'dir
            R = self.L.birlestir(a, ad, dyn, durum=p, agirlik=ag)
            O["orta"][a], O["sd"][a], O["kaynak"][a] = R["orta"], R["sd"], R["kaynak"]
            O["uye"][a], O["wa"][a] = np.full((self.n, 25, 89), np.nan, "f4"), np.zeros(self.n)
            for k in R["uye"]:
                O["uye"][a][self.dilim[k]], O["wa"][a][self.dilim[k]] = R["uye"][k], R["agirlik"][k]
        O["w"] = np.mean([O["wa"][a] for a in ALAN], 0)
        return O

    def durum_payi(self, ad: str, p: dict, R: dict) -> dict[str, dict[str, float]]:
        """{alan: {kaynak: haritadaki pay}}, her alanda toplamı 1. Durum kaynağının (NAO gibi) payı o alanın ortalamasındaki genlik payıdır; modeller kalanı kurum ağırlıklarıyla paylaşır."""
        T = {}
        for a in ALAN:
            kat, x = self.L.katsayi(ALAN.index(a), u._pen[ad], 1 / (R["wa"][a] ** 2).sum(), True)[1:], self.L.durum_tahmin(p, a, ad)
            D = {b: (c * z @ self.L.V[f"phi_{a}"]).reshape(25, 89) for (b, z), c in zip(x.items(), kat) if c > 0 and any(q["ad"] == f"durum:{b}" for q in R["kaynak"][a])}
            E = {f"durum:{b}": s.rms(z) for b, z in D.items()}
            top = sum(E.values()) + s.rms(R["orta"][a] - sum(D.values())) if E else 1.0
            M = {q["ad"]: q["agirlik"] for q in R["kaynak"][a] if not q["ad"].startswith("durum:")}
            t, ind = sum(M.values()) or 1, {k: v / top for k, v in E.items()}
            T[a] = {k: (1 - sum(ind.values())) * v / t for k, v in M.items()} | ind
        return T

    # 1° ayrıntı
    def ince_uye(self, a: str, d: int) -> np.ndarray:
        """[n, 71, 166] üyelerin 1° ayrıntısı (2,5°'nin taşıyamadığı kısım); 1° alanı olmayan üye NaN."""
        if (a, d) not in self.detay:
            out = np.full((self.n, len(hs.LA), len(hs.LO)), np.nan, "f4")
            for k, H in self.ham1.items():
                x = H[a][:, d - 1:d]
                if x.shape[1]:
                    q = self.dilim[k]
                    out[q.start:q.start + len(x)] = s.ince(x[:, 0])       # gefs: ilk 31 üye D koşusudur
            self.detay[a, d] = out
        return self.detay[a, d]

    def normal1(self, a: str, d: int) -> np.ndarray:
        """1° gösterim normali: 2,5° normal + ERA5 1990–2019'un 1,5°'deki ayrıntısı."""
        return s.bire(self.goster[a][d - 1]) + self.normal1_ince(a, d)

    def normal1_ince(self, a: str, d: int) -> np.ndarray:
        if (a, d) not in self._ni:
            self._ni[a, d] = s.ince(hs.tasi(ha.iklim(a, self.gun_an(d)), *hp.dugum("c")))
        return self._ni[a, d]

    def gun_an(self, d: int) -> datetime:
        return datetime.fromisoformat(self.gun).replace(tzinfo=timezone.utc) + timedelta(days=d)

    def gunluk1(self, a: str, d: int, sapma: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(mutlak, sapma) 1°: 2,5° gösterilen sapma + üyelerin (w) ağırlıklı ortalama ayrıntısı. mutlak = normal + sapma bire bir."""
        I, m = self.ince_uye(a, d), None
        m = np.isfinite(I[:, 30, 80]) & (w > 0)
        N = self.normal1(a, d)
        M = s.bire(self.goster[a][d - 1] + sapma) + (np.tensordot(w[m] / w[m].sum(), I[m], 1) if m.any() else self.normal1_ince(a, d))
        return M, M - N


def kaynak_satir(P: dict[str, dict[str, float]]) -> list[dict]:
    """`durum_payi` → yz.json satırları, büyükten küçüğe. "agirlik": modelde üç alanın ortalaması; durum kaynağında yalnız girdiği alanların ("alan") ortalaması. "alan_pay": alan alan gerçek pay (her alanda toplam 1)."""
    ad_ = lambda k: {"gefs": "GEFS üyeleri", "ifs": "ECMWF IFS üyeleri", "aifs": "ECMWF AIFS üyeleri"}.get(k) or f"{k.split(':')[1].upper()}, bugünkü durumundan"
    out = []
    for k in dict.fromkeys(k for a in ALAN for k in P[a]):
        v = {a: P[a][k] for a in ALAN if P[a].get(k, 0) >= .0005}
        if v:
            d = k.startswith("durum:")
            out.append({"ad": ad_(k), "kimlik": k, "agirlik": round(sum(v.values()) / (len(v) if d else len(ALAN)), 3), "alan_pay": {a: round(q, 3) for a, q in v.items()}} | ({"alan": list(v)} if d else {}))
    return sorted(out, key=lambda x: (x["kimlik"].startswith("durum:"), -x["agirlik"]))


def durum(gun: str, L: u.Ogrenilen) -> tuple[dict, dict]:
    """(durum blokları, D'nin son haftasının serileri). Endekslerin D−1 değeri alınmaz: sabah henüz yayımlanmamıştır."""
    S = d7.oku(cn.KOK / gun / "durum.npz")
    S.pop("bilgi", None)
    D = np.datetime64(gun, "D")
    e = cn.KOK / gun / "endeks.npz"                                       # o sabah yenilenen seri (`sabah35.indir`); yoksa arşivinki
    with np.load(e if e.exists() else KOK / ".cache/7i_ufuk/endeks.npz") as z:
        g = z["gun"].astype("M8[D]")
        for a in ("ao", "nao", "pna", "rmm1", "rmm2", "rmm_g"):
            x = np.full(7, np.nan, "f4")
            i = (g - (D - 7 * G1)).astype(int)
            m = (i >= 0) & (i < 7)
            x[i[m]] = z[a][m]
            x[-1] = np.nan
            S[a] = x
    return L.durum(S), S


# --- geçmiş benzerler ------------------------------------------------------------------------------------

def benzerler(gun: str, L: u.Ogrenilen, p: dict) -> tuple[list[dict], dict[str, np.ndarray], np.ndarray]:
    """(kayıtlar, {alan: [benzer, 38, 25, 89] sapma, kendi yıllarının normaline göre}, ağırlık). Sonraki günler ERA5 arşivindendir."""
    B, E = L.benzer(p, gun, 30), {a: [] for a in ALAN}
    tam = all((ERA / f"{int(u.kis(np.datetime64(b['gun'], 'D')))}.npz").exists() for b in B)
    if not tam:                                                           # boş makine: küçültülmüş arşiv (yalnız harita alanı)
        E, ist = t7.benzer_sapma(ERA.with_name("benzer_alan.npz"), [b["gun"] for b in B])
    for b in B if tam else ():
        g = np.datetime64(b["gun"], "D")
        Z = d7.oku(ERA / f"{int(u.kis(g))}.npz", ("gun", *ALAN))
        i = int(np.searchsorted(np.asarray(Z["gun"], "M8[D]"), g))
        for a in ALAN:
            x = u.b_kes(Z[a][i:i + 39])
            y = L.gecmis_sapma(a, x, g)
            E[a].append(np.concatenate([y, np.full((38 - len(y), 25, 89), np.nan, "f4")]))
    if tam:
        E = {a: np.stack(v) for a, v in E.items()}
        ist = {a: f.nokta(E[a], *f.IST) for a in ALAN}
    for i, b in enumerate(B):
        b["sonra"] = {}
        for d in (7, 14, 21, 28, 35):
            v = {f"{a}n": float(ist[a][i, d - 4:d + 3].mean()) for a in ALAN}
            b["sonra"][str(d)] = {k: round(x, 1) if np.isfinite(x) else None for k, x in v.items()} | {"t850n_gun": round(float(ist["t850"][i, d - 1]), 1) if np.isfinite(ist["t850"][i, d - 1]) else None}
        b["neden_ad"] = [NEDEN.get(k, k) for k, v in sorted(b["neden"].items(), key=lambda q: -q[1])[:3] if v > 0]      # uzaklığı bekleneninden en çok küçülten bloklar
    return B, E, np.array([b["agirlik"] for b in B])


NEDEN = {"z500": "500 hPa düzeni", "yakin": "Atlantik–Avrupa düzeni", "t850": "850 hPa sıcaklık düzeni", "msl": "yer basıncı düzeni", "vorteks": "polar vorteks", "jet": "jet akımı", "blokaj": "blokajlar", "basinc": "Atlantik–Avrupa–Sibirya basıncı",
         "sst": "deniz sıcaklığı", "kar": "Avrasya karı", "ao": "AO", "nao": "NAO", "pna": "PNA", "mjo": "MJO", "enso": "ENSO", "qbo": "QBO"}


# --- üretim ----------------------------------------------------------------------------------------------

G2 = range(11, 16)                                                       # içeride "B1" ve "B2" günlük dönemlerdir ("g1" ve "g2" 1. ve 2. gündür); çıktıda dönemin adı g1, g2
ONEM = {"kanıtlı": 2, "zayıf": 1, "gösterilemedi": 0}
MARMARA_YAGIS = ((37.5, 42.5), (25.0, 32.5))                             # yağış: tek düğüm yerine Marmara ve çevresi


def beceri(L: u.Ogrenilen, ad: str) -> dict:
    """{alan: {"acc", "aralik", "mse", "mse_aralik", "n", "kis", "durum"}}; sınanmamış gün (2, 4, 6, 8, 9, 11, 13, 14) iki komşu sınanmış günün arasından okunur ve "ara" ile işaretlenir, durumu ikisinin zayıfıdır."""
    out = {}
    for a in ALAN:
        b = L.beceri(a, ad)
        if b["acc"] is None:
            d, V = int(ad[1:]), {int(k[1:]): L.beceri(a, k) for k in u.PENCERE if k[0] == "g" and L.beceri(a, k)["acc"] is not None}
            x, y = max(k for k in V if k < d), min(k for k in V if k > d)
            r = (d - x) / (y - x)
            kar = lambda p, q: round(float((1 - r) * p + r * q), 3)
            out[a] = {"acc": kar(V[x]["acc"], V[y]["acc"]), "aralik": [kar(*q) for q in zip(V[x]["aralik"]["acc"], V[y]["aralik"]["acc"])], "mse": kar(V[x]["mse"], V[y]["mse"]), "mse_aralik": [kar(*q) for q in zip(V[x]["aralik"]["mse"], V[y]["aralik"]["mse"])],
                      "n": V[x]["n"], "durum": min(V[x]["durum"], V[y]["durum"], key=ONEM.get), "ara": True}
        else:
            out[a] = {"acc": round(b["acc"], 3), "aralik": [round(q, 3) for q in b["aralik"]["acc"]], "mse": round(b["mse"], 3), "mse_aralik": [round(q, 3) for q in b["aralik"]["mse"]], "n": b["n"], "durum": b["durum"]}
    return out


def en_zayif(B: dict) -> str:
    return min((b["durum"] for b in B.values()), key=ONEM.get)


def ist_dagilim(V: dict[str, np.ndarray], W) -> dict:
    """V {alan: [üye] İstanbul'daki gösterilen sapma}, W üye ağırlıkları (tek dizi ya da alan başına) → {alan+"n": {"deger" ağırlıklı ortalama, "p10", "p25", "p50", "p75", "p90"}}."""
    out = {}
    for a, v in V.items():
        w = W[a] if isinstance(W, dict) else W
        m = np.isfinite(v) & (w > 0)
        bir = lambda x: round(float(x), 1) + 0.0                          # −0,0 yazılmaz
        out[f"{a}n"] = {"deger": bir(w[m] @ v[m] / w[m].sum())} | {f"p{q}": bir(hs.yuzdelik(v[m].astype(float), w[m], q / 100)) for q in (10, 25, 50, 75, 90)}
    return out


IST1 = (int(round(hs.LA[0] - f.IST[0])), int(round(f.IST[1] - hs.LO[0])))      # İstanbul'un 1° düğümü


class Uretim:
    def __init__(self, gun: str, klasor: Path):
        self.k, self.gun, self.D, self.L = Path(klasor) / gun, gun, np.datetime64(gun, "D"), u.yukle()
        self.k.mkdir(parents=True, exist_ok=True)
        G = gn.oku(gun)
        self.kesim = G.kesim if G else hp.katalog_oku(self.k).get("kesim") or f"{gun}T12:00Z"
        self.H, self.ref = Hazne(gun, self.L, self.kesim), Ref(gun)
        self.p, self.S = durum(gun, self.L)
        self.R, self.K, self.Kp, self.urun, self.alan = {}, {}, {}, {}, {}
        e = cn.KOK / gun / "ec46.npz"
        E = cn.oku(e) if e.exists() else None
        self.ec = E if E and E["bilgi"]["yayin"] <= self.kesim else None
        H = self.H
        Z = H.X["z500"] + self.L.normal("z500", gunler(self.D, 1, 35))[None]
        self.blok = np.zeros((2, H.n, 35, 25, 89), bool)
        for m in range(H.n):
            self.blok[:, m] = s.blok(Z[m])
        self.var = np.isfinite(H.X["z500"][:, :, 0, 0])                   # [üye, gün]
        self.w1000 = {}

    def tahmin(self, ad: str) -> dict:
        """"B2": 11–15. günlerin günlük tahminlerinin ortalaması; en az dört günü olan üye girer (26 Kasım'da ECMWF 14. günde bitiyordu)."""
        if ad not in self.R and ad == "B2":
            G = [self.tahmin(f"g{d}") for d in G2]
            say = np.stack([np.isfinite(q["uye"]["z500"][:, 0, 0]) for q in G]).sum(0)
            w = np.mean([q["w"] for q in G], 0) * (say >= 4)
            self.R[ad] = {"orta": {a: np.mean([q["orta"][a] for q in G], 0) for a in ALAN}, "w": w / w.sum(), "say": say}
        elif ad not in self.R:
            self.R[ad] = self.H.tahmin(ad, self.p)
        return self.R[ad]

    def goster(self, ad: str) -> dict[str, np.ndarray]:
        """Ayarlı üyelerin gösterilen (1991–2020'ye göre) sapması."""
        if ad == "B2":
            G, m = [self.goster(f"g{d}") for d in G2], (self.tahmin("B2")["say"] >= 4)[:, None, None]
            return {a: np.where(m, np.nanmean(np.stack([q[a] for q in G]), 0), np.nan) for a in ALAN}
        return {a: self.tahmin(ad)["uye"][a] + self.H.pen(self.H.fk[a], ad) for a in ALAN}

    def uye_ist(self, ad: str, W=None) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """({alan: [üye] ayarlı üyenin İstanbul'da gösterilen sapması}, {alan: [üye] ağırlık}); haritayla AYNI ızgarada, bu yüzden ağırlıklı ortalaması haritanın İstanbul değeridir. W verilmezse en iyi tahminin ağırlıkları.

        1–15. gün haritaları 1°'dir: 2,5° değere üyenin 1° ayrıntısı eklenir (`gunluk1`); 1° alanı olmayan üye, haritadaki gibi, olanların ağırlıklı ortalamasını alır. "B2": üyenin beş günlük ortalaması."""
        if ad == "B2":
            G = [self.uye_ist(f"g{d}", W) for d in G2]
            with np.errstate(invalid="ignore"):
                V = {a: np.nanmean(np.stack([np.where(np.isfinite(q[0][a]), q[0][a], np.nan) for q in G]), 0) for a in ALAN}
            return {a: np.where(self.tahmin("B2")["say"] >= 4, V[a], np.nan) for a in ALAN}, G[0][1] if W is not None else {a: self.tahmin("B2")["w"] for a in ALAN}
        X, R = self.goster(ad), self.tahmin(ad)
        W = {a: R["wa"][a] if W is None else np.asarray(W, float) for a in ALAN}
        V = {a: f.nokta(X[a], *f.IST) for a in ALAN}
        if ad[0] == "g":
            d = int(ad[1:])
            for a in ALAN:
                I, w = self.H.ince_uye(a, d)[:, IST1[0], IST1[1]], W[a]
                m = np.isfinite(I) & (w > 0)
                if m.any():
                    V[a] = V[a] + np.where(np.isfinite(I), I, w[m] @ I[m] / w[m].sum()) - self.H.normal1_ince(a, d)[IST1]
        return V, W

    def istanbul(self, ad: str, W=None) -> dict:
        return ist_dagilim(*self.uye_ist(ad, W))

    def orta(self, ad: str) -> dict[str, np.ndarray]:
        """En iyi tahminin gösterilen sapması."""
        return {a: self.tahmin(ad)["orta"][a] + self.H.pen(self.H.fk[a], "o11" if ad == "B2" else ad) for a in ALAN}

    def soguk(self, ad: str) -> np.ndarray:
        """[üye, 25, 89] kayması düzeltilmiş (ayarsız) üyelerin 850 hPa sapmasının dönem ortalaması, gösterim normaline göre."""
        if ad != "B2":
            return s.pencere(self.H.X["t850"], ad) + self.H.pen(self.H.fk["t850"], ad)
        with np.errstate(invalid="ignore"):
            return np.where((self.var[:, 10:15].sum(1) >= 4)[:, None, None], np.nanmean(self.H.X["t850"][:, 10:15] + self.H.fk["t850"][10:15], 1), np.nan)

    def kaynak(self, ad: str) -> list[dict]:
        """Dönemin (ya da "g<gün>") kaynak payları; günlük dönemde günlerin ortalaması."""
        Q = [f"g{d}" for d in (range(1, 11) if ad == "B1" else G2)] if ad in ("B1", "B2") else [ad]
        L = [self.H.durum_payi(q, self.p, self.tahmin(q)) for q in Q]
        return kaynak_satir({a: {k: sum(x[a].get(k, 0) for x in L) / len(L) for k in dict.fromkeys(k for x in L for k in x[a])} for a in ALAN})

    def ek(self, ad: str, izler: dict, kaynak: str) -> None:
        """Paketi yazar. Aynı ürün/alanın kareleri tek çağrıda verilir."""
        uy, al = ad.split("/")
        olc = {"yagn": 1, "blokp": 1, "z500n": 1, "t850n": .05, "msln": .1, "z500b": .02, "t850b": .02, "mslb": .02}.get(al)
        self.alan[ad] = hp.yaz(self.k, uy, al, izler, kaynak=kaynak, olc=olc)

    # pencerenin öbür ölçüleri
    def blokp(self, ad: str, w: np.ndarray) -> np.ndarray:
        """% üye payı. Günlük pencerede o gün ters akış; uzun pencerede dönemde o noktaya en az 4 gün süren ters akışı uğrayan üyeler. g2: günlük payların ortalaması."""
        a, b = u.PENCERE["o11" if ad == "B2" else ad]
        v = self.var[:, a - 1:b]
        if ad == "B2" or a == b:
            q = np.zeros((25, 89))
            for d in range(a - 1, b):
                m = w * self.var[:, d]
                q += np.tensordot(m / m.sum(), self.blok[0][:, d].astype("f4"), 1) / (b - a + 1)
            return 100 * q
        m = w * (v.sum(1) >= b - a + 1 - s.EKSIK)
        return 100 * np.tensordot(m / m.sum(), self.blok[1][:, a - 1:b].any(1).astype("f4"), 1)

    def blok_normal(self, ad: str) -> np.ndarray:
        return self.ref.blok_gun[10:15].mean(0) if ad == "B2" else self.ref.al("blok_per", ad)

    def yagn(self, ilk: int, son: int, w: np.ndarray, w0: np.ndarray | None = None) -> np.ndarray | None:
        """Normalin yüzdesi; yalnız GEFS, 11. günden sonra. Havuzun oranı geçmişte ölçülen sönümle 100'e çekilir; senaryonunki (w), havuzdan (w0) farkı kadar kayar."""
        if ilk < 11:
            return None
        P, N = (np.full((124, 25, 89), np.nan, "f4") for _ in range(2))
        for m in range(124):
            g, v = self.H.g[m], np.isfinite(self.H.yagis[m, ilk - 1:son, 0, 0])
            if v[0] and v.sum() >= son - ilk + 1 - (s.EKSIK if son - ilk >= 5 else 0):
                q = np.nonzero(v)[0] + ilk - 1
                P[m], N[m] = self.H.yagis[m, q].mean(0), self.ref.yagis[np.minimum(q + g, 34)].mean(0)
        h, a = s.yagis_orani(P, (w if w0 is None else w0)[:124], N), self.ref.yagis_sonum(ilk, son)
        y = 100 + a * (h - 100)
        if w0 is not None:
            y = y + s.yagis_orani(P, w[:124], N) - h
        return np.clip(y, 0, 900)

    def ecuyum(self, ad: str, M: dict[str, np.ndarray]) -> tuple[float | None, dict | None]:
        """(yer basıncı sapmasının ECMWF 46 günlük tahminiyle bağıntısı, ayrıntı). Haftalar pencerenin günlerine göre ağırlıklanır; pencereyi bütünüyle kapsamıyorsa None."""
        if self.ec is None:
            return None, None
        a, b = u.PENCERE["o11" if ad == "B2" else ad]
        G, W0 = gunler(self.D, a, b), self.ec["hafta"].astype("M8[D]")
        q = np.array([((G >= h) & (G < h + 7 * G1)).sum() for h in W0], float)
        if q.sum() < b - a + 1:
            return None, None
        q /= q.sum()
        E = {k: np.tensordot(q, self.ec[k], 1) for k in ("msl", "t2m", "yagis")}
        kutu = ((30.0, 75.0), (-60.0, 60.0))
        return round(s.bagint(M["msl"], E["msl"], kutu), 2), {"kosu": self.ec["bilgi"]["kosu"], "hafta": [str(h) for h, x in zip(W0, q) if x > 0], "agirlik": [round(float(x), 2) for x in q if x > 0],
                "istanbul": {"msln": round(float(f.nokta(E["msl"], *f.IST)), 1), "t2mn": round(float(f.nokta(E["t2m"], *f.IST)), 1)}}

    def olgular(self, ad: str, v: np.ndarray, n_et: float, w0: np.ndarray | None = None) -> tuple[dict, np.ndarray, np.ndarray]:
        """({"blok", "rezerv", "yagis"}, blokaj payı, yağış oranı) v ağırlıklı üyelerden. blok ve rezerv yalnız payın modelin kendi geçmişindeki paydan belirgin büyük olduğu yerlerdir."""
        q = "o11" if ad == "B2" else ad
        BP, T = self.blokp(ad, v), self.soguk(ad)
        t = np.isfinite(T[:, 0, 0]) & (v > 0)
        p = v[t] / v[t].sum()
        with np.errstate(invalid="ignore"):
            RP = 100 * np.tensordot(p, (T[t] <= s.SOGUK).astype("f4"), 1)
        rez = s.pay_bolgeleri(RP, self.ref.al("rez", q), n_et, kutu=hs.REZERV, en_az=20.0)
        for x in rez:
            x["ortalama"] = round(float(p @ T[t, int((80 - x["la"]) / 2.5), int((x["lo"] + 90) / 2.5)]), 1)
        rez = [x for x in rez if x["ortalama"] <= -1]                     # payı büyük ama ortalaması soğuk olmayan yer rezerv sayılmaz
        yg = self.yagn(*u.PENCERE[q], v, w0)
        o = {k: round(float(np.nanmean(np.where(np.isfinite(yg), yg, np.nan)[s.kesik(B)]))) for k, B in (("istanbul", MARMARA_YAGIS), ("turkiye", s.KUTU["turkiye"]), ("balkan", s.KUTU["balkan"]))}
        return {"blok": s.pay_bolgeleri(BP, self.blok_normal(ad), n_et), "rezerv": rez, "yagis": o | {"durum": self.ref.yagis_durum(u.PENCERE[q][0])}}, BP, yg

    # senaryolar
    def senaryolar(self, ad: str) -> dict:
        """B2, h3, h4, h5 ya da s<gün>: öbekler, haritalar, olgular → yz.json'daki dönem kaydının senaryo kısmı."""
        H, gunluk = self.H, ad == "B2"
        a, b = u.PENCERE["o11" if gunluk else ad]
        X, w = self.goster(ad), self.tahmin(ad)["w"].copy()               # g2: 11–15. günlerin ortalaması
        iy = np.nonzero(w > 0)[0]
        w = w / w.sum()
        g, bilgi, _ = s.obekle({k: x[iy] for k, x in X.items()}, w[iy])
        o = {"obek": bilgi, "senaryo": [], "uye_sayisi": len(iy), "_uye": {}}
        if g is None:
            o["not"] = ["11–15. günlerin ortalamasında üyeler tekrarlanan gruplara ayrılmadı; tek tek günlerde ayrılık olabilir. Belirsizlik, İstanbul aralığında ve belirsizlik haritasındadır." if gunluk else
                        "Üyeler bu dönemde tekrarlanan gruplara ayrılmadı. Ayrı senaryo yazılmadı; belirsizlik haritası ve İstanbul aralığı bütün üyeleri gösterir."]
            return o
        o["not"] = [] if bilgi["ayrik"] else ["Üyeler birbirinden kopuk kümeler oluşturmuyor; senaryolar kesintisiz bir dağılımın bölümleridir, aralarında keskin sınır yoktur."]
        o["_uye"] = {int(m): int(q) for m, q in zip(iy, g)}
        sd, M, ws = s.kutu_sd({k: x[iy] for k, x in X.items()}, w[iy]), [], []
        for q in range(bilgi["k"]):
            v = np.zeros(H.n)
            v[iy[g == q]] = w[iy[g == q]]
            ws.append(v)
            M.append({k: np.tensordot(v[iy] / v.sum(), X[k][iy], 1) for k in ALAN})
        O = [s.ad_olculeri(m, sd) for m in M]
        ads, kutular = s.adlar(O)
        gx = {d: self.goster(f"g{d}") for d in G2} if gunluk else {}
        for q, (ad_, v, m) in enumerate(zip(ads, ws, M)):
            no, uy = f"{DIS.get(ad, ad)}-{q + 1}", f"yz-{DIS.get(ad, ad)}-{q + 1}"
            uy_n = {k: int((v[z] > 0).sum()) for k, z in H.dilim.items()}
            r, n_et = round(float(v.sum()), 3), float(v.sum() ** 2 / (v ** 2).sum())
            temsil = self.temsil(ad, v, m, kutular[q], uy)
            ol, BP, yg = self.olgular(ad, v, n_et, w)
            yol, neden = self.yol(ad, v)
            ec, _ = self.ecuyum(ad, m)
            nt, ek, dag = [], {}, self.istanbul(ad, v)
            if gunluk:
                var = {d: np.isfinite(gx[d]["z500"][:, 0, 0]) & (v > 0) for d in G2}
                ek["gunluk"] = [{"d": d, "istanbul": self.istanbul(f"g{d}", v), "uye": {k: int(var[d][z].sum()) for k, z in H.dilim.items()}} for d in G2]
                T = [float(f.kutu(np.tensordot(v[var[d]] / v[var[d]].sum(), gx[d]["t850"][var[d]], 1), s.KUTU["turkiye"])) for d in G2]
                nt += [x for x in (s.donus_notu(T), ecmwfsiz(ek["gunluk"])) if x]
            if not temsil.pop("elendi"):
                nt.append("Adı kuran bölgelerin hepsinde senaryoyla aynı yönü gösteren üye yok; temsilî gidiş yalnız haritaya yakınlıkla seçildi.")
            if temsil.get("eksik_gun"):
                nt.append(f"Temsilî gidişin koşusu dönemin {'son gününe' if temsil['eksik_gun'] == 1 else f'son {temsil["eksik_gun"]} gününe'} yetmiyor; ortalaması eldeki günlerdendir.")
            o["senaryo"].append({"kimlik": no, "ad": ad_, "pay": r, "uye": uy_n, "etkin_uye": round(n_et), "uyeler": self.uye_listesi(v), "urun": uy, "temsil": temsil, "ana": q == 0,
                **ol, "yol": yol or None, "yol_neden": neden if not yol else None,
                "istanbul": {k: x["deger"] for k, x in dag.items()}, "istanbul_dagilim": dag, **ek,
                "ad_olculeri": [{"tur": {"p": "yer basıncı", "t": "850 hPa sıcaklığı"}[x[1]], "kutu": x[2], "sapma": round(x[3], 1), "oran": round(x[4], 2)} for x in O[q]], "ec46_uyum": ec, "not": nt})
            self.senaryo_haritasi(ad, uy, v, m, BP, yg, w)
            self.urun[uy] = {"ad": ad_, "tur": "yzsenaryo", "uye": sum(uy_n.values()), "pay": r, "bant": DIS.get(ad, ad)}
        o["_M"], o["_ws"], o["_w"] = M, ws, w
        return o

    def uye_listesi(self, v: np.ndarray) -> dict[str, list[int]]:
        """{"kaynak koşu": [üye numaraları]}: senaryonun haritasını yeniden hesaplamaya yeter."""
        out: dict[str, list[int]] = {}
        for i in np.nonzero(v > 0)[0]:
            b = self.H.bilgi[i]
            out.setdefault(f"{b['kaynak']} {b['kosu']}", []).append(int(b["uye"]))
        return out

    def senaryo_haritasi(self, ad: str, uy: str, v: np.ndarray, m: dict, BP: np.ndarray, yg: np.ndarray, w: np.ndarray) -> None:
        H, not_ = self.H, "yalnız bu senaryonun üyelerinin ağırlıklı ortalaması"
        if ad == "B2":
            Q = range(11, 16)
            saat = [24 * d for d in Q]
            A = {k: [] for k in (*ALAN, *(f"{a}n" for a in ALAN))}
            for d in Q:
                X = self.goster(f"g{d}")
                for a in ALAN:
                    q = np.isfinite(X[a][:, 0, 0]) & (v > 0)
                    M1, S1 = H.gunluk1(a, d, np.tensordot(v[q] / v[q].sum(), X[a][q], 1), v)
                    A[a].append(M1)
                    A[f"{a}n"].append(S1)
            for a, x in A.items():
                self.ek(f"{uy}/{a}", {"k": (saat, np.stack(x))}, f"hesap: {not_}")
            self.ek(f"{uy}/blokp", {"k": (saat, np.stack([s.bire(self.blokp(f"g{d}", v)) for d in Q]))}, "hesap: 2,5°'de o gün 500 hPa akışı ters dönen üyelerin payı")
            self.ek(f"{uy}/yagn", {"k": (saat, np.stack([s.bire(self.yagn(d, d, v, w)) for d in Q]))}, "hesap: yalnız GEFS üyeleri; aynı vadedeki modelin kendi normaline oran")
            return
        saat, z = [self.saat(ad)], s.IZ_LO
        for a in ALAN:
            self.ek(f"{uy}/{a}n", {"b": (saat, m[a][None][..., z])}, f"hesap: {not_}")
            self.ek(f"{uy}/{a}", {"b": (saat, (m[a] + H.pen(H.goster[a], ad))[None][..., z])}, f"hesap: normal (1991–2020) + {not_}")
            X = self.goster(ad)[a]
            q = np.isfinite(X[:, 0, 0]) & (v > 0)
            self.ek(f"{uy}/{a}s", {"b": (saat, np.sqrt(np.tensordot(v[q] / v[q].sum(), (X[q] - m[a]) ** 2, 1))[None][..., z])}, "hesap: senaryonun kendi içindeki üye yayılımı")
        self.ek(f"{uy}/blokp", {"b": (saat, BP[None][..., z])}, "hesap: dönemde o noktaya en az 4 gün süren ters akış uğrayan üyelerin payı")
        self.ek(f"{uy}/yagn", {"b": (saat, yg[None][..., z])}, "hesap: yalnız GEFS üyeleri; aynı vadedeki modelin kendi normaline oran")

    def saat(self, ad: str) -> int:
        a = u.PENCERE[ad][0]
        return 24 * a + 6 if ad[0] == "s" else 24 * a

    def temsil(self, ad: str, v: np.ndarray, m: dict[str, np.ndarray], kutular: list[tuple[str, str]], uy: str) -> dict:
        """Senaryonun haritasına en çok benzeyen gerçek üyesi (`ufuk7i_senaryo.temsil_sec`): kayması düzeltilmiş kendi alanı, ayarsız. g2'de varsa 1° alanı olan üyeler aranır."""
        H, gunluk = self.H, ad == "B2"
        a, b = u.PENCERE["o11" if gunluk else ad]
        iy = np.nonzero(v > 0)[0]
        if gunluk:
            uy1 = np.isfinite(np.stack([H.ince_uye("z500", d)[iy, 30, 80] for d in G2])).all(0)
            iy = iy[uy1] if uy1.any() else iy
        ek = (~self.var[iy][:, a - 1:b]).sum(1)
        with np.errstate(invalid="ignore"):
            X = {k: np.nanmean(np.where(self.var[iy][:, a - 1:b, None, None], H.X[k][iy, a - 1:b] + H.fk[k][a - 1:b], np.nan), 1) for k in ALAN}
        i, olcu = s.temsil_sec(X, m, v[iy], kutular, ek)
        n, B, ug = int(iy[i]), H.bilgi[iy[i]], f"{uy}-uye"
        t = date.fromisoformat(B["kosu"][:10])
        ad_ = f"{AD[B['kaynak']]} {'kontrol üyesi' if B['uye'] == 0 else 'üye ' + str(B['uye'])}, {t.day} {AY[t.month - 1]} {B['kosu'][11:13]} UTC koşusu"
        if gunluk:
            Q, tek = range(11, 16), np.eye(H.n)[n]
            for k in ALAN:
                Z = [H.gunluk1(k, d, H.X[k][n, d - 1] + H.fk[k][d - 1], tek) for d in Q]
                for e, c in ((k, 0), (f"{k}n", 1)):
                    self.ek(f"{ug}/{e}", {"k": ([24 * d for d in Q], np.stack([z[c] for z in Z]))}, "tek üye: kayması düzeltilmiş model alanı")
        else:
            v, z = np.nonzero(self.var[n, a - 1:b])[0] + a - 1, s.IZ_LO
            for k in ALAN:
                x = (H.X[k][n, v] + H.fk[k][v]).mean(0)
                self.ek(f"{ug}/{k}n", {"b": ([self.saat(ad)], x[None][..., z])}, "tek üye: kayması düzeltilmiş model alanının dönem ortalaması")
                self.ek(f"{ug}/{k}", {"b": ([self.saat(ad)], (x + H.goster[k][v].mean(0))[None][..., z])}, "tek üye: kayması düzeltilmiş model alanının dönem ortalaması")
        self.urun[ug] = {"ad": ad_, "tur": "yzuye", "kosu": B["kosu"], "uye": 1, "bant": DIS.get(ad, ad)}
        return {"urun": ug, "ad": ad_, "kaynak": B["kaynak"], "kosu": B["kosu"], "uye": B["uye"], "eksik_gun": int(ek[i])} | olcu | ({"zayif": True} if olcu["bagint"] < .5 else {})

    # yol
    def ruzgar(self) -> dict:
        """{kaynak: [(havuzdaki ilk sıra, u850, v850 [üye, d=0.., 25, 89])]}: 7G'nin sektör kayıtları; günler GEFS'te sıcaklıkla eşleştirilerek bulunur."""
        if not hasattr(self, "_r"):
            self._r = []
            for q in self.H.kosu:
                run = datetime.fromisoformat(q["kosu"].replace("Z", "+00:00"))
                yol = SEKTOR / f"{q['kaynak']}_{run:%Y%m%d%H}.npz"
                if not q["uye"] or not yol.exists():
                    continue
                with np.load(yol) as z:
                    U = {a: z[a] for a in ("t850", "u850", "v850")}
                bas, kay = next(i for i, b in enumerate(self.H.bilgi) if (b["kaynak"], b["kosu"]) == (q["kaynak"], q["kosu"])), 0
                if q["kaynak"] == "gefs":                                 # kaydın ilk günü koşunun günü ya da D'dir
                    ref = cn.oku(cn.KOK / self.gun / f"gefs_{run:%Y%m%d}.npz")["t850"][0, q["gecikme_gun"] + 4, 5, 40]
                    e = [k for k in range(U["t850"].shape[1]) if abs(U["t850"][0, k, 5, 40] - 273.15 - ref) < .02]
                    if len(e) != 1:
                        continue
                    kay = e[0] - 5
                    if kay < 0:
                        continue
                self._r.append((bas, U["u850"][:, kay:], U["v850"][:, kay:]))
        return self._r

    def yol(self, ad: str, v: np.ndarray) -> tuple[list[dict], str]:
        H = self.H
        if ad != "B2":
            a, b = u.PENCERE[ad]
            m = v > 0
            Q = [d for d in range(a, b + 1) if self.var[m, d - 1].all()]
            T = H.X["t850"][m][:, [d - 1 for d in Q]] + H.fk["t850"][[d - 1 for d in Q]]
            y, neden = s.bilesik_yol(T, v[m], self.ref.sd[[d - 1 for d in Q]], Q)
            return ([{"tur": "merkez", "ad": "Soğuk çekirdeğin yer değiştirmesi"} | y] if y else []), neden
        out, ned = [], []
        # soğuk hava merkezinin üye üye izi, 10–15. gün
        if not hasattr(self, "_iz"):
            self._iz = np.full((H.n, 6, 2), np.nan)
            T = H.X["t850"][:, 9:15] + H.fk["t850"][9:15]
            for n in range(H.n):
                if self.var[n, 9:14].all():
                    for d, r in enumerate(hs.rezerv(s.bire(T[n]))):
                        if r:
                            self._iz[n, d] = r["la"], r["lo"]
            self._ist = f.nokta(T, *f.IST)
        m = v > 0
        P = s.orta_yol(self._iz[m], v[m])
        if len(P) >= 2:
            var = np.isfinite(self._iz[m][:, 0, 0])
            out.append({"tur": "merkez", "ad": "Bölgeyi besleyen soğuk hava merkezi", "p": [[24 * (10 + h), la, lo] for h, la, lo, _ in P], "yaricap_km": [x[3] for x in P], "uye": int(var.sum()), "pay": round(float(v[m][var].sum() / v[m].sum()), 2)})
        else:
            ned.append("Üyelerin yarısı aynı yerde bir soğuk hava merkezi göstermiyor; ortak iz çizilmedi.")
        # İstanbul'a inen soğuğun geriye izi
        J, wj, top = [], [], 0.0
        for bas, uu, vv in self.ruzgar():
            for n in range(bas, bas + len(uu)):
                x = self._ist[n]
                k = [d for d in range(1, 6) if x[d] <= -f.SD < x[d - 1]] if v[n] > 0 else []
                top += v[n]
                if k and 10 + k[0] < uu.shape[1]:
                    iz = f.yorunge(uu[n - bas][None], vv[n - bas][None], np.array([10 + k[0]]), np.array([0]), saat=hs.SAAT)[0]
                    J.append(np.where(np.isfinite(iz).all(0), np.median(np.nan_to_num(iz), 0), np.nan))
                    wj.append(v[n])
        if len(J) >= s.YOL_EN_AZ and sum(wj) >= .10 * top:
            P = s.orta_yol(np.stack(J), np.array(wj))
            if P:
                out.append({"tur": "hava", "ad": "İstanbul'a inen soğuk havanın son iki günlük yolu", "p": [[0, *f.IST]] + [[-hs.SAAT[h], la, lo] for h, la, lo, _ in P], "yaricap_km": [0] + [x[3] for x in P], "uye": len(J), "pay": round(sum(wj) / top, 2)})
        else:
            ned.append(f"850 hPa'da belirgin soğuğun İstanbul'a 11–15. günlerde indiği üye az ({len(J)}); geliş yolu yazılmadı.")
        return out, " ".join(ned)


def ecmwfsiz(G: list[dict]) -> str | None:
    """11–15. günlerden ECMWF üyesi kalmayanlar için söz; hiçbirinde hiç yoksa ya da hepsinde varsa None."""
    yok = [x["d"] for x in G if not x["uye"].get("ifs", 0) + x["uye"].get("aifs", 0)]
    return f"{' ve '.join(f'{d}.' for d in yok)} günde ECMWF üyesi yok; o günün haritası yalnız GEFS üyelerindendir." if 0 < len(yok) < len(G) else None


# --- dosyalar --------------------------------------------------------------------------------------------

def pay_notu(L: u.Ogrenilen, ad: str) -> list[str]:
    """Üye payının geçmişte sıklık olarak işe yarayıp yaramadığı (`puan`daki düzen sınaması)."""
    a, b = u.PENCERE["o11" if ad == "B2" else ad]
    q = "o11" if ad == "B2" else "h3" if (a + b) / 2 <= 21 else "h4" if (a + b) / 2 <= 28 else "h5"
    x = L.puan["arsiv"]["gefsr"]["duzen"][q]["brier"]
    return [] if x[1] > 0 else ["Geçmiş sınamada bu vadede üye payları, düzenlerin olağan sıklığından daha iyi bir tahmin verdiği gösterilemedi. Payları olasılık gibi okumayın."]


ALAN_YE = {"z500": "500 hPa yüksekliğine", "t850": "850 hPa sıcaklığına", "msl": "yer basıncına"}
ALAN_DE = {"z500": "500 hPa yüksekliğinde", "t850": "850 hPa sıcaklığında", "msl": "yer basıncında"}


def canli_not(P: dict, k: dict) -> str | None:
    """Bir bloğun gerçek zamanlı koşulardaki denetiminin tek cümlesi; k: `puan["kullanim"]["bloklar"]` kaydı. Denetlenmemiş (aday olmamış) blokta None."""
    z = k.get("gercek_zamanli")
    if not z:
        return None
    yargi = lambda v: "ölçülemedi" if not v else "ekledi" if v[1] > 0 else "tahmini kötüleştirdi" if v[2] < 0 else "katkısı doğrulanamadı"
    D, L = P["denetim"], []
    for a in k["canlida"] or ["t850"]:
        e, g = (yargi(z[q].get(a)) for q in ("ecmwf", "gefs"))
        L.append(f"{ALAN_DE[a]} ikisinde de {e}" if e == g else f"{ALAN_DE[a]} ECMWF'te {e}, GEFS'te {g}")
    return f"Gerçek zamanlı koşularda ({D['ec']['n']} ECMWF, {D['ge']['n']} GEFS) denetlendi: {'; '.join(L)}."


def vorteks_seri() -> tuple[np.ndarray, np.ndarray]:
    """(gün, 60° K'de 50 hPa batı rüzgârı), 1981'den beri: küçük kayıttan, o yoksa arşivden."""
    k = ERA.with_name("canli_iklim.npz")
    Z = [dict(np.load(k))] if k.exists() else [d7.oku(ERA / f"{q}.npz", ("gun", "u50_60")) for q in range(1981, 2100) if (ERA / f"{q}.npz").exists()]
    return np.concatenate([np.asarray(z["gun"], "M8[D]") for z in Z]), np.concatenate([z["u50_60"] for z in Z])


def endeks_listesi(U: Uretim) -> list[dict]:
    L, S, E, P = U.L, U.S, U.L.endeksler(U.p), U.L.puan
    R = {b: {a: {x["ad"]: x["agirlik"] for x in U.tahmin(q)["kaynak"][a]} for a in ALAN} for b, q in (("g2", "g15"), ("h3", "h3"), ("h4", "h4"), ("h5", "h5"))}
    KB, EKLEME = {x["blok"]: x for x in P["kullanim"]["bloklar"]}, P["ekleme"]["gefsr"]

    def katki(blok):
        """{dönem: 850 hPa kaydı}; blok başka alanda da açıksa her alanınki "alanlar"dadır. "fark": yalnız bu bloğun modele eklediği beceri (pay olarak), GEFS yeniden tahminleri."""
        kayit = lambda b, q, a: {"fark": EKLEME[blok][q][a][0], "aralik": EKLEME[blok][q][a][1:], "alan": a, "kullanildi": R[b][a].get(f"durum:{blok}", 0) > .005}
        o = {}
        for b, q in (("g2", "o11"), ("h3", "h3"), ("h4", "h4"), ("h5", "h5")):
            o[b] = kayit(b, q, "t850")
            if [a for a in KB[blok]["canlida"] if a != "t850"]:
                o[b]["alanlar"] = {a: {n: v for n, v in kayit(b, q, a).items() if n != "alan"} for a in KB[blok]["canlida"]}
        return o
    out = []

    def yaz(blok, ad, deger, yuz=None, ek=None, not_=""):
        k, kt = KB[blok], katki(blok)
        ku = any(v["kullanildi"] for x in kt.values() for v in (x, *x.get("alanlar", {}).values()))
        soz = f"15. günden sonra {' ve '.join(ALAN_YE[a] for a in k['canlida'])} küçük bir ağırlıkla eklenir." if ku else "Modelin üstüne bir şey eklediği gösterilemedi; haritada kullanılmaz."
        out.append({"ad": ad, "kimlik": blok, "deger": deger, "yuzdelik": yuz, "kullanildi": ku, "alan": k["canlida"] if ku else [], "katki": kt, "canli_not": canli_not(P, k), "not": " ".join(q for q in (not_, soz) if q)} | (ek or {}))
    son = lambda a: float(np.nanmean(S[a]))
    for a, ad in (("ao", "AO"), ("nao", "NAO"), ("pna", "PNA")):
        x = E.get(a)
        yaz(a, ad, round(x["deger"], 1) if x else None, x and x["yuzdelik"], {"birim": "standart sapma"}, "Son haftanın gözlenen değeri, geçmiş kışlara göre standart sapma.")
    if np.isfinite(S["rmm1"]).any() and np.isfinite(S["rmm2"]).any():
        i = np.nonzero(np.isfinite(S["rmm1"] + S["rmm2"]))[0][-1]
        x, y = float(S["rmm1"][i]), float(S["rmm2"][i])
        ev, g = int((np.degrees(np.arctan2(y, x)) + 180) // 45) % 8 + 1, float(np.hypot(x, y))
        yaz("mjo", "MJO", f"{ev}. evre, genlik {g:.1f}".replace(".", ",").replace(f"{ev},", f"{ev}.", 1) + ("" if g >= 1 else " (zayıf)"), None, {"evre": ev, "genlik": round(g, 2)})
    x = E.get("enso")
    yaz("enso", "ENSO (Niño 3.4)", round(x["deger"], 1) if x else None, x and x["yuzdelik"], {"birim": "standart sapma"}, "Deniz sıcaklığının geçmiş kışlara göre standart sapması.")
    x = E.get("qbo")
    yaz("qbo", "QBO (50 hPa ekvator rüzgârı)", round(x["deger"], 1) if x else None, x and x["yuzdelik"], {"birim": "standart sapma"}, "Geçmiş kışlara göre standart sapma.")
    v, yy = son("u50_60"), u.yilgun(np.array([U.D], "M8[D]"))[0]          # polar vorteks: 60° K'de 50 hPa batı rüzgârı, aynı takvim haftasında geçmiş kışlar
    gv, xv = vorteks_seri()
    m = (np.abs((u.yilgun(gv) - yy + 183) % 365.25 - 183) <= 7) & (u.kis(gv) < u.kis(U.D))
    G = [float(np.nanmean(xv[m & (u.kis(gv) == q)])) for q in np.unique(u.kis(gv[m]))]
    yaz("vorteks", "Polar vorteks (60° K, 50 hPa rüzgârı)", f"{v:.0f} m/sn", round(100 * float((np.array(G) < v).mean())), {"sayi": round(v, 1), "gecmis_ortanca": round(float(np.median(G)), 1), "kis": len(G)}, f"Aynı haftanın geçmiş {len(G)} kıştaki ortancası {np.median(G):.0f} m/sn.")
    for blok, ad in (("jet", "Jet akımı (250 hPa)"), ("blokaj", "Son haftanın blokajları"), ("basinc", "Atlantik–Avrupa–Sibirya basıncı")):
        yaz(blok, ad, "son haftanın haritası" if U.p.get(blok) is not None else None, None, None, "Benzer günler aranırken kullanılır.")
    sd = (S.get("sst_son"), S.get("kar_son"))
    for blok, ad in (("sst", "Deniz sıcaklığı"), ("kar", "Avrasya kar örtüsü")):
        yaz(blok, ad, "bir hafta önceki veri" if U.p.get(blok) is not None else None, None, None, "Kaynağı bir hafta gecikmelidir. Benzer günler aranırken kullanılır.")
    return out


def endeks_son(U: Uretim) -> dict[str, str | None]:
    """{endeks: haritada kullanılabilen son ölçüm günü}; son haftada ölçüm yoksa None."""
    return {a: next((str(U.D - (7 - i) * G1) for i in range(6, -1, -1) if np.isfinite(U.S[a][i])), None) for a in ("ao", "nao", "pna", "rmm1")}


def eksikler(U: Uretim, bantlar: list[dict]) -> list[dict]:
    g = U.gun
    d0 = next(q for q in U.H.kosu if q["kaynak"] == "gefs" and q["gecikme_gun"] == 0)["son_gun"]
    out = [{"ne": "ECMWF'in 46 günlük tahmininin üyeleri.", "neden": "Açık arşivde yalnız haftalık yer basıncı, 2 m sıcaklığı ve yağış sapması var; 500 ve 850 hPa ile üyeler yok. Bu yüzden 15. günden sonra tahmin yalnız GEFS üyelerine dayanır, ECMWF yalnız karşılaştırmada kullanılır.", "nasil": "ECMWF'in S2S arşivinden (kayıtla, ücretsiz) geçmiş tahminler; günlük üyeler için ECMWF alt mevsim ürünlerine erişim gerekir."},
           {"ne": "10 Ocak 2023'ten sonrasının öğrenme arşivi.", "neden": "Kullanılan ERA5 kaydı orada bitiyor. Benzer günler ve normaller son dört kışı içermiyor.", "nasil": "ERA5 arşivinden günlük ortalamalar eklenince tamamlanır.", "komut": "python -m araclar.arsiv7i era"},
           {"ne": "Deniz sıcaklığı ve karın son haftası.", "neden": "ERA5T yaklaşık beş–yedi gün gecikmeli.", "nasil": "NOAA OISST ve IMS günlük alanları; önce geçmişte aynı tanımla sınanmaları gerekir."},
           {"ne": "15. günden sonra 850 hPa rüzgârı.", "neden": "Uzun vadeli GEFS indirmesinde rüzgâr yok; soğuğun hava yolu ancak ilk 15 gün için hesaplanıyor.", "nasil": "Günlük indirmeye 850 hPa u ve v eklenir; geçmişte sınamak için yeniden tahminlerinki de iner."},
           {"ne": "Yağışın geniş sınaması.", "neden": "Yeniden tahminlerde yağış yalnız üç üye ve 11. günden sonrası için var; ilk 10 gün için normale oran yazılmıyor.", "nasil": "GEFS yeniden tahmin arşivinden kalan sekiz üyenin yağışı."}]
    yok = [tarih(q["kosu"][:10], q["kosu"][:10]) for q in U.H.kosu if q["kaynak"] == "gefs" and not q.get("uye", 1)] + [AD[k] for k in ("ifs", "aifs") if gn.oku(g) and k not in {q["kaynak"] for q in U.H.kosu}]
    if yok:
        out.insert(0, {"ne": f"{', '.join(f'{x} GEFS koşusu' if x[0].isdigit() else f'{x} üyeleri' for x in yok)}.", "neden": "Bu sabah veri kesiminde yayımlanmamıştı ya da inmedi. Yerine başka koşu konmadı.", "nasil": "Sonraki sabahın analizinde kendiliğinden tamamlanır."})
    if 0 < d0 < 35:
        out.insert(0, {"ne": f"{tarih(g, g)} GEFS koşusunun {d0 + 1}–35. günleri.", "neden": "Veri kesiminde henüz yayımlanmamıştı. O günler bir, iki ve üç gün önceki koşulardan.", "nasil": "Koşu ertesi sabah tamamlanınca yeniden hesaplanır.", "komut": f"python -m havadrm.sabah35.indir --gun {g} --kesim KESİM && python -m araclar.ufuk7i {g} KLASÖR"})
    s_ = str(U.D + 35 * G1)
    out.append({"ne": f"{tarih(s_, s_)} sonrası.", "neden": "Üyeler 35. günde bitiyor; sonraki haftalar yazılmıyor.", "nasil": "Her gün yeni koşuyla pencere bir gün ilerler."})
    for q in U.H.dolgu[:1]:
        out.append({"ne": "ECMWF AIFS'in 30° kuzeyin güneyindeki geniş kaydı.", "neden": "500 ve 850 hPa kaydı bu koşuda eksik indi. Haritanın içi 1° kayıttan tamamlandı; haritanın dışında kalan doğu şeridinde ECMWF IFS ortalaması kullanıldı. IFS'te yapılan denemede bu işlem haritayı en çok 0,25 m ve 0,04 °C değiştirdi.", "nasil": "AIFS sektör kaydı yeniden indirilir."})
    return [{k: v for k, v in x.items() if k != "komut"} for x in out] if gn.oku(g) else out


def gercek(U: Uretim, senaryo: dict[str, dict]) -> dict | None:
    """Olmuş pencerelerin ERA5T ile karşılaştırması. Yalnız bütün günleri bilinen pencere; tahminde hiçbir yerde kullanılmaz."""
    p = cn.KOK / U.gun / "gercek.npz"
    if not p.exists():
        return None
    Z = cn.oku(p)
    g = Z["gecerli"] if "gecerli" in Z else Z["gun"]
    g = np.asarray(g, "M8[D]")
    d = (g - U.D).astype(int)
    O = {a: np.full((35, 25, 89), np.nan, "f4") for a in ALAN}
    for a in ALAN:
        for i, k in enumerate(d):
            if 1 <= k <= 35:
                O[a][k - 1] = Z[a][i]
        O[a] = O[a] - U.H.goster[a]
    ist, L = {a: f.nokta(O[a], *f.IST) for a in ALAN}, []
    kare = {a: {} for a in ALAN}
    for ad in [f"g{k}" for k in range(1, 16)] + ["o11", "h3", "h4", "h5"] + [f"s{k}" for k in range(8, 30)]:
        a0, b0 = u.PENCERE[ad]
        W = {a: O[a][a0 - 1:b0].mean(0) for a in ALAN}
        if not all(np.isfinite(W[a][:, s.IZ_LO]).all() for a in ALAN):
            continue
        q = "B2" if ad == "o11" else ad
        T, V = U.orta(q), ist_dagilim({a: f.nokta(z, *f.IST) for a, z in U.goster(q).items()}, U.tahmin(q)["w"])
        x = {"kimlik": f"d{a0}" if ad[0] == "g" else DIS.get(q, q), "ilk": str(U.D + a0 * G1), "son": str(U.D + b0 * G1), "acc": {}, "acc_avrupa": {}, "rmse": {}, "rmse_normal": {}, "istanbul": {}}
        for a in ALAN:
            x["acc"][a], x["acc_avrupa"][a] = round(s.bagint(T[a], W[a]), 2), round(s.bagint(T[a], W[a], AVRUPA), 2)
            x["rmse"][a], x["rmse_normal"][a] = round(s.rms(T[a] - W[a]), 1), round(s.rms(W[a]), 1)
            v = V[f"{a}n"]
            o = round(float(ist[a][a0 - 1:b0].mean()), 1)
            x["istanbul"][f"{a}n"] = {"tahmin": round(float(f.nokta(T[a], *f.IST)), 1), "p10": v["p10"], "p90": v["p90"], "gercek": o, "aralikta": bool(v["p10"] <= o <= v["p90"])}
        if q in senaryo and senaryo[q]["senaryo"]:
            r = [round(float(np.mean([s.bagint(m[a], W[a], s.BOLGE) for a in ("z500", "t850")])), 2) for m in senaryo[q]["_M"]]
            i = int(np.argmax(r))
            x["senaryo"] = {"yakin": senaryo[q]["senaryo"][i]["kimlik"], "ad": senaryo[q]["senaryo"][i]["ad"], "pay": senaryo[q]["senaryo"][i]["pay"], "bagint": r}
        L.append(x)
        if ad != "o11":
            for a in ALAN:
                kare[a][U.saat(ad)] = W[a]
    for a in ALAN:
        S = sorted(kare[a])
        X = np.stack([kare[a][k] for k in S])[..., s.IZ_LO]
        N = np.stack([U.H.pen(U.H.goster[a], next(q for q in KIMLIK if U.saat(q) == k)) for k in S])[..., s.IZ_LO]
        U.ek(f"yzg/{a}n", {"b": (S, X)}, "gerçekleşen: ERA5T, 1991–2020'ye göre sapma")
        U.ek(f"yzg/{a}", {"b": (S, X + N)}, "gerçekleşen: ERA5T")
    U.urun["yzg"] = {"ad": "Gerçekleşen (ERA5T)", "tur": "gercek"}
    son = str(g[np.isfinite(Z["z500"]).all((1, 2))].max()) if len(g) else None
    return {"kaynak": "ERA5T", "son": son, "urun": "yzg", "pencere": L, "izgara": "2,5°", "not": ["Bu bölüm tahmin değildir ve tahminde kullanılmadı: günler geçtikten sonra eklendi.", "Tahmin ile ölçüm burada aynı 2,5° ızgarada karşılaştırılır; ilk 15 günün 1° haritasındaki İstanbul değerinden biraz ayrılabilir.", "Tek bir tahmin tarihidir; becerinin kanıtı geçmiş sınamadır."]}


AVRUPA = ((30.0, 72.5), (-15.0, 60.0))
KIMLIK = [f"g{k}" for k in range(1, 16)] + ["h3", "h4", "h5"] + [f"s{k}" for k in range(8, 30)]


def en_iyi_haritalar(U: Uretim) -> None:
    """`yz`: bütün saatler 1°'de; 15. günden sonrası 2,5° hesabın ara değeri."""
    A: dict[str, dict[int, np.ndarray]] = {}
    ko = lambda a, k, x: A.setdefault(a, {}).__setitem__(k, x)
    for ad in KIMLIK:
        k, R = U.saat(ad), U.tahmin(ad)
        for a in ALAN:
            y = R["orta"][a] + U.H.pen(U.H.fk[a], ad)
            if ad[0] == "g":
                M, S = U.H.gunluk1(a, int(ad[1:]), y, R["wa"][a])
            else:
                M, S = s.bire(y + U.H.pen(U.H.goster[a], ad)), s.bire(y)
            ko(a, k, M), ko(f"{a}n", k, S), ko(f"{a}s", k, s.bire(R["sd"][a])), ko(f"{a}b", k, s.bire(U.L.beceri(a, ad)["maske"]))
        ko("blokp", k, s.bire(U.blokp(ad, R["w"])))
        y = U.yagn(*u.PENCERE[ad], R["w"])
        if y is not None:
            ko("yagn", k, s.bire(y))
    IK = " (15. günden sonra 2,5° hesabın ara değeri)"
    K = {"n": "hesap: GEFS, IFS, AIFS üyeleri, kayması düzeltilmiş ve geçmiş beceriye göre normale çekilmiş; 1991–2020'ye göre sapma" + IK, "s": "hesap: beklenen hata (bir standart sapma)", "b": "geçmiş sınama: tahminin normalden iyi olduğunun kanıtı, 0–1"}
    for a, x in A.items():
        S = sorted(x)
        U.ek(f"yz/{a}", {"k": (S, np.stack([x[k] for k in S]))}, "hesap: blokajlı üye payı, %" if a == "blokp" else "hesap: normalin yüzdesi, yalnız GEFS üyeleri" if a == "yagn" else K[a[-1]] if a not in ALAN else "hesap: normal (1991–2020) + sapma" + IK)
    U.urun["yz"] = {"ad": "Yapay zekâ, en iyi tahmin", "tur": "yz", "uye": U.H.n}


def benzer_haritalari(U: Uretim, E: dict[str, np.ndarray], w: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    """`yzb`: 30 benzer günün sonrasının ağırlıklı ortalaması, sönümsüz. → {pencere: {alan: [benzer, 25, 89] gösterilen sapma}}"""
    W, z = {}, s.IZ_LO
    P = [q for q in KIMLIK if q[0] != "g"]
    for ad in P:
        a0, b0 = u.PENCERE[ad]
        W[ad] = {a: E[a][:, a0 - 1:b0].mean(1) + U.H.pen(U.H.fk[a], ad) for a in ALAN}
    P = sorted(P, key=U.saat)
    S, c = [U.saat(q) for q in P], {}
    for a in ALAN:
        O, D = [], []
        for ad in P:
            x = W[ad][a]
            m = np.isfinite(x[:, 0, 0])
            p = w[m] / w[m].sum()
            O.append(np.tensordot(p, x[m], 1))
            D.append(np.sqrt(np.tensordot(p, (x[m] - O[-1]) ** 2, 1)))
        O, D = np.stack(O), np.stack(D)
        U.ek(f"yzb/{a}n", {"b": (S, O[..., z])}, "ERA5: 30 benzer günün sonrasının ağırlıklı ortalaması, kendi yıllarının normaline göre")
        U.ek(f"yzb/{a}", {"b": (S, (O + np.stack([U.H.pen(U.H.goster[a], q) for q in P]))[..., z])}, "ERA5: bugünün normali + benzerlerin sapması")
        U.ek(f"yzb/{a}s", {"b": (S, D[..., z])}, "benzerlerin arasındaki yayılım")
    U.urun["yzb"] = {"ad": "Geçmiş benzerler", "tur": "yz", "uye": len(w)}
    return W


def uret(gun: str, klasor) -> dict:
    t0, U = time.time(), Uretim(gun, klasor)
    L, D, H = U.L, U.D, U.H
    en_iyi_haritalar(U)
    B, E, bw = benzerler(gun, L, U.p)
    BW = benzer_haritalari(U, E, bw)
    takvim = [k for k in range(11, 30) if date.fromisoformat(str(D + k * G1)).day in (1, 8, 15, 22)]
    SN, bant = {}, []
    for ad in ["B1", "B2", "h3", "h4", "h5", *(f"s{k}" for k in takvim)]:
        a, b = (1, 10) if ad == "B1" else (11, 15) if ad == "B2" else u.PENCERE[ad]
        gunluk, son = ad in DIS, {"B1": "g10", "B2": "g15"}.get(ad, ad)
        ilk_, son_ = str(D + a * G1), str(D + b * G1)
        BC, R = beceri(L, son), None if ad == "B1" else U.tahmin(ad)
        x = {"kimlik": DIS.get(ad, ad), "ad": BANT_AD.get(DIS.get(ad, ad)) or f"{tarih(ilk_, son_)} haftası", "ilk": ilk_, "son": son_, "tur": "gunluk" if gunluk else "ortalama", "saat": [24 * d for d in range(a, b + 1)] if gunluk else [U.saat(ad)],
             "beceri": BC, "durum": en_zayif(BC), "kaynak": U.kaynak(ad), "not": [], "senaryo": []}
        if ad[0] == "s":
            x["takvim"], x["s"] = True, a
        if gunluk:
            x["gunluk"] = [{"d": d, "gun": str(D + d * G1), "durum": en_zayif(q := beceri(L, f"g{d}")), "acc": {k: v["acc"] for k, v in q.items()}, "istanbul": U.istanbul(f"g{d}"), "kaynak": U.kaynak(f"g{d}"),
                            "uye": {k: int((U.tahmin(f"g{d}")["w"][z] > 0).sum()) for k, z in H.dilim.items()}} for d in range(a, b + 1)]
            x["not"].append(f"Yazılan bağıntı dönemin son gününe ({b}. gün) aittir; önceki günlerde daha yüksektir. Sınama GEFS'in geçmiş tahminleriyledir; bugünkü karışımda ECMWF de var.")
            x["not"].append("Dönemin kaynak payları günlerin ortalamasıdır; her günün kendi payı ayrıca yazılıdır.")
            x["not"] += [q for q in (ecmwfsiz(x["gunluk"]),) if q]
        else:
            x["istanbul"] = U.istanbul(ad)
        if ad != "B1":
            ol, _, _ = U.olgular(ad, R["w"], float(1 / (R["w"] ** 2).sum()))
            x |= ol
            o = SN[ad] = U.senaryolar(ad)
            x["senaryo"], x["obek"] = o["senaryo"], o["obek"]
            x |= {k: o["obek"][k] for k in ("sinirda", "sinir_k") if k in o["obek"]}
            if gunluk:                                                    # bütün havuzun ortak soğuk yolu: senaryo çıkmasa da yazılır
                yol, neden = U.yol(ad, R["w"])
                x["yol"], x["yol_neden"] = yol or None, neden or None
            x["not"] += o["not"] + (pay_notu(L, ad) if o["senaryo"] else [])
            M, x["_w"] = U.orta(ad), R["w"]
            r, ay = U.ecuyum(ad, M)
            x["ec46"] = ay and {"r": r} | ay
            if not gunluk:
                say = [q for q in H.kosu if q["kaynak"] == "gefs"]
                ka = [q for i, q in enumerate(say) if R["w"][31 * i:31 * i + 31].sum() > 0]
                if ka and all(q["gecikme_gun"] > 0 for q in ka):
                    x["not"].append("Üyeler " + ", ".join(tarih(q["kosu"][:10], q["kosu"][:10]) for q in ka) + " GEFS koşularından; bugünkü koşu veri kesiminde bu kadar uzağa ulaşmamıştı.")
                ek = [(q, b - q["son_gun"]) for q in ka if q["son_gun"] < b]
                if ek:
                    x["not"].append(" ".join(f"{tarih(q['kosu'][:10], q['kosu'][:10])} koşusunda dönemin {'son günü' if n == 1 else f'son {n} günü'} yok; ortalaması eldeki günlerden." for q, n in ek))
                if o["senaryo"]:                                          # benzerlerin kaçı hangi senaryoya yakın gelişti: bilgi, paya girmez
                    fark = [{k: m[k] - M[k] for k in ALAN} for m in o["_M"]]
                    ok = np.isfinite(BW[ad]["z500"][:, 0, 0])
                    g = np.array([np.argmax([np.mean([s.bagint(BW[ad][k][i] - M[k], q[k], s.BOLGE) for k in ("z500", "t850")]) for q in fark]) for i in np.nonzero(ok)[0]])
                    for i, n in enumerate(x["senaryo"]):
                        n["benzer"] = {"sayi": int((g == i).sum()), "toplam": int(ok.sum()), "pay": round(float(bw[ok][g == i].sum() / bw[ok].sum()), 2)}
        bant.append(x)
    ort = np.mean([b["_w"] for b in bant if b["kimlik"] != "g1"], 0)
    for x, y in [("B2", "h3"), ("h3", "h4"), ("h4", "h5"), *((f"s{p}", f"s{q}") for p, q in zip(takvim, takvim[1:]))]:
        q = next(b for b in bant if b["kimlik"] == DIS.get(x, x))
        if SN[x]["senaryo"] and SN[y]["senaryo"]:
            q["gecis"] = s.gecis(SN[x]["_uye"], SN[y]["_uye"], ort, [n["kimlik"] for n in SN[x]["senaryo"]], [n["kimlik"] for n in SN[y]["senaryo"]])
        else:
            q["gecis"] = []
    for b in bant:
        b.pop("_w", None)
        b.setdefault("gecis", [])
    kayan = []
    for k in range(8, 30):
        BC = beceri(L, f"s{k}")
        kayan.append({"ilk": str(D + k * G1), "son": str(D + (k + 6) * G1), "s": k, "urun": "yz", "saat": U.saat(f"s{k}"), "durum": en_zayif(BC), "beceri": {a: {q: v[q] for q in ("acc", "aralik")} for a, v in BC.items()},
                      "istanbul": U.istanbul(f"s{k}")} | ({"bant": f"s{k}"} if k in takvim else {}))
    G = gercek(U, SN)
    y = {"sema": 1, "gun": gun, "uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
         "girdi": {"kesim": U.kesim, "kosu": H.kosu, "durum": {"ilk": str(D - 7 * G1), "son": str(D - G1), "endeks_son": max((x for x in endeks_son(U).values() if x), default=None), "endeks_gun": endeks_son(U)}, "ec46": U.ec and U.ec["bilgi"]["kosu"], "ogrenme": {"gefs_yeniden_tahmin_kosu": 343, "sinanan": L.puan["n"], "kis": L.puan["kis"]}, "uye": H.n, "dolgu": H.dolgu},
         "tanim": {"pay": "Üyelerin ağırlık payı; olasılık değildir.", "sapma": "1991–2020 normaline göre. Bilgi azaldıkça harita sıfıra değil, son 20 kışın bu normalden farkına yaklaşır; bu fark tahmin değildir.", "blok": "Payı, modelin geçmiş tahminlerindeki olağan paydan belirgin büyük olan yerler. 500 hPa akışı en az dört gün ters.", "rezerv": f"Dönem ortalaması 850 hPa'da normalden en az {-s.SOGUK:.1f} °C soğuk olan üyelerin payı, modelin olağan payından belirgin büyükse ve ortalama en az 1 °C soğuksa.".replace("4.3", "4,3"),
                   "yagis": "Normalin yüzdesi. Yalnız GEFS üyeleri; model kendi geçmişine göre düzeltilir ve ölçülen beceri kadar 100'e çekilir.", "ad": f"Senaryonun adı: üyelerin olağan farklılığının en az {s.AD_ESIK['msl'][0]}'i ve 1 hPa / 1 °C'yi geçen en güçlü basınç sapması ile Türkiye, yoksa Balkanlar, yoksa en belirgin bölge sıcaklığı.".replace("0.35", "0,35"),
                   "senaryo_sayisi": "Üyelerin rastgele yarılarında aynı öbekleri veren (en az 0,70 bağıntı) en büyük sayı, en çok 4; her payı en az %10. İkiye bölünme bile yinelenmiyorsa senaryo yazılmaz. Ölçü eşiğe 0,03'ten yakınken sayı değişebiliyorsa bu ayrıca yazılır. Bu eşiği öbeksiz rastgele havuzlar da sık geçer: senaryolar olası gidişlerin bölünmesidir, ayrı ayrı hava düzenlerinin kanıtı değildir.", "temsil": "Senaryonun adını kuran bölgelerde aynı yönü gösteren üyelerden, haritası senaryonunkine en yakın olanı. Benzerlik (0–1) 500 ve 850 hPa haritalarının bağıntısıdır; 0,5'in altı zayıftır.",
                   "istanbul": "Değer, haritanın İstanbul noktasıdır; yüzdelikler aynı ızgarada üyelerden okunur (ilk 15 gün 1°, sonrası 2,5°).", "saat": "Günlük kareler 24×gün; dönem ortalamaları dönemin ilk günü; kayan haftalarda 24×gün+6 yalnız anahtardır."},
         "bant": bant, "kayan": kayan, "benzer": B, "benzer_not": ["Benzer günler tahminin üstüne geçmiş sınamada bir şey eklemedi; haritaya girmez, yalnız geçmişte ne olduğunu gösterir.", "Sütunlar o günün çevresindeki yedi günün ortalamasıdır, kendi yıllarının normaline göre."],
         "benzer_sonum": {a: {b: round(L.benzer_sonum(a, b), 2) for b in ("o11", "h3", "h4", "h5")} for a in ALAN}, "yagis_beceri": U.ref.puan, "endeks": endeks_listesi(U),
         "kullanim": {"kapi": L.puan["kullanim"]["kapi"], "gercek_zamanli": {ad: {"kosu": L.puan["denetim"][k]["n"], "kis": L.puan["denetim"][k]["kis"]} for k, ad in (("ec", "ecmwf"), ("ge", "gefs"))},
                      "blok": [{k: q[k] for k in ("blok", "ad", "canlida", "neden", "modelin_ustune", "gercek_zamanli")} for q in L.puan["kullanim"]["bloklar"] if q["gercek_zamanli"]]}, "eksik": eksikler(U, bant)}
    if G:
        y["gercek"] = G
    kaydet(U, y)
    boy = sum(p.stat().st_size for q in U.urun for p in (U.k / q).rglob("*.json"))
    print(f"{gun}: {time.time() - t0:.0f} sn, {len(U.urun)} ürün, {len(U.alan)} alan, {boy / 1e6:.1f} MB, yz.json {(U.k / 'yz.json').stat().st_size / 1e3:.0f} KB")
    return y


def kaydet(U: Uretim, y: dict) -> None:
    """Paketler yazılmıştır: katalog (kilitle), sonra yz.json. Bu aracın önceki çalışmasından kalan `yz*` kayıtları düşer; başkasınınkine dokunulmaz."""
    bizim = lambda q: q in ("yz", "yzb", "yzg") or q.startswith("yz-")
    K = hp.katalog_oku(U.k)
    hp.ekle(U.k, U.urun, U.alan, sil=tuple(a for a in K.get("alan", {}) if bizim(a.split("/")[0]) and a not in U.alan))
    with hp.kilit(U.k):
        K = hp.katalog_oku(U.k)
        K["urun"] = {q: x for q, x in K["urun"].items() if not bizim(q) or q in U.urun}
        hp._atomik(U.k / "katalog.json", json.dumps(K, ensure_ascii=False, separators=(",", ":")))
    hp._atomik(U.k / "yz.json", json.dumps(y, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    if sys.argv[1] == "referans":
        referans()
    else:
        uret(sys.argv[1], sys.argv[2])
