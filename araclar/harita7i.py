"""Harita paketlerini (7I) üretir: tek koşular (IFS, GFS, AIFS), topluluk ortalamaları, iklim karşılığı, haftalık ortalamalar, olgular ve katalog.

  python -m araclar.harita7i GÜN KESİM ÇIKTI_KLASÖRÜ [--yalniz ifs,gfs,aifs,ecort,geort,iklim,hafta,ec46,olgu]
  python -m araclar.harita7i 2026-12-27 12:40 /yol/harita          → /yol/harita/2026-12-27/
  python -m araclar.harita7i ec46 GÜN ÇIKTI_KLASÖRÜ                var olan gün klasörüne yalnız ECMWF'in 46 günlük haftalık sapmalarını ekler ya da yeniler (ağ yok; girdi: `canli7i indir GÜN ec46`)
  python -m araclar.harita7i kisa GÜN ÇIKTI_KLASÖRÜ                var olan katalogda yedi günden kısa haftaları "eksik" listesine yazar

Elle çalışır. Kesimden (UTC) sonra yayımlanmış dosya kullanılmaz. İnen alanlar .cache/harita7i altında koşu koşu saklanır; ikinci çalıştırma hiçbir şey indirmez. Biçim ve alanlar: `havadrm.analysis.harita_alan`,
`havadrm.analysis.harita_paket`. Katalog her aşamanın sonunda, paketlerden sonra yazılır; başka aracın eklediği ürünlere dokunulmaz. İstekte proje adı ve kişisel bilgi yoktur.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from havadrm.analysis import harita_alan as ha
from havadrm.analysis import harita_paket as hp
from havadrm.sources import harita_kaynak as hk

SIRA = ("iklim", "ifs", "gfs", "aifs", "ecort", "geort", "hafta", "ec46", "olgu")
ACIKLAMA = {"merkez": "[enlem, boylam, değer (hPa; 500 hPa'da m), Y ya da A, iz no (0: izlenmedi), belirginlik]", "iz": "p: [saat, enlem, boylam, hPa]", "jet": "[enlem, boylam, m/s, rüzgârın geldiği yön°]",
            "blok": "en az 4 gün süren ters akış; p: [saat, enlem, boylam, batı ucu, doğu ucu]. Yalnız harita penceresi (koşunun sonuna, en çok 16. güne kadar) ve 91° B–76° D bilinir."}


def _bicim(t: datetime) -> str:
    return f"{t:%Y-%m-%dT%H:%MZ}"


SECIM_SN = 60


def kosular(gun: datetime, kesim: datetime) -> dict[str, dict]:
    """{ürün: {"kosu", "yayin"}}; seçim diske yazılır, sonraki çalıştırma yeniden sormaz. Yanıt vermeyen sunucu öbürünün koşularını bekletmez."""
    p = hk.SAK / f"kosu_{gun:%Y%m%d}_{kesim:%Y%m%d%H%M}.json"
    if p.exists():
        K = json.loads(p.read_text())
    else:
        K, bitis = {}, time.time() + SECIM_SN
        with ThreadPoolExecutor(len(hk.KOSU)) as ex:
            S = list(ex.map(lambda u: hk.kosu_sec(u, gun, kesim, bitis), hk.KOSU))
        for u, x in zip(hk.KOSU, S):
            if x is None:
                print(u, "kesimden önce tamamlanmış koşu yok", flush=True)
                continue
            K[u] = {"kosu": x[0].isoformat(), "yayin": x[1]}
        hk.SAK.mkdir(parents=True, exist_ok=True)
        if len(K) == len(hk.KOSU):
            p.write_text(json.dumps(K))
    return {u: {k: datetime.fromisoformat(v) for k, v in x.items()} for u, x in K.items()}


def _olcum(urun: str, kosu: datetime, s: dict | None = None) -> dict:
    """Koşunun klasöründe biriken indirme ölçümü."""
    p = hk.SAK / f"{urun}_{kosu:%Y%m%d%H}" / "olcum.json"
    o = json.loads(p.read_text()) if p.exists() else {"istek": 0, "bayt": 0, "kisa": 0, "tam": 0, "sn": 0.0}
    if s and s["istek"]:
        o = {k: round(o[k] + s[k], 1) for k in o}
        p.write_text(json.dumps(o))
    return o


def _an(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def ec46(gun: str, kok: Path, kaynak: Path | None = None) -> list[str]:
    """Gün klasöründe yalnız `ec46` ürününü yazar: önce paketler, sonra kilit altında katalog. Kesim katalogdan okunur; aynı girdiyle ikinci çalıştırma hiçbir baytı değiştirmez."""
    from araclar import canli7i as cn
    klasor, p = Path(kok) / gun, Path(kaynak or cn.KOK) / gun / "ec46.npz"
    K = hp.katalog_oku(klasor)
    if not K.get("kesim") or K["gun"] != gun:
        raise SystemExit(f"{klasor}: bu günün katalogu yok; önce harita paketleri üretilmeli")
    if not p.exists():
        raise SystemExit(f"{p} yok; önce: python -m araclar.canli7i indir {gun} ec46")
    try:
        U, A, E = ha.uret_ec46(str(klasor), datetime.fromisoformat(gun).replace(tzinfo=timezone.utc), _an(K["kesim"]), cn.oku(p))
    except ValueError as e:
        raise SystemExit(str(e))
    hp.ekle(klasor, {"ec46": U}, A, E, sil=tuple(a for a in K["alan"] if a.startswith("ec46/") and a not in A))
    print(f"{klasor}: {', '.join(A)}; {len(U['hafta'])} hafta, koşu {U['kosu']}, yayın {U['yayin']}", flush=True)
    return list(A)


def kisa(gun: str, kok: Path) -> int:
    """`gun_sayisi` 7'den az olan model haftaları → katalogun "eksik" satırları; başka kayda dokunulmaz."""
    klasor = Path(kok) / gun
    K, Y = hp.katalog_oku(klasor), []
    for u, x in K.get("urun", {}).items():
        S = {h: n for h, n in enumerate(x.get("gun_sayisi", ())) if 0 < n < 7} if x.get("tur") == "haftalık" else {}
        for ad in [a for a in K["alan"] if S and a.startswith(f"{u}/")]:
            alan = ad.split("/")[1]
            Y += [y for y in K["eksik"] if (y["urun"], y["alan"]) == (u, alan) and not {*y.get("saat", ())} & {*S}] + [{"urun": u, "alan": alan, "neden": ha.hafta_kisa(h, n), "saat": [h]} for h, n in S.items()]
    if any(y not in K["eksik"] for y in Y):
        hp.ekle(klasor, eksik=Y)
    print(f"{klasor}: {len(Y)} satır", flush=True)
    return len(Y)


def main() -> None:
    if sys.argv[1:2] and (is_ := {"ec46": ec46, "kisa": kisa}.get(sys.argv[1])):
        if len(sys.argv) != 4:
            raise SystemExit(f"python -m araclar.harita7i {sys.argv[1]} GÜN ÇIKTI_KLASÖRÜ")
        is_(sys.argv[2], Path(sys.argv[3]))
        return
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("gun")
    a.add_argument("kesim")
    a.add_argument("klasor", type=Path)
    a.add_argument("--yalniz", default=",".join(SIRA))
    a = a.parse_args()
    gun = datetime.fromisoformat(a.gun).replace(tzinfo=timezone.utc)
    kesim = datetime.fromisoformat(a.kesim if "-" in a.kesim else f"{a.gun}T{a.kesim}").replace(tzinfo=timezone.utc)
    sec, klasor, t0 = a.yalniz.split(","), a.klasor / a.gun, time.time()
    if bad := set(sec) - set(SIRA):
        raise SystemExit(f"bilinmeyen: {bad}")
    klasor.mkdir(parents=True, exist_ok=True)
    hk.basla()
    K = kosular(gun, kesim)
    H = [[str(h[0].date()), str(h[-1].date())] for h in ha.hafta_gunleri(gun)]
    kay = lambda u: int((gun - K[u]["kosu"]).total_seconds() // 3600)
    urun = lambda u: ha.AD[u] | {"kosu": _bicim(K[u]["kosu"]), "yayin": _bicim(K[u]["yayin"])}
    hp.ekle(klasor, gun=a.gun, kesim=_bicim(kesim), hafta=H)
    with ProcessPoolExecutor(4, mp_context=get_context("spawn"), initializer=hk.basla) as ex:

        def indir(u, istek):
            s, e = hk.indir(u, K[u]["kosu"], kesim, istek, ex)
            _olcum(u, K[u]["kosu"], s)
            print(f"{time.time() - t0:.0f} sn {u} indirme {s}", "sorun", len(e), sorted({(x[1], x[3]) for x in e})[:6], flush=True)

        def yaz(urunler, F, eksik=()):
            A, E = {}, list(eksik)
            for f in F:
                x = f.result()
                A |= x[0]
                E += x[1]
            for x in E:
                print("  eksik:", x["urun"], x["alan"], x["neden"], flush=True)
            hp.ekle(klasor, urunler, A, E)
            return len(A)

        if "iklim" in sec:
            F = [ex.submit(ha.uret_iklim, str(klasor), gun, x) for x in ha.IKLIM]
            hp.ekle(klasor, {"iklim": {"ad": "ERA5 1990–2019", "kurum": "Copernicus / ECMWF", "tur": "iklim"}}, {k: v for f in F for k, v in f.result().items()})
        F = {}
        for u in [u for u in (*ha.TEK, *ha.TOP) if u in sec and u in K]:           # bir ürün inerken öncekinin alanları hesaplanır: aynı dört süreç boş kalmaz
            tek, ek = u in ha.TEK, (str(klasor), u, K[u]["kosu"], gun)
            indir(u, {k: [s + kay(u) for s in S] for k, S in ha.istek(u, kay(u)).items()})
            if tek:
                indir(u, {("oro", "N"): [0]})                              # yer yüksekliği yalnız koşunun ilk adımında
            F[u] = [ex.submit(ha.uret, *ek, *x) for x in ha._isler(u, kay(u))] if tek else [ex.submit(ha.uret_topluluk, *ek, x) for x in ha.TOP[u]]
        for u in F:
            n = yaz({u: urun(u)}, F[u], [{"urun": u, "alan": b, "neden": n} for b, n in ha.YOK[u].items()])
            print(f"{time.time() - t0:.0f} sn {u}: {n} alan", flush=True)
        if "hafta" in sec:
            S = {u: ha.hafta_saatleri(u, K[u]["kosu"], gun) for u in ha.TOP if u in K}
            for u in S:
                indir(u, {(x, "N" if x == "msl" and u == "ecort" else "S"): [s + kay(u) for T in S[u] for s in T] for x in ha.HAFTA_ALAN})
            F = [ex.submit(ha.uret_hafta, str(klasor), u, K[u]["kosu"], gun, x, S[u]) for u in S for x in ha.HAFTA_ALAN]
            say = {u: [len(T) // 2 for T in S[u]] for u in S}
            AD = {"geort": ("geh", {"tur": "haftalık", "ad": "GEFS haftalık ortalama", "not": "Modelin uzun vadedeki soğuk kayması düzeltilmemiştir."}), "ecort": ("ech", {"tur": "haftalık", "ad": "ECMWF haftalık ortalama"})}
            U = {AD[u][0]: urun(u) | AD[u][1] | {"gun_sayisi": say[u]} for u in AD if u in S}
            if S:                                                          # normal, inen en uzun koşunun günleriyle alınır; bir kurum yoksa öbürü sürer
                u = "geort" if "geort" in S else "ecort"
                F += [ex.submit(ha.uret_hafta, str(klasor), "iklim", None, gun, x, S[u]) for x in ha.HAFTA_ALAN]
                U["iklimh"] = {"ad": "ERA5 1990–2019, haftalık", "kurum": "Copernicus / ECMWF", "tur": "iklim", "gun_sayisi": say[u]}
            yaz(U, F)
        if {"iklim/z500", "iklimh/z500"} & set(hp.katalog_oku(klasor)["alan"]):         # normaller 1991–2020'ye taşınır; ekran motorun döneminden sapmasın
            from araclar import harita_iklim as hi
            if hi.ERA.exists():
                print("normal dönemi:", hi.donem(klasor), flush=True)
            else:
                print("normal dönemi 1990–2019'da kaldı: ERA5 arşivi diskte yok", flush=True)
        if "ec46" in sec:
            try:
                ec46(a.gun, a.klasor)
            except SystemExit as e:                                         # bu ürün olmadan öbürleri sürer; nedeni katalogda durur
                print("ec46 yazılmadı:", e, flush=True)
                hp.ekle(klasor, eksik=[{"urun": "ec46", "alan": x[0], "neden": "kesimden önce yayımlanmış koşu diskte yok"} for x in ha.EC46.values()])
        blok = {}
        for u, f in [(u, ex.submit(ha.uret_blok, str(klasor), u, K[u]["kosu"], gun)) for u in (*ha.TEK, *ha.TOP) if u in sec and u in K]:
            A, E, blok[u] = f.result()
            hp.ekle(klasor, None, A, E)
        print(f"{time.time() - t0:.0f} sn blok", flush=True)
        if "olgu" in sec:
            p = klasor / "olgu.json"
            eski = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            O = {"sema": 1, "aciklama": ACIKLAMA, **{k: eski.get(k, {}) for k in ("merkez", "iz", "jet", "blok")}}
            F = {}
            for u in [u for u in (*ha.TEK, *ha.TOP) if u in K]:                    # bütün ürünlerin kareleri aynı sıraya girer
                k = {"ecort": "ifs", "geort": "gfs"}.get(u, u)
                oro = hk.al(k, K[k]["kosu"], "oro", 0, "N") if k in K else None
                if oro is None:
                    print("  olgu yok: yer yüksekliği inmedi", u, flush=True)
                    continue
                dag = ha.yuksek_arazi(oro / (1 if k == "gfs" else ha.G0), .25)
                F[u] = [ex.submit(ha.olgu_kare, u, K[u]["kosu"], gun, s, dag, dag[::2, ::2]) for s in ha.istek(u, kay(u))["msl", "S" if u == "geort" else "N"] if s <= 384]
            for u, L in F.items():
                R = [f.result() for f in L]
                M = {s: m for s, m, _, _ in R if m is not None}
                if not M:
                    continue
                O["iz"][u] = ha.izle(M)
                yuv = lambda m, b: [*m[:2], round(m[2], b), m[3], m[4], round(m[5], b)]
                O["merkez"][u] = {"msl": {str(s): [yuv(m, 1) for m in L] for s, L in M.items()}, "z500": {str(s): [yuv(m, 0) for m in L] for s, _, L, _ in R if L is not None}}
                if any(j is not None for *_, j in R):
                    O["jet"][u] = {str(s): j for s, *_, j in R if j is not None}
                if u in blok:
                    O["blok"][u] = blok[u]
                print(f"{time.time() - t0:.0f} sn olgu {u}: kare başına {np.mean([len(L) for L in M.values()]):.1f} merkez, {len(O['iz'][u])} iz, {len(O['blok'].get(u, []))} blokaj", flush=True)
            with hp.kilit(klasor):
                hp._atomik(p, json.dumps(O, ensure_ascii=False, separators=(",", ":")))
    U = {u: _olcum(u, K[u]["kosu"]) for u in K}
    L = {u: {"istek": int(o["istek"]), "indirilen_bayt": int(o["bayt"]), "sn": o["sn"]} for u, o in U.items()}
    Kt = hp.ekle(klasor, olcum={**{k: round(sum(x[k] for x in L.values()), 1) for k in ("istek", "indirilen_bayt", "sn")}, "urun": L})
    print(f"{time.time() - t0:.0f} sn bitti: {len(Kt['alan'])} alan, paket {sum(p[2] for x in Kt['alan'].values() for i in hp.IZGARA if i in x for p in x[i]['p']) / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
