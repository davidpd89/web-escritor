// Recorrido de lector sobre el buscador: Pagefind (el que usa el asistente) y el buscador del catálogo.
// Uso: node qa/buscador-lector.mjs [publicada|local] [nombre=buscador-resultado.json]
// El informe va siempre a qa-artifacts/ (solo se usa el nombre del fichero) y la base es un origen conocido,
// nunca una URL libre: SonarCloud marca path traversal/SSRF si la ruta o la URL salen de la línea de órdenes.
// Cada consulta lleva `exp` (un trozo del título esperado, sin tildes) o `isbn`; el script comprueba antes
// con data/reading-catalogue/libros/*.json que el libro existe, y solo entonces exige que salga.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const BASE = BASES[process.argv[2] || 'publicada'];
if (!BASE) throw new Error(`base desconocida: usa ${Object.keys(BASES).join(' o ')}`);
const NOMBRE = path.basename(process.argv[3] || 'buscador-resultado.json');
if (['', '.', '..'].includes(NOMBRE)) throw new Error('nombre de salida no válido');
fs.mkdirSync('qa-artifacts', { recursive: true });
const OUT = path.join('qa-artifacts', NOMBRE);
const norm = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9ñ]+/g, ' ').trim();

const dir = 'data/reading-catalogue/libros';
const libros = [];
for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.json'))) {
  for (const b of JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'))) libros.push({ id: b.id, isbn: b.isbn13 || '', t: norm(b.titulo), a: norm((b.autores || []).join(' ')), slug: b.slug });
}
const existe = q => (q.isbn ? libros.some(l => l.isbn === q.isbn) : q.exp ? libros.some(l => l.t.includes(norm(q.exp)) && (!q.autor || l.a.includes(norm(q.autor)))) : null);

const C = (q, o = {}) => ({ q, ...o });
const consultas = [
  C('el quijote', { exp: 'quijote' }), C('El Quijote', { exp: 'quijote' }), C('EL QUIJOTE', { exp: 'quijote' }), C('quijote', { exp: 'quijote' }),
  C('don quijote de la mancha', { exp: 'quijote' }), C('cien años de soledad', { exp: 'cien anos de soledad' }), C('cien anos de soledad', { exp: 'cien anos de soledad' }),
  C('CIEN AÑOS DE SOLEDAD', { exp: 'cien anos de soledad' }), C('la sombra del viento', { exp: 'sombra del viento' }), C('la sombra del viento zafon', { exp: 'sombra del viento' }),
  C('el principito', { exp: 'principito' }), C('el nombre de la rosa', { exp: 'nombre de la rosa' }), C('pedro páramo', { exp: 'pedro paramo' }), C('pedro paramo', { exp: 'pedro paramo' }),
  C('rayuela', { exp: 'rayuela' }), C('la casa de los espíritus', { exp: 'casa de los espiritus' }), C('la casa de los espiritus', { exp: 'casa de los espiritus' }),
  C('el amor en los tiempos del cólera', { exp: 'tiempos del colera' }), C('crónica de una muerte anunciada', { exp: 'cronica de una muerte' }),
  C('harry potter', { exp: 'harry potter' }), C('Harry Potter y la piedra filosofal', { exp: 'piedra filosofal' }), C('harry potter piedra filosofal', { exp: 'piedra filosofal' }),
  C('el señor de los anillos', { exp: 'senor de los anillos' }), C('el senor de los anillos', { exp: 'senor de los anillos' }), C('la comunidad del anillo', { exp: 'comunidad del anillo' }),
  C('el hobbit', { exp: 'hobbit' }), C('juego de tronos', { exp: 'juego de tronos' }), C('canción de hielo y fuego', { exp: 'hielo y fuego' }),
  C('los pilares de la tierra', { exp: 'pilares de la tierra' }), C('el niño con el pijama de rayas', { exp: 'pijama de rayas' }), C('el nino con el pijama de rayas', { exp: 'pijama de rayas' }),
  C('niño', { exp: 'nino' }), C('niña', { exp: 'nina' }), C('año', { exp: 'ano' }), C('España', { exp: 'espana' }), C('montaña', { exp: 'montana' }),
  C('garcía márquez', { autor: 'garcia marquez' }), C('garcia marquez', { autor: 'garcia marquez' }), C('gabriel garcía márquez', { autor: 'garcia marquez' }),
  C('pérez-reverte', { autor: 'perez reverte' }), C('perez reverte', { autor: 'perez reverte' }), C('arturo pérez-reverte', { autor: 'perez reverte' }),
  C('vargas llosa', { autor: 'vargas llosa' }), C('mario vargas llosa', { autor: 'vargas llosa' }), C('ruiz zafón', { autor: 'ruiz zafon' }), C('carlos ruiz zafon', { autor: 'ruiz zafon' }),
  C('isabel allende', { autor: 'allende' }), C('julio cortázar', { autor: 'cortazar' }), C('jorge luis borges', { autor: 'borges' }), C('almudena grandes', { autor: 'almudena grandes' }),
  C('stephen king', { autor: 'stephen king' }), C('j. r. r. tolkien', { autor: 'tolkien' }), C('tolkien', { autor: 'tolkien' }), C('j.k. rowling', { autor: 'rowling' }),
  C('agatha christie', { autor: 'christie' }), C('asesinato en el orient express', { exp: 'orient express' }), C('julio verne', { autor: 'verne' }), C('20000 leguas de viaje submarino', { exp: 'leguas' }),
  C('orgullo y prejuicio', { exp: 'orgullo y prejuicio' }), C('jane austen', { autor: 'austen' }), C('1984', { exp: '1984' }), C('george orwell 1984', { exp: '1984' }), C('rebelión en la granja', { exp: 'granja' }),
  C('fahrenheit 451', { exp: 'fahrenheit 451' }), C('dune', { exp: 'dune' }), C('fundación asimov', { autor: 'asimov' }), C('el problema de los tres cuerpos', { exp: 'tres cuerpos' }),
  C('9788413445564', { isbn: '9788413445564' }), C('978-84-134-4556-4', { isbn: '9788413445564' }), C('ISBN 9788413445564', { isbn: '9788413445564' }), C('ISBN: 978 84 13445564', { isbn: '9788413445564' }),
  C('niños ancestrales', { exp: 'ninos ancestrales' }), C('niños ancestrales ruben muñoz', { exp: 'ninos ancestrales' }),
  C('cien años de soledd', { exp: 'cien anos de soledad', errata: true }), C('el quijotte', { exp: 'quijote', errata: true }), C('arry potter', { exp: 'harry potter', errata: true }),
  C('harri poter', { exp: 'harry potter', errata: true }), C('sapiens', { exp: 'sapiens' }), C('a'), C('ñ'), C('1'), C('é'), C('  '), C(''), C('?'), C('*'), C('%'), C('\\'),
  C('"el quijote"', { exp: 'quijote' }), C("'el quijote'", { exp: 'quijote' }), C('“cien años de soledad”', { exp: 'cien anos de soledad' }), C('«el principito»', { exp: 'principito' }),
  C('<script>alert(1)</script>'), C('<b>quijote</b>', { exp: 'quijote' }), C('quijote &amp; sancho'), C('📚'), C('libros 📖 de terror 😱'), C('quijote 😀', { exp: 'quijote' }),
  C('x'.repeat(600)), C('el quijote '.repeat(60), { exp: 'quijote' }), C('novela histórica ambientada en la españa del siglo de oro con piratas espías y una conspiración en la corte de felipe segundo'),
  C('el   quijote', { exp: 'quijote' }), C(' quijote ', { exp: 'quijote' }), C('quijote,', { exp: 'quijote' }), C('Quijote, El', { exp: 'quijote' }), C('c++'), C('AT&T'), C('o\'brien'), C('d\'artagnan'),
];

const MAL = /<\/?(?!mark\b)[a-z][^>]*>|&(?:amp|lt|gt|quot|#\d+);|\bundefined\b|\bnull\b|\[object|\{\{|%[0-9A-F]{2}/i;
const res = { base: BASE, consultas: [], consola: [], http: [], fallos: [] };
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
const cat = await ctx.newPage();
for (const p of [page, cat]) {
  p.on('console', m => { if (['error', 'warning'].includes(m.type())) res.consola.push(`${m.type()}: ${m.text().slice(0, 200)} @${p.url().slice(0, 60)}`); });
  p.on('pageerror', e => res.consola.push(`pageerror: ${String(e).slice(0, 200)}`));
  p.on('response', r => { if (r.status() >= 400) res.http.push(`${r.status()} ${r.url().slice(0, 150)}`); });
}
try {
  await page.goto(BASE + '/', { waitUntil: 'domcontentloaded' });
  await cat.goto(BASE + '/recomendaciones/', { waitUntil: 'networkidle' });
  const total = await cat.locator('[data-catalogue-count]').first().textContent().catch(() => null);
  res.totalInicial = total;
  for (const [i, c] of consultas.entries()) {
    const r = { n: i + 1, q: c.q.length > 70 ? c.q.slice(0, 40) + `…(${c.q.length})` : c.q, existe: existe(c), pf: {}, cat: {}, avisos: [] };
    try {
      r.pf = await page.evaluate(async q => {
        const pf = await import('/pagefind/pagefind.js');
        const t0 = performance.now();
        const s = await pf.search(q);
        const d = await Promise.all(s.results.slice(0, 10).map(x => x.data()));
        return { total: s.results.length, ms: Math.round(performance.now() - t0), items: d.map(x => ({ url: x.url, pu: x.meta?.public_url, title: x.meta?.title, ex: x.excerpt, pex: x.plain_excerpt })) };
      }, c.q);
    } catch (e) { r.pf = { error: String(e).slice(0, 200) }; }
    // catálogo
    try {
      const input = cat.locator('input[name=q]').first();
      await input.fill(c.q);
      await cat.waitForTimeout(900);
      r.cat = await cat.evaluate(() => {
        const vis = e => e && !e.hidden && e.offsetParent !== null;
        const cards = [...document.querySelectorAll('[data-catalogue-book]')].filter(vis);
        const count = [...document.querySelectorAll('[data-catalogue-count]')].map(e => e.textContent.trim()).join(' | ');
        const empty = document.querySelector('[data-catalogue-empty]');
        return { count, cards: cards.length, titles: cards.slice(0, 12).map(x => (x.dataset.title || x.textContent).trim().slice(0, 90)), hrefs: cards.slice(0, 12).map(x => x.querySelector('a[href*="/recomendaciones/libros/"]')?.getAttribute('href')), emptyVisible: vis(empty), url: location.search + location.hash };
      });
    } catch (e) { r.cat = { error: String(e).slice(0, 200) }; }
    // comprobaciones
    const items = r.pf.items || [];
    const urls = items.map(x => x.pu || x.url);
    if (new Set(urls).size !== urls.length) r.avisos.push('pf: URLs duplicadas');
    const tt = items.map(x => norm(x.title));
    if (new Set(tt).size !== tt.length) r.avisos.push('pf: títulos duplicados');
    for (const x of items) {
      const txt = x.pex || x.ex || '';
      if (!x.title || MAL.test(x.title)) r.avisos.push(`pf: título raro «${x.title}»`);
      if (MAL.test(String(x.pex || '')) || /<(?!\/?mark\b)[a-z]/i.test(x.ex || '')) r.avisos.push(`pf: extracto con basura «${txt.slice(0, 80)}»`);
      if (/[a-záéíóúñ]\d|\d[A-ZÁÉÍÓÚ]|[a-z][A-Z]/.test(x.pex || '') && /Novedad\d/.test(x.pex || '')) r.avisos.push('pf: extracto con texto pegado (Novedad6)');
    }
    if (r.existe === true && !c.errata) {
      const want = c.isbn || norm(c.exp || '');
      const okPf = items.some(x => c.isbn ? (x.pu || x.url).includes(c.isbn) : (norm(x.title).includes(want) || (c.autor && norm(x.ex).includes(norm(c.autor)))));
      if (!okPf) r.avisos.push(`pf: existe en catálogo pero no sale en el top 10 (total ${r.pf.total})`);
      if (!c.autor) {
        const okCat = (r.cat.titles || []).some(t => norm(t).includes(want)) || (c.isbn && (r.cat.hrefs || []).some(h => h?.includes(c.isbn)));
        if (!okCat) r.avisos.push(`cat: existe pero no sale (${r.cat.count}; ${r.cat.cards} tarjetas)`);
      }
    }
    if (r.cat.cards === 0 && !r.cat.emptyVisible) r.avisos.push('cat: 0 tarjetas y sin estado «sin resultados»');
    if (r.cat.cards > 0 && r.cat.emptyVisible) r.avisos.push('cat: tarjetas Y estado vacío a la vez');
    // Sin regex (Sonar: backtracking): la cifra es la palabra justo antes de «libro».
    const palabras = (r.cat.count || '').split(/\s+/);
    const iLibro = palabras.findIndex(w => w.startsWith('libro'));
    const cifra = iLibro > 0 && /^\d[\d.]*$/.test(palabras[iLibro - 1]) ? palabras[iLibro - 1] : null;
    const m = cifra ? [cifra, cifra] : null;
    if (m && !r.cat.emptyVisible && Number(m[1].replace(/\./g, '')) === 0) r.avisos.push('cat: recuento 0 sin estado vacío');
    if (m && r.cat.cards > Number(m[1].replace(/\./g, ''))) r.avisos.push(`cat: más tarjetas (${r.cat.cards}) que el recuento (${m[1]})`);
    // enlaces: los 3 primeros de cada lado
    for (const u of [...new Set([...urls.slice(0, 3), ...(r.cat.hrefs || []).slice(0, 3)])].filter(Boolean)) {
      const st = await ctx.request.get(new URL(u, BASE).href, { maxRedirects: 5 }).then(x => x.status()).catch(() => 0);
      if (st >= 400 || st === 0) r.avisos.push(`enlace ${st}: ${u}`);
    }
    r.pf.items = items.slice(0, 3).map(x => ({ title: x.title, url: x.pu || x.url, ex: (x.pex || '').slice(0, 100) }));
    res.consultas.push(r);
    if (r.avisos.length) res.fallos.push({ n: r.n, q: r.q, avisos: r.avisos });
  }
  // foco y teclado en la lista del catálogo
  await cat.locator('input[name=q]').first().fill('quijote');
  await cat.waitForTimeout(900);
  await cat.screenshot({ path: OUT.replace(/\.json$/, '-quijote.png') });
} finally {
  await browser.close();
}
fs.writeFileSync(OUT, JSON.stringify(res, null, 1));
console.log(`consultas=${res.consultas.length} con_aviso=${res.fallos.length} consola=${res.consola.length} http4xx=${res.http.length}`);
for (const f of res.fallos) console.log(`#${f.n} «${f.q}» -> ${f.avisos.join(' ; ').slice(0, 260)}`);
console.log([...new Set(res.consola)].slice(0, 10).join('\n'));
console.log([...new Set(res.http)].slice(0, 10).join('\n'));
