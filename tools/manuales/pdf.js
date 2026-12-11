const { chromium } = require('playwright');
const fs = require('fs');
const lista = JSON.parse(fs.readFileSync('html/lista.json'));
const solo = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  fs.mkdirSync('pdf', { recursive: true });
  for (const [nombre, titulo] of lista) {
    if (solo && !nombre.startsWith(solo)) continue;
    await p.goto('file://' + process.cwd() + '/html/' + nombre + '.html', { waitUntil: 'load' });
    await p.pdf({ path: `pdf/${nombre}.pdf`, format: 'Letter', printBackground: true, displayHeaderFooter: true,
      margin: { top: '16mm', bottom: '18mm', left: '16mm', right: '16mm' },
      headerTemplate: '<span></span>',
      footerTemplate: `<div style="font-size:7.5pt;color:#5b6472;width:100%;padding:0 16mm;display:flex;justify-content:space-between;font-family:Arial,sans-serif"><span><b>Propiedad de Javier Álvarez Flores</b> · Pupitre · ${titulo}</span><span>Página <span class="pageNumber"></span> de <span class="totalPages"></span></span></div>` });
    console.log('ok', nombre);
  }
  await b.close();
})();
