"""Kar haritasının değişmeyen zemini: ilçe sınırları, 2 km'lik ızgara ve yükseklik.

  python araclar/kar_zemin.py ILCELER.geojson TOPOJSON_node_modules DEM_KLASORU
Sınırlar: © OpenStreetMap katkıcıları (ODbL), Overture Maps üzerinden (github.com/Pinlyx/turkiye-il-ilce); resmî değildir, sadeleştirilmiştir.
Yükseklik: AWS Terrain Tiles (terrarium, z=10, ≈ 115 m). Çıktı: havadrm/data/kar_izgara.json ve uygulama/ilce.js
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

KOK = Path(__file__).resolve().parents[1]
LO0, LA0, DLO, DLA, NX, NY = 27.95, 41.60, .025, .02, 82, 42           # hücre ortaları
K = 5                                                                   # hücre başına K×K örnek


def xy(lo, la):
    return (lo - 27.6) * 752.4, (41.85 - la) * 1000


def yukseklik(d: Path, lo, la, z=10):
    n = 2 ** z * 256
    X, Y = (lo + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(la))) / math.pi) / 2 * n
    out, T = np.zeros(lo.shape), {}
    for i in np.ndindex(lo.shape):
        a, b = int(X[i]), int(Y[i])
        k = (a // 256, b // 256)
        if k not in T:
            q = np.asarray(Image.open(d / f"{k[0]}_{k[1]}.png").convert("RGB"), float)
            T[k] = q[..., 0] * 256 + q[..., 1] + q[..., 2] / 256 - 32768
        out[i] = T[k][b % 256, a % 256]
    return out


if __name__ == "__main__":
    ham, mod, dem = map(Path, sys.argv[1:4])
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        subprocess.run(["node", str(Path(__file__).with_suffix(".js")), ham, mod, f.name], check=True)
        Z = json.loads(Path(f.name).read_text())
    # hücrelerin K×K alt örneği: ilçe numarası (0 = il dışı)
    W, H = NX * K, NY * K
    x0, y0 = xy(LO0 - DLO / 2, LA0 + DLA / 2)
    sx, sy = K / (DLO * 752.4), K / (DLA * 1000)
    im = Image.new("L", (W, H), 0)
    c = ImageDraw.Draw(im)
    for i, q in enumerate(Z["ist"], 1):
        for p in q["P"]:
            c.polygon([((x - x0) * sx - .5, (y - y0) * sy - .5) for x, y in p[0]], fill=i)
    A = np.asarray(im)
    lo = LO0 - DLO / 2 + (np.arange(W) + .5) * DLO / K
    la = LA0 + DLA / 2 - (np.arange(H) + .5) * DLA / K
    E = np.clip(yukseklik(dem, *np.meshgrid(lo, la)), 0, None)
    blok = lambda q: q.reshape(NY, K, NX, K).swapaxes(1, 2).reshape(NY, NX, K * K)
    A, E = blok(A), blok(E)
    ic = (A > 0).any(-1)
    m = ic.copy()                                                      # il hücreleri + çevresindeki bir sıra: sınırda yumuşak geçiş için
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            m |= np.roll(np.roll(ic, a, 0), b, 1)
    kara = np.where(A > 0, 1.0, 0.0)
    h = np.where(ic, (E * kara).sum(-1) / np.maximum(kara.sum(-1), 1), E.mean(-1))
    J, I = np.nonzero(m)
    no = -np.ones((NY, NX), int)
    no[J, I] = np.arange(len(J))
    ilce = {}
    for i, q in enumerate(Z["ist"], 1):
        n = (A == i).sum(-1)
        ilce[q["ad"]] = [[int(no[j, k]), int(n[j, k])] for j, k in zip(*np.nonzero(n))]
    json.dump({"lat": [round(LA0 - j * DLA, 3) for j in J], "lon": [round(LO0 + i * DLO, 3) for i in I], "h": [round(float(v)) for v in h[J, I]], "ilce": ilce},
              open(KOK / "havadrm/data/kar_izgara.json", "w"), ensure_ascii=False, separators=(",", ":"))
    yol = lambda q: "".join("M" + "L".join(f"{x:g} {y:g}" for x, y in r[:-1]) + "Z" for p in q["P"] for r in p)

    def orta(ad):                                                      # etiket yeri: ilçenin içinde, kenardan en uzak nokta
        i = [q["ad"] for q in Z["ist"]].index(ad) + 1
        S_ = 4
        g = Image.new("L", (int(2.1 * 752.4 / S_), int(1000 / S_)), 0)
        d = ImageDraw.Draw(g)
        for p in Z["ist"][i - 1]["P"]:
            d.polygon([((x - 250) / S_, (y - 200) / S_) for x, y in p[0]], fill=1)
        from scipy.ndimage import distance_transform_edt
        u = distance_transform_edt(np.asarray(g))
        b, a = np.unravel_index(u.argmax(), u.shape)
        return [round(a * S_ + 250), round(b * S_ + 200), round(float(u.max()) * S_)]
    satir = ["".join("1" if v else "0" for v in r) for r in m]
    js = ("// Otomatik üretildi: araclar/kar_zemin.py. İlçe sınırları © OpenStreetMap katkıcıları (ODbL); yaklaşıktır\n"
          f"const ILCE={json.dumps([{'ad': q['ad'], 'o': orta(q['ad']), 'd': yol(q)} for q in Z['ist']], ensure_ascii=False, separators=(',', ':'))};\n"
          f"const KOMSU={json.dumps(''.join(yol(q) for q in Z['komsu']))};\n"
          f"const KIZGARA={json.dumps({'x0': round(xy(LO0, LA0)[0], 2), 'y0': round(xy(LO0, LA0)[1], 2), 'dx': round(DLO * 752.4, 3), 'dy': DLA * 1000, 'nx': NX, 'ny': NY, 'm': [f'{int(r, 2):021x}' for r in satir]}, separators=(',', ':'))};\n")
    (KOK / "uygulama/ilce.js").write_text(js)
    print("hücre", len(J), "| il içi", int(ic.sum()), "| ilçe", len(ilce), "| en az hücreli", sorted((len(v), k) for k, v in ilce.items())[:4],
          "| en yüksek", int(h.max()), "| ilce.js", len(js), "bayt")
