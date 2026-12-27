const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const read = name=>fs.readFileSync(__dirname+'/../uygulama/'+name+'.js','utf8');
const app=read('app');
const part=(a,b)=>app.slice(app.indexOf(a),app.indexOf(b,app.indexOf(a)+1));
const ctx={createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData(){},beginPath(){},fill(){},getImageData:()=>({data:new Uint8Array(1440*720*4)})};
const canvas={getContext:()=>ctx},svg={setAttribute(){},querySelector:()=>null};
const sandbox={atob,MAP_DUNYA:[],MAP_TR:[],MAP_SINIR:[],document:{createElement:()=>canvas}};
const {A,kart,lej}=vm.runInNewContext(read('anomali')+'\nconst AN={f:"msl"};\n'+part('function basincKart','function aKart')+part('function aLejant','const anHafta')+'\n({A:ANOMALI,kart:basincKart,lej:aLejant})',sandbox);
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
 A.ciz(canvas,svg,doc,0,'msl',g,true);
 assert.doesNotMatch(svg.innerHTML,/geliyor|Sibirya|NaN|Infinity|uzanıyor/);
 if(g==='avrupa'){
   assert.match(svg.innerHTML,/data-hpa="997"/);
   assert.match(svg.innerHTML,/data-hpa="1030"/);
   assert.match(svg.innerHTML,/data-isobar="1015"/);
 }
 const p=A.oku(svg,doc,0,'msl',g,x/wd,y/h);
 assert.ok(kart(doc,0).b.includes(Math.round(p.top)+' hPa'));
}
assert.doesNotMatch(lej(false,false),/kar için/);
assert.match(lej(true,false),/1020–1027 hPa/);
const old={...doc,weeks:[{...w,alan:{msl:{d:z}},basinc:[]}]};
assert.equal(A.gercek(old,0,'msl')(29,41),1010);
assert.match(kart(old,0).t,/Eski rapor/);
A.ciz(canvas,svg,old,0,'msl','avrupa',false);
assert.doesNotMatch(svg.innerHTML,/data-hpa|İzlanda|Sibirya|geliyor/);
assert.match(kart({...doc,weeks:[{alan:{}}]},0).b,/verisi yok/);
console.log("Basınç, maske, eski belge, üç görünüm, merkezler, imleç ve renk kontrolleri geçti.");
