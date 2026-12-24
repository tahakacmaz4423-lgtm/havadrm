"""Soğuğun yolu: model üyeleri önümüzdeki 14 günde soğuğun nereden gelip nereye gittiğine göre kümelenir.

Topluluk ortalaması yolları birbirine karıştırır: üyelerin üçte biri Kırım'dan, üçte biri Balkanlar'dan gelse ortalama "belirsiz" der.
Her üye tek bir gruba girer. İstanbul'a kar soğuğu inen üyelerde yol, inişin olduğu ilk günden önceki 2 gün içinde açılan kapıdır;
inmeyenlerde kapının hiç açılıp açılmadığıdır. Yalnız soğuk sayılır; yağış ayrı konudur (Takvim ve Diyagram).
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import numpy as np

from . import outbreak as ob
from .thermo import in_sector
from ..config import TZ, today_local
from ..sources import ensemble

GUN = 14
AD = {"kirim": "Kırım üzerinden İstanbul'a", "balkan": "Balkanlar üzerinden İstanbul'a", "diger": "Başka yoldan İstanbul'a",
      "kacti": "Soğuk yola çıkıyor, İstanbul'a inmiyor", "yok": "Kapılar kapalı kalıyor"}
YER = {"doğu": "çoğunda doğuya, Ankara tarafına kayıyor", "batı": "çoğunda Balkanlar'da kalıyor", "kuzey": "çoğunda Karadeniz'in kuzeyinde kalıyor"}


def uyeler(days: list[date], m: dict, bugun: date) -> list[tuple[str, str | None, date | None]]:
    """[(grup, kaçtıysa nereye, İstanbul'a iniş günü)] her üye için bir kayıt. İstanbul'un ya da kapıların verisi günlerin beşte birinden çoğunda
    eksik üye hiçbir gruba yazılmaz: eksik veri "kapılar kapalı" demek değildir."""
    I = [i for i, d in enumerate(days) if 0 <= (d - bugun).days <= GUN]
    ne = (m["kirim"]["tmin"] <= ob.NE_T850) & in_sector(m["kirim"]["wdir"], ob.NE_SECTOR)
    nw = (m["balkan"]["tmin"] <= ob.NW_T850) & in_sector(m["balkan"]["wdir"], ob.NW_SECTOR)
    ist, ank = m["istanbul"]["tmin"] <= ob.IST_T850, m["ankara"]["tmin"] <= ob.ANK_T850
    tam = np.isfinite(np.stack([m[k]["tmin"][I] for k in ("istanbul", "kirim", "balkan")] + [m[k]["wdir"][I] for k in ("kirim", "balkan")]))
    out = []
    for u in range(ist.shape[1]):
        if not I or tam[..., u].mean(1).min() < .8:
            continue
        i = next((i for i in I if ist[i, u]), None)
        if i is not None:
            o = [j for j in I if 0 <= (days[i] - days[j]).days <= ob.REACH_DAYS]      # sıra numarası değil gerçek tarih farkı
            a, b = (sum(bool(k[j, u]) for j in o) for k in (ne, nw))
            out.append(("kirim" if a and a >= b else "balkan" if b else "diger", None, days[i]))
        elif any(ne[j, u] or nw[j, u] for j in I):
            a, b = (any(k[j, u] for j in I) for k in (ne, nw))
            out.append(("kacti", "doğu" if any(ank[j, u] for j in I) else "kuzey" if a and not b else "batı", None))
        else:
            out.append(("yok", None, None))
    return out


def ozet(M: dict[str, list]) -> dict:
    """{model: üye kayıtları} → uygulamanın çizdiği özet. Modeller eşit ağırlıklıdır: üyesi çok olan model ötekini bastırmasın."""
    pay = {g: float(np.mean([sum(x[0] == g for x in v) / len(v) for v in M.values()])) for g in AD}
    G = []
    for g, ad in AD.items():
        n = {k: sum(x[0] == g for x in v) for k, v in M.items()}
        if not sum(n.values()):
            continue
        r = {"k": g, "ad": ad, "pay": round(pay[g], 2), "n": n}
        gun = sorted(x[2] for v in M.values() for x in v if x[0] == g and x[2])
        if gun:
            r["bas"], r["son"] = (gun[int(q * (len(gun) - 1))].isoformat() for q in (.1, .9))
        if g == "kacti":
            y = Counter(x[1] for v in M.values() for x in v if x[0] == g)
            k, c = y.most_common(1)[0]
            r["not"] = YER[k] if c > .5 * sum(y.values()) else "doğuya, batıya ve kuzeye dağılıyor"
        G.append(r)
    in_ = sum(pay[g] for g in ("kirim", "balkan", "diger"))
    topla = sum(len(v) for v in M.values())
    inen = sum(x[0] in ("kirim", "balkan", "diger") for v in M.values() for x in v)
    yol = max(("kirim", "balkan"), key=pay.get)
    if not inen:
        b = "Hiçbir üyede İstanbul'a kar soğuğu inmiyor"
    elif in_ < .1:
        b = f"{topla} üyeden yalnız {inen} tanesinde kar soğuğu İstanbul'a iniyor"
    else:
        b = f"{topla} üyeden {inen} tanesinde kar soğuğu İstanbul'a iniyor" + (
            f", çoğunlukla {'Kırım' if yol == 'kirim' else 'Balkanlar'} üzerinden" if pay[yol] > .5 * in_ else "; yol belirsiz")
    return {"b": b, "gun": GUN, "uye": {k: len(v) for k, v in M.items()}, "inen": round(in_, 2), "grup": G}


def build(modeller: list[tuple[str, str, int]]) -> dict | None:
    M = {}
    for kod, ad, n in modeller:
        try:
            days, m = ob.member_days(ensemble.load(kod, points=ob.PTS, forecast_days=n, variables=ob.VARS, six_hourly=True, tz=TZ))
        except Exception:  # noqa: BLE001 — alınamayan model zaten "Soğuk hava boşalması" hatasıyla bildirildi
            continue
        if v := uyeler(days, m, today_local()):
            M[ad] = v
    return ozet(M) if M else None
