// La web publicada servida en local, con algunos ficheros cambiados por los de un directorio (26/12/2026).
// Para medir un cambio de datos del catálogo (p. ej. el índice partido) contra el HTML real antes de desplegarlo, con la
// red limitada de CDP (qa/medir-pestanas-movil.mjs --url http://127.0.0.1:PUERTO/recomendaciones/): lo de fuera se pide
// una vez a la web y se guarda en memoria; todo sale de aquí con gzip, así que «antes» y «después» pagan lo mismo.
// Uso: node qa/proxy-publicada.mjs [--puerto 8791] [--origen https://davidportodiaz.com] [--dir DIR]
//   DIR/recomendaciones/indice-catalogo-vista.json sustituye a /recomendaciones/indice-catalogo-vista.json, etc.
//   Con --partir DIR, antes de servir escribe en DIR la vista y el resto sacados del indice-catalogo.json publicado.
import { createServer } from 'node:http';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { RAIZ, rutaSalidaSegura } from './lib/salida-qa.mjs';

const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const PUERTO = Number(arg('puerto', '8791'));
const ORIGEN = arg('origen', 'https://davidportodiaz.com');
const PEDIDO = arg('dir', '') || arg('partir', '');
const DIR = PEDIDO && rutaSalidaSegura(PEDIDO, RAIZ, [tmpdir()]); // dentro del repo o de la carpeta temporal
const TIPOS = { '.json': 'application/json', '.js': 'application/javascript; charset=utf-8', '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8' };
const comprimible = tipo => /^(text\/|application\/(json|javascript|xml|manifest)|image\/svg)/.test(tipo || '');
const cache = new Map();

async function upstream(path) {
  if (!cache.has(path)) cache.set(path, (async () => {
    const r = await fetch(ORIGEN + path, { redirect: 'manual', headers: { 'user-agent': 'medida-local' } });
    const body = Buffer.from(await r.arrayBuffer()), tipo = r.headers.get('content-type') || 'application/octet-stream';
    return { status: r.status, tipo, location: r.headers.get('location'), body, gz: comprimible(tipo) && body.length > 512 ? gzipSync(body) : null };
  })().catch(error => { cache.delete(path); throw error; }));
  return cache.get(path);
}

// Vista y resto del índice publicado, como los escribe scripts/build-reading-catalogue.py (catalogue_index_files).
if (process.argv.includes('--partir')) {
  const { body } = await upstream('/recomendaciones/indice-catalogo.json');
  const d = JSON.parse(body.toString('utf8'));
  const VISTA = ['book-id', 'isbn', 'formats', 'published', 'no-cover', 'published-month', 'year'];
  const resto = d.cols.filter(c => !VISTA.includes(c));
  const pack = (cols, extra = {}) => JSON.stringify({ schema_version: 2, version: d.version, total: d.total, page_size: d.page_size, cols,
    dict: Object.fromEntries(cols.filter(c => d.dict[c]).map(c => [c, d.dict[c]])), columns: Object.fromEntries(cols.map(c => [c, d.columns[c]])), ...extra }) + '\n';
  mkdirSync(join(DIR, 'recomendaciones'), { recursive: true });
  writeFileSync(join(DIR, 'recomendaciones/indice-catalogo-vista.json'), pack(VISTA, { rest: resto }));
  writeFileSync(join(DIR, 'recomendaciones/indice-catalogo-resto.json'), pack(resto));
  console.log(`vista y resto de ${d.total} libros (versión ${d.version}) en ${DIR}`);
}

createServer(async (req, res) => {
  try {
    const path = req.url, local = DIR ? join(DIR, decodeURIComponent(path.split('?')[0])) : '';
    let r;
    if (local && /\.[a-z]+$/.test(local) && existsSync(local)) {
      const body = readFileSync(local), tipo = TIPOS[local.slice(local.lastIndexOf('.'))] || 'application/octet-stream';
      r = { status: 200, tipo, body, gz: comprimible(tipo) ? gzipSync(body) : null };
    } else r = await upstream(path);
    const gz = r.gz && /\bgzip\b/.test(req.headers['accept-encoding'] || '');
    const headers = { 'content-type': r.tipo, 'cache-control': 'no-store', ...(r.location ? { location: r.location.replace(ORIGEN, '') } : {}), ...(gz ? { 'content-encoding': 'gzip' } : {}) };
    res.writeHead(r.status, headers); res.end(gz ? r.gz : r.body);
  } catch (error) { res.writeHead(502); res.end(String(error)); }
}).listen(PUERTO, '127.0.0.1', () => console.log(`http://127.0.0.1:${PUERTO}/ → ${ORIGEN}${DIR ? ' (con ' + DIR + ')' : ''}`));
