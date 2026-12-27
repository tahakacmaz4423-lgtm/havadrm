"""python -m araclar.dallar35_prova GİRDİ [--gun YYYY-AA-GG] [--json]"""
import argparse
import json
from pathlib import Path
from havadrm.analysis.dallar35 import analiz, DALLAR

AD = dict(zip(DALLAR,("Serin ve düşük","Serin ve yüksek","Ilık ve düşük","Ilık ve yüksek",
                      "İşaret değişimi veya sıfır","Öncü veri eksik")))
URUN = {"gefs16":"GEFS günlük","ifs_ens":"IFS günlük","gefs35":"GEFS 00 UTC"}
def metin(R,d):
    L=[d+" için senaryolar", "İki öncü günde Balkanlar 850 hPa sıcaklığı ve Türkiye–Balkan 500 hPa yüksekliği normale göre karşılaştırıldı.",
       "Üye sayıları olasılık değildir. İki GEFS satırı aynı ailedendir."]
    def say(x):
        e,h,b=x
        return ("ölçülemedi" if not e+h else f"{e} evet, {h} hayır") + (f", {b} belirsiz" if b else "")
    for k,x in R["gunler"][d].items():
        L.append("")
        L.append(URUN[k]+" · "+x.get("kosu",""))
        if "neden" in x:
            L.append(x["neden"])
            continue
        L.append("Öncü günler "+" ve ".join(x["oncu"]))
        if x["yerel_not"]:
            L.append(x["yerel_not"])
        for g,z in x["gruplar"].items():
            if not z["n"]: continue
            s=f"{AD[g]} · {z['n']} üye"
            if z["duyarlilikta_kalan"] is not None:
                s+=f" · daha sıkı sınırda kalan {z['duyarlilikta_kalan']}"
            L.extend([s, "  Kar eşiği, dört noktadan herhangi birinde "+say(z["yerel"]["kar"]),
                      "  Kar eşiği, merkezde "+say(z["yerel"]["merkez"])])
    L.extend(["","Daha sıkı sınır için her iki gün aynı yönde 1 °C ve 20 m aşılmalı. Bu bir duyarlılık denemesidir.",
              "Kar ile birlikte görülme, neden veya tahmin başarısı göstermez. Bildirim üretilmez."])
    return "\n".join(L)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("girdi",type=Path)
    p.add_argument("--gun")
    p.add_argument("--json",action="store_true")
    v=p.parse_args()
    G=json.loads(v.girdi.read_text(encoding="utf-8"))
    R=analiz(G)
    d=v.gun or (G.get("pencere") or {}).get("start") or next(iter(R["gunler"]))
    if d not in R["gunler"]:
        p.error("gün 1–35 aralığında olmalı")
    print(json.dumps(R,ensure_ascii=False,allow_nan=False) if v.json else metin(R,d))
