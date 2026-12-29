"""7G: soğuğun yolunu ve onu yöneten düzeni alanlardan ölçen fizik çekirdeği. Ağ, saat, model adı, karar yok.

Aynı işlevler canlı üyelere, geçmiş tahminlere ve yeniden analize uygulanır (`araclar/sinama7g.py`); böylece sınanan şey motorun kendisidir. Girdi 2,5° sektör alanlarıdır:
[..., gün, enlem LA, boylam LO], günde bir an (00 UTC), ardışık günler. Eksik hücre NaN'dır ve ona değen ölçü NaN kalır; hiçbir şey doldurulmaz.

  jet       250 ya da 300 hPa gerçek rüzgârı (düzey kayıtta yazılır; ikisi birbirine karıştırılmaz)
  taşınım   850 hPa gerçek rüzgârıyla −V·∇T, °C/gün
  yörünge   850 hPa'da zamanla değişen rüzgârla geriye izlenen hava parçası. Günde bir alan arasında doğrusal ara değer alınır; düşey hareket yoktur
  blokaj    Tibaldi–Molteni ters gradyanı; olay ancak en az `BLOK_GUN` gün üst üste ve boylamca örtüşerek sürerse vardır
  oluk      yüksekliğin ±25° boylamlık ortalamadan sapmasının en derin yeri; 35–50° kuzeyde izlenen ekseniyle eğim, günden güne aynı eksende derinleşme
  rota      üç ayrı kanıt (yörünge, taşınım anındaki rüzgâr, hangi kapıdan soğuk indiği). En az ikisi aynı yolu göstermiyorsa rota "belirsiz", ikisi iki ayrı yolu gösteriyorsa "karma"dır
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import label

LA = np.arange(80, 19.9, -2.5)
LO = np.arange(-90, 130.1, 2.5)
ALANLAR = ("z500", "t850", "msl", "u850", "v850", "uj", "vj")
KM = 111.195                                                             # km / enlem derecesi
IST = (41.0, 29.0)
BASLA = tuple((41.0 + dy, 29.0 + dx) for dy, dx in ((0, 0), (1, 0), (-1, 0), (0, 1.25), (0, -1.25)))      # yörünge demetinin çıkış noktaları
GERI_SAAT = (24, 48)                                                      # daha geriye gidilmez: günde bir alanla 24 saatte ortanca 120 km, 48 saatte 200 km (%10 550 km) hata ölçüldü
SD = 4.289                                                               # °C: `systems` Balkan göstergesinin günlük oynaması
BLOK_GUN = 5                                                             # gün: kalıcı blokaj (Tibaldi ve Molteni 1990'daki süre ölçütü)
BLOK_EN = 5                                                              # ızgara boylamı: en az 12,5°'lik kesintisiz ters gradyan
GHGN = -10.0                                                             # m / enlem derecesi
SICRAMA = 15.0                                                           # derece/gün: bundan hızlı yer değişimi aynı eksenin hareketi sayılmaz
# kapılar: (enlemler, boylamlar); soğuğun Türkiye'nin çevresine indiği dört geçit
KAPI = {"italya": ((40.0, 45.0), (10.0, 17.5)), "balkan": ((42.5, 47.5), (20.0, 27.5)), "karadeniz": ((42.5, 47.5), (30.0, 37.5)), "kafkasya": ((40.0, 45.0), (42.5, 50.0))}
MARMARA = ((40.0, 42.5), (27.5, 30.0))
YOL = ("balkan", "karadeniz")
_kes = lambda k: np.ix_((LA >= k[0][0]) & (LA <= k[0][1]), (LO >= k[1][0]) & (LO <= k[1][1]))
_agir = np.cos(np.radians(LA))


def kutu(x: np.ndarray, k) -> np.ndarray:
    """[..., enlem, boylam] → kutunun alan ağırlıklı ortalaması."""
    j, i = _kes(k)
    w = _agir[j[:, 0]]
    return (x[..., j[:, 0], :][..., i[0]].mean(-1) * w).sum(-1) / w.sum()


def nokta(x: np.ndarray, la: float, lo: float) -> np.ndarray:
    y, w = (LA[0] - la) / 2.5, (lo - LO[0]) / 2.5
    j, i = min(int(y), len(LA) - 2), min(int(w), len(LO) - 2)
    u, v = y - j, w - i
    return (1 - u) * ((1 - v) * x[..., j, i] + v * x[..., j, i + 1]) + u * ((1 - v) * x[..., j + 1, i] + v * x[..., j + 1, i + 1])


# --- taşınım ve yörünge ----------------------------------------------------------------------------------

def tasinim(t: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """850 hPa sıcaklık taşınımı −V·∇T, °C/gün; eksi soğuk taşınımı."""
    dy = 2.5 * KM * 1000
    ty = -np.gradient(t, dy, axis=-2)                                    # enlem kuzeyden güneye azalır
    tx = np.gradient(t, dy, axis=-1) / _agir[:, None]
    return -(u * tx + v * ty) * 86400


def _ornek(F: np.ndarray, m: np.ndarray, d: np.ndarray, la: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """F [üye, gün, enlem, boylam]'da (üye, kesirli gün, enlem, boylam) noktalarında doğrusal ara değer. Sektör dışı ve gün dışı NaN."""
    y, x = (LA[0] - la) / 2.5, (lo - LO[0]) / 2.5
    iyi = (y >= 0) & (y <= len(LA) - 1) & (x >= 0) & (x <= len(LO) - 1) & (d >= 0) & (d <= F.shape[1] - 1)
    y, x, z = (np.where(iyi, q, 0.) for q in (y, x, d))
    j, i, k = np.minimum(y.astype(int), len(LA) - 2), np.minimum(x.astype(int), len(LO) - 2), np.minimum(z.astype(int), max(F.shape[1] - 2, 0))
    a, b, c = y - j, x - i, z - k
    k2 = np.minimum(k + 1, F.shape[1] - 1)
    al = lambda q: (1 - a) * ((1 - b) * F[m, q, j, i] + b * F[m, q, j, i + 1]) + a * ((1 - b) * F[m, q, j + 1, i] + b * F[m, q, j + 1, i + 1])
    return np.where(iyi, (1 - c) * al(k) + np.where(c > 0, c * al(k2), 0), np.nan)


def yorunge(u: np.ndarray, v: np.ndarray, gun: np.ndarray, uye: np.ndarray, basla=BASLA, saat=GERI_SAAT, adim: float = 2.0) -> np.ndarray:
    """(uye[i], gun[i]) anında `basla` noktalarında olan havanın geriye yeri: [i, başlangıç, len(saat), (enlem, boylam)]. u, v: [üye, gün, enlem, boylam] m/s.

    İkinci dereceden Runge–Kutta, `adim` saat. Kaydın ilk gününden öncesi ya da sektör dışı NaN: uydurulmaz."""
    n, p = len(gun), len(basla)
    m, d = (np.repeat(np.asarray(q)[:, None], p, 1) for q in (uye, np.asarray(gun, float)))
    la, lo = (np.repeat(np.array([b[k] for b in basla])[None], n, 0) for k in (0, 1))
    k = adim * 3.6 / KM                                                  # m/s → derece / adım
    out = np.full((n, p, len(saat), 2), np.nan)
    for s in range(1, int(max(saat) / adim) + 1):
        x, y = _ornek(u, m, d, la, lo), _ornek(v, m, d, la, lo)
        l2, o2 = la - y * k / 2, lo - x * k / 2 / np.cos(np.radians(la))
        x, y = _ornek(u, m, d - adim / 48, l2, o2), _ornek(v, m, d - adim / 48, l2, o2)
        la, lo, d = la - y * k, lo - x * k / np.cos(np.radians(l2)), d - adim / 24
        if s * adim in saat:
            out[:, :, saat.index(int(s * adim))] = np.stack([la, lo], -1)
    return out


# --- jet -------------------------------------------------------------------------------------------------

def jet(u: np.ndarray, v: np.ndarray, kusak=(-10.0, 40.0)) -> dict[str, np.ndarray]:
    """[..., gün]: Avrupa kuşağında rüzgâr hızının boylam ortalamasında güney kol (22,5–45° K) ve kuzey kol (50–70° K) hızı (m/s) ve yeri (enlem); ayrıca Türkiye boylamlarında
    (25–45° D) 22,5–55° kuzeydeki en güçlü jetin enlemi ve hızı. En büyük değer aralığın ucundaysa ve dışarısı daha güçlüyse orada ayrı kol yoktur: NaN."""
    h = np.hypot(u, v)
    i, t = (LO >= kusak[0]) & (LO <= kusak[1]), (LO >= 25) & (LO <= 45)
    out = {}
    for ad, x, (g, k) in (("guney", h[..., i].mean(-1), (22.5, 45)), ("kuzey", h[..., i].mean(-1), (50, 70)), ("turkiye", h[..., t].mean(-1), (22.5, 55))):
        s = np.flatnonzero((LA >= g) & (LA <= k))
        y = np.where(np.isfinite(x[..., s]).all(-1, keepdims=True), x[..., s], -1)
        q = y.argmax(-1)
        hz = np.take_along_axis(y, q[..., None], -1)[..., 0]
        dis = lambda j: x[..., j] if 0 <= j < len(LA) else np.full(x.shape[:-1], -np.inf)
        yok = (hz < 0) | (q == 0) & (dis(s[0] - 1) > hz) | (q == len(s) - 1) & (dis(s[-1] + 1) > hz)
        out[ad] = np.stack([np.where(yok, np.nan, LA[s][q]), np.where(yok, np.nan, hz)], -1)
    return out


# --- blokaj ----------------------------------------------------------------------------------------------

def bloklu(z: np.ndarray) -> np.ndarray:
    """[..., gün, boylam] bool: anlık Tibaldi–Molteni ters gradyanı (merkez 60° ya da 57,5° kuzey), en az `BLOK_EN` komşu boylamda."""
    j = lambda la: int(round((80 - la) / 2.5))
    B = np.zeros(z.shape[:-2] + z.shape[-1:], bool)
    for d in (0, 2.5):
        a, b, c = (z[..., j(la - d), :] for la in (40, 60, 80))
        B |= ((b - a) / 20 > 0) & ((c - b) / 20 < GHGN)
    n = B.shape[-1]
    ac = np.stack([B[..., k:n - BLOK_EN + 1 + k] for k in range(BLOK_EN)]).all(0)              # uzunluğu yeten parçaların başları
    out = np.zeros_like(B)
    for k in range(BLOK_EN):
        out[..., k:n - BLOK_EN + 1 + k] |= ac
    return out


def blok_olaylari(B: np.ndarray, en_az: int = BLOK_GUN) -> list[dict]:
    """Tek üyenin [gün, boylam] ters gradyanı → [{ilk, son: gün sırası, yer: gün gün orta boylam, hareket: derece/gün}]; en az `en_az` gün süren, günden güne boylamca örtüşen parçalar."""
    L, n = label(B, np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]))
    out = []
    for k in range(1, n + 1):
        d, i = np.nonzero(L == k)
        g = np.unique(d)
        if len(g) < en_az:
            continue
        yer = [float(LO[i[d == x]].mean()) for x in g]
        out.append({"ilk": int(g[0]), "son": int(g[-1]), "yer": [round(y, 1) for y in yer], "hareket": round(float(np.polyfit(g, yer, 1)[0]), 1)})
    return sorted(out, key=lambda e: (e["ilk"], e["yer"][0]))


# --- oluk ve sırt ----------------------------------------------------------------------------------------

def _yuksek_gecir(z: np.ndarray) -> np.ndarray:
    """Yüksekliğin ±25° boylamlık (21 nokta) ortalamadan farkı; kuşağın uçlarında NaN."""
    c = np.cumsum(np.concatenate([np.zeros_like(z[..., :1]), z], -1), -1)
    out = np.full(z.shape, np.nan)
    out[..., 10:-10] = z[..., 10:-10] - (c[..., 21:] - c[..., :-21]) / 21
    return out


def eksen(z: np.ndarray, tur: str) -> dict[str, np.ndarray]:
    """Oluk (0–50° doğu, 42,5° K) ya da sırt (30° batı–30° doğu, 55° K) ekseni: {"yer": boylam, "guc": m, "egim": derece boylam / derece enlem, "degisim": m/gün, "hareket": derece/gün}.

    Eğim: ana enlemden kuzeye ve güneye üçer satır (±7,5°) izlenen uç noktaların doğrusal eğimi; artı = kuzeydoğu–güneybatı uzanım. Değişim ve hareket, bir gün önce
    bugünkü eksenin `SICRAMA` derece çevresindeki en güçlü noktaya göredir (aralık sınırı aranmaz). En uç değer aralığın ucundaysa ve dışarısı daha güçlüyse hepsi NaN'dır."""
    s, ana, (b, e) = (-1, 42.5, (0, 50)) if tur == "oluk" else (1, 55.0, (-30, 30))
    h = s * _yuksek_gecir(z)
    J = int(round((80 - ana) / 2.5))
    pen = np.flatnonzero((LO >= b) & (LO <= e))
    x = h[..., J, pen]
    iyi = np.isfinite(x).all(-1)
    i0 = pen[np.where(np.isfinite(x), x, -1e9).argmax(-1)]
    guc = np.take_along_axis(h[..., J, :], i0[..., None], -1)[..., 0]
    iyi &= ~((i0 == pen[0]) & (h[..., J, pen[0] - 1] > guc) | (i0 == pen[-1]) & (h[..., J, pen[-1] + 1] > guc))      # aralığın ucunda ve dışarısı daha güçlü: eksen burada değil
    yer = LO[i0]
    P = {J: i0}
    for yon in (-1, 1):
        i = i0
        for k in range(1, 4):                                            # komşu enlemde ±7,5° içindeki uç
            r = h[..., J + yon * k, :]
            A = np.stack([np.take_along_axis(r, np.clip(i + q, 0, len(LO) - 1)[..., None], -1)[..., 0] for q in range(-3, 4)], -1)
            i = np.clip(i + np.where(np.isfinite(A), A, -1e9).argmax(-1) - 3, 0, len(LO) - 1)
            P[J + yon * k] = i
    sat = sorted(P)
    X, Y = np.stack([LO[P[j]] for j in sat], -1), LA[sat]
    egim = ((X - X.mean(-1, keepdims=True)) * (Y - Y.mean())).sum(-1) / ((Y - Y.mean()) ** 2).sum()
    r = int(SICRAMA / 2.5)                                                # dünkü yeri: bugünkü eksenin çevresindeki en güçlü nokta, aralık sınırı olmadan
    once = np.concatenate([np.full(h[..., :1, J, :].shape, np.nan), h[..., :-1, J, :]], -2)
    I = np.clip(i0[..., None] + np.arange(-r, r + 1), 0, len(LO) - 1)
    A = np.take_along_axis(once, I, -1)
    q = np.where(np.isfinite(A), A, -1e9).argmax(-1)[..., None]
    var = np.isfinite(A).all(-1)
    d_guc, d_yer = guc - np.take_along_axis(A, q, -1)[..., 0], yer - LO[np.take_along_axis(I, q, -1)[..., 0]]
    nan = lambda q, m: np.where(m, q, np.nan)
    return {"yer": nan(yer, iyi), "guc": nan(guc, iyi), "egim": nan(egim, iyi), "degisim": nan(d_guc, var & iyi), "hareket": nan(d_yer, var & iyi)}


# --- gösterge: düzen kuruldu mu -----------------------------------------------------------------------------

GOS_SD = {"balkan": SD, "oluk": 80.75}                                   # `systems` günlük göstergelerinin oynaması: Balkanlar'da 850 hPa sıcaklığı (°C), Türkiye–Balkan 500 hPa yüksekliği (m)


def gosterge(S: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Sapmalar [üye, gün] → ({gösterge: üç gün ortalama, soğuk/alçak artı, sd}, düzen kurulu mu [üye, gün]): aynı göstergede en az iki gün art arda ≥ 1 sd."""
    I = {}
    for k, sd in GOS_SD.items():
        q = np.pad(-S[k] / sd, ((0, 0), (1, 1)), constant_values=np.nan)
        with np.errstate(all="ignore"):
            y = np.stack([q[:, :-2], q[:, 1:-1], q[:, 2:]])
            n = np.isfinite(y).sum(0)
            I[k] = np.where(n > 0, np.nansum(y, 0) / np.maximum(n, 1), np.nan)
    s = np.stack([I[k] >= 1 for k in GOS_SD])
    y = np.pad(s, ((0, 0), (0, 0), (1, 1)))
    return I, (s & (y[..., :-2] | y[..., 2:])).any(0)


# --- soğuğun varışı ve rotası ------------------------------------------------------------------------------

def _yon(u, v):
    """Rüzgârın geldiği yön, derece."""
    return np.degrees(np.arctan2(-u, -v)) % 360


def olcumler(X: dict[str, np.ndarray], ta: np.ndarray) -> dict[str, np.ndarray]:
    """Rotanın dayandığı gün gün ölçüler, [üye, gün]: İstanbul'da 850 hPa sapması, Marmara'da taşınım ve rüzgâr, her kapıda sapma / kuzeyli rüzgâr / taşınım. Yörünge ayrıdır."""
    A = tasinim(X["t850"], X["u850"], X["v850"])
    M = {"ist": nokta(ta, *IST), "adv": kutu(A, MARMARA), "u": kutu(X["u850"], MARMARA), "v": kutu(X["v850"], MARMARA)}
    for k, q in KAPI.items():
        M |= {f"{k}_t": kutu(ta, q), f"{k}_v": kutu(X["v850"], q), f"{k}_adv": kutu(A, q)}
    return M


def varislar(ist: np.ndarray, adv: np.ndarray, sd: float = SD) -> np.ndarray:
    """[üye, gün] bool: soğuğun İstanbul'un üstüne ulaştığı günler. Sapma ≤ −1 sd'ye o gün iniyor (önceki gün üstündeydi). Kaydın ilk günü varış sayılmaz: öncesi bilinmiyor."""
    s = ist <= -sd
    out = np.zeros(s.shape, bool)
    out[:, 1:] = s[:, 1:] & (ist[:, :-1] > -sd)
    return out


def kanitlar(M: dict, m: int, k: int, iz: np.ndarray) -> dict[str, str | None]:
    """Varışın (üye m, gün k) üç ayrı kanıtının gösterdiği yol; söyleyemeyen kanıt None. iz: [gün, başlangıç, saat, 2], üyenin bütün günleri.

    Alanlar günde bir andır, cephe iki an arasında geçer: varış günü ve ertesi gün birlikte okunur.
    yörünge  iki günün parça demetinin 24 saat önceki yerleri: 41° kuzeyin kuzeyinden ve 28° doğunun doğusundan gelen Karadeniz, batısından (39° kuzeyin kuzeyi) gelen Balkanlar;
             izlenebilen parçaların en az üçte ikisi aynı yoldaysa kanıttır
    taşınım  Marmara'da soğuk taşınımının en güçlü olduğu gün (varıştan bir gün önce – bir gün sonra) esen rüzgâr: 0–70° Karadeniz, 250–320° Balkanlar; arası (kuzey-kuzeybatı) iki yolun sınırıdır, kanıt sayılmaz
    kapı     varış günü ve önceki gün hangi kapıdan daha çok soğuk iniyor: kuzeyli rüzgâr × soğuk sapma. Biri öbürünün en az bir buçuk katı değilse kanıt yoktur"""
    n = M["ist"].shape[1]
    q = iz[k:min(k + 2, n), :, 0].reshape(-1, 2)
    q = q[np.isfinite(q).all(-1)]
    kd, bl = (q[:, 0] > 41) & (q[:, 1] >= 28), (q[:, 0] >= 39) & (q[:, 1] < 28)
    yor = None if len(q) < 3 else "karadeniz" if kd.mean() >= 2 / 3 else "balkan" if bl.mean() >= 2 / 3 else None
    g = np.arange(k - 1, min(k + 2, n))
    a = M["adv"][m, g]
    tas = None
    if np.isfinite(a).any() and np.nanmin(a) < 0:
        e = g[int(np.nanargmin(a))]
        y = float(_yon(M["u"][m, e], M["v"][m, e]))
        tas = "karadeniz" if y <= 70 else "balkan" if 250 <= y <= 320 else None
    o = slice(k - 1, k + 1)
    b, c = (float(np.mean(np.maximum(-M[f"{x}_v"][m, o], 0) * np.maximum(-M[f"{x}_t"][m, o], 0))) for x in YOL)
    kapi = None if not np.isfinite(b + c) or max(b, c) < SD or max(b, c) < 1.5 * min(b, c) else "balkan" if b > c else "karadeniz"
    return {"yorunge": yor, "tasinim": tas, "kapi": kapi}


def rota(E: dict[str, str | None]) -> str:
    """Kanıtlardan rota: en az iki kanıt aynı yolda ve hiçbiri öbür yolda değilse o yol; iki yol da görülüyorsa "karma"; yoksa "belirsiz"."""
    say = {y: sum(e == y for e in E.values()) for y in YOL}
    if all(say.values()):
        return "karma"
    y = max(say, key=say.get)
    return y if say[y] >= 2 else "belirsiz"


def cevre_kapi(M: dict, m: int, g: slice) -> list[str]:
    """Dönemde soğuğun gerçekten indiği kapılar: aynı günde sapma ≤ −1 sd, kuzeyli rüzgâr (v < 0) ve soğuk taşınımı birlikte."""
    return [k for k in KAPI if ((M[f"{k}_t"][m, g] <= -SD) & (M[f"{k}_v"][m, g] < 0) & (M[f"{k}_adv"][m, g] < 0)).any()]
