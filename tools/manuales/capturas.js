// Toma todas las capturas de los manuales según capturas.json. Propiedad de Javier Álvarez Flores.
// Uso: node capturas.js [nombre ...]   (sin nombres: todas). Servidor en http://localhost:8000 con datos_demo.
const { chromium } = require('playwright'); const fs = require('fs');
const B = 'http://localhost:8000';
const plan = JSON.parse(fs.readFileSync(__dirname + '/capturas.json'));
const solo = process.argv.slice(2);
fs.mkdirSync(__dirname + '/shots/extra', { recursive: true });
async function limpiar(p) { await p.evaluate(() => { document.querySelectorAll('.modal.show, #modalAsistente, .modal-backdrop').forEach(m => m.remove());
  document.body.classList.remove('modal-open'); document.body.style.overflow = 'auto';
  document.querySelectorAll('details.p-grupo, details.card').forEach(d => d.open = true); }); }
async function haciaTexto(p, t) { const el = p.locator(`text=${t}`).first(); if (await el.count()) { await el.scrollIntoViewIfNeeded(); await p.evaluate(() => window.scrollBy(0, -70)); } else console.log('  (no se encontró el texto)', t); }
(async () => {
  const b = await chromium.launch(); const sesiones = {};
  async function pagina(u) {
    if (u === null) { const ctx = await b.newContext({ viewport: { width: 1360, height: 860 } }); return [ctx, await ctx.newPage(), true]; }
    if (!sesiones[u]) { const ctx = await b.newContext({ viewport: { width: 1360, height: 860 } }); const p = await ctx.newPage();
      await p.goto(B + '/ingresar/'); await p.fill('input[name=username]', u); await p.fill('input[name=password]', 'demo1234');
      await Promise.all([p.waitForNavigation(), p.press('input[name=password]', 'Enter')]); sesiones[u] = p; }
    return [null, sesiones[u], false];
  }
  for (const [nombre, u, url, extra] of plan) {
    if (solo.length && !solo.includes(nombre)) continue;
    const [ctx, p] = await pagina(u);
    try {
      const pasos = (extra || '').split('|').filter(Boolean);
      for (const x of pasos.filter(x => x.startsWith('entrar:'))) {
        await p.goto(B + '/plataforma/'); const f = p.locator(`form[action="/plataforma/${x.slice(7)}/entrar/"] button`).first();
        await Promise.all([p.waitForNavigation(), f.click()]); }
      await p.goto(B + url, { timeout: 45000 }); if (!pasos.includes('sinlimpiar')) await limpiar(p);
      for (const x of pasos) {
        if (x.startsWith('texto:')) await haciaTexto(p, x.slice(6));
        else if (x.startsWith('click:')) { await p.locator(`text=${x.slice(6)}`).first().click(); await p.waitForTimeout(700); }
        else if (x.startsWith('scroll:')) await p.evaluate(n => window.scrollBy(0, n), +x.slice(7));
        else if (x === 'perfil') await p.evaluate(() => { const h = [...document.querySelectorAll('h2')].find(e => /perfil/i.test(e.textContent)); if (h) { h.scrollIntoView(); window.scrollBy(0, -80); } });
        else if (x.startsWith('constructor')) { await p.waitForTimeout(2500); await p.locator('input[type=checkbox][name^=oas]').first().check(); await p.locator('.btn-constructor-objetivo').first().click(); await p.waitForTimeout(1500);
          if (x.endsWith(':actitud')) { await p.waitForTimeout(1500); const a = p.locator('#co-actitudes button').first(); if (await a.count()) { await a.click(); await p.waitForTimeout(1200); } else console.log('  (sin actitudes)'); } }
        else if (x === 'clave') { p.once('dialog', d => d.accept()); await Promise.all([p.waitForNavigation(), p.click('text=Restablecer contraseña')]); }
      }
      await p.mouse.move(5, 5); await p.waitForTimeout(400);
      await p.screenshot({ path: `${__dirname}/shots/extra/${nombre}.jpg`, type: 'jpeg', quality: 72 });
      if (pasos.some(x => x.startsWith('entrar:'))) { await p.goto(B + '/');
        const s = p.locator('form[action*="plataforma/salir"] button').first(); if (await s.count()) await Promise.all([p.waitForNavigation(), s.click()]); }
      console.log('ok', nombre, p.url());
    } catch (e) { console.log('ERR', nombre, e.message.slice(0, 160)); }
    if (ctx) await ctx.close();
  }
  await b.close();
})();
