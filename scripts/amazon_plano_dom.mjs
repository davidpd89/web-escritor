// Ejecuta scripts/amazon_edge_extraer.js (el extractor del lector con navegador) sobre el HTML de una ficha pedida sin
// navegador, con un DOM mínimo hecho con cheerio: lo justo que usa el extractor. Un solo sitio para los selectores.
// Proceso persistente: por cada línea de entrada {"url", "fichero"} escribe una línea con el JSON extraído o {"error"}.
// Lo arranca scripts/amazon_plano.py, que pasa la carpeta desde la que buscar cheerio: el lector vive en un worktree
// hermano (C:/GIT/wt-amazon-edge-lector) sin node_modules.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createInterface } from 'node:readline';

const cheerio = createRequire(process.argv[2] || import.meta.url)('cheerio');
const extractor = readFileSync(new URL('./amazon_edge_extraer.js', import.meta.url), 'utf8');

function extraer(html, url) {
  const $ = cheerio.load(html);
  // innerText no enseña código ni lo oculto; text() sí. Sin esto «Opiniones de los clientes» traía el script de al lado.
  $('script:not([type="application/json"]), style, noscript, .aok-hidden, .a-popover-preload').remove();
  $('[style]').filter((_, e) => /display\s*:\s*none/i.test($(e).attr('style'))).remove();
  const wrap = el => (el ? new El(el) : null);
  class El {
    constructor(el) { this.$ = $(el); }
    querySelector(s) { return wrap(this.$.find(s).get(0)); }
    querySelectorAll(s) { return this.$.find(s).toArray().map(wrap); }
    getAttribute(n) { return this.$.attr(n) ?? null; }
    get innerText() { return this.$.text(); }
    get textContent() { return this.$.text(); }
    get className() { return this.$.attr('class') || ''; }
    get src() { return this.$.attr('src') || ''; }
    closest(s) { return wrap(this.$.closest(s).get(0)); }
    get nextElementSibling() { return wrap(this.$.next().get(0)); }
  }
  const document = {
    title: $('title').first().text(),
    querySelector: s => wrap($(s).get(0)),
    querySelectorAll: s => $(s).toArray().map(wrap),
  };
  return new Function('document', 'location', `return (\n${extractor}\n);`)(document, { href: url });
}

for await (const linea of createInterface({ input: process.stdin })) {
  let salida;
  try {
    const { url, fichero } = JSON.parse(linea);
    salida = extraer(readFileSync(fichero, 'utf8'), url);
    if (typeof salida !== 'string') salida = JSON.stringify(salida);
  } catch (error) {
    salida = JSON.stringify({ error: String(error).slice(0, 300) });
  }
  process.stdout.write(salida.replace(/[\r\n]+/g, ' ') + '\n');
}
