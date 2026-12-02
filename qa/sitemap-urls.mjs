// Lector unico del sitemap para los scripts de QA (pareja de scripts/sitemap_urls.py).
//
// sitemap.xml es un indice (<sitemapindex>) de hijos sitemap-<grupo>.xml: el protocolo limita cada fichero a
// 50.000 URLs y 50 MB y el catalogo crece cada noche. Quien buscara <loc> en sitemap.xml veria solo los hijos.
// Acepta tambien un <urlset> plano (fixtures y copias antiguas).
import fs from 'node:fs';
import path from 'node:path';

export const CHILD_NAME = /^sitemap-[a-z0-9]+(?:-[a-z0-9]+)*\.xml$/;

// &amp; al final: decodificarlo primero convertiría «&amp;lt;» en «<» (doble decodificación).
const decode = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');

export function isSitemapFile(rel) {
  return rel === 'sitemap.xml' || CHILD_NAME.test(rel);
}

function entries(text) {
  const root = /<\s*(?:[a-z0-9]+:)?(urlset|sitemapindex)\b/i.exec(text);
  if (!root) throw new Error('sitemap sin <urlset> ni <sitemapindex>');
  const kind = root[1].toLowerCase();
  const item = kind === 'sitemapindex' ? 'sitemap' : 'url';
  const out = [];
  const block = new RegExp(`<\\s*(?:[a-z0-9]+:)?${item}\\b[^>]*>([\\s\\S]*?)<\\/\\s*(?:[a-z0-9]+:)?${item}\\s*>`, 'gi');
  for (const m of text.matchAll(block)) {
    const loc = /<\s*(?:[a-z0-9]+:)?loc\b[^>]*>([\s\S]*?)<\//i.exec(m[1]);
    if (loc) out.push(decode(loc[1].trim()));
  }
  return { kind, locs: out };
}

// URLs de un sitemap; si es indice, loadChild(loc) devuelve el texto de cada hijo (sincrono o promesa).
export async function parseSitemap(text, loadChild) {
  const { kind, locs } = entries(text);
  if (kind === 'urlset') return locs;
  if (!loadChild) throw new Error('sitemap indice sin cargador de hijos');
  const all = [];
  for (const loc of locs) {
    const child = entries(await loadChild(loc));
    if (child.kind !== 'urlset') throw new Error(`${loc}: un hijo del indice debe ser <urlset>`);
    all.push(...child.locs);
  }
  return all;
}

// Nombre de fichero (en la raiz del sitio) de un hijo del indice. Solo sitemap-<grupo>.xml: nada de rutas arbitrarias.
export function childName(loc) {
  const name = new URL(loc, 'https://davidportodiaz.com').pathname.replace(/^\//, '');
  if (!CHILD_NAME.test(name)) throw new Error(`hijo de sitemap no valido: ${loc}`);
  return name;
}

export function localChildPath(root, loc) {
  return path.join(root, childName(loc));
}

// Hijos que nombra el indice local de `root` ([] si sitemap.xml es un urlset plano).
export function sitemapChildren(root, name = 'sitemap.xml') {
  const { kind, locs } = entries(fs.readFileSync(path.join(root, name), 'utf8'));
  return kind === 'sitemapindex' ? locs.map(childName) : [];
}

// Version sincrona para el sitemap local de `root`.
export function readSitemapLocs(root, name = 'sitemap.xml') {
  const { kind, locs } = entries(fs.readFileSync(path.join(root, name), 'utf8'));
  if (kind === 'urlset') return locs;
  return locs.flatMap((loc) => {
    const child = entries(fs.readFileSync(localChildPath(root, loc), 'utf8'));
    if (child.kind !== 'urlset') throw new Error(`${loc}: un hijo del indice debe ser <urlset>`);
    return child.locs;
  });
}

// URLs de un sitemap remoto: get(url) devuelve el texto (o {body}).
export async function fetchSitemapLocs(url, get) {
  const text = async (u) => { const r = await get(u); return typeof r === 'string' ? r : r.body; };
  return parseSitemap(await text(url), (loc) => text(loc));
}
