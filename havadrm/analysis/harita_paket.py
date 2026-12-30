"""Harita paketleri (7I): ızgaralar, `uygulama/hm_cekirdek.js` çözücüsünün tersi olan kodlayıcı, onun Python karşılığı ve katalog.

Paket, tek alanın tek ızgaradaki bir ya da birkaç karesidir (JSON, SINIR bayttan küçük). Değerler ölçeğin tam katına yuvarlanır; başka işlem yapılmaz. Eksik değer (NaN) eksik kalır.
Katalog her zaman en son, kilit altında ve tek adımda yazılır; başka aracın eklediği ürün ve alanlar silinmez:

  A = {"s-1-yok/msl": yaz(klasor, "s-1-yok", "msl", {"k": (saatler, dizi[kare, enlem, boylam])}, kaynak="türetilmiş: üye ortalaması")}
  ekle(klasor, {"s-1-yok": {"ad": "...", "tur": "senaryo", "uye": 12}}, A)

İki biçim vardır. Biçim 1: günün harita klasöründeki ara paketler (tam ızgara, base64). Biçim 2 (`"b": 2`): telefona giden seyreltilmiş paketler (base85); `Kodlu` üretir, `havadrm.sabah35.paket` belgelere dizer. Çözücü (`HMC.ac`, `HMC.kare`, burada `coz`) ikisini de okur.
"""
from __future__ import annotations

import base64
import fcntl
import json
import os
import re
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

SEMA = 1
SINIR = 235_000                    # bayt: paket dosyasının üst sınırı
YOK = 32767
IZGARA = {"g": {"la": 85, "lo": -90, "d": .5, "nx": 331, "ny": 141}, "y": {"la": 50, "lo": 10, "d": .25, "nx": 161, "ny": 81}, "k": {"la": 85, "lo": -90, "d": 1, "nx": 166, "ny": 71},
          "c": {"la": 85.5, "lo": -90, "d": 1.5, "nx": 111, "ny": 48}, "b": {"la": 80, "lo": -90, "d": 2.5, "nx": 67, "ny": 25}}
# alan → ölçek; düzeyli alanlar ve topluluk yayılımı (sonda "s") `olcek` ile bulunur
OLCEK = {"msl": .1, "t2": .2, "u10": .5, "v10": .5, "tp": .1, "sf": .1, "kar": .5, "cape": 10, "cin": 5, "sifir": 20, "yas2": .2, "yas850": .2, "ivt": 5, "ivtu": 5, "ivtv": 5, "tcw": .2,
         "sst": .1, "dt": .2, "deniz": 1, "su": 10, "blok": 1, "t850n": .05, "z500n": .05}


def olcek(alan: str) -> float:
    """Sözleşmedeki ölçek: q = değer / ölçek, tam sayıya yuvarlanır."""
    if alan in OLCEK:
        return OLCEK[alan]
    if alan.endswith("s") and alan[:-1] in OLCEK:
        return OLCEK[alan[:-1]]
    m = re.fullmatch(r"(pv|ws|[tzuvrw])(\d+)(?:s|hpa)?", alan)
    if not m:
        raise KeyError(f"ölçeği bilinmeyen alan: {alan}")
    return {"t": .2, "z": 2 if int(m[2]) <= 300 else 1, "u": .5, "v": .5, "ws": .5, "r": 2, "w": .02, "pv": .05}[m[1]]


def dugum(iz: str) -> tuple[np.ndarray, np.ndarray]:
    """Izgaranın enlemleri (kuzeyden güneye) ve boylamları (batıdan doğuya)."""
    g = IZGARA[iz]
    return g["la"] - g["d"] * np.arange(g["ny"]), g["lo"] + g["d"] * np.arange(g["nx"])


# --- kodlama ---------------------------------------------------------------------------------------------

def tamsayi(a: np.ndarray, olcek: float, ekle: float = 0) -> np.ndarray:
    """Değer → tam sayı; eksik YOK olur. Sığmayan değer hatadır, kırpılmaz."""
    a = np.asarray(a, "float64")
    v = np.isfinite(a)
    q = np.where(v, np.rint((np.where(v, a, ekle) - ekle) / olcek), YOK).astype("int64")
    if v.any() and np.abs(q[v]).max() >= YOK:
        raise ValueError("değer 16 bite sığmıyor")
    return q


def kare_kodla(q: np.ndarray) -> bytes:
    """[enlem, boylam] tam sayılar → komşu farkı, zigzag, önce alçak sonra yüksek baytlar."""
    p = np.zeros_like(q)
    p[0, 1:], p[1:, 0] = q[0, :-1], q[:-1, 0]
    p[1:, 1:] = q[1:, :-1] + q[:-1, 1:] - q[:-1, :-1]
    d = (q - p + 32768) % 65536 - 32768
    z = ((d << 1) ^ (d >> 15)) & 0xFFFF
    return (z & 255).astype("uint8").tobytes() + (z >> 8).astype("uint8").tobytes()


def kare_coz(B: bytes, k: int, iz: dict, olcek: float, ekle: float = 0) -> np.ndarray:
    """`HMC.kare`in karşılığı: k. kare, eksikler NaN."""
    nx, ny = iz["nx"], iz["ny"]
    n = nx * ny
    b = np.frombuffer(B, "uint8", 2 * n, 2 * n * k).astype("int64")
    z = b[:n] | (b[n:] << 8)
    d = ((z >> 1) ^ -(z & 1)).reshape(ny, nx)
    # q[j,i] = d + sol + üst − solüst (mod 65536): iki yönde birikimli toplam
    q = (np.cumsum(np.cumsum(d, 1), 0) + 32768) % 65536 - 32768
    return np.where(q == YOK, np.nan, q * olcek + ekle)


def coz(paket: dict, olcek: float, ekle: float = 0) -> np.ndarray:
    """Paketin bütün kareleri: [kare, enlem, boylam]. Biçim 2'de düğümler `gorunen(ızgara, kat)` ızgarasındadır."""
    if paket.get("b", 1) == 2:
        return _coz2(zlib.decompress(base64.b85decode(paket["v"])), IZGARA[paket["iz"]], olcek, ekle)
    B = zlib.decompress(base64.b64decode(paket["v"]))
    g = IZGARA[paket["iz"]]
    if len(B) != 2 * g["nx"] * g["ny"] * len(paket["saat"]):
        raise ValueError("paket boyu kare sayısına uymuyor")
    return np.stack([kare_coz(B, k, g, olcek, ekle) for k in range(len(paket["saat"]))])


# --- biçim 2: seyreltilmiş paket --------------------------------------------------------------------------
# Akış: kareler (biçim 1'deki gibi) + istenirse eksik maskesi + 5 baytlık künye [bol, kat, çarpan, bayrak, 2]. Karelerin ve maskenin boyu çifttir; akışın tek sayıda bayt olması biçim 2 demektir.
#   bol: saklanan düğüm aralığı ızgaranınkinin kaç katı; kat: çözülen karenin aralığı ızgaranınkinin kaçta biri. Aradaki düğümler `HMC.sik` ile aynı üçüncü derece ara değerdir (Catmull–Rom).
#   Değer = tam sayı × çarpan × ölçek + ekle.
SIFIR, ZAMAN, MASKE, MASKE_KARE = 1, 2, 4, 8                              # bayrak: sıfırın altına inmez; ilkinden sonraki kareler öncekinden farktır; paketin tek maskesi var; her karenin kendi maskesi var


def gorunen(g: dict, kat: int) -> dict:
    """Çözülen karenin ızgarası."""
    return g | {"d": g["d"] / kat, "nx": (g["nx"] - 1) * kat + 1, "ny": (g["ny"] - 1) * kat + 1}


def _seyrek(g: dict, bol: int) -> tuple[int, int]:
    return -(-(g["ny"] - 1) // bol) + 1, -(-(g["nx"] - 1) // bol) + 1


@lru_cache(None)
def _sik(n: int, k: int, son: int) -> np.ndarray:
    """`HMC.sik`in tek yöndeki katsayıları: [ilk `son` sık düğüm, n düğüm]."""
    M = np.zeros((max(son, (n - 1) * k + 1), n))
    for i in range((n - 1) * k + 1):
        a = min(n - 2, i // k)
        t = i / k - a
        w = (-.5 * t + t * t - .5 * t ** 3, 1 - 2.5 * t * t + 1.5 * t ** 3, .5 * t + 2 * t * t - 1.5 * t ** 3, .5 * (t ** 3 - t * t))
        M[i, a] += w[1]
        M[i, a + 1] += w[2]
        for q, j, x, y in ((w[0], a - 1, a, a + 1), (w[3], a + 2, a + 1, a)):         # kenarda olmayan komşu: doğrusal uzantı
            if 0 <= j < n:
                M[i, j] += q
            else:
                M[i, x] += 2 * q
                M[i, y] -= q
    return M[:son]


@lru_cache(None)
def _izle(n0: int, bas0: float, d0: float, bas: float, d: float, nk: int, k: int, son: int) -> tuple[np.ndarray, np.ndarray]:
    """Saklanan değer → kaynak düğümünde telefonda görünecek değer (S), ve onun en küçük kareler tersi: ızgara seyreltilince kalan hata en az olur."""
    S, t = _sik(nk, k, son), (bas0 + d0 * np.arange(n0) - bas) / d
    if t.min() < -1e-6 or t.max() > son - 1 + 1e-6:
        raise ValueError("hedef ızgara kaynağı kapsamıyor")
    a = np.clip(np.floor(t + 1e-9).astype(int), 0, son - 2)
    P = (1 - (t - a))[:, None] * S[a] + (t - a)[:, None] * S[a + 1]
    return P, np.linalg.pinv(P)


def _doldur(a: np.ndarray) -> np.ndarray:
    """Eksik düğümlere komşu ortalamasıyla yayılan geçici değer: ara değer kıyıda taşmasın diye. Bu düğümler maskeyle yeniden eksik olur; kıyıdan uzakta tek değer yeter."""
    if not np.isfinite(a).any():
        return np.zeros_like(a)
    ort = np.nanmean(a)
    for _ in range(8):
        if not (y := np.isnan(a)).any():
            return a
        k = np.pad(a, 1, constant_values=np.nan)
        K = np.stack([k[1 + j:k.shape[0] - 1 + j, 1 + i:k.shape[1] - 1 + i] for j in (-1, 0, 1) for i in (-1, 0, 1)])
        n = np.isfinite(K).sum(0)
        a = np.where(y & (n > 0), np.nansum(K, 0) / np.maximum(n, 1), a)
    return np.where(np.isnan(a), ort, a)


def deflate(b: bytes) -> bytes:
    """Küçük olanı: süzülmüş ya da olağan strateji."""
    def yap(s):
        z = zlib.compressobj(9, zlib.DEFLATED, 15, 9, s)
        return z.compress(b) + z.flush()
    return min(yap(zlib.Z_FILTERED), yap(zlib.Z_DEFAULT_STRATEGY), key=len)


@dataclass
class Kodlu:
    """Bir alanın bir ızgarada biçim 2'ye hazır kareleri. `paket(i, j)` i..j karelerini tek başına çözülen bir paket yapar."""
    iz: str
    saat: list
    q: list                                                               # kare başına saklanan tam sayılar
    bol: int
    kat: int
    carpan: int
    bayrak: int
    maske: list | None                                                    # kare başına, görünen ızgarada: True = değer var

    def bayt(self, i: int, j: int) -> bytes:
        f, B = self.bayrak, []
        for k in range(i, j):
            B.append(kare_kodla(self.q[k] - self.q[k - 1] if f & ZAMAN and k > i else self.q[k]))
        if self.maske is not None:
            M = self.maske[i:j]
            tek = all(m is M[0] or np.array_equal(m, M[0]) for m in M)
            f |= MASKE if tek else MASKE_KARE
            m = b"".join(np.packbits(x.ravel()).tobytes() for x in (M[:1] if tek else M))
            B.append(m + b"\0" * (len(m) % 2))
        return b"".join(B) + bytes((self.bol, self.kat, self.carpan, f, 2))

    def paket(self, i: int = 0, j: int | None = None) -> dict:
        j = len(self.q) if j is None else j
        return {"sema": SEMA, "b": 2, "iz": self.iz, "saat": self.saat[i:j], "v": base64.b85encode(deflate(self.bayt(i, j))).decode()}


def kodla(saat: list, a: np.ndarray, kaynak: str, hedef: str, olcek: float, ekle: float = 0, bol: int = 1, kat: int = 1, carpan: int = 1, sifir: bool = False, zaman: bool = False) -> Kodlu:
    """[kare, enlem, boylam] değerleri `kaynak` ızgarasından `hedef`e taşır ve tam sayıya çevirir. Seyrelmiyorsa değerler olduğu gibi yuvarlanır; eksikler YOK olarak kalır. Seyreliyorsa eksik yerler maskeyle saklanır.
    zaman: değer zamanla yalnız artar (birikimli yağış); kareler farkıyla saklanır, yağışsız yerin farkı tam sıfırdır."""
    g0, g = IZGARA[kaynak], IZGARA[hedef]
    a = np.asarray(a, "float64")
    if a.shape[1:] != (g0["ny"], g0["nx"]):
        raise ValueError(f"boyut {a.shape}, ızgara {kaynak}")
    o, yok, maske = olcek * carpan, np.isnan(a), None
    if kaynak == hedef and bol == 1:
        C = a
        zaman = zaman and not yok.any()
    else:
        ny, nx = _seyrek(g, bol)
        G = gorunen(g, kat)
        T = [_izle(g0["ny"], -g0["la"], g0["d"], -g["la"], G["d"], ny, bol * kat, G["ny"]), _izle(g0["nx"], g0["lo"], g0["d"], g["lo"], G["d"], nx, bol * kat, G["nx"])]
        x = np.stack([_doldur(k) if y.any() else k for k, y in zip(a, yok)]) if yok.any() else a
        if zaman:
            x = np.diff(np.maximum.accumulate(x, 0), axis=0, prepend=0)
        C = T[0][1] @ x @ T[1][1].T
        if sifir:
            C = np.maximum(C, ekle)
        if zaman:
            C = np.cumsum(C, 0)
        if yok.any():                                                     # görünen düğüm, en yakın kaynak düğümü kadar vardır
            j, i = (np.clip(np.floor((b0 + G["d"] * np.arange(n) - b) / g0["d"] + .5).astype(int), 0, m - 1) for b0, n, b, m in ((-G["la"], G["ny"], -g0["la"], g0["ny"]), (G["lo"], G["nx"], g0["lo"], g0["nx"])))
            la, lo = G["la"] - G["d"] * np.arange(G["ny"]), G["lo"] + G["d"] * np.arange(G["nx"])
            ic = ((la <= g0["la"] + 1e-6) & (la >= g0["la"] - g0["d"] * (g0["ny"] - 1) - 1e-6))[:, None] & ((lo >= g0["lo"] - 1e-6) & (lo <= g0["lo"] + g0["d"] * (g0["nx"] - 1) + 1e-6))
            maske = []
            for y in yok:
                maske.append(maske[-1] if maske and np.array_equal(y, son) else ~y[np.ix_(j, i)] & ic)
                son = y
    return Kodlu(hedef, _sayi(saat), [tamsayi(k, o, ekle) for k in C], bol, kat, carpan, SIFIR * sifir | ZAMAN * zaman, maske)


def _coz2(B: bytes, g: dict, olcek: float, ekle: float) -> np.ndarray:
    if not len(B) % 2 or B[-1] != 2:
        raise ValueError("biçim 2 künyesi yok")
    bol, kat, carpan, f = B[-5:-1]
    ny, nx = _seyrek(g, bol)
    G, kare = gorunen(g, kat), 2 * nx * ny
    m = (G["nx"] * G["ny"] + 7) // 8
    n = (len(B) - 5 - (m + m % 2 if f & MASKE else 0)) // (kare + (m if f & MASKE_KARE else 0))
    s = {"nx": nx, "ny": ny}
    q = np.stack([kare_coz(B, k, s, 1) for k in range(n)])
    v = (np.cumsum(q, 0) if f & ZAMAN else q) * (olcek * carpan) + ekle
    if bol * kat > 1:
        v = _sik(ny, bol * kat, G["ny"]) @ v @ _sik(nx, bol * kat, G["nx"]).T
        if f & SIFIR:
            v = np.maximum(v, ekle)
    if f & (MASKE | MASKE_KARE):
        M = np.unpackbits(np.frombuffer(B, "uint8", m * (n if f & MASKE_KARE else 1), n * kare).reshape(-1, m), axis=1)[:, :G["nx"] * G["ny"]]
        v = np.where(M.reshape(-1, G["ny"], G["nx"]), v, np.nan)
    return v


# --- yazma ve okuma --------------------------------------------------------------------------------------

def _atomik(p: Path, metin: str) -> None:
    y = p.with_name(f".{p.name}.{os.getpid()}")
    y.write_text(metin, encoding="utf-8")
    os.replace(y, p)


def _sayi(L) -> list:
    return [int(x) if float(x) == int(x) else float(x) for x in L]


def _paket(urun: str, alan: str, iz: str, saat: list, B: list[bytes]) -> str:
    return json.dumps({"sema": SEMA, "urun": urun, "alan": alan, "iz": iz, "saat": saat, "v": base64.b64encode(zlib.compress(b"".join(B), 9)).decode()}, separators=(",", ":"))


def yaz(klasor, urun: str, alan: str, izler: dict[str, tuple], kaynak: str = "ham", olc: float | None = None, ekle_: float = 0) -> dict:
    """Bir alanın paketlerini yazar → katalogdaki kaydı. izler: {ızgara kodu: (saatler, dizi [kare, enlem, boylam])}; saatler bütün ızgaralarda aynı başlar; ayrıntılı ızgara (y) daha erken bitebilir."""
    klasor, olc = Path(klasor), olcek(alan) if olc is None else olc
    if any(tuple(s) != tuple(L)[:len(s)] for L in [max((s for s, _ in izler.values()), key=len)] for s, _ in izler.values()):
        raise ValueError(f"{urun}/{alan}: ızgaraların saatleri aynı değil")
    (klasor / urun).mkdir(parents=True, exist_ok=True)
    out = {"olcek": olc, "ekle": ekle_, "kaynak": kaynak}
    for iz, (saat, a) in izler.items():
        g, saat = IZGARA[iz], _sayi(saat)
        if np.shape(a) != (len(saat), g["ny"], g["nx"]):
            raise ValueError(f"{urun}/{alan}.{iz}: boyut {np.shape(a)}")
        K = [kare_kodla(tamsayi(x, olc, ekle_)) for x in a]
        boy = [len(zlib.compress(b, 9)) * 4 / 3 for b in K]
        P, i = [], 0
        while i < len(K):
            n, t = 1, boy[i]
            while i + n < len(K) and t + boy[i + n] < SINIR - 4000:
                t += boy[i + n]
                n += 1
            while len(m := _paket(urun, alan, iz, saat[i:i + n], K[i:i + n])) >= SINIR:
                if n == 1:
                    raise ValueError(f"{urun}/{alan}.{iz}: tek kare {len(m)} bayt")
                n -= 1
            ad = f"{urun}/{alan}.{iz}.{len(P)}.json"
            _atomik(klasor / ad, m)
            P.append([n, ad, len(m)])
            i += n
        for p in (klasor / urun).glob(f"{alan}.{iz}.*.json"):               # önceki çalışmadan artan parça
            if int(p.name.split(".")[-2]) >= len(P):
                p.unlink()
        out[iz] = {"saat": saat, "p": P}
    return out


def oku(klasor, ad: str, iz: str, katalog: dict | None = None) -> tuple[list, np.ndarray]:
    """Katalogdaki "ürün/alan"ın bütün kareleri: (saatler, [kare, enlem, boylam])."""
    x = (katalog or katalog_oku(klasor))["alan"][ad]
    A = [json.loads((Path(klasor) / p).read_text(encoding="utf-8")) for _, p, _ in x[iz]["p"]]
    if [s for a in A for s in a["saat"]] != x[iz]["saat"]:
        raise ValueError(f"{ad}.{iz}: paket saatleri katalogla aynı değil")
    return x[iz]["saat"], np.concatenate([coz(a, x["olcek"], x["ekle"]) for a in A])


# --- katalog ---------------------------------------------------------------------------------------------

def katalog_oku(klasor) -> dict:
    p = Path(klasor) / "katalog.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@contextmanager
def kilit(klasor):
    """Aynı klasöre yazan araçlar sırayla yazar."""
    Path(klasor).mkdir(parents=True, exist_ok=True)
    with open(Path(klasor) / ".kilit", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def ekle(klasor, urunler: dict | None = None, alanlar: dict | None = None, eksik: list[dict] | None = None, sil: tuple = (), **ust) -> dict:
    """Ürün ve alan kayıtlarını katalogla birleştirir. Aynı adlı kayıt yenilenir, öbürlerine dokunulmaz. Paket dosyaları bundan ÖNCE yazılmış olmalıdır.

    eksik: aynı (ürün, alan) için eski satırların yerine geçer; "saat" taşıyan satır alanın yalnız o karelerinin eksik olduğunu söyler. Yenilenen alanın eski satırı düşer. sil: katalogdan çıkarılacak "ürün/alan" adları.
    ust: katalogun üst düzey anahtarları (gun, kesim, hafta, olcum …)."""
    with kilit(klasor):
        K = {"sema": SEMA, "gun": Path(klasor).name, "izgara": IZGARA, "urun": {}, "alan": {}, "eksik": []} | katalog_oku(klasor)
        K |= ust
        K["urun"] |= urunler or {}
        K["alan"] = {a: x for a, x in K["alan"].items() if a not in sil} | (alanlar or {})
        ad = lambda x: f"{x['urun']}/{x['alan']}"
        yeni = {ad(x) for x in eksik or []} | {*(alanlar or {})}
        K["eksik"] = [x for x in [*(y for y in K["eksik"] if ad(y) not in yeni), *(eksik or [])] if "saat" in x or ad(x) not in K["alan"]]
        _atomik(Path(klasor) / "katalog.json", json.dumps(K, ensure_ascii=False, separators=(",", ":")))
        return K
