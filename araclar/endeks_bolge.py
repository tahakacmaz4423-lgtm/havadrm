"""Sadece mevcut desen_egitim önbelleğinden bölgesel haftalar. İndirme yok."""
import argparse
import calendar
import csv
from datetime import date
from pathlib import Path
import numpy as np

from araclar import endeks_kosul as k


def yil_oku(kok,alan,y):
    if alan not in ("z","t"):
        raise ValueError("Alan")
    p=kok/f"ncep_{alan}_{y}.npy"
    A=np.load(p,allow_pickle=False,mmap_mode="r")
    n=365+int(calendar.isleap(y))
    if A.shape!=(n,13,36) or A.dtype.kind not in "fi":
        raise ValueError(f"{alan} {y} boyut veya tür")
    # Sadece desen_egitim.download düzeni. 80–20K 5 derece, 0–350D 10 derece.
    i=8 if alan=="z" else 7
    B=A[:,i,2:4].astype(float)
    if not np.isfinite(B).all():
        raise ValueError(f"{alan} {y} sayısal eksik")
    if alan=="t" and np.median(B)>150:
        B-=273.15
    lo,hi=(4300,6200) if alan=="z" else (-65,60)
    if B.min()<lo or B.max()>hi:
        raise ValueError(f"{alan} {y} birim veya sınır")
    return {date(y,1,1)+j*k.G:float(b) for j,b in enumerate(B.mean(1))}


def bolge(kok,tarihler):
    gereken={d+j*k.G for d in tarihler for j in range(7)}
    veri={"t":{},"z":{}}
    eksik=[]
    for a in veri:
        for y in sorted({d.year for d in gereken}):
            try:
                veri[a].update(yil_oku(kok,a,y))
            except FileNotFoundError:
                eksik.append(f"{a}{y}")
    rows=[]
    for d in sorted(tarihler):
        hafta=[d+j*k.G for j in range(7)]
        if not all(t in veri[a] for a in veri for t in hafta):
            continue
        rows.append((d,*(round(sum(veri[a][t] for t in hafta)/7,4) for a in ("t","z"))))
    return rows,eksik


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--haftalar",type=Path,required=True)
    p.add_argument("--depo",type=Path,required=True)
    p.add_argument("--cikti",type=Path,required=True)
    a=p.parse_args()
    h=k.oku(a.haftalar)
    k.dogrula(h)
    tarihler={r[1] for r in h}
    rows,eksik=bolge(a.depo,tarihler)
    print(f"Tam hafta {len(rows)}/{len(tarihler)}, eksik yıllık dosya {len(eksik)}")
    if rows:
        with a.cikti.open("x",encoding="utf-8",newline="") as f:
            w=csv.writer(f,lineterminator="\n")
            w.writerow(("hafta","balkan_t850_c","turkiye_z500_m"))
            w.writerows(rows)
