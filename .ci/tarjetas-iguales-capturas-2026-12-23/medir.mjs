// Mide y captura las tarjetas del catálogo. Uso: node medir.mjs <raiz> <salida> [ruta]
import { chromium } from 'playwright';
import { createServer } from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
const [root, out, route = '/recomendaciones/', base = ''] = process.argv.slice(2);
const CSS = process.env.CSS_ANTES || process.env.CSS_NUEVO;
const types = {'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.svg':'image/svg+xml','.webp':'image/webp','.avif':'image/avif','.jpg':'image/jpeg','.png':'image/png','.woff2':'font/woff2'};
const server = createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  let f = path.join(root, p); if (p.endsWith('/')) f = path.join(f, 'index.html');
  if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) { if (fs.existsSync(f + '/index.html')) f += '/index.html'; else { res.writeHead(404); return res.end(); } }
  res.writeHead(200, {'content-type': types[path.extname(f)] || 'application/octet-stream'}); fs.createReadStream(f).pipe(res);
}).listen(0);
const port = server.address().port;
fs.mkdirSync(out, {recursive: true});
const browser = await chromium.launch({headless: true});
const resumen = {};
try {
  for (const [name, vp] of [['escritorio-1440', {width: 1440, height: 1000}], ['movil-390', {width: 390, height: 844}]]) {
    const page = await browser.newPage({viewport: vp, deviceScaleFactor: vp.width < 500 ? 2 : 1});
    if (CSS) await page.route(/reading-catalogue\.css/, r => r.fulfill({contentType: 'text/css', body: fs.readFileSync(CSS, 'utf8')}));
    await page.goto((base || `http://127.0.0.1:${port}`) + route, {waitUntil: 'domcontentloaded', timeout: 90000}); await page.waitForTimeout(5000);
    await page.evaluate(() => document.fonts.ready);
    await page.addStyleTag({content: '.catalogue-card{content-visibility:visible!important}'});
    if (process.env.MODO) await page.evaluate(m => document.querySelector('.reading-catalogue').dataset.formatMode = m, process.env.MODO);
    if (process.env.SINOPSIS) await page.evaluate(async limit => {
      // Simula el corte nuevo de origen (CARD_SYNOPSIS=320) con la sinopsis de la ficha publicada de cada libro.
      const cut = t => t.length <= limit ? t : t.slice(0, limit).replace(/ [^ ]*$/, '').replace(/[ ,;:\-–—]+$/, '') + '…';
      await Promise.all([...document.querySelectorAll('.catalogue-card[data-card="libro"]')].slice(0, 24).map(async c => {
        try { const html = await (await fetch(c.querySelector('.catalogue-card__ficha').href)).text();
          const doc = new DOMParser().parseFromString(html, 'text/html');
          const t = [...doc.querySelectorAll('[data-catalogue-description] p')].map(p => p.textContent.trim()).join(' ').replace(/\s+/g, ' ');
          if (t) c.querySelector('.catalogue-card__description').textContent = cut(t); } catch {}
      }));
    }, Number(process.env.SINOPSIS));
    await page.waitForTimeout(300);
    const data = await page.evaluate(() => {
      const H = el => el ? Math.round(el.getBoundingClientRect().height * 10) / 10 : null;
      return [...document.querySelectorAll('.catalogue-card[data-card="libro"]')].slice(0, 60).map((c, i) => {
        const d = c.querySelector('.catalogue-card__description'), lh = parseFloat(getComputedStyle(d).lineHeight);
        const a = c.querySelector('h3 a'), alh = parseFloat(getComputedStyle(a).lineHeight);
        const tags = [...c.querySelectorAll('.catalogue-tags--compact li')], ul = c.querySelector('.catalogue-tags--compact');
        const f = c.querySelector('.catalogue-formats--card'), syn = d.getBoundingClientRect(), fr = f.getBoundingClientRect();
        return {i, card: H(c), when: H(c.querySelector('.catalogue-when')), h3: H(c.querySelector('h3')), tituloLineas: Math.round(H(a) / alh),
          autor: H(c.querySelector('.catalogue-author')), byline: H(c.querySelector('.catalogue-byline')), estrellas: H(c.querySelector('.catalogue-rating-line')),
          tags: H(ul), tagsVisibles: tags.filter(li => li.offsetTop - ul.offsetTop < 5).length, tagsTotal: tags.length,
          sinopsis: H(d), lineasCaben: Math.round(syn.height / lh * 100) / 100, clamp: getComputedStyle(d).webkitLineClamp,
          desborda: d.scrollHeight > d.clientHeight + 1, cajaLineas: Math.round(d.clientHeight / lh * 1000) / 1000, huecoHastaPrecios: Math.round(fr.top - syn.bottom),
          filas: f.querySelectorAll('li').length, formatos: H(f), top: Math.round(c.getBoundingClientRect().top), x: Math.round(c.getBoundingClientRect().left),
          titulo: a.textContent.trim().slice(0, 40)};
      });
    });
    resumen[name] = process.env.SINOPSIS ? data.slice(0, 24) : data;
    // capturas: primeras filas del listado y una tarjeta de cada caso
    await page.evaluate(() => { for (const el of document.querySelectorAll('body *')) { const p = getComputedStyle(el).position; if (p === 'fixed' || p === 'sticky') el.style.setProperty('visibility', 'hidden', 'important'); } document.activeElement?.blur(); });
    const grid = page.locator('ul:has(> .catalogue-card[data-card="libro"])').first();
    await grid.scrollIntoViewIfNeeded();
    const box = await grid.boundingBox(); box.y += await page.evaluate(() => scrollY);
    await page.screenshot({path: path.join(out, `${process.env.PREFIJO || ''}${name}-rejilla.png`), fullPage: true, clip: {x: 0, y: box.y - 10, width: vp.width, height: Math.min(box.height, vp.width < 500 ? 2400 : 1900) + 20}});
    await page.close();
  }
} finally { await browser.close(); server.close(); }
fs.writeFileSync(path.join(out, 'medidas.json'), JSON.stringify(resumen, null, 1));
for (const [name, rows] of Object.entries(resumen)) {
  const alturas = [...new Set(rows.map(r => r.card))];
  console.log(name, 'tarjetas', rows.length, 'alturas distintas', JSON.stringify(alturas));
  for (const k of ['when', 'h3', 'autor', 'byline', 'estrellas', 'tags']) console.log('  ', k, JSON.stringify([...new Set(rows.map(r => r[k]))]));
  console.log('   titulo 1/2 lineas', rows.filter(r => r.tituloLineas === 1).length, '/', rows.filter(r => r.tituloLineas === 2).length, ' filas 3/4', rows.filter(r => r.filas === 3).length, '/', rows.filter(r => r.filas === 4).length);
  console.log('   lineasCaben', JSON.stringify([...new Set(rows.map(r => r.filas + ':' + r.lineasCaben + ':clamp' + r.clamp))]), 'hueco', JSON.stringify([...new Set(rows.map(r => r.huecoHastaPrecios))]), 'caja/lineas', JSON.stringify([...new Set(rows.map(r => r.cajaLineas))]));
  console.log('   tags visibles/total', JSON.stringify([...new Set(rows.map(r => r.tagsVisibles + '/' + r.tagsTotal))]));
}
