"""Bir günün GEFS–IFS kar farkı, kar hesabının hangi yarısından geliyor? Kayıtlı ham veriden okur; ağa çıkmaz, rapora ve karara girmez.

    python araclar/gunluk35_kar_ayrisma.py 2026-11-26 2026-12-02

Kar hesabı modelin kendi karı ile faz tanısının (yağış saatinde 850 hPa ve ıslak termometre eşikleri) ortalamasıdır; burada iki yarı ayrı ayrı sayılır."""
import os
import socket
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))


def main(kesim: str, gun: str) -> None:
    os.environ["HAVADRM_SIMDI"] = f"{kesim}T05:41:00+00:00"

    def kapali(*a, **k):
        raise OSError("ağ kapalı")
    socket.socket.connect = kapali
    from havadrm.analysis import anomali, snow
    from havadrm.sources import arsiv, ensemble
    anomali.points, arsiv.GLOBAL = (lambda: ()), ()               # prova sabahlarının küpleri haritasız kuruldu
    for kod in ("gfs05", "ecmwf_ifs025"):                         # gunluk35_prova.py'nin o sabah için indirdiği küp
        z = np.load(next((KOK / ".cache/gunluk35/onbellek" / kesim).glob(f"arsiv_{kod}_*.npz")))
        arsiv._cube[kod] = (time.time(), {f: tuple(z[f + e] for e in ("_t", "_d", "", "_r")) for f in z.files if f + "_t" in z.files} | {k: z[k] for k in ("parca", "uc", "uye")})
    d = date.fromisoformat(gun)
    for kod, ad, n in (("gfs05", "GEFS", 35), ("ecmwf_ifs025", "ECMWF IFS", 15)):
        P = ensemble.load(kod, forecast_days=n)
        T = next(iter(P.values()))["times"]
        sl = snow._day_slices(T, True)[d]
        enb = lambda f: np.max([f(r["data"])[:, sl].sum(1) for r in P.values()], axis=0)
        kar, faz, oz = enb(snow.member_snow), enb(lambda r: snow.member_snow({k: v for k, v in r.items() if k != "snowfall"})), enb(lambda r: np.nan_to_num(r["snowfall"]))
        # rapordaki tanım: üye hangi noktalarda ≥ 1 cm; yalnız tek noktada kalan üye bütün şehri anlatmaz
        Y = np.array([snow.member_snow(p["data"])[:, sl].sum(1) >= snow.SNOW_EVENT_CM for p in P.values()])
        for i, p in enumerate(P.values()):
            r = p["data"]
            w, y = snow.wet_bulb(r["temperature_2m"], r["dew_point_2m"])[:, sl], r["precipitation"][:, sl]
            v = y.sum(1) >= 1
            print(f"   {ad} {[k for k, q in P.items() if q is p][0]:<10} kar ≥ 1 cm {int((snow.member_snow(r)[:, sl].sum(1) >= 1).sum()):>2}, yağış ≥ 1 mm {int(v.sum()):>2}, yağış saatinde ıslak termometre ortancası {np.median((w * y).sum(1)[v] / y.sum(1)[v]):.2f} °C, "
                  f"850 hPa {np.median((r['temperature_850hPa'][:, sl] * y).sum(1)[v] / y.sum(1)[v]):.1f} °C; yalnız bu noktada {int((Y[i] & (Y.sum(0) == 1)).sum())}, öteki üç noktanın birleşiminde {int(np.delete(Y, i, 0).any(0).sum())} üye")
        m = P[snow.MAIN_POINT.key]["data"]
        tw, yag = snow.wet_bulb(m["temperature_2m"], m["dew_point_2m"])[:, sl], m["precipitation"][:, sl]
        ag = lambda x: float(np.median((x * yag).sum(1)[yag.sum(1) >= 1] / yag.sum(1)[yag.sum(1) >= 1]))
        N = len(kar)
        print(f"{ad}, {N} üye, {d}: ≥ 1 cm — rapordaki kar {int((kar >= 1).sum())}, yalnız faz tanısı {int((faz >= 1).sum())}, yalnız modelin kendi karı {int((oz >= 1).sum())}")
        print(f"   merkez, yağış ağırlıklı üye ortancası (yağış ≥ 1 mm olan {int((yag.sum(1) >= 1).sum())} üye): 850 hPa {ag(m['temperature_850hPa'][:, sl]):.1f} °C, ıslak termometre {ag(tw):.1f} °C, 2 m {ag(m['temperature_2m'][:, sl]):.1f} °C; günlük yağış ortancası {np.median(yag.sum(1)):.1f} mm")


if __name__ == "__main__":
    main(*sys.argv[1:])
