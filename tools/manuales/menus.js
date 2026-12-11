// Vuelca el menú lateral de cada usuario demo a menus.json. Propiedad de Javier Álvarez Flores.
const { chromium } = require('playwright'); const fs = require('fs');
const B = 'http://localhost:8000';
const users = ['sostenedor','admin.red','sostenedor.red','admin.escuela','director','utp','inspector','convivencia','orientador','dupla','coord.pie','encargado.sep','coord.ciclo','secretaria','inventario','profe.parvularia','profe.lenguaje','profe.hc','profe.tp','profe.poli','unidocente.encargada','rural.encargado'];
(async () => { const b = await chromium.launch(); const out = {};
  for (const u of users) { const ctx = await b.newContext(); const p = await ctx.newPage();
    await p.goto(B + '/ingresar/'); await p.fill('input[name=username]', u); await p.fill('input[name=password]', 'demo1234');
    await Promise.all([p.waitForNavigation(), p.press('input[name=password]', 'Enter')]);
    out[u] = await p.$$eval('nav.p-nav > *', els => { const L = []; let g = null, items = [];
      const flush = () => { if (items.length) L.push(g ? `[${g}] ${items.join(' · ')}` : items.join(' · ')); items = []; };
      for (const e of els) { if (e.classList.contains('titulo')) { flush(); g = e.textContent.trim(); }
        else if (e.tagName === 'A') { const c = e.cloneNode(true); c.querySelectorAll('.badge').forEach(x => x.remove()); items.push(c.textContent.trim().replace(/\s+/g, ' ')); } }
      flush(); return L; });
    const SECC = ['Asistente y alertas','Seguimiento del libro','Ensayos y resultados','Convivencia','Inclusión (PIE y PACI)','Acompañamiento al aula','Equipo','PME y SEP','Inventario'];
    const links = await p.$$eval('nav.p-nav a', as => as.map(a => { const c = a.cloneNode(true); c.querySelectorAll('.badge').forEach(x => x.remove()); return [c.textContent.trim().replace(/\s+/g, ' '), a.getAttribute('href')]; }));
    for (const [t, h] of links) { if (!SECC.includes(t)) continue;
      await p.goto(B + h); const tabs = await p.$$eval('.p-pestanas-seccion a', as => as.map(a => { const c = a.cloneNode(true); c.querySelectorAll('.n').forEach(x => x.remove()); return c.textContent.trim().replace(/\s+/g, ' '); }));
      if (tabs.length) out[u] = out[u].map(l => l.replace(new RegExp('(^|\\] | · )' + t.replace(/[()]/g, '\\$&') + '(?= · |$)'), '$1' + t + ' (' + tabs.join(', ') + ')')); }
    out[u].push('ROL: ' + await p.$eval('.p-usuario .rol', e => e.textContent.trim()).catch(() => ''));
    await ctx.close(); console.log(u, out[u].length); }
  fs.writeFileSync('menus.json', JSON.stringify(out, null, 1)); await b.close(); })();
