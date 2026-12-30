const assert=require("node:assert/strict"), vm=require("node:vm"),fs=require("node:fs");
const read=f=>fs.readFileSync(__dirname+"/../uygulama/"+f+".js","utf8");
const A=vm.runInNewContext(read("anomali")+"\nANOMALI",{atob,HMC:require("../uygulama/hm_cekirdek.js"),HM_ZEMIN:require("../uygulama/hm_zemin.js")});
function field(v,ny=49,nx=144,short=false){
  const b=Buffer.alloc(nx*ny*(short?2:1));
  for(let i=0;i<nx*ny;i++){
    const x=typeof v==="function"?v(i%nx,Math.floor(i/nx)):v;
    if(short)b.writeInt16LE(x,2*i);else b.writeUInt8(x&255,i);
  }
  return b.toString("base64");
}
const w={erken:false,alan:{
  tmin:{d:field(0,37),t10:field(-80,37,144,true)},
  t850:{d:field((i,j)=>i===0&&j===20?-128:15)},
  z500:{d:field(-15),z1:field(5460,49,144,true)},
  msl:{d:field(0),hpa10:field(10143,49,144,true)}
}};
const far={erken:true,alan:{t850:w.alan.t850},kar8:{d:field(50,25)},yon:{d:field(80,13,72)},
 eg:{t850:{ust:field(50,13,72)},z500:{alt:field(70,13,72),ust:field(68,13,72)},msl:{alt:field(50,13,72),ust:field(70,13,72)}}};
const D={weeks:[w,far,{...far,kar8:null},{...w,alan:{t850:w.alan.t850}}],olcek:{t850:.2,tmin:.25,z500:4,msl:.3}};
const fieldAt=(i,f)=>A.katman(D,i,f);
for(const [f,y,k] of [["t850",3,11],["g850",-8,11],["z500",-60,5],["msl",1014.3,0]]){
  const L=fieldAt(0,f);
  assert.equal(L.V(29,41),y);assert.equal(L.index(y),k);
  assert.equal(L.V(389,41),y);
  for(const [name,g] of Object.entries(A.G)){
    const [x,v]=g.ileri(29,41),p=A.oku({querySelector:()=>null},D,0,f,name,x/g.w,v/g.h);
    assert.equal(p.text,L.describe(29,41));
    assert.ok(Math.abs(p.la-41)<1e-6&&Math.abs(p.lo-29)<1e-6,name);
  }
}
assert.equal(fieldAt(0,"z500").contour(29,41),5460);
assert.ok(Number.isNaN(fieldAt(0,"t850").V(0,40)));
assert.ok(Number.isNaN(fieldAt(0,"t850").V(1,40)));
assert.equal(fieldAt(0,"t850").V(2.5,40),3);
// uzak hafta: sınıf olağanın katı (g850: pay), yan ayrı okunur
for(const [f,k,y] of [["t850",2,-1],["g850",5,0],["z500",0,0],["msl",1,1]]){
  const L=fieldAt(1,f);assert.equal(L.index(L.V(29,41),L.B(29,41)),k,f);assert.equal(L.taraf(L.V(29,41),L.B(29,41)),y,f);
  assert.equal(L.index(L.V(29,8),L.B(29,8)),-1);
}
assert.equal(fieldAt(2,"g850").V(29,41),1.6);
assert.equal(fieldAt(3,"g850").ready,false);
assert.equal(fieldAt(3,"msl").ready,false);
const doc={weeks:[{...w,alan:{tmin:{t10:"XX"}}}],olcek:D.olcek};
assert.equal(A.katman(doc,0,"g850").ready,false);
// yeni belge: ortak dağ maskesi bit olarak, haftanın kendi sıcaklık adımı, 1 m yükseklik sapması; renk yazılan sayıyla aynı sınıfta
{
  const bit=Buffer.alloc(882);bit[(20*144)>>3]|=128>>(20*144%8);
  const yeni={dag:bit.toString("base64"),weeks:[{erken:false,alan:{t850:{d:field(12),k:.08},z500:{f1:field(-61,49,144,true)},msl:w.alan.msl,tmin:{t10:w.alan.tmin.t10}}},{...far,alan:{}}]};
  const at=(i,f)=>A.katman(yeni,i,f);
  assert.equal(at(0,"t850").V(29,41),.96);assert.equal(at(0,"t850").describe(29,41),"+1,0 °C");assert.equal(at(0,"t850").index(.96),9);assert.equal(at(0,"t850").index(-.96),7);
  assert.equal(at(0,"z500").describe(29,41),"−61 m");assert.equal(at(0,"g850").describe(29,41),"−8,0 °C");
  assert.equal(at(0,"g850").index(-7.96),11);assert.equal(at(0,"g850").index(-7.9),12);assert.equal(at(0,"t850").index(-.04),8);
  for(const f of ["t850","msl"]){assert.ok(Number.isNaN(at(1,f).V(0,40)));assert.ok(Number.isFinite(at(1,f).V(29,41)));}
  assert.ok(Number.isFinite(at(1,"z500").V(0,40)));
}
// ince ızgara: düğümdeki değer aynen kalır, düğümler arası eğri komşu değerlerin dışına belirgin taşmaz
{ const h=(i,j)=>10130+Math.round(120*Math.sin(i/9)*Math.cos(j/5)),d={weeks:[{erken:false,alan:{msl:{hpa10:field(h,49,144,true)}}}]},V=A.katman(d,0,"msl").V;
  for(let j=0;j<49;j+=3)for(let i=0;i<144;i+=7)assert.ok(Math.abs(V(i*2.5,90-j*2.5)-h(i,j)/10)<.011);
  for(let j=2;j<46;j++)for(let i=0;i<143;i++){const L=[h(i,j),h(i+1,j),h(i,j+1),h(i+1,j+1)].map(x=>x/10),v=V(i*2.5+1.25,90-j*2.5-1.25);assert.ok(v>Math.min(...L)-1&&v<Math.max(...L)+1);} }
// lejantın renkleri haritanın sınıflarıyla aynıdır
for(const f of ["g850","t850","z500"]){const L=fieldAt(0,f),h=A.lejant(D,0,f);assert.equal(L.pal.r.length,L.pal.e.length+1);for(const c of L.pal.r)assert.ok(h.includes(`rgb(${c.join()})`));assert.equal(new Set(L.pal.r.map(String)).size,L.pal.r.length,f);}
// zemin: bilinen kara ve deniz noktaları doğru yanda; büyük halka kırpmada kaybolmaz
{ const Z=require("../uygulama/hm_zemin.js"),icinde=(k,x,y)=>{let n=0;for(const r of Z[k].kara){let lo=0,la=0,c=false;const P=[];for(let i=0;i<r.length;i+=2)P.push([(lo+=r[i])/100,(la+=r[i+1])/100]);P.forEach(([a,b],i)=>{const [d,f]=P.at(i-1);if((b>y)!==(f>y)&&x<(d-a)*(y-b)/(f-b)+a)c=!c;});n+=c;}return n%2;};
  for(const [k,x,y,z] of [["genis",33,39,1],["genis",2.3,48.8,1],["genis",37,55,1],["genis",15,20,1],["genis",-40,70,1],["genis",18,35,0],["genis",-30,40,0],["genis",34,43.5,0],["yakin",33,39,1],["yakin",30,34,0]])assert.equal(icinde(k,x,y),z,`zemin ${k} ${x} ${y}`); }
const app=read("app"),e={setAttribute(){}};
const track=vm.runInNewContext(app.slice(app.indexOf("const LCC ="),app.indexOf("const kucuk ="))+"\n({takipCiz,LCC})",{$:()=>e,esc:String,HM_ZEMIN:{},ANOMALI:{G:A.G,altlik(){}}});
const adim=[["vorteks","Kutup vorteksi",82,20],["blok","Batı Rusya bloğu",62,45],["sibirya","Sibirya yüksek basıncı, batı ucu",50,50],["kirim","Kırım (kuzeydoğu kapısı)",46,34],["balkan","Romanya–Bulgaristan (Balkan kapısı)",44.5,26],["istanbul","İstanbul üzeri (1500 m)",41.01,28.98],["karadeniz","Güneybatı Karadeniz",42.2,29.8]].map(([key,name,lat,lon])=>({key,name,lat,lon,state:"uzak"}));
for(const lon of [-20,0,18,35,45,60])for(const focus of ["blok","kirim","istanbul","karadeniz"]){
  const S=adim.map(s=>s.key==="blok"?{...s,lon}:s);track.takipCiz({focus,steps:[...S,{key:"missing",name:"?",state:"uzak"}]});
  const T=[...e.innerHTML.matchAll(/<text x="([\d.]+)" y="([\d.]+)" font-size="(\d+)".*?<\/tspan> ([^<]+)<\/text>/g)].map(m=>[+m[1],+m[2]-.8*m[3],+m[1]+(m[4].length+2)*m[3]*.52,+m[2]+.1*m[3]]);
  assert.equal(T.length,7,`${lon} ${focus}`);
  T.forEach((a,i)=>{assert.ok(a[0]>0&&a[2]<1120);T.slice(i+1).forEach(b=>assert.ok(a[0]>=b[2]||a[2]<=b[0]||a[1]>=b[3]||a[3]<=b[1],`${lon} ${focus} ${i}`));});
}
const [x,y]=track.LCC(41.01,28.98);
assert.ok(e.innerHTML.includes(`data-place="istanbul" cx="${x}" cy="${y}"`));
assert.match(e.innerHTML,/Batı Rusya/);assert.doesNotMatch(e.innerHTML,/İskandinavya|NaN|missing|<path/);
console.log("Yakın, uzak, eski, eksik alanlar, bütün görünümler, ince ızgara, lejant ve takip konumları geçti.");
