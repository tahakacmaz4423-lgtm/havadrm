import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np
from havadrm.analysis import erken, jet, tasinim, profil, regime
from havadrm.sources import ensemble, teleconnections as tc, mjo
from havadrm.net import FetchError

T=datetime(2026,12,28)
D=T.date()
DAY=timedelta(days=1)

def case(offset=7,ec="+",again=True):
    w={"start":str(D+offset*DAY),"end":str(D+(offset+6)*DAY)}
    h={**w,"duzey":"kıpırdanma","puan":5,"iz":[[str(D-DAY*4),5],[str(D),5]] if again else [[str(D),5]],
       "isaret":[dict(ad=a,k=k,g=2,kar=2.,ec=ec,tekrar=again) for k,a in (("balkan","Balkanlarda soğuk"),("ncp","Kuzeyli akış"),("oluk","Oluk"))]}
    fc=[dict(date=str(D+i*DAY),v=-1,lo=-2,hi=1) for i in range(1,25)]
    return {"yorum":{"weeks":[w]},"hareket":{"kosu":str(D),"ec_kosu":str(D-DAY),"haftalar":[h]},
            "series":{"ao":{"forecast":fc},"mjo":{"observed":[dict(date=str(D-11*DAY),phase=7,amp=1.4)]}}}

def sounding():
    h={k:[-4.] for k in profil.FIELDS}
    h.update(surface_pressure=[990.],precipitation=[1.],temperature_925hPa=[3.],dew_point_925hPa=[2.])
    return h

def fields():
    ts=[T+timedelta(hours=i*6+3) for i in range(28)]
    data=[{jet.W:np.full((31,28),15.),jet.P:np.full((31,28),1010.)} for i in range(5)]
    data[2][jet.W][:10,:2]=45
    data[0][jet.P][:10,5:7]=1006
    return ts,data

class Early(unittest.TestCase):
    def test_concordance(self):
        e=erken.build(case(),D)
        a=e["weeks"][0]
        self.assertEqual(e["focus"],a["start"])
        self.assertEqual(a["level"],"Bağımsız modellerle destekleniyor")
        self.assertEqual(a["indices"]["ao"]["mixed"],7)
        self.assertIn("Yalnız 21"," ".join(a["lines"]))

    def test_contradiction(self):
        self.assertEqual(erken.build(case(ec="−"),D)["weeks"][0]["level"],"Modeller ayrışıyor")
        self.assertEqual(erken.build(case(ec=None,again=False),D)["weeks"][0]["level"],"İlk işaret")
        self.assertEqual(erken.build(case(ec=None),D)["weeks"][0]["level"],"Tekrarlanan sinyal")

    def test_stale(self):
        c=case()
        c["hareket"]["kosu"]=str(D-3*DAY)
        self.assertIsNone(erken.build(c,D)["focus"])

    def test_far(self):
        e=erken.build(case(21),D)
        self.assertIsNone(e["focus"])
        self.assertEqual(e["weeks"][0]["indices"],{})

    def test_jet_timing(self):
        ts,d=fields()
        w=jet.compute(d,ts,D)[str(D)]
        self.assertEqual([w["low"],w["south"],w["joint"]],[.323,.323,0.])
        d[0][jet.P][:5,:2]=1005
        self.assertEqual(jet.compute(d,ts,D)[str(D)]["joint"],.161)

    def test_jet_response(self):
        ts,data=fields()
        a=[]
        for p,x in zip(jet.POINTS,data):
            h={"time":[t.isoformat() for t in ts]}
            for k,m in x.items():
                h.update({k+("_member%02d"%i if i else ""):v.tolist() for i,v in enumerate(m)})
            a.append(dict(latitude=p[0],longitude=p[1],hourly=h))
        self.assertEqual(jet.sample(a,D)[str(D)]["members"],31)
        a[0]["longitude"]=0
        with self.assertRaises(FetchError):jet.sample(a,D)

    def test_jet_invalid(self):
        ts,d=fields()
        d[0][jet.P][:9,1]=np.nan
        with self.assertRaises(FetchError):jet.compute(d,ts,D)

    def test_thermal(self):
        h=sounding()
        a=profil.profile(h,0)
        self.assertEqual(a["warm"],[925])
        self.assertNotIn(1000,[s[0] for s in a["col"]])
        self.assertIn("eriyebilir",a["text"])
        h["dew_point_850hPa"]=[None]
        self.assertIsNone(profil.profile(h,0))

    def test_valid_times(self):
        h={k:v*74 for k,v in sounding().items()}
        h["time"]=[(T+timedelta(hours=i)).isoformat() for i in range(74)]
        h["precipitation"][24]=4
        h["precipitation"][73]=9
        a=profil.select(dict(hourly=h),T.replace(tzinfo=ZoneInfo("Europe/Istanbul")))
        self.assertEqual([r["mm"] for r in a],[4.,1.,1.])
        self.assertEqual([r["n"] for r in a],[24]*3)

    def test_profile_archive_first(self):
        """Profil önce kotasız arşivden okunur; saat, basınç ve çiy noktası doğru yere yazılır."""
        now=T.replace(tzinfo=ZoneInfo("Europe/Istanbul"))
        def series(jobs,points,start,end):
            t=np.arange(start.timestamp()//3600-1,end.timestamp()//3600+2)
            val=dict(temperature_2m=2.,relative_humidity_2m=100.,precipitation=0.,pressure_msl=1010.)
            out={j:(t,np.full((1,len(t)),val.get(j[1],-5. if j[1].startswith("temp") else 100.))) for j in jobs}
            out[("ncep_gfs013","precipitation")][1][0][1+5]=3.
            return out
        with patch.object(profil,"now_local",return_value=now),patch.object(profil.om,"series",side_effect=series),\
             patch.object(profil.om,"yuzey",return_value=[80.]),patch.object(profil,"fetch_json",side_effect=AssertionError("API çağrılmamalı")):
            a=profil.load()
        self.assertEqual([r["n"] for r in a],[24]*3)
        self.assertEqual((a[0]["mm"],a[0]["t"][:16]),(3.,"2026-12-28T05:00"))
        self.assertAlmostEqual(a[0]["col"][0][0],1000.1,delta=.3)
        self.assertAlmostEqual(a[0]["col"][0][2],2.,delta=.05)

    def test_profile_api_fallback(self):
        h={k:v*80 for k,v in sounding().items()}
        h["time"]=[(T+timedelta(hours=i)).isoformat() for i in range(80)]
        y=dict(latitude=41,longitude=29,utc_offset_seconds=10800,hourly_units={k:profil.dogrula.beklenen(k) for k in profil.FIELDS},hourly=h)
        with patch.object(profil,"now_local",return_value=T.replace(tzinfo=ZoneInfo("Europe/Istanbul"))),\
             patch.object(profil,"_arsiv",side_effect=FetchError("yok")),patch.object(profil,"fetch_json",return_value=y):
            self.assertEqual(len(profil.load()),3)

    def test_dry_noise(self):
        """AIFS'in −0,05 mm'lik gürültüsü üyeyi düşürmez; gerçek bozuk değer düşürür."""
        a=np.array([[0.,-.05,2.],[0.,-5.,0.]])
        m=ensemble._kuru({"merkez":{"data":{"precipitation":a}}})["merkez"]["data"]["precipitation"]
        self.assertEqual(m.tolist(),[[0.,0.,2.],[0.,-5.,0.]])

    def test_flow(self):
        ts=[T+timedelta(hours=6*i) for i in range(12)]
        pts={k:dict(times=ts,data={v:np.full((2,12),n) for v,n in
            dict(temperature_850hPa=2.,wind_direction_850hPa=180.,wind_speed_850hPa=9.).items()}) for k in ["istanbul","balkan","kirim"]}
        a=pts["balkan"]["data"]
        a["temperature_850hPa"][:,0]=-12.
        a["wind_direction_850hPa"][:,1]=0.
        pts["istanbul"]["data"]["temperature_850hPa"][0,8]=-10
        self.assertEqual(tasinim.scan(pts)[D]["gate"],0.)
        a["wind_direction_850hPa"][:,0]=0.
        self.assertEqual(tasinim.scan(pts)[D]["both"],.5)

    def test_csv(self):
        fc=tc.parse_gefs_csv("date,m1,m2,ensmean\n2026-12-28,-2,1,-0.5")
        self.assertEqual(fc["members"],[[-2.,1.]])
        x="lead,member,time,ao_index,valid_time\n1,1,2026-12-27,1,2026-12-28\n1,1,2026-12-27,1,2026-12-28\n1,2,2026-12-27,-1,2026-12-28"
        self.assertEqual(tc.parse_gefs_csv(x)["mean"],[0.])

    def test_no_lookahead(self):
        self.assertIsNone(regime.index_value({"observed":[(D,1.)],"forecast":{"dates":[D+3*DAY],"mean":[-2.]}},D+DAY))
        self.assertEqual(mjo.parse_rmm("2026 12 25 1.5 0 4 nan"),[])

    def test_isolated_failure(self):
        with patch.object(tc,"load_observed",side_effect=[FetchError("test"),[(D,0)],[(D,0)]]),patch.object(tc,"load_forecast",return_value=None):
            self.assertIn("nao",tc.load_all())
