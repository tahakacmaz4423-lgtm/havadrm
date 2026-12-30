"""7I, 7J ve 7K önizlemesi: çözümleme ekranı ile harita motoru aynı sayfada, kayıtlı üç gün. Harita paketleri ayrı dosyalardır; sayfa yalnız bakılan katmanın paketini indirir. Canlı veri yok. Günün klasöründe ye.json (7K) varsa çözümlemede "Erken sistem takibi" açılır; yoksa ekran aynen kalır.

  python -m araclar.onizleme7i HARİTA_KLASÖRÜ ÇIKTI_KLASÖRÜ
"""
import base64
import json
import re
import shutil
import sys
from pathlib import Path

from havadrm.analysis import harita_paket as hp

U = Path("uygulama")
AD = {"2026-12-29": "29 Aralık, bugün", "2026-11-26": "26 Kasım, sistem var", "2026-12-27": "27 Aralık, sistem yok"}
DEMET, ESKI = 650_000, 1_400_000                                           # bayt: telefonda tek seferde inen en büyük dosya; geçmiş örnek günlerde dosya sayısı azalsın diye daha büyük
HM = ("hm_zemin", "hm_cekirdek", "hm_katman", "hm_yz", "hm_yorum", "hm_7j", "hm_7k", "hm_ekran")
SINIR = 255_000_000                                                        # bayt: önizlemenin bir sürümü 256 MiB tutar; pay bırakılır
ANA = re.compile(r"t850|z500|msl|t2|tp")                                  # örnek günlerde de bütün anlarıyla duran alanlar


def sayfa(gunler: list[str], erken: list[str] | None = None) -> str:
    """erken: ye.json'u olan günler; ötekiler için dosya istenmez."""
    oku = lambda f: (U / f).read_text(encoding="utf-8")
    stil = re.search(r"<style>(.*?)</style>", oku("index.html"), re.S)[1] + "\n" + oku("hm.css") + "\n" + oku("erken7k.css")
    yazi = "".join(f"@font-face{{font-family:Figtree;font-weight:300 900;font-display:swap;src:url(data:font/woff2;base64,{base64.b64encode((U / f).read_bytes()).decode()}) format('woff2');unicode-range:{r}}}"
                   for f, r in (("figtree-latin-wght-normal.woff2", "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215"), ("figtree-latin-ext-wght-normal.woff2", "U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1EFF,U+20A0-20AB")))
    veri = json.dumps({g: json.loads(Path(f"ornek/motor7g/{g}.belge.json").read_text(encoding="utf-8")) for g in gunler}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    gun = "".join(f'<button data-g="{g}">{AD.get(g, g)}</button>' for g in gunler)
    js = "\n".join(f"<script>{oku(f + '.js').replace('</script', '<' + chr(92) + '/script')}</script>" for f in ("ekran35", "erken7k", *HM))
    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>35 günlük atmosfer analizi, önizleme</title>
<meta name="claude:search" content="Preview in Turkish of an interactive weather map centre for the North Atlantic, Europe and Turkey with a 35 day outlook for Istanbul. Two map types from three saved mornings: forecast model charts (850 hPa temperature, isobars, 500 hPa height, jet stream, rain, snow, spread) and experimental in-house scenario maps out to day 35 (weekly anomalies, blocking, cold reservoirs, past analogues, skill). Also known as synoptic charts, subseasonal outlook or forecast map viewer.">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<style>{yazi}{stil}
.onz{{background:var(--bg);padding:calc(8px + var(--ust, 0px)) 0 10px;border-bottom:1px solid var(--rule)}}.onz p{{font-size:14px;color:var(--soft);margin-bottom:8px}}.onz .e35sec button{{font-size:14px;line-height:1.2;padding:4px 6px}}.onz .e35sec+.e35sec{{margin-top:8px}}
</style>
</head>
<body>
<div class="onz"><div class="ic"><p>Önizleme. Kayıtlı üç gün; kendiliğinden yenilenmez. 29 Aralık tam ayrıntılıdır; 27 Aralık ve 26 Kasım daha kaba ızgarayla ve daha az saatle kayıtlıdır.</p><div class="e35sec" role="group" aria-label="Örnek seç">{gun}</div><div class="e35sec" role="group" aria-label="Bölüm seç"><button data-b="harita">Haritalar</button><button data-b="analiz">35 gün analizi</button><button data-b="erken" hidden>Erken takip</button></div></div></div>
<main class="ic" style="padding-top:0;padding-bottom:40px"><div id="hm" hidden></div><p id="hmyok" hidden>Haritalar yüklenemedi. Bağlantını denetleyip sayfayı yenile.</p><div id="g35" hidden></div></main>
{js}
<script>
const VERI = {veri};
const $id = (x) => document.getElementById(x); let gun = {json.dumps(gunler[0])}, bolum = "harita", M = null; const YE = {{}};
const boya = () => {{ for (const b of document.querySelectorAll("[data-g]")) b.setAttribute("aria-pressed", b.dataset.g === gun); for (const b of document.querySelectorAll("[data-b]")) b.setAttribute("aria-pressed", b.dataset.b === bolum); $id("hm").hidden = bolum !== "harita" || !M; $id("g35").hidden = bolum !== "analiz"; }};
const yeAl = (g) => (YE[g] ||= fetch(`h/${{g}}/ye.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null));
const git = async (q) => {{ bolum = "harita"; boya(); if (M) {{ await M.git(q); $id("hm").scrollIntoView(); }} }};
const analiz = async () => {{ const g = gun, erken = {json.dumps(erken or [])}.includes(g) ? await yeAl(g) : null; if (g !== gun) return; EKRAN35.bagla($id("g35"), VERI[g], g, undefined, {{ harita: git, erken }}); document.querySelector('[data-b="erken"]').hidden = !document.querySelector("#g35 .e7"); }};
const takip = () => {{ bolum = "analiz"; boya(); const b = document.getElementById("e7bas"); if (b) b.scrollIntoView(); }};
for (const b of document.querySelectorAll("[data-g]")) b.onclick = async () => {{ if (gun === b.dataset.g) return; gun = b.dataset.g; analiz(); boya(); if (M) await M.gunAc(gun).catch(() => {{ $id("hmyok").hidden = false; }}); }};
for (const b of document.querySelectorAll("[data-b]")) b.onclick = () => {{ if (b.dataset.b === "erken") return takip(); bolum = b.dataset.b; boya(); }};
analiz(); boya();
HM.kur($id("hm"), {{ kaynak: "h/", gun, geri: takip }}).then((m) => {{ M = m; $id("hmyok").hidden = !!m; boya(); }});
</script>
</body>
</html>
"""


def aile(u: str) -> str:
    """Birlikte bakılan küçük ürünler tek dosyada birleşebilir: adayın bugünkü haritası ile önceki koşularınınki (`ye-<kimlik>-<GGAA>`)."""
    return re.sub(r"^(ye-.+?)-\d{4}$", r"\1", u)


def demet(K: dict, en_cok: int = DEMET, hedef: int = 0) -> list[list[tuple]]:
    """Paketleri birlikte okunan demetlere ayırır: rüzgârın iki bileşeni, stratosferin aynı düzeyi, senaryonun üç alanı; bir demet `en_cok` baytı aşmaz. Aynı ürünün ardışık küçük demetleri `hedef` bayta kadar birleşir (dosya sayısı azalsın diye)."""
    L = []
    for ad, a in K["alan"].items():
        u, f = ad.split("/")
        m = re.fullmatch(r"([a-z]+)(\d+)(hpa|s)?", f)
        grup = "hepsi" if re.match("(s|ay|dg|yz|yj|ye)-", u) else f"d{m[2]}" if m and int(m[2]) <= 100 and (m[3] == "hpa" or m[1] in "tzuv" and f not in ("u10", "v10")) else f"uv{m[2]}" if m and m[1] in ("u", "v") else "ivt" if f.startswith("ivt") else f
        L += [((u, grup, iz, i, f), ad, iz, i, p[2]) for iz in K["izgara"] if iz in a for i, p in enumerate(a[iz]["p"])]
    D, son, top = [], None, 0
    for k, *x in sorted(L):
        if k[:3] != son or top + x[3] > en_cok:
            D.append([])
            son, top = k[:3], 0
        D[-1].append(tuple(x))
        top += x[3]
    B, once, top = [], None, 0
    for q in D:
        u, t = aile(q[0][0].split("/")[0]), sum(x[3] for x in q)
        if u == once and top + t <= hedef:
            B[-1] += q
            top += t
        else:
            B.append(q)
            once, top = u, t
    return B


def hafiflet(kaynak: Path, gecici: Path, kat: int = 1) -> dict:
    """Geçmiş örnek gün: 0,5° alanların her ikinci düğümü (1° ızgara), ham değerleriyle; yakın görünümün 0,25° ızgarası yazılmaz; nem, girdap, dikey hız, ıslak termometre ve nem taşınımı günde birdir. kat 1: ANA dışındaki model alanları 12 saatte bir; kat 2: ANA da 12 saatte bir (yağış toplamları bütün anlarıyla kalır); kat 3: ANA dışı günde bir. → yeni katalog; paketler `gecici`de."""
    K = json.loads((kaynak / "katalog.json").read_text(encoding="utf-8"))
    for ad, a in K["alan"].items():
        urun, alan = ad.split("/")
        tur = K["urun"].get(urun, {}).get("tur")
        ana = bool(ANA.fullmatch(alan)) or tur not in ("tek", "topluluk")
        adim = 24 if re.fullmatch(r"(r|pv|w|yas)\d+|tcw|ivt[uv]?", alan) else 0 if alan == "tp" or tur not in ("tek", "topluluk") else 12 if ana and kat > 1 or not ana and kat < 3 else 0 if ana else 24
        iz = "g" if "g" in a else "k" if "k" in a else None
        if iz and (iz == "g" or adim and any(x % adim for x in a["k"]["saat"])):
            saat, v = hp.oku(kaynak, ad, iz, K)
            sec = [i for i, x in enumerate(saat) if not adim or x % adim == 0] or list(range(len(saat)))
            v = v[sec] if iz == "k" else v[sec][:, ::2, ::2]
            K["alan"][ad] = {k: x for k, x in a.items() if k not in K["izgara"]} | {"k": hp.yaz(gecici, urun, alan, {"k": ([saat[i] for i in sec], v)}, a["kaynak"], a["olcek"], a["ekle"])["k"]}
    return K


def boy(K: dict) -> int:
    """Katalogdaki paketlerin toplam baytı."""
    return sum(p[2] for a in K["alan"].values() for iz in K["izgara"] if iz in a for p in a[iz]["p"])


def yaz(kaynak: Path, cikti: Path) -> dict:
    """Sayfayı ve demetleri çıktı klasörüne kurar → dosya boyları. Klasördeki eski harita dosyaları silinir."""
    gunler = sorted((g for g in AD if (kaynak / g / "katalog.json").exists()), reverse=True)
    if (cikti / "h").exists():
        shutil.rmtree(cikti / "h")
    (cikti / "h").mkdir(parents=True)
    erken = [g for g in gunler if (kaynak / g / "ye.json").exists()]
    (cikti / "index.html").write_text(sayfa(gunler, erken) if erken else sayfa(gunler), encoding="utf-8")
    (cikti / "h" / "gunler.json").write_text(json.dumps(gunler), encoding="utf-8")
    B, KAT = {}, {gunler[0]: json.loads((kaynak / gunler[0] / "katalog.json").read_text(encoding="utf-8"))}
    ek = sum(f.stat().st_size for g in gunler for f in (kaynak / g).glob("*.json")) + (cikti / "index.html").stat().st_size + 500_000      # paket dışı dosyalar ve demet ayraçları
    for kat in (1, 2, 3):                                                                                       # ana gün hiç inceltilmez; örnek günler sığana kadar
        for g in gunler[1:]:
            shutil.rmtree(cikti / f"gecici-{g}", ignore_errors=True)
            KAT[g] = hafiflet(kaynak / g, cikti / f"gecici-{g}", kat)
        if ek + sum(map(boy, KAT.values())) <= SINIR:
            break
    else:
        raise SystemExit(f"önizleme sığmıyor: {(ek + sum(map(boy, KAT.values()))) / 1e6:.1f} MB")
    for g in gunler:
        gecici, d = cikti / f"gecici-{g}", cikti / "h" / g
        d.mkdir()
        K = KAT[g]
        for no, L in enumerate(demet(K, *((DEMET, 1_000_000) if g == gunler[0] else (ESKI, ESKI)))):
            P = [K["alan"][ad][iz]["p"][i] for ad, iz, i, _ in L]
            metin = "[" + ",\n".join(next(q for q in (gecici / p[1], kaynak / g / p[1]) if q.exists()).read_text(encoding="utf-8").strip() for p in P) + "]"
            (d / f"{no}.json").write_text(metin, encoding="utf-8")
            B[f"h/{g}/{no}.json"] = len(metin)
            for sira, p in enumerate(P):
                p[1:] = [f"{no}.json", p[2], sira]
        (d / "katalog.json").write_text(json.dumps(K, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for f in ("olgu.json", "senaryo.json", "yz.json", "yj.json", "ye.json"):
            if (kaynak / g / f).exists():
                shutil.copy(kaynak / g / f, d / f)
        if gecici.exists():
            shutil.rmtree(gecici)
    return B


if __name__ == "__main__":
    B = yaz(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"{len(B)} dosya, {sum(B.values()) / 1e6:.1f} MB; en büyüğü {max(B.values()) / 1e3:.0f} KB; toplam {sum(f.stat().st_size for f in Path(sys.argv[2]).rglob('*') if f.is_file()) / 1e6:.1f} MB; sayfa {(Path(sys.argv[2]) / 'index.html').stat().st_size / 1e3:.0f} KB")
