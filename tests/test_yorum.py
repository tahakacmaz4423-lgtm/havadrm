"""Çevrimdışı doğrulama. Gerçek tahmin başarısını ölçmez."""
import json
import unittest
from contextlib import ExitStack
from datetime import date,datetime,timedelta
from unittest.mock import patch
import numpy as np
from havadrm import report, app_data
from havadrm.analysis import snow, yorum, lagged, kendi, candidate
from havadrm.sources import ensemble
from havadrm.config import POINTS, AVRUPA, ECMWF, GEFS, GEM

START = date(2026,12,28)

def point(days=7,n=10):
    t = [datetime(2026,12,28)+timedelta(hours=i) for i in range(days*24+1)]
    a = {k:np.full((n,len(t)),v,float) for k,v in
         dict(temperature_2m=6.,dew_point_2m=5.,temperature_850hPa=-1.,precipitation=0.).items()}
    return {"times":t,"data":a}

def result(p):
    pool={"M":snow.model_daily({"merkez":p},10)}
    core=snow.combine_models(pool)
    return yorum.build({"days":[{"date":d.isoformat(),"p":e["p_snow"],"lead":(d-START).days,"ens":e} for d,e in core.items()]},pool)

def cold(p,ix):
    for k,v in dict(temperature_2m=-1,dew_point_2m=-2,temperature_850hPa=-10).items():
        p["data"][k][ix]=v

class Forecast(unittest.TestCase):
    def test_separate(self):
        p=point();cold(p,np.s_[:,:8]);p["data"]["precipitation"][:,17]=2
        a=result(p)["days"][0]
        self.assertEqual((a["wet"],a["phase"],a["overlap"]),(1,0,0))
        self.assertIn("çakışmıyor",a["text"])
        self.assertIn("yağmur",a["title"])

    def test_snow_above_strong_cold_threshold(self):
        p=point()
        cold(p,np.s_[:,:8])
        p["data"]["temperature_850hPa"][:,6]=-6.
        p["data"]["precipitation"][:,6]=2.
        a=result(p)["days"][0]
        self.assertEqual((a["phase"],a["overlap"]),(1,0))
        self.assertIn("kar koşulları",a["title"])
        self.assertNotIn("çakışmıyor",a["text"])

    def test_midnight(self):
        p=point();cold(p,np.s_[:,24]);p["data"]["precipitation"][:,24]=2
        a,b=result(p)["days"][:2]
        self.assertEqual([a["phase"],b["phase"]],[1,0])

    def test_repeat(self):
        p=point();cold(p,np.s_[:,:]);p["data"]["precipitation"][:3,2::24]=2
        w=result(p)["weeks"][0]
        self.assertEqual(w["any"],.3)
        self.assertEqual(w["wet_days"],2.1)

    def test_different_people(self):
        p=point();cold(p,np.s_[:,:])
        for i in range(7):
            p["data"]["precipitation"][i,24*i+1]=2
        self.assertEqual(result(p)["weeks"][0]["any"],.7)

    def test_missing_member(self):
        p=point();p["data"]["precipitation"][0,1]=np.nan
        p["data"]["precipitation"][1,25]=np.nan
        a=result(p)
        self.assertEqual(a["days"][0]["members"],9)
        self.assertEqual(a["weeks"][0]["paths"],8)

    def test_missing_day(self):
        p=point();p["data"]["dew_point_2m"][:,4]=np.nan
        a=result(p)
        self.assertNotIn("any",a["weeks"][0])
        self.assertEqual(a["weeks"][0]["covered"],6)

    def test_partial(self):
        p=point();p["times"].pop()
        p["data"]={k:v[:,:-1] for k,v in p["data"].items()}
        a=result(p)
        self.assertNotIn("any",a["weeks"][0])
        # 7A.2: 23 saatlik gün tam gün gibi kullanılmaz; başka model de yoksa o güne üye payı yazılmaz
        self.assertEqual((len(a["days"]),{g["hours"] for g in a["days"]},a["weeks"][0]["covered"]),(6,{24},6))

    def test_gap(self):
        p=point();p["times"][7]=p["times"][6]
        with self.assertRaises(ValueError):result(p)

    def test_ids(self):
        a=point(n=3);b=point(n=3);a["member_ids"]=[0,1,3];b["member_ids"]=[0,2,3]
        both=ensemble.tam_uyeler({"a":a,"b":b})
        self.assertEqual(both["a"]["member_ids"],[0,3])
        self.assertEqual(both["b"]["data"]["precipitation"].shape[0],2)

    def test_remote(self):
        w=yorum.weekly(START,START-timedelta(days=25),[],{"p":.14,"base":.2,"t_anom":1,"precip_anom":-3}, {})
        self.assertIn("%14",w["text"])
        self.assertNotIn("any",w)
        self.assertIn("3,0 mm az",w["text"])

    def test_no_data(self):
        self.assertNotIn("city",yorum.daily({"date":"2026-12-28"},{}))

    def test_mjo(self):
        s=lagged.detect(START,[],[dict(date=START,phase=7,amp=1.5)],{})
        self.assertEqual(lagged.factor(s,START+timedelta(days=21)),1.)

    def test_trough(self):
        with patch.object(candidate.systems,"coefficients",return_value={"daily":{"index":{"oluk":{"freq":.18}}}}):
            self.assertIn("500 hPa",candidate.day_reason({"system":{"p_trough":0}})[0]["t"])

    def test_pipeline(self):
        rep=full()
        self.assertEqual(rep["errors"],[])
        doc=app_data.kar_belgesi(rep)["snow"]
        json.dumps(doc,allow_nan=False)
        self.assertEqual(len(doc["yorum"]["days"]),16)
        self.assertEqual(len(doc["gunluk"]),8)
        self.assertEqual(set(doc["yorum"]["days"][0]["models"]),{ECMWF[1],GEFS[1]})
        self.assertIn(GEM[1],doc["yorum"]["days"][4]["models"])
        self.assertEqual(doc["yorum"]["weeks"][0]["paths"],20)
        self.assertEqual(doc["yorum"]["days"][0]["phase"],0)
        self.assertEqual(doc["yorum"]["days"][1]["phase"],1)
        self.assertLess(len(json.dumps(doc,ensure_ascii=False).encode()),240000)

def full():
    def load(code,forecast_days):
        p=point(forecast_days)
        cold(p,np.s_[:,:8]);cold(p,np.s_[:,25:36])
        p["data"]["precipitation"][:,[14,27,28,29,30,31,59]]=1.
        return {k.key:p for k in POINTS}
    with ExitStack() as stack:
        def mock(obj,attr,value):
            stack.enter_context(patch.object(obj,attr,return_value=value))
        mock(report,"today_local",START)
        mock(report,"now_local",datetime(2026,12,28,0,16))
        mock(report,"load_era5_snow",{START-timedelta(days=i):i%13==0 for i in range(1,12001)})
        for m in (report.polar,report.blocking,report.outbreak,report.systems):
            mock(m,"load",{})
        mock(report.teleconnections,"load_all",{})
        mock(report.stratosphere,"load",[])
        mock(report.marine,"load",{"sst":10.,"source":"test"})
        mock(report.mjo,"load",[])
        mock(report.mjo_uyari,"build",{})
        mock(report.ssw,"topla",{})
        mock(report.senaryo,"build",{})
        mock(report.hareket,"build",{})
        mock(report.yollar,"build",{})
        mock(report.systems,"load_weeks",[])
        mock(report.systems,"coefficients",{"weekly":{"base":[.2]*367},"daily":{"index":{}}})
        stack.enter_context(patch.object(ensemble,"load",side_effect=load))
        def score(x):
            return {"kar":(x["t"]<0).astype(float),"karma":(x["t"]<2).astype(float)}
        stack.enter_context(patch.object(kendi,"puan",side_effect=score))
        stack.enter_context(patch.object(kendi,"birlestir",side_effect=lambda a:a[0]))
        return report.build_report_json()

if __name__=="__main__":
    unittest.main()
