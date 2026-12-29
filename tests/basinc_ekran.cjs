const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const read = name=>fs.readFileSync(__dirname+'/../uygulama/'+name+'.js','utf8');
const app=read('app');
const part=(a,b)=>app.slice(app.indexOf(a),app.indexOf(b,app.indexOf(a)+1));
const ctx=new Proxy({createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)})},{get:(o,k)=>k in o?o[k]:()=>{},set:()=>true});
const canvas={getContext:()=>ctx},svg={setAttribute(){},querySelector:()=>null};
const Yol=class{moveTo(){}lineTo(){}closePath(){}rect(){}addPath(){}};
const sandbox={atob,Path2D:Yol,MAP_DUNYA:[],MAP_SINIR:[],HMC:require('../uygulama/hm_cekirdek.js'),HM_ZEMIN:require('../uygulama/hm_zemin.js'),document:{createElement:()=>({...canvas})}};
const {A,kart}=vm.runInNewContext(read('anomali')+'\nconst AN={f:"msl"};\n'+part('function basincKart','function aKart')+'\n({A:ANOMALI,kart:basincKart})',sandbox);
const raw=Buffer.alloc(49*144*2);
for(let j=0;j<49;j++) for(let i=0;i<144;i++){
 const x=i>72?i-144:i, peak=(a,b)=>Math.exp(-((j-a)**2+(x-b)**2)/20);
 raw.writeUInt16LE(j===12&&i===0?0:Math.round(10120-150*peak(11,-11)+180*peak(16,-3)),2*(j*144+i));
}
const z=Buffer.alloc(49*144).toString("base64"),n={msl:Buffer.alloc(19*72).toString('base64')};
const w={erken:false,alan:{msl:{d:z,hpa10:raw.toString("base64")}},basinc:[[62.5,-27.5,997,'A','İzlanda alçağı'],[50,-7.5,1030,'Y','Test']],
 gelen:{ad:'Orta Akdeniz',c:1,pay:.64,p:[[41,12],[36,22],[41,29]]},yorum:{maddeler:[{ad:'Test',t:'uzanıyor',d:'+'},{ad:'Sibirya yükseği',d:'+',t:'uzanıyor'}]}};
const doc={weeks:[w],olcek:{msl:.3},normal:{ilk:n,son:n,kod:{msl:[1010,.5]}}};
const F=A.gercek(doc,0,'msl');
assert.ok(Math.abs(F(-27.5,62.5)-997.2)<0.001);
assert.equal(F(332.5,62.5),F(-27.5,62.5));
assert.ok(Number.isNaN(F(0,60)));
for(const g of ['avrupa','dunya','yakin']){
 const {ileri,geri,w:wd,h}=A.G[g], [x,y]=ileri(29,41);
 assert.ok(geri(x,y).every((q,i)=>Math.abs(q-[29,41][i])<1e-6));
 A.ciz(canvas,svg,doc,0,'msl',g);
 assert.doesNotMatch(svg.innerHTML,/geliyor|Sibirya|NaN|Infinity|uzanıyor|undefined/);
 if(g==='avrupa'){
   assert.match(svg.innerHTML,/data-hpa="997"/);
   assert.match(svg.innerHTML,/data-hpa="1030"/);
   assert.match(svg.innerHTML,/data-isobar="1015"/);
   assert.doesNotMatch(svg.innerHTML,/<circle[^>]*r="(?:[6-9]|\d\d)/);            // merkezlerde dolu daire, İstanbul'da kutu yok
 }
 const p=A.oku(svg,doc,0,'msl',g,x/wd,y/h);
 assert.ok(kart(doc,0).b.includes(Math.round(p.top)+' hPa'));
}
assert.match(A.lejant(doc,0,'msl'),/5 hPa aralıklı eş basınç.*yüksek.*alçak.*Veri yok/);
assert.doesNotMatch(A.lejant(doc,0,'msl'),/olcek/);                                            // basınç renk sınıfı değil çizgidir
// eş basınç eğrisinin her noktası gerçekten o değerdedir
{ A.ciz(canvas,svg,doc,0,'msl','avrupa'); let n=0,en=0; for(const [,l,d] of svg.innerHTML.matchAll(/data-isobar="(\d+)" d="([^"]+)"/g)) for(const p of d.split(/[ML]/).filter(Boolean)){ const [x,y]=p.split(' ').map(Number),[lo,la]=A.G.avrupa.geri(x,y),v=F(lo,la); if(Number.isFinite(v)){n++;en=Math.max(en,Math.abs(v-l));} } assert.ok(n>200&&en<0.6,`${n} ${en}`); }
// uzak hafta: basınç değeri yoktur; başlık sıklık, çizgi ve merkez yok
{ const kat=(v)=>Buffer.alloc(13*72,v).toString('base64'),uz={weeks:[{erken:true,start:'2027-01-18',end:'2027-01-24',alan:{},basinc:w.basinc,eg:{msl:{alt:kat(100),ust:kat(40)}}}],dag:Buffer.alloc(882).toString('base64')};
  for(const g of ['avrupa','yakin','dunya']){ A.ciz(canvas,svg,uz,0,'msl',g); assert.match(svg.innerHTML,/Basınç sıklığı/); assert.doesNotMatch(svg.innerHTML,/data-isobar|data-hpa|hPa|NaN/); }
  A.ciz(canvas,svg,uz,0,'msl','avrupa'); assert.match(svg.innerHTML,/alçak sık.*en çok 2,0 kat/); assert.match(A.ad(uz.weeks[0],'msl'),/sıklığı/); assert.match(A.lejant(uz,0,'msl'),/alçak sık.*yüksek sık/); }
const old={...doc,weeks:[{...w,alan:{msl:{d:z}},basinc:[]}]};
assert.equal(A.gercek(old,0,'msl')(29,41),1010);
assert.match(kart(old,0).t,/Eski rapor/);
A.ciz(canvas,svg,old,0,'msl','avrupa');
assert.doesNotMatch(svg.innerHTML,/data-hpa|İzlanda|Sibirya|geliyor/);
assert.match(kart({...doc,weeks:[{alan:{}}]},0).b,/verisi yok/);
console.log("Basınç, maske, eski belge, üç görünüm, merkezler, eş basınç eğrisi, uzak hafta sıklığı ve imleç kontrolleri geçti.");
