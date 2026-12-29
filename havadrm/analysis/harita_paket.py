"""Harita paketleri (7I): ızgaralar, `uygulama/hm_cekirdek.js` çözücüsünün tersi olan kodlayıcı, onun Python karşılığı ve katalog.

Paket, tek alanın tek ızgaradaki bir ya da birkaç karesidir (JSON, SINIR bayttan küçük). Değerler ölçeğin tam katına yuvarlanır; başka işlem yapılmaz. Eksik değer (NaN) eksik kalır.
Katalog her zaman en son, kilit altında ve tek adımda yazılır; başka aracın eklediği ürün ve alanlar silinmez:

  A = {"s-1-yok/msl": yaz(klasor, "s-1-yok", "msl", {"k": (saatler, dizi[kare, enlem, boylam])}, kaynak="türetilmiş: üye ortalaması")}
  ekle(klasor, {"s-1-yok": {"ad": "...", "tur": "senaryo", "uye": 12}}, A)
"""
from __future__ import annotations

import base64
import fcntl
import json
import os
import re
import zlib
from contextlib import contextmanager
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
    """Paketin bütün kareleri: [kare, enlem, boylam]."""
    B = zlib.decompress(base64.b64decode(paket["v"]))
    g = IZGARA[paket["iz"]]
    if len(B) != 2 * g["nx"] * g["ny"] * len(paket["saat"]):
        raise ValueError("paket boyu kare sayısına uymuyor")
    return np.stack([kare_coz(B, k, g, olcek, ekle) for k in range(len(paket["saat"]))])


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
