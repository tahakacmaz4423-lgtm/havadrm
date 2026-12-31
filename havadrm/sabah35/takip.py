"""7K erken sistem takibi, tek sabah. Sessiz ve deneysel: olasılık, uyarı, bildirim yok.

    python -m havadrm.sabah35.takip --gun G --klasor K [--onceki y7k.json | tohum]

Önce `havadrm.sabah35.tohum ac` ve o günün indirmesi (`.cache/7i_ufuk/canli/G`, `.cache/7g/canli/{ifs,aifs}_KOŞU.npz`) gerekir. 7I/7J çıktıları (`senaryo_G.json`, `K/G/yj.json`) varsa metne girer, yoksa o cümleler düşer.

  K/G/ye.json, ye-*    ekranın belgesi ve harita paketleri (`araclar/takip7k.py`); katalog aynı klasördeki öbür araçlarla ortaktır
  K/G/y7k.json         {"sema", "gun", "adim": {"durum": "tamam" | "yok" | "hata", "neden", "sn", "bellek_mb", "eksik": [{"ad", "neden"}]},
                        "ekleme": "yeni" | "aynı" | "farklı" | null, "durum": yarına taşınan durum (en çok 60 KB; adım çalışmadıysa dünkü aynen), "defter": {"gun", "onceki_oz", "satir": [metin]}}
--onceki: dünkü y7k.json ya da yalnız "durum" bölümü. Verilmezse kayıt bugün başlar; "tohum" 24–29 Aralık 2026'nın sonradan yeniden yaşatılmış kaydıyla başlatır.
"defter" doluysa "durum" da "hata"da bile yenidir ve saklanmalıdır: defter tutuldu, yalnız ekran çıkmadı.
Aynı sabah ikinci çalışmada (--onceki o sabahın kendi durumu olsa da) sonuç aynıdır ve "satir" boştur. Çıkış kodu yalnız "hata"da 1'dir.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import resource
import sys
import time
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from . import gun as gun_
from .tohum import KOK

ILK = KOK / "havadrm/data/sabah35/y7k_ilk.json"
EN_AZ_GECMIS = 10                                                        # yılın bu günlerinde olağan payın çıktığı en az geçmiş GEFS koşusu
G1 = np.timedelta64(1, "D")


class Kapali(Exception):
    """Adım bu sabah çalışmaz; nedeni kullanıcıya yazılır, hata değildir."""


def mevsim(gun: str) -> None:
    from havadrm.analysis import olay7k as o, ufuk7i as u
    D = np.datetime64(gun, "D")
    if int(gun[5:7]) not in (10, 11, 12, 1, 2, 3, 4):
        raise Kapali("Erken takip yalnız ekim–nisan arasında çalışır.")
    with np.load("havadrm/data/olay7k.npz") as z:
        if int(u.kis(D)) != int(z["normal_kis"]) or not z["gun"][0] <= D <= z["gun"][-1]:
            raise Kapali("Bu kışın normalleri hazırlanmadı; erken takip bu yüzden kapalı.")
    with np.load(".cache/7k/olay_gefsr.npz") as z:
        n = int((o.takvim(z["kosu"].astype("M8[D]"), np.array([D])) <= o.YARI_MODEL).sum())
    if n < EN_AZ_GECMIS:
        raise Kapali("Yılın bu günlerinde karşılaştırılacak yeterli geçmiş koşu yok; erken takip bu yüzden kapalı.")


def baglam(gun: str):
    """O sabahın koşuları, kesimde yayımlanmış son vadeleriyle → (`olay7k.Sabah`, eksikler). Koşu seçilmez: indirilmiş ve günün kaydında adı geçen kullanılır."""
    from araclar import canli7i as cn, denetim7j as dj, olay7k as ao, ufuk7i as u7
    g, D, yer = gun_.oku(gun), np.datetime64(gun, "D"), ao.KOK / "gun" / gun
    kesim = g.kesim if g else dj.GUN[gun]
    klasor, L, eksik = cn.KOK / gun, [], []

    def kunye(p: Path) -> tuple[dict, np.ndarray | None]:
        with np.load(p) as z:
            return json.loads(str(z["bilgi"])), z["gecerli"].astype("M8[D]") if "gecerli" in z.files else None

    for i in range(4):
        d = D - i * G1
        t, ad = str(d).replace("-", ""), f"GEFS {str(d)[8:]}.{str(d)[5:7]}"
        p = klasor / f"gefs_{t}.npz"
        if not p.exists():
            eksik.append({"ad": ad, "neden": "bu sabah yok"})
            continue
        son = u7.yetisen(kunye(p)[0], kesim)
        if son:
            L.append(("gefs", f"{t}00", d, son))
        else:
            eksik.append({"ad": ad, "neden": "kesimde yayımlanmamıştı"})
    for k in ("ifs", "aifs"):
        p, neden = klasor / f"{k}.npz", None
        if g and not g.kosu.get(k) or not p.exists():
            neden = "bu sabah yok"
        else:
            b, gec = kunye(p)
            r = datetime.fromisoformat(b["kosu"].replace("Z", "+00:00"))
            t, d = f"{r:%Y%m%d%H}", np.datetime64(f"{r:%Y-%m-%d}") + (G1 if r.hour else 0 * G1)
            if g and gun_.an(g.kosu[k]) != r:
                neden = "inen koşu günün kaydındaki koşu değil"
            elif b["yayin"] > kesim:
                neden = "kesimde yayımlanmamıştı"
            elif not (ao.s7g.KOK / "canli" / f"{k}_{t}.npz").exists():
                neden = "günlük alanları inmedi"
            else:
                L.append((k, t, d, int((gec.max() - d).astype(int))))
        if neden:
            eksik.append({"ad": k.upper(), "neden": neden})
    if not any(q[0] == "gefs" and q[2] < D for q in L):
        raise Kapali("Üç haftadan uzağı gören GEFS koşusu bu sabah elde değil.")
    return ao.Sabah(gun, kesim, yer, tuple(L)), eksik


def _denetim(gun: str) -> dict:
    warnings.filterwarnings("ignore")
    from araclar import denetim7k as d
    with contextlib.redirect_stdout(sys.stderr):
        return d.gun_denetimi(gun)


def onceki_oku(yol: str | None) -> dict | None:
    if not yol:
        return None
    q = json.loads((ILK if yol == "tohum" else Path(yol)).read_text(encoding="utf-8"))
    return (q["durum"] if isinstance(q, dict) and "adim" in q else q) or None


def gecerli(q, c) -> bool:
    """Taşınan durum `sinama7k.gun_ekle`nin okuyacağı biçimde mi. c: o modül"""
    tar = lambda s: str(np.datetime64(s, "D")) == s
    try:
        return q["sema"] == 1 and tar(q["gun"]) and all(isinstance(x["oz"], str) and type(x["satir"]) is int for x in (q, q["once"])) and (q["once"]["gun"] is None or tar(q["once"]["gun"])) and all(
            c._defterden({"acik": x["acik"], "gec": q["gec"]}) and set(x["acik"]) <= set(q["gec"]) | set(q["once"]["acik"]) for x in (q, q["once"])) and all(tar(k["D"]) and c.kosu_ac(k) for k in q["kosu"])
    except Exception:  # noqa: BLE001  hangi alanı bozuk olursa olsun okunamaz
        return False


def calistir(gun: str, klasor: str | Path, onceki: dict | None = None) -> dict:
    """Bir sabah → `y7k.json` içeriği. Hata yükseltmez: "adim" söyler. Defter hesabı bittikten sonraki hata yalnız ekranı düşürür."""
    t0, K = time.time(), Path(klasor).resolve() / gun
    os.chdir(KOK)
    warnings.filterwarnings("ignore", "Mean of empty slice|Degrees of freedom|All-NaN|invalid value")
    J = {"sema": 1, "gun": gun, "adim": {"durum": "tamam", "neden": None}, "ekleme": None, "durum": onceki, "defter": None}
    eksik, sure = [], {}
    try:
        mevsim(gun)
        from araclar import olay7k as ao, sinama7k as c, takip7k as tk, yol7k as d
        from havadrm.analysis import rapor7k as r
        S, eksik = baglam(gun)
        S.yer.mkdir(parents=True, exist_ok=True)
        ao.SABAH = S
        with contextlib.redirect_stdout(sys.stderr), ProcessPoolExecutor(1, mp_context=get_context("spawn")) as ex:
            den, t = ex.submit(_denetim, gun), time.time()
            ao.canli()
            sure["olay"], t = round(time.time() - t, 1), time.time()
            if onceki and not gecerli(onceki, c):                        # bozuk kayıt takibi her sabah kapatmasın
                onceki = J["durum"] = None
                eksik.append({"ad": "Erken takibin önceki kaydı", "neden": "Okunamadı; kayıt bugün yeniden başladı."})
            E = c.gun_ekle(gun, onceki)
            (S.yer / f"aday_{gun}.json").write_text(json.dumps(E["aday"], ensure_ascii=False), encoding="utf-8")
            J |= {"ekleme": E["ekleme"], "durum": E["durum"], "defter": {"gun": gun, "onceki_oz": json.loads(E["satir"][0])["onceki"] if E["satir"] else E["durum"]["oz"], "satir": E["satir"]}}
            sure["defter"], t = round(time.time() - t, 1), time.time()
            d.canli(gun)
            sure["yon"], t = round(time.time() - t, 1), time.time()
            try:
                m = den.result()
                eksik += [{"ad": {"canli_uye": "Üye denetimi", "deniz_canli": "Deniz denetimi"}[a], "neden": n} for a, n in m.pop("hata").items()]
                m = {"canli_uye": {}, "deniz_canli": {}} | m
            except Exception as e:                                       # 7I/7J girdisi yoksa takip yine çalışır
                m = {"canli_uye": {}, "deniz_canli": {}}
                eksik.append({"ad": "Üye ve deniz denetimi", "neden": f"{type(e).__name__}: {str(e)[:160]}"})
            sure["denetim_bekleme"], t = round(time.time() - t, 1), time.time()
            ky = r.kayit(E["durum"], E["onceki_gun"], gun)
            if E["ekleme"] == "farklı":
                ky["metin"].append("Bu sabahın kaydı ilk çalışmada yazıldı; sonraki çalışmanın verisi farklı olduğu için kayıt değiştirilmedi.")
            K.mkdir(parents=True, exist_ok=True)
            Y = tk.uret(gun, K.parent, m, {"duzey": "sessiz", "kayit": ky, "kosular": [{"kaynak": k, "kosu": f"{t_[:4]}-{t_[4:6]}-{t_[6:8]}T{t_[8:]}:00Z", "son_gun": int((g + son * G1 - np.datetime64(gun)).astype(int))} for k, t_, g, son in S.kosu]})
            sure["ekran"] = round(time.time() - t, 1)
            J["ozet"] = {"aday": len(Y["aday"]), "hukum": Y["hukum"], "ana": [q["ad"] for q in Y["donem"]]}
    except Kapali as e:
        J["adim"] |= {"durum": "yok", "neden": str(e)}
    except Exception as e:
        traceback.print_exc()
        J["adim"] |= {"durum": "hata", "neden": f"{type(e).__name__}: {str(e)[:300]}"}
    bellek = [resource.getrusage(q).ru_maxrss // 1024 for q in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    J["adim"] |= {"sn": round(time.time() - t0, 1), "sure": sure, "bellek_mb": bellek, "eksik": eksik}
    K.mkdir(parents=True, exist_ok=True)
    g = K / f".y7k.{os.getpid()}"
    g.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(g, K / "y7k.json")
    return J


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m havadrm.sabah35.takip")
    p.add_argument("--gun", required=True)
    p.add_argument("--klasor", required=True)
    p.add_argument("--onceki")
    a = p.parse_args()
    J = calistir(a.gun, a.klasor, onceki_oku(a.onceki))
    print(json.dumps(J["adim"] | {"ekleme": J["ekleme"], "satir": len((J["defter"] or {}).get("satir", [])), "ozet": J.get("ozet")}, ensure_ascii=False))
    return int(J["adim"]["durum"] == "hata")


if __name__ == "__main__":
    sys.exit(main())
