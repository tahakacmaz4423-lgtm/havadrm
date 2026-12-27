const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const code=fs.readFileSync("uygulama/app.js","utf8");
const ctx=vm.createContext({});
const snippet=code.slice(code.indexOf('function atmosfer43Yaz('),code.indexOf('function haftaYaz('));
vm.runInContext(code.match(/^const esc = .+$/m)[0]+'\n'+snippet,ctx);
assert.equal(ctx.atmosfer43Yaz({}),"");
const html=ctx.atmosfer43Yaz({atmosfer43:[{name:"QBO",state:"tam",text:"<img>",source:"CPC"},{name:"IMS",state:"eksik",text:"Veri yok",error:"ValueError: <b>IMS"}]});
assert.ok(html.includes('1/2 tam')&&html.includes('Veri yok')&&html.includes('Neden: &lt;b&gt;IMS')&&!html.includes('<img>')&&!html.includes('<b>IMS'));
console.log("Gösterge ekranı, eksik veri, eski rapor ve metin güvenliği geçti.");
