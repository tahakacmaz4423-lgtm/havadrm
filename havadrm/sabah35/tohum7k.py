"""7K'nın tohum dosyaları: `.cache/7k` ve `rejim_klim.npz`in, takip adımının gerçekten okuduğu bölümü. Eşdeğerlik `tests/test_sabah35_takip.py` ve `araclar/canli_tohum7k.py`de sınanır.

Küçültme
  seri_era, seri_e00   yalnız 850 hPa sıcaklığı, yuvarlanmadan: normal, 00 UTC çevirisi ve AIFS'in soğuk yüzdeliği yalnız onu ister
  seri_gefsr           GEFS'in beş bölgedeki olağan dağılımı: sıcaklık, oluk, siklon, türetilmiş rüzgâr, yağış; öbür bölge ve ölçüler eksik (NaN). Sıcaklık yuvarlanmaz: sabahta 16 bin karşılaştırma var, binde birlik adım bile sınırdaki bir üyeyi soğuk sayımına sokup çıkarabiliyordu ve defter bu sayımdır.
                       Eşlik ölçüleri binde bir (oluk 0,01 m) adımlıdır; sayımları en çok bir üye oynar
  seri_ecr             ECMWF: yalnız sıcaklık, 0,001 °C; takip ECMWF'nin yalnız soğuk sayımını gösterir
  olay_gefsr, olay_ecr  gösterilen sınıfların üye payı (sayı olarak, kayıpsız), asil soğuk olaylar, soğuk günlerin yüzdeliği (10'un üstü yalnız "soğuk değil" diye)
Gerçek rüzgârın yüzdeliği (seri_ge) taşınmaz: hiçbir gösterilen sayı onu kullanmaz. Eksik bırakılan her ölçü NaN'dır, değer uydurulmaz.
"""
from __future__ import annotations

import io
import json
import lzma
from pathlib import Path

import numpy as np

from .tohum import Tohum

EKSIK, YOK = -32768, -2 ** 31
ESLIK = ("asil", "kuvvetli", "oluk", "siklon", "kuzey_t", "dusus48", "yagis_soguk", "s72")      # `sinama7k.ES` ve sayılan iki sınıf
OLAY = ("kosu_no", "uye", "bolge", "tur", "ilk", "son", "asil", "acik_bas")
ADIM = {"t850": 0, "oluk": .01, "siklon": .001, "vt": .001, "yagis": .001}
HAM = ("t850", "oluk", "siklon", "siklon500", "vk", "ak", "vt", "at", "yagis")


# --- sıkıştırma: tam sayılar gün ekseninde farklanır, alçak ve yüksek baytlar ayrılır ----------------------------

def _yaz(p: Path, X: dict[str, np.ndarray]) -> None:
    b = io.BytesIO()
    np.savez(b, **X)
    Path(p).write_bytes(lzma.compress(b.getvalue(), preset=9 | lzma.PRESET_EXTREME))


def _oku(p: Path) -> dict[str, np.ndarray]:
    with np.load(io.BytesIO(lzma.decompress(Path(p).read_bytes()))) as z:
        return {k: z[k] for k in z.files}


def _sik(x: np.ndarray, adim: float, eksen: int) -> np.ndarray:
    """→ [4, ...] bayt. adim 0: float32'nin kendi bitleri, kayıpsız."""
    x = np.ascontiguousarray(x)
    q = np.where(np.isfinite(x), np.rint(np.nan_to_num(x).astype("f8") / adim), YOK).astype("<i4") if adim else x.astype("<f4").view("<i4")
    d = np.diff(q, axis=eksen, prepend=np.zeros_like(np.take(q, [0], eksen))).astype("<i4")      # taşar, açarken geri döner
    return np.stack([d.view("u1")[..., i::4] for i in range(4)])


def _ac(b: np.ndarray, adim: float, eksen: int) -> np.ndarray:
    q = np.cumsum(sum(b[i].astype("u4") << 8 * i for i in range(4)), axis=eksen, dtype="u4").astype("<u4")
    return np.where(q.view("<i4") == YOK, np.nan, q.view("<i4") * adim).astype("f4") if adim else q.view("<f4")


def _kaydet(h: Path, X: dict) -> None:
    with open(h, "wb") as f:                                             # np.savez dosya adına uzantı eklemesin
        np.savez(f, **X)


# --- dosya dosya --------------------------------------------------------------------------------------------------

def _era_yaz(ad: str):
    def yaz(onb: Path, p: Path) -> None:
        with np.load(onb / f"7k/{ad}.npz") as z:
            _yaz(p, {"gun": z["gun"].astype("i4"), "t850": _sik(z["t850"], 0, 0)})
    return yaz


def _era_ac(p: Path, h: Path) -> None:
    Z = _oku(p)
    T = _ac(Z["t850"], 0, 0)
    _kaydet(h, {"gun": Z["gun"].astype("i8").astype("M8[D]"), "t850": T} | {a: np.full_like(T, np.nan) for a in HAM if a != "t850"})


def _seri_yaz(ad: str, adim: dict):
    def yaz(onb: Path, p: Path) -> None:
        with np.load(onb / f"7k/{ad}.npz") as z:
            _yaz(p, {"kosu": z["kosu"].astype("M8[D]").astype("i4")} | {a: _sik(z[a][..., :5], q, 2) for a, q in adim.items()} | {f"adim_{a}": np.array(q) for a, q in adim.items()})
    return yaz


def _seri_ac(p: Path, h: Path) -> None:
    Z = _oku(p)
    X = {a: _ac(Z[a], float(Z[f"adim_{a}"]), 2) for a in HAM if a in Z}
    b8 = lambda x: np.concatenate([x, np.full((*x.shape[:-1], 3), np.nan, "f4")], -1)
    bos = np.full((*X["t850"].shape[:-1], 8), np.nan, "f4")
    _kaydet(h, {"kosu": Z["kosu"].astype("i8").astype("M8[D]")} | {a: b8(X[a]) if a in X else bos for a in HAM})


def _olay_yaz(ad: str):
    def yaz(onb: Path, p: Path) -> None:
        with np.load(onb / f"7k/{ad}.npz") as z:
            S = list(z["sinif"])
            j = [S.index(c) for c in ESLIK]
            n = (z["pencere"][:, :, :, :5][..., j] >= 0).sum(1).astype("u1")
            pay = z["pay"][:, :, :5][..., j]
            k = np.where(n > 0, np.rint(np.nan_to_num(pay) * n / 100), 0).astype("u1")
            with np.errstate(invalid="ignore", divide="ignore"):
                if not np.array_equal(np.where(n > 0, 100 * k.astype("f4") / n, np.nan).astype("f4"), pay, equal_nan=True):
                    raise ValueError(f"{ad}: üye payı sayılardan geri kurulamıyor")
            O = {a: z[f"o_{a}"] for a in OLAY}
            m = (O["tur"] == 0) & O["asil"] & (O["bolge"] < 5)
            P = z["p_soguk"][..., :5]
            _yaz(p, {"kosu": z["kosu"].astype("M8[D]").astype("i4"), "n": n, "k": k, "p_soguk": np.where((P != EKSIK) & (P > 1000), 1001, P).astype("<i2")} | {f"o_{a}": v[m] for a, v in O.items()})
    return yaz


def _olay_ac(p: Path, h: Path) -> None:
    from havadrm.analysis import olay7k as o
    Z = _oku(p)
    D, n, k = Z["kosu"].astype("i8").astype("M8[D]"), Z["n"], Z["k"]
    pay = np.full((*n.shape[:2], len(o.BA), len(o.SINIF)), np.nan, "f4")
    with np.errstate(invalid="ignore", divide="ignore"):
        for i, c in enumerate(ESLIK):
            pay[:, :, :5, o.SINIF.index(c)] = np.where(n[..., i] > 0, 100 * k[..., i].astype("f4") / n[..., i], np.nan)
    P = Z["p_soguk"]
    _kaydet(h, {"kosu": D, "pay": pay, "blok_pay": np.full((*n.shape[:2], 3, 2), np.nan, "f4"), "p_soguk": np.concatenate([P, np.full((*P.shape[:-1], 3), EKSIK, "i2")], -1)} | {a: Z[a] for a in Z if a[:2] == "o_"})


def _npz_yaz(yol: str, sec):
    def yaz(onb: Path, p: Path) -> None:
        with np.load(onb / yol) as z:
            _yaz(p, sec(z))
    return yaz


def _npz_ac(p: Path, h: Path) -> None:
    _kaydet(h, _oku(p))


def _json_yaz(yol: str, sec):
    def yaz(onb: Path, p: Path) -> None:
        q = json.dumps(sec(json.loads((onb / yol).read_text(encoding="utf-8"))), ensure_ascii=False, separators=(",", ":"))
        Path(p).write_bytes(lzma.compress(q.encode(), preset=9))
    return yaz


def _json_ac(p: Path, h: Path) -> None:
    Path(h).write_bytes(lzma.decompress(Path(p).read_bytes()))


def _kaybolan(onb: Path, p: Path) -> None:
    """`takip7k.sistem_sayisi`nin tek sayısı, tam olay dosyasından."""
    kis = json.loads((onb.parent / "havadrm/analysis/erken7k.json").read_text(encoding="utf-8"))["sinama"]["kis"]
    with np.load(onb / "7k/olay_era.npz") as z:
        m = (z["a_s_bolge"] == 3) & (z["a_s_kis"] >= kis[0]) & (z["a_s_kis"] <= kis[1]) & z["a_s_kis_ici"].astype(bool) & (z["a_s_kaybolur"] == 1)
    Path(p).write_bytes(lzma.compress(json.dumps({"kis": kis, "kaybolan": int(m.sum())}).encode()))


def _defter_yaz(onb: Path, p: Path) -> None:
    Path(p).write_bytes(lzma.compress((onb / "7k/defter.jsonl").read_bytes(), preset=9))


def _klim(z) -> dict:
    i = z["kis"] == z["kis"].max()
    return {"kis": z["kis"][i], "n_z500": z["n_z500"][i]}


DOSYA: list[Tohum] = [
    Tohum("7k_seri_era.xz", "7k/seri_era.npz", _era_yaz("seri_era"), _era_ac),
    Tohum("7k_seri_e00.xz", "7k/seri_e00.npz", _era_yaz("seri_e00"), _era_ac),
    Tohum("7k_seri_gefsr.xz", "7k/seri_gefsr.npz", _seri_yaz("seri_gefsr", ADIM), _seri_ac),
    Tohum("7k_seri_ecr.xz", "7k/seri_ecr.npz", _seri_yaz("seri_ecr", {"t850": .001}), _seri_ac),
    Tohum("7k_olay_gefsr.xz", "7k/olay_gefsr.npz", _olay_yaz("olay_gefsr"), _olay_ac),
    Tohum("7k_olay_ecr.xz", "7k/olay_ecr.npz", _olay_yaz("olay_ecr"), _olay_ac),
    Tohum("7k_blok_kayma.xz", "7k/blok_kayma.npz", _npz_yaz("7k/blok_kayma.npz", lambda z: {a: z[a] for a in ("gefsr_0", "ecr_0")}), _npz_ac),
    Tohum("7k_rejim_klim.xz", "7j/rejim_klim.npz", _npz_yaz("7j/rejim_klim.npz", _klim), _npz_ac),
    Tohum("7k_yol_normal.xz", "7k/yol_normal.npz", _npz_yaz("7k/yol_normal.npz", lambda z: {a: z[a] for a in z.files}), _npz_ac),
    Tohum("7k_yol_ayirici.xz", "7k/yol_ayirici.npz", _npz_yaz("7k/yol_ayirici.npz", lambda z: {a: z[a] for a in z.files}), _npz_ac),
    Tohum("7k_yol_ogren.xz", "7k/yol_ogren.json", _json_yaz("7k/yol_ogren.json", lambda q: {"kosul": {"tablo": q["kosul"]["tablo"]}, "ayirma": {a: {"ölçü": x["ölçü"]} for a, x in q["ayirma"].items() if a == "ERA5 1960–2022"}}), _json_ac),
    Tohum("7k_yol_ruzgar.xz", "7k/yol_ruzgar.json", _json_yaz("7k/yol_ruzgar.json", lambda q: q), _json_ac),
    Tohum("7k_ek_sinama.xz", "7k/ek_sinama7k.json", _json_yaz("7k/ek_sinama7k.json", lambda q: {a: q[a] for a in ("oynaklik", "aday")}), _json_ac),
    Tohum("7k_sistem_sayisi.xz", "7k/sistem_sayisi.json", _kaybolan, _json_ac),
    Tohum("7k_defter.xz", "7k/defter_yeniden.jsonl", _defter_yaz, _json_ac),      # yeniden yaşatılan 113 satır; araştırma defterinin adıyla açılmaz
]
