"""7D.3 • Elle, ayrı işlemde tek endeks provası. Günlük görevden çağırmayın."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx

from araclar import endeks_kayit as ek
from havadrm import kaynak, net, report
from havadrm.config import today_local
from havadrm.sources import mjo, teleconnections as cpc


def yuvarlama(metin):
    """Her ölçüm gününü bir kez al. Çelişen çiftin doğru sürümünü varsayma."""
    gunler = {}
    for r in mjo.parse_rmm(metin):
        gunler.setdefault(r["date"].isoformat(), set()).add((r["phase"], r["amp"]))
    deger = {d:next(iter(s))[1] for d,s in sorted(gunler.items()) if len(s)==1}
    if not deger:
        raise ValueError("Tekil geçerli RMM günü yok")
    fark = [d for d,a in deger.items() if a < 1 <= round(a,2)]
    return {"ilk":min(deger),"son":max(deger),"olcum_gunu":len(deger),
            "celiskili_gun":len(gunler)-len(deger),"esigi_gecen":len(fark),
            "son_ornekler":[[d,deger[d]] for d in fark[-3:]]}


def _an():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Okuma:
    """Yedi sabit kaynak. Yeniden deneme, yönlendirme, disk önbelleği ve ham kayıt yok."""
    def __init__(self):
        self.adres = {mjo.RMM_URL:"rmm"}
        for k in cpc.INDICES:
            self.adres[cpc._fc_url(k)] = k+"_gefs"
            self.adres[cpc._obs_url(k)] = k+"_cdas"
        self.zaman, self.sonuc = {}, {}
        self.rmm = None

    def getir(self,url,*,kontrol=None,**_):
        ad = self.adres[url]
        if ad in self.sonuc:
            raise RuntimeError("Yinelenen kaynak çağrısı")
        try:
            r = httpx.get(url, timeout=25, follow_redirects=False,
                          headers={"User-Agent":net._UA})
            r.raise_for_status()
            alindi = _an()
            s = r.text
            if kontrol:
                kontrol(s)
            if url == mjo.RMM_URL:
                self.rmm = yuvarlama(s)
                if self.rmm["celiskili_gun"]:
                    raise ValueError("Çelişkili RMM günleri")
            elif ad.endswith("_gefs"):
                ilk = s.splitlines()[0].strip().lower().split(",")
                if ad.split("_")[0]+"_index" not in ilk or "valid_time" not in ilk:
                    raise ValueError("CPC ürün başlığı doğrulanamadı")
            elif ad.split("_")[0]+"_index_cdas" not in s.splitlines()[0].lower().split(","):
                raise ValueError("CDAS ürün başlığı doğrulanamadı")
            self.zaman[url] = {"indirme":alindi,"yayin":net._zaman(r)}
            self.sonuc[ad] = "ok"
            return s
        except (httpx.HTTPError,ValueError,LookupError,OverflowError,TypeError) as exc:
            durum = ("HTTP "+str(exc.response.status_code)
                      if isinstance(exc,httpx.HTTPStatusError) else type(exc).__name__)
            self.sonuc[ad] = durum
            raise net.FetchError(ad+" "+durum) from exc

    def bilgi(self,url):
        return self.zaman[url].copy()


def _neden(k, z, durum):
    if z["veri"]:
        return None
    if k == "mjo":
        kod = durum.get("rmm")
        if kod != "ok":
            return f"RMM okunamadı ({kod})"
    else:
        for son, urun in (("_gefs","GEFS tahmini"),("_cdas","CDAS gözlemi")):
            kod = durum.get(k+son)
            if kod != "ok":
                return f"{urun} okunamadı ({kod})"
    return z.get("eksik")


def tek_prova(klasor):
    """Yalnız CLI. Mevcut ayrıştırıcılar, kaynak durumu ve rapor serisini kullan."""
    if os.getenv("HAVADRM_SIMDI") or os.getenv("HAVADRM_GUNLUK35_NOT"):
        raise ValueError("Sabit saat veya yeniden kurulum açıkken güncel prova yapılamaz")
    istek = Okuma()
    bas = _an()
    gun = today_local()
    # Bağımsız tek iş parçacığında, yalnız taşıma katmanını belleğe al.
    with ExitStack() as st:
        for modul in (cpc,mjo):
            st.enter_context(patch.object(modul,"fetch_text",istek.getir))
        st.enter_context(patch.object(net,"bilgi",istek.bilgi))
        st.enter_context(patch.object(kaynak,"_kayit",{}))
        tele = cpc.load_all()
        try:
            R = mjo.load()
        except net.FetchError:
            R = []
        belgeler = {"snow":{"kaynaklar":kaynak.liste()}}
    seri = report._series(tele,R,None,[],gun)
    g,x = ek.hazirla({"rep":{"series":seri}},belgeler)
    if (str(gun)!=x["bugun"] or bas[:10]!=x["kesim"][:10] or
            ek.e.an(bas)>ek.e.an(x["kesim"])):
        raise ValueError("Gün veya saat değişti, kayıt yapılmadı")
    sonuc = {"tur":"prova","kesim":x["kesim"],"istek":istek.sonuc,
             "kaydedildi":False,"kaynak":{},"rmm_dosya_denetimi":istek.rmm}
    for k,z in x["kaynak"].items():
        v = z["veri"]
        if v and (not z.get("indirme") or
                  (z["yayin"] and ek.e.an(z["yayin"])>ek.e.an(z["indirme"]))):
            raise ValueError(k+" erişim zamanları tutarsız")
        if v and k in ("ao","nao") and g["endeks"][k]["tahmin"]!={d:round(a,2) for d,a in v.items()}:
            raise ValueError(k+" eski girdiyle uyuşmuyor")
        if v and k=="mjo":
            d=max(v)
            if g["mjo"]!={"gun":d,"faz":v[d]["faz"],"genlik":round(v[d]["genlik"],2)}:
                raise ValueError("MJO eski girdiyle uyuşmuyor")
        sonuc["kaynak"][k] = {"adet":len(v),"ilk":min(v,default=None),
                "son":max(v,default=None),"eksik":_neden(k,z,istek.sonuc),"eksik_gun":z.get("eksik_gun"),
                "baslangic":z.get("baslangic"),"indirme":z.get("indirme")}
    if any(z["veri"] for z in x["kaynak"].values()):
        p=ek.sakla(klasor,x)
        if ek.oku(p)!=x:
            raise ValueError("Geri okuma farklı")
        sonuc["kaydedildi"]=True
    return sonuc


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sec=p.add_mutually_exclusive_group(required=True)
    sec.add_argument("--rmm",type=Path,help="Yerel RMM metni, yalnız çevrimdışı sayım")
    sec.add_argument("--guncel",type=Path,help="Bir kez yedi kaynaktan oku, ayrı prova klasörüne yaz")
    a=p.parse_args()
    try:
        if a.rmm:
            b=a.rmm.read_bytes()
            r=yuvarlama(b.decode("utf-8-sig")) | {"sha256":hashlib.sha256(b).hexdigest()}
        else:
            r=tek_prova(a.guncel)
        print(json.dumps(r,ensure_ascii=False,sort_keys=True,indent=2))
        if r.get("kaydedildi") is False:
            p.exit(1,"Geçerli endeks yok. Dosya yazılmadı.\n")
    except (OSError,ValueError,OverflowError,RuntimeError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
