"""Uygulamanın kıyı haritalarını üretir (Natural Earth, world-atlas 2.0.2, kamu malı).

Kullanım: python uygulama/harita_uret.py <world-atlas/package klasörü>  → uygulama/harita.js
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from havadrm.app_data import CENTRE, CROP  # noqa: E402
from havadrm.sources.mgm_radar import to_xy  # noqa: E402


def arcs(topo):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    out = []
    for a in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        out.append(pts)
    return out


def rings(topo, obj):
    A = arcs(topo)
    for g in topo["objects"][obj]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        for poly in polys:
            for ring in poly:
                pts = []
                for i in ring:
                    seg = A[i] if i >= 0 else A[~i][::-1]
                    pts += seg if not pts else seg[1:]
                yield pts


def clip(pts, x0, y0, x1, y1):
    """Sutherland–Hodgman: halkayı dikdörtgene kırpar."""
    for ax, lim, keep in ((0, x0, 1), (0, x1, -1), (1, y0, 1), (1, y1, -1)):
        out = []
        for i, p in enumerate(pts):
            q = pts[i - 1]
            a, b = (p[ax] - lim) * keep >= 0, (q[ax] - lim) * keep >= 0
            if a != b:
                t = (lim - q[ax]) / (p[ax] - q[ax])
                out.append((q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1])))
            if a:
                out.append(p)
        pts = out
        if not pts:
            return []
    return pts


def path(rs, proj, box, tol, nd=1):
    d = []
    for r in rs:
        q = clip([proj(*p) for p in r], *box)
        keep = []
        for p in q:
            if not keep or math.hypot(p[0] - keep[-1][0], p[1] - keep[-1][1]) >= tol:
                keep.append(p)
        if len(keep) > 3:
            d.append("M" + "L".join(f"{x:.{nd}f} {y:.{nd}f}" for x, y in keep) + "Z")
    return "".join(d)


def simplify(p, tol):
    """Douglas–Peucker."""
    if len(p) < 3:
        return p
    (x0, y0), (x1, y1) = p[0], p[-1]
    n = math.hypot(x1 - x0, y1 - y0)
    d = [abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / n if n else math.hypot(x - x0, y - y0) for x, y in p]
    i = max(range(len(p)), key=d.__getitem__)
    return simplify(p[:i + 1], tol)[:-1] + simplify(p[i:], tol) if d[i] > tol else [p[0], p[-1]]


def world(topo, tol=0.3, least=1.2):
    """Anomali haritasının kıyısı: halka başına [boylam, enlem, …] onda bir derece; izdüşümü uygulama yapar."""
    out = []
    for r in rings(topo, "land"):
        xs, ys = zip(*r)
        if max(max(xs) - min(xs), max(ys) - min(ys)) < least or max(ys) < -62:
            continue
        out.append([round(10 * v) for p in simplify(r, tol) for v in p])
    return out


def borders(topo, box=(-12, 27, 66, 72), tol=0.12):
    """Avrupa ve çevresinin ülke sınırları (iki ülkenin paylaştığı yaylar) ile Türkiye'nin çevresi; onda bir derece."""
    A, kim = arcs(topo), {}
    tr = []
    for g in topo["objects"]["countries"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        for poly in polys:
            for ring in poly:
                for i in ring:
                    kim.setdefault(i if i >= 0 else ~i, set()).add(g["id"] if "id" in g else id(g))
        if g.get("id") == "792":
            for poly in polys:
                p = []
                for i in poly[0]:
                    seg = A[i] if i >= 0 else A[~i][::-1]
                    p += seg if not p else seg[1:]
                if len(p) > 20:
                    tr.append([round(10 * v) for q in simplify(p, 0.06) for v in q])
    ic = lambda q: box[0] <= q[0] <= box[2] and box[1] <= q[1] <= box[3]
    sin = [[round(10 * v) for q in simplify(A[i], tol) for v in q] for i, k in kim.items() if len(k) > 1 and any(ic(q) for q in A[i])]
    return sin, tr


def wide(lon, lat):
    """Takip haritası: Lambert konformal konik (merkez 40°D), x/y yaklaşık −1000…1000."""
    p1, p2, p0, l0 = (math.radians(v) for v in (45, 70, 55, 40))
    lat = math.radians(max(20, min(lat, 88)))
    n = math.log(math.cos(p1) / math.cos(p2)) / math.log(math.tan(math.pi / 4 + p2 / 2) / math.tan(math.pi / 4 + p1 / 2))
    F = math.cos(p1) * math.tan(math.pi / 4 + p1 / 2) ** n / n
    rho = F / math.tan(math.pi / 4 + lat / 2) ** n
    r0 = F / math.tan(math.pi / 4 + p0 / 2) ** n
    dl = (math.radians(lon) - l0 + math.pi) % (2 * math.pi) - math.pi
    th = n * dl
    return 1000 * rho * math.sin(th), -1000 * (r0 - rho * math.cos(th))


if __name__ == "__main__":
    pkg = Path(sys.argv[1])
    t10 = json.loads((pkg / "land-10m.json").read_text())
    t110 = json.loads((pkg / "land-50m.json").read_text())
    cx, cy = to_xy(*CENTRE)
    x0, y0 = int(round(cx)) - CROP, int(round(cy)) - CROP
    near = [r for r in rings(t10, "land")]
    S = 2 * CROP

    def rp(lon, lat):
        if abs(lon - CENTRE[1]) > 60 or lat < -20:
            return (-9e3 if lon < CENTRE[1] else 9e3, -9e3 if lat > CENTRE[0] else 9e3)
        x, y = to_xy(lat, lon)
        return x - x0, y - y0

    radar = path(near, rp, (0, 0, S, S), 0.7)
    W = (-560, -620, 560, 420)
    wide_d = path(rings(t110, "land"), wide, W, 2.2, 0)
    sinir, tr = borders(json.loads((pkg / "countries-50m.json").read_text()))
    js = ("// Otomatik üretildi: harita_uret.py (Natural Earth, kamu malı)\n"
          f"const MAP_RADAR={{size:{S},d:{json.dumps(radar)}}};\n"
          f"const MAP_WIDE={{box:{list(W)},d:{json.dumps(wide_d)}}};\n"
          f"const MAP_SINIR={json.dumps(sinir, separators=(',', ':'))},MAP_TR={json.dumps(tr, separators=(',', ':'))};\n"
          f"const MAP_DUNYA={json.dumps(world(t110), separators=(',', ':'))};\n")
    (Path(__file__).parent / "harita.js").write_text(js)
    print(len(radar), len(wide_d))
