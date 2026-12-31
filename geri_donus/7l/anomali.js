// Haftalık hava haritası. Her harita tek soruya cevap verir: kar soğuğu nerede, nerede normalden soğuk, 500 hPa yüksekliği, basınç nerede yüksek.
const ANOMALI = (() => {
  const RAD = Math.PI / 180, K = 3, NX = 144;
  // görünüm: genişlik, yükseklik, [boylam, enlem] → [x, y] ve tersi (görünmüyorsa null)
  const MY = (la) => (1.25 / RAD) * Math.log(Math.tan(Math.PI / 4 + 0.4 * la * RAD)), SOL = -170, UST = MY(80);
  const lambert = (la0, lo0, R, h) => { // Lambert azimutal eş alan
    const LO0 = lo0 * RAD, S0 = Math.sin(la0 * RAD), C0 = Math.cos(la0 * RAD), OY = h / 2;
    return { w: 360, h, ileri(lo, la) {
      const l = lo * RAD - LO0, s = Math.sin(la * RAD), c = Math.cos(la * RAD), k = 1 + S0 * s + C0 * c * Math.cos(l);
      if (k < 0.35) return null; const q = R * Math.sqrt(2 / k); return [180 + q * c * Math.sin(l), OY - q * (C0 * s - S0 * c * Math.cos(l))];
    }, geri(x, y) {
      const X = x - 180, Y = OY - y, r = Math.hypot(X, Y); if (r < 1e-6) return [lo0, la0]; const c = 2 * Math.asin(r / 2 / R), s = Math.sin(c), k = Math.cos(c);
      return [(LO0 + Math.atan2(X * s, r * C0 * k - Y * S0 * s)) / RAD, Math.asin(k * S0 + (Y * s * C0) / r) / RAD];
    } };
  };
  const G = {
    yakin: lambert(50, 24, 400, 340), avrupa: lambert(53, 18, 218, 320),
    dunya: { w: 360, h: Math.round(UST - MY(-28)), ileri: (lo, la) => (la < -29 ? null : [(((lo - SOL) % 360) + 360) % 360, UST - MY(la)]), // Miller
      geri: (x, y) => [x + SOL, (2.5 * Math.atan(Math.exp((0.8 * (UST - y) * RAD))) - 0.625 * Math.PI) / RAD] },
  };
  // t850: normalden fark (°C). Kırmızı–mavi yalnız sıcaklıktadır
  const FARK = { acik: ["#1f62bd", "#6fa6ea", "#c4dbf6", "#f2f1ed", "#fbd5c0", "#ee9874", "#ba382b"], koyu: ["#6fb0fb", "#2c6fc4", "#234a76", "#2b2e34", "#6b3a30", "#ad4e3b", "#f38a6c"] };
  // g850: en soğuk günlük ortalama. −8 °C üst seviye takip eşiği
  const BOLGE = { e: [-16, -8, 0], acik: ["#3a2a86", "#2f74d0", "#cfe2f7", "#fbeac8"], koyu: ["#b9a5ff", "#4f97f0", "#22384f", "#4a3a1d"] };
  const BASINC = { e: [1000, 1010, 1019, 1027], acik: ["#8a62c6", "#d3c3ee", "#f2f1ed", "#f8dfa0", "#e6b94f"], koyu: ["#9670dc", "#4b3a72", "#2b2e34", "#5d4a1f", "#a57f27"] };
  const SEHIR = [["Moskova", 55.8, 37.6], ["Kyiv", 50.4, 30.5], ["Berlin", 52.5, 13.4], ["Roma", 41.9, 12.5], ["Londra", 51.5, 0], ["Helsinki", 60.2, 25], ["Paris", 48.9, 2.3], ["Kahire", 30, 31.2], ["Oslo", 60, 10.7], ["Volgograd", 48.7, 44.5]];
  const CIZGI = { acik: { ink: "#14161c", kasa: "#ffffff", soguk: "#0b3fc4", ilik: "#c3200f", sirt: "#8a5300", alcak: "#5b2f9e", nokta: "#c3200f", iyi: "#14703a", kotu: "#b8261a", sinir: "#14161c" }, koyu: { ink: "#ffffff", kasa: "#101216", soguk: "#5aa9ff", ilik: "#ff7a5c", sirt: "#ffc861", alcak: "#c8aaff", nokta: "#ff7a5c", iyi: "#6fdc97", kotu: "#ff8f7d", sinir: "#ffffff" } };
  const coz = (b, T = Int8Array) => new T(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)).buffer);
  const kat = (v, e) => { let n = 0; while (n < e.length && v > e[n]) n++; return n; };
  // --- zemin: kara maskesi ve piksel → enlem/boylam bir kez hesaplanır
  const yer = {}, yol = {}; let kara = null;
  function karaMaske() {
    if (kara) return kara; const W = 1440, H = 720, c = document.createElement("canvas"); c.width = W; c.height = H; const x = c.getContext("2d", { willReadFrequently: true }); x.fillStyle = "#fff"; x.beginPath();
    for (const r of MAP_DUNYA) for (const kay of [-360, 0, 360]) { let o = r[0] / 10, tur = kay; // 180° boylamını aşan halka kesintisiz izlenir
      for (let i = 0; i < r.length; i += 2) { const lo = r[i] / 10; if (lo - o > 180) tur -= 360; else if (o - lo > 180) tur += 360; o = lo; x[i ? "lineTo" : "moveTo"]((lo + tur + 180) * 4, (90 - r[i + 1] / 10) * 4); } }
    x.fill("evenodd"); const d = x.getImageData(0, 0, W, H).data, m = new Uint8Array(W * H); for (let i = 0; i < m.length; i++) m[i] = d[4 * i + 3]; return (kara = m);
  }
  function izgara(g) {
    if (yer[g]) return yer[g];
    const { w, h, geri } = G[g], W = w * K, H = h * K, P = new Float32Array(2 * W * H), T = new Uint8Array(W * H), m = karaMaske();
    for (let y = 0, n = 0; y < H; y++) for (let x = 0; x < W; x++, n++) { const [lo, la] = geri((x + 0.5) / K, (y + 0.5) / K); P[2 * n] = lo; P[2 * n + 1] = la; T[n] = m[Math.min(719, Math.max(0, ((90 - la) * 4) | 0)) * 1440 + (((((lo + 180) % 360) + 360) % 360) * 4 | 0)]; }
    return (yer[g] = { P, T });
  }
  function cizgi(g, ad, L) {
    const a = g + ad; if (yol[a] != null) return yol[a];
    const { w, h, ileri } = G[g]; let d = "";
    for (const r of L) {
      let o = null, s = false;
      for (let i = 0; i < r.length; i += 2) {
        const p = ileri(r[i] / 10, r[i + 1] / 10), kenar = i && Math.abs(r[i]) === 1800 && Math.abs(r[i - 2]) === 1800;
        const ic = p && p[0] > -40 && p[0] < w + 40 && p[1] > -40 && p[1] < h + 40;
        if (ic && o && !kenar && Math.abs(p[0] - o[0]) < 90) { d += (s ? "" : `M${o[0].toFixed(1)} ${o[1].toFixed(1)}`) + `L${p[0].toFixed(1)} ${p[1].toFixed(1)}`; s = true; } else s = false;
        o = ic ? p : null;
      }
    }
    return (yol[a] = d);
  }
  // eş değer çizgileri: ekranda 4 birimlik ızgarada yürüyen kareler, uç uca eklenir → [[x, y], …]
  function esdeger(z, nx, ny, a, v) {
    const uc = new Map(), kes = (i, j, k) => { const p = z[j * nx + i], q = k ? z[(j + 1) * nx + i] : z[j * nx + i + 1], t = (v - p) / (q - p); return k ? [i * a, (j + t) * a] : [(i + t) * a, j * a]; };
    const ekle = (p, q) => { for (const [x, y] of [[p, q], [q, p]]) { const k = x[0] + "," + x[1] + "," + x[2]; (uc.get(k) || uc.set(k, []).get(k)).push([x, y]); } };
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const idx = j*nx+i;
      if (!Number.isFinite(z[idx]+z[idx+1]+z[idx+nx]+z[idx+nx+1])) continue;
      const A = z[j * nx + i] > v, B = z[j * nx + i + 1] > v, C = z[(j + 1) * nx + i + 1] > v, E = z[(j + 1) * nx + i] > v, L = [];
      if (A !== B) L.push([i, j, 0]); if (B !== C) L.push([i + 1, j, 1]); if (E !== C) L.push([i, j + 1, 0]); if (A !== E) L.push([i, j, 1]);
      if (L.length === 2) ekle(L[0], L[1]); else if (L.length === 4) {
        // Eyer hücresinde iki köşegenin hangisi bağlanıyor?
        const a=(z[idx]-v)*(z[idx+nx+1]-v), b=(z[idx+1]-v)*(z[idx+nx]-v);
        if (a>b) { ekle(L[0],L[1]); ekle(L[2],L[3]); }
        else { ekle(L[0],L[3]); ekle(L[1],L[2]); }
      }
    }
    const gor = new Set(), out = [], ad = (x) => x[0] + "," + x[1] + "," + x[2];
    const yuru = (k) => { const p = []; while (k && !gor.has(k)) { gor.add(k); const [x] = uc.get(k)[0]; p.push(kes(...x)); k = uc.get(k).map((e) => ad(e[1])).find((n) => !gor.has(n)); } return p; };
    for (const tek of [true, false]) for (const [k, e] of uc) if (!gor.has(k) && (!tek || e.length === 1)) { const p = yuru(k); if (!tek && p.length > 2) p.push(p[0]); if (p.length > 5) out.push(p); }
    return out;
  }
  const M = (p) => "M" + p.map((q) => q[0].toFixed(1) + " " + q[1].toFixed(1)).join("L");
  // Tam çözünürlükteki özgün alanlar ve eski belgeler aynı örnekleyiciden geçer.
  const erken = w => w.erken ?? (w.yorum?.istanbul || "").startsWith("Kar için hüküm");
  const cache = new WeakMap(), yok = () => NaN;
  const PAYRENK = { acik:["#1f489b","#418ad0","#afcfed","#f2f1ed"], koyu:["#a7deff","#489ff0","#285386","#252b34"] };
  const ZRENK = {acik:["#254588","#447ec3","#a6caec","#f2f1ed","#fcd8ad","#ef914e","#ba4a29"],
    koyu:["#8bbfff","#447acc","#254977","#292e36","#64402b","#ad622e","#f9a54c"]};
  const ES = {t850:[1,3,6],z500:[30,60,120]};
  function grid(raw,n,h,top,step,scale=1,kind="s",zero=0) {
    if (!raw || typeof raw !== "string") return null;
    let x;
    try { x = coz(raw,Uint8Array); } catch { return null; }
    if (x.length !== (kind==="bit"?Math.ceil(n*h/8):n*h*(kind==="i16"||kind==="p"?2:1))) return null;
    const view=new DataView(x.buffer), a=new Float64Array(n*h);
    for(let k=0;k<a.length;k++){
      if(kind==="bit"){a[k]=x[k>>3]>>(7-k%8)&1?NaN:0;continue;}
      const v=kind==="i16"?view.getInt16(k*2,true):kind==="p"?view.getUint16(k*2,true):kind==="u"?x[k]:view.getInt8(k);
      const bad=kind==="i16"?v===-32768:kind==="p"?v===0:kind==="s"&&v===-128;
      a[k]=bad?NaN:zero+scale*v;
    }
    const mix=(l,r,t)=>t<1e-8?l:t>1-1e-8?r:l+(r-l)*t;
    return (lo,la)=>{
      const y=(top-la)/step;
      if(y<0||y>h-1) return NaN;
      const x=(((lo%360+360)%360)/step)%n, i=Math.floor(x), j=Math.min(h-2,Math.floor(y)), t=x-i, u=y-j;
      const l=j*n+i,r=j*n+(i+1)%n;
      return mix(mix(a[l],a[r],t),mix(a[l+n],a[r+n],t),u);
    };
  }
  function normal(D,i,f) {
    const N=D.normal, k=N?.kod?.[f];
    if(!k) return null;
    const parse=x=>grid(x,72,19,90,5,k[1],"s",k[0]);
    if(N.hafta?.[f]?.[i]) return parse(N.hafta[f][i]);
    const a=parse(N.ilk?.[f]), b=parse(N.son?.[f]), t=i/Math.max(1,D.weeks.length-1);
    return a&&b?(lo,la)=>a(lo,la)*(1-t)+b(lo,la)*t:null;
  }
  const farkNo=(x,e)=>{const v=Math.abs(x),k=v>=e[2]?3:v>=e[1]?2:v>=e[0]?1:0;return x<0?3-k:3+k;};
  const yon=(x,y)=>x>=1.3&&x>y*1.15?-1:y>=1.3&&y>x*1.15?1:0;
  const format=(n,k=0)=>(Math.abs(n)<.5*10**-k?0:n).toFixed(k).replace(".",",").replace("-","−");
  const plus=(n,k)=> (n>=.5*10**-k?"+":"")+format(n,k);
  function katman(D,i,tur) {
    const w=D.weeks[i], er=erken(w), T=w.alan||{}, k8=er&&tur==="g850"&&!!w.kar8?.d;
    const save=cache.get(w)||cache.set(w,{}).get(w);
    if(save[tur]) return save[tur];
    const alt=tur==="g850"?"t850":tur;
    const field=(name,key="d",u=T[name]?.k??D.olcek?.[name],type="s")=>{
      const b=T[name]?.[key];
      if(!b || !Number.isFinite(u)) return null;
      const ny=name==="tmin"?37:(D.grid?.ny||49);
      return grid(b,NX,ny,90,2.5,u,type);
    };
    const mask=er&&alt!=="z500"?(D.dag?grid(D.dag,NX,D.grid?.ny||49,90,2.5,1,"bit"):field("t850","d",1)):null;
    let val,sec,contour,old=false;
    if(k8) val=grid(w.kar8.d,144,25,80,2.5,.01,"u");
    else if(er){
      const read=raw=>grid(raw,72,13,80,5,.02,"u");
      val=read(alt==="t850"?w.yon?.d:w.eg?.[alt]?.alt);
      sec=read(w.eg?.[alt]?.ust);
      if(!sec && tur!=="g850") val=null;
    }else if(tur==="msl"||tur==="g850"){
      const f=tur==="msl"?"msl":"tmin", isP=f==="msl";
      const key=isP?"hpa10":"t10";
      if(T[f]?.[key]) val=field(f,key,.1,isP?"p":"i16");
      else {
        const a=field(f), b=normal(D,i,f);
        if(a&&b) { val=(x,y)=>a(x,y)+b(x,y); old=true; }
      }
    }else {
      val=tur==="z500"&&T.z500?.f1?field("z500","f1",1,"i16"):field(tur);
      if(tur==="z500"){
        if(T.z500?.z1) contour=field("z500","z1",1,"i16");
        else {const N=normal(D,i,"z500");if(N&&val) {contour=(x,y)=>val(x,y)+N(x,y);old=true;}}
      }
    }
    if(er&&alt==="t850"&&!mask) val=null;                  // eski belgede maske yalnız 850 hPa alanındadır, basınç da onu kullanır
    const raw=val||yok;
    const V=(x,y)=>{
      if((er&&!k8&&(y<30||y>80)) || (mask&&!Number.isFinite(mask(x,y)))) return NaN;
      const a=raw(x,y);
      return Number.isFinite(a)?Math.round(a*1e6)/1e6:NaN;
    };
    const B=sec||yok;
    // Renk, ekranda yazan yuvarlanmış sayıdan seçilir: "+1,0 °C" yazan yer "1 ≤ Δ" renginde olur.
    const say=er?(k8?1000:100):tur==="msl"||tur==="z500"?1:10, yu=x=>Math.round(x*say+1e-7)/say;
    const index=(v,b)=>{
      if(!Number.isFinite(v)) return -1;
      v=yu(v);b=yu(b);
      if(k8) return v>=.5?0:v>=.25?1:v>=.1?2:3;
      if(er){
        if(tur==="g850") return v>=1.3?0:v<=.6?2:1;
        return Number.isFinite(b)?yon(v,b)+1:-1;
      }
      if(tur==="msl") return kat(v,BASINC.e);
      if(tur==="g850") return kat(v,BOLGE.e);
      return farkNo(v,ES[tur]);
    };
    const palette=t=>{
      if(k8) return PAYRENK[t];
      if(er) {
        const r=tur==="msl"?BASINC[t]:tur==="z500"?ZRENK[t]:FARK[t];
        return [r[0],r[Math.floor(r.length/2)],r.at(-1)];
      }
      return ({g850:BOLGE,t850:FARK,z500:ZRENK,msl:BASINC})[tur][t];
    };
    const describe=(x,y)=>{
      const v=yu(V(x,y)), b=yu(B(x,y)), n=index(v,b);
      if(n<0) return "Veri yok";
      if(k8) return "%"+format(100*v,1);
      if(er) {
        if(tur==="g850") return "Soğuk sıklığı "+format(v,2)+" kat";
        const a={t850:["Soğuk","ılık"],z500:["Düşük","yüksek"],msl:["Alçak","yüksek"]}[tur];
        return a[0]+" "+format(v,2)+" kat · "+a[1]+" "+format(b,2)+" kat";
      }
      if(tur==="msl") return v+" hPa";
      if(tur==="g850") return format(v,1)+" °C";
      return tur==="z500"?plus(v,0)+" m":plus(v,1)+" °C";
    };
    return save[tur]={V,B,index,palette,describe,old,er,k8,contour,ready:!!val};
  }
  const gercek=(D,i,f)=>katman(D,i,f).V;
  function ciz(tuval,svg,D,i,tur,g,koyu){
    const w=D.weeks[i],L=katman(D,i,tur),{V,B,index,er,k8}=L;
    const {w:W,h:H,ileri,geri}=G[g],t=koyu?"koyu":"acik",C=CIZGI[t],world=g==="dunya";
    const hex=c=>[1,3,5].map(j=>parseInt(c.slice(j,j+2),16));
    const colors=L.palette(t).map(hex),gray=hex(koyu?"#555963":"#cdcdd2");
    const {P,T}=izgara(g),width=W*K,height=H*K;
    tuval.width=width;tuval.height=height;
    const cx=tuval.getContext("2d");
    if(!L.img||L.key!==g+t){
      const im=cx.createImageData(width,height);
      for(let n=0;n<T.length;n++){
        const x=P[2*n],y=P[2*n+1],ix=index(V(x,y),B(x,y));
        const col=colors[ix]||gray, q=ix<0?1:(koyu ? .89+.11*T[n]/255:1-.055*T[n]/255);
        for(let k=0;k<3;k++) im.data[4*n+k]=col[k]*q;
        im.data[4*n+3]=255;
      }
      L.img=im;L.key=g+t;
      images.add(L);
      if(images.size>4){const first=images.values().next().value;first.img=null;images.delete(first);}
    }
    cx.putImageData(L.img,0,0);
    svg.setAttribute("viewBox",`0 0 ${W} ${H}`);
    const I=ileri(29,41), occupied=[], city=world?null:[I[0]+36,I[1]-18];
    const fits=(x,y,a,b)=>x>a+3&&x<W-a-3&&y>b+3&&y<H-b-3&&occupied.every(([u,v,p,q])=>Math.abs(x-u)>=a+p||Math.abs(y-v)>=b+q);
    const reserve=(...box)=>occupied.push(box);
    reserve(...I,8,8);
    let text="",paths="";
    const label=(x,y,size,value,col=C.ink,extra="")=>`<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" font-size="${size}" fill="${col}" ${extra}>${value}</text>`;
    if(city){
      const [x,y]=city;reserve(x,y,33,11);
      text+=`<rect x="${x-30}" y="${y-9}" width="60" height="18" rx="9" fill="${C.ink}" stroke-width="1"/>`+label(x,y+4,11,"İstanbul",C.kasa,'stroke="none"');
    }
    if(!er&&tur==="msl") for(const [lat,lon,ref,sym] of w.basinc||[]){
      if(![lat,lon,ref].every(Number.isFinite)||!["A","Y"].includes(sym))continue;
      const p=ileri(lon,lat),v=V(lon,lat);
      if(!p||!Number.isFinite(v)||Math.abs(v-ref)>1.5)continue;
      const [x,y]=p;
      if(!fits(x,y+6,17,19))continue;
      reserve(x,y+6,19,20);
      text+=`<g data-hpa="${Math.round(v)}"><circle cx="${x}" cy="${y}" r="10" fill="${sym==="Y"?C.sirt:C.alcak}" stroke-width="1.5"/>`+
        label(x,y+5,14,sym,C.kasa,'stroke="none"')+label(x,y+22,12,Math.round(v))+"</g>";
    }
    function isolines(fn,step,kind,only=null){
      const nx=W/2+1,ny=Math.floor(H/2)+1,z=new Float32Array(nx*ny);
      let low=Infinity,high=-Infinity;
      for(let j=0;j<ny;j++) for(let k=0;k<nx;k++){
        const [x,y]=geri(2*k,2*j),v=fn(x,y);
        z[j*nx+k]=v;
        if(Number.isFinite(v)){low=Math.min(low,v);high=Math.max(high,v);}
      }
      if(!(high>low))return;
      const levels=only||Array.from({length:Math.min(90,Math.ceil(high/step)-Math.ceil(low/step))},(_,j)=>(j+Math.ceil(low/step))*step);
      for(const v of levels){
        const lines=esdeger(z,nx,ny,2,v+1e-6).sort((a,b)=>b.length-a.length);
        if(!lines.length)continue;
        const bold=kind==="pay"||kind==="soguk"&&v===-8;
        const d=lines.map(M).join("");
        if(bold)paths+=`<path d="${d}" stroke="${C.kasa}" stroke-width="3.4" opacity=".84"/>`;
        paths+=`<path data-${kind}="${v}" d="${d}" stroke="${C.ink}" opacity="${bold?1:.53}" stroke-width="${bold?1.8:.8}"/>`;
        if(world||lines[0].length<32||kind==="isobar"&&v%10||kind==="yukseklik"&&v%120) continue;
        for(const f of [.5,.25,.75,.13,.87]){
          const [x,y]=lines[0][Math.floor(f*lines[0].length)];
          if(!fits(x,y,18,10))continue;
          reserve(x,y,25,13);
          text+=label(x,y+3.4,10,kind==="pay"?"%50":kind==="sapma"?plus(v,0)+"°":kind==="soguk"?format(v)+"°":v);break;
        }
      }
    }
    if(k8)isolines(V,1,"pay",[.5]);
    if(!er){
      if(tur==="msl")isolines(V,5,"isobar");
      if(tur==="g850")isolines(V,8,"soguk",[-16,-8,0]);
      if(tur==="t850")isolines(V,3,"sapma",[-6,-3,-1,1,3,6]);
      if(tur==="z500"&&L.contour)isolines(L.contour,60,"yukseklik");
    }
    if(!world) for(const [name,lat,lon] of SEHIR){
      const p=ileri(lon,lat);
      if(!p||!Number.isFinite(V(lon,lat)))continue;
      const [x,y]=p,a=name.length*2.9+4;
      if(!fits(x,y-6,a,10))continue;
      reserve(x,y-6,a+4,13);
      text+=`<circle cx="${x}" cy="${y}" r="1.55" fill="${C.ink}" stroke-width=".9"/>`+label(x,y-4,9,name);
    }
    svg.innerHTML=`<g fill="none" stroke="${C.sinir}" stroke-linejoin="round"><path d="${cizgi(g,"kiyi",MAP_DUNYA)}" stroke-opacity=".6" stroke-width=".78"/>${world?"":`<path d="${cizgi(g,"sinir",MAP_SINIR)}" stroke-opacity=".28" stroke-width=".6"/>`}${paths}<path d="${cizgi(g,"tr",MAP_TR)}" stroke-width="1.2"/></g>
    <circle cx="${I[0]}" cy="${I[1]}" r="${world?2.5:4.2}" fill="${C.kasa}" stroke="${C.ink}" stroke-width="${world?1.4:2.4}"/>
    <g text-anchor="middle" font-weight="700" stroke="${C.kasa}" stroke-width="2.8" paint-order="stroke" stroke-linejoin="round">${text}</g><g id="aim"></g>`;
  }
  const images=new Set();
  function oku(svg,D,i,tur,g,fx,fy) {
    const {w,h,geri}=G[g],x=fx*w,y=fy*h,[lo,la]=geri(x,y),L=katman(D,i,tur);
    const im=svg.querySelector("#aim");
    if(im) im.innerHTML=`<circle cx="${x}" cy="${y}" r="6" fill="none" stroke="var(--bg)" stroke-width="4"/><circle cx="${x}" cy="${y}" r="6" fill="none" stroke="var(--ink)" stroke-width="2"/>`;
    return {lo:((lo+540)%360)-180,la,top:L.V(lo,la),text:L.describe(lo,la)};
  }
  return {ciz,oku,erken,gercek,katman,G,BASINC,CIZGI,PAYRENK,BOLGE,FARK,ZRENK};
})();
