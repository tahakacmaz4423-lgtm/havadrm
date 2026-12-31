"""7G'nin sabah köprüsü: `python -m havadrm gunluk35-yayin --motor7g` açıkça istenirse çalışır, yoksa hiçbir satırı işlemez.

Sabah çalışmasının zaten indirdiği dünya alanlarını (`arsiv.DUNYA` klasörü) okur, yalnız eksik olanı ister: uzak GEFS koşusunun ilk günleri, 250 hPa rüzgârları (17. güne kadar) ve AIFS.
Sabah akışında (`sabah35.indir` önce çalıştıysa) koşular gün kaydından gelir ve bütün alanlar diskte hazırdır; bu komut o zaman hiçbir şey indirmez, eksik alan eksik kalır.
Ayrı süreçte çalışır (`calistir`): çökmesi, belleğinin yetmemesi ya da uzaması deneme raporunu ve ana raporu etkilemez, sonucu `durum` söyler. Yayımlamaz; belgeleri yazar ve bildirir.
Bir koşu öbürüyle tamamlanmaz. Süre bitince sıradaki blok indirilmez ve raporda eksik yazılır; yerine başka değer konmaz.
"""
from __future__ import annotations

import json
import os
import resource
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

AD = ("motor", "motor_hafiza")
SURE = 600                                                                # sn: sürecin bütünü
BUTCE = {"ilk_gunler": 240, "jet": 330, "aifs": 390, "gem": 500}                      # sn: blok bu andan sonra başlatılmaz
GEM_SN = 45
JET = ("u250", "v250")
SINIR = 240_000                                                           # bayt: uygulama belgesi


# --- ana süreç --------------------------------------------------------------------------------------------

def depo(dosya: str | Path) -> dict:
    """Önceki belgelerin sürümü ve içeriği; bozuk satır atlanır, bozuk hafıza "okunamadı" diye taşınır (üstüne yazılmaz)."""
    out = {}
    for x in Path(dosya).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(x)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("id") in AD and type(r.get("version")) is int:
            out[r["id"]] = r
    return out


def calistir(dunya: Path, girdi: Path, depo_: str, cikti: Path, sure: int = SURE) -> dict:
    """{"files": [...], "durum", "olcum"}; hiçbir durumda hata fırlatmaz."""
    try:
        cikti.mkdir(parents=True, exist_ok=True)
        D = depo(depo_)
        h = cikti / "onceki.json"
        h.write_text(json.dumps(D["motor_hafiza"].get("data") if "motor_hafiza" in D else {"yok": True}), encoding="utf-8")
        for a in AD:
            (cikti / f"{a}.json").unlink(missing_ok=True)
        with open(cikti / "hata.txt", "wb") as f:                         # boru değil: ana işlem ölürse işçiler boruyu açık tutar
            p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "havadrm.motor7g_sabah", str(dunya), str(girdi), str(h), str(cikti)], stdout=subprocess.DEVNULL, stderr=f, start_new_session=True)
        try:
            p.wait(timeout=sure)
        except subprocess.TimeoutExpired:
            return {"files": [], "durum": f"hata: {sure} saniyede bitmedi"}
        finally:                                                          # her çıkışta bütün grup kapanır, işçi kalmaz
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
        if p.returncode < 0:
            return {"files": [], "durum": f"hata: {signal.Signals(-p.returncode).name} ile öldürüldü"}
        if p.returncode:
            return {"files": [], "durum": "hata: " + ((cikti / "hata.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines() or [f"çıkış kodu {p.returncode}"])[-1][:300]}
        F = [(a, cikti / f"{a}.json") for a in AD]
        if b := [a for a, q in F if q.stat().st_size > SINIR]:
            return {"files": [], "durum": f"hata: belge sınırı aşıldı: {', '.join(b)}"}
        L = [{"op": "set", "path": f"gunluk35/{a}", "file_path": str(q.resolve()), "bytes": q.stat().st_size} | ({"ifVersion": D[a]["version"]} if a in D else {}) for a, q in F]
        return {"files": L, "durum": "hazır", "olcum": json.loads((cikti / "olcum.json").read_text(encoding="utf-8"))}
    except Exception as e:  # noqa: BLE001  deneysel motor sabah görevini düşürmesin
        return {"files": [], "durum": f"hata: {type(e).__name__}: {e}"}


# --- alt süreç --------------------------------------------------------------------------------------------

def _nobet(ana: int) -> None:
    """Ana süreç ölürse ya da süre iki katına çıkarsa bu süreç ve işçileri de kapanır."""
    t0 = time.time()
    while os.getppid() == ana and time.time() - t0 < 2 * SURE:
        time.sleep(1)
    os.killpg(0, signal.SIGKILL)


YAS = 48                                                                  # saat: kesimden bundan eski koşu bugünün verisi sayılmaz


def secim(dunya: Path, kesim: datetime) -> dict[str, tuple[datetime, dict]]:
    """{ürün: (koşu, {"uye", "adim", "alan"})}: GEFS'in 35 günü tamamlayan koşusu ile IFS'in 15 günlük en yeni koşusu. Sabah alanı saklanmamış ürün yoktur; bütünü yeniden indirilmez."""
    out = {}
    for ad, model, son in (("gefs", "gfs05", 840), ("ifs", "ecmwf_ifs025", 336)):
        L = [(datetime.fromisoformat(B["kosu"]), B) for p in Path(dunya).glob(f"{model}_*.json") for B in [json.loads(p.read_text())] if max(B["adim"]) >= son]
        L = [x for x in L if timedelta(0) <= kesim - x[0] <= timedelta(hours=YAS)]
        if L:
            out[ad] = max(L, key=lambda x: x[0])
    return out


def gun_kosusu(G) -> dict[str, tuple[datetime, dict]]:
    """`secim`in gün kaydından karşılığı: GEFS yalnız 35 günü bütünse girer."""
    return {ad: (run, {"uye": [], "adim": []}) for ad in ("gefs", "ifs") if (run := G.run(ad)) and (ad != "gefs" or G.son_gun.get(ad, 0) >= 34)}


JET_GUN = 17                                                              # gün: bundan sonra üye yolu yazılmaz (`senaryo7g.UFUK`), jet okunmaz


def tamamla(ad: str, run: datetime, B: dict, dunya: Path, bugun: str, t0: float, ex, ag: bool = True) -> tuple[dict, dict, dict]:
    """({alan: [üye, gün, 61, 144]} 7F'nin dünya alanları, {alan: [üye, gün, LA, LO]} 7G'nin sektörü, ölçüm); ham birim. Saklanan alan okunur; eksik (alan, adım) aynı koşudan iner, güneyi inmez. ag=False: yalnız diskte hazır olan okunur."""
    from .analysis import alan7f, alan7g, anomali
    from .sources import ek7g
    uye, (A, gun) = list(ek7g.KOSU[ad][1]), ek7g.adimlar(ad, run)
    st = alan7f.STRATO[ad][0]
    genis = ("z500", "t850", "msl", st)
    X, Y = {}, {}
    for a in dict.fromkeys((*genis, *ek7g.ALAN)):
        x = np.full((len(uye), len(A), *anomali.SHAPE), np.nan, "float32") if a in genis else None
        y = np.full((len(uye), len(A), *ek7g.BICIM["sektor"]), np.nan, "float32") if a in ek7g.ALAN else None
        p = Path(dunya) / f"{ek7g.MODEL[ad]}_{run:%Y%m%d%H}_{a}.npy"
        if p.exists():
            z = np.load(p, mmap_mode="r")
            for i, m in enumerate(B["uye"]):
                for q, s in enumerate(B["adim"]):
                    if m in uye and s in A:
                        v = np.asarray(z[i, q]).reshape(anomali.SHAPE)
                        if x is not None:
                            x[uye.index(m), A.index(s)] = v
                        if y is not None:
                            y[uye.index(m), A.index(s)] = alan7g.sektor(v)
        X |= {} if x is None else {a: x}
        Y |= {} if y is None else {a: y}
    son = (date.fromisoformat(bugun) + timedelta(days=JET_GUN)).isoformat()
    ist: dict[int, dict] = {}
    O: dict = {}
    for blok, alan in (("ilk_gunler", [a for a in dict.fromkeys((*genis, *ek7g.ALAN)) if a not in JET]), ("jet", JET)):
        if time.time() - t0 > BUTCE[blok]:
            O |= {"atlandi": "süre doldu", "atlanan": [*O.get("atlanan", []), blok]}
            continue
        for a in alan:
            D = X.get(a, Y.get(a))
            for q, s in enumerate(A):
                if (a not in JET or gun[q] <= son) and np.isfinite(D[:, q]).any((1, 2)).mean() < .9:
                    ist.setdefault(s, {})[a] = "dunya" if a in X else "sektor"
    if ist:
        R, o = ek7g.indir(ad, run, ist, ex, Path(dunya), **({} if ag else {"bitis": 1.0}))
        O = o | O
        for (a, s), v in R.items():
            q = A.index(s)
            v, eski = v.astype("float32"), X.get(a, Y.get(a))[:, q]
            v = np.where(np.isfinite(eski), eski, v)                      # sabahın sakladığı üye yerinde kalır
            if a in X:
                X[a][:, q] = v
                v = alan7g.sektor(v)
            if a in Y:
                Y[a][:, q] = v
    return X, Y, O


def _aifs(kesim: datetime, t0: float, ex, G=None):
    """G: gün kaydı; verilirse koşu ondan alınır, ağ kullanılmaz."""
    from . import net
    from .sources import arsiv, ek7g
    if time.time() - t0 > BUTCE["aifs"]:
        return None, {"atlandi": "süre doldu"}
    ara, uye, gun = ek7g.KOSU["aifs"]
    if G and G.run("aifs") is None:
        return None, {"atlandi": "bu sabah inmedi"}
    t = kesim.replace(hour=kesim.hour - kesim.hour % ara, minute=0, second=0, microsecond=0)
    for _ in range(5):
        if G:
            t, Y = G.run("aifs"), [G.yayin["aifs"].replace("Z", "+00:00")] * 2
        else:
            R = [arsiv._get(u + ".index", head=True) for u in ek7g.adres("aifs", t, 24 * gun)]
            Y = [net._zaman(r) for r in R if r is not None]
        if len(Y) == 2 and all(Y) and max(map(datetime.fromisoformat, Y)) <= kesim:
            D, o = ek7g.indir("aifs", t, {s: dict.fromkeys(ek7g.ALAN, "sektor") for s in ek7g.adimlar("aifs", t)[0]}, ex, **({"bitis": 1.0} if G else {}))
            if not D:
                return None, o | {"atlandi": "hiçbir alan inmedi"}
            X = ek7g.dizi("aifs", t, D, ek7g.ALAN)
            return {"kosu": t.isoformat(timespec="minutes"), "yayin": max(Y), "uye": list(uye), "gun": ek7g.adimlar("aifs", t)[1], "jet_hpa": 250, "alan": ek7g.birim(X)}, o
        t -= timedelta(hours=ara)
    return None, {"atlandi": "yayımlanmış koşu bulunamadı"}


def _gem(bugun: str, t0: float) -> tuple[dict | None, dict]:
    """Destekleyici sayı; en çok `GEM_SN` beklenir, gelmezse rapor onsuz çıkar."""
    from .analysis import alan7g
    from .sources import ek7g
    if time.time() - t0 > BUTCE["gem"]:
        return None, {"atlandi": "süre doldu"}
    R: list = []

    def al():
        try:
            R.append((alan7g.gem_olcu(ek7g.gem(bugun), bugun), {"istek": 1}))
        except Exception as e:  # noqa: BLE001
            R.append((None, {"atlandi": type(e).__name__}))
    i = threading.Thread(target=al, daemon=True)
    i.start()
    i.join(GEM_SN)
    return R[0] if R else (None, {"atlandi": f"{GEM_SN} saniyede yanıt gelmedi"})


def _duz(x):
    if isinstance(x, dict):
        return {str(k): _duz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_duz(v) for v in x]
    x = x.item() if isinstance(x, np.generic) else x
    return None if isinstance(x, float) and x != x else x


def hafiza_gecerli(H) -> bool:
    """Saklanan `motor_hafiza` belgesi motorun okuyacağı biçimde mi."""
    from .analysis import hafiza7f, motor7g
    try:
        a, b = H["h7f"], H["h7g"]
        return H.get("sema", 1) == 1 and (a is None or a["sema"] == hafiza7f.SEMA and "dun" in a and (a["gun"] is None or date.fromisoformat(a["gun"])) and type(a["sira"]) is int and all(isinstance(x["id"], int) and x["iz"] for x in a["sistem"])) and (
            b is None or b["sema"] == motor7g.HAFIZA and (b["gun"] is None or date.fromisoformat(b["gun"])) and all(L[-1]["gun"] for L in b["sistem"].values()) and all(x["gun"] and x["L"] for x in b.get("hafta") or []))
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return False


def uret(dunya: Path, girdi: Path, onceki: Path, cikti: Path, aifs: bool = True) -> dict:
    from .analysis import alan7f, alan7g, hafiza7f, motor7f, motor7g
    from .sources import arsiv, ek7g
    t0 = time.time()
    G = json.loads(Path(girdi).read_text(encoding="utf-8"))
    kesim = datetime.fromisoformat(G["kesim"])
    kesim = kesim if kesim.tzinfo else kesim.replace(tzinfo=timezone.utc)
    H = json.loads(Path(onceki).read_text(encoding="utf-8"))
    H = {"h7f": None, "h7g": None} if H == {"yok": True} else H
    if not hafiza_gecerli(H):
        raise ValueError("saklanan motor hafızası okunamadı; üzerine yazılmadı")
    from .sabah35 import gun as gn
    Gn = gn.oku(G["bugun"])
    S = secim(dunya, Gn.an if Gn else kesim)
    if Gn:
        S = {ad: x if (x := S.get(ad)) and x[0] == q[0] else q for ad, q in gun_kosusu(Gn).items()}
    if not S:
        raise ValueError("sabah çalışması dünya alanlarını saklamamış (hazır önbellek kullanıldı) ya da saklanan koşu eski; ikinci tam indirme yapılmadı")
    F, Y, O = {}, {}, {}
    with ProcessPoolExecutor(arsiv.PROCS, mp_context=get_context("spawn")) as ex:
        for ad, (run, B) in S.items():
            X, V, O[ad] = tamamla(ad, run, B, dunya, G["bugun"], t0, ex, Gn is None)
            ort = {"kosu": run.isoformat(timespec="minutes"), "yayin": None, "uye": list(ek7g.KOSU[ad][1]), "gun": ek7g.adimlar(ad, run)[1]}
            st = alan7f.STRATO[ad][0]
            F[ad] = ort | {"alan": {a: X[a] for a in ("z500", "msl", "t850", st)}}
            V = {a: x for a, x in V.items() if a in ("z500", "t850") or np.isfinite(x).any()}
            if not set(JET) <= set(V):
                V = {a: x for a, x in V.items() if a not in JET}
            Y[ad] = ort | {"jet_hpa": 250, "alan": ek7g.birim(V)}
            del X
        if aifs:
            u, O["aifs"] = _aifs(kesim, t0, ex, Gn)
            if u:
                Y["aifs"] = u
        t1 = time.time()
        kes = kesim.isoformat(timespec="minutes")
        K7 = alan7f.kayit(F, G["bugun"], kes, lambda fn, L: ex.map(fn, L, chunksize=2))
    F.clear()
    K = alan7g.kayit(Y, G["bugun"], kes)
    Y.clear()
    t2 = time.time()
    A7, h7f = motor7f.analiz(G, K7, H["h7f"])
    gem, O["gem"] = _gem(G["bugun"], t0)
    A, h7g = motor7g.analiz(A7, G, K, H["h7g"], gem)
    yaz = lambda ad, d: (Path(cikti) / f"{ad}.json").write_text(json.dumps(_duz(d), ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    yaz("harita_girdi", {"sistemler": A["sistemler"], "izlenen": A["izlenen"], "h7g": H["h7g"]})      # senaryo haritaları motoru yeniden çalıştırmaz
    alan7g.kaydet(Path(cikti) / f"{G['bugun']}.alan7g.npz", K)
    yaz("motor", motor7g.belge(A, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    yaz("motor_hafiza", {"sema": 1, "gun": G["bugun"], "h7f": h7f, "h7g": h7g})
    top = lambda *k: sum(x.get(a, 0) for x in O.values() for a in k)
    o = {"kaynak": O, "istek": top("istek", "dizin"), "bayt": top("bayt", "dizin_bayt"), "tam_bayt": top("tam_bayt", "dizin_bayt"),
         "indirme_sn": round(t1 - t0, 1), "kayit_sn": round(t2 - t1, 1), "motor_sn": round(time.time() - t2, 1), "toplam_sn": round(time.time() - t0, 1),
         "bellek_mb": [resource.getrusage(w).ru_maxrss // 1024 for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]}
    yaz("olcum", o)
    return o


if __name__ == "__main__":
    threading.Thread(target=_nobet, args=(os.getppid(),), daemon=True).start()
    uret(*map(Path, sys.argv[1:5]))
