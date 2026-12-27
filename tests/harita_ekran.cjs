const assert=require("node:assert/strict"), vm=require("node:vm"),fs=require("node:fs");
const read=f=>fs.readFileSync(__dirname+"/../uygulama/"+f+".js","utf8");
const A=vm.runInNewContext(read("anomali")+"\nANOMALI",{atob});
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
for(const [f,y,k] of [["t850",3,5],["g850",-8,1],["z500",-60,1],["msl",1014.3,2]]){
  const L=fieldAt(0,f);
  assert.equal(L.V(29,41),y);assert.equal(L.index(y),k);
  assert.equal(L.V(389,41),y);
  for(const [name,g] of Object.entries(A.G)){
    const [x,v]=g.ileri(29,41),p=A.oku({querySelector:()=>null},D,0,f,name,x/g.w,v/g.h);
    assert.equal(p.text,L.describe(29,41));
    assert.ok(Math.abs(p.la-41)<1e-6&&Math.abs(p.lo-29)<1e-6);
  }
}
assert.equal(fieldAt(0,"z500").contour(29,41),5460);
assert.ok(Number.isNaN(fieldAt(0,"t850").V(0,40)));
assert.ok(Number.isNaN(fieldAt(0,"t850").V(1,40)));
assert.equal(fieldAt(0,"t850").V(2.5,40),3);
for(const [f,k] of [["t850",0],["g850",0],["z500",1],["msl",2]]){
  const L=fieldAt(1,f);assert.equal(L.index(L.V(29,41),L.B(29,41)),k);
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
  assert.equal(at(0,"t850").V(29,41),.96);assert.equal(at(0,"t850").describe(29,41),"+1,0 °C");assert.equal(at(0,"t850").index(.96),4);
  assert.equal(at(0,"z500").describe(29,41),"−61 m");assert.equal(at(0,"g850").describe(29,41),"−8,0 °C");
  assert.equal(at(0,"g850").index(-7.96),1);assert.equal(at(0,"t850").index(-.04),3);
  for(const f of ["t850","msl"]){assert.ok(Number.isNaN(at(1,f).V(0,40)));assert.ok(Number.isFinite(at(1,f).V(29,41)));}
  assert.ok(Number.isFinite(at(1,"z500").V(0,40)));
}
const app=read("app"),e={setAttribute(){}};
const track=vm.runInNewContext(app.slice(app.indexOf("const LCC ="),app.indexOf("const kucuk ="))+"\n({takipCiz,LCC})",{$:()=>e,esc:String,MAP_WIDE:{d:""}});
track.takipCiz({steps:[{key:"blok",name:"Batı Rusya bloğu",lat:62,lon:45,state:"uzak"},{key:"istanbul",name:"İstanbul",lat:41.01,lon:28.98,state:"tamam"},{key:"missing",name:"?",state:"uzak"}]});
const [x,y]=track.LCC(41.01,28.98);
assert.ok(e.innerHTML.includes(`data-place="istanbul" cx="${x}" cy="${y}"`));
assert.match(e.innerHTML,/Batı Rusya/);assert.doesNotMatch(e.innerHTML,/İskandinavya|NaN|missing/);
console.log("Yakın, uzak, eski, eksik alanlar, üç görünüm ve takip konumları geçti.");
