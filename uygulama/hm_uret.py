"""Harita motorunun (7I) zeminini üretir: kıyı ve ülke sınırı yayları (Natural Earth, world-atlas 2.0.2, kamu malı).

Kullanım: python uygulama/hm_uret.py <world-atlas/package klasörü>  → uygulama/hm_zemin.js
İki ayrıntı düzeyi vardır: bütün alan için 1:50 milyon, Türkiye ve çevresi için 1:10 milyon. Bir yayı tek ülke kullanıyorsa kıyı, iki ülke paylaşıyorsa sınırdır.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harita_uret import arcs, clip, rings, simplify  # noqa: E402

GENIS, YAKIN = (-110, 5, 95, 86), (18, 32, 48, 49)


def yaylar(topo, kutu, tol, enaz):
    """→ (kıyı, sınır): her yay [boylam0, enlem0, Δ, Δ, …], yüzde bir derece."""
    A, kim = arcs(topo), {}
    for u, g in enumerate(topo["objects"]["countries"]["geometries"]):
        for poly in g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]:
            for halka in poly:
                for i in halka:
                    kim.setdefault(i if i >= 0 else ~i, set()).add(u)
    ic = lambda p: kutu[0] <= p[0] <= kutu[2] and kutu[1] <= p[1] <= kutu[3]
    out = ([], [])
    for i, k in sorted(kim.items()):
        parca, L = [], []
        for p in A[i]:                                                    # kutudan çıkan yer yayı böler
            if ic(p):
                parca.append(p)
            elif parca:
                L.append(parca)
                parca = []
        L.append(parca)
        for p in L:
            if len(p) < 2 or p[0] == p[-1] and max(max(q[j] for q in p) - min(q[j] for q in p) for j in (0, 1)) < enaz:
                continue
            n = len(p) // 2                                               # kapalı halkada uçlar aynıdır: ikiye bölünüp sadeleşir
            q = [(round(100 * x), round(100 * y)) for x, y in (simplify(p[:n + 1], tol)[:-1] + simplify(p[n:], tol) if p[0] == p[-1] else simplify(p, tol))]
            d = [*q[0]]
            for a, b in zip(q, q[1:]):
                if a != b:
                    d += [b[0] - a[0], b[1] - a[1]]
            if len(d) > 2:
                out[len(k) > 1].append(d)
    return out


def kara(topo, kutu, tol, enaz):
    """Boyanacak kara halkaları; kutuya kırpılır, kırpma kenarı çizilmez (kıyı yayları ayrıdır)."""
    L = []
    for r in rings(topo, "land"):
        t, son, u = 0, r[0][0], []                                        # 180° boylamını aşan halka kesintisiz sürer; yoksa haritayı boydan boya kesen kenar doğar
        for x, y in r:
            t += 360 if x - son < -180 else -360 if x - son > 180 else 0
            son = x
            u.append((x + t, y))
        for k in (-360, 0, 360):                                          # kesintisiz halka kutunun bir tur ötesinde kalabilir
            p = clip([(x + k, y) for x, y in u], *kutu)
            if len(p) < 4 or max(max(q[j] for q in p) - min(q[j] for q in p) for j in (0, 1)) < enaz:
                continue
            n = len(p) // 2
            q = [(round(100 * x), round(100 * y)) for x, y in simplify(p[:n + 1], tol)[:-1] + simplify(p[n:] + p[:1], tol)[:-1]]
            L.append([*q[0]] + [v for a, b in zip(q, q[1:]) if a != b for v in (b[0] - a[0], b[1] - a[1])])
    return [x for x in L if len(x) > 6]


def ulke(topo, ad, tol):
    """Bir ülkenin dış halkaları (küçük adalar hariç): yorumdaki alan payları gerçek ülke sınırı içinde sayılır."""
    A, L = arcs(topo), []
    g = next(g for g in topo["objects"]["countries"]["geometries"] if g["properties"]["name"] == ad)
    for poly in g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]:
        r = []
        for i in poly[0]:
            r += A[i] if i >= 0 else A[~i][::-1]
        if max(max(q[j] for q in r) - min(q[j] for q in r) for j in (0, 1)) < 1:
            continue
        n = len(r) // 2
        q = [(round(100 * x), round(100 * y)) for x, y in simplify(r[:n + 1], tol)[:-1] + simplify(r[n:], tol)]
        L.append([*q[0]] + [v for a, b in zip(q, q[1:]) if a != b for v in (b[0] - a[0], b[1] - a[1])])
    return L


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    p = Path(sys.argv[1])
    oku = lambda ad: json.loads((p / ad).read_text())
    G, Y = yaylar(oku("countries-50m.json"), GENIS, .03, .25), yaylar(oku("countries-10m.json"), YAKIN, .006, .03)
    TR = ulke(oku("countries-50m.json"), "Turkey", .04)
    KG, KY = kara(oku("land-50m.json"), GENIS, .05, .4), kara(oku("land-10m.json"), YAKIN, .01, .05)
    y = lambda L: json.dumps(L, separators=(",", ":"))
    s = ("// Otomatik üretildi: hm_uret.py (Natural Earth, kamu malı). Yay: [boylam, enlem, Δboylam, Δenlem, …], yüzde bir derece\n"
         f"const HM_ZEMIN={{genis:{{kiyi:{y(G[0])},sinir:{y(G[1])},kara:{y(KG)}}},yakin:{{kutu:{list(YAKIN)},kiyi:{y(Y[0])},sinir:{y(Y[1])},kara:{y(KY)}}},tr:{y(TR)}}};\n"
         "if (typeof module !== \"undefined\") module.exports = HM_ZEMIN;\n")
    (Path(__file__).parent / "hm_zemin.js").write_text(s, encoding="utf-8")
    print(len(s), [len(x) for x in (*G, *Y)])
