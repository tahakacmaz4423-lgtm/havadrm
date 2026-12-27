"""Soğuğun yolu: model üyeleri önümüzdeki 14 günde soğuğun nereden gelip nereye gittiğine göre kümelenir.

Topluluk ortalaması yolları birbirine karıştırır: üyelerin üçte biri Kırım'dan, üçte biri Balkanlar'dan gelse ortalama "belirsiz" der.
Her üye tek bir gruba girer. İstanbul'a kar soğuğu inen üyelerde yol, ilk inişten 6–48 saat önce açılan kapıdır; inmeyenlerde kapının hiç
açılıp açılmadığıdır. Kapı geçişi `tasinim.py` ile aynıdır: soğuk, yön ve hız aynı üyede, aynı noktada, aynı saatte. Yalnız soğuk sayılır; yağış ayrı konudur (Takvim ve Diyagram).
"""
from __future__ import annotations

from collections import Counter
from datetime import date

import numpy as np

from . import outbreak as ob, tasinim
from ..config import TZ, today_local
from ..sources import ensemble

GUN = 14
AD = {"kirim": "Kırım üzerinden İstanbul'a", "balkan": "Balkanlar üzerinden İstanbul'a", "diger": "Başka yoldan İstanbul'a",
      "belirsiz": "İstanbul'a iniyor, yolu ölçülemiyor",
      "kacti": "Soğuk yola çıkıyor, İstanbul'a inmiyor", "yok": "Kapılar kapalı kalıyor"}
INEN = ("kirim", "balkan", "diger", "belirsiz")
YER = {"doğu": "çoğunda doğuya, Ankara tarafına kayıyor", "batı": "çoğunda Balkanlar'da kalıyor", "kuzey": "çoğunda Karadeniz'in kuzeyinde kalıyor"}


def uyeler(a: dict, bugun: date) -> list[tuple[str, str | None, date | None]]:
    """[(grup, kaçtıysa nereye, İstanbul'a iniş günü)] her üye için bir kayıt; `a`: tasinim.anlar çıktısı. İstanbul'un ya da kapıların verisi
    anların beşte birinden çoğunda eksik üye hiçbir gruba yazılmaz: eksik veri "kapılar kapalı" demek değildir.
    Bir üyenin yolu tek koşudan izlenir: günler ayrı koşulardansa en çok anı veren koşu kullanılır, başlangıcı bilinmeyen koşu kullanılmaz."""
    I = [i for i, t in enumerate(a["times"]) if 0 <= (t.date() - bugun).days <= GUN]
    kod = a.get("kosu", np.zeros(len(a["times"]), int))
    sayi = Counter(int(kod[i]) for i in I if kod[i] >= 0)
    if not sayi:
        return []
    tek = sayi.most_common(1)[0][0]
    I = [i for i in I if kod[i] == tek]
    ne, nw, ist, ank = a["ne"], a["nw"], a["ist"], a["ank"]
    out = []
    for u in range(ist.shape[0]):
        if not I or min(a["tam"][u, I].mean(), a["tam_ist"][u, I].mean()) < .8:
            continue
        i = next((i for i in I if ist[u, i]), None)
        if i is not None:
            o = slice(max(0, i - tasinim.PENCERE), i)
            ayni = kod[o] == tek
            x, y = int((ne[u, o] & ayni).sum()), int((nw[u, o] & ayni).sum())
            bilinir = i >= tasinim.PENCERE and ayni.all() and a["tam"][u, o].all()          # önceki 48 saat koşunun başlangıcını aşıyorsa "başka yol" denemez
            out.append(("kirim" if x and x >= y else "balkan" if y else "diger" if bilinir else "belirsiz", None, a["times"][i].date()))
        elif (x := ne[u, I].any()) | (y := nw[u, I].any()):
            out.append(("kacti", "doğu" if ank[u, I].any() else "kuzey" if x and not y else "batı", None))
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
    in_ = sum(pay[g] for g in INEN)
    topla = sum(len(v) for v in M.values())
    inen = sum(x[0] in INEN for v in M.values() for x in v)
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
            a = tasinim.anlar(ensemble.load(kod, points=ob.PTS, forecast_days=n, variables=ob.VARS, six_hourly=True, tz=TZ))
        except Exception:  # noqa: BLE001 — alınamayan model zaten "Soğuk hava boşalması" hatasıyla bildirildi
            continue
        if a and (v := uyeler(a, today_local())):
            M[ad] = v
    return ozet(M) if M else None
