"""Gün gün tahmin (7 gün): üyelerin ham havası kendi modelimizle yağmur/sulu kar/kar olarak okunur, güne tek ikon ve miktar verilir."""
from __future__ import annotations

from datetime import date

import numpy as np

from ..config import MAIN_POINT
from . import kendi
from .hourly import tutma
from .snow import _day_slices, agirlik, biten_gun
from .thermo import rh_from_dewpoint

GUN = 8                                                      # 7 gün gösterilir; fazlası, gece yarısından yeni rapora kadar liste kısalmasın diye
KAR_CM = (2.0, 7.0, 15.0)                                    # günlük: hafif < 2 ≤ kar < 7 ≤ yoğun < 15 ≤ çok yoğun (cm)
YAGMUR_MM = (5.0, 20.0)                                      # günlük: hafif < 5 ≤ yağmur < 20 ≤ şiddetli (mm)
_tutan = np.vectorize(tutma, otypes=[float])
_yagan = lambda t: 0.7 + 0.4 * np.clip(-t / 5, 0, 1)            # 1 mm suyun kaç cm yağdığı; kar gününü belirler, miktar olarak söylenmez


def uyeler(pts: dict[str, dict], sst) -> dict[date, dict[str, np.ndarray]]:
    """Bir modelin noktaları → {gün: {mm, mmh, cm (yağan), tut (yerde kalan), tmin, tmax: dizi[üye]}}. Kar ve mmh dört noktanın en çoğu, ötekiler merkez."""
    out: dict[date, dict] = {}
    for k, v in pts.items():
        T, d = v["times"], v["data"]
        t, mm = d["temperature_2m"], d["precipitation"]
        a = {"mm": np.nan_to_num(mm), "t": t, "rh": rh_from_dewpoint(t, d["dew_point_2m"]), "t850": d["temperature_850hPa"],
             "wd850": d.get("wind_direction_850hPa", np.full_like(t, np.nan)), "ws850": d.get("wind_speed_850hPa", np.full_like(t, np.nan)),
             "sst": np.broadcast_to(np.array([sst(x.date()) for x in T]), t.shape)}
        b = biten_gun(v)                                     # koşu değişen gece yarısında faz, birikimin geldiği koşudan okunur
        a |= {"t850": b["temperature_850hPa"], "rh": rh_from_dewpoint(b["temperature_2m"], b["dew_point_2m"]), "t": b["temperature_2m"]}
        a |= {k: b.get(ad, a[k]) for k, ad in (("wd850", "wind_direction_850hPa"), ("ws850", "wind_speed_850hPa"))}
        a["once"] = np.column_stack((mm[:, 0], mm[:, :-1]))
        a["sonra"] = np.column_stack((mm[:, 1:], mm[:, -1]))
        for i in v.get("dikis") or ():                       # komşu saat başka koşudansa komşu sayılmaz
            a["once"][:, i + 1:i + 2], a["sonra"][:, i] = np.nan, np.nan
        for key in ("once", "sonra"):
            a[key] = np.where(np.isfinite(a[key]), a[key], a["mm"])
        P = kendi.birlestir([kendi.puan(a)])
        su = np.nan_to_num(a["mm"] * P["kar"] * (P["kar"] >= .5))
        cm, tut = su * _yagan(np.nan_to_num(a["t"])), su * _tutan(np.nan_to_num(a["t"]))
        sulu = np.nan_to_num(a["mm"] * ((P["karma"] >= .5) & (P["kar"] < .5)))
        Y = _day_slices(T, True)                             # yağış damgası biten saatindir: 00:00'daki miktar önceki günündür
        for g, q in _day_slices(T).items():
            y = Y.get(g)
            if y is None or np.isnan(mm[:, y]).mean() > .2 or np.isnan(t[:, q]).mean() > .2:
                continue
            r = out.setdefault(g, {})
            r["cm"] = np.maximum(r.get("cm", 0.0), cm[:, y].sum(1))
            r["tut"] = np.maximum(r.get("tut", 0.0), tut[:, y].sum(1))
            r["mmh"] = np.maximum(r.get("mmh", 0.0), a["mm"][:, y].sum(1))
            if k == MAIN_POINT.key:
                r |= {"mm": a["mm"][:, y].sum(1), "sulu": sulu[:, y].sum(1), "tmin": np.nanmin(t[:, q], 1), "tmax": np.nanmax(t[:, q], 1)}
    return {g: r for g, r in out.items() if "mm" in r}


def kod(p_kar: float, cm: float, p_yag: float, mm: float, sulu: float) -> str:
    """Günün ikonu: kar olasılığı yarıyı geçiyorsa kar, geçmiyorsa yağmur ya da kuru."""
    if p_kar >= .5:
        return f"k{1 + sum(cm >= x for x in KAR_CM)}"
    if p_yag >= .5:
        return "s" if sulu >= .5 else f"y{1 + sum(mm >= x for x in YAGMUR_MM)}"
    return ""


def build(modeller: dict[str, dict[date, dict]], today: date, p_kar: dict[date, float], yari: tuple) -> list[dict]:
    """modeller: {ad: uyeler(...)}; p_kar: raporun kalibre günlük kar olasılığı (yüzdeler her yerde aynı kalsın)."""
    out = []
    for i in range(GUN):
        g = date.fromordinal(today.toordinal() + i)
        R = {n: m[g] for n, m in modeller.items() if g in m}
        if not R or g not in p_kar:
            continue
        pay = agirlik(R, yari)
        w = np.concatenate([np.full(len(r["mm"]), pay[n] / len(r["mm"])) for n, r in R.items()])
        w /= w.sum()
        x = {k: np.concatenate([r[k] for r in R.values()]) for k in ("mm", "mmh", "cm", "tut", "sulu", "tmin", "tmax")}

        def orta(v, q=.5, m=None):                           # ağırlıklı yüzdelik
            m = np.ones(len(v), bool) if m is None else m
            if not m.any():
                return 0.0
            o = np.argsort(v[m])
            c = np.cumsum(w[m][o])
            return float(v[m][o][min(np.searchsorted(c, q * c[-1]), m.sum() - 1)])
        kar, yag = x["cm"] >= 1, x["mmh"] >= 1               # ikisi de "dört noktanın en az birinde": yüzdeler aynı yeri anlatsın
        p, pk = float(w[yag].sum()), float(p_kar[g])
        cm, mm = orta(x["tut"], .5, kar), orta(x["mmh"], .5, yag)
        sf = kod(pk, cm, p, mm, float(w[x["sulu"] >= .5].sum()))
        out.append({"d": g.isoformat(), "sf": sf, "p": round(p, 2), "pk": round(pk, 2), "mm": round(mm, 1), "cm": round(cm, 1),
                    "cmu": round(orta(x["tut"], .9, kar), 1), "ks": f"k{1 + sum(cm >= q for q in KAR_CM)}" if kar.any() else None,
                    "lo": round(orta(x["tmin"])), "hi": round(orta(x["tmax"]))})
    return out
