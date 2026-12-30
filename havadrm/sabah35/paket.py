"""Günün harita klasörünü telefonun okuyacağı küçük belgelere dizer (7L).

  python -m havadrm.sabah35.paket KLASÖR ÇIKTI --surum 20261230-0541

KLASÖR: harita araçlarının yazdığı gün klasörü (katalog.json, paketler, olgu/yz/yj/ye/senaryo.json). Değiştirilmez.
ÇIKTI: veritabanındaki yollarla aynı düzen: gunluk35/harita/<sürüm>/00.json … ve gunluk35/isaret.json (akış `uretim`, `onceki`, `adim` ekler ve en son yazar), ayrıca paket_olcum.json (ürün başına bayt; veritabanına yazılmaz).

Alanlar seyrek ızgarada saklanır, telefonda düzgün ara değerle açılır (`harita_paket`, biçim 2). Merkez, iz ve jet olguları tam alandan hesaplanmış hâliyle taşınır; burada yalnız haritası olmayan saatlerin satırları atılır.
Bütçe: önem sırasıyla bloklar alınır (blok: bir alanın günlük kareleri ya da 12 saatlik ara kareleri); sığmayan blok nedeniyle birlikte katalogun `eksik` listesine yazılır. Gruplama: birlikte bakılan alanlar aynı belgede, uzun olanlar zamana göre bölünür; bir harita anı 1–3 belge okur.
"""
from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import re
import shutil
import sys
import time
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

for _x in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):                     # küçük matris çarpımları: iş parçacığı açmak ortak makinede 20 kat yavaşlatıyor
    os.environ.setdefault(_x, "1")

from ..analysis import harita_paket as hp                                  # noqa: E402

SEMA = 1
BELGE = 224_000                                                            # bayt: tek belgenin üst sınırı; dördü bir yazma çağrısına sığar
ADET = 60
BUTCE = 12_000_000
TABAN = "gunluk35/harita/{}/"
META = ("katalog", "olgu", "yz", "yj", "ye", "senaryo")
MODEL = ("ifs", "gfs", "aifs")                                             # eşit önemdeki bloklar bu sırayla alınır
YER_YOK = "Günlük harita paketi doldu, bu katman bu sabah alınmadı"
HEPSI = 10_000                                                              # ara saati ayrılmayan ürün: bütün kareleri birlikte alınır ya da düşer
ARA_YOK = "Günlük harita paketi doldu, ara saatler bu sabah alınmadı"
OKUNMADI = "Paket dosyası okunamadı"


@dataclass(frozen=True)
class Kural:
    """Bir alanın pakete giriş biçimi. nicem: değerin yuvarlandığı adım; once: önem (küçük olan önce alınır); ara: 12 saatlik karelerin son saati ve önemi; seyrek: kaynak 0,5° ise 1°'ye, 1° ise 1,5°'ye iner."""
    obek: str
    nicem: float
    once: int
    ara: tuple[int, int] = (0, 0)
    seyrek: bool = True
    sifir: bool = False                                                    # eksiye inmez
    zaman: bool = False                                                    # birikimli: kareler farkıyla saklanır


GENIS = {
    "msl": Kural("ana", .2, 0, (240, 3)), "t850": Kural("ana", .4, 0, (240, 3)), "z500": Kural("ana", 4, 0, (240, 3)), "blok": Kural("ana", 1, 0, (240, 3), False),
    "t2": Kural("yer", .4, 1, (120, 6)), "tp": Kural("yagis", .2, 1, (120, 6), sifir=True, zaman=True), "sf": Kural("yagis", .2, 1, (120, 6), sifir=True, zaman=True), "kar": Kural("yer", 1, 2, seyrek=False, sifir=True),
    "u250": Kural("ust", 2, 2), "v250": Kural("ust", 2, 2), "z250": Kural("ust", 4, 2), "t500": Kural("ust", .4, 2),
    "u850": Kural("alt", 1, 2), "v850": Kural("alt", 1, 2), "dt": Kural("deniz", .4, 7), "sst": Kural("deniz", .2, 3),
    "r700": Kural("nem", 4, 4, sifir=True), "ivt": Kural("nem", 10, 4, sifir=True), "cape": Kural("nem", 50, 4, sifir=True), "z1000": Kural("alt", 4, 4), "yas2": Kural("yer", .4, 4),
    "sifir": Kural("nem", 100, 5, sifir=True), "z700": Kural("nem", 4, 4), "u10": Kural("yer", 1, 7), "v10": Kural("yer", 1, 7), "w700": Kural("dinamik", .1, 8), "pv300": Kural("dinamik", .2, 8), "u300": Kural("dinamik", 2, 9), "v300": Kural("dinamik", 2, 9),
}
# Türkiye çevresi: arazinin belirlediği alanlar 0,25° kalır, düzgün alanlar 0,5° saklanır
YAKIN = {
    "msl": Kural("ana", .2, 0, (240, 3)), "t850": Kural("ana", .4, 0, (240, 3)),
    "t2": Kural("yer", .4, 1, (120, 6), False), "tp": Kural("yagis", .2, 1, (120, 6), False, True, True), "sf": Kural("yagis", .2, 1, (120, 6), False, True, True), "kar": Kural("yer", 1, 2, (0, 0), False, True),
    "deniz": Kural("deniz", 1, 1, (0, 0), False), "u10": Kural("yer", 1, 2, (120, 6)), "v10": Kural("yer", 1, 2, (120, 6)), "u850": Kural("alt", 1, 2), "v850": Kural("alt", 1, 2),
    "dt": Kural("deniz", .4, 3, (0, 0), False), "sst": Kural("deniz", .2, 3, (0, 0), False), "yas2": Kural("yer", .4, 4),
}
# normalden farklar, yayılımlar, paylar ve üye ortalamaları: alan → nicem. Alan düzgün olduğundan kaba nicem eş çizgileri titretir
DUZGUN = {"msl": .2, "msln": .2, "msls": .2, "mslb": .04, "t850": .2, "t850n": .1, "t850s": .2, "t850b": .04, "z500": 2, "z500n": 2, "z500s": 2, "z500b": .04, "blokp": 1, "yagn": 2, "t2mn": .1, "tpn": .2, "blok": 1, "z300": 8, "t500": .4}
IKLIM = {"msl": (.2, 0, (240, 3)), "t850": (.2, 0, (240, 3)), "z500": (4, 0, (240, 3)), "t2": (.4, 0, (120, 6)), "t500": (.4, 2, (0, 0)), "z250": (4, 2, (0, 0)), "sst": (.2, 3, (0, 0))}


def kural(urun: str, alan: str, iz: str, tur: str | None) -> tuple[Kural, str, int, int] | None:
    """→ (kural, hedef ızgara, bol, kat); günlük pakete girmeyen alan için None."""
    if tur == "tek":
        r = (YAKIN if iz == "y" else GENIS).get(alan)
        if r is None:
            return None
        if iz == "y":
            return r, "y", 2 if r.seyrek else 1, 1
        return (r, "k", 1, 2) if r.seyrek and iz in "gk" else (r, iz, 1, 1)
    if urun == "iklim":
        if alan not in IKLIM or iz == "y" and alan != "sst":
            return None
        r = Kural("iklim", *IKLIM[alan])
        return (r, "y", 1, 1) if iz == "y" else (r, "k", 1, 2) if iz == "g" else (r, "c", 2, 2) if iz == "c" and alan[0] in "zm" else (r, iz, 1, 1)
    if tur == "topluluk" and alan not in ("msl", "msls", "z500", "z500s", "t850", "t850s", "blok") or alan not in DUZGUN and not re.fullmatch(r"[a-z]+\d*[nsb]?", alan):
        return None
    obek, once = "hepsi", 1
    if urun in ("yz", "yj", "yzg"):
        obek = "yz-ek" if alan[-1] == "s" or alan in ("blokp", "yagn") else "yz"
    elif urun == "yzb":
        once = 4
    elif urun.endswith("-uye"):                                            # örnek tek üye: günlük model haritalarından sonra gelir
        once = 5
    elif urun.startswith("ye-"):
        once = 4 if re.search(r"-\d{4}$", urun) else 1
    yayilim = urun in ("yz", "yj") and alan[-1] == "s"
    if urun in ("yz", "yj"):
        nicem = {"z500": 1, "z500n": 1, "msl": .1, "msln": .1}.get(alan)
    else:
        nicem = {"msl": .2, "msln": .2, "z500n": 2, "t850n": .2}.get(alan) if urun.startswith("ye-") else None
    r = Kural(obek, nicem or DUZGUN.get(alan) or 2 * hp.olcek(alan), once, (0, 0) if tur == "topluluk" else (HEPSI, once), sifir=alan[-1] == "s" or alan in ("blokp", "yagn"))
    return (r, iz, 1, 1) if alan == "blok" or iz not in "kb" else (r, "c", 1 + yayilim, 3) if iz == "k" else (r, "b", 1, 4)


def ailesi(urun: str) -> str:
    """Aynı ekranda karşılaştırılan ürünler: adayın önceki koşuları, bir sistemin senaryoları, iki yapay zekâ tahmini."""
    if urun.startswith("ye-yol-"):
        return "ye-yol"
    if re.match(r"(s|ay|dg)-", urun):
        return "s-" + urun.split("-")[1]
    if re.match(r"(yz|yj)-", urun):
        return "yz-kume"
    if m := re.fullmatch(r"ye-(.+)-\d{4}", urun):                          # önceki koşular adayın bugünkü haritasından ayrı durur; iki küçük topak belgeleri daha iyi doldurur
        return "ye-" + m[1] + " önceki"
    return "yz" if urun in ("yz", "yj") else "hafta" if urun in ("geh", "ech", "iklimh", "ec46") else urun


# --- kodlama ---------------------------------------------------------------------------------------------

class Katman:
    """Bir ürünün bir alanının bir ızgarası: kodlanmış kareler, kare başına bayt, seçilen saatler."""

    def __init__(self, ad: str, r: Kural, K: hp.Kodlu, kaynak_iz: str):
        self.ad, self.urun, self.alan, self.r, self.K, self.kaynak_iz = ad, *ad.split("/"), r, K, kaynak_iz
        self.boy = [self._boy(i) for i in range(len(K.saat))]
        self.sec: set[int] = set()
        self.kayit: dict | None = None                                     # burada üretilen alanın katalog kaydı
        self.es: Katman | None = None                                      # aynı kareleri taşıyan katman: yj'nin yz ile bir olduğu günler ikinci kez yazılmaz

    def _boy(self, i: int) -> int:
        j = max(0, i - 1) if self.K.bayrak & hp.ZAMAN else i
        q = self.K.q[i] - self.K.q[j] if j < i else self.K.q[i]
        z = zlib.compressobj(6, zlib.DEFLATED, 15, 9, zlib.Z_FILTERED)
        m = 0 if self.K.maske is None or i and self.K.maske[i] is self.K.maske[i - 1] else 600
        return (len(z.compress(hp.kare_kodla(q)) + z.flush()) + m) * 5 // 4 + 4

    @property
    def iz(self) -> str:
        return self.K.iz

    def blok(self, i: int) -> int | None:
        """i. karenin önemi; kural dışındaysa None."""
        s, r = self.K.saat[i], self.r
        if self.alan == "sst":
            return r.once if i == 0 else None
        return r.once if s % 24 == 0 or len(self.K.saat) == 1 or r.ara[0] == HEPSI else r.ara[1] if s % 12 == 0 and s <= r.ara[0] else None


def _katman(a: tuple) -> tuple[str, str, Katman | None, str | None]:
    klasor, ad, iz, r, hedef, bol, kat, x = a
    try:
        saat, v = hp.oku(klasor, ad, iz, {"alan": {ad: x}})
        bak = Katman.blok
        sahte = Katman.__new__(Katman)
        sahte.alan, sahte.r, sahte.K = ad.split("/")[1], r, hp.Kodlu(iz, saat, [], 1, 1, 1, 0, None)
        ix = [i for i in range(len(saat)) if bak(sahte, i) is not None]    # hiç alınmayacak saat kodlanmaz
        carpan = max(1, min(255, round(r.nicem / x["olcek"])))
        K = hp.kodla([saat[i] for i in ix], v[ix], iz, hedef, x["olcek"], x.get("ekle", 0), bol, kat, carpan, r.sifir, r.zaman)
        return ad, iz, Katman(ad, r, K, iz), None
    except (OSError, ValueError, KeyError, IndexError) as e:
        return ad, iz, None, f"{type(e).__name__}: {e}"


NORMAL = "yenorm"                                                         # erken takip haritalarının ortak normali: mutlak alan telefonda normal + fark olarak bulunur, her koşu için ayrıca yazılmaz


def ortak_normal(klasor: Path, kat: dict) -> tuple[dict, dict[str, Katman]]:
    """Erken takip ürünlerinde mutlak alan − fark, aynı saat için bütün ürünlerde aynıysa (yuvarlama payı içinde) tek ürün olarak çıkarılır. → (mutlak alanları çıkarılmış katalog, {alan: katman}). Aynı değilse mutlak alanlar kalır."""
    N: dict[str, Katman] = {}
    for a, q in (("t850", .2), ("z500", 2), ("msl", .2)):
        ad = [x for x in kat["alan"] if x.startswith("ye-") and x.endswith(f"/{a}")]
        H, o = defaultdict(list), 0.
        try:
            for x in ad:
                s, m = hp.oku(klasor, x, "b", kat)
                t, n = hp.oku(klasor, x + "n", "b", kat)
                if s != t:
                    raise ValueError("saatler farklı")
                o = max(o, kat["alan"][x]["olcek"] + kat["alan"][x + "n"]["olcek"])
                for h, y, z in zip(s, m, n):
                    H[h].append(y - z)
        except (OSError, ValueError, KeyError):
            continue
        if not H or any(hp.np.ptp(hp.np.array(v), 0).max() > o + 1e-6 for v in H.values()):
            continue
        saat = sorted(H)
        olc = kat["alan"][ad[0]]["olcek"]
        K = hp.kodla(saat, hp.np.stack([hp.np.mean(H[h], 0) for h in saat]), "b", "b", olc, 0, 1, 4, round(q / olc))
        N[a] = Katman(f"{NORMAL}/{a}", Kural("iklim", q, 1, (HEPSI, 1)), K, "b")
        N[a].kayit = {"olcek": olc, "ekle": 0, "kaynak": "ERA5, 1991–2020 ortalaması; erken takip haritalarının normali", "donem": "1991–2020"}
    if N:
        kat = kat | {"alan": {x: v for x, v in kat["alan"].items() if not (x.startswith("ye-") and x.split("/")[1] in N)},
                     "urun": kat["urun"] | {NORMAL: {"ad": "ERA5 normali, erken takip", "kurum": "Copernicus / ECMWF", "tur": "iklim"}}}
    return kat, N


def kodla(klasor: Path, kat: dict, isci: int = 2) -> tuple[list[Katman], dict[str, list[str]], list[dict]]:
    """→ (katmanlar, pakete hiç girmeyen alanlar, okunamayanlar)."""
    is_, disarda = [], defaultdict(list)
    for ad, x in kat["alan"].items():
        urun, alan = ad.split("/")
        izler = [iz for iz in hp.IZGARA if iz in x]
        R = {iz: k for iz in izler if (k := kural(urun, alan, iz, kat["urun"].get(urun, {}).get("tur")))}
        if not R:
            disarda[urun].append(alan)
        is_ += [(str(klasor), ad, iz, *k, x) for iz, k in R.items()]
    if isci > 1 and len(is_) > 40:
        with ProcessPoolExecutor(isci) as h:
            S = list(h.map(_katman, is_, chunksize=8))
    else:
        S = [_katman(a) for a in is_]
    hata = [{"urun": ad.split("/")[0], "alan": ad.split("/")[1], "neden": OKUNMADI, "ayrinti": e} for ad, _, k, e in S if k is None]
    L = [k for *_, k, _ in S if k is not None and k.K.saat]
    yz = {(k.alan, k.iz): k for k in L if k.urun == "yz"}
    for k in L:
        if k.urun == "yj" and (e := yz.get((k.alan, k.iz))) and e.K.saat == k.K.saat and e.K.bayrak == k.K.bayrak and e.K.carpan == k.K.carpan:
            k.es = e
    return L, dict(disarda), hata


def ayni(k: Katman, i: int) -> bool:
    """yj karesi yz karesinin aynısı mı."""
    e = k.es
    return e is not None and i in e.sec and (e.K.q[i] == k.K.q[i]).all() and (k.K.maske is None and e.K.maske is None or k.K.maske is not None and e.K.maske is not None and (k.K.maske[i] == e.K.maske[i]).all())


# --- seçim -----------------------------------------------------------------------------------------------

def bloklar(L: list[Katman]) -> list[tuple[tuple, Katman, list[int]]]:
    """Önem sırasıyla (sıra anahtarı, katman, kareler)."""
    B = []
    for k in L:
        Q = defaultdict(list)
        for i in range(len(k.K.saat)):
            gun = k.K.saat[i] % 24 == 0 or k.r.ara[0] == HEPSI
            Q[k.blok(i), gun].append(i)
        for (once, gun), ix in Q.items():
            B.append(((once, not gun, MODEL.index(k.urun) if k.urun in MODEL else -1, k.r.obek, k.urun, k.alan, k.iz), k, ix))
    return sorted(B, key=lambda x: x[0])


def sec(L: list[Katman], sinir: int) -> list[tuple[Katman, list[int]]]:
    """Sınıra sığan blokları alır → alınamayanlar. Bir modelin bir öbeği aynı önemde birlikte alınır ya da birlikte düşer: haritanın yarısı gelmez."""
    for k in L:
        k.sec = set()
    G = defaultdict(list)
    for a, k, ix in bloklar(L):
        G[a[:5]].append((k, ix))
    dusen, top = [], 0
    for a in sorted(G):
        t = 0
        for k, ix in G[a]:
            k.sec |= set(ix)
            t += sum(k.boy[i] for i in ix if not ayni(k, i))
        if top + t > sinir:                                                # büyük bir öbek sığmayınca kalan yere daha küçüğü girebilir
            for k, ix in G[a]:
                k.sec -= set(ix)
            dusen += G[a]
        else:
            top += t
    genis = {(k.urun, k.alan): k for k in L if k.iz != "y"}
    for k in L:                                                            # yakın kare, geniş haritanın çizelgesinde yoksa açılamaz; geniş alan hiç alınmadıysa Türkiye haritası kendi başına durur
        if k.iz == "y" and (g := genis.get((k.urun, k.alan))) and g.sec:
            S = {g.K.saat[i] for i in g.sec}
            k.sec = {i for i in k.sec if k.K.saat[i] in S}
    return dusen


# --- belgelere dizme -------------------------------------------------------------------------------------

@dataclass(eq=False)
class Parca:
    """Tek paket: katmanın [i, j) karesi. i..j ardışık seçilmiş karelerdir (seçilen saatler içinde)."""
    k: Katman
    ix: list[int]
    p: dict | None = None
    boy: int = 0
    belge: str = ""
    sira: int = 0

    def yap(self, bellek: dict) -> int:
        K, a = self.k.K, (id(self.k), *self.ix)
        if a in bellek:
            self.p, self.boy = bellek[a]
            return self.boy
        alt = hp.Kodlu(K.iz, [K.saat[i] for i in self.ix], [K.q[i] for i in self.ix], K.bol, K.kat, K.carpan, K.bayrak, None if K.maske is None else [K.maske[i] for i in self.ix])
        self.p = alt.paket()
        self.boy = len(json.dumps(self.p, separators=(",", ":")))
        bellek[a] = self.p, self.boy
        return self.boy


def parcala(L: list[Katman], ic: int) -> tuple[list[tuple[str, list[Parca]]], dict]:
    """→ ([(aile, birlikte duracak parçalar)], {(ürün, alan, ızgara): [Parca, …]}). Bir öbek `ic` baytı aşarsa saat saat doldurularak bölünür; yani bir an tek belgede kalır."""
    O = defaultdict(list)
    for k in L:
        if k.sec:
            O[ailesi(k.urun), k.r.obek].append(k)
    topak, kayit = [], defaultdict(list)
    for (aile, _), KS in sorted(O.items()):
        saat = sorted({k.K.saat[i] for k in KS for i in k.sec})
        yer = {id(k): {k.K.saat[i]: i for i in sorted(k.sec)} for k in KS}
        D, t = [[]], 0
        for s in saat:
            b = sum(k.boy[i] + (0 if len(D[-1]) else 60) for k in KS if (i := yer[id(k)].get(s)) is not None and not ayni(k, i))
            if D[-1] and t + b > ic:
                D.append([])
                t = 0
            D[-1].append(s)
            t += b
        for S in D:
            P, eski = [], {}
            for k in sorted(KS, key=lambda k: (k.urun == "yj", k.urun, k.alan, k.iz)):
                ix = [i for s in S if (i := yer[id(k)].get(s)) is not None]
                if not ix:
                    continue
                es = next((e for e in KS if e.es is k), None) if k.es is None else k    # yz ile yj aynı yerlerden bölünür
                kes = [ayni(es, i) if es else False for i in ix]
                bas = 0
                for j in range(1, len(ix) + 1):
                    if j < len(ix) and kes[j] == kes[bas]:
                        continue
                    if k.es is not None and kes[bas]:
                        q = eski[k.alan, k.iz, tuple(ix[bas:j])]
                    else:
                        q = Parca(k, ix[bas:j])
                        P.append(q)
                        eski[k.alan, k.iz, tuple(ix[bas:j])] = q
                    kayit[k.urun, k.alan, k.iz].append(q)
                    bas = j
            if P:
                topak.append((aile, P))
    return topak, kayit


def _zarf(surum: str) -> int:
    return len(json.dumps({"sema": SEMA, "surum": surum, "tur": "paket", "L": []}, separators=(",", ":")))


def yerlestir(topak: list[tuple[str, list[Parca]]], surum: str, bellek: dict) -> list[list[Parca]]:
    """Topakları belgelere yerleştirir: büyükten küçüğe, önce aynı ailenin belgesine, sonra en az boşluk kalan belgeye."""
    ic = BELGE - _zarf(surum)
    T = []
    for aile, P in topak:
        t = 0
        L = []
        for p in P:
            b = p.yap(bellek) + 1
            if b > ic:
                raise ValueError(f"{p.k.ad}.{p.k.iz}: tek paket {b} bayt")
            if t + b > ic:                                                 # kestirim az çıktıysa topak burada bölünür
                T.append((t, aile, L))
                t, L = 0, []
            t += b
            L.append(p)
        T.append((t, aile, L))
    D: list[list] = []                                                     # [dolu bayt, aileler, parçalar]
    for t, aile, P in sorted(T, key=lambda x: (-x[0], x[1])):
        U = [d for d in D if d[0] + t <= ic]
        d = min(U, key=lambda d: (not any(aile.split()[0] == x.split()[0] for x in d[1]), ic - d[0] - t), default=None)
        if d is None:
            D.append(d := [0, set(), []])
        d[0] += t
        d[1].add(aile)
        d[2] += P
    return [d[2] for d in D]


def _metin(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def metalar(ad_: list[tuple[str, object]], surum: str) -> list[tuple[str, dict]]:
    """[(ad, belge)]: JSON → deflate → base85, sığmayan birkaç belgeye bölünür."""
    out = []
    n = BELGE - 200
    for ad, x in ad_:
        z = base64.b85encode(hp.deflate(_metin(x).encode("utf-8"))).decode()
        out += [(ad, {"sema": SEMA, "surum": surum, "tur": "meta", "z": z[i:i + n]}) for i in range(0, len(z), n)]
    return out


# --- olgu ve katalog -------------------------------------------------------------------------------------

def olgu_sade(o: dict, L: list[Katman]) -> dict:
    """Haritası pakette olmayan saatlerin merkez, jet ve blokaj satırları atılır; kalan sayılar değişmez."""
    S = defaultdict(set)
    for k in L:
        S[k.urun].update(k.K.saat[i] for i in k.sec)
    o = copy.deepcopy(o)
    suz = lambda u, x: {h: v for h, v in x.items() if not re.fullmatch(r"-?\d+", h) or int(h) in S[u]}
    for a in ("jet", "blok"):
        for u, x in (o.get(a) or {}).items():
            if isinstance(x, dict):
                o[a][u] = suz(u, x)
    for u, X in (o.get("merkez") or {}).items():
        for a, x in X.items():
            if isinstance(x, dict):
                X[a] = suz(u, x)
    return o


def katalog(kat: dict, L: list[Katman], kayit: dict, dusen: list, disarda: dict, hata: list, surum: str) -> dict:
    alan = {}
    for k in L:
        P = kayit.get((k.urun, k.alan, k.iz))
        if not P:
            continue
        x = alan.setdefault(k.ad, k.kayit or {a: v for a, v in kat["alan"][k.ad].items() if a not in hp.IZGARA})
        x[k.iz] = {"saat": [k.K.saat[i] for p in P for i in p.ix], "p": [[len(p.ix), p.belge, p.boy, p.sira] for p in P]} | ({"d": hp.IZGARA[k.iz]["d"] * k.K.bol} if k.K.bol > 1 else {})
    eksik = [x for x in kat.get("eksik", []) if f"{x['urun']}/{x['alan']}" not in alan or "saat" in x]
    D = defaultdict(set)
    for k, ix in dusen:
        D[k.ad].update(k.K.saat[i] for i in ix)
    for ad, S in sorted(D.items()):
        u, a = ad.split("/")
        izler = [v["saat"] for iz, v in alan.get(ad, {}).items() if iz in hp.IZGARA]
        S -= {s for v in izler for s in v}
        eksik += [{"urun": u, "alan": a, "neden": ARA_YOK, "saat": sorted(S), "yer": True}] if izler and S else [] if izler else [{"urun": u, "alan": a, "neden": YER_YOK, "yer": True}]
    eksik += [{a: v for a, v in x.items() if a != "ayrinti"} for x in hata if f"{x['urun']}/{x['alan']}" not in alan]
    dolu = {ad.split("/")[0] for ad in alan}
    return {a: v for a, v in kat.items() if a != "olcum"} | {"surum": surum, "izgara": hp.IZGARA, "urun": {u: x for u, x in kat["urun"].items() if u in dolu or x.get("tur") not in ("ye", "yz")}, "alan": alan, "eksik": eksik, "alinmayan": {u: sorted(a) for u, a in sorted(disarda.items())}}


# --- iş --------------------------------------------------------------------------------------------------

def paketle(klasor, surum: str, butce: int = BUTCE, adet: int = ADET, isci: int = 2) -> tuple[dict[str, dict], dict, dict]:
    """→ ({belge adı: içerik}, işaretin bu adımda bilinen alanları, ölçüm)."""
    klasor = Path(klasor)
    if not re.fullmatch(r"[0-9A-Za-z-]{1,40}", surum):
        raise ValueError(f"sürüm adı uygun değil: {surum}")
    kat = hp.katalog_oku(klasor)
    if not kat.get("alan"):
        raise SystemExit(f"{klasor}: katalog yok ya da boş")
    J = {a: json.loads(p.read_text(encoding="utf-8")) for a in META[1:] if (p := klasor / f"{a}.json").exists()}
    kat, N = ortak_normal(klasor, kat)
    L, disarda, hata = kodla(klasor, kat, isci)
    L += N.values()
    sinir, bellek = butce, {}
    for tur in range(40):
        dusen = sec(L, sinir)
        topak, kayit = parcala(L, BELGE - 1500)
        D = yerlestir(topak, surum, bellek)
        olgu = [("olgu", olgu_sade(J["olgu"], L))] if "olgu" in J else []
        diger = [*olgu, *((a, J[a]) for a in META[2:] if a in J)]
        M1 = metalar(diger, surum)
        for no, P in enumerate(D):
            for s, p in enumerate(P):
                p.belge, p.sira = f"{no:02d}", s
        K = katalog(kat, L, kayit, dusen, disarda, hata, surum)
        M = metalar([("katalog", K)], surum) + M1
        B = {f"{no:02d}": {"sema": SEMA, "surum": surum, "tur": "paket", "L": [p.p for p in P]} for no, P in enumerate(D)}
        meta: dict[str, list[str]] = {}
        for a, x in M:
            ad = f"{len(B):02d}"
            B[ad] = x
            meta.setdefault(a, []).append(ad)
        boy = {a: len(_metin(x).encode("utf-8")) for a, x in B.items()}
        top = sum(boy.values())
        if not tur:                                                        # tek kare kestirimi, karelerin birlikte sıkışmış gerçek boyuna göre düzeltilir
            for k in L:
                if P := kayit.get((k.urun, k.alan, k.iz)):
                    f = sum(p.boy + 1 for p in P) / sum(k.boy[i] + 60 / len(p.ix) for p in P for i in p.ix)
                    k.boy = [b * f for b in k.boy]
            continue
        if len(B) <= adet and top <= butce:
            break
        fazla = max(top - butce, (len(B) - adet) * BELGE // 2)
        sinir = min(sinir, sum(k.boy[i] for k in L for i in k.sec if not ayni(k, i))) - max(fazla // 2, 25_000)
        if sinir <= 0:
            raise SystemExit("harita bütçesi meta belgelere bile yetmiyor")
    else:
        raise SystemExit("haritalar bütçeye sığdırılamadı")
    if max(boy.values()) > BELGE:
        raise SystemExit(f"belge sınırı aşıldı: {max(boy, key=boy.get)}")
    isaret = {"sema": SEMA, "gun": kat["gun"], "surum": surum, "kesim": kat.get("kesim"), "taban": TABAN.format(surum), "n": len(B), "bayt": top, "meta": meta}
    U = defaultdict(int)
    for P in D:
        for p in P:
            U[p.k.urun if not p.k.urun.startswith("ye-") else "ye-*", p.k.r.obek, p.k.iz] += p.boy
    olcum = {"n": len(B), "bayt": top, "urun": {"/".join(a): b for a, b in sorted(U.items())}, "meta": {a: sum(boy[x] for x in b) for a, b in meta.items()}, "belge": boy, "eksik": [x for x in K["eksik"] if x.get("yer")], "okunamayan": hata,
             "duzen": {f"{no:02d}": sorted({f"{p.k.ad}.{p.k.iz}" for p in P}) for no, P in enumerate(D)}}
    return B, isaret, olcum


def yaz(klasor, cikti, surum: str, **k) -> dict:
    """Belgeleri çıktı klasörüne yazar; önceki çalışmanın aynı klasördeki harita belgeleri silinir. → ölçüm"""
    t = time.monotonic()
    B, isaret, olcum = paketle(klasor, surum, **k)
    cikti = Path(cikti)
    kok = cikti / "gunluk35" / "harita"
    shutil.rmtree(kok, ignore_errors=True)
    (kok / surum).mkdir(parents=True)
    for ad, x in B.items():
        (kok / surum / f"{ad}.json").write_text(_metin(x), encoding="utf-8")
    olcum["sn"] = round(time.monotonic() - t, 1)
    for p, x in ((cikti / "gunluk35" / "isaret.json", isaret), (cikti / "paket_olcum.json", olcum)):
        y = p.with_suffix(".yarim")
        y.write_text(_metin(x), encoding="utf-8")
        os.replace(y, p)
    return olcum


def ac(cikti, ad: str, iz: str) -> tuple[list, "hp.np.ndarray", dict]:
    """Yazılmış belgelerden bir alanı geri okur: (saatler, görünen ızgaradaki değerler, o ızgara). Denetim içindir."""
    cikti = Path(cikti) / "gunluk35"
    isaret = json.loads((cikti / "isaret.json").read_text(encoding="utf-8"))
    d = cikti / "harita" / isaret["surum"]
    belge = lambda n: json.loads((d / f"{n}.json").read_text(encoding="utf-8"))
    K = meta(belge, isaret, "katalog")
    x = K["alan"][ad]
    P = [belge(b)["L"][s] for _, b, _, s in x[iz]["p"]]
    v = hp.np.concatenate([hp.coz(p, x["olcek"], x.get("ekle", 0)) for p in P])
    kat = (v.shape[2] - 1) // (hp.IZGARA[iz]["nx"] - 1)
    return x[iz]["saat"], v, hp.gorunen(hp.IZGARA[iz], kat)


def meta(belge, isaret: dict, ad: str) -> dict:
    """Bölünmüş meta belgeyi birleştirir."""
    return json.loads(zlib.decompress(base64.b85decode("".join(belge(n)["z"] for n in isaret["meta"][ad]))))


def main(argv=None) -> int:
    a = argparse.ArgumentParser(prog="havadrm.sabah35.paket", description="Günün harita klasörünü uygulama belgelerine dizer")
    a.add_argument("klasor")
    a.add_argument("cikti")
    a.add_argument("--surum", required=True, help="kesimin YYYYAAGG-SSDD hâli")
    a.add_argument("--butce", type=int, default=BUTCE, help="bayt")
    a.add_argument("--adet", type=int, default=ADET)
    a.add_argument("--isci", type=int, default=2)
    a = a.parse_args(argv)
    o = yaz(a.klasor, a.cikti, a.surum, butce=a.butce, adet=a.adet, isci=a.isci)
    print(f"{o['n']} belge, {o['bayt'] / 1e6:.2f} MB, en büyüğü {max(o['belge'].values()) / 1e3:.0f} KB, {o['sn']} sn; yer yetmeyen {len(o['eksik'])} katman, okunamayan {len(o['okunamayan'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
