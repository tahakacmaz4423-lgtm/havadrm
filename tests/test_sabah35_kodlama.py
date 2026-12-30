"""7L harita paketleri, biçim 2: seyreltme, maske, zaman farkı ve uygulamanın çözücüsü. Ağ kullanmaz."""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from havadrm.analysis import harita_paket as hp

KOK = Path(__file__).resolve().parents[1]
rng = np.random.default_rng(3)
CEKIRDEK = str(KOK / "uygulama" / "hm_cekirdek.js")
node = pytest.mark.skipif(not shutil.which("node"), reason="node yok")


def duz(iz, n=3):
    """Dalga boyu büyük, düzgün bir alan."""
    la, lo = hp.dugum(iz)
    return np.stack([1010 + 15 * np.sin(np.radians(lo * 5 + 20 * k))[None] * np.cos(np.radians(la * 6))[:, None] for k in range(n)])


def js_coz(paket, iz, olcek, ekle=0):
    kod = """const H=require(process.argv[1]);let s="";process.stdin.on("data",d=>s+=d).on("end",async()=>{const [P,g,o,e]=JSON.parse(s),B=await H.ac(P),C=await H.ac(P.v);if(Buffer.compare(Buffer.from(B),Buffer.from(C)))throw 1;
      const K=P.saat.map((_,k)=>H.kare(B,k,g,o,e));process.stderr.write(JSON.stringify([K[0].nx,K[0].ny,K[0].d,K[0].la,K[0].lo]));process.stdout.write(Buffer.concat(K.map(k=>Buffer.from(k.v.buffer,k.v.byteOffset,k.v.byteLength))))})"""
    r = subprocess.run(["node", "-e", kod, CEKIRDEK], input=json.dumps([paket, hp.IZGARA[iz], olcek, ekle]).encode(), capture_output=True, check=True)
    nx, ny, d, la, lo = json.loads(r.stderr)
    return np.frombuffer(r.stdout, "<f4").reshape(-1, ny, nx), {"nx": nx, "ny": ny, "d": d, "la": la, "lo": lo}


@pytest.mark.parametrize("kaynak,hedef,bol,kat,sinir", [("g", "k", 1, 2, .12), ("k", "c", 1, 3, .12), ("y", "y", 2, 1, .12), ("b", "b", 1, 4, .101), ("g", "g", 1, 1, .101), ("g", "k", 2, 2, .3)])
def test_seyreltilen_alan_gorunen_izgarada_geri_gelir(kaynak, hedef, bol, kat, sinir):
    a = duz(kaynak)
    K = hp.kodla([0, 24, 48], a, kaynak, hedef, .1, bol=bol, kat=kat, carpan=2)
    v, G = hp.coz(K.paket(), .1), hp.gorunen(hp.IZGARA[hedef], kat)
    assert v.shape == (3, G["ny"], G["nx"])
    la, lo = (G["la"] - G["d"] * np.arange(G["ny"])), (G["lo"] + G["d"] * np.arange(G["nx"]))
    LA, LO = hp.dugum(kaynak)
    j, i = [np.flatnonzero(np.isclose(np.abs(x[:, None] - y[None]).min(1), 0, atol=1e-6)) for x, y in ((LA, la), (LO, lo))]
    J, I = [np.abs(x[:, None] - y[None]).argmin(1) for x, y in ((LA[j], la), (LO[i], lo))]
    assert len(j) > 20 and np.abs(v[:, J][:, :, I] - a[:, j][:, :, i]).max() <= sinir


@node
def test_uygulama_ayni_degeri_verir():
    a = duz("g")
    delik = a.copy()
    delik[:, 30:60, 100:140] = np.nan
    oynak = delik.copy()
    oynak[1, 60:70, 100:140] = np.nan
    yag = np.maximum(np.cumsum(rng.normal(0, 3, (3, 141, 331)), 0), 0)
    yag = np.maximum.accumulate(yag, 0)
    for v, x in ((a, dict(hedef="k", kat=2)), (a, dict(hedef="k", bol=2, kat=2)), (delik, dict(hedef="k", kat=2)), (oynak, dict(hedef="k", kat=2)), (yag, dict(hedef="k", kat=2, sifir=True, zaman=True)), (delik, dict(hedef="g")), (yag, dict(hedef="g", zaman=True))):
        K = hp.kodla([0, 6, 12], v, "g", olcek=.1, ekle=5, carpan=3, **x)
        for i, j in ((0, 3), (1, 3)):
            P = K.paket(i, j)
            u, G = js_coz(P, K.iz, .1, 5)
            assert G == {k: pytest.approx(hp.gorunen(hp.IZGARA[K.iz], K.kat)[k]) for k in G}
            assert np.allclose(u, hp.coz(P, .1, 5), atol=2e-3, equal_nan=True)
            if x["hedef"] == "k":
                assert (np.isnan(u) == np.isnan(v[i:j])).all()                    # 1°, iki kat sık: kaynağın kendi düğümleri; eksikler aynı yerde


def test_birikimli_yagis_yagissiz_yerde_tam_sifir_artar():
    a = np.zeros((4, 141, 331))
    a[1:, 60:80, 100:130] = 7.3
    a[2:, 20:30, 200:230] = 3.1
    K = hp.kodla([0, 24, 48, 72], a, "g", "k", .1, kat=2, carpan=2, sifir=True, zaman=True)
    v = hp.coz(K.paket(), .1)
    assert (v >= 0).all() and (v[3] == v[2]).all() and (v[2] - v[1])[70, 115] == 0 and abs(v[3][70, 115] - 7.3) < .15


def test_eksik_yer_tasmaz_ve_doldurulmaz():
    a = np.full((1, 141, 331), 20.0)
    a[:, :, 150:] = np.nan
    v = hp.coz(hp.kodla([0], a, "g", "k", .1, kat=2, carpan=2).paket(), .1)
    assert np.isnan(v[0, :, 150:]).all() and np.allclose(v[0, :, :150], 20)


def test_eski_bicim_okunur_bilinmeyen_bicim_hata_verir():
    q = hp.tamsayi(duz("b")[0], .1)
    P = json.loads(hp._paket("yz", "msl", "b", [0], [hp.kare_kodla(q)]))
    assert np.allclose(hp.coz(P, .1)[0], q * .1)
    with pytest.raises(ValueError):
        hp._coz2(b"\0" * 10, hp.IZGARA["b"], 1, 0)


@node
def test_base85_bozuk_veriyi_reddeder():
    kod = """const H=require(process.argv[1]),A=JSON.parse(process.argv[2]);for(const [s,h] of A)if(Buffer.from(H.b85(s)).toString("hex")!==h)throw new Error(s);
      for(const s of ["ab\\"cd","~~~~~","a","çabcd","ab cd"]){let k=0;try{H.b85(s)}catch{k=1}if(!k)throw new Error("geçti "+s)}"""
    A = [[base64.b85encode(b).decode(), b.hex()] for b in (rng.bytes(n) for n in (*range(0, 12), 5000))]
    subprocess.run(["node", "-e", kod, CEKIRDEK, json.dumps(A)], check=True)
