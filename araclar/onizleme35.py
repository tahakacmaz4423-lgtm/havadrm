"""35 günlük yeni ekranın tek dosyalık önizlemesi: uygulamanın kendi biçimi (`index.html` içindeki stil), yazı tipi ve `ekran35.js`, üstüne kayıtlı örnek belgeler. Ağ ve canlı veri yok.

  python -m araclar.onizleme35 ÇIKTI.html [GÜN …]"""
import base64
import json
import re
import sys
from pathlib import Path

U = Path("uygulama")
AD = {"2026-11-26": "26 Kasım, sistem var", "2026-12-27": "27 Aralık, sistem yok"}


def sayfa(gunler: list[str]) -> str:
    s = (U / "index.html").read_text(encoding="utf-8")
    stil = re.search(r"<style>(.*?)</style>", s, re.S)[1]
    yazi = "".join(f"@font-face{{font-family:Figtree;font-weight:300 900;font-display:swap;src:url(data:font/woff2;base64,{base64.b64encode((U / f).read_bytes()).decode()}) format('woff2');unicode-range:{r}}}"
                   for f, r in (("figtree-latin-wght-normal.woff2", "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215"), ("figtree-latin-ext-wght-normal.woff2", "U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1EFF,U+20A0-20AB")))
    D = {g: json.loads(Path(f"ornek/motor7g/{g}.belge.json").read_text(encoding="utf-8")) for g in gunler}
    veri = json.dumps(D, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    dugme = "".join(f'<button data-g="{g}">{AD.get(g, g)}</button>' for g in gunler)
    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>35 günlük atmosfer analizi, önizleme</title>
<meta name="claude:search" content="Preview of a phone screen for an experimental 35 day weather outlook for Istanbul, in Turkish. Two saved mornings can be switched: one with a tracked cold spell and one without. Shows a day by day timeline of ensemble member shares, tracked system cards, scenarios, model disagreement and day to day change. Also known as ensemble outlook, subseasonal forecast or snow watch.">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<style>{yazi}{stil}
.onz{{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--rule);padding:calc(8px + var(--ust)) 0 8px}}.onz p{{font-size:13px;color:var(--soft);margin-bottom:6px}}.onz .e35sec button{{font-size:14px;line-height:1.2;padding:4px 6px}}
</style>
</head>
<body>
<div class="onz"><div class="ic"><p>Önizleme. Kayıtlı iki sabah, canlı tahmin değildir.</p><div class="e35sec" role="group" aria-label="Örnek seç">{dugme}</div></div></div>
<main class="ic" style="padding-bottom:40px"><div id="g35"></div></main>
<script>{(U / "ekran35.js").read_text(encoding="utf-8").replace("</script", "<\\/script")}</script>
<script>
const VERI = {veri};
const sec = (g) => {{ for (const b of document.querySelectorAll("[data-g]")) b.setAttribute("aria-pressed", b.dataset.g === g); EKRAN35.bagla(document.getElementById("g35"), VERI[g], g); window.scrollTo(0, 0); }};
for (const b of document.querySelectorAll("[data-g]")) b.onclick = () => sec(b.dataset.g);
sec({json.dumps(gunler[0])});
</script>
</body>
</html>
"""


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(sayfa(sys.argv[2:] or list(AD)), encoding="utf-8")
