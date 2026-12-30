"""7L önizlemesi: uygulamanın kendisi (uygulama/ klasörü, olduğu gibi) ve bir sabahın belgeleri. Ayrı bir kabuk, gün düğmesi ya da sabit tarih yoktur.

  python -m araclar.onizleme7l ÇIKTI KAYNAK [KAYNAK ...]      yerel: sayfaya, belgeleri dosyadan okuyan tek bir betik eklenir (window.claude yerine geçer)
  python -m araclar.onizleme7l ÇIKTI --gercek                 yayımlanacak kopya: sayfaya dokunulmaz, belgeler gerçek veritabanından gelir

KAYNAK: sabah çalışmasının çıktısı. Ya {"files": [{"path", "file_path"}]} yazan bir JSON dosyası ya da belgeleri yol adıyla tutan klasör (gunluk35/isaret.json gibi). Sonra gelen öncekinin aynı adlı belgesini ezer.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

U = Path(__file__).resolve().parent.parent / "uygulama"
SAYFA = (".html", ".js", ".css", ".woff2", ".json", ".png", ".svg", ".webmanifest")
SINIR = 224_000                                                             # bayt: bir belge

# get, onSnapshot ve koleksiyon sıralaması: uygulamanın kullandığı kadar. Öbür yetenekler (görev başlatma gibi) null döner, gerçek önizlemede de böyledir.
BETIK = """// Yalnız yerel deneme: belgeler _db/ klasöründen okunur, hiçbir yere yazılmaz.
(() => {
  const D = new Map(), L = new Map(), okunan = [];
  const al = async (yol) => { okunan.push(yol); if (!D.has(yol)) { const r = await fetch(`_db/${yol}.json`); D.set(yol, r.ok ? await r.json() : undefined); } const v = D.get(yol); return { exists: v !== undefined, data: () => v }; };
  const doc = (yol) => ({ get: () => al(yol), set: async (v) => yaz(yol, v), onSnapshot(cb, hata) { const f = () => al(yol).then(cb, hata); L.set(yol, [...(L.get(yol) || []), f]); f(); return () => L.set(yol, (L.get(yol) || []).filter((x) => x !== f)); } });
  const yaz = (yol, v) => { D.set(yol, v === null ? undefined : v); for (const f of L.get(yol) || []) f(); };
  const kol = (ad, s = null, n = 1e9) => { const oku = async () => { const x = await al(`${ad}/_liste`), v = (x.data() || []).slice(); if (s) v.sort((a, b) => (a[s[0]] < b[s[0]] ? -1 : 1) * (s[1] === "desc" ? -1 : 1)); return { docs: v.slice(0, n).map((d) => ({ data: () => d })) }; }; return { orderBy: (a, y) => kol(ad, [a, y], n), limit: (m) => kol(ad, s, m), where: () => kol(ad, s, n), get: oku, onSnapshot(cb, hata) { oku().then(cb, hata); return () => {}; } }; };
  window.claude = { use: async (ad) => (ad === "db" ? { doc, collection: (ad2) => kol(ad2) } : null) }; window.onizleme = { yaz, okunan };
})();
"""


def kopya(cikti: Path) -> None:
    """Uygulama klasörünün yayımlanan dosyaları; hiçbiri değiştirilmez."""
    cikti.mkdir(parents=True, exist_ok=True)
    for p in sorted(U.rglob("*")):
        if p.is_file() and p.suffix in SAYFA:
            (cikti / p.relative_to(U)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, cikti / p.relative_to(U))


def belgeler(kaynak: list[Path]) -> dict[str, Path]:
    """Belge yolu → dosya."""
    B = {}
    for k in kaynak:
        if k.is_dir():
            B |= {str(p.relative_to(k).with_suffix("")): p for p in sorted(k.rglob("*.json"))}
        else:
            B |= {f["path"]: Path(f["file_path"]) for f in json.loads(k.read_text(encoding="utf-8"))["files"] if f.get("file_path")}
    return B


def yerel(cikti: Path, kaynak: list[Path]) -> dict:
    B, buyuk, kol = belgeler(kaynak), [], {}
    shutil.rmtree(cikti / "_db", ignore_errors=True)
    for yol, p in B.items():
        if not re.fullmatch(r"[\w./-]+", yol) or ".." in yol:
            raise ValueError(f"belge yolu: {yol}")
        h = cikti / "_db" / f"{yol}.json"
        h.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, h)
        if p.stat().st_size > SINIR and yol.startswith("gunluk35/"):
            buyuk.append([yol, p.stat().st_size])
        if yol.count("/") == 1 and not yol.endswith("/_liste"):
            kol.setdefault(yol.split("/")[0], []).append(p)
    for ad in ("history", "radar_karne", "kar_guncel"):                       # uygulamanın koleksiyon olarak okudukları
        if ad in kol and f"{ad}/_liste" not in B:
            (cikti / "_db" / ad / "_liste.json").write_text(json.dumps([json.loads(p.read_text(encoding="utf-8")) for p in kol[ad]], ensure_ascii=False), encoding="utf-8")
    (cikti / "onizleme_db.js").write_text(BETIK, encoding="utf-8")
    s = (cikti / "index.html").read_text(encoding="utf-8")
    yer = s.index("<script")
    (cikti / "index.html").write_text(s[:yer] + '<script src="onizleme_db.js"></script>\n' + s[yer:], encoding="utf-8")
    return {"belge": len(B), "bayt": sum(p.stat().st_size for p in B.values()), "buyuk_belge": len(buyuk), "en_buyuk": max(buyuk, key=lambda x: x[1], default=None)}


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("cikti", type=Path)
    a.add_argument("kaynak", type=Path, nargs="*")
    a.add_argument("--gercek", action="store_true")
    a = a.parse_args()
    if a.gercek == bool(a.kaynak):
        raise SystemExit("ya KAYNAK ver ya da --gercek")
    kopya(a.cikti)
    s = {"belge": 0} if a.gercek else yerel(a.cikti, a.kaynak)
    D = [p for p in a.cikti.rglob("*") if p.is_file() and "_db" not in p.parts]
    print(json.dumps({"cikti": str(a.cikti), "dosya": len(D), "sayfa_bayt": sum(p.stat().st_size for p in D), **s}, ensure_ascii=False))


if __name__ == "__main__":
    main()
