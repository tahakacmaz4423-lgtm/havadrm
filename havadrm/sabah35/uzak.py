"""16–35. gün zinciri (7I ve 7J), tek sabah: temel ve geliştirilen tahmin, senaryolar, dönem raporu ve yarına taşınan durum.

    python -m havadrm.sabah35.uzak --gun G --klasor K [--onceki y7j.json] [--is 2]

Önce `havadrm.sabah35.tohum ac`, o günün indirmesi (`.cache/7i_ufuk/canli/G`, `.cache/7g/canli`, `.cache/7l/gun/G.json`) gerekir; harita7i beklenmez, katalog yoksa kurulur, varsa kilitle paylaşılır. Sıra: ufuk7i, rejim7j → sinama7j, denetim7j, senaryo7j → ufuk7j; her biri ayrı süreçtir, en çok `--is` tanesi
birden çalışır. Bir adım düşerse yalnız ona bağlı olanlar düşer; `ufuk7i` bittiyse yz.json yine geçerlidir.

  K/G/{yz,yj}.json, yz*, yj*   ekranın belgeleri ve harita paketleri; katalog aynı klasördeki öbür araçlarla ortaktır
  K/G/y7j.json   {"sema", "gun", "kesim",
                  "adim":  {"durum": "tamam" | "yok" | "hata", "neden", "sn", "bellek_mb", "adimlar": [{"ad", "durum", "sn", "bellek_mb", "neden"}]},     yok: günün kaydı ya da girdisi yok; hata: bir adım düştü. Üstteki "neden" kullanıcıya yazılabilir, adımlardaki teknik iletidir
                  "endeks": {ad: {"son", "yas_gun"}},      son ölçüm günü, D'ye uzaklığı; son haftada ölçüm yoksa None ve motora girmez
                  "donem": [...], "hafta": [...],          `donemler`; hafta: takvim haftaları, aynı biçimde
                  "onceki": {"y7j": bool, "rejim": bool},  verilen önceki durumun kullanılabilen bölümleri
                  "degisim": {"onceki": GÜN | None, "satir": [metin]},
                  "durum": {"y7j": `ufuk7j.y7j_yaz`, "rejim": `rejim7j.seri_yaz`}}        yarına taşınır, ~150 KB; adım düştüyse None
--onceki: önceki sabahın y7j.json'ı, yalnız "durum" bölümü ya da bütün `gunluk35/durum` belgesi. "y7j" bu günden önce değilse karşılaştırmaya girmez; rejim serisi her durumda kullanılır.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import gun as gn

KOK = gn.KOK
ONB = KOK / ".cache"
EN_AZ_GECMIS = 20
SURE = 900                                                                # bir adımın en çok süresi, sn
# ad → (komut, önce bitmesi gerekenler)
ADIM = {"ufuk7i": (("araclar.ufuk7i", "{g}", "{k}"), ()),
        "rejim7j": (("araclar.rejim7j", "canli", "{g}"), ()),
        "sinama7j": (("araclar.sinama7j", "canli", "{g}"), ()),
        "denetim7j": (("araclar.denetim7j", "canli", "{g}"), ()),
        "senaryo7j": (("havadrm.analysis.senaryo7j", "canli", "{k}", "{g}"), ("ufuk7i", "rejim7j")),
        "ufuk7j": (("araclar.ufuk7j", "{g}", "{k}"), ("ufuk7i", "rejim7j", "sinama7j", "denetim7j", "senaryo7j"))}
SIRA = ("ufuk7i", "rejim7j", "senaryo7j", "sinama7j", "denetim7j", "ufuk7j")      # hazır olanlardan önce hangisi; en uzun yol önde


# --- süreçler ---------------------------------------------------------------------------------------------

def _calistir(ad: str, komut: list[str], ortam: dict, sure: float) -> dict:
    t0, kayit = time.time(), ONB / "7l" / f"uzak_{ad}.log"
    kayit.parent.mkdir(parents=True, exist_ok=True)
    with open(kayit, "wb") as f:
        p = subprocess.Popen(komut, cwd=KOK, env=ortam, stdout=f, stderr=subprocess.STDOUT)
        dur = threading.Timer(sure, p.kill)
        dur.start()
        _, kod, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(kod)
        dur.cancel()
    o = {"ad": ad, "durum": "tamam" if p.returncode == 0 else "hata", "sn": round(time.time() - t0, 1), "bellek_mb": round(ru.ru_maxrss / 1024)}
    if p.returncode:
        son = [x for x in kayit.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        o["neden"] = f"{sure:.0f} saniyede bitmedi" if p.returncode == -9 and o["sn"] >= sure else (son[-1][:300] if son else f"çıkış kodu {p.returncode}")
    return o


def zincir(gun: str, klasor, is_: int = 2, adim: dict = ADIM, sure: float = SURE) -> list[dict]:
    """Adımları bağımlılık sırasıyla çalıştırır → [{"ad", "durum", "sn", "bellek_mb", "neden"}]."""
    ortam = {**os.environ, "MALLOC_ARENA_MAX": "2"} | {k: os.environ.get(k, str(max(1, (os.cpu_count() or 2) // is_))) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")}
    biten, calisan, kilit = {}, {}, threading.Condition()

    def kos(ad: str) -> None:
        try:
            o = _calistir(ad, [sys.executable, "-m", *(x.format(g=gun, k=klasor) for x in adim[ad][0])], ortam, sure)
        except Exception as e:
            o = {"ad": ad, "durum": "hata", "sn": 0, "bellek_mb": None, "neden": f"{type(e).__name__}: {e}"}
        with kilit:
            biten[ad] = o
            calisan.pop(ad)
            kilit.notify()

    with kilit:
        while len(biten) < len(adim):
            for ad in (a for a in SIRA + tuple(adim) if a in adim and a not in biten and a not in calisan):
                on = adim[ad][1]
                if dusen := [q for q in on if q in biten and biten[q]["durum"] != "tamam"]:
                    biten[ad] = {"ad": ad, "durum": "yok", "sn": 0, "bellek_mb": None, "neden": f"Önceki adım tamamlanmadı: {', '.join(dusen)}."}
                elif all(q in biten for q in on) and len(calisan) < is_:
                    calisan[ad] = threading.Thread(target=kos, args=(ad,))
                    calisan[ad].start()
            if calisan:
                kilit.wait()
    return [biten[a] for a in adim]


# --- önceki durum -----------------------------------------------------------------------------------------

def onceki_koy(gun: str, yol) -> dict:
    """Önceki durumu araçların okuduğu yere koyar → {"y7j", "rejim"}. Bozuk ya da bugünün kendi kaydı olan "y7j" kullanılmaz; `yol` yoksa eski deneme dosyası da kaldırılır."""
    x = {}
    if yol:
        try:
            y = json.loads(Path(yol).read_text(encoding="utf-8"))
            x = {k: v for k in ("y7j", "rejim") if (v := (y.get("durum") or y).get(k))}
        except (OSError, ValueError, AttributeError):
            pass
    if x.get("y7j") and x["y7j"].get("gun", "9") >= gun:
        x.pop("y7j")
    from araclar import rejim7j as rj, ufuk7j as uj
    for k, oku in (("y7j", uj.Onceki), ("rejim", rj.seri_oku)):
        try:
            oku(x[k]) if k in x else None
        except Exception:                                                 # yarım ya da başka biçimdeki kayıt zinciri düşürmez; karşılaştırma o sabah yapılmaz
            x.pop(k)
    h = ONB / "7j" / f"onceki_{gun}.json"
    h.parent.mkdir(parents=True, exist_ok=True)
    h.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    return x


# --- dönem özeti ------------------------------------------------------------------------------------------

def _harita(urun: str, saat: int) -> dict:
    return {"urun": urun, "alan": "z500", "saat": saat}


def donemler(yj: dict, hafta: bool = False) -> list[dict]:
    """yj.json → sözleşmedeki `analiz.donem`: 11–15. gün ve üç uzun dönem; hafta=True ile takvim haftaları.

    {"ad": "16–21", "kimlik", "ilk", "son", "tarih": "14–19 Ocak", "ana": sıra | None, "kume": [{"ad", "pay", "metin", "harita"}], "metin", "gidis", "harita", "soguk": {"pay", "normal"}, "istanbul": {"t850n": {"deger", "p10", "p90"}, ...}}
    pay: 0–1, üyelerin ağırlık payı; olasılık değildir. "ana" yalnız bölünme yineleniyorsa vardır. "harita": {"urun", "alan", "saat"} (katalogdaki ürün, `z500` | `t850` | `msl` ve sapmaları `…n`)."""
    from ..analysis import rapor7j as y
    out = []
    for k, d in yj["donem"].items():
        if (k[0] == "s") != hafta:
            continue
        S = d["senaryo"]
        kume = []
        for s in S:
            g = s["guzergah"]["turkiye"]
            kume.append({"ad": s["ad"], "pay": round(s["pay"], 3), "metin": f"Üyelerin {y.yuzde(100 * s['pay'], 'i')}. Bu üyelerde Türkiye'ye soğuk ulaşma payı {y.yuzde(g['pay'])}, modelin olağanı {y.yuzde(g['normal'])}." + (f" Türkiye ortalamasında 850 hPa sıcaklığının normalden farkı {y.sayi(g['ortalama'], 1, True)} °C." if g.get("ortalama") is not None else ""), "harita": _harita(s["urun"], d["saat"])})
        t = d["butun"]["guzergah"]["turkiye"]
        out.append({"ad": f"{d['vade'][0]}–{d['vade'][1]}", "kimlik": k, "ilk": d["ilk"], "son": d["son"], "tarih": d["ad"], "ana": next((i for i, s in enumerate(S) if s.get("ana")), None), "kume": kume, "metin": d["rapor"][2]["cevap"], "gidis": d["rapor"][0]["cevap"],
                    "harita": _harita(d["urun_yeni"], d["saat"]), "soguk": {q: t[q] for q in ("pay", "normal")}, "istanbul": d["yeni"]["istanbul"]})
    return out


def endeks_yasi(gun: str, yz: dict) -> dict:
    from datetime import date
    e = yz["girdi"]["durum"].get("endeks_gun") or {}
    return {a: {"son": g, "yas_gun": (date.fromisoformat(gun) - date.fromisoformat(g)).days if g else None} for a, g in e.items()}


# --- bir sabah --------------------------------------------------------------------------------------------

def gecmis_kosu(gun: str) -> int:
    """Modelin yılın bu günlerindeki (±30 gün) yeniden tahmin sayısı; kayıt 1 kasım–29 şubattır, dışında olağan pay hesaplanamaz."""
    import numpy as np
    from ..analysis import ufuk7i as u
    with np.load(ONB / "7j/senaryo_ref.npz") as z:
        y = u.yilgun(np.r_[np.datetime64(gun, "D"), z["kosu"].astype("M8[D]")])
    return int((np.abs((y[1:] - y[0] + 183) % 365.25 - 183) <= 30).sum())


def eksik_girdi(gun: str) -> str | None:
    if gn.oku(gun) is None:
        return "Günün koşu kaydı yok."
    c = ONB / "7i_ufuk/canli" / gun
    if not any(x.stem[5:] != gun.replace("-", "") for x in c.glob("gefs_*.npz")):      # D koşusu kesimde 35 güne uzanmaz
        return "Bu sabah 35 güne uzanan GEFS koşusu inmedi."
    if not (c / "durum.npz").exists():
        return "Son günlerin ölçülen durumu inmedi."
    if not (ONB / "7j/senaryo_ref.npz").exists():
        return "Modelin geçmiş kayıtları bu makinede yok."
    if gecmis_kosu(gun) < EN_AZ_GECMIS:
        return "Yılın bu günlerinde modelin yeterli geçmiş koşusu yok; 16–35. gün raporu yalnız ekim–mart arasında çıkar."
    return None


def sabah(gun: str, klasor, onceki=None, is_: int = 2) -> dict:
    klasor = Path(klasor).resolve()
    t0, k = time.time(), klasor / gun
    k.mkdir(parents=True, exist_ok=True)
    G = gn.oku(gun)
    J = {"sema": 1, "gun": gun, "kesim": G and G.kesim, "adim": {"durum": "yok", "neden": eksik_girdi(gun), "sn": 0, "bellek_mb": None, "adimlar": []}, "endeks": {}, "donem": [], "hafta": [], "degisim": {"onceki": None, "satir": []}, "durum": None}
    if not J["adim"]["neden"]:
        for ad in (f"7j/{a}_{gun}.{u}" for a, u in (("rejim_canli", "npz"), ("benzer", "json"), ("denetim", "json"), ("onceki", "json"))):
            (ONB / ad).unlink(missing_ok=True)                            # bu sabahın yarım kalmış eski çalışması
        for a in ("yz.json", "yj.json"):
            (k / a).unlink(missing_ok=True)
        from ..analysis import harita_paket as hp
        hp.ekle(k, kesim=G.kesim)
        x = onceki_koy(gun, onceki)
        J["onceki"] = {"y7j": "y7j" in x, "rejim": "rejim" in x}
        A = zincir(gun, klasor, is_)
        kotu = [x for x in A if x["durum"] == "hata"]
        J["adim"] |= {"durum": "hata" if kotu else "tamam", "neden": ("16–35. gün hesabının bir adımı tamamlanmadı; " + ("temel tahminin haritaları geçerli, dönem raporu yok." if (k / "yz.json").exists() else "bu dönemin haritası ve raporu yok.")) if kotu else None, "bellek_mb": max((x["bellek_mb"] or 0 for x in A), default=0), "adimlar": A}
        if (k / "yz.json").exists():
            J["endeks"] = endeks_yasi(gun, json.loads((k / "yz.json").read_text(encoding="utf-8")))
        if (k / "yj.json").exists():
            yj, h = json.loads((k / "yj.json").read_text(encoding="utf-8")), ONB / "7j" / f"durum_{gun}.json"
            if any(v is None for v in (json.loads(h.read_text(encoding="utf-8"))["y7j"]["simdi"]).values()):
                J["adim"]["eksik"] = [{"ad": "bugün süren düzenler", "neden": "Son günün ölçümü gelmedi; hangi düzenin sürdüğü, hangisinin bittiği yazılmadı."}]
            J |= {"donem": donemler(yj), "hafta": donemler(yj, True), "degisim": yj["degisim"], "durum": json.loads(h.read_text(encoding="utf-8"))}
    J["adim"]["sn"] = round(time.time() - t0, 1)
    p = k / "y7j.json"
    q = p.with_suffix(".yarim")
    q.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    os.replace(q, p)
    return J


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--gun", required=True)
    a.add_argument("--klasor", required=True)
    a.add_argument("--onceki")
    a.add_argument("--is", dest="is_", type=int, default=2)
    x = a.parse_args(argv)
    J = sabah(x.gun, x.klasor, x.onceki, x.is_)
    print(json.dumps(J["adim"], ensure_ascii=False, indent=1))
    return int(J["adim"]["durum"] == "hata")


if __name__ == "__main__":
    sys.exit(main())
