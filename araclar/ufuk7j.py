"""7J ürünleri: dönem raporu (`yj.json`), geliştirilen tahminin haritaları (`yj`) ve ulaşan eksi ulaşmayan üyelerin günlük farkları (`yj-<dönem>-ayr`). Ağ yok, üretim çağırmaz.

    python -m araclar.ufuk7j GÜN KLASÖR        KLASÖR/GÜN: yz.json, katalog.json hazır olmalı (`araclar.ufuk7i`)

Önce gerekenler: `.cache/7j` rejim_canli_<GÜN>.npz (`rejim7j`), benzer_<GÜN>.json (`sinama7j`), denetim_<GÜN>.json (`denetim7j canli`; araştırma günlerinde depodaki kayıt); `.cache/7k` (yoksa 7j) senaryo_<GÜN>.json/.npz (`senaryo7j.canli_dosya`); ölçü tabloları `havadrm/analysis/{denetim7j,ufuk7j}.json`.
Önceki analiz: günün kaydı (`sabah35.gun`) varsa `.cache/7j/onceki_<GÜN>.json`daki küçük durum (`y7j_yaz`, `Onceki`), yoksa ONCEKI'deki araştırma günü.
Cümleler `havadrm/analysis/rapor7j.py`dendir. Yeniden çalıştırınca yalnız `yj*` kayıtları yenilenir; içerik aynıysa yazılma zamanı da değişmez.

ANLAMLILIK  payların olağandan ve önceki analizden farkı `senaryo7j.Oynaklik` ile sınanır: art arda koşuların üyeleri bağımsız sayılmaz.

HARİTALAR
  yj           yz ile aynı ızgara (1°) ve saatler. Yalnız geliştirilen tahminin açık olduğu alan ve pencerede kare yenidir; öbür kareler yz'nin aynısıdır.
  z500b ..     yz'nin geçmiş sınama maskesi (temel tahmin); geliştirilen tahminin nokta nokta sınaması yoktur.
  yj-X-ayr     Türkiye'ye soğuk ulaşan eksi ulaşmayan üyeler, koşu içi fark; ayrışmanın başladığı günden dönemin sonuna, günlük, 2,5°.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from araclar import denetim7j as dj, rejim7j as rj, sinama7j as s7, ufuk7i as au
from havadrm.sabah35 import gun as gn
from havadrm.analysis import harita_paket as hp, rapor7j as y, rejim7j as r, senaryo7j as sj, ufuk7i as u, ufuk7i_senaryo as s

ALAN = u.ALAN
OZ = Path(__file__).resolve().parents[1] / ".cache/7j"
ONCEKI = {"2026-12-29": "2026-12-27"}                                       # kaydı olmayan araştırma günlerinin önceki analizi; yoksa kendi koşuları karşılaştırılır
G1 = np.timedelta64(1, "D")
RAPOR_NOT = ["Yüzdeler üyelerin ya da üye günlerinin payıdır, olasılık değildir. Olağan pay, modelin aynı vadede geçmiş koşularda gösterdiği paydır; soğuk paylarında geçmiş koşular, o kışlardan bu yana gözlenen ısınma kadar kaydırılmıştır.",
             "Senaryo adları normalden farkı anlatır: “yüksek basınç”, basıncın orada normalden yüksek olmasıdır, kapalı bir merkez bulunması gerekmez.",
             "Bir bölgeye soğuk ulaşması: dönemde en az bir gün, bölge ortalamasında 850 hPa sıcaklığının normalden en az 4,3 °C düşük olması.",
             "Üye grupları arasındaki farklar birlikte görülür; neden oldukları ayrıca sınanmadı."]
oku = lambda ad: json.loads((OZ / ad).read_text(encoding="utf-8"))
yuv = lambda v, n=2: [round(float(x), n) for x in v]
bizim = lambda q: q == "yj" or q.startswith("yj-")


# --- üye havuzları ----------------------------------------------------------------------------------------

class Havuz:
    """Bir analiz gününün üye dizileri: kutu [üye, 35, 4] (`senaryo7j`), rejimler [üye, 35, 14] (`rejim7j`)."""

    def __init__(self, gun: str):
        with np.load(sj.canli_dosya(gun, "npz")) as z:
            self.C, self.kaynak, self.kosu = z["kutu"], z["uye_kaynak"].astype(str), z["uye_kosu"].astype(str)
        with np.load(OZ / f"rejim_canli_{gun}.npz") as z:
            assert [str(k) for k in z["u_kosu"]] == list(self.kosu)
            self.var, self.alan, self.tur, self.la, self.lo = z["u_var"], z["u_alan"], [str(t) for t in z["tur"]], z["u_la"], z["u_lo"]
            self.J, self.P, self.N = json.loads(str(z["json"])), z["pay_gefs"].astype("f8"), z["normal"].astype("f8")
        self.gun, self.D = gun, np.datetime64(gun, "D")

    def kosulara(self, w: np.ndarray, D: np.datetime64 | None = None) -> dict:
        """`senaryo7j.kosulara`; gecikme D gününe göre (verilmezse bu analizin günü)."""
        g = np.array([float(((self.D if D is None else D) - np.datetime64(k.rstrip("Z"))) / np.timedelta64(1, "h")) / 24 for k in self.kosu])
        return sj.kosulara(w, np.char.add(np.char.add(self.kaynak.astype(str), " "), self.kosu.astype(str)), g)

    def kosular(self, a: int, b: int) -> list[str]:
        """a..b günlerini kapsayan GEFS koşuları, en yeniden eskiye."""
        v = np.isfinite(self.C[:, a - 1:b, 2]).sum(1) >= b - a + 1 - s.EKSIK
        return sorted({k for k, g, q in zip(self.kosu, self.kaynak, v) if q and g == "gefs"}, reverse=True)

    def uyeler(self, a: int, b: int) -> int:
        """a..b günlerini gören GEFS üyesi sayısı."""
        return int(((np.isfinite(self.C[:, a - 1:b, 2]).sum(1) >= b - a + 1 - s.EKSIK) & (self.kaynak == "gefs")).sum())

    def agirlik(self, goreli: dict[str, float]) -> np.ndarray:
        w = np.array([goreli.get(k, 0.0) if g == "gefs" else 0.0 for k, g in zip(self.kosu, self.kaynak)])
        return w / w.sum()

    def ozet(self, w: np.ndarray, a: int, b: int) -> dict:
        """Rejim payları (üye günleri, %), güzergâh payları (üye, %) ve Türkiye ortalaması; "sd" üyeler arası, "q" [üye] bu dönemi gören üyelerin ağırlığı."""
        R, sd = rejim_pay(self.var, self.alan, w, a, b)
        x = self.C[:, a - 1:b]
        v = np.isfinite(x[..., 2]).sum(1) >= b - a + 1 - s.EKSIK
        q = w * v / (w * v).sum()
        sg = (np.where(np.isfinite(x), x, 99) <= sj.SOGUK).any(1)
        o = np.nanmean(np.where(v[:, None], x[..., 2], 0), 1)
        m = float(q @ o)
        return {"rejim": R, "rejim_sd": sd, "guzergah": dict(zip(sj.GUZERGAH, 100 * q @ sg)), "ort": m, "ort_sd": float(np.sqrt(q @ (o - m) ** 2)), "q": q, "uye": int((q > 0).sum())}


# --- yarına taşınan durum ---------------------------------------------------------------------------------

Y7J_ADIM = {"kutu": .002, "z500": .02, "t850": .002, "msl": .002}


def _tam(x: np.ndarray, adim: float, esik: float | None = None) -> np.ndarray:
    """Değer → int16 (eksik −32768); `esik` verilirse yuvarlama hiçbir değeri eşiğin öbür yanına geçirmez."""
    x = np.asarray(x, "f8")
    v = np.isfinite(x)
    q = np.where(v, np.rint(np.where(v, x, 0) / adim), 0).astype("i4")
    if esik is not None:
        g = _deger(q, adim) <= esik
        q += (v & (x <= esik) & ~g) * -1 + (v & (x > esik) & g) * 1
    if np.abs(q).max() > 32767:
        raise ValueError("değer 16 bite sığmıyor")
    return np.where(v, q, -32768).astype("i2")


def _deger(q: np.ndarray, adim: float) -> np.ndarray:
    return np.where(q == -32768, np.nan, q * adim).astype("f4")


def _sik(q: np.ndarray) -> str:
    """int16 → son eksende fark, bayt düzlemleri, sıkıştırılmış metin."""
    f_ = np.diff(q.astype("i4"), axis=-1, prepend=0).astype("u2")
    return rj.kodla(np.stack([(f_ & 255).astype("u1"), (f_ >> 8).astype("u1")]))


def _ac(t: str, boy) -> np.ndarray:
    b = rj.coz(t, "u1").reshape(2, *boy)
    return np.cumsum(b[0].astype("u2") | (b[1].astype("u2") << 8), -1, dtype="u2").astype("i2")


def y7j_yaz(R: Rapor) -> dict:
    """Yarının karşılaştırmasına yeten küçük durum (JSON'a yazılabilir, ~130 KB): GEFS üyelerinin kutu sıcaklıkları ve rejimleri, bugünkü rejimler, takvim haftalarının eski ve yeni haritası. `Onceki` okur."""
    H = R.H
    m = H.kaynak == "gefs"
    x = {"sema": 1, "gun": R.gun, "kosu": list(H.kosu[m][::31]), "kutu": _sik(np.moveaxis(_tam(H.C[m], Y7J_ADIM["kutu"], sj.SOGUK), 1, -1)), "tur": H.tur, "var": rj.kodla(np.packbits(H.var[m])), "alan": rj.kodla(np.packbits(H.alan[m])),
         "simdi": {q["tur"]: q["var"] for q in H.J["simdi"]}, "harita": {}}
    for ad in R.bant:
        if ad[0] == "s" and u.PENCERE[ad][0] >= 12:                      # yarın 11. günden sonrasına düşen haftalar
            x["harita"][ad] = {}
            for al in ALAN:
                t = R.C.tahmin(ad, al)
                x["harita"][ad][al] = {"eski": _sik(_tam(t["eski"], Y7J_ADIM[al]))} | ({"yeni": _sik(_tam(t["yeni"], Y7J_ADIM[al]))} if t["acik"] else {})
    return x


class Onceki(Havuz):
    """`y7j_yaz` kaydından önceki analizin havuzu; `tahmin` takvim haftalarının haritasını `sinama7j.Canli` gibi verir."""

    def __init__(self, x: dict):
        if x["sema"] != 1:
            raise ValueError("y7j: bilinmeyen biçim")
        n = 31 * len(x["kosu"])
        self.gun, self.D, self.tur, self._x = x["gun"], np.datetime64(x["gun"], "D"), x["tur"], x
        self.kosu, self.kaynak = np.repeat(np.array(x["kosu"]), 31), np.full(n, "gefs")
        self.C = np.moveaxis(_deger(_ac(x["kutu"], (n, 4, 35)), Y7J_ADIM["kutu"]), -1, 1)
        bit = lambda k, b: np.unpackbits(rj.coz(x[k], "u1"), count=int(np.prod(b))).reshape(b).astype(bool)
        self.var, self.alan = bit("var", (n, 35, len(self.tur))), bit("alan", (n, 35))
        self.J = {"simdi": [{"tur": k, "var": v} for k, v in x["simdi"].items()]}

    def tahmin(self, ad: str, al: str) -> dict:
        q = self._x["harita"][ad][al]
        X = {k: _deger(_ac(v, (25, 89)), Y7J_ADIM[al]) for k, v in q.items()}
        return {"acik": "yeni" in X, "yeni": X.get("yeni", X["eski"]), "eski": X["eski"]}


def onceki_oku(gun: str) -> Onceki | None:
    """Taşınan durum; yoksa ya da bu günden önce değilse None (o zaman karşılaştırılacak kayıt yoktur)."""
    h = rj.onceki_yolu(gun)
    x = json.loads(h.read_text(encoding="utf-8")).get("y7j") if h.exists() else None
    return Onceki(x) if x and x["gun"] < gun else None


OLCUM_YOK = "Son günün ölçümü gelmedi; bu sabah hangi düzenlerin sürdüğü, hangisinin bittiği yazılamadı."


def bilinmeyen(J: dict) -> list[str]:
    """Son günü ölçülemeyen düzenler: ne sürüyor ne bitti denebilir."""
    return [x["tur"] for x in J["simdi"] if x["var"] is None]


def rejim_pay(var: np.ndarray, alan: np.ndarray, w: np.ndarray, a: int, b: int) -> tuple[np.ndarray, np.ndarray]:
    """→ ([tür] üye günlerinin %'si, `senaryo7j` ile aynı tanım; [tür] üye paylarının standart sapması)."""
    al, v = alan[:, a - 1:b].astype(float), var[:, a - 1:b].astype(float)
    q = w[:, None] * al
    p = 100 * np.tensordot(q, v, 2) / q.sum()
    m = (w > 0) & (al.sum(1) >= b - a + 1 - s.EKSIK)
    uy = 100 * (v[m] * al[m][..., None]).sum(1) / al[m].sum(1)[:, None]
    wm = w[m] / w[m].sum()
    return p, np.sqrt(wm @ (uy - wm @ uy) ** 2)


def rejim_normal(ref: sj.Ref, a: int, b: int) -> np.ndarray:
    """Modelin olağan payı (%)."""
    return 100 * ref.var[:, :, a - 1:b][np.isfinite(ref.ek[:, :, a - 1:b, 0])].mean(0)


def rejimler(H: Havuz, ref: sj.Ref, w: np.ndarray, a: int, b: int, oyn: sj.Oynaklik) -> tuple[list[dict], int]:
    """Dönemin 11 düzeni: pay, olağan pay, önceki eşit uzunluktaki dönemin payı, "etkin" bağımsız üye karşılığı (`Oynaklik`, düzen başına ölçülmüş), ayırt ediliyor mu (yanlış bulgu denetimi %10)."""
    p, _ = rejim_pay(H.var, H.alan, w, a, b)
    n = rejim_normal(ref, a, b)
    a0, b0 = sj.onceki(a, b)
    once, _ = rejim_pay(H.var, H.alan, w, a0, b0)
    assert H.tur == oyn.tur
    K = H.kosulara(w)
    N, sd = oyn.etkin("gun", a, b, K), oyn.olcum("gun", a + K["g"].min(), b - a + 1)["sd"]
    z = (p - n) / np.maximum(sd / np.sqrt(N), 1e-6)
    I = [i for i, t in enumerate(H.tur) if not t.endswith("_sirt") or t == "atl_sirt"]
    ay = r.bh(np.array([_p(z[i]) for i in I]), .1)
    return [{"tur": H.tur[i], "ad": r.AD[H.tur[i]], "pay": float(p[i]), "normal": float(n[i]), "once": float(once[i]), "z": float(z[i]), "etkin": round(float(N[i])), "ayrik": bool(q)} for i, q in zip(I, ay)], int((w > 0).sum())


YAKIN = 8                                                                # bundan önceki günlerde pay gerçek bir tahmindir, "sıradan koşu" ölçüsü anlamsızdır: bir koşunun üyesi (31) sayılır


def gidis(H: Havuz, oyn: sj.Oynaklik) -> list[dict]:
    """`rejim7j.gidis`, 8. günden sonra bağımsız üye karşılığıyla: "olusum", "alt" ve "yuksek" yalnız olağan oynaklığı aşan farktır; aşmayan fark cümlede kalır ve öyle olduğu yazılır. "cozulme" (payın normale inmesi) 31 üyeyle
    aranır: orada geniş aralık, ayırt edilemeyen payı normale inmiş gösterirdi."""
    g, E = H.D + np.arange(1, 36), np.full((35, len(H.tur)), 31.0)
    for d in range(YAKIN, 36):
        w = ((H.kaynak == "gefs") & H.alan[:, d - 1].astype(bool)).astype("f8")
        if w.any():
            E[d - 1] = np.minimum(31, oyn.etkin("gun", d, d, H.kosulara(w)))
    return [gidis_birlestir(e, r.gidis(H.P, H.N, g, H.J["simdi"], H.J.get("omur"), E[:, k])[k]) for k, e in enumerate(H.J["gidis"])]


def gidis_birlestir(e: dict, s_: dict) -> dict:
    """e: 31 üyeyle, s_: bağımsız üye karşılığıyla bulunan satır → tek satır."""
    c, ek = e["cumle"], lambda q: "; fark olağan oynaklık içinde." if q is None else f"; fark ancak {q['d']}. günden sonra olağan oynaklığı aşıyor."
    if e["alt"] != s_["alt"]:
        c = c.removesuffix(".") + ek(s_["alt"])
    if e["olusum"] != s_["olusum"]:
        i = c.index(").") + 1
        c = c[:i] + ek(s_["olusum"]) + c[i + 1:]
    son = max((q["d"] for q in e["gun"]), default=0)
    if "gün boyunca normalin üstünde" in c and (k := max(s_["yuksek"], default=0)) < son:
        c = c.replace("gün boyunca normalin üstünde", f"gün boyunca normalin üstünde; {k}. günden sonra fark olağan oynaklık içinde")
    return s_ | {"cozulme": e["cozulme"], "cumle": c}


def _p(z: float) -> float:
    from math import erfc, sqrt
    return erfc(abs(z) / sqrt(2))


def karsilastir(Y: Havuz, wy: np.ndarray, vy: tuple, E: Havuz, we: np.ndarray, ve: tuple, oyn: sj.Oynaklik) -> dict:
    """Aynı takvim günleri, iki üye havuzu, aynı ölçü. z: farkın, sıradan günlerde iki havuz arasında beklenen değişime oranı (üye gürültüsü ve koşudan koşuya değişen işaret; ortak koşu iki yanda da aynıdır)."""
    p, q = Y.ozet(wy, *vy), E.ozet(we, *ve)
    K = Y.kosulara(p["q"]), E.kosulara(q["q"], Y.D)
    oran = lambda e, n: {"eski": float(e), "yeni": float(n), "z": oyn.fark_z(float(e), float(n), *K, *vy)}
    I = [i for i, t in enumerate(Y.tur) if not t.endswith("_sirt") or t == "atl_sirt"]
    zr = (p["rejim"] - q["rejim"]) / np.maximum(np.sqrt((p["rejim_sd"] ** 2 + q["rejim_sd"] ** 2) / 2) * oyn.fark_sd("gun", *K, *vy), 1)
    ay = r.bh(np.array([_p(zr[i]) for i in I]), .1)
    R = [{"tur": Y.tur[i], "ad": r.AD[Y.tur[i]], "eski": float(q["rejim"][i]), "yeni": float(p["rejim"][i]), "z": float(zr[i]), "ayrik": bool(t)} for i, t in zip(I, ay)]
    return {"vade": list(ve), "n": [p["uye"], q["uye"]], "guzergah": {k: oran(q["guzergah"][k], p["guzergah"][k]) for k in sj.GUZERGAH}, "rejim": sorted(R, key=lambda x: -abs(x["z"])),
            "ortalama": {"eski": q["ort"], "yeni": p["ort"], "z": float((p["ort"] - q["ort"]) / (np.sqrt((p["ort_sd"] ** 2 + q["ort_sd"] ** 2) / 2) * oyn.fark_sd("ortalama", *K, *vy)[0]))}}


# --- motorun geçmiş tablosu -------------------------------------------------------------------------------

def basvuru() -> list[dict]:
    """Ham, düzeltilmiş ve eski motorun `denetim7j.json`da bulunmayan dönemlerdeki (12–18, 19–25, 26–32. gün) geçmişi; aynı işlev, yeni aday yok."""
    yol = OZ / "rapor_kiyas.json"
    if yol.exists():
        return json.loads(yol.read_text())
    out = []
    for K in (dj.GELISTIRME, dj.KILITLI):
        Q = dj.kiyas_oku(K)
        P = ("s12", "s19", "s26")
        I = [Q["pencere"].index(p) for p in P]
        out += [q for q in dj.degerlendir({k: {a: Q["tahmin"][k][a][:, I] for a in ALAN} for k in ("ham", "duzeltilmis", "eski")}, Q["D"], P, K, ("harita",))]
    yol.write_text(json.dumps(out, ensure_ascii=False))
    return out


def kiyas_tablosu(PU: dict, DE: dict) -> list[dict]:
    """Sözleşmedeki "kiyas": harita bölgesi, dönem başına iki kış kümesi. Kapalı alan ve dönemde ürün eski motordur, farkı sıfırdır."""
    B = {(q["aday"], q["pencere"], q["alan"], q["kis"][0]): q for q in basvuru()}
    D = {(q["pencere"], q["alan"], tuple(q["kis"])): q for q in DE["kiyas"] if q["bolge"] == "harita"}
    out = []
    for kume in ("kilitli", "gelistirme"):
        for q in PU["puan"][kume]:
            if q["bolge"] != "harita":
                continue
            p, a, k = q["pencere"], q["alan"], q["kis"]
            d = D.get((p, a, tuple(k)))
            al = lambda m: {"mse": d[m]["mse"], "acc": d[m]["acc"]} if d else {"mse": B[m, p, a, k[0]]["mse"], "acc": B[m, p, a, k[0]]["acc"]}
            acik = p in PU["acik"].get(a, ())
            eski = al("eski")
            out.append({"pencere": p, "vade": q["vade"], "alan": a, "kis": k, "kosu": q["kosu"], "etkin_kosu": q["etkin_kosu"], "bagimsiz_kosu": q["bagimsiz_kosu"], "acik": acik, "klim": {"mse": 0}, "ham": al("ham"), "duzeltilmis": al("duzeltilmis"), "eski": eski,
                        "yeni": {"mse": q["mse"], "acc": q["acc"]} if acik else eski, "yeni_eksi_eski": q["fark"]["eski"] if acik else [0, 0, 0],
                        "ai_katkisi": q["fark"]["duzeltilmis"] if acik else d["katki"]["ogrenme"] if d else B["eski", p, a, k[0]]["fark"]["duzeltilmis"],
                        "aday": {"mse": q["mse"], "yeni_eksi_eski": q["fark"]["eski"]}})
    return out


def girdi_tablosu(PU: dict, CD: dict, DE: dict, C: s7.Canli, donem: list[str]) -> tuple[list[dict], str]:
    """Haritayı değiştiren girdiler: 500 hPa haritasındaki değişim (m, alan ağırlıklı ortalama) ve geçmiş kazanç; değiştirmeyenler tek cümlede."""
    kz = {k: next((v for d, v in x["kazanc"].items() if d == "2014–2020"), None) or x["kazanc"].get("2007–2020") or {} for k, x in DE["girdi_kazanci"].items()}
    out, bos = [], []
    for g in CD["girdi"]:
        h = {p: x["z500"]["harita"] for p, x in g["harita_degisimi"].items() if p in donem and x and x.get("z500")}
        if g["kimlik"] in ("gefs0", "gefs1", "gefs2", "gefs3", "nao"):
            continue
        if not any(h.values()):
            if not g["kullaniliyor"] and g["kimlik"] not in ("vorteks", "sst", "z500", "yakin", "t850", "msl"):
                bos.append(g["ad"])
            continue
        out.append({"ad": g["ad"], "kullaniliyor": True, "harita_degisimi": h, "kazanc": {p: v["z500"] for p, v in kz.get(g["kimlik"], {}).items() if p in donem and "z500" in v} if g["kimlik"] in ("kayma", "sonum") else None, "not": g.get("not") or ""})
    P = PU["parca"]["kilitli"]["11"]["z500"]
    ic = {p: C.tahmin(p, "z500") for p in donem if C.L.acik("z500", p)}
    rms = lambda f: {p: round(float(dj.rms(f(x["ic"]), "harita")), 2) for p, x in ic.items()}
    if ic:
        out += [{"ad": "Geliştirilen tahmin: köprünün bütünü", "kullaniliyor": True, "harita_degisimi": rms(lambda q: q["dolasim"] + q["vorteks"] + q["deniz"]), "kazanc": {p: P["köprünün eklediği"][p] for p in ic}, "not": "8–14. günden hedef haftaya taşınan bilgi; kazanç, geliştirilen tahminin köprüsüz hâline göre, 11 üyeyle"}]
        out += [{"ad": f"Köprüde {ad}", "kullaniliyor": True, "harita_degisimi": rms(lambda q, k=k: q[k]), "kazanc": None, "not": "tek başına sınanmadı"} for k, ad in (("dolasim", "8–14. günün dolaşımı"), ("vorteks", "50 hPa polar vorteksi"), ("deniz", "deniz yüzeyi sıcaklığı"))]
        out += [{"ad": "Geliştirilen tahmin: NAO", "kullaniliyor": True, "harita_degisimi": rms(lambda q: q["nao"]), "kazanc": {p: P["NAO'nun eklediği"][p] for p in ic}, "not": "son günlerin NAO durumu; kazanç, geliştirilen tahminin NAO'suz hâline göre, 11 üyeyle"}]
    # koşullu katkılar
    e = PU["endeks"]
    not_ = ("Değişim: girdi çıkarılınca 500 hPa haritasının ortalama kaç metre değiştiği. Kazanç: 2014–2020 kışlarında hatayı kaç puan azalttığı, %90 aralıkla. " + f"Haritayı hiç değiştirmeyenler: {', '.join(bos)}. "
            + f"Endekslerin düzene bağlı katkısı {e['sinama']} sınamada arandı; {'iki ayrı kayıtta birden tekrarlanan çıkmadı' if not e['tekrarlanan_kosullu'] else 'iki ayrı kayıtta birden tekrarlanan yalnız ' + str(e['tekrarlanan_kosullu']) + ' tane, bu kadarı rastlantıyla da çıkar'}. Hiçbiri kullanılmadı.")
    return out, not_


def sinirlar(L: list[str], orta: tuple[int, int], uzun: str) -> list[str]:
    """`ufuk7j.json`daki sınırlar; üye bağımlılığı cümlesi bugünün koşularıyla yazılır (orta: 16–28. günü gören koşu ve üye sayısı). "50 ile 65" 93 üye için ölçüldü, başka sayıda yazılmaz. Payların sınaması `oynaklik_notu`ndadır."""
    k_, n = orta
    kac = {2: "iki", 3: "üç", 4: "dört"}.get(k_, str(k_))
    t = (f"16–28. günleri gören {n} üye {kac} ayrı günün koşusudur, {n} bağımsız üye değildir" + (": o günlerde ortalamanın hatası yaklaşık 50 ile 65 bağımsız üyeninki kadardır." if n == 93 else ".")) if k_ > 1 else f"16–28. günleri {n} üye görüyor; aynı koşunun üyeleri de birbirine benzer." if n else "16–28. günleri baştan sona gören koşu yok."
    k = [i for i, x in enumerate(L) if x.startswith("Üç ayrı günün koşusundan gelen 93 üye")]
    return [x if i not in k else f"{t} 29–35. güne {uzun}. Payların sınaması için dönem raporunun notuna bakın." for i, x in enumerate(L)]


# --- bir gün ----------------------------------------------------------------------------------------------

def _kopya(x: dict, *k) -> dict:
    return {a: x[a] for a in k if a in x}


def _degisim(m: dict) -> dict:
    """Merkezin önceki döneme göre değişimi, iki yanı da üyelerin ham bileşiğinden. Gösterilen merkez ayarlı haritadan okunduysa "onceki" aynı kaydırmayla yazılır: haritadaki sayıdan çıkarılınca gerçek değişim kalır."""
    e, h = m.get("onceki"), m.get("harita") or m
    if not e:
        return {"onceki": None}
    return {"onceki": {"la": round(e["la"] + h["la"] - m["la"], 2), "lo": round(e["lo"] + h["lo"] - m["lo"], 2), "hpa": round(h["hpa"] - m["degisim_hpa"], 1)}} | _kopya(m, "degisim_hpa", "kayma_km", "kayma_yon")


def _senaryo(x: dict, ana: bool | None = None, rejim: list[dict] | None = None) -> dict:
    """`senaryo7j` kaydından arayüzün gösterdikleri; merkez, eksen ve rezerv kendi alanlarında olduğu için cümleleri yinelenmez. `rejim` verilirse (bütün üyeler) blokajın olağana göre yeri raporun ilk sorusundaki ortak sınamaya uydurulur."""
    sat = []
    for q in x["satir"]:
        m = q["metin"]
        if q["baslik"] in ("Basınç merkezleri", "Sırt ve oluk", "Soğuk hava rezervi"):
            continue
        if q["baslik"] == "Soğuğun güzergâhları":                         # paylar grafiktedir; geliş yönü yalnız yeterli giriş varsa
            i = m.find("Türkiye'ye inen")
            if i < 0 or (x["gelis"].get("giris") or 0) < 8:
                continue
            q = {"baslik": "Soğuğun geldiği yön", "metin": m[i:]}
        if q["baslik"] == "Blokajın sürekliliği":
            for t in (t for t in rejim or [] if not t["ayrik"]):
                q = q | {"metin": re.sub(rf"({t['ad']}[^;.]*), olağandan (?:sık|seyrek)", rf"\1, {len(rejim)} düzen birlikte sınanınca olağandan ayırt edilemiyor", q["metin"])}
        sat.append({"baslik": q["baslik"], "metin": yuz_isareti(q["metin"])})
    M = [{"tur": m["tur"], "ad": m["ad"], "la": m["harita"]["la"] if m.get("harita") else m["la"], "lo": m["harita"]["lo"] if m.get("harita") else m["lo"], "hpa": m["harita"]["hpa"] if m.get("harita") else m["hpa"], "pay": m["pay"], "harita": bool(m.get("harita"))} | _degisim(m) for m in x["merkez"] if not m["yuksek_yer"] and m["pay"] >= 50]
    E = [{"tur": e["tur"], "iz": e["iz"], "onceki": e.get("onceki") or [], "guc": e["guc"]} for e in x["eksen"] if len(e["iz"]) > 1]
    R = next(yuz_isareti(q["metin"]) for q in x["satir"] if q["baslik"] == "Soğuk hava rezervi")
    o = _kopya(x, "kimlik", "urun", "ad", "pay") | ({"ana": ana} if ana is not None else {}) | {"uye_sayisi": x["uye_sayisi"], "merkez": M, "eksen": E, "rezerv": _kopya(x["rezerv"], "la", "lo", "ad", "sapma", "pay") | {"metin": R}, "satir": sat}
    return o | {"guzergah": {k: {"pay": v["pay"], "normal": v["normal"]} | ({"ortalama": v["ortalama"]} if k == "turkiye" and v.get("ortalama") is not None else {}) for k, v in x["guzergah"].items()}}


def yuz_isareti(t: str) -> str:
    """"yüzde 25" → "%25"; "(modelin olağanı 30)" → "%30"; raporun öbür yerleriyle aynı yazım."""
    return re.sub(r"(modelin olağanı) (\d+)\)", r"\1 %\2)", re.sub(r"yüzde (\d+)", r"%\1", t))


def _ayrisma(ad: str, A: dict, tarih) -> dict:
    q = A[A["tanim"]]
    if q.get("neden") or not q.get("d"):
        return {"neden": q.get("neden") or q["metin"], "tanim": A["tanim"]}
    K = [f"{y.gun(tarih(int(d)))}: en güçlü fark {y.yerde(L[0]['ad'])}, {sj.ALAN_AD[L[0]['alan']]} {y.sayi(L[0]['fark'], 0 if L[0]['alan'] == 'z500' else 1, True)} {sj.BIRIM[L[0]['alan']]}." for d, L in q["iz"].items() if L]
    o = {"d": q["d"], "tarih": q["tarih"], "urun": f"yj-{ad}-ayr", "tanim": A["tanim"], "metin": q["metin"], "kanit": K + [x for x in (q.get("not"), A.get("duyarli")) if x]}
    o |= {k: q[k] for k in ("bolge", "la", "lo", "alan") if q.get(k) is not None}
    if A["tanim"] == "esik":
        o |= {"ulasan": q["ulasan"], "ulasmayan": q["ulasmayan"]}
    return o


class Rapor:
    def __init__(self, gun: str, klasor):
        self.gun, self.k, self.D = gun, Path(klasor) / gun, np.datetime64(gun, "D")
        self.yz = json.loads((self.k / "yz.json").read_text(encoding="utf-8"))
        self.bant = {b["kimlik"]: b for b in self.yz["bant"] if b["kimlik"] != "g1"}
        self.U, self.C = au.Uretim(gun, klasor), s7.Canli(gun)
        self.S, self.B = json.loads(sj.canli_dosya(gun).read_text(encoding="utf-8")), oku(f"benzer_{gun}.json")
        SE = [x for d in self.S["donem"].values() for x in d["senaryo"]]
        self.ad = {x["urun"]: q for x in SE if (q := y.gorunen_ad(x["ad"], x["guzergah"]["turkiye"])) != x["ad"]}      # {ürün: ekrandaki ad}, adı değişenler
        for x in [*SE, *(x for b in self.bant.values() for x in b.get("senaryo") or [])]:
            x["ad"] = self.ad.get(x["urun"], x["ad"])
        self.PU, self.DE = (json.loads((dj.KOK / f"havadrm/analysis/{a}.json").read_text(encoding="utf-8")) for a in ("ufuk7j", "denetim7j"))
        self.ref, self.H, self.oyn = sj.Ref(self.D), Havuz(gun), sj.Oynaklik(self.D)
        self.gidis = gidis(self.H, self.oyn)
        if gn.oku(gun):
            self.E = self.CE = onceki_oku(gun)
        else:
            e = ONCEKI.get(gun)
            self.E, self.CE = (Havuz(e), s7.Canli(e)) if e else (None, None)

    def tarih(self, d: int) -> str:
        return str(self.D + int(d) * G1)

    def agirlik(self, ad: str) -> np.ndarray:
        w = self.U.tahmin("B2" if ad == "g2" else ad)["w"]
        return w / w.sum()

    def istanbul(self, ad: str) -> tuple[dict, dict]:
        """İstanbul'un normalden farkı, eski ve yeni motor: haritadaki değer ve ağırlıklı üye aralığı."""
        kes = lambda q: {f"{a}n": _kopya(q[f"{a}n"], "deger", "p10", "p90") for a in ALAN}
        e = kes(self.U.istanbul("B2" if ad == "g2" else ad))
        if ad == "g2":
            return e, dict(e)
        V, W = {}, {}
        for a in ALAN:
            X, w = self.C.uyeler(ad, a, "yeni")
            V[a], W[a] = sj.f.nokta(X, *sj.f.IST), w
        n = kes(au.ist_dagilim(V, W))
        return e, {k: n[k] if self.C.L.acik(k[:-1], ad) else e[k] for k in e}

    def onceki(self, ad: str) -> dict:
        """Aynı takvim günleri önceki analizde; yoksa kendi en yeni ve en eski GEFS koşusunda."""
        a, b = self.S["donem"][ad]["vade"]
        w = self.agirlik(ad)
        Ky = self.H.kosular(a, b)
        g = {k: float(w[(self.H.kosu == k) & (self.H.kaynak == "gefs")].max()) for k in Ky}
        kisa = lambda k: y.gun(k[:10])
        if self.E is None:
            if len(Ky) < 2:
                return {"neden": f"Bu dönemi yalnız {len(Ky)} GEFS koşusu kapsıyor; karşılaştırılacak eski koşu yok."}
            o = karsilastir(self.H, self.H.agirlik({Ky[0]: 1.0}), (a, b), self.H, self.H.agirlik({Ky[-1]: 1.0}), (a, b), self.oyn)
            return o | {"tur": "kosu", "yeni_ad": kisa(Ky[0]), "eski_ad": kisa(Ky[-1])}
        f = int((self.D - self.E.D) / G1)
        Ke = self.E.kosular(a + f, b + f) if b + f <= 35 else []
        if not Ke:
            return {"neden": f"{y.gun(self.E.gun)} analizi en çok 35. güne, {y.gun(str(self.E.D + 35 * G1), 'e')} uzanıyordu; {y.aralik(self.tarih(a), self.tarih(b))} döneminin tamamını kapsamadığı için karşılaştırma yapılamadı."}
        v = list(g.values())
        o = karsilastir(self.H, self.H.agirlik(g), (a, b), self.E, self.E.agirlik({k: v[min(i, len(v) - 1)] for i, k in enumerate(Ke)}), (a + f, b + f), self.oyn)
        ort = sorted(set(Ky) & set(Ke))
        o |= {"tur": "gun", "yeni_ad": y.gun(self.gun), "eski_ad": y.gun(self.E.gun), "not": f"İki analizde de yalnız GEFS üyeleri sayıldı ({o['n'][0]} ve {o['n'][1]} üye)." + (f" {y.ve([kisa(k) for k in ort])} koşusu ikisinde de var; fark bu yüzden olduğundan küçük görünür." if ort else "")}
        q = next((k for k, x in u.PENCERE.items() if x == (a + f, b + f) and k[0] == "s"), None)
        if ad[0] == "s" and q and (not isinstance(self.E, Onceki) or q in self.E._x["harita"]):
            o["harita"] = {}
            for al in ALAN:
                E, N = self.CE.tahmin(q, al), self.C.tahmin(ad, al)
                m = "yeni" if E["acik"] and N["acik"] else "eski"          # yeni motor iki dönemden birinde kapalıysa iki günün eski motoru karşılaştırılır
                X, Y = E[m], N[m]
                o["harita"][al] = {"motor": m, "rms": round(float(dj.rms(Y - X, "harita")), 2), "istanbul": [round(float(sj.f.nokta(t[None], *sj.f.IST)[0]), 2) for t in (X, Y)]}
        return o

    def motor(self, ad: str) -> dict:
        """Eski–yeni farkı ve kaynağı. Parçalar: yeniden ağırlıklama (x1 + x2 − eski motorun GEFS parçası), köprünün üç parçası, NAO farkı; toplamları yeni eksi eskidir."""
        a, b = self.S["donem"][ad]["vade"]
        if ad not in s7.y.YENI or not any(q["pencere"] == ad for q in self.PU["karar"]):      # sınanmamış pencerede yeni motor kapalıdır
            return {"vade": [a, b], "sinandi": False, "acik": []}
        o = {"vade": [a, b], "sinandi": True, "acik": [al for al in ALAN if self.C.L.acik(al, ad)], "deniz": yuv(self.C.L.deniz_ucu(self.C.L.bugun(self.C.S))),
             "deniz_kalan": next((q["kalan"] for q in self.C.sinir if q["blok"] == "n_sst" and q["girdi"] == "bugün"), None), "uye": self.H.uyeler(a, b), "alan": {}}
        ist = lambda X: float(sj.f.nokta(np.asarray(X, "f8")[None], *sj.f.IST)[0])
        for al in ALAN:
            t = self.C.tahmin(ad, al)
            i, p = t["ic"], t["parca"]
            P = {"GEFS haritasının yeniden ağırlıklanması": i["x1"] + i["x2"] - (p["ham"] + p["kayma"] + p["sonum"]), "8–14. günün dolaşımı": i["dolasim"], "polar vorteks": i["vorteks"], "deniz sıcaklığı": i["deniz"], "NAO": i["nao"] - p["endeks"]}
            k = next(q for q in self.PU["karar"] if q["alan"] == al and q["pencere"] == ad)
            pu = next(q for q in self.PU["puan"]["kilitli"] if q["alan"] == al and q["pencere"] == ad and q["bolge"] == "harita")
            f_ = np.asarray(t["yeni"], "f8") - t["eski"]
            o["alan"][al] = {"rms": round(float(dj.rms(f_, "harita")), 3), "avrupa": round(float(dj.rms(f_, "avrupa")), 3), "istanbul": [round(ist(t["eski"]), 2), round(ist(t["yeni"]), 2)], "aday": round(ist(t["aday"]), 2), "aday_rms": round(float(dj.rms(np.asarray(t["aday"], "f8") - t["eski"], "harita")), 3),
                             "parca": {q: round(ist(x), 3) for q, x in P.items()}, "karar": _kopya(k, "acik", "neden", "gelistirme", "kilitli", "kilitli_93", "kilitli_avrupa", "gercek_zamanli", "celiski"), "klim": pu["fark"]["klim"]}
        return o

    def erken(self) -> list[dict]:
        G = [g for g in self.gidis if not g["tur"].endswith("_sirt") or g["tur"] == "atl_sirt"]
        konum = {}
        for g in G:
            q = g.get("olusum") or g.get("cozulme")
            if q and q["d"] <= 3:
                i, d = self.H.tur.index(g["tur"]), min(3, max(q["d"], 2))
                m = (self.H.kaynak == "gefs") & self.H.var[:, d - 1, i].astype(bool) & np.isfinite(self.H.la[:, d - 1, i])
                if m.sum() >= 20:
                    konum[g["tur"]] = tuple(round(float(np.median(x[m, d - 1, i])) / 2.5) * 2.5 for x in (self.H.la, self.H.lo))
        return y.izle_satir(G, self.H.J["simdi"], konum, self.S["gelisme"], self.tarih)

    def donem(self, ad: str, izle: list[dict]) -> dict:
        d, b = self.S["donem"][ad], self.bant[ad]
        a, son = d["vade"]
        e, n = self.istanbul(ad)
        R, uye = rejimler(self.H, self.ref, self.agirlik(ad), a, son, self.oyn)
        a0, b0 = sj.onceki(a, son)
        dag = {x["kimlik"]: x.get("istanbul_dagilim") for x in b.get("senaryo") or []}
        o, M = self.onceki(ad), self.motor(ad)
        olc = {x["kimlik"]: x.get("ad_olculeri") for x in b.get("senaryo") or []}
        sen = [x | {"istanbul": dag[x["kimlik"]], "olcu": olc[x["kimlik"]]} for x in d["senaryo"]]
        kom = next((k for k, q in self.S["donem"].items() if tuple(q["vade"]) == (a0, b0)), None)
        if kom:                                                           # önceki dönemin kendi raporu varsa pay oradakiyle aynı ağırlıklarla yazılır
            p0, _ = rejim_pay(self.H.var, self.H.alan, self.agirlik(kom), a0, b0)
            R = [x | {"once": float(p0[self.H.tur.index(x["tur"])])} for x in R]
        gunlu = lambda x: x | ({"gunler": [self.tarih(q) for q in x["gun"]]} if x.get("gun") else {})
        ger, kac = gunlu(d["gerekli"]), d["kacis"] | {k: gunlu(d["kacis"][k]) for k in ("bati", "dogu")}
        G = {"kimlik": ad, "ilk": d["ilk"], "son": d["son"], "fizik": d["havuz"], "rejim": R, "uye": uye, "onceki_ad": y.aralik(self.tarih(a0), self.tarih(b0)), "istanbul": n, "senaryo": sen, "obek": b.get("obek"), "gerekli": ger, "kacis": kac,
             "duyarlilik": d["duyarlilik"], "ayrisma": d["ayrisma"][d["ayrisma"]["tanim"]], "erken": [x["kisa"] for x in izle if x.get("cogunluk")] if ad == next(iter(self.bant)) else [],      # izlenecekler bütün dönemler için ortaktır; yalnız ilk raporda yazılır
              "onceki": o}
        return {"ad": y.aralik(d["ilk"], d["son"]), "ilk": d["ilk"], "son": d["son"], "vade": [a, son], "saat": self.U.saat(ad) if ad != "g2" else b["saat"][0], "eski": {"istanbul": e}, "yeni": {"istanbul": n, "acik": bool(M["acik"])}, "urun_eski": "yz", "urun_yeni": "yj",
                "motor": M, "motor_metin": y.motor_metni(M), "rapor": y.sorular(G), "rejim": [x | {k: round(x[k], 1 if k != "z" else 2) for k in ("pay", "normal", "once", "z")} for x in R], "senaryo": [_senaryo(x, i == 0) for i, x in enumerate(d["senaryo"])], "butun": _senaryo(d["havuz"], rejim=R), "ayrisma": _ayrisma(ad, d["ayrisma"], self.tarih), "karsilastirma": o}

    def agirlik_kaydi(self, ad: str, v: dict) -> dict:
        """Eski motorun ekrandaki payları (denetim) ve yeni motorda 500 hPa haritasının kaynak payları (parçaların harita genliği, toplamı 1)."""
        o = {k: x for k, x in ((g["kimlik"].split(":")[-1], round(g["agirlik"], 4)) for g in v["gosterilen"])} | {"adim": v["adim"]}
        if set(o) == {"gefs", "nao", "adim"}:                             # denetimdeki NAO payı yalnız 850 hPa'nındır; burada GEFS gibi üç alanın ortalaması yazılır
            o["nao"] = round(1 - o["gefs"], 4)
        if self.C.L.acik("z500", ad):
            i = self.C.tahmin(ad, "z500")["ic"]
            q = {"GEFS haritası": i["x1"] + i["x2"], "8–14. günün dolaşımı": i["dolasim"], "polar vorteks": i["vorteks"], "deniz sıcaklığı": i["deniz"], "NAO": i["nao"]}
            g = {k: dj.rms(np.asarray(x, "f8"), "harita") for k, x in q.items()}
            o["yeni"] = {k: round(x / sum(g.values()), 3) for k, x in g.items()}
            o["yeni_metin"] = f"Geliştirilen tahminde 500 hPa haritasının kaynakları, genliğe göre: {', '.join(f'{k} {y.yuzde(100 * x)}' for k, x in o['yeni'].items())}. 8–14. günün dolaşımı da GEFS ile ECMWF'nin ikinci hafta tahminidir."
        return o

    def hata(self) -> tuple[list[dict], str]:
        """GEFS'in, bugün süren ya da son iki günde biten düzenlerle başlayan geçmiş koşulardaki en güçlü yanılgı işaretleri."""
        L = [x["tur"] for x in self.H.J["simdi"] if x["var"] or x.get("once") and np.datetime64(x["once"]["son"]) >= self.D - 2 * G1]
        L = [t for t in L if not t.endswith("_sirt") or t == "atl_sirt"]
        if not L:
            return [], "Son günün ölçümü gelmediği için süren düzenler bilinmiyor; geçmiş yanılgı eşleştirilmedi." if bilinmeyen(self.H.J) else "Bugün süren ya da yeni biten bir düzen olmadığı için eşleşen geçmiş yanılgı yok."
        H = rj.hata_sec(L, ["g2", "h3", "s17", "h4", "s24", "h5"], n=5)
        kes = " Binlerce hücre birlikte sınandığı için kanıt sayılmaz."
        var = any(x["anlamli"] for x in H)
        return [x | {"cumle": x["cumle"].replace(kes, "")} for x in H], f"Bugün süren ya da son iki günde biten düzenlerle ({y.ve([y.rejim_adi(t, r.AD[t]) for t in L])}) başlayan geçmiş koşulardaki en güçlü işaretler. " + ("Denetimi geçmeyen satırlar kanıt sayılmaz." if var else "Bölge, dönem ve alan olarak binlerce hücre birlikte sınandı; hiçbiri yanlış bulgu denetimini geçmedi, düzeltme olarak kullanılmadı.")

    def degisim(self, D: dict) -> dict:
        if self.E is None:
            return {"onceki": None, "satir": [("Karşılaştırılacak önceki kayıt yok." if gn.oku(self.gun) else "Bu günden önceki bir analiz kaydı yok.") + " Dönem raporlarındaki karşılaştırma, bu analize giren en yeni ve en eski GEFS koşusu arasındadır."]}
        L, e = [], {x["tur"]: x for x in self.E.J["simdi"]}
        X = [x for x in self.H.J["simdi"] if (not x["tur"].endswith("_sirt") or x["tur"] == "atl_sirt") and None not in (x["var"], e[x["tur"]]["var"]) and x["var"] != e[x["tur"]]["var"]]
        if bilinmeyen(self.H.J):
            L.append(OLCUM_YOK)
        elif any(v["var"] is None for v in e.values()):
            L.append("Önceki sabahın son gün ölçümü eksikti; ölçülemeyen düzenler karşılaştırılmadı.")
        ad_ = lambda x: y.rejim_adi(x["tur"], x["ad"])
        bit = [ad_(x) + (f" ({y.gun(x['once']['son'], 'de')} bitti)" if x.get("once") else "") for x in X if not x["var"]]
        if bit:
            G = {g["tur"]: g for g in getattr(self, "gidis", [])}
            yine = [f"{ad_(x)} ({y.gun(o['tarih'])} gününden başlayarak)" for x in X if not x["var"] and (o := G.get(x["tur"], {}).get("olusum"))]
            L.append(f"Önceki sabah sürüyordu, son günün ölçümünde yok: {y.ve(bit)}. Bu, tahmini değil bugünkü gözlemi anlatır" + (f"; üyeler ileride yeniden olağandan sık gösteriyor: {y.ve(yine)}." if yine else "."))
        geri = [x for x in X if x["var"] and x.get("baslangic") and x["baslangic"] < self.E.gun]      # kısa kesinti köprülendi: düzen önceki analizden önce başlamıştı
        yeni = [x for x in X if x["var"] and x not in geri]
        L += [f"Yeni kurulan düzenler: {y.ve([ad_(x) for x in yeni])}."] if yeni else []
        L += [f"Önceki analizde kesilmişken yeniden beliren düzenler: {y.ve([ad_(x) for x in geri])}."] if geri else []
        for ad, d in D.items():
            o = d["karsilastirma"]
            if o.get("harita"):
                t, z = o["guzergah"]["turkiye"], o["harita"]
                L.append(f"{d['ad']}: Türkiye'ye soğuk ulaşan üye payı {y.yuzde(t['eski'])} → {y.yuzde(t['yeni'])}{' (olağan oynaklığı aşıyor)' if abs(t['z']) >= 1.96 else ' (olağan oynaklık içinde)'}; İstanbul'da 850 hPa normalden fark {y.sayi(z['t850']['istanbul'][0], 1, True)} → {y.sayi(z['t850']['istanbul'][1], 1, True)} °C, 500 hPa {y.sayi(z['z500']['istanbul'][0], 0, True)} → {y.sayi(z['z500']['istanbul'][1], 0, True)} m.")
        return {"onceki": self.E.gun, "satir": L}

    def uzun(self) -> str:
        n = len(self.H.kosular(29, 35))
        return f"yalnız {('', 'bir', 'iki', 'üç', 'dört')[n]} koşu, {self.H.uyeler(29, 35)} üye yetişir" if n else "hiçbir koşu yetişmez"

    def oynaklik_notu(self, D: dict) -> str:
        """Payların olağandan ayrılmasının neye göre sınandığı; sayılar bu günün dönemlerinden."""
        S = {ad: d["havuz"]["guzergah"]["turkiye"]["etkin"] for ad, d in self.S["donem"].items() if ad in D}
        yk, uz = ([v for ad, v in S.items() if (D[ad]["vade"][0] >= 16) == q] for q in (False, True))
        ilk, son = (q(D[ad]["vade"][i] for ad in S if D[ad]["vade"][0] < 16) if yk else 0 for i, q in ((0, min), (1, max)))
        t = f"Bir payın olağandan ya da önceki analizden ayrılıp ayrılmadığına bakılırken üyeler bağımsız sayılmadı: aynı koşunun üyeleri de art arda günlerin koşuları da birbirine benzer. 16. gün ve sonrasında Türkiye'ye soğuk ulaşan üye payı, sıradan günlerde {min(uz)}–{max(uz)} bağımsız üyeninki kadar oynar"
        return t + (f"; daha yakın dönemlerde ({ilk}–{son}. gün) {min(yk)}{f'–{max(yk)}' if max(yk) > min(yk) else ''}." if yk else ".") + f" 29–35. günlere {self.uzun()}."

    def json(self) -> dict:
        CD = dj.canli_oku(self.gun)
        izle = self.erken()
        D = {ad: self.donem(ad, izle) for ad in self.bant}
        gir, girn = girdi_tablosu(self.PU, CD, self.DE, self.C, list(D))
        hata, hatan = self.hata()
        ag = {p: self.agirlik_kaydi(p, v) for p, v in CD["agirlik"].items() if p in D}
        J = self.H.J
        sirtsiz = lambda L: [x for x in L if not x["tur"].endswith("_sirt") or x["tur"] == "atl_sirt" or x.get("var")]
        kadar = f"Ölçümler {y.gun(str(self.D - G1), 'e')} kadar."
        return {"sema": 1, "gun": self.gun, "uretim": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kesim": self.yz["girdi"].get("kesim") if isinstance(self.yz.get("girdi"), dict) else None,
                "motor": {"hukum": self.PU["hukum"], "sinir": sinirlar(self.PU["sinir"], (len(self.H.kosular(16, 28)), self.H.uyeler(16, 28)), self.uzun()), "acik": self.PU["acik"], "agirlik": {"formul": " ".join(f"{self.DE['formul'][k].rstrip('.')}." for k in ("pay", "etkin_uye", "sonum", "anlam"))} | ag, "kiyas": [q for q in kiyas_tablosu(self.PU, self.DE) if q["pencere"] in D],
                          "ayrisma": [_kopya(x, "pencere", "vade", "alan", "birim", "yer") | {"satir": [_kopya(t, "ad", "deger") for t in x["satir"]], "toplam": x["toplam"]} for ad in D if ad != "g2" for al in ALAN for x in self.C.ayrisma(ad, al, "yeni") if x["yer"] == "İstanbul"], "girdi": gir, "girdi_not": girn},
                "rejim": {"simdi": sirtsiz([x for x in J["simdi"] if x["var"] is not None]), "simdi_not": OLCUM_YOK if bilinmeyen(J) else kadar, "gidis": [x | {"cumle": y.buyuk(x["cumle"].removeprefix(f"{x['ad']}: "))} for x in sirtsiz(self.gidis)], "gidis_not": "8. günden sonra farkın olağan oynaklığı aşıp aşmadığına bakılırken art arda günlerin koşuları bağımsız sayılmadı. Kesikli çizgi geçmiş kışların payıdır. Dönem raporundaki olağan pay ise modelin kendi geçmiş koşularınındır; ikisi birkaç puan farklı olabilir.", "omur": J.get("omur"), "hata": hata, "hata_not": hatan},
                "donem": D, "rapor_not": RAPOR_NOT + [self.oynaklik_notu(D)], "izle": izle, "izle_metin": self.S["izle"]["metin"], "degisim": self.degisim(D), "benzer": {"yontem": f"{self.B['yontem']} {self.B['not']}", "liste": self.B["liste"], "donem": self.B["donem"], "beceri": self.B["beceri"]}}


# --- haritalar --------------------------------------------------------------------------------------------

def haritalar(R: Rapor) -> tuple[dict, dict]:
    K = hp.katalog_oku(R.k)
    U, A = {"yj": {"ad": "Yapay zekâ, geliştirilen tahmin", "tur": "yz", "uye": R.U.H.n}}, {}
    for al in ALAN:
        saat, X0 = hp.oku(R.k, f"yz/{al}n", "k", K)
        Y0 = hp.oku(R.k, f"yz/{al}", "k", K)[1]
        X, Y = np.array(X0), np.array(Y0)
        for ad in [p for p in s7.y.YENI if R.C.L.acik(al, p) and p in au.KIMLIK]:
            i, x = saat.index(R.U.saat(ad)), R.C.tahmin(ad, al)["yeni"]
            X[i], Y[i] = s.bire(x), s.bire(x + R.U.H.pen(R.U.H.goster[al], ad))
        olc = K["alan"][f"yz/{al}n"]["olcek"], K["alan"][f"yz/{al}"]["olcek"]
        A[f"yj/{al}n"] = hp.yaz(R.k, "yj", f"{al}n", {"k": (saat, X)}, "hesap: geliştirilen tahmin (açık olduğu dönemlerde), öbür dönemlerde temel tahminin aynısı; 1991–2020'ye göre sapma", olc[0])
        A[f"yj/{al}"] = hp.yaz(R.k, "yj", al, {"k": (saat, Y)}, "hesap: normal (1991–2020) + geliştirilen tahminin sapması", olc[1])
        sb, B = hp.oku(R.k, f"yz/{al}b", "k", K)
        A[f"yj/{al}b"] = hp.yaz(R.k, "yj", f"{al}b", {"k": (sb, B)}, "geçmiş sınama: temel tahminin maskesi; geliştirilen tahminin nokta nokta sınaması yok", K["alan"][f"yz/{al}b"]["olcek"])
    with np.load(sj.canli_dosya(R.gun, "npz")) as z:
        for ad, d in R.S["donem"].items():
            q = d["ayrisma"][d["ayrisma"]["tanim"]]
            if q.get("neden") or not q.get("d"):
                continue
            uy, g = f"yj-{ad}-ayr", list(range(q["d"], d["vade"][1] + 1))
            F = z[f"{ad}_{d['ayrisma']['tanim']}_fark"][q["d"] - 1:d["vade"][1]]
            U[uy] = {"ad": f"{y.aralik(d['ilk'], d['son'])}: soğuk ulaşan eksi ulaşmayan üyeler" if d["ayrisma"]["tanim"] == "esik" else f"{y.aralik(d['ilk'], d['son'])}: en soğuk çeyrek eksi öbür üyeler", "tur": "yz"}
            dolu = [i for i, X in enumerate(F) if np.isfinite(X).any()]          # son günü olmayan koşularda pencerenin son karesi boştur
            F, g = F[dolu], [g[i] for i in dolu]
            for i, al in enumerate(ALAN):
                A[f"{uy}/{al}n"] = hp.yaz(R.k, uy, f"{al}n", {"b": ([24 * k for k in g], F[:, i][..., s.IZ_LO])}, "hesap: üye gruplarının koşu içi farkı, kayması düzeltilmiş ayarsız üyeler; tahmin değildir", {"z500": 1, "t850": .05, "msl": .1}[al])
    return U, A


def temizle(x):
    if isinstance(x, dict):
        return {str(k): temizle(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [temizle(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return (round(x, 4) + 0.0 if np.isfinite(x) else None) if isinstance(x, float) else x


def kaydet(R: Rapor, U: dict, A: dict, J: dict) -> None:
    """Yalnız `yj*` kayıtları yenilenir; önceki çalışmadan kalan fazlası düşer. İçerik aynıysa eski yazılma zamanı korunur."""
    K = hp.katalog_oku(R.k)
    if R.ad:                                                              # haritaların başlığı da raporla aynı adı taşır
        U = U | {u: K["urun"][u] | {"ad": a} for u, a in R.ad.items() if u in K["urun"]}
        hp._atomik(R.k / "yz.json", json.dumps(R.yz, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    hp.ekle(R.k, U, A, sil=tuple(a for a in K["alan"] if bizim(a.split("/")[0]) and a not in A))
    fazla = [q for q in K["urun"] if bizim(q) and q not in U]
    if fazla:
        with hp.kilit(R.k):
            K = hp.katalog_oku(R.k)
            K["urun"] = {q: x for q, x in K["urun"].items() if q not in fazla}
            hp._atomik(R.k / "katalog.json", json.dumps(K, ensure_ascii=False, separators=(",", ":")))
    p = R.k / "yj.json"
    if p.exists():
        e = json.loads(p.read_text(encoding="utf-8"))
        if {k: v for k, v in e.items() if k != "uretim"} == {k: v for k, v in json.loads(json.dumps(J)).items() if k != "uretim"}:
            J = J | {"uretim": e["uretim"]}
    hp._atomik(p, json.dumps(J, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


def durum(R: Rapor) -> dict:
    """Yarına taşınan durum: bu analizin küçük özeti ve günlük rejim serisi."""
    with np.load(OZ / f"rejim_canli_{R.gun}.npz") as z:
        return {"y7j": y7j_yaz(R), "rejim": rj.seri_yaz(z["d_gun"].astype("M8[D]"), {k: z[f"d_{k}"] for k in ("var", "s", "z", "la", "lo")})}


def uret(gun: str, klasor) -> dict:
    R = Rapor(gun, klasor)
    J = temizle(R.json())
    U, A = haritalar(R)
    if gn.oku(gun):
        hp._atomik(OZ / f"durum_{gun}.json", json.dumps(durum(R), ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    kaydet(R, U, A, J)
    return J


if __name__ == "__main__":
    uret(sys.argv[1], sys.argv[2])
