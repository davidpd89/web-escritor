// Recorrido de lector: novedades y fechas de publicación (ronda samuel93).
// Uso: node qa/novedades-fechas-recorrido.mjs [publicada|local] [nombre-informe.json]
// «Hoy» se calcula en hora de Madrid. Cruza la web con data/reading-catalogue/libros/*.json.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseKey = process.argv[2] || 'publicada';
if (!Object.hasOwn(BASES, baseKey)) { console.error('Base desconocida: usa publicada o local'); process.exit(2); }
const BASE = BASES[baseKey];
const reportName = path.basename(process.argv[3] || 'novedades-fechas.json');
if (['', '.', '..'].includes(reportName)) { console.error('Nombre de informe no válido'); process.exit(2); }
const REPORT = path.join('qa-artifacts', reportName);

const madrid = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' });
const TODAY = madrid.format(new Date());
const dayNum = s => Date.parse(s + 'T00:00:00Z') / 86400000;
const age = s => dayNum(TODAY) - dayNum(s); // >0 publicado, <0 futuro

const dir = path.join('data', 'reading-catalogue', 'libros');
const books = fs.readdirSync(dir).filter(f => f.endsWith('.json')).flatMap(f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')));
const byIsbn = new Map(books.map(b => [String(b.isbn13), b]));

const fails = [];
const fail = (zona, msg) => { fails.push({ zona, msg }); console.log('FALLO', zona, msg); };
const sorted = (arr, dir) => arr.every((x, i) => i === 0 || (dir === 'desc' ? arr[i - 1] >= x : arr[i - 1] <= x));

const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, timezoneId: 'Europe/Madrid', locale: 'es-ES' });
  const page = await ctx.newPage();
  const net = [];
  page.on('console', m => { if (m.type() === 'error') net.push('consola: ' + m.text().slice(0, 160)); });
  page.on('response', r => { if (r.status() >= 400 && r.url().startsWith(BASE)) net.push(r.status() + ' ' + r.url()); });

  // 1. Vistas del catálogo
  // Las tarjetas se rellenan en diferido al paginar: esperar a que las visibles tengan contenido.
  const hydrated = () => page.waitForFunction(() => [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null).every(c => c.querySelector('a')), null, { timeout: 8000 }).catch(() => {});
  const readCards = async () => { await hydrated(); return readCardsNow(); };
  const readCardsNow = () => page.evaluate(() => [...document.querySelectorAll('li.catalogue-card')].filter(c => !c.hidden && c.offsetParent !== null).map(c => ({
    isbn: c.dataset.isbn, published: c.dataset.published || '', title: c.dataset.title,
    badge: [...c.querySelectorAll('[data-release-label]')].filter(e => !e.hidden).map(e => e.textContent.trim()).join('|'),
  })));
  const emptyVisible = () => page.evaluate(() => { const e = document.querySelector('[data-catalogue-empty]'); return !!e && !e.hidden && e.offsetParent !== null && e.textContent.trim().length > 10; });
  const expectBadge = d => (d && age(d) < 0 ? 'Próximamente' : d && age(d) <= 30 ? 'Novedad' : '');

  const views = { novedades: c => c.published && age(c.published) >= 0 && age(c.published) < 7, proximos: c => c.published && age(c.published) < 0, publicados: c => !c.published || age(c.published) >= 0 };
  for (const view of ['novedades', 'proximos', 'publicados', 'todos']) {
    await page.goto(`${BASE}/recomendaciones/#estado=${view}`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1200);
    const cards = await readCards();
    if (!cards.length && !(await emptyVisible())) fail('vista ' + view, 'lista vacía sin mensaje');
    if (view !== 'todos') for (const c of cards) if (!views[view](c)) fail('vista ' + view, `${c.isbn} ${c.published} no pertenece`);
    const dates = cards.map(c => c.published).filter(Boolean);
    if (view === 'novedades' || view === 'publicados') { if (!sorted(dates, 'desc')) fail('vista ' + view, 'no ordenada de más reciente a más antigua'); }
    if (view === 'proximos' && !sorted(dates, 'asc')) fail('vista ' + view, 'próximos no ordenados del más cercano al más lejano');
    if (view === 'publicados' && cards.some(c => !c.published) && dates.length) fail('vista publicados', 'libro sin fecha colado entre los fechados');
    for (const c of cards) {
      const b = byIsbn.get(c.isbn);
      if (!b) { fail('vista ' + view, `${c.isbn} no está en los datos`); continue; }
      if ((b.fecha_publicacion || '') !== c.published) fail('vista ' + view, `${c.isbn} fecha web ${c.published} ≠ datos ${b.fecha_publicacion}`);
      const want = expectBadge(c.published);
      if (c.badge !== want) fail('vista ' + view, `${c.isbn} ${c.published} muestra «${c.badge}» y debería «${want}»`);
    }
    const nav = await page.evaluate(() => document.querySelector('[data-catalogue-pagination]')?.textContent || '');
    const total = Number(/[Pp]ágina \d+ de (\d+)/.exec(nav)?.[1] ?? 1);
    let prev = dates.at(-1);
    for (const n of [...new Set([2, 3, Math.ceil(total / 2), total - 1, total])].filter(n => n >= 2 && n <= total)) {
      await page.goto(`${BASE}/recomendaciones/#estado=${view}&pagina=${n}`, { waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(500);
      const more = await readCards();
      const md = more.map(c => c.published);
      const dated = md.filter(Boolean);
      const dir = view === 'proximos' ? 'asc' : 'desc';
      if (!sorted(dated, dir)) fail(`vista ${view} p${n}`, 'orden roto dentro de la página');
      if (n === 2 && prev && dated[0] && (dir === 'desc' ? dated[0] > prev : dated[0] < prev)) fail(`vista ${view} p2`, 'orden roto entre página 1 y 2');
      const firstUndated = md.findIndex(x => !x), lastDated = md.map(Boolean).lastIndexOf(true);
      if (firstUndated >= 0 && lastDated > firstUndated) fail(`vista ${view} p${n}`, 'libro sin fecha colado entre los fechados');
      if (view !== 'todos') for (const c of more) if (!views[view](c)) fail(`vista ${view} p${n}`, `${c.isbn} ${c.published} no pertenece`);
      for (const c of more) { const want = expectBadge(c.published); if (c.badge !== want) fail(`vista ${view} p${n}`, `${c.isbn} ${c.published} muestra «${c.badge}» y debería «${want}»`); }
    }
    console.log(view, cards.length, 'tarjetas', total, 'páginas');
    if (view === 'novedades') await page.screenshot({ path: path.join('qa-artifacts', 'novedades-vista.png') });
  }

  // 2. Cruce de filtros (género) con vistas: nunca lista vacía sin mensaje
  await page.goto(`${BASE}/recomendaciones/#estado=novedades`, { waitUntil: 'networkidle' });
  const genres = await page.evaluate(() => [...new Set([...document.querySelectorAll('input[data-facet="genero"]')].map(i => i.value))].slice(0, 40));
  for (const view of ['novedades', 'proximos']) for (const g of genres) {
    await page.goto(`${BASE}/recomendaciones/#estado=${view}&genero=${encodeURIComponent(g)}`, { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(250);
    if (!(await readCards()).length && !(await emptyVisible())) fail(`filtro ${view}+${g}`, 'vacío sin mensaje');
  }

  // 3. Novedades de la semana
  await page.goto(`${BASE}/recomendaciones/novedades-de-la-semana/`, { waitUntil: 'networkidle' });
  const weeks = await page.evaluate(() => [...document.querySelectorAll('section[aria-labelledby^="week-20"]')].map(s => ({
    day: s.getAttribute('aria-labelledby').slice(5), head: s.querySelector('h2').textContent, note: s.querySelector('h2 + p')?.textContent || '',
    dates: [...s.querySelectorAll('li > p:first-of-type')].map(p => p.textContent.split(' · ')[0]),
    hrefs: [...s.querySelectorAll('a.catalogue-list-ficha')].map(a => a.getAttribute('href')),
  })));
  const fmt = new Intl.DateTimeFormat('es-ES', { timeZone: 'UTC', day: 'numeric', month: 'long', year: 'numeric' });
  const mondayStart = weeks[0]?.day;
  if (mondayStart && age(weeks[0].day) > 6) fail('semana', `la semana empieza ${weeks[0].day}, hoy es ${TODAY}`);
  for (const w of weeks) {
    const label = fmt.format(new Date(w.day + 'T00:00:00Z'));
    const n = Number(/(\d+) libros?/.exec(w.head)?.[1] ?? NaN);
    if (!w.dates.every(d => d === label)) fail('semana ' + w.day, `hay libros con otra fecha: ${[...new Set(w.dates)].join(', ')}`);
    const expected = books.filter(b => b.fecha_publicacion === w.day && b.estado === 'publicado').length;
    if (n !== expected && !(Math.abs(n - expected) <= expected * 0.05)) fail('semana ' + w.day, `cabecera ${n} libros, datos ${expected}`);
    if (w.day === TODAY && !/hoy/i.test(w.note)) fail('semana', 'el día de hoy no lleva «Hoy»');
    if (w.day !== TODAY && /^hoy/i.test(w.note)) fail('semana', `${w.day} marcado como hoy`);
  }

  // 4. Fichas: 60 variadas
  const pick = (arr, n) => arr.filter((_, i) => i % Math.max(1, Math.floor(arr.length / n)) === 0).slice(0, n);
  const pub = books.filter(b => b.estado === 'publicado' && b.slug);
  const sample = [
    ...pick(pub.filter(b => b.fecha_publicacion && age(b.fecha_publicacion) >= 0 && age(b.fecha_publicacion) <= 30), 12),
    ...pick(pub.filter(b => b.fecha_publicacion && age(b.fecha_publicacion) < 0 && age(b.fecha_publicacion) >= -30), 12),
    ...pick(pub.filter(b => b.fecha_publicacion && age(b.fecha_publicacion) < -30), 8),
    ...pick(pub.filter(b => b.fecha_publicacion && age(b.fecha_publicacion) > 365 * 20), 8),
    ...pick(pub.filter(b => b.fecha_publicacion && age(b.fecha_publicacion) > 30 && age(b.fecha_publicacion) < 400), 8),
    ...pick(pub.filter(b => !b.portada_local), 6),
    ...pick(pub.filter(b => !b.pvp_centimos), 6),
    ...pub.filter(b => !b.fecha_publicacion).slice(0, 4),
  ];
  const seen = new Set();
  for (const b of sample) {
    if (seen.has(b.slug)) continue; seen.add(b.slug);
    const url = `${BASE}/recomendaciones/libros/${b.slug}/`;
    const resp = await page.goto(url, { waitUntil: 'domcontentloaded' });
    if (!resp || resp.status() !== 200) { fail('ficha ' + b.slug, 'estado ' + resp?.status()); continue; }
    await page.waitForTimeout(350);
    const info = await page.evaluate(() => ({
      time: document.querySelector('time.catalogue-date')?.getAttribute('datetime') || '',
      text: document.querySelector('time.catalogue-date')?.textContent || '',
      label: [...document.querySelectorAll('[data-release-label]')].filter(e => !e.hidden).map(e => e.textContent.trim()),
      body: document.body.innerText,
      ld: [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent).join(' '),
    }));
    const d = b.fecha_publicacion || '';
    if (d) {
      if (info.time !== d) fail('ficha ' + b.slug, `fecha ficha ${info.time} ≠ datos ${d}`);
      if (info.text && info.text !== fmt.format(new Date(d + 'T00:00:00Z'))) fail('ficha ' + b.slug, `texto de fecha «${info.text}» ≠ ${d}`);
      const want = expectBadge(d);
      const got = info.label.find(t => /Novedad|Próximamente/.test(t)) || '';
      if (got !== want) fail('ficha ' + b.slug, `${d} muestra «${got}» y debería «${want}»`);
      if (age(d) >= 0 && /\b(Próximamente|Preventa|Reserva)\b/.test(info.body.split('\n').filter(l => !l.toLowerCase().includes('próximos')).join('\n'))) fail('ficha ' + b.slug, `publicado ${d} con texto de próximamente/preventa`);
      if (age(d) < 0 && /\bYa disponible\b/i.test(info.body)) fail('ficha ' + b.slug, `futuro ${d} como «ya disponible»`);
    } else if (info.time && info.time !== (b.fecha_publicacion_parcial || String(b.anio_publicacion || ''))) fail('ficha ' + b.slug, `sin fecha en datos pero la ficha enseña ${info.time}`);
  }
  console.log('fichas revisadas:', seen.size);
  const uniqueNet = [...new Set(net)];
  for (const n of uniqueNet) fail('red/consola', n);
} finally {
  await browser.close();
}
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(REPORT, JSON.stringify({ base: baseKey, hoy: TODAY, fallos: fails }, null, 1));
console.log(fails.length ? `${fails.length} fallos → ${REPORT}` : 'sin fallos');
process.exit(fails.length ? 1 : 0);
