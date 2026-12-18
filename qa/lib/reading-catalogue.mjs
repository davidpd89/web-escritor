// Catálogo de lecturas para los QA de navegador: el mismo contrato que scripts/reading_catalogue_store.py.
// Si existe data/reading-catalogue.json (forma antigua o fixture) se lee; si no, la carpeta troceada.
import fs from 'node:fs';
import path from 'node:path';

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

// Tarjetas por página del catálogo estático: se lee del generador para que los QA no se queden con un número viejo
// (pasó al bajar de 96 a 48 el 18/12).
export function cataloguePageSize(root = process.cwd()) {
  const src = fs.readFileSync(path.join(root, 'scripts/build-reading-catalogue.py'), 'utf8');
  const m = src.match(/^CATALOGUE_PAGE_SIZE\s*=\s*(\d+)/m);
  if (!m) throw new Error('CATALOGUE_PAGE_SIZE no encontrado en scripts/build-reading-catalogue.py');
  return Number(m[1]);
}
