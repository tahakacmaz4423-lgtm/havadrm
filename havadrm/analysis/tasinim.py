"""Aynı üye ve aynı anda geçit sıcaklığı ile rüzgârı. Sonraki 6–48 saatte İstanbul soğuğu."""
from datetime import timedelta
import numpy as np
from .thermo import in_sector
from .outbreak import NE_SECTOR, NW_SECTOR, NE_T850, NW_T850, IST_T850


def scan(pts):
    ts=pts["istanbul"]["times"]
    if len(ts)<9 or any(b-a!=timedelta(hours=6) for a,b in zip(ts,ts[1:])):
        return {}
    if any(pts[k]["times"]!=ts for k in ("balkan","kirim")):
        return {}
    t=pts["istanbul"]["data"]["temperature_850hPa"]
    good=np.isfinite(t)
    targets=t<=IST_T850
    windows=np.lib.stride_tricks.sliding_window_view
    future=windows(targets[:,1:],8,axis=1).any(2)
    valid=windows(good[:,1:],8,axis=1).all(2)
    gates=[]
    for name,limit,sector in [("balkan",NW_T850,NW_SECTOR),("kirim",NE_T850,NE_SECTOR)]:
        data=pts[name]["data"]
        if any(k not in data or data[k].shape!=t.shape for k in ("temperature_850hPa","wind_direction_850hPa","wind_speed_850hPa")):
            return {}
        a,b,c=[data[k][:,:-8] for k in ("temperature_850hPa","wind_direction_850hPa","wind_speed_850hPa")]
        valid &= np.isfinite(a)&np.isfinite(b)&np.isfinite(c)&(c>=0)
        gates.append((a<=limit)&in_sector(b,sector)&(c>=5))
    rows={}
    for d in sorted({v.date() for v in ts[:-8]}):
        ix=[i for i,v in enumerate(ts[:-8]) if v.date()==d]
        if len(ix)!=4:
            continue
        use=valid[:,ix].all(1)
        if not use.any() or use.mean()<.8:
            continue
        nw,ne=[(g[:,ix]&future[:,ix]).any(1)[use] for g in gates]
        gate=(gates[0][:,ix]|gates[1][:,ix]).any(1)[use]
        rows[d]={"nw":float(nw.mean()),"ne":float(ne.mean()),"both":float((nw|ne).mean()),
                 "gate":float(gate.mean()),"n":int(use.sum())}
    return rows
