from havadrm.analysis import hourly, uzman


def test_tutma_sicaklikla_azalir():
    v = [hourly.tutma(t) for t in (-8, -2, 0, 1, 2, 4)]
    assert v == sorted(v, reverse=True) and v[0] < 1.2 and 1 < v[2] < 1.15 and v[-1] < .05


def test_aralik_tahmini_icerir():
    for cm in (0.5, 1, 3, 6, 12, 30):
        a, b = hourly.aralik(cm)
        assert 0 <= a <= cm <= b
    assert hourly.aralik(2)[0] == 0


def _rapor(t850, blok, kapi, ruzgar):
    ens = {"t850_min_mean": t850}
    g = [{"date": f"2027-01-0{i}", "lead": i, "p": .1, "base": .1, "ens": ens, "block": {"p_block": blok}, "outbreak": {"p_gate": kapi}} for i in range(1, 9)]
    return {"days": g, "signals": [{"key": "vortex", "value": ruzgar}, {"key": "ao", "value": 1.0}]}


def test_kisa_nedenler():
    a = uzman._kisa(_rapor(-2, .5, 0, 46), 10)
    b = uzman._kisa(_rapor(-10, .6, .7, 12), 10)
    assert [x["d"] for x in a] == ["−", "−", "·"]          # güçlü vorteks 64 kışta İstanbul'un karını azaltmadı
    assert [x["d"] for x in b] == ["+"] * 3
    assert all(len(x["t"]) < 110 for x in a + b) and "inmiyor" in a[1]["t"]
    assert "blok yok" in uzman._kisa(_rapor(-2, .1, 0, 30), 10)[1]["t"]
    assert uzman._kisa({"days": [], "signals": []}, 10) == []
