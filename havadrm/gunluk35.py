"""35 günlük analizin günlük kaydı (deneme, 7A): girdiyi toplar, günde tek rapor yazar, deneysel geçmişi taşır.

Kendiliğinden çalışmaz: yalnız `python -m havadrm uygulama --parca kar --gunluk35 KLASÖR` verilince, sabah raporunun hesapladığı değerlerden kurulur. Yeni istek
göndermez, haber üretmez, uygulama belgelerine yazmaz. Yeni zamanlanmış görev yoktur; saat sabah raporununkidir (08.41 İstanbul, `HAVADRM_GUNLUK35_SAAT` ile değişir).

KLASÖR/
  rapor/2026-12-27.json   günün tek raporu; tamamlandığının tek ölçüsü bu dosyadır
  rapor/2026-12-27.txt    aynı analizden telefon metni
  girdi/2026-12-27.json   raporun kurulduğu sayılar: yarım kalırsa ağ olmadan yeniden denenir
  gecmis.json             gün başına bir satır; yarınki karşılaştırma yalnız buna bakar. Geçici makinede çalışırken taşınması yeterli olan tek dosya
  gecmis.onceki.json      gecmis.json'ın bir önceki sağlam hâli
  yeniden/                sonradan kurulan raporlar aynı düzende burada durur; canlı geçmişe karışmaz, canlı rapor bunlarla karşılaştırılmaz

Geçmişin taşınması (kapalı gelir): `--gunluk35-gecmis DOSYA` önceki makineden gelen kaydı yükler; sonuçtaki `gunluk35.belge` saklanacak dosyadır. Ayrıntı: README.
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import logging
import os
import zlib
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .analysis import aile, analiz35, buyuk, sistem_takip
from .config import TZ, now_local, simdi
from .sources import arsiv

log = logging.getLogger(__name__)
SAAT = "08:41"                     # sabah raporunun kayıtlı saati (İstanbul)
SAKLA = 60                         # geçmişte tutulan gün
SERI = 5                           # gün: bundan eski satırların günlük model değerleri atılır, olay ve tarih bilgisi kalır
BELGE_SINIR = 250_000             # bayt; uygulama deposu bir belgede en çok 256 KiB (262.144) kabul eder
BELGE = "gunluk35/gecmis"          # taşınan kaydın uygulama deposundaki yeri; yalnız sabah görevi bilerek yazarsa oluşur
ARSIV = {"gefs16": "gfs05", "ifs_ens": "ecmwf_ifs025"}


def saat() -> str:
    return os.environ.get("HAVADRM_GUNLUK35_SAAT") or SAAT


# --- girdi -------------------------------------------------------------------------------------------

def _say(p, n) -> list | None:
    """Pay ve üye sayısı → [kaç üye, geçerli üye]; ölçülmemişse None. Sıfır geçerli bir sonuçtur."""
    return None if p is None or not n else [round(p * n), n]


def _uye(kayit: dict, alan: str):
    v = kayit.get(alan)
    return None if v is None or v != v else float(v)


def urunler(ham: dict, bugun: date) -> dict:
    """Her modelin her gün için üye sayıları. Bir hesap o modelde yapılmıyorsa `alan` içinde yer almaz; yapılıp o güne ulaşmıyorsa gün eksik kalır."""
    KAR = {"soguma": "p_cold", "yagis": "p_precip", "birlikte": "p_soguk_yagis", "kuzeyli": "p_ne_flow", "deniz": "p_sea_effect", "kar": "p_snow", "birikme": "p_accum"}
    BIRIKEN = {"yagis", "birlikte", "kar", "birikme"}              # saati eksik günde bu göstergelerin günlük payı yazılmaz; gösteren üyeler `uyeler`de durur
    out = {}
    for kod, (ad, *_) in analiz35.URUN.items():
        G: dict[str, dict] = {}

        def yaz(d, **k):
            if 0 <= (d - bugun).days <= analiz35.UFUK:
                G.setdefault(str(d), {}).update({a: v for a, v in k.items() if v is not None})
        for d, r in (ham.get("kar") or {}).get(ad, {}).items():
            q = r.get("t850_q")
            yaz(d, **{k: _say(_uye(r, a), r.get("members")) for k, a in KAR.items() if k not in BIRIKEN or r.get("saat", 24) >= 24}, t850=round(float(q[2]), 1) if q and q[2] == q[2] else None,
                kar_nokta={k: _say(v, r.get("members")) for k, v in r["p_snow_point"].items()} if r.get("p_snow_point") and r.get("saat", 24) >= 24 else None,
                islak=round(w, 1) if (w := _uye(r, "tw_min_mean")) is not None else None)          # merkezde günün en düşük ıslak termometresi, üye ortalaması
        toplam = {}
        for d, r in (ham.get("gecis") or {}).get(ad, {}).items():
            n, n2, toplam[d] = r["kapsam"]
            yaz(d, gecis=_say(_uye(r, "p_gate"), n), balkan_kapi=_say(_uye(r, "p_nw"), n), kirim_kapi=_say(_uye(r, "p_ne"), n), sira=_say(_uye(r, "p_reach_ist"), n2),
                balkan_t=_uye(r, "balkan_t850"), kirim_t=_uye(r, "kirim_t850"))
        for d, r in (ham.get("blok") or {}).get(ad, {}).items():
            yaz(d, blok=_say(_uye(r, "p_block"), r["members"]))
        for d, r in (ham.get("desen") or {}).get(ad, {}).items():
            n = toplam.get(d)
            for k, a in (("oluk", "p_trough"), ("sirt", "p_ridge")):
                p = _uye(r, a)
                if n and p is not None and abs(p * n - round(p * n)) < 1e-6:       # pay üye sayısına bölünmüyorsa sayı uydurulmaz
                    yaz(d, **{k: _say(p, n)})
        if G:
            out[kod] = {"alan": {k: 1 for r in G.values() for k in r}, "gun": dict(sorted(G.items()))}
    return out


def _bit(x) -> str:
    """[üye] doğru/yanlış → onaltılık sayı; en sağdaki bit listenin ilk üyesi."""
    return format(sum(1 << i for i, v in enumerate(x) if v), "x")


def uyeler(ham: dict, bugun: date) -> dict:
    """Üye üye sonuçlar: bir üyenin dönem içinde kaç gün gösterdiği ancak böyle sayılabilir. Bit sırası yalnız kendi satırında anlamlıdır.

    ist: dört İstanbul noktasının günlük sonucu; kapi: geçiş ve 6–48 saat sonra soğumaya bağlandığı günler. İki küme ayrı okunur ve ayrı süzülür: üyeleri
    yalnız aynı ürün ve aynı koşuda, kaynağın üye numarasıyla (`no`, `analiz35.numaralar`) eşlenir. Numarası olmayan satır başka kümeye bağlanmaz.
    kosu: o günün üyelerinin koşusu (None: bilinmiyor). ek: koşu değişen yeri tek koşudan veren günler, aynı biçimde."""
    out = {}
    ufukta = lambda d: 0 <= (d - bugun).days <= analiz35.UFUK
    for kod, (ad, *_) in analiz35.URUN.items():
        no = lambda r, u: {"no": analiz35.numara_yaz(r["_no"])} if r.get("_no") is not None and len(r["_no"]) == len(u["gecerli"]) else {}
        ist = lambda X: dict(sorted((str(d), {"n": len(u["gecerli"]), "saat": r["saat"], "kosu": r.get("kosu")} | no(r, u) | {k: {q: _bit(x) for q, x in v.items()} if isinstance(v, dict) else _bit(v) for k, v in u.items()})
                                    for d, r in X.items() if ufukta(d) and (u := r.get("_uye"))))
        kapi = lambda X: dict(sorted((str(d), {"n": len(u["gecerli"]), "kosu": r.get("kosu")} | no(r, u) | {k: _bit(u[k]) for k in ("gecerli", "ist_tam", "nw", "ne")}
                                      | {"hedef": {str(h): {k: _bit(v) for k, v in x.items()} for h, x in u["hedef"].items()}, "hedef_tam": {str(h): _bit(v) for h, v in u["hedef_tam"].items()}})
                                     for d, r in X.items() if ufukta(d) and (u := r.get("_uye"))))
        I, K = ist((ham.get("kar") or {}).get(ad, {})), kapi((ham.get("gecis") or {}).get(ad, {}))
        if I or K:
            out[kod] = {"ist": I, "kapi": K, "ek": [{"ist": ist(X)} for X in (ham.get("kar_ek") or {}).get(ad, [])] + [{"kapi": kapi(X)} for X in (ham.get("gecis_ek") or {}).get(ad, [])]}
    return out


def buyuk_olcek(ham: dict, bugun: date) -> dict:
    """Büyük ölçekli göstergelerin üye değerleri (`analysis.buyuk`): kaynak üye numarası ve koşusuyla, doğal yönünde, normalden sapma olarak.

    hareket: 35 günlük GEFS 00 UTC koşusu, ortalamaya inmeden önceki dizi. desen: bölgesel ızgaranın günlük ortalaması; aynı koşu `hareket`te varsa yazılmaz.
    tm: Tibaldi–Molteni blokajı. Yalnız GRIB arşivinden okunan modeller: üye numarasının iki okumada aynı üyeyi gösterdiği orada sınandı."""
    out = {}
    ufukta = lambda d: 0 <= (d - bugun).days <= analiz35.UFUK
    for kod, model in ARSIV.items():
        if not arsiv.koken(model):
            continue
        no = lambda r: {"n": len(r["no"]), "no": analiz35.numara_yaz(r["no"]), "kosu": r["kosu"]}
        deger = lambda x: {k: [buyuk.yaz(k, buyuk.ISARET[k][3] * float(v)) for v in a] for k, a in x.items() if k in buyuk.ISARET}
        h = ham.get("hareket_uye") if kod == "gefs16" else None
        B = {"hareket": no(h) | {"gun": {str(d): deger(x) for d, x in h["gun"].items() if ufukta(d)}}} if h else {}
        if X := {str(d): no(r) | {"d": deger(r["d"])} for d, r in (ham.get("desen_uye") or {}).get(model, {}).items() if ufukta(d) and not (h and r["kosu"] == h["kosu"])}:
            B["desen"] = X
        if X := {str(d): no(r) | {k: _bit(r[k]) for k in ("gecerli", "blok")} for d, r in (ham.get("blok_uye") or {}).get(model, {}).items() if ufukta(d)}:
            B["tm"] = X
        if B:
            out[kod] = B
    return out


def pencereler(pen: dict | None) -> dict | None:
    """Son 35 günlük koşunun kayan pencereleri: takip kaydının hangisiyle eşleştiği, hangisiyle eşleşmediği bundan gösterilir."""
    if not pen:
        return None
    P = [w | {"c": date.fromisoformat(w["c"]) if isinstance(w["c"], str) else w["c"]} for w in pen["P"]]
    A = sistem_takip.adaylar(P)
    return {"kosu": str(pen["kosu"]), "puan": {str(w["c"]): aile.toplam(w) for w in P}, "aday": [{"c": str(w["c"]), "puan": aile.toplam(w), "z": [None if x is None else round(float(x), 3) for x in w["z"]]} for w in A]}


def _saatler(L: list[dict], kesim: datetime) -> list[dict]:
    """Saat sabitlenerek kurulan raporda "şimdi indirildi" diyen kaynak gerçekte sabitlenen anı yazar; o an uydurma olurdu, boş bırakılır."""
    if not (os.environ.get("HAVADRM_SIMDI") or os.environ.get("HAVADRM_GUNLUK35_NOT")):
        return [dict(r) for r in L]
    k = kesim.isoformat(timespec="minutes")
    return [r | {"indirme": None, "indirme_not": "saat sabitlenerek kuruldu, gerçek indirme saati kaydedilmedi"} if r.get("indirme") == k else dict(r) for r in L]


def girdi(ham: dict, docs: dict, partial: bool, hatalar: list[str]) -> dict:
    """Hesaplanmış değerlerden analizin girdisi: yalnız sayı ve metin, yeniden okunabilir JSON."""
    rep, snow, hist = ham["rep"], docs["snow"], docs.get("history") or {}
    kesim, bugun = simdi(), now_local().date()
    S = rep.get("series") or {}
    olculen = lambda k: [x for x in S.get(k) or [] if not x.get("forecast")]
    v = olculen("vortex")
    m = (S.get("mjo") or {}).get("observed") if isinstance(S.get("mjo"), dict) else None
    y = (rep.get("karar") or {}).get("yakin")
    har, takip = snow.get("hareket") or {}, hist.get("takip")
    A43 = snow.get("atmosfer43") or []
    ivt = next((c for c in A43 if c["key"] == "ivt"), None)
    return {
        "sema": analiz35.SEMA, "bugun": str(bugun), "kesim": kesim.isoformat(timespec="seconds"), "uretim": now_local().isoformat(timespec="minutes"), "sabah_saati": saat(),
        "eksik_rapor": bool(partial), "yeniden_kurulan": os.environ.get("HAVADRM_GUNLUK35_NOT") or None, "hatalar": list(hatalar),
        "urunler": urunler(ham, bugun), "uyeler": uyeler(ham, bugun), "buyuk": buyuk_olcek(ham, bugun), "koken": {k: x for k, m in ARSIV.items() if (x := arsiv.koken(m))}, "pencereler": pencereler(ham.get("pen")),
        "endeks": {k: {"tahmin": {x["date"]: round(x["v"], 2) for x in S[k].get("forecast") or []}} for k in ("ao", "nao") if S.get(k)},
        "mjo": m and {"gun": m[-1]["date"], "faz": m[-1]["phase"], "genlik": round(m[-1]["amp"], 2)},
        "vorteks": v and {"gun": v[-1]["date"], "u": round(v[-1]["u"], 1), "normal": v[-1]["clim"]} or None,
        "ssw": [{k: s[k] for k in ("start", "end", "pay")} for s in (rep.get("ssw") or {}).get("ihtimal") or [] if s.get("pay") is not None],
        "ec46": [{k: w.get(k) for k in ("start", "end", "p", "base", "z", "t_anom")} for w in rep.get("weeks") or []],
        "hareket": {"kosu": har["kosu"], "haftalar": [{k: w[k] for k in ("start", "end", "ad", "duzey", "puan")} | {"isaret": [{k: i[k] for k in ("k", "p", "hep", "g")} for i in w["isaret"]]}
                                                      for w in har["haftalar"]]} if har.get("haftalar") else None,
        "jet": [w["jet"] for w in (snow.get("erken") or {}).get("weeks", []) if w.get("jet")],
        "takip": takip and {"kosu": takip.get("kosu"), "olay": takip["olay"]},
        "pencere": y and {k: y[k] for k in ("start", "end", "uye")} | {"modeller": [{"gfs": "gefs16", "ecmwf": "ifs_ens"}.get(k, k) for k in y.get("m") or {}]},
        "profil": [{k: p[k] for k in ("t", "ad", "text")} for p in snow.get("profil") or []],
        "sst": rep.get("sst") and {"sst": rep["sst"]["sst"], "source": rep["sst"]["source"], "yedek": bool(rep["sst"].get("yedek"))},
        "ivt": ivt and {"blok": [{"start": b["start"], "end": b["end"], "value": b["peak"]["value"]} for b in ivt.get("blocks") or []], "eksik": ivt.get("error")},
        "aylik": [{"key": c["key"], "name": c["name"], "text": c.get("text") or "", "valid": (c.get("values") or {}).get("valid", "")[:10] or None, "value": (c.get("values") or {}).get("value"),
                   "unit": (c.get("values") or {}).get("unit"), "eksik": None if c.get("values") else c.get("error") or "veri yok"} for c in A43 if c["key"] != "ivt"],
        "kaynaklar": _saatler(snow.get("kaynaklar") or [], kesim),
    }


# --- dosya -------------------------------------------------------------------------------------------

def _yaz(p: Path, metin: str) -> None:
    """Önce yan dosya, sonra tek adımda yerine: yarıda kesilen yazma eski dosyayı bozmaz."""
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".yarim")
    with open(t, "w", encoding="utf-8") as f:
        f.write(metin)
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, p)


_json = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _oku(p: Path):
    """Bozuk dosya silinmez, yanına ayrılır ve yok sayılır."""
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:
        os.replace(p, p.with_name(p.name + ".bozuk"))
        log.warning("%s okunamadı, .bozuk adıyla ayrıldı", p)
        return None


@contextmanager
def _kilit(k: Path):
    """Klasörde aynı anda tek yazan. Süreç ölürse kilidi işletim sistemi bırakır; bayat kilit dosyası kalmaz."""
    k.mkdir(parents=True, exist_ok=True)
    with open(k / ".kilit", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def kok(klasor: str | Path, yeniden) -> Path:
    """Sonradan kurulan rapor kendi klasöründe durur: canlı günün yerini almaz, canlı geçmişe girmez."""
    return Path(klasor) / "yeniden" if yeniden else Path(klasor)


def _yol(k: Path, gun: str, uz: str = "json") -> Path:
    return k / "rapor" / f"{gun}.{uz}"


def rapor(klasor: str | Path, gun: str) -> dict | None:
    """O günün raporu; dosyanın içindeki gün adıyla uyuşmuyorsa rapor yok sayılır."""
    A = _oku(_yol(Path(klasor), gun))
    return A if A and A.get("gun") == gun and A.get("sema") == analiz35.SEMA else None


def _yalin(x):
    """Depodan dönen belgeyle aynı kalan biçim: uygulama deposu alanların sırasını değiştirir, 1.0 ile 1'i ayırmaz."""
    if isinstance(x, dict):
        return {k: _yalin(x[k]) for k in sorted(x)}
    if isinstance(x, list):
        return [_yalin(v) for v in x]
    return int(x) if isinstance(x, float) and x.is_integer() else x


_ozet = lambda L: hashlib.sha256(_json(_yalin(L)).encode()).hexdigest()[:16]


def _saglam(H) -> dict[str, dict] | None:
    """Kayıt belgesinin satırları; özeti tutmayan, sürümü farklı ya da biçimi bozuk belge None. Yarım yazılmış kayıt geçmiş sayılmaz."""
    if not isinstance(H, dict) or H.get("sema") != analiz35.SEMA or not isinstance(H.get("satirlar"), list) or H.get("ozet") != _ozet(H["satirlar"]):
        return None
    try:
        return {r["gun"]: _ac(r) for r in H["satirlar"]}
    except (ValueError, TypeError, zlib.error):                # model değerleri açılamıyor
        return None


_sik = lambda x: {"z": base64.b64encode(zlib.compress(_json(x).encode(), 9)).decode()}


def _gevset(x: dict) -> dict:
    d = zlib.decompressobj()
    if not isinstance(x, dict):
        raise ValueError("geçmiş dilimi sözlük olmalı")
    if set(x) != {"z"}:
        return x
    ham = d.decompress(base64.b64decode(x["z"], validate=True), (8 << 20) + 1)
    if not d.eof or d.unused_data or d.unconsumed_tail or len(ham) > (8 << 20):
        raise ValueError("eksik, ekli veya sınırı aşan geçmiş dilimi")
    veri = json.loads(ham)
    if not isinstance(veri, dict):
        raise ValueError("geçmiş dilimi sözlük olmalı")
    return veri


def _paket(r: dict) -> dict:
    """Üye dilimi ve model değerleri dosyada kayıpsız sıkıştırılmış durur: iki tam günün üye dilimi düz yazılınca tek başına belge sınırını aşıyor."""
    return r | {k: _sik(r[k]) for k in ("revizyon35", "urunler") if isinstance(r.get(k), dict) and r[k] and set(r[k]) != {"z"}}


def _ac(r: dict) -> dict:
    """`_paket`in tersi. Açılamayan üye dilimi yok sayılır; satırın geri kalanı kullanılır."""
    r = r | ({"urunler": _gevset(r["urunler"])} if r.get("urunler") else {})
    if "revizyon35" not in r:
        return r
    try:
        X = _gevset(r["revizyon35"])
        if all(isinstance(X[k], t) for k, t in (("bugun", str), ("kesim", str), ("uyeler", dict), ("koken", dict), ("buyuk", dict), ("kaynaklar", list)) if k in X):
            return r | {"revizyon35": X}
    except (ValueError, TypeError, zlib.error):
        pass
    log.warning("%s gününün üye dilimi açılamadı; o günle ayrıntılı karşılaştırma yapılmaz", r.get("gun"))
    return {k: v for k, v in r.items() if k != "revizyon35"}


def _sigdir(L: list[dict]) -> list[dict]:
    """Belge sınıra sığana kadar yarının karşılaştırmasının okumadığı veri bırakılır: önce eski günlerin model değerleri, sonra dünkü üye dilimi, en son en eski günler."""
    boy = lambda: len(_json({"sema": analiz35.SEMA, "ozet": "0" * 16, "satirlar": L}).encode())
    adim = [lambda: [r | {"urunler": {}} for r in L[:-2]] + L[-2:], lambda: [{k: v for k, v in r.items() if k != "revizyon35"} for r in L[:-1]] + L[-1:]]
    while (b := boy()) > BELGE_SINIR and (adim or len(L) > 2):
        L = adim.pop(0)() if adim else L[1:]
        log.warning("35 günlük geçmiş kaydı %d bayt, sınır %d; eski ayrıntı bırakıldı", b, BELGE_SINIR)
    return L


def _satirlar(k: Path) -> dict[str, dict]:
    for ad in ("gecmis.json", "gecmis.onceki.json"):          # son kayıt okunamazsa bir önceki sağlam kayıt
        p = k / ad
        H = _oku(p)
        if (S := _saglam(H)) is not None:
            return S
        if H is not None:
            os.replace(p, p.with_name(p.name + ".bozuk"))
            log.warning("%s tutarsız, .bozuk adıyla ayrıldı", p)
    return {}


def _sakla(k: Path, S: dict[str, dict]) -> None:
    son = max(S)
    L = [r if (date.fromisoformat(son) - date.fromisoformat(d)).days <= SERI else r | {"urunler": {}} for d, r in sorted(S.items())[-SAKLA:]]
    # Yeni karşılaştırma için son iki gündeki ham üye dilimleri yeterli.
    L = [r if (date.fromisoformat(son) - date.fromisoformat(r["gun"])).days <= 1
         else {k: v for k, v in r.items() if k != "revizyon35"} for r in L]
    L = _sigdir([_paket(r) for r in L])
    p = k / "gecmis.json"
    if p.exists() and _saglam(json.loads(p.read_text(encoding="utf-8"))):          # _satirlar bozuk dosyayı zaten ayırdı
        _yaz(k / "gecmis.onceki.json", p.read_text(encoding="utf-8"))
    _yaz(p, _json({"sema": analiz35.SEMA, "ozet": _ozet(L), "satirlar": L}))


def _ertesi(k: Path, A: dict) -> dict:
    """Taşınan geçmişe ekle. Raporun satır ve karar alanları değişmez."""
    if (A.get("gelisim") or {}).get("revizyon35"):
        from .analysis import revizyon35
        G = _oku(k / "girdi" / f"{A['gun']}.json")
        if (isinstance(G, dict) and G.get("bugun") == A["gun"] and G.get("kesim") == A["kesim"]
                and G.get("uyeler") and G.get("kaynaklar") and G.get("sema")):
            return A["satir"] | {"revizyon35": revizyon35.sakla(G)}
    return A["satir"]


def gecmis(klasor: str | Path) -> dict[str, dict]:
    """{gün: satır}. Geçmiş dosyası yoksa ya da bozulmuşsa eldeki raporlardan yeniden kurulur."""
    k = Path(klasor)
    S = _satirlar(k)
    for p in sorted((k / "rapor").glob("????-??-??.json")):
        if p.stem not in S and (A := rapor(k, p.stem)):
            S[p.stem] = _ertesi(k, A)
    return S


def _gecmise(k: Path, A: dict) -> None:
    _sakla(k, gecmis(k) | {A["gun"]: _ertesi(k, A)})


def _tamamla(k: Path, A: dict) -> None:
    """Rapor dosyası yazıldıktan sonra kesilen adımlar: metin ve geçmiş satırı rapordan yeniden çıkar."""
    p, m = _yol(k, A["gun"], "txt"), analiz35.metin(A)
    if not p.exists() or p.read_text(encoding="utf-8") != m:
        _yaz(p, m)
    if _satirlar(k).get(A["gun"]) != _ertesi(k, A):              # rapor klasöründe durması yetmez, taşınan dosyada da olmalı
        _gecmise(k, A)


# --- geçmişin makineden makineye taşınması ------------------------------------------------------------

def geri_yukle(klasor: str | Path, dosya: str | Path) -> dict:
    """Önceki çalıştırmanın kaydını klasöre alır. dosya: kaydın kendisi ya da depo dökümü (satır başına {"id", "data": kayıt}).

    → {"hal": "yüklendi" | "boş" | "okunamadı", "gun": [günler], "neden"}. Boş döküm kaydın henüz başlamadığını söyler. Okunamayan kayıt ne kullanılır ne üzerine yazılır:
    o çalıştırma saklanacak belge vermez (`belge`), depodaki son sağlam kayıt yerinde kalır."""
    k = Path(klasor)
    try:
        metin = Path(dosya).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return {"hal": "okunamadı", "gun": [], "neden": f"geçmiş dosyası okunamadı: {type(e).__name__}"}
    try:
        L = [json.loads(x) for x in metin.splitlines() if x.strip()]
        L = [x["data"] if isinstance(x, dict) and isinstance(x.get("data"), dict) else x for x in L if not isinstance(x, dict) or x.get("id") in (None, BELGE.split("/")[1])]
    except ValueError:
        return {"hal": "okunamadı", "gun": [], "neden": "geçmiş dosyası bozuk"}
    if not L:
        return {"hal": "boş", "gun": [], "neden": "saklanmış kayıt yok"}
    X = [_saglam(x) for x in L]
    if len(X) != 1 or X[0] is None:
        return {"hal": "okunamadı", "gun": [], "neden": "geçmiş kaydı tutarsız ya da başka sürümle yazılmış"}
    with _kilit(k) as acik:
        if not acik:
            return {"hal": "okunamadı", "gun": [], "neden": "klasör başka çalıştırmanın elinde"}
        yerel = _satirlar(k)
        S = dict(yerel)
        for d, r in X[0].items():                             # aynı gün iki yerde varsa tam olan, ikisi de tamsa önce saklanmış olan kalır
            if d not in S or r["tam"] or not S[d]["tam"]:
                S[d] = r
        if S and S != yerel:
            _sakla(k, S)
    return {"hal": "yüklendi", "gun": sorted(X[0]), "neden": ""}


def belge(klasor: str | Path, yukleme: dict | None) -> dict | None:
    """Saklanacak kayıt: {path, file_path, bytes}. Taşıma istenmediyse ya da önceki kayıt okunamadıysa None: eldeki tek günle eski kaydın üzerine yazılmasın."""
    p = Path(klasor) / "gecmis.json"
    if not yukleme or yukleme["hal"] == "okunamadı" or not p.exists():
        return None
    if p.stat().st_size > BELGE_SINIR:
        log.warning("Geçmiş aktarım sınırını aşıyor. Dosya yerelde korundu.")
        return None
    return {"path": BELGE, "file_path": str(p.resolve()), "bytes": p.stat().st_size}


# --- günde tek rapor ---------------------------------------------------------------------------------

def hazir(klasor: str | Path, gun: str) -> bool:
    A = rapor(klasor, gun)
    return bool(A and A["tam"])


def uret(klasor: str | Path, G: dict) -> dict:
    """Girdinin gününe tek rapor. Tam rapor varsa dokunulmaz; eksik rapor yalnız tam bir girdiyle, aynı dosyada tamamlanır."""
    k, gun = kok(klasor, G.get("yeniden_kurulan")), G["bugun"]
    if G["sema"] not in analiz35.OKUNAN:
        raise ValueError(f"girdi sürümü farklı: {G['sema']}")
    if str(datetime.fromisoformat(G["kesim"]).astimezone(ZoneInfo(TZ)).date()) != gun:
        raise ValueError("girdinin günü veri kesiminin İstanbul gününden farklı")
    with _kilit(k) as acik:
        if not acik:
            return {"durum": "başka çalıştırma sürüyor", "gun": gun, "dosya": None}
        eski = rapor(k, gun)
        if eski and eski["tam"]:
            _tamamla(k, eski)
            return {"durum": "bugünün raporu zaten var", "gun": gun, "dosya": str(_yol(k, gun))}
        H = gecmis(k)
        if not eski and H.get(gun, {}).get("tam"):             # taşınan kayıtta bugün var: rapor başka makinede tamamlandı, ikincisi yazılmaz
            return {"durum": "bugünün raporu başka çalıştırmada tamamlandı", "gun": gun, "dosya": None}
        dun = H.get(str(date.fromisoformat(gun) - timedelta(1)))
        A = json.loads(_json(analiz35.analiz(G, dun, sum(d < gun for d in H))))
        if eski and not A["tam"]:
            _tamamla(k, eski)
            return {"durum": "eksik rapor korundu", "gun": gun, "dosya": str(_yol(k, gun))}
        _yaz(k / "girdi" / f"{gun}.json", _json(G))
        _yaz(_yol(k, gun), json.dumps(A, ensure_ascii=False, indent=1, allow_nan=False))
        _tamamla(k, A)
        return {"durum": "eksik rapor tamamlandı" if eski else "yazıldı" if A["tam"] else "eksik yazıldı", "gun": gun, "dosya": str(_yol(k, gun))}


def gunun_raporu(klasor: str, ham: dict, docs: dict, partial: bool, hatalar: list[str], tasinan: str | None = None) -> dict:
    """Uygulama verisi üretildikten sonra çağrılır; ne olursa olsun o üretimi etkilemez. tasinan: önceki çalıştırmadan gelen kayıt (kapalıysa None)."""
    y = None
    if tasinan:
        try:
            y = geri_yukle(klasor, tasinan)
        except Exception as e:  # noqa: BLE001
            y = {"hal": "okunamadı", "gun": [], "neden": f"{type(e).__name__}: {e}"}
    r = _gunun(klasor, ham, docs, partial, hatalar)
    return r if y is None else r | {"tasima": y, "belge": belge(klasor, y)}


def _gunun(klasor: str, ham: dict, docs: dict, partial: bool, hatalar: list[str]) -> dict:
    gun = str(now_local().date())
    try:
        klasor = str(kok(klasor, os.environ.get("HAVADRM_GUNLUK35_NOT")))
        if hazir(klasor, gun):
            return uret_hazir(klasor, gun)
        if f"{now_local():%H:%M}" < saat():
            return {"durum": f"sabah saati ({saat()} İstanbul) gelmedi", "gun": gun, "dosya": None}
        if "rep" not in ham or "snow" not in docs:
            return {"durum": "kar raporu üretilemedi, önceki raporlar duruyor", "gun": gun, "dosya": None}
        from .app_data import _nan_to_none
        G = _nan_to_none(girdi(ham, docs, partial, hatalar))
        return uret(Path(klasor).parent if G["yeniden_kurulan"] else klasor, G)
    except Exception as e:  # noqa: BLE001  deneme raporunun hatası asıl raporu düşürmesin
        log.warning("35 günlük analiz yazılamadı: %s", e, exc_info=True)
        return {"durum": f"hata: {type(e).__name__}: {e}", "gun": gun, "dosya": None}


def uret_hazir(klasor: str, gun: str) -> dict:
    with _kilit(Path(klasor)) as acik:
        if acik:
            _tamamla(Path(klasor), rapor(klasor, gun))
    return {"durum": "bugünün raporu zaten var", "gun": gun, "dosya": str(_yol(Path(klasor), gun))}


def bugunun(klasor: str | Path) -> str:
    """Bugünün metni. Bugün rapor yoksa eskisi bugünün tarihiyle gösterilmez; en son raporun günü söylenir."""
    gun = str(now_local().date())
    if A := rapor(klasor, gun):
        return analiz35.metin(A)
    son = max(gecmis(klasor), default=None)
    return f"{gun} raporu yok." + (f" En son rapor {son} gününe ait." if son else " Kayıtlı rapor da yok.")


def komut(klasor: str, dosya: str | None) -> str:
    if not dosya:
        return bugunun(klasor)
    G = json.loads(Path(dosya).read_text(encoding="utf-8"))
    r = uret(klasor, G)
    A = rapor(kok(klasor, G.get("yeniden_kurulan")), r["gun"])
    return f"[{r['durum']}] {r['dosya'] or ''}\n\n" + (analiz35.metin(A) if A else "")
