// İlçe sınırları → ortak kenarları bozulmadan sadeleştirilmiş, harita birimine çevrilmiş yollar. Çağıran: kar_zemin.py
const fs = require("fs"), path = require("path"), [, , ham, mod, cikti] = process.argv, R = (m) => require(path.join(mod, m));
const { topology } = R("topojson-server"), { feature } = R("topojson-client"), S = R("topojson-simplify");
const g = JSON.parse(fs.readFileSync(ham)), il = (f) => f.properties.il;
const xy = ([lo, la]) => [(lo - 27.6) * 752.4, (41.85 - la) * 1000];
const cev = (c) => (typeof c[0] === "number" ? xy(c) : c.map(cev));
const al = (f) => ({ type: "Feature", properties: { ad: f.properties.ilce }, geometry: { type: f.geometry.type, coordinates: cev(f.geometry.coordinates) } });
const ist = g.features.filter((f) => il(f) === "İstanbul"), KOM = ["Tekirdağ", "Kırklareli", "Kocaeli", "Yalova", "Bursa", "Sakarya"];
const komsu = g.features.filter((f) => KOM.includes(il(f)));
const yap = (L, alan, ondalik) => {
  let t = topology({ a: { type: "FeatureCollection", features: L.map(al) } }, 1e6);
  t = S.simplify(S.presimplify(t), alan);
  t = S.filter(t, S.filterWeight(t, alan * 6));
  return feature(t, t.objects.a).features.filter((f) => f.geometry).map((f) => {
    const P = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    return { ad: f.properties.ad, P: P.map((p) => p.map((r) => r.map(([x, y]) => [+x.toFixed(ondalik), +y.toFixed(ondalik)]))) };
  });
};
fs.writeFileSync(cikti, JSON.stringify({ ist: yap(ist, 5, 1), komsu: yap(komsu, 90, 0) }));
