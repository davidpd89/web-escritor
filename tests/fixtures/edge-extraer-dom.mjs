// Ejecuta scripts/amazon_edge_extraer.js sobre un HTML sintético con un DOM mínimo hecho con cheerio (lo justo que usa
// el extractor: querySelector(All), getAttribute, innerText, className, closest, nextElementSibling). Imprime el JSON.
// Uso: node tests/fixtures/edge-extraer-dom.mjs <extractor.js> <ficha.html>
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const cheerio = require('cheerio');
const [, , extractor, htmlPath] = process.argv;
const $ = cheerio.load(readFileSync(htmlPath, 'utf8'));

class El {
  constructor(el) { this.$ = $(el); }
  querySelector(s) { return wrap(this.$.find(s).get(0)); }
  querySelectorAll(s) { return this.$.find(s).toArray().map(wrap); }
  getAttribute(n) { const v = this.$.attr(n); return v === undefined ? null : v; }
  get innerText() { return this.$.text(); }
  get textContent() { return this.$.text(); }
  get className() { return this.$.attr('class') || ''; }
  closest(s) { return wrap(this.$.closest(s).get(0)); }
  get nextElementSibling() { return wrap(this.$.next().get(0)); }
}
const wrap = el => (el ? new El(el) : null);
const document = {
  title: $('title').text(),
  querySelector: s => wrap($(s).get(0)),
  querySelectorAll: s => $(s).toArray().map(wrap),
};
const src = readFileSync(extractor, 'utf8');
process.stdout.write(new Function('document', 'location', `return (\n${src}\n);`)(document, { href: 'https://www.amazon.es/dp/8400000001' }));
