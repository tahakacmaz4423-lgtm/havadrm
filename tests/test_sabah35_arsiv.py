"""Arşiv belgesi ve sonradan doğrulama: özet zinciri, bayt sınırı, sızıntı, bilinen sonuçlu yapay günler. Ağ ve `.cache` gerekmez."""
import copy
import json
from datetime import date, timedelta

import numpy as np
import pytest

from havadrm.analysis import erken7k as e, fizik7g as f, olay7k as o, ufuk7i as u
from havadrm.sabah35 import arsiv as ar, dogrula35 as d, gun as gn

kay = lambda g, n: str(date.fromisoformat(g) + timedelta(days=n))
ILK = "2026-12-01"


def _olcu(gun: str, soguk: bool) -> dict:
    t = -9.0 if soguk else 1.0
    return {"gun": gun, "ist": {"z500n": 0, "t850n": t, "msln": 0}, "tr": t, "g7": {"ist": t, "balkan": t, "oluk": -300.0 if soguk else 0.0}, "k7": {"sapma": [t] * 8, "esik": [[-6.0] * 8, [-4.5] * 8]},
            "izgara": {"z500n": [-100 if soguk else 100] * 45, "t850n": [t] * 45, "msln": [0] * 45}}


def _satir(gun: str, onceki: str, pay: float) -> str:
    return json.dumps({"gun": gun, "onceki": onceki, "tur": "soguk", "bolge": o.BA[0], "pay": pay, "olagan": .3, "hedef": {"ilk": kay(gun, 16), "son": kay(gun, 21)}})


def yapay(n: int, soguk=lambda g: False, p: float = .8, atla=()) -> dict:
    """n günlük arşiv; her sabah aynı olasılık söylenir."""
    A, once, oz7 = {}, None, "0"
    for i in range(n):
        g = kay(ILK, i)
        if i in atla:
            continue
        s = _satir(g, oz7, p)
        b = {"sema": 1, "gun": g, "onceki": once, "sahne": {"an": _olcu(g, soguk(g)), "gunluk": [_olcu(kay(g, -k), soguk(kay(g, -k))) for k in range(7, 0, -1)]},
             "g7": {"gunluk": {"ilk": kay(g, 1), "duzen": {}, "soguk": {"gefs": [round(100 * p)] * 34 + [None]}}, "hafta": [{"ilk": kay(g, 1), "son": kay(g, 7), "p": {t: {"p": p, "siklik": .5} for t in ("duzen", "soguk")}}, {"ilk": kay(g, 15), "son": kay(g, 21), "p": {}}]},
             "j7": [{"kimlik": "h3", "ilk": kay(g, 16), "son": kay(g, 21), "soguk": {"pay": round(100 * p), "normal": 50}, "istanbul": {"t850n": {"p10": -10, "p90": 0}},
                     "kume": [{"ad": "soğuk", "pay": p, "izgara": _olcu(g, True)["izgara"]}, {"ad": "ılık", "pay": 1 - p, "izgara": _olcu(g, False)["izgara"]}]}],
             "k7": {"onceki_oz": oz7, "oz": e._oz(s), "satir": [s]}}
        A[g] = b | {"oz": ar.oz(b)}
        once, oz7 = {"gun": g, "oz": A[g]["oz"]}, e._oz(s)
    return A


# --- zincir -------------------------------------------------------------------------------------------------

def test_zincir_saglam_ve_bozuk():
    A = yapay(6, atla=(3,))
    assert d.zincir(A) == {"hata": [], "yeniden": [], "atlanan": 1, "k7": {"hata": [], "satir": 5, "kopuk": 0}}
    B = json.loads(json.dumps(A))                                         # veritabanından dönen belge
    B[kay(ILK, 1)]["g7"]["hafta"][0]["p"]["soguk"]["p"] = .1
    assert d.zincir(B)["hata"] == [f"{kay(ILK, 1)}: belge yazıldıktan sonra değişmiş"]
    B[kay(ILK, 1)]["oz"] = ar.oz(B[kay(ILK, 1)])                          # özeti de düzeltilirse sonraki günün taşıdığı özet ele verir
    assert len(d.zincir(B)["hata"]) == 1 and "özeti tutmuyor" in d.zincir(B)["hata"][0]
    C = {g: b for g, b in A.items() if g != kay(ILK, 2)}
    assert len(d.zincir(C)["hata"]) == 1 and d.zincir(C)["k7"]["kopuk"] == 1
    assert d.dogrula(C)["durum"] == "zincir bozuk"
    Y = json.loads(json.dumps(A))                                         # kaydı okunamayan zincir nedenini yazarak yeniden başlar: hata değildir, ayrıca söylenir
    b = Y[kay(ILK, 5)]
    b |= {"onceki": None, "yeniden": "Önceki arşivin kaydı okunamadı."}
    b["oz"] = ar.oz(b)
    assert d.zincir(Y)["yeniden"] == [kay(ILK, 5)] and not d.zincir(Y)["hata"] and d.dogrula(Y)["durum"] != "zincir bozuk"


def test_oz_sayi_yazimindan_etkilenmez():
    assert ar.oz({"a": 5.0, "b": [1.25, 0]}) == ar.oz({"b": [1.25, 0.0], "a": 5}) != ar.oz({"a": 5.1, "b": [1.25, 0]})


# --- puan ve sızıntı ------------------------------------------------------------------------------------------

def test_bilinen_sonucta_puan():
    S = d.dogrula(yapay(40, lambda g: True))
    q = S["puan"]["7G soguk olasılığı, 1-7. gün"]
    assert (q["eslesme"], q["bagimsiz"], q["olan"], q["brier"], q["karsilastirma"]) == (33, 5, 33, .04, .25)
    assert q["yorum"] == S["durum"] == "henüz yetersiz örnek"
    assert S["puan"]["7J Türkiye'ye soğuk payı, 15-21. gün"]["brier"] == .04
    k = S["ek"]["7J kümeleri"]
    assert k["one_cikan_dogru"] == k["eslesme"] == 19 and k["brier"] == pytest.approx(.08) and k["esit_pay_brier"] == .5 and S["ek"]["7J İstanbul aralığı"]["aralikta"] == 1
    S = d.dogrula(yapay(40))
    assert S["puan"]["7G soguk olasılığı, 1-7. gün"] | {"eslesme": 33, "olan": 0, "brier": .64} == S["puan"]["7G soguk olasılığı, 1-7. gün"]
    assert "7G duzen olasılığı, 1-7. gün" in S["puan"] and S["ek"]["7J kümeleri"]["one_cikan_dogru"] == 0


def test_7k_olayi_hedef_donemde_baslarsa_olmustur():
    b, son = kay(ILK, 18), kay(ILK, 21)
    S = d.dogrula(yapay(45, lambda g: b <= g <= son))["puan"]["7K soğuk olayı payı, 15-21. gün"]
    assert S["olan"] == 3                                                 # hedef 16–21. günler: yalnız ilk üç sabahın dönemi 19 Aralık'ı içerir
    assert S["eslesme"] == 45 - 22 - 0


def test_donemin_gunleri_eksikken_puanlanmaz():
    O = {kay(ILK, i): _olcu(kay(ILK, i), True) for i in (1, 2, 4)}
    v = lambda a, b: d._var(O, d.gunler(kay(ILK, a), kay(ILK, b)), lambda g: O[g]["tr"] <= -4)
    assert v(1, 2) is True and v(1, 4) is None is v(4, 5)                 # görülen olay da dönem bitmeden sayılmaz


def test_gelecek_sizmaz():
    A = yapay(40, lambda g: g > kay(ILK, 20))
    bugun = kay(ILK, 18)
    kisa = d.dogrula({g: b for g, b in A.items() if g <= bugun})
    assert d.dogrula(A, bugun) == kisa and kisa["puan"]["7G soguk olasılığı, 1-7. gün"]["olan"] == 0
    B = copy.deepcopy(A)                                                  # sahneye kendi gününden sonrası konursa zincir denetimi görür, eşleştirme kullanmaz
    x = B[bugun]
    x["sahne"]["gunluk"].append(_olcu(kay(bugun, 3), True))
    x["oz"] = ar.oz(x)
    assert kay(bugun, 3) not in d.gercek({bugun: x}) and any("sonrasını içeriyor" in h for h in d.zincir({bugun: x})["hata"])
    P, _ = d.esle({ILK: A[ILK]}, d.gercek({ILK: A[ILK]}))
    assert not P                                                          # tahmin kendi günüyle puanlanmaz


def test_atlanan_gunun_gozlemi_sonraki_arsivden():
    O = d.gercek(yapay(6, atla=(3,)))
    assert O[kay(ILK, 3)]["yaklasik"] and "yaklasik" not in O[kay(ILK, 2)]


def test_dokum_okuma_ve_komut(tmp_path, capsys):
    p = tmp_path / "a.jsonl"
    p.write_text("\n".join(json.dumps({"id": f"arsiv/gun/{g}", "version": 1, "data": b, "updatedAt": "x"}) for g, b in reversed(yapay(9, lambda g: True).items())))
    assert d.main([str(p)]) == 0
    S = json.loads(capsys.readouterr().out)
    assert S["gun"] == 9 and S["eslesen_gun"] == 8 and S["zincir"]["hata"] == []
    p.write_text(json.dumps({"id": "2026-12-02", "data": yapay(1)[ILK]}))
    with pytest.raises(ValueError):
        d.oku(p)
    p.write_text("")
    assert d.main([str(p)]) == 0 and json.loads(capsys.readouterr().out)["durum"] == "arşiv boş"


# --- belge ----------------------------------------------------------------------------------------------------

def test_belge_eksik_parcayla_da_kurulur(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "KOK", tmp_path)
    b = ar.kur({"gun": gn.Gun("2026-12-30", "2026-12-30T05:41Z"), "klasor": tmp_path, "motor": {"kesim": "x"}, "y7j": None, "y7k": None, "rapor": {"ozet": ["a"]}, "onceki": None})
    assert b["a7"]["ozet"] == ["a"] and b["oz"] == ar.oz(b) == ar.oz(json.loads(ar.metin(b))) and "g7" not in b
    assert {x["ad"] for x in b["eksik"]} >= {"g7", "j7", "k7"}


def test_sinir_asilinca_olasilik_ve_satir_dusmez():
    b = yapay(1)[ILK] | {"eksik": []}
    L = [_satir(ILK, "0", .1) + " " * 200 + str(i) for i in range(300)]
    b["k7"]["satir"] = L
    x = ar.sigdir(b)
    assert len(ar.metin(x).encode()) <= ar.SINIR and ar.satirlar(x) == L and "z" in x["k7"] and x["g7"]
    x = ar.sigdir(yapay(1)[ILK] | {"eksik": []}, 5000)
    assert [q["ad"] for q in x["eksik"]] and x["sahne"]["an"]["izgara"] and ar.satirlar(x) == yapay(1)[ILK]["k7"]["satir"]
    with pytest.raises(ValueError):
        ar.sigdir(yapay(1)[ILK] | {"eksik": []}, 500)


def test_olcu_normalde_sifirdir():
    g = "2027-01-10"
    V = u.yukle()
    X = {a: V.gosterim(a, [g])[0].astype(float) for a in ar.ALAN}
    q = ar.olc(X, g)
    assert q["ist"]["z500n"] == q["ist"]["t850n"] == q["tr"] == 0 and set(q["izgara"]["z500n"]) == {0} and len(q["izgara"]["msl"]) == len(ar.IZ_LA) * len(ar.IZ_LO)
    i, j = int(np.flatnonzero(f.LA == 40)[0]), int(np.flatnonzero(f.LO == 30)[0])
    assert q["izgara"]["t850"][3 * 9 + 6] == round(float(X["t850"][i, j]), 1)      # 40° K, 30° D
    X["t850"] = X["t850"] - 8
    r = ar.olc(X, g)
    assert r["ist"]["t850n"] == r["tr"] == -8 and r["g7"]["ist"] == pytest.approx(q["g7"]["ist"] - 8, abs=.02) and r["k7"]["sapma"][0] == pytest.approx(q["k7"]["sapma"][0] - 8, abs=.02)
