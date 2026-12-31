"""Günün değişmez arşivi: o sabah söylenen sayılar ve o günün kendi çözümlemesi, sonradan yalnız veritabanından doğrulamaya yetecek kadar (`dogrula35`).

`gunluk35/arsiv/gun/<GÜN>`, en çok 60.000 bayt, günde bir kez yazılır. Her belge önceki arşivin özetini taşır ("onceki"), kendi özeti "oz"dur: değiştirilen ya da silinen gün zincirde görünür.

  kosu, yayin, son_gun, kod   hangi veri ve hangi kod
  a7      7A raporunun kısa özeti
  kar     ana raporun haftalık kar olasılıkları (`p`) ve geçmiş sıklığı (`siklik`)
  g7      7G: hafta olasılıkları (`p`, geçmiş sıklığı `siklik`), günlük üye payları (%), kartlar ve kartların kar gören üye sayıları. "soguk": İstanbul'da 850 hPa sapması ≤ −4,289 °C olan en az bir gün; "duzen": `fizik7g.gosterge`
  j7      7J: dönem ve haftalar; Türkiye'ye soğuk ulaşan üye payı (kutu sapması ≤ −4,3 °C olan en az bir gün), İstanbul noktası, kümeler (pay, İstanbul, kaba ızgarada küme ortalaması). Pay üye payıdır
  k7      7K defterinin o sabah eklenen satırları, metin olarak aynen; satır yoksa boş liste
  sahne   "an": bugün 00 UTC, "gunluk": önceki arşivden bu yana tam günler (günlük ortalama, en çok yedi); ikisi de GFS çözümlemesi, tahmin değil
  yeniden önceki arşivin kaydı okunamadığı için zincirin yeniden başladığı gün; nedeni
Kutu ve ızgara sapmaları 7J'nin 1991–2020 normaline, g7 ölçüleri 7G'nin, k7 ölçüleri 7K'nın kendi normaline göredir. Elde olmayan parça yazılmaz ve "eksik"te adı durur.
"""
from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import zlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SEMA, SINIR = 1, 60_000
IZ_LA, IZ_LO = np.arange(70, 29, -10.0), np.arange(-60, 61, 15.0)            # kaba ızgara: 5 × 9 düğüm
ALAN = ("z500", "t850", "msl")
HANE = {"z500": 0, "t850": 1, "msl": 1}
KOK = Path(__file__).resolve().parents[2]


# --- özet zinciri -----------------------------------------------------------------------------------------

def _duz(x):
    """Veritabanından dönünce değişmeyen biçim: tam sayı değerli ondalık tam sayıdır (tarayıcı 5.0'ı 5 yazar), sayı en çok altı hanelidir."""
    if isinstance(x, dict):
        return {str(k): _duz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_duz(v) for v in x]
    x = x.item() if isinstance(x, np.generic) else x
    if isinstance(x, float):
        x = round(x, 6) if np.isfinite(x) else None
        return int(x) if x is not None and x == int(x) else x
    return x


def metin(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def oz(belge: dict) -> str:
    x = {k: v for k, v in belge.items() if k != "oz"}
    return hashlib.sha256(json.dumps(_duz(x), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:32]


def satirlar(b: dict) -> list[str]:
    """7K defterinin satırları; yer darsa sıkıştırılmış saklanır."""
    k = b.get("k7") or {}
    return json.loads(zlib.decompress(base64.b85decode(k["z"]))) if "z" in k else k.get("satir", [])


def kod() -> dict:
    """Hangi kod: kayıt numarası, çalışma ağacı değişmiş mi, 35 günlük motorun dosyalarının özeti."""
    out: dict = {"git": None, "degismis": None}
    try:
        g = lambda *a: subprocess.run(["git", "-C", str(KOK), *a], capture_output=True, text=True, timeout=20, check=True).stdout.strip()
        out = {"git": g("rev-parse", "HEAD"), "degismis": bool(g("status", "--porcelain", "--untracked-files=no", "--", "havadrm", "araclar"))}
    except (OSError, subprocess.SubprocessError):
        pass
    h = hashlib.sha256()
    for p in sorted([*KOK.glob("havadrm/sabah35/*.py"), *KOK.glob("havadrm/analysis/*.py"), *KOK.glob("araclar/*7*.py")]):
        h.update(p.name.encode() + p.read_bytes())
    return out | {"oz": h.hexdigest()[:16]}


# --- sahne ------------------------------------------------------------------------------------------------

def _dugum(x: np.ndarray) -> np.ndarray:
    from ..analysis import fizik7g as f
    return x[..., np.searchsorted(-f.LA, -IZ_LA), :][..., np.searchsorted(f.LO, IZ_LO)]


def olc(X: dict[str, np.ndarray], gun: str) -> dict:
    """Bir günün çözümlemesi {z500 m, t850 °C, msl hPa: [25, 89]} (75° D'nun doğusu NaN olabilir) → arşivin sahne kaydı."""
    from ..analysis import alan7g as al, fizik7g as f, olay7k as o, ufuk7i as u, ufuk7i_senaryo as s
    V, G = u.yukle(), date.fromisoformat(gun)
    N = {a: X[a] - V.gosterim(a, [gun])[0] for a in ALAN}
    out = {"gun": gun, "ist": {}, "izgara": {}}
    for a in ALAN:
        out["ist"] |= {a: round(float(f.nokta(X[a], *f.IST)), 1), f"{a}n": round(float(f.nokta(N[a], *f.IST)), 1)}
        out["izgara"] |= {a: [round(float(q), HANE[a]) for q in _dugum(X[a]).ravel()], f"{a}n": [round(float(q), HANE[a]) for q in _dugum(N[a]).ravel()]}
    out["tr"] = round(float(f.kutu(N["t850"], s.KUTU["turkiye"])), 2)
    S = {a: X[a][None, None] - al._normal("gefs", a, [G])[None] for a in ("z500", "t850")}      # GFS çözümlemesi GEFS'in kendi düzeyindedir; vade kayması yoktur
    M = {"ist": f.nokta(S["t850"], *f.IST), "balkan": np.mean([f.nokta(S["t850"], 45, x) for x in (20, 30)], 0), "oluk": np.mean([f.nokta(S["z500"], 40, x) for x in (20, 30)], 0)}
    out["g7"] = {k: round(float(v[0, 0]), 2) for k, v in al.duzelt("cozumleme", M, [gun], gun).items()}
    with np.load(KOK / "havadrm/data/olay7k.npz") as z:
        g = np.datetime64(gun, "D")
        if int(u.kis(g)) == int(z["normal_kis"]) and g in z["gun"]:
            T = np.array([f.kutu(X["t850"], k) for k in o.BOLGE.values()])
            out["k7"] = {"sapma": [round(float(q), 2) for q in T - o.normal(z["normal"], g, int(z["normal_kis"])).ravel()], "esik": [[round(float(q), 2) for q in e] for e in z["esik"][int(np.flatnonzero(z["gun"] == g)[0])]]}
    return _duz(out)


def sahne(gun: str, klasor: Path, once: str | None = None) -> dict:
    """klasor: günün harita klasörü (GFS'in 0. saati, 00 UTC). Geçmiş günler `durum.npz`dendir: atlanan sabahın günü de böyle kapanır. once: sahnesi yazılmış önceki arşivin günü; ondan bir gün öncesine kadarki günler o arşivlerde vardır, yinelenmez."""
    bas = str(date.fromisoformat(once) - timedelta(days=1)) if once else ""
    from ..analysis import durum7i as d, fizik7g as f, harita_paket as hp
    out: dict = {"la": IZ_LA.tolist(), "lo": IZ_LO.tolist(), "bolge": None, "an": None, "gunluk": []}
    K = hp.katalog_oku(klasor)
    if all("g" in K.get("alan", {}).get(f"gfs/{a}", {}) for a in ALAN) and (K["urun"].get("gfs") or {}).get("kosu", "")[:13].replace(" ", "T") == f"{gun}T00":      # yalnız D 00 UTC koşusunun 0. saati çözümlemedir
        la, lo = hp.dugum("g")
        X = {}
        for a in ALAN:
            S, v = hp.oku(klasor, f"gfs/{a}", "g", K)
            x = np.full((len(f.LA), len(f.LO)), np.nan)
            i = f.LO <= lo[-1]
            x[:, i] = v[S.index(0)][np.searchsorted(-la, -f.LA)][:, np.searchsorted(lo, f.LO[i])]
            X[a] = x
        out["an"] = olc(X, gun)
    p = KOK / ".cache/7i_ufuk/canli" / gun / "durum.npz"
    if p.exists():
        D = d.oku(p, ("gun", *ALAN))
        j, i = np.searchsorted(-d.NLA, -f.LA), np.searchsorted(d.NLO, f.LO % 360)
        for k, g in enumerate(map(str, D["gun"])):
            X = {a: D[a][k][j][:, i].astype(float) for a in ALAN}
            if bas <= g < gun and all(np.isfinite(x).all() for x in X.values()):
                out["gunluk"].append(olc(X, g))
    from ..analysis import olay7k as o
    return out | {"bolge": o.BA}


# --- tahminler --------------------------------------------------------------------------------------------

def yedi_g(m: dict) -> dict:
    e = m["ekran"]
    return {"kesim": m["kesim"], "gunluk": e["gunluk"], "hafta": [{k: h.get(k) for k in ("ilk", "son", "bant", "duzen", "soguk", "olculen")} | {"p": {t: {"p": x["p"], "siklik": x["siklik"]} for t, x in (h.get("olasilik") or {}).items()}} for h in e["haftalar"]],
            "kart": [{k: c.get(k) for k in ("id", "tur", "ilk", "son", "vade", "duzen", "ulasan", "ulasan_pay")} | {"kar": {u: [x.get("k"), x.get("n")] for u, x in (c.get("kar") or {}).items()}} | {"senaryo": [{k: q[k] for k in ("tur", "uye", "pay")} for q in c["senaryo"]]} for c in e["kartlar"]]}


def _kume_alan(klasor: Path, K: dict, urun: str) -> dict:
    """Küme ortalamasının dönem ortalaması: İstanbul noktası ve kaba ızgara. Dönemin bir günü bile yoksa yazılmaz."""
    from ..analysis import fizik7g as f, harita_paket as hp
    out: dict = {"ist": {}, "izgara": {}}
    for a in ALAN:
        x = K["alan"][f"{urun}/{a}n"]
        iz = "b" if "b" in x else "k"
        v, (la, lo) = hp.oku(klasor, f"{urun}/{a}n", iz, K)[1].mean(0), hp.dugum(iz)
        j, i = int(np.searchsorted(-la, -f.IST[0], "right")) - 1, int(np.searchsorted(lo, f.IST[1], "right")) - 1
        q, r = (la[j] - f.IST[0]) / (la[j] - la[j + 1]), (f.IST[1] - lo[i]) / (lo[i + 1] - lo[i])
        out["ist"][f"{a}n"] = round(float((1 - q) * ((1 - r) * v[j, i] + r * v[j, i + 1]) + q * ((1 - r) * v[j + 1, i] + r * v[j + 1, i + 1])), 1)
        out["izgara"][f"{a}n"] = [round(float(w), HANE[a]) for w in v[np.searchsorted(-la, -IZ_LA)][:, np.searchsorted(lo, IZ_LO)].ravel()]
    return out


def yedi_j(y: dict, klasor: Path) -> list[dict]:
    from ..analysis import harita_paket as hp
    K, out = hp.katalog_oku(klasor), []
    for tur in ("donem", "hafta"):
        for d in y.get(tur) or []:
            L = []
            for c in d["kume"]:
                L.append({"ad": c["ad"], "pay": c["pay"]})
                try:
                    L[-1] |= _kume_alan(klasor, K, c["harita"]["urun"])
                except (KeyError, ValueError, OSError):
                    pass                                                  # haritası olmayan küme yalnız payıyla durur
            out.append({k: d.get(k) for k in ("kimlik", "ad", "ilk", "son", "ana", "soguk", "istanbul")} | {"kume": L})
    return out


def kur(g: dict) -> dict:
    """g: {"gun": Gun, "klasor": günün harita klasörü, "motor", "y7j", "y7k", "rapor", "snow": belge | None, "onceki": {"gun", "oz", "eksik"} | None, "yeniden": metin | None} → arşiv belgesi. Düşen parça belgeyi düşürmez."""
    G, k = g["gun"], Path(g["klasor"])
    e = g.get("onceki")
    b: dict = {"sema": SEMA, "gun": G.gun, "kesim": G.kesim, "onceki": e and {"gun": e["gun"], "oz": e["oz"]}, **({"yeniden": y} if (y := g.get("yeniden")) else {}), "kosu": G.kosu, "yayin": G.yayin, "son_gun": G.son_gun, "kod": kod()}
    eksik = []

    def koy(ad: str, var, f) -> None:
        try:
            if x := f() if var else None:
                b[ad] = x
                return
            eksik.append({"ad": ad, "neden": "bu sabah yok"})
        except Exception as e:  # noqa: BLE001  bir parçanın hatası öbür tahminlerin arşivini düşürmez
            eksik.append({"ad": ad, "neden": f"{type(e).__name__}: {e}"[:160]})
    M, J, Y, R = (g.get(a) for a in ("motor", "y7j", "y7k", "rapor"))
    koy("a7", R, lambda: {a: R.get(a) for a in ("kesim", "tam", "ozet")})
    koy("g7", M, lambda: yedi_g(M))
    koy("j7", J, lambda: yedi_j(J, k))
    koy("k7", Y, lambda: (d := Y.get("defter")) and {"onceki_oz": d["onceki_oz"], "oz": Y["durum"]["oz"], "satir": d["satir"]})
    koy("kar", (g.get("snow") or {}).get("weeks"), lambda: {"uretim": g["snow"].get("generated"), "hafta": [{"ilk": h["start"], "son": h["end"], "p": h["p"], "siklik": h.get("base")} for h in g["snow"]["weeks"]]})
    koy("sahne", True, lambda: sahne(G.gun, k, e["gun"] if e and "sahne" not in (e.get("eksik") or []) else None))
    return sigdir(b | {"eksik": eksik})


def sigdir(b: dict, sinir: int = SINIR) -> dict:
    """Bayt sınırı: önce defter satırları sıkışır, sonra geçmiş günlerin kaba ızgarası, en son küme ızgaraları düşer; olasılıklar, paylar ve satırlar hiç düşmez."""
    boy = lambda: len(metin(b).encode()) + 60                              # "oz" payı
    b = json.loads(metin(_duz(b)))
    if boy() > sinir and (b.get("k7") or {}).get("satir"):
        b["k7"]["z"] = base64.b85encode(zlib.compress(metin(b["k7"].pop("satir")).encode(), 9)).decode()
    for ad, L in (("geçmiş günlerin kaba ızgarası", (b.get("sahne") or {}).get("gunluk", [])), ("kümelerin kaba ızgarası", [c for d in b.get("j7") or [] for c in d["kume"]])):
        if boy() > sinir and L:
            for x in L:
                x.pop("izgara", None)
            b["eksik"].append({"ad": ad, "neden": "belgeye sığmadı"})
    if boy() > sinir:
        raise ValueError(f"arşiv belgesi {boy()} bayt; sınır {sinir}")
    return b | {"oz": oz(b)}
