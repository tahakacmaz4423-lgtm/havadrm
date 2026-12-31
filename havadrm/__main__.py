"""Komut satırı: `python -m havadrm rapor` ya da `python -m havadrm uygulama`."""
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
    u = sub.add_parser("uygulama", help="Kişisel uygulamanın veri dosyalarını üret")
    u.add_argument("--parca", choices=("radar", "kar", "hepsi"), default="hepsi")
    u.add_argument("--gecmis", help="Önceki raporlar (history koleksiyonu, satır başına bir belge): bildirim kararı için")
    u.add_argument("--cikti", default="uygulama_veri", help="Çıktı klasörü")
    u.add_argument("--gunluk35", metavar="KLASÖR", help="Deneme: günde bir kez 35 günlük analiz raporunu bu klasöre yaz (kapalıysa hiçbir şey değişmez)")
    u.add_argument("--gunluk35-gecmis", metavar="DOSYA", help="Deneme: önceki sabahın 35 günlük analiz kaydı; verilirse saklanacak yeni kayıt çıktıda bildirilir")
    a = sub.add_parser("gunluk35", help="Deneme: kayıtlı girdiden 35 günlük analizi üret ya da bugünün raporunu göster; ağ kullanmaz")
    a.add_argument("--klasor", required=True, help="Raporların, girdilerin ve deneysel geçmişin klasörü")
    a.add_argument("--girdi", help="Kayıtlı girdi dosyası; verilmezse yalnız bugünün raporu okunur")
    y = sub.add_parser("gunluk35-yayin", help="Deneme: 35 günlük raporu uygulamaya yazılacak ayrı belgeler olarak üret; ana rapora dokunmaz")
    y.add_argument("--gecmis", required=True, help="Ana geçmiş (history koleksiyonunun dökümü); yalnız okunur")
    y.add_argument("--depo", required=True, help="gunluk35 koleksiyonunun dökümü; ilk çalıştırmada boş dosya")
    y.add_argument("--cikti", default="gunluk35_veri", help="Çıktı klasörü")
    y.add_argument("--motor7g", action="store_true", help="Deneme: 7G atmosfer motorunu da çalıştır (kapalı gelir); belgeleri ayrı anahtarda döner")
    y.add_argument("--dunya", metavar="KLASÖR", help="Zaten inen dünya alanlarını bu klasöre bırak; `sabah35` oradan okur, rapor değişmez")
    y.add_argument("--ana-kup", metavar="KLASÖR", help="Aynı sabah çalışan ana raporun .cache klasörü; ECMWF üye küpü oradan çevrilir, ikinci kez inmez")
    s = sub.add_parser("sabah35", help="35 günlük motorun sabah akışı: koşu seçimi, tek indirme, senaryolar, haritalar, yazma planı; veritabanına yazmaz")
    s.add_argument("--depo", required=True, help="gunluk35 koleksiyonunun dökümü; ilk çalıştırmada boş dosya")
    s.add_argument("--girdi", required=True, help="Aynı sabahın `gunluk35-yayin` çıktı klasörü")
    s.add_argument("--dunya", help="`gunluk35-yayin --dunya` klasörü; yoksa ya da boşsa alanlar indirilir")
    s.add_argument("--cikti", default="sabah35_veri", help="Çıktı klasörü")
    s.add_argument("--kesim", help="UTC an, ör. 2026-12-30T05:41Z; verilmezse şimdi")
    s.add_argument("--sure", type=float, help="Komutun en çok süresi, sn (varsayılan 780); görev sınırının altında kalmalı")
    n = sub.add_parser("nobet", help="Kar beklenen saatlerde radarı tazele, kar yaklaşınca bitip haber metnini yaz")
    n.add_argument("--cikti", default="uygulama_veri", help="Çıktı klasörü")
    n.add_argument("--dakika", type=float, default=105, help="En çok ne kadar sürsün")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    if args.cmd == "uygulama":
        from .app_data import build
        json.dump(build(args.parca, args.cikti, args.gecmis, gunluk35=args.gunluk35, gunluk35_gecmis=args.gunluk35_gecmis), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return

    if args.cmd == "gunluk35":
        from . import gunluk35
        print(gunluk35.komut(args.klasor, args.girdi))
        return

    if args.cmd == "gunluk35-yayin":
        from .gunluk35_yayin import yayinla
        json.dump(yayinla(args.gecmis, args.depo, args.cikti, motor7g=args.motor7g, dunya=args.dunya, ana_kup=args.ana_kup), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return

    if args.cmd == "sabah35":
        from .sabah35.akis import komut
        json.dump(komut(args.depo, args.girdi, args.dunya, args.cikti, args.kesim, args.sure), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return

    if args.cmd == "nobet":
        from .nobet import tut
        json.dump(tut(args.cikti, args.dakika), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return

    from .report import build_report_json
    rep = build_report_json()
    if getattr(args, "json", False):
        json.dump(rep, sys.stdout, ensure_ascii=False, indent=1)
        return
    print_report(rep)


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
