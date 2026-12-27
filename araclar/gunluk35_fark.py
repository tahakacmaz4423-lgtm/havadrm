"""İki 35 günlük girdiyi (aynı an, ayrı sürüm) karşılaştırır: değişen üye sayıları, günün koşusu ve takip kayıtlarının kararı. Hiçbir şey yazmaz, ağ kullanmaz.

  python araclar/gunluk35_fark.py ESKİ.girdi.json YENİ.girdi.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
KAPI = ("gecis", "sira", "balkan_kapi", "kirim_kapi")                  # sonraki 48 saatle birlikte okunur; koşusu günün ötekilerinden ayrı olabilir
KONU = {"kar": "kar", "birikme": "birikme", "soguma": "İstanbul'da −8 °C", "yagis": "yağış", "birlikte": "soğuk ve yağış birlikte", "deniz": "deniz etkisi", "gecis": "soğuk geçiş", "sira": "geçiş ve soğuma",
        "balkan_kapi": "Balkan kapısı", "kirim_kapi": "Kırım kapısı", "blok": "blokaj", "oluk": "oluk", "sirt": "sırt", "kuzeyli": "kuzeyli"}


def kosu(G: dict, u: str, g: str, k: str) -> list | None:
    r = (G.get("uyeler") or {}).get(u, {}).get("kapi", {}).get(g, {}) if k in KAPI else {}
    return [r["kosu"]] if r.get("kosu") else G["koken"].get(u, {}).get("gun", {}).get(g)


def farklar(E: dict, Y: dict) -> list[tuple]:
    out = []
    for u in sorted(set(E["urunler"]) | set(Y["urunler"])):
        A, B = (x["urunler"].get(u, {}).get("gun", {}) for x in (E, Y))
        for g in sorted(set(A) | set(B)):
            for k, ad in KONU.items():
                a, b = A.get(g, {}).get(k), B.get(g, {}).get(k)
                if a != b:
                    out.append((u, g, ad, a, b, kosu(E, u, g, k), kosu(Y, u, g, k)))
    return out


if __name__ == "__main__":
    from datetime import date

    from havadrm.analysis import uyari
    E, Y = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    n = lambda v: "yok" if v is None else "/".join(map(str, v))
    k = lambda v: " + ".join(x[5:13].replace("T", " ") + "Z" for x in v or []) or "kaynak bildirmiyor"
    print("| Model | Gün | Gösterge | Önce | Sonra | Günün koşusu önce | Sonra |\n|---|---|---|---|---|---|---|")
    for u, g, ad, a, b, ka, kb in farklar(E, Y):
        print(f"| {u} | {g} | {ad} | {n(a)} | {n(b)} | {k(ka)} | {k(kb)} |")
    for ad, X in (("önce", E), ("sonra", Y)):
        for o in (X.get("takip") or {}).get("olay", []):
            m, r = uyari.izler(o), uyari.karar(o, date.fromisoformat(X["bugun"]))
            print(f"\n{ad}, kayıt {o['id']} ({o['orta']}): eşleşme {m[0]}; eşleşmeyen {m[1]}; bu sürümün kararı: {r['haller']}, eşleşme {r['eslesme']['durum']}, haber {'evet' if r['haber'] else 'hayır'}{': ' + r['neden'] if r['neden'] else ''}")
