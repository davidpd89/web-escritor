// Recorrido como lector de 60 fichas variadas: errores de consola, respuestas 4xx/5xx y JSON-LD renderizado.
// Uso: node qa/jsonld-fichas-consola.mjs publicada|local [informe.json]
// La base solo puede ser una de BASES; el informe va siempre a qa-artifacts/<nombre>.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const FICHAS = 60;
const LETRAS = 'abcdefghijklmnopqrstuvwxyz'.split('');

const base = BASES[process.argv[2]];
if (!base) {
  console.error('uso: jsonld-fichas-consola.mjs publicada|local [informe.json]');
  process.exit(2);
}
const nombre = path.basename(process.argv[3] || 'jsonld-fichas-consola.json');
if (['', '.', '..'].includes(nombre)) {
  console.error('nombre de informe no válido');
  process.exit(2);
}
const salida = path.join('qa-artifacts', nombre);
fs.mkdirSync('qa-artifacts', { recursive: true });

// Selección repartida por letras: determinista, sin azar.
async function fichasRepartidas() {
  const urls = [];
  for (const letra of LETRAS) {
    const r = await fetch(`${base}/sitemap-libros-${letra}.xml`);
    if (!r.ok) continue;
    const locs = [...(await r.text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    const paso = Math.max(1, Math.floor(locs.length / 3));
    for (let i = 0; i < locs.length && i < paso * 3; i += paso) urls.push(locs[i]);
  }
  const salto = Math.max(1, Math.floor(urls.length / FICHAS));
  return urls.filter((_, i) => i % salto === 0).slice(0, FICHAS);
}

const fallos = [];
const fichas = await fichasRepartidas();
const navegador = await chromium.launch();
try {
  const ctx = await navegador.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  for (const url of fichas) {
    const pagina = await ctx.newPage();
    const aviso = (fallo) => fallos.push({ url, fallo });
    pagina.on('console', (m) => m.type() === 'error' && aviso(`consola: ${m.text().slice(0, 160)}`));
    pagina.on('pageerror', (e) => aviso(`excepción: ${String(e.message).slice(0, 160)}`));
    pagina.on('response', (r) => r.status() >= 400 && aviso(`${r.status()} ${r.url().slice(0, 140)}`));
    await pagina.goto(url, { waitUntil: 'networkidle' });
    const bloques = await pagina.$$eval('script[type="application/ld+json"]', (s) => s.map((x) => x.textContent));
    let libro = null;
    for (const crudo of bloques) {
      try {
        const d = JSON.parse(crudo);
        const nodos = Array.isArray(d['@graph']) ? d['@graph'] : [d];
        libro = libro || nodos.find((n) => n['@type'] === 'Book');
      } catch (e) {
        aviso(`JSON-LD no válido: ${e.message}`);
      }
    }
    if (!libro) aviso('sin Book en el JSON-LD');
    else {
      if (!libro.name || !libro.isbn) aviso('Book sin name o isbn');
      if (!libro.author) aviso('Book sin author');
      if (new URL(libro.url).pathname !== new URL(url).pathname) aviso(`Book.url ${libro.url}`);
    }
    await pagina.close();
  }
} finally {
  await navegador.close();
}
fs.writeFileSync(salida, JSON.stringify({ base, fichas: fichas.length, fallos }, null, 1));
console.log(`fichas=${fichas.length} fallos=${fallos.length} -> ${salida}`);
process.exit(fallos.length ? 1 : 0);
