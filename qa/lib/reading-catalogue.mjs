// Catálogo de lecturas para los QA de navegador: el mismo contrato que scripts/reading_catalogue_store.py.
// Si existe data/reading-catalogue.json (forma antigua o fixture) se lee; si no, la carpeta troceada.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export function readCatalogue(root = process.cwd()) {
  const legacy = path.join(root, 'data/reading-catalogue.json');
  const dir = path.join(root, 'data/reading-catalogue');
  // Mismo contrato que el store de Python: si están las dos formas gana el fichero único (lo escribió código viejo).
  if (fs.existsSync(legacy)) return JSON.parse(fs.readFileSync(legacy, 'utf8'));
  const read = rel => JSON.parse(fs.readFileSync(path.join(dir, rel), 'utf8'));
  const meta = read('meta.json');
  const info = meta.troceado;
  if (!info || info.formato !== 'troceado-v1') throw new Error('meta.json del catálogo sin formato troceado conocido');
  delete meta.troceado;
  const books = new Map();
  const booksDir = path.join(dir, 'libros');
  for (const name of fs.existsSync(booksDir) ? fs.readdirSync(booksDir).filter(n => n.endsWith('.json')).sort() : []) {
    for (const book of read(`libros/${name}`)) {
      if (books.has(book.id)) throw new Error(`Libro duplicado en el catálogo troceado: ${book.id}`);
      books.set(book.id, book);
    }
  }
  const missing = info.orden.filter(id => !books.has(id));
  if (missing.length || books.size !== info.orden.length) throw new Error(`Catálogo troceado incoherente (faltan ${missing.slice(0, 5).join(', ')})`);
  const data = {};
  for (const key of info.claves) {
    if (key === 'libros') data.libros = info.orden.map(id => books.get(id));
    else if (key === 'libro_categorias') data.libro_categorias = read('libro-categorias.json');
    else data[key] = meta[key];
  }
  return data;
}

// Autopublicados con página por decisión de David: la lista vive en scripts/portada_provisional.py y aquí solo se lee.
let conPagina;
function autopublicadosConPagina() {
  if (conPagina) return conPagina;
  const src = fs.readFileSync(fileURLToPath(new URL('../../scripts/portada_provisional.py', import.meta.url)), 'utf8');
  const lista = src.match(/^AUTOPUBLICADOS_CON_PAGINA = frozenset\(\{([\s\S]*?)^\}\)/m);
  if (!lista) throw new Error('AUTOPUBLICADOS_CON_PAGINA no encontrado en scripts/portada_provisional.py');
  conPagina = new Set([...lista[1].matchAll(/'(\d{13})'/g)].map(m => m[1]));
  return conPagina;
}

// ¿Tiene el libro página en la web? Misma regla que scripts/portada_provisional.py (en_la_web / es_provisional):
// publicado y con portada real. Contar «estado === 'publicado'» esperaba las 2.124 fichas de portada provisional
// que ya no se generan (#2703, 23/12). tests/test_portada_provisional_paridad_js.py vigila que no se separen.
export const COVER_HOSTS = ['www.todostuslibros.com'];
export const GENERATED_BASIS = 'Portada tipográfica propia';
export function esProvisional(book) {
  if (book.portada_sustituida) return false;
  let host = '';
  try { host = new URL(book.portada_fuente_url || '').hostname; } catch { host = ''; }
  return COVER_HOSTS.includes(host) || String(book.autorizacion_o_base_uso || '').startsWith(GENERATED_BASIS);
}
// Título de trabajo de la editorial («Untitledja4687»): no sale hasta tener el bueno (portada_provisional.con_titulo_provisional).
const TITULO_PROVISIONAL = /^untitled ?[a-z]{0,6}\d{3,}$/i;
// Libros de personas entrevistadas (data/entrevistas, aprobada y sin ser la de ejemplo): los únicos autopublicados con página.
let entrevistados;
function isbnEntrevistados() {
  if (entrevistados) return entrevistados;
  const dir = fileURLToPath(new URL('../../data/entrevistas', import.meta.url));
  entrevistados = new Set();
  for (const name of fs.existsSync(dir) ? fs.readdirSync(dir).filter(n => n.endsWith('.json')) : []) {
    const item = JSON.parse(fs.readFileSync(path.join(dir, name), 'utf8'));
    if (item.aprobada === true && !item.ejemplo) for (const isbn of item.isbn || []) entrevistados.add(isbn);
  }
  return entrevistados;
}
export function enLaWeb(book) {
  // Ni autopublicados (KDP, Lulu, autor-editor; David, 23/12): `autopublicado: true` lo deriva la carga.
  // Salvo los de alguien entrevistado (David, 30/12), por ISBN.
  return book.estado === 'publicado' && !esProvisional(book)
    && (book.autopublicado !== true || autopublicadosConPagina().has(book.isbn13) || isbnEntrevistados().has(book.isbn13))
    && !TITULO_PROVISIONAL.test(String(book.titulo || '').trim());
}

// Tarjetas por página del catálogo estático: se lee del generador para que los QA no se queden con un número viejo
// (pasó al bajar de 96 a 48 el 18/12).
export function cataloguePageSize(root = process.cwd()) {
  const src = fs.readFileSync(path.join(root, 'scripts/build-reading-catalogue.py'), 'utf8');
  const m = src.match(/^CATALOGUE_PAGE_SIZE\s*=\s*(\d+)/m);
  if (!m) throw new Error('CATALOGUE_PAGE_SIZE no encontrado en scripts/build-reading-catalogue.py');
  return Number(m[1]);
}
