// Descarga PDFs de documentos oficiales para mostrarlos como imagen. Propiedad de Javier Álvarez Flores.
const { chromium } = require('playwright'); const fs = require('fs'); const B='http://localhost:8000';
(async()=>{const b=await chromium.launch();const ctx=await b.newContext();const p=await ctx.newPage();
await p.goto(B+'/ingresar/');await p.fill('input[name=username]','secretaria');await p.fill('input[name=password]','demo1234');await Promise.all([p.waitForNavigation(),p.press('input[name=password]','Enter')]);
for (const [n,u] of [['oficio','/documentos/1/documento.pdf'],['reunion','/documentos/4/documento.pdf']]) { const r=await ctx.request.get(B+u); fs.writeFileSync(`/tmp/doc-${n}.pdf`, await r.body()); console.log(n, r.status(), r.headers()['content-type']); }
await b.close();})();
