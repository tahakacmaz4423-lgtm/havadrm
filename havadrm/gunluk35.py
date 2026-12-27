"""35 günlük analizin günlük kaydı (deneme, 7A): girdiyi toplar, günde tek rapor yazar, deneysel geçmişi taşır.

Kendiliğinden çalışmaz: yalnız `python -m havadrm uygulama --parca kar --gunluk35 KLASÖR` verilince, sabah raporunun hesapladığı değerlerden kurulur. Yeni istek
göndermez, haber üretmez, uygulama belgelerine yazmaz. Yeni zamanlanmış görev yoktur; saat sabah raporununkidir (08.41 İstanbul, `HAVADRM_GUNLUK35_SAAT` ile değişir).

KLASÖR/
  rapor/2026-12-27.json   günün tek raporu; tamamlandığının tek ölçüsü bu dosyadır
  rapor/2026-12-27.txt    aynı analizden telefon metni
  girdi/2026-12-27.json   raporun kurulduğu sayılar: yarım kalırsa ağ olmadan yeniden denenir
  gecmis.json             gün başına bir satır; yarınki karşılaştırma yalnız buna bakar. Geçici makinede çalışırken taşınması yeterli olan tek dosya
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .analysis import analiz35
from .config import TZ, now_local, simdi

log = logging.getLogger(__name__)
SAAT = "08:41"                     # sabah raporunun kayıtlı saati (İstanbul)
SAKLA = 60                         # geçmişte tutulan gün
SERI = 5                           # gün: bundan eski satırların günlük model değerleri atılır, olay ve tarih bilgisi kalır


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
    out = {}
    for kod, (ad, *_) in analiz35.URUN.items():
        G: dict[str, dict] = {}

        def yaz(d, **k):
            if 0 <= (d - bugun).days <= analiz35.UFUK:
                G.setdefault(str(d), {}).update({a: v for a, v in k.items() if v is not None})
        for d, r in (ham.get("kar") or {}).get(ad, {}).items():
            q = r.get("t850_q")
            yaz(d, **{k: _say(_uye(r, a), r.get("members")) for k, a in KAR.items()}, t850=round(float(q[2]), 1) if q and q[2] == q[2] else None)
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
        "urunler": urunler(ham, bugun),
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
        "kaynaklar": snow.get("kaynaklar") or [],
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


def _yol(k: Path, gun: str, uz: str = "json") -> Path:
    return k / "rapor" / f"{gun}.{uz}"


def rapor(klasor: str | Path, gun: str) -> dict | None:
    """O günün raporu; dosyanın içindeki gün adıyla uyuşmuyorsa rapor yok sayılır."""
    A = _oku(_yol(Path(klasor), gun))
    return A if A and A.get("gun") == gun and A.get("sema") == analiz35.SEMA else None


def _satirlar(k: Path) -> dict[str, dict]:
    H = _oku(k / "gecmis.json")
    return {r["gun"]: r for r in H["satirlar"]} if H and isinstance(H.get("satirlar"), list) else {}


def gecmis(klasor: str | Path) -> dict[str, dict]:
    """{gün: satır}. Geçmiş dosyası yoksa ya da bozulmuşsa eldeki raporlardan yeniden kurulur."""
    k = Path(klasor)
    S = _satirlar(k)
    for p in sorted((k / "rapor").glob("????-??-??.json")):
        if p.stem not in S and (A := rapor(k, p.stem)):
            S[p.stem] = A["satir"]
    return S


def _gecmise(k: Path, A: dict) -> None:
    S = gecmis(k) | {A["gun"]: A["satir"]}
    son = max(S)
    S = {d: r if (date.fromisoformat(son) - date.fromisoformat(d)).days <= SERI else r | {"urunler": {}} for d, r in sorted(S.items())[-SAKLA:]}
    _yaz(k / "gecmis.json", _json({"sema": analiz35.SEMA, "satirlar": list(S.values())}))


def _tamamla(k: Path, A: dict) -> None:
    """Rapor dosyası yazıldıktan sonra kesilen adımlar: metin ve geçmiş satırı rapordan yeniden çıkar."""
    p, m = _yol(k, A["gun"], "txt"), analiz35.metin(A)
    if not p.exists() or p.read_text(encoding="utf-8") != m:
        _yaz(p, m)
    if _satirlar(k).get(A["gun"]) != A["satir"]:              # rapor klasöründe durması yetmez, taşınan dosyada da olmalı
        _gecmise(k, A)


# --- günde tek rapor ---------------------------------------------------------------------------------

def hazir(klasor: str | Path, gun: str) -> bool:
    A = rapor(klasor, gun)
    return bool(A and A["tam"])


def uret(klasor: str | Path, G: dict) -> dict:
    """Girdinin gününe tek rapor. Tam rapor varsa dokunulmaz; eksik rapor yalnız tam bir girdiyle, aynı dosyada tamamlanır."""
    k, gun = Path(klasor), G["bugun"]
    if G["sema"] != analiz35.SEMA:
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
        dun = H.get(str(date.fromisoformat(gun) - timedelta(1)))
        A = json.loads(_json(analiz35.analiz(G, dun, sum(d < gun for d in H))))
        if eski and not A["tam"]:
            _tamamla(k, eski)
            return {"durum": "eksik rapor korundu", "gun": gun, "dosya": str(_yol(k, gun))}
        _yaz(k / "girdi" / f"{gun}.json", _json(G))
        _yaz(_yol(k, gun), json.dumps(A, ensure_ascii=False, indent=1, allow_nan=False))
        _tamamla(k, A)
        return {"durum": "eksik rapor tamamlandı" if eski else "yazıldı" if A["tam"] else "eksik yazıldı", "gun": gun, "dosya": str(_yol(k, gun))}


def gunun_raporu(klasor: str, ham: dict, docs: dict, partial: bool, hatalar: list[str]) -> dict:
    """Uygulama verisi üretildikten sonra çağrılır; ne olursa olsun o üretimi etkilemez."""
    gun = str(now_local().date())
    try:
        if hazir(klasor, gun):
            return uret_hazir(klasor, gun)
        if f"{now_local():%H:%M}" < saat():
            return {"durum": f"sabah saati ({saat()} İstanbul) gelmedi", "gun": gun, "dosya": None}
        if "rep" not in ham or "snow" not in docs:
            return {"durum": "kar raporu üretilemedi, önceki raporlar duruyor", "gun": gun, "dosya": None}
        from .app_data import _nan_to_none
        return uret(klasor, _nan_to_none(girdi(ham, docs, partial, hatalar)))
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
    A = rapor(klasor, r["gun"])
    return f"[{r['durum']}] {r['dosya'] or ''}\n\n" + (analiz35.metin(A) if A else "")
