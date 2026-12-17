"""Komut satırı: `python -m havadrm rapor` veya `python -m havadrm sunucu`."""
from __future__ import annotations

import argparse
import json
import logging
import sys


def main() -> None:
    ap = argparse.ArgumentParser(prog="havadrm", description="İstanbul kar potansiyeli analizi")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("rapor", help="Terminalde rapor")
    r.add_argument("--json", action="store_true", help="Ham JSON çıktısı")
    st = sub.add_parser("statik", help="Telefon/GitHub Pages için statik site üret")
    st.add_argument("--cikti", default="site", help="Çıktı klasörü")
    s = sub.add_parser("sunucu", help="Web paneli başlat")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    if args.cmd == "sunucu":
        import uvicorn
        uvicorn.run("havadrm.api:app", host=args.host, port=args.port)
        return

    if args.cmd == "statik":
        build_static(args.cikti)
        return

    from .report import build_report_json
    rep = build_report_json()
    if getattr(args, "json", False):
        json.dump(rep, sys.stdout, ensure_ascii=False, indent=1)
        return
    print_report(rep)


def build_static(out: str) -> None:
    """report.json + panel dosyalarını tek klasöre yazar (sunucu gerekmez)."""
    import shutil
    from pathlib import Path

    from .report import build_report_json

    web = Path(__file__).parent / "web"
    dst = Path(out)
    (dst / "static").mkdir(parents=True, exist_ok=True)
    rep = build_report_json()
    (dst / "report.json").write_text(json.dumps(rep, ensure_ascii=False))
    html = (web / "index.html").read_text().replace('data-mode="server"', 'data-mode="static"')
    (dst / "index.html").write_text(html)
    for f in ("app.js", "style.css"):
        shutil.copy(web / f, dst / "static" / f)
    (dst / ".nojekyll").write_text("")
    print(f"Statik site yazıldı: {dst.resolve()} ({len(rep['days'])} gün, {len(rep['errors'])} veri uyarısı)")
    for e in rep["errors"]:
        print("  uyarı:", e)


def print_report(rep: dict) -> None:
    print(f"\nİSTANBUL KAR POTANSİYELİ — {rep['generated']}\n")
    c = rep.get("commentary") or {}
    if c:
        print("UZMAN DEĞERLENDİRMESİ")
        print("  " + c["verdict"])
        for w in c["windows"]:
            print("  • " + w["text"])
        for ptxt in c["paragraphs"]:
            print("  " + ptxt)
        print("  İzlenecekler:")
        for wtxt in c["watch"]:
            print("   - " + wtxt)
        print()
    print(rep["headline"]["text"], "\n")
    print("BÜYÜK ÖLÇEK SİNYALLERİ")
    for c in rep["signals"]:
        print(f"  [{c['status']:>11}] {c['title']}: {c['text']}")
    print("\nGÜNLÜK OLASILIK (≥1 cm kar, İstanbul'un herhangi bir yerinde)")
    print("  tarih       olasılık  ens.   rejim  klim.  kategori    güven   kaynak")
    for d in rep["days"]:
        pe = f"{100*d['p_ensemble']:4.0f}%" if d["p_ensemble"] is not None else "   - "
        print(f"  {d['date']}  {100*d['p']:5.0f}%   {pe}  {100*d['p_regime']:4.0f}%  {100*d['base']:4.0f}%  "
              f"{d['category']:<10}  {d['confidence']:<6}  {d['source']}")
    pot = [d for d in rep["days"] if d["date"] in rep["potential_days"]]
    if pot:
        print("\nPOTANSİYEL GÜNLER VE GEREKÇELERİ")
        for d in sorted(pot, key=lambda x: x["date"]):
            print(f"\n  {d['date']} — %{round(100*d['p'])} ({d['category']}, güven: {d['confidence']})")
            for r in d["reasons"]:
                print(f"    {r['k']} {r['t']}")
    if rep["errors"]:
        print("\nUYARI — alınamayan veriler:")
        for e in rep["errors"]:
            print("  -", e)


if __name__ == "__main__":
    main()
