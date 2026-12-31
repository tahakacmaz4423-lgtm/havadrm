"""35 günlük motorun sabah akışı: `python -m havadrm sabah35 --depo DÖKÜM --girdi KLASÖR [--dunya KLASÖR] [--cikti KLASÖR] [--kesim UTC] [--sure SN]`. Veritabanına yazmaz; yapılacak çağrıları sırayla dosyaya bırakır.

  depo    `gunluk35` koleksiyonunun dökümü (satır başına {"id", "version", "data"}); boş dosya ilk çalıştırmadır
  girdi   aynı sabahın `gunluk35-yayin` çıktısı: gunluk35/girdi/<GÜN>.json, gunluk35/yayin_rapor.json, snow.json; olmayan parça yalnız kendine bağlı olanı düşürür
  ÇIKTI/cagri/01.json …   {"no", "arac": "db_write" | "db_write_files", "ops" | "files", "idempotencyKey", "bayt"}: sırayla, teker teker, aralarında 2 sn; biri reddedilirse sonrakiler yapılmaz
                          Sonuçtaki "cagri.asil" kaçıncı çağrıyla sabahın kaydının tamamlandığıdır; ondan sonrakiler (arşiv, artık takım) reddedilse de sabahın kaydı tamdır
  ÇIKTI/sonuc.json        teknik ayrıntılarıyla sonuç; komutun yazdığı kısa hâlidir. ÇIKTI/kayit/<adım>.log adımların kendi çıktısıdır

ADIMLAR ayrı süreçtir: tohum → indir → iki kol birlikte (motor7g → harita7i → harita_iklim → harita_senaryo; yz → erken) → paket → özet, arşiv, durum, işaret. Ortak katalog.json'u araçlar `harita_paket.kilit` altında
okuyup yazar, bu yüzden kollar aynı klasöre yazabilir. Toplam `--sure` (verilmezse `SINIR_SN`); hesap adımları son `PAKET_PAY` saniyeye giremez, indirme de onlara `HESAP_PAY` bırakır. Komut öldürülse de adımların süreçleri kapanır (`Surecler.bekci`).

BOZUK KAYIT. Veritabanındaki belge bozuksa o sabah durmaz: `temizle` okunamayan alanı yok sayar, motor hafızasının yedeği `gunluk35/durum`dadır, o da yoksa geçmiş yeniden başlar ve bozuk belge `gunluk35/motor_hafiza_bozuk`ta kalır.
Hepsi analizin "eksik" listesine yazılır, yeni belgeler doğru biçimdedir. Dökümün kendisi okunamıyorsa hiçbir şey yazılmaz.

YAZMA. `gunluk35/plan` veritabanında hangi harita takımının hangi belgelerinin durduğunu söyler ve onları değiştiren HER çağrının içinde, aynı anda yazılır; çağrı ya bütünüyle olur ya hiç olmaz. Çağrı nerede kesilirse
kesilsin plan doğrudur. Her çağrı planın bir önceki çağrıdan sonraki sürümünü ister: aradaki bir çağrı düştüyse sonrakiler de reddedilir ve işaret değişmez. Sıra: işaretin göstermediği takımlar silinir, yeni takım
yazılır, sonra tek çağrıda motor, analiz, durum ve işaret, en son günün arşivi (`gunluk35/arsiv` zincirin son halkasını taşır). Belge adları yeniden kullanılmaz, silinen belge bir kez yazılmıştır (sürümü 1). En çok iki takım durur.
Aynı günün ikinci çalışması ilkinden az adım bitirdiyse hiçbir şey yazmaz.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ..config import TZ
from . import arsiv as ar, gun as gn

KOK = gn.KOK
YOL = "gunluk35/"
BELGE, CAGRI, HARITA_CAGRI, ISLEM = 224_000, 900_000, 4, 50                # bayt, bayt, harita belgesi, işlem
SINIR_SN, PAKET_PAY, HESAP_PAY = 780, 150, 180
DEPO_UYARI = 35_000_000                                                   # bayt: motorun belgelerinin veritabanındaki payı
SURUM = re.compile(r"\d{8}-\d{4}(-\d{1,2})?")
# adım → (süre bütçesi sn, kullanıcıya yazılan neden)
ADIM = {"tohum": (90, "Geçmiş kayıtlar açılamadı."),
        "indir": (660, "Model verileri bu sabah indirilemedi."),
        "motor7g": (300, "Ayrıntılı analiz bu sabah tamamlanamadı."),
        "harita7i": (420, "Model haritalarının bir bölümü bu sabah hazırlanamadı."),
        "harita_iklim": (90, "Haritalardaki normaller 1990–2019 dönemine göre kaldı."),
        "harita_senaryo": (150, "Sistem haritaları bu sabah hazırlanamadı."),
        "yz": (480, "15. günden sonrasının hesabı bu sabah tamamlanamadı."),
        "erken": (300, "Erken sistem takibi bu sabah tamamlanamadı."),
        "paket": (200, "Haritalar bu sabah uygulamaya hazırlanamadı.")}
MODEL_YOK = "Model haritaları bu sabah hazırlanamadı."
TEKNIK = re.compile(r"\w*(Error|Exception|Interrupt)\b")


# --- süreçler ---------------------------------------------------------------------------------------------

class Surecler:
    """Adımları ayrı oturumda çalıştırır, süre ve bellek ölçer, bitmeyeni bütün çocuklarıyla kapatır."""

    def __init__(self, kayit: Path, sinir: float = SINIR_SN):
        self.t0, self.sinir, self.kayit = time.monotonic(), sinir, kayit
        self.sonuc: dict[str, dict] = {}
        self.acik: dict[str, tuple[int, list[float]]] = {}                    # ad → (oturum, [en yüksek MB])
        self.tepe, self.kilit, self.dur = 0.0, threading.Lock(), threading.Event()
        kayit.mkdir(parents=True, exist_ok=True)
        self.bekci = subprocess.Popen(["sh", "-c", 'S=; while read -r L; do S=$L; done; for p in $S; do kill -9 "-$p" 2>/dev/null; done'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, text=True)      # boru kapanınca açık kalan oturumları kapatır
        threading.Thread(target=self._olc, daemon=True).start()

    gecen = property(lambda self: time.monotonic() - self.t0)

    def _olc(self) -> None:
        """İki saniyede bir: her adımın bütün süreçlerinin belleği (ortak sayfalar paylaştırılmış, PSS)."""
        while not self.dur.wait(2):
            with self.kilit:
                acik = dict(self.acik)
            T = dict.fromkeys((o for o, _ in acik.values()), 0.0)
            for p in Path("/proc").glob("[0-9]*") if T else ():
                try:
                    o = int((p / "stat").read_text().rsplit(")", 1)[1].split()[3])
                    if o in T:
                        T[o] += int(re.search(r"^Pss:\s+(\d+)", (p / "smaps_rollup").read_text(), re.M)[1]) / 1024
                except (OSError, ValueError, IndexError, TypeError):
                    continue
            for o, L in acik.values():
                L[0] = max(L[0], T[o])
            self.tepe = max(self.tepe, sum(T.values()))

    def _bildir(self) -> None:
        """Bekçiye o an açık oturumlar; `kilit` altında çağrılır."""
        try:
            self.bekci.stdin.write(" ".join(str(o) for o, _ in self.acik.values()) + "\n")
            self.bekci.stdin.flush()
        except (OSError, ValueError):                                     # bekçisiz de sürer
            pass

    def kapat(self) -> None:
        self.dur.set()
        with self.kilit:
            for o, _ in self.acik.values():
                _oldur(o)
            self.acik.clear()
            self._bildir()
        try:
            self.bekci.stdin.close()
            self.bekci.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def kos(self, ad: str, komut: list[str], son: float | None = None) -> bool:
        """son: akışın kaçıncı saniyesinden sonra süremez."""
        kalan = (son or self.sinir) - self.gecen
        sure, log, t = min(ADIM[ad][0], kalan), self.kayit / f"{ad}.log", time.monotonic()
        if sure < 5:
            return self.yok(ad, "Bu sabahın süresi yetmedi.", "süre kalmadı")
        L = [0.0]
        try:
            with open(log, "wb") as f, self.kilit:                       # kilit: kapanış yeni süreci kaçırmasın
                if self.dur.is_set():
                    raise RuntimeError("akış kapanıyor")
                p = subprocess.Popen(komut, cwd=KOK, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, env={**os.environ, "MALLOC_ARENA_MAX": "2", "PYTHONUNBUFFERED": "1"})
                self.acik[ad] = p.pid, L
                self._bildir()
            try:
                kod: int | None = p.wait(timeout=sure)
            except subprocess.TimeoutExpired:
                kod = None
            finally:
                _oldur(p.pid)
                p.wait()
                with self.kilit:
                    self.acik.pop(ad, None)
                    self._bildir()
        except (OSError, RuntimeError) as e:
            return self.yok(ad, ADIM[ad][1], f"{type(e).__name__}: {e}", "hata")
        o = {"durum": "tamam" if kod == 0 else "hata", "sn": round(time.monotonic() - t, 1), "neden": None, "bellek_mb": round(L[0]) or None}
        if kod:
            o |= {"neden": ADIM[ad][1], "ayrinti": f"çıkış kodu {kod}: " + _son(log)}
        elif kod is None:
            o |= {"neden": ADIM[ad][1] + " Ayrılan süre yetmedi.", "ayrinti": f"{sure:.0f} saniyede bitmedi: " + _son(log)}
        self.sonuc[ad] = o
        return kod == 0

    def yok(self, ad: str, neden: str, ayrinti: str = "", durum: str = "yok") -> bool:
        self.sonuc[ad] = {"durum": durum, "sn": 0, "neden": neden, "bellek_mb": None} | ({"ayrinti": ayrinti} if ayrinti else {})
        return False


def _oldur(oturum: int) -> None:
    try:
        os.killpg(oturum, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _son(log: Path, n: int = 4) -> str:
    try:
        return " | ".join([x.strip() for x in log.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-n:])[-600:]
    except OSError:
        return ""


# --- dosyalar ---------------------------------------------------------------------------------------------

def _oku(p) -> dict | None:
    """Belge; yoksa, bozuksa ya da sözlük değilse None."""
    try:
        x = json.loads(Path(p).read_text(encoding="utf-8"))
        return x if isinstance(x, dict) else None
    except (OSError, ValueError):
        return None


def _yaz(p: Path, x) -> int:
    p.parent.mkdir(parents=True, exist_ok=True)
    m = ar.metin(x)
    p.write_text(m, encoding="utf-8")
    return len(m.encode())


def _paketle(x) -> str:
    return base64.b85encode(zlib.compress(ar.metin(x).encode(), 9)).decode()


def _ac(z: str) -> dict:
    return json.loads(zlib.decompress(base64.b85decode(z)))


def depo_oku(yol) -> dict[str, dict]:
    """{belge adı: {"version", "data"}}. Okunamayan döküm hatadır: eksik okunan depo "boş" sayılmaz."""
    D = {}
    for i, x in enumerate(Path(yol).read_text(encoding="utf-8").splitlines(), 1):
        if x.strip():
            r = json.loads(x)
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not isinstance(r.get("data"), dict) or type(r.get("version")) is not int:
                raise ValueError(f"depo dökümünün {i}. satırı belge değil")
            D[r["id"]] = r
    return D


# --- önceki durum -----------------------------------------------------------------------------------------

BOLUM = ("y7j", "rejim", "y7k", "karsi", "rapor")                         # `durum`un yarına taşınan bölümleri; rejim dışındakiler kendi gününü bilir


def _tarih(x, son: str = "9999") -> bool:
    try:
        return isinstance(x, str) and str(date.fromisoformat(x)) == x <= son
    except ValueError:
        return False


def _bozuk(s: dict, son: str) -> list[str]:
    return [k for k in BOLUM if s.get(k) is not None and not (isinstance(s[k], dict) and (k == "rejim" or _tarih(s[k].get("gun"), son)))]


def _takim(s, x) -> bool:
    return isinstance(s, str) and bool(SURUM.fullmatch(s)) and isinstance(x, list) and len(x) == 2 and all(type(i) is int for i in x) and 0 <= x[0] < x[1] <= 100


def temizle(D: dict[str, dict], gun: str) -> tuple[dict[str, dict], list[dict]]:
    """(okunamayan alanları çıkarılmış döküm, analizin "eksik" satırları). Belgenin sürümü kalır: aynı belge o sabah doğru biçimiyle yeniden yazılır."""
    son, bozuk = max(gun, str(date.today() + timedelta(days=1))), []
    D = {k: v | {"data": dict(v["data"])} for k, v in D.items()}
    s, I, M = (D.get(a, {"data": {}})["data"] for a in ("durum", "isaret", "motor"))
    if s:
        L = _bozuk(s, son) + (["gun"] if not _tarih(s.get("gun"), son) else [])
        for k in L:
            s.pop(k, None)
        if "gun" in L and (G := [s[k]["gun"] for k in BOLUM if k != "rejim" and s.get(k)]):
            s["gun"] = max(G)
        bozuk += ["önceki sabahın durumu"] if L else []
    if I:
        T = (D.get("plan") or {"data": {}})["data"].get("takim")
        x = T.get(I.get("surum")) if isinstance(T, dict) and isinstance(I.get("surum"), str) else None
        n = I["n"] if _takim(I.get("surum"), [0, I.get("n")]) else x[1] if _takim(I.get("surum"), x) else None
        try:
            tam = _tarih(I.get("gun"), son) and bool(gn.an(I["kesim"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            tam = False
        bozuk += [] if tam and n == I.get("n") else ["harita işareti"]
        for k in ([] if tam else ["gun", "kesim"]) + ([] if n else ["surum", "n"]):
            I.pop(k, None)
        I |= {"n": n} if n else {}
    if M and not _tarih(M.get("gun"), son):
        M.clear()
        bozuk.append("önceki analiz")
    if _plan_bozuk(D):
        bozuk.append("harita planı")
    return D, [{"ad": "Saklanan kayıtlar", "neden": f"Okunamayan bölümler vardı ({', '.join(bozuk)}); yok sayıldı, bugün yeniden yazıldı."}] if bozuk else []


def onceki(D: dict[str, dict], gun: str) -> dict:
    """Bu günden önceki son durum (dün olmak zorunda değil) → {"gun", "y7j", "rejim", "karsi", "rapor"}; hiç yoksa {}. Bugünün kendi durumu saklıysa onun taşıdığı "once"dir: aynı sabahın ikinci çalışması da dünle karşılaştırılır."""
    s = D.get("durum", {}).get("data") or {}
    if s.get("gun") == gun:
        try:
            s = _ac(s["once"]["z"]) if s.get("once") else {}
            s = {k: v for k, v in s.items() if k not in _bozuk(s, gun)} if _tarih(s.get("gun")) else {}
        except Exception:  # noqa: BLE001  bozuk "once" yok sayılır
            s = {}
    return {k: s.get(k) for k in ("gun", "y7j", "rejim", "karsi", "rapor")} if s.get("gun", "9") < gun else {}


def hafiza_sec(D: dict[str, dict], gun: str) -> tuple[dict, str | None]:
    """(motorun okuyacağı geçmiş, bozulduysa kullanıcıya yazılan neden): saklanan belge, bozuksa ya da silinmişse `durum`daki yedeği, o da yoksa boş geçmiş."""
    from ..motor7g_sabah import hafiza_gecerli
    uy = lambda H: hafiza_gecerli(H) and all((H[k] or {}).get("gun") is None or H[k]["gun"] <= gun for k in ("h7f", "h7g"))
    if "motor_hafiza" in D and uy(D["motor_hafiza"]["data"]):
        return D["motor_hafiza"]["data"], None
    try:
        H = _ac(D["durum"]["data"]["hafiza"]["z"])
        if uy(H):
            return H, "Saklanan kayıt okunamadı; bir önceki sabahın yedeğinden sürdü."
    except Exception:  # noqa: BLE001  yedek de yoksa ya da bozuksa geçmiş boştan başlar
        pass
    return {"yok": True}, "Saklanan kayıt okunamadı; sistemlerin geçmişi bugün yeniden başladı." if "motor_hafiza" in D else None


def zincir_sonu(D: dict[str, dict], gun: str) -> tuple[dict | None, str | None]:
    """(son arşivin kaydı {"gun", "oz", "eksik", "adet", "bayt"}, zincir yeniden başlıyorsa nedeni). `gunluk35/arsiv` okunamıyorsa dökümde duran arşiv belgelerine bakılır."""
    L = [x["data"] for k, x in D.items() if k == "arsiv" or k.startswith("arsiv/gun/")]
    L = [x for x in L if _tarih(x.get("gun"), gun) and isinstance(x.get("oz"), str) and re.fullmatch(r"[0-9a-f]{32}", x["oz"])]
    if not L:
        return None, "Önceki arşivin kaydı yok ya da okunamadı." if "arsiv" in D or "durum" in D else None
    x = max(L, key=lambda x: (x["gun"], "adet" in x))
    return {"gun": x["gun"], "oz": x["oz"], "eksik": [e["ad"] if isinstance(e, dict) else e for e in x.get("eksik") or []], **{k: x[k] if type(x.get(k)) is int else 0 for k in ("adet", "bayt")}}, None


def durum(gun: str, surum: str, kesim: str, eski: dict, D: dict[str, dict], y7j: dict | None, y7k: dict | None, karsi: dict | None, rapor: dict | None, hafiza: dict | None, tamam: list[str]) -> dict:
    """Yarına taşınan belge. Bu çalışmada üretilemeyen bölüm önce bugünün ilk çalışmasından, sonra önceki günden aynen taşınır; her bölüm kendi gününü bilir. "hafiza": motorun geçmişinin yedeği, "tamam": biten adımlar.
    "once": aynı gün ikinci kez çalışılırsa gereken dünkü durum. İkisi sıkıştırılmıştır."""
    e, s = D.get("durum", {}).get("data") or {}, (y7j or {}).get("durum") or {}
    bu = e if e.get("gun") == gun else {}
    al = lambda k, x: x or bu.get(k) or eski.get(k)
    b = {"sema": 1, "gun": gun, "surum": surum, "kesim": kesim, "y7j": al("y7j", s.get("y7j")), "rejim": al("rejim", s.get("rejim")), "y7k": (y7k or {}).get("durum") or e.get("y7k"), "karsi": al("karsi", karsi),
         "rapor": al("rapor", rapor and {"gun": rapor["gun"], "ozet": rapor.get("ozet")}), "tamam": tamam, "hafiza": {"gun": gun, "z": _paketle(hafiza)} if hafiza else e.get("hafiza"), "once": {"gun": eski["gun"], "z": _paketle(eski)} if eski else None}
    if len(ar.metin(b).encode()) > BELGE:
        b["once"] = None
    return b


# --- yazma planı ------------------------------------------------------------------------------------------

def _plan_bozuk(D: dict[str, dict]) -> bool:
    """Plan işaretin takımını saymıyorsa ya da okunamıyorsa duran takımların listesi eksiktir."""
    I, T = (D.get("isaret") or {}).get("data") or {}, ((D.get("plan") or {}).get("data") or {}).get("takim")
    return ("plan" in D and not isinstance(T, dict)) or isinstance(T, dict) and not all(_takim(s, x) for s, x in T.items()) or _takim(I.get("surum"), [0, I.get("n")]) and I["surum"] not in (T or {})


def takimlar(D: dict[str, dict]) -> tuple[str | None, dict[str, list[int]]]:
    """(işaretin gösterdiği sürüm, {sürüm: [ilk, son)} veritabanında duran harita belgeleri). Plan belgesi her değişiklikle aynı anda yazıldığı için doğrudur; işaretin takımı planda yoksa eklenir."""
    I, P = (D.get(a, {}).get("data") or {} for a in ("isaret", "plan"))
    canli = I["surum"] if _takim(I.get("surum"), [0, I.get("n")]) else None
    T = {s: list(x) for s, x in P["takim"].items() if _takim(s, x)} if isinstance(P.get("takim"), dict) else {}
    return canli, ({canli: [0, I["n"]]} if canli and canli not in T else {}) | T


def _kullanilan(D: dict[str, dict]) -> list[str]:
    """Son sürüm adları; silinmiş takımın adı da yeniden verilmez."""
    P = D.get("plan", {}).get("data") or {}
    L = P.get("kullanilan") if isinstance(P.get("kullanilan"), list) else []
    L = [s for s in (*L, *takimlar(D)[1], P.get("surum"), (D.get("isaret", {}).get("data") or {}).get("surum")) if isinstance(s, str) and SURUM.fullmatch(s)]
    return list(dict.fromkeys(L))


def yeni_surum(kesim: datetime, D: dict[str, dict]) -> str:
    """Kesimin "YYYYAAGG-SSDD" hâli; o ad veritabanında bir kez kullanıldıysa (yarım kalan deneme) sonuna sıra eklenir."""
    ad, dolu = f"{kesim:%Y%m%d-%H%M}", _kullanilan(D)
    return next(s for s in (ad, *(f"{ad}-{i}" for i in range(2, 100))) if s not in dolu)


def plan(D: dict[str, dict], cikti: Path, gun: str, surum: str, harita: list[Path], son: dict[str, Path], arsiv: dict[str, Path] | None = None) -> list[dict]:
    """Sırayla yapılacak çağrılar. harita: yeni takımın belgeleri (00, 01 …), boşsa işaret ve takımlar değişmez. son: {belge adı: dosya}, tek çağrıda yazılanlar. arsiv: ondan sonra ayrı çağrıda yazılanlar."""
    canli, T = takimlar(D)
    kul = list(dict.fromkeys([*_kullanilan(D), surum]))[-10:]
    v, out, kl = D.get("plan", {}).get("version", 0), [], cikti / "cagri"
    belge = lambda yol, p, w=None: {"op": "set", "path": YOL + yol, "file_path": str(p.resolve())} | ({"ifVersion": w} if w else {})

    def pl() -> dict:
        return {"sema": 1, "surum": surum, "n": len(harita), "gun": gun, "takim": {s: list(x) for s, x in T.items() if x[0] < x[1]}, "kullanilan": kul}

    def koy(**x) -> None:
        nonlocal v
        x = {"no": len(out) + 1, **x}
        x["idempotencyKey"] = f"sabah35-{surum}-{x['no']:02d}-" + hashlib.sha256(ar.metin([x, v, time.time_ns()]).encode()).hexdigest()[:12]
        out.append(x)
        v += 1

    def dosyali(L: list[tuple[str, Path, int | None]]) -> None:
        p = kl / f"plan_{len(out) + 1:02d}.json"
        boy = _yaz(p, pl()) + sum(q.stat().st_size for _, q, _ in L)
        if boy > CAGRI or len(L) >= ISLEM:
            raise ValueError(f"çağrı sınırı aşıldı: {boy} bayt, {len(L) + 1} belge")
        koy(arac="db_write_files", files=[*(belge(*x) for x in L), belge("plan", p, v)], bayt=boy)

    if harita:
        sil = [(s, i) for s in sorted(T) if s != canli for i in range(*T[s])]
        for k in range(0, len(sil), ISLEM - 1):
            for s, i in sil[k:k + ISLEM - 1]:
                T[s][0] = i + 1
            koy(arac="db_write", ops=[*({"op": "delete", "path": f"{YOL}harita/{s}/{i:02d}", "ifVersion": 1} for s, i in sil[k:k + ISLEM - 1]), {"op": "set", "path": YOL + "plan", "data": pl()} | ({"ifVersion": v} if v else {})], bayt=0)
        i = 0
        while i < len(harita):
            j, boy = i, 1000                                              # plan belgesinin payı
            while j < len(harita) and j - i < HARITA_CAGRI and boy + harita[j].stat().st_size <= CAGRI:
                boy, j = boy + harita[j].stat().st_size, j + 1
            if j == i:
                raise ValueError(f"harita belgesi çağrıya sığmıyor: {harita[i].name}")
            T[surum] = [0, j]
            dosyali([(f"harita/{surum}/{k:02d}", harita[k], None) for k in range(i, j)])
            i = j
    for L in ([(ad, p, D.get(ad, {}).get("version")) for ad, p in q.items()] for q in (son, arsiv or {})):
        if L and harita:                                                  # planı da yeniden yazar: önceki çağrı düştüyse bu da reddedilir
            dosyali(L)
        elif L:
            boy = sum(p.stat().st_size for _, p, _ in L)
            if boy > CAGRI:
                raise ValueError(f"çağrı sınırı aşıldı: {boy} bayt")
            koy(arac="db_write_files", files=[belge(*x) for x in L], bayt=boy)
    x = (D.get("isaret", {}).get("data") or {}).get("onceki")             # plan bozulduysa ondan önceki takım da duruyor olabilir; durmuyorsa çağrı zararsızca reddedilir
    if harita and _plan_bozuk(D) and isinstance(x, dict) and _takim(x.get("surum"), [0, x.get("n")]) and x["surum"] not in takimlar(D)[1]:
        for k in range(0, x["n"], ISLEM):
            koy(arac="db_write", ops=[{"op": "delete", "path": f"{YOL}harita/{x['surum']}/{i:02d}", "ifVersion": 1} for i in range(k, min(x["n"], k + ISLEM))], bayt=0)
    for x in out:
        _yaz(kl / f"{x['no']:02d}.json", x)
    return out


# --- hesap ------------------------------------------------------------------------------------------------

def komutlar(b: dict) -> dict[str, list[str]]:
    """b: gun, kesim (metin), kat (indirmenin süre katı), dunya, girdi, klasor (harita kökü), motor (klasör), cikti, surum, onceki_gun, onceki_j, onceki_k → {adım: komut}"""
    m = lambda *a: [sys.executable, "-W", "ignore", "-m", *map(str, a)]
    g, k = b["gun"], b["klasor"]
    return {"tohum": m("havadrm.sabah35.tohum", "ac"),
            "indir": m("havadrm.sabah35.indir", "--gun", g, "--kesim", b["kesim"], "--sure-kati", b["kat"], *(("--dunya", b["dunya"]) if b["dunya"] else ()), *(("--onceki", b["onceki_gun"]) if b["onceki_gun"] else ())),
            "motor7g": m("havadrm.motor7g_sabah", b["dunya"] or b["motor"], b["girdi"], b["motor"] / "onceki.json", b["motor"]),
            "harita7i": m("araclar.harita7i", g, b["kesim"], k),
            "harita_iklim": m("araclar.harita_iklim", "donem", k / g),
            "harita_senaryo": m("araclar.harita_senaryo", g, k, b["motor"]),
            "yz": m("havadrm.sabah35.uzak", "--gun", g, "--klasor", k, *(("--onceki", b["onceki_j"]) if b["onceki_j"] else ())),
            "erken": m("havadrm.sabah35.takip", "--gun", g, "--klasor", k, *(("--onceki", b["onceki_k"]) if b["onceki_k"] else ())),
            "paket": m("havadrm.sabah35.paket", k / g, b["cikti"], "--surum", b["surum"])}


def ag_var(ara: float = 10) -> bool:
    """Üye arşivlerinden en az biri yanıt veriyor mu; üç deneme. Ağ hiç yoksa adımlar bütün sürelerini yeniden denemeyle harcamasın."""
    import httpx

    from ..sources import arsiv as uye
    for k in range(3):
        time.sleep(ara if k else 0)
        for u in (uye.EC, uye.GE):
            try:
                httpx.head(u, timeout=20)
                return True
            except httpx.HTTPError:
                continue
    return False


def _gun_kaydi(b: dict) -> gn.Gun | None:
    """İndirmenin en son yazdığı gün kaydı; yarıda kalan indirmede başka kesimin kaydı bugünün diye okunmaz."""
    try:
        G = gn.oku(b["gun"])
    except (ValueError, TypeError, KeyError):
        return None
    return G if G and G.kesim == b["kesim"] else None


def _arac_durumu(S: Surecler, ad: str, x: dict | None) -> None:
    """uzak ve takip kendi durumunu yazar: "yok"un nedeni kullanıcıya yazılmak içindir, teknik ileti ayrıntıya gider."""
    a, o = (x or {}).get("adim") or {}, S.sonuc[ad]
    if a.get("durum") == "yok":
        o |= {"durum": "yok", "neden": a.get("neden") or ADIM[ad][1]}
    elif a.get("durum") == "hata":
        o["durum"] = "hata"
        o["neden"], t = (ADIM[ad][1], a.get("neden")) if not a.get("neden") or TEKNIK.match(a["neden"]) else (a["neden"], None)
        o["ayrinti"] = " | ".join(filter(None, [t, *(f"{y['ad']}: {y.get('neden')}" for y in a.get("adimlar") or [] if y.get("durum") != "tamam"), o.get("ayrinti")]))[:600]


def hesapla(S: Surecler, b: dict) -> None:
    """Adımları bağımlılıklarıyla çalıştırır; sonuç `S.sonuc`ta ve dosyalardadır."""
    C, k, hs = komutlar(b), b["klasor"] / b["gun"], S.sinir - PAKET_PAY
    S.kos("tohum", C["tohum"])
    if not ag_var():
        for ad in ADIM.keys() - S.sonuc:
            S.yok(ad, "Model sunucularına bu sabah ulaşılamadı.", durum="hata")
        return
    S.kos("indir", C["indir"], hs - HESAP_PAY)                            # yarıda kesilse de inen blokların kaydı durur
    veri = _gun_kaydi(b) is not None

    def a() -> None:
        if not b["girdi"]:
            S.yok("motor7g", "Sabah raporunun verisi hazır değildi; ayrıntılı analiz bu sabah yapılamadı.")
        elif not veri:
            S.yok("motor7g", ADIM["indir"][1])
        else:
            S.kos("motor7g", C["motor7g"], hs)
        S.kos("harita7i", C["harita7i"], hs)                              # koşularını kendi seçer ve indirir; yarıda kalırsa biten ürünler katalogdadır
        U = {x.split("/")[0] for x in (_oku(k / "katalog.json") or {}).get("alan", {})}
        if S.sonuc["harita7i"]["durum"] != "tamam" and not U & {"gfs", "ifs", "aifs"}:
            S.sonuc["harita7i"]["neden"] = MODEL_YOK
        if U & {"iklim", "iklimh"}:
            S.kos("harita_iklim", C["harita_iklim"], hs + 20)
        else:
            S.yok("harita_iklim", MODEL_YOK)
        if S.sonuc["motor7g"]["durum"] == "tamam":
            S.kos("harita_senaryo", C["harita_senaryo"], hs + 30)
        else:
            S.yok("harita_senaryo", "Ayrıntılı analiz olmadığı için sistem haritaları da yok.")

    def u() -> None:
        for ad, d in (("yz", "y7j"), ("erken", "y7k")):
            if veri:
                S.kos(ad, C[ad], hs)
                _arac_durumu(S, ad, _oku(k / f"{d}.json"))
            else:
                S.yok(ad, ADIM["indir"][1])

    hata: list[str] = []

    def sar(f) -> None:
        try:
            f()
        except Exception:  # noqa: BLE001  bir kolun hatası öbürünü düşürmez
            hata.append(traceback.format_exc()[-600:])
    I = [threading.Thread(target=sar, args=(f,)) for f in (a, u)]
    for i in I:
        i.start()
    for i in I:
        i.join()
    for ad in ADIM:
        if ad not in S.sonuc and ad != "paket":
            S.yok(ad, ADIM[ad][1], " | ".join(hata), "hata")
    if (_oku(k / "katalog.json") or {}).get("alan"):
        S.kos("paket", C["paket"], S.sinir - 25)
    else:
        S.yok("paket", "Bu sabah hiçbir harita hazırlanamadı.")


def _kucuk_analiz(gun: str, eksik: dict) -> dict:
    return {"sema": 1, "gun": gun, "ozet": {"baslik": "Bu sabahın özeti hazırlanamadı", "satir": []}, "degisim": {"onceki": None, "satir": []}, "donem": [], "kaynak": [], "guvenilirlik": [], "eksik": [{"ad": a, "neden": x["neden"]} for a, x in eksik.items() if x["neden"]], "olcum": {}}


def belgeler(S: Surecler, b: dict, D: dict, eski: dict, rapor: dict | None, snow: dict | None) -> tuple[list[Path], dict[str, Path], dict[str, Path], dict]:
    """Biten adımlardan veritabanı belgeleri → (harita dosyaları, {ad: dosya}, arşivin dosyaları, bilgi). İlk ikisi boşsa bu sabah yazılacak bir şey yoktur."""
    g, k, c, son, not_ = b["gun"], b["klasor"] / b["gun"], b["cikti"], {}, []
    d = lambda ad: c / "belge" / f"{ad}.json"

    def koy(ad: str, x: dict, yer: Path | None = None) -> bool:
        p = yer or d(ad)
        boy = _yaz(p, x)
        if boy > BELGE:
            not_.append(f"{ad}: {boy} bayt, sınırı aştı, yazılmadı")
            return False
        son[ad] = p
        return True

    tam = lambda ad: S.sonuc[ad]["durum"] == "tamam"
    M, H = (_oku(b["motor"] / f"{a}.json") for a in ("motor", "motor_hafiza")) if tam("motor7g") else (None, None)
    if not (M and H and M.get("gun") == g):
        M = H = None
    elif max(len(ar.metin(x).encode()) for x in (M, H)) > BELGE:           # ikisi birlikte yazılır ya da hiç
        S.yok("motor7g", ADIM["motor7g"][1], "belge sınırı aşıldı", "hata")
        M = H = None
    J, Y, K = (x if (x := _oku(k / f"{a}.json")) and x.get("gun") == g else None for a in ("y7j", "y7k", "katalog"))
    I = _oku(c / "gunluk35" / "isaret.json") if tam("paket") else None
    harita = [c / "gunluk35" / "harita" / I["surum"] / f"{i:02d}.json" for i in range(I["n"])] if I else []
    if not all(p.exists() and p.stat().st_size <= BELGE for p in harita):
        S.yok("paket", ADIM["paket"][1], "belge eksik ya da büyük", "hata")
        I, harita = None, []
    if not (M or I or (J or {}).get("donem") or (Y or {}).get("defter")):
        return [], {}, {}, {"not": not_}
    G = _gun_kaydi(b) or gn.Gun(g, b["kesim"])
    if Y and (Y.get("adim") or {}).get("eksik"):
        Y = Y | {"adim": Y["adim"] | {"eksik": [x | ({"neden": "Bu sabah yapılamadı."} if TEKNIK.match(str(x.get("neden"))) else {}) for x in Y["adim"]["eksik"]]}}
    ind = _oku(gn.YER.parent / f"indirme_{g}.json") if G.kosu else None
    mb = sum(x or 0 for x in ((ind or {}).get("bayt"), ((K or {}).get("olcum") or {}).get("indirilen_bayt"))) / 1e6
    adim = {a: {q: x[q] for q in ("durum", "sn", "neden")} for a, x in S.sonuc.items()}
    m = D.get("motor", {}).get("data") or {}
    try:
        from . import ozet
        A = ozet.kur({"gun": G, "motor": M, "motor_onceki": m if m.get("gun", "9") < g else None, "harita_girdi": _oku(b["motor"] / "harita_girdi.json") if M else None, "y7j": J, "yj": _oku(k / "yj.json") if J else None, "y7k": Y, "rapor": rapor,
                      "rapor_onceki": eski.get("rapor"), "analiz_onceki": {"gun": eski["gun"], "karsi": eski["karsi"]} if eski.get("karsi") else None, "snow": snow, "indirme": ind, "katalog": K, "adim": adim,
                      "olcum": {"indirme_mb": round(mb), "sure_sn": round(S.gecen), "bellek_mb": round(S.tepe)}})
        if len(ar.metin(A).encode()) > BELGE:
            raise ValueError("analiz belgesi sınırı aştı")
    except Exception as e:  # noqa: BLE001  özet düşse de sayılar ve haritalar yazılır
        not_.append(f"özet: {type(e).__name__}: {e}"[:300])
        A = _kucuk_analiz(g, S.sonuc)
    uretim = f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}"
    A = {"sema": 1} | A | {"gun": g, "surum": b["surum"], "kesim": M["kesim"] if M else b["kesim"], "uretim": A.get("uretim") or uretim}      # ekran motorla aynı kesimi arar
    A["eksik"] = [*A.get("eksik", []), *b["eksik"]]
    arsiv, (e, yeniden) = {}, zincir_sonu(D, g)
    if e and e["gun"] == g:                                               # aynı günün ikinci çalışması ilk arşive dokunmaz
        var = {"a7": rapor, "g7": M, "j7": J, "k7": (Y or {}).get("defter"), "kar": (snow or {}).get("weeks")}
        if L := [a for a in e["eksik"] if var.get(a)]:
            not_.append(f"Bu günün arşivi ilk çalışmada eksik yazıldı ve değişmez; sonradan gelen parçalar: {', '.join(L)}")
    else:
        try:
            B = ar.kur({"gun": G, "klasor": k, "motor": M, "y7j": J, "y7k": Y, "rapor": rapor, "snow": snow, "onceki": e, "yeniden": yeniden})
            arsiv = {f"arsiv/gun/{g}": d("arsiv_gun"), "arsiv": d("arsiv")}
            boy = (e or {}).get("bayt", 0) + _yaz(d("arsiv_gun"), B)
            _yaz(d("arsiv"), {"sema": 1, "gun": g, "oz": B["oz"], "adet": (e or {}).get("adet", 0) + 1, "bayt": boy, "eksik": [x["ad"] for x in B["eksik"]]})
            if (top := boy + 2 * sum(p.stat().st_size for p in harita)) > DEPO_UYARI:
                not_.append(f"Motorun veritabanındaki payı {top / 1e6:.0f} MB; arşivin eski günleri indirilip silinmeli.")
        except Exception as x:  # noqa: BLE001  arşiv düşerse zincir bir sonraki sabah öncekine bağlanır
            arsiv = {}
            not_.append(f"arşiv: {type(x).__name__}: {x}"[:300])
            A["eksik"].append({"ad": "Günün arşivi", "neden": "Bu sabah yazılamadı; tahmin sonradan puanlanamaz."})
    if M:
        koy("motor", M)
        koy("motor_hafiza", H)
        if b["hafiza_bozuk"]:
            koy("motor_hafiza_bozuk", D["motor_hafiza"]["data"])
    koy("analiz", A)
    koy("durum", durum(g, b["surum"], b["kesim"], eski, D, J, Y, A.get("karsi"), rapor, H, [a for a in ADIM if tam(a)]))
    if I:
        w = D.get("isaret", {}).get("data") or {}
        meta = {a: I["meta"].get(a, []) for a in ("katalog", "olgu", "yz", "yj", "ye", "senaryo")}
        koy("isaret", I | {"uretim": uretim, "meta": meta, "onceki": {"surum": w["surum"], "n": w["n"]} if takimlar(D)[0] else None, "adim": adim})
        if "isaret" not in son:
            raise ValueError("işaret belgesi sınırı aştı")
    return harita, son, arsiv, {"not": not_, "indirme_mb": round(mb), "eksik": [x["ad"] for x in A.get("eksik", [])]}


# --- komut ------------------------------------------------------------------------------------------------

def _girdi(girdi, D: dict, gun: str) -> tuple[Path | None, dict | None, dict | None]:
    """(motorun girdi dosyası, bugünün raporu, ana raporun kar belgesi); bugüne ait olmayan kullanılmaz. Rapor bu çalışmada üretilmediyse ("zaten yayında") depodakidir."""
    k = Path(girdi or "/yok")
    p = k / "gunluk35" / "girdi" / f"{gun}.json"
    p = p if (_oku(p) or {}).get("bugun") == gun else None
    r = next((x for x in (_oku(k / "gunluk35" / "yayin_rapor.json"), D.get("rapor", {}).get("data")) if x and x.get("gun") == gun), None)
    return p, r, _oku(k / "snow.json")


def _calistir(depo, girdi, dunya, cikti, kesim, sure) -> dict:
    an = gn.an(kesim) if kesim else datetime.now(timezone.utc)
    an = an.replace(second=0, microsecond=0)
    gun, kes, c = str(an.astimezone(ZoneInfo(TZ)).date()), gn.yaz(an), Path(cikti).resolve()
    taban, bos = {"gun": gun, "kesim": kes}, {"n": 0, "dosya": []}
    D, eksik = temizle(depo_oku(depo), gun)
    I, P = (D.get(a, {}).get("data") or {} for a in ("isaret", "durum"))
    if I.get("gun") == gun and gn.an(I["kesim"]) >= an:
        return taban | {"durum": "bu sabah zaten tamam", "surum": I.get("surum"), "cagri": bos}
    if max(I.get("gun") or "", P.get("gun") or "") > gun:
        return taban | {"durum": "hata", "neden": "Veritabanında daha yeni bir günün kaydı var; eski gün yazılmaz.", "cagri": bos}
    for a in ("harita", "motor", "gunluk35", "cagri", "belge", "kayit"):    # yalnız bu komutun kendi alt klasörleri
        shutil.rmtree(c / a, ignore_errors=True)
    surum, eski = yeni_surum(an, D), onceki(D, gun)
    gp, rapor, snow = _girdi(girdi, D, gun)
    (c / "motor").mkdir(parents=True)
    H, neden = hafiza_sec(D, gun)
    eksik += [{"ad": "Sistemlerin geçmişi", "neden": neden}] if neden else []
    _yaz(c / "motor" / "onceki.json", H)
    sure = max(300, sure or SINIR_SN)
    b = {"gun": gun, "kesim": kes, "surum": surum, "cikti": c, "klasor": c / "harita", "motor": c / "motor", "girdi": gp, "dunya": Path(dunya).resolve() if dunya and Path(dunya).is_dir() else None, "onceki_gun": eski.get("gun"), "onceki_j": None, "onceki_k": None,
         "kat": round(min(1, max(.1, (sure - PAKET_PAY - HESAP_PAY) / ADIM["indir"][0])), 2), "eksik": eksik, "hafiza_bozuk": bool(neden) and "motor_hafiza" in D}
    if eski.get("y7j") or eski.get("rejim"):
        b["onceki_j"] = c / "motor" / "onceki_y7j.json"
        _yaz(b["onceki_j"], {"y7j": eski.get("y7j"), "rejim": eski.get("rejim")})
    if y := P.get("y7k"):                                                  # 7K kendi "dün"ünü durumunun içinde taşır; aynı sabahın durumu da verilir
        b["onceki_k"] = c / "motor" / "onceki_y7k.json"
        _yaz(b["onceki_k"], y)
    elif ((_oku(KOK / "havadrm/data/sabah35/y7k_ilk.json") or {}).get("gun") or "9") < gun:
        b["onceki_k"] = "tohum"
    S = Surecler(c / "kayit", sure)
    L, harita, son, arsiv, bilgi = [], [], {}, {}, {"not": []}
    try:
        eskisi = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143)) if threading.current_thread() is threading.main_thread() else None
        hesapla(S, b)
        ilk = {*(P.get("tamam") if isinstance(P.get("tamam"), list) else [])} if P.get("gun") == gun else set()
        daha_az = sorted(ilk - {a for a, x in S.sonuc.items() if x["durum"] == "tamam"}) if ilk > {a for a, x in S.sonuc.items() if x["durum"] == "tamam"} else []
        if not daha_az:
            harita, son, arsiv, bilgi = belgeler(S, b, D, eski, rapor, snow)
            L = plan(D, c, gun, surum, harita, son, arsiv) if harita or son else []
    finally:
        S.kapat()
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, eskisi or signal.SIG_DFL)
    yazilan = {YOL + a for a in son}
    out = taban | {"surum": surum} | ({"durum": "bu sabah zaten tamam", "neden": f"Bugünün ilk çalışması daha eksiksizdi; bu çalışmada bitmeyenler: {', '.join(daha_az)}. İlk çalışmanın kayıtları kaldı."} if daha_az else {"durum": "hazır"} if L else {
        "durum": "hata", "neden": "35 günlük analizden bu sabah yazılacak bir sonuç çıkmadı; uygulamadaki kayıtlar olduğu gibi kalır." + (f" {x}" if (x := S.sonuc["indir"]["neden"]) else "")}) | {
        "harita": len(harita), "belge": sorted([*son, *arsiv]) if L else [], "cagri": {"n": len(L), "asil": max((x["no"] for x in L if any(y["path"] in yazilan for y in x.get("files", []))), default=0), "bayt": sum(x["bayt"] for x in L), "dosya": [str(c / "cagri" / f"{x['no']:02d}.json") for x in L]},
        "adim": S.sonuc, "olcum": {"sn": round(S.gecen), "bellek_mb": round(S.tepe), "indirme_mb": bilgi.get("indirme_mb")}, "eksik": bilgi.get("eksik", []), "not": bilgi["not"]}
    _yaz(c / "sonuc.json", out)
    return out | {"adim": {a: {q: v for q, v in x.items() if q != "ayrinti" and v is not None} for a, x in S.sonuc.items()}}


def komut(depo, girdi, dunya, cikti, kesim, sure: float | None = None) -> dict:
    """Kısa sonuç; hata yükseltmez. "cagri.dosya" boşsa yapılacak hiçbir şey yoktur ve veritabanı olduğu gibi kalır."""
    try:
        return _calistir(depo, girdi, dunya, cikti, kesim, sure)
    except Exception as e:  # noqa: BLE001  yeni motorun hatası sabah görevini düşürmesin
        traceback.print_exc()
        return {"durum": "hata", "neden": "35 günlük analiz bu sabah yapılamadı; uygulamadaki kayıtlar olduğu gibi kalır.", "ayrinti": f"{type(e).__name__}: {e}"[:400], "cagri": {"n": 0, "dosya": []}}
