"""35 günlük deneysel raporun uygulamaya taşınması: `python -m havadrm gunluk35-yayin`.

Ana rapordan ayrı çalışır. Bütün kaynakları kendisi okur, ama yalnız `gunluk35/` belgelerini üretir: günün raporu, taşınan geçmiş ve
takip kaydı. Ana raporun belgeleri, bildirim ve nöbet çıktıya girmez; ne olursa olsun hata fırlatmaz, sonucu `durum` söyler.

depo: `gunluk35` koleksiyonunun dökümü (satır başına {"id", "version", "data"}); boş dosya ilk çalıştırmadır. Her belge depodaki sürümüyle
(`ifVersion`) birlikte döner. Sürümü olmayan belge "henüz yok" demektir: depo eksik okunduysa yazma reddedilir, eski kaydın üzerine yazılmaz.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from . import gunluk35 as g35
from .analysis import analiz35
from .config import now_local

log = logging.getLogger("havadrm.gunluk35_yayin")
KOK = "gunluk35/"
AD = ("rapor", "gecmis", "takip")


def bolumler(metin: str) -> list[dict]:
    """Rapor metni → [{"ad", "satir"}]. Boş satırdan sonraki ilk satır başlıktır; künye alınmaz."""
    out, once = [], ""
    for i, x in enumerate(metin.split("\n")):
        if i and not once.strip() and x.strip():
            out.append({"ad": x.strip(), "satir": []})
        elif out and x.strip():
            out[-1]["satir"].append(x.rstrip())
        once = x
    return out


def belge(A: dict, gunler: list[str]) -> dict:
    """Uygulamanın okuduğu günlük rapor. Metin raporun kendi metnidir; burada hiçbir şey yeniden hesaplanmaz."""
    y = A["gelisim"]
    return {"sema": 1, "gun": A["gun"], "uretim": A["uretim"], "kesim": A["kesim"], "tam": A["tam"], "ozet": y["ozet"], "bolum": bolumler(analiz35.metin(A)),
            "gecmis": {"n": len(gunler), "ilk": min(gunler, default=None)}}


def depo_oku(dosya: str | Path) -> dict[str, dict]:
    """{belge adı: {"version", "data"}}. Dosya yoksa ya da bir satırı okunamıyorsa hata: eksik okunan depo "boş" sayılmaz."""
    R = [json.loads(x) for x in Path(dosya).read_text(encoding="utf-8").splitlines() if x.strip()]
    if any(not isinstance(r, dict) or not isinstance(r.get("data"), dict) or type(r.get("version")) is not int for r in R if not isinstance(r, dict) or r.get("id") in AD):
        raise ValueError("depo dökümü tutarsız")
    return {r["id"]: r for r in R if r.get("id") in AD}


def gecmis_dosyasi(kaynak: str | Path, hedef: Path, takip: dict | None) -> str:
    """Ana geçmişin kopyası. Deneyin kendi takip kaydı varsa ana rapordakinin yerine geçer; ikisi birbirine karışmaz. Kaynak dosya değişmez."""
    if not takip:
        return str(kaynak)
    R = []
    for x in Path(kaynak).read_text(encoding="utf-8").splitlines():
        try:
            R.append(json.loads(x))
        except ValueError:
            continue
    L = [r["data"] for r in R if isinstance(r, dict) and isinstance(r.get("data"), dict) and "generated" in r["data"]]
    for d in L:
        d.pop("takip", None)
    if L:
        max(L, key=lambda d: d["generated"])["takip"] = takip
    hedef.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in R), encoding="utf-8")
    return str(hedef)


def _dosya(p: Path, d: dict) -> int:
    m = json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    p.write_text(m, encoding="utf-8")
    return len(m.encode())


def _dunya(yol: Path | None) -> None:
    """Sabah küpünün indirdiği günlük dünya alanlarının saklanacağı yer; None kapalıdır (`arsiv.DUNYA`)."""
    from .sources import arsiv
    arsiv.DUNYA = yol


def _ana_kup(yol: Path) -> None:
    from .sabah35 import kup
    try:
        log.warning("ECMWF küpü: %s", kup.cevir(yol))
    except Exception as e:  # noqa: BLE001  çevrilemeyen küp indirilir
        log.warning("ECMWF küpü çevrilemedi: %s: %s", type(e).__name__, e)


def _yayinla(gecmis: str, depo: str, cikti: str, kur, motor7g: bool = False) -> dict:
    gun, dst = str(now_local().date()), Path(cikti)
    k = dst / "gunluk35"
    k.mkdir(parents=True, exist_ok=True)
    D = depo_oku(depo)
    if not Path(gecmis).read_text(encoding="utf-8").strip():
        raise ValueError("ana geçmiş dosyası boş")
    r = D.get("rapor", {}).get("data") or {}
    if r.get("gun") == gun and r.get("tam"):
        return {"files": [], "durum": "bugünün raporu zaten yayında", "gun": gun}
    G = k / "tasinan.json"                                         # taşınan kayıt; boşsa "henüz yok" demektir
    G.write_text(json.dumps(D["gecmis"]["data"], ensure_ascii=False) if "gecmis" in D else "", encoding="utf-8")
    S = kur("kar", str(dst), gecmis_dosyasi(gecmis, dst / "gecmis_giris.jsonl", (D.get("takip", {}).get("data") or {}).get("takip")), arsivle=False, gunluk35=str(k), gunluk35_gecmis=str(G))
    y = S["gunluk35"]
    A = g35.rapor(k, gun)
    if not A:
        return {"files": [], "durum": y["durum"], "gun": gun, "errors": S["errors"]}
    if r.get("gun") == gun and not A["tam"]:
        return {"files": [], "durum": "bugünün eksik raporu zaten yayında, yenisi de eksik", "gun": gun, "errors": S["errors"]}
    F = {"rapor": k / "yayin_rapor.json"}
    _dosya(F["rapor"], belge(A, sorted(g35.gecmis(k))))
    if y.get("belge"):                                             # eski kayıt okunamadıysa g35 belge vermez, depodaki son sağlam kayıt kalır
        F["gecmis"] = Path(y["belge"]["file_path"])
    h = next((Path(f["file_path"]) for f in S["files"] if f["path"] == f"history/{gun}"), None)
    if h and (t := json.loads(h.read_text(encoding="utf-8")).get("takip")):
        F["takip"] = k / "yayin_takip.json"
        _dosya(F["takip"], {"sema": 1, "gun": gun, "takip": t})
    L = [{"op": "set", "path": KOK + ad, "file_path": str(p.resolve()), "bytes": p.stat().st_size} | ({"ifVersion": D[ad]["version"]} if ad in D else {}) for ad, p in F.items()]
    if b := [x["path"] for x in L if x["bytes"] > g35.BELGE_SINIR]:
        return {"files": [], "durum": f"belge sınırı aşıldı: {', '.join(b)}", "gun": gun, "errors": S["errors"]}
    S = {"files": L, "durum": y["durum"], "gun": gun, "tam": A["tam"], "ozet": A["gelisim"]["ozet"], "tasima": y.get("tasima"), "gecmis_gun": len(g35.gecmis(k)), "errors": S["errors"]}
    if motor7g:                                                    # ayrı süreç, ayrı anahtar: başarısız olursa yukarıdaki belgeler aynen yayımlanır
        from . import motor7g_sabah
        from .sources import arsiv
        S["motor7g"] = motor7g_sabah.calistir(arsiv.DUNYA or dst / "dunya7g", k / "girdi" / f"{gun}.json", depo, k / "motor7g")
    return S


def yayinla(gecmis: str, depo: str, cikti: str, kur=None, motor7g: bool = False, dunya: str | Path | None = None, ana_kup: str | Path | None = None) -> dict:
    """{"files": [{op, path, file_path, bytes, ifVersion?}], "durum", "gun", ...}; dosyalar tek çağrıda, birlikte yazılır.

    motor7g (kapalı gelir): 7G deneysel motoru da çalışır; belgeleri ayrı "motor7g" anahtarındadır ve ayrı yazılır.
    dunya: bu çalışmanın zaten indirdiği günlük dünya alanları bu klasöre bırakılır (`sabah35` oradan okur); rapor ve belgeler değişmez.
    ana_kup: aynı sabah çalışan ana raporun önbellek klasörü; ECMWF üye küpü oradan çevrilebiliyorsa ikinci kez inmez (`sabah35.kup`), çevrilemiyorsa eskisi gibi iner."""
    dunya = Path(dunya).resolve() if dunya else None
    try:
        if motor7g or dunya:
            _dunya(dunya or Path(cikti) / "dunya7g")
        if ana_kup:
            _ana_kup(Path(ana_kup))
        if kur is None:
            from .app_data import build as kur
        return _yayinla(gecmis, depo, cikti, kur, motor7g)
    except Exception as e:  # noqa: BLE001  deneme raporunun hatası sabah görevini düşürmesin
        log.warning("35 günlük rapor yayına hazırlanamadı: %s", e, exc_info=True)
        return {"files": [], "durum": f"hata: {type(e).__name__}: {e}", "gun": str(now_local().date())}
    finally:
        if motor7g or dunya:
            _dunya(None)
