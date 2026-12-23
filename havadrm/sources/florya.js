// MGM "Son Gözlemler" sayfasını açar, haritada İstanbul'a tıklar ve tablodaki Florya satırını yazar.
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch(process.env.HAVADRM_CHROME ? { executablePath: process.env.HAVADRM_CHROME } : {});
  try {
    const p = await b.newPage({ locale: "tr-TR", timezoneId: "Europe/Istanbul", viewport: { width: 1300, height: 1000 } });
    // harita döşemesi, resim, yazı tipi gerekmez: MGM'ye daha az yük, daha hızlı sonuç
    await p.route("**/*", (r) => (["image", "font", "media"].includes(r.request().resourceType()) || !/(^|\.)(mgm\.gov\.tr|jquery\.com|cloudflare\.com)$/.test(new URL(r.request().url()).hostname) ? r.abort() : r.continue()));
    await p.goto("https://www.mgm.gov.tr/sondurum/turkiye.aspx", { waitUntil: "domcontentloaded", timeout: 30000 });
    await p.locator("#ilP_34").first().click({ timeout: 25000 });
    const s = p.locator("tr", { hasText: /florya/i }).first();
    await s.waitFor({ timeout: 20000 });
    const oku = await s.evaluate((t) => ({ hucre: [...t.cells].map((c) => c.innerText.trim()), hadise: ((t.querySelector("img") || {}).src || "").split("/").pop(), ad: (t.querySelector("img") || {}).title || "", yon: +((t.querySelector('[style*="rotate"]') || { style: {} }).style.transform || "").replace(/[^\d.]/g, "") || null }));
    const baslik = await s.evaluate((t) => [...t.closest("table").querySelectorAll("th")].map((c) => c.innerText.replace(/\s+/g, " ").trim()));
    console.log(JSON.stringify({ ...oku, baslik }));
  } finally { await b.close(); }
})().catch((e) => { console.error(String(e.message).split("\n")[0]); process.exit(1); });
