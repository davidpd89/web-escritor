// Vista esperada de un fichero fuente tal como lo publica el despliegue cuando hay portadas en el almacén externo
// (espejo en JS de scripts/reading_cover_store.py: rewrite_text + allow_img_host). Las auditorías de paridad con
// producción comparan contra esta vista, no contra el fuente crudo: con el manifiesto lleno, producción lleva la URL
// del almacén en las portadas y su host en la CSP.
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const SITE = 'https://davidportodiaz.com';
const PREFIX = '/assets/reading-covers/';
const NAME = /^[a-z0-9][a-z0-9-]*\.(?:webp|jpg|jpeg|png)$/;

export function loadCoverStore(path = 'data/reading-covers-store.json', localDir = 'assets/reading-covers') {
  if (!fs.existsSync(path)) return { base: '', stored: new Set(), extra: [], where: {} };
  const data = JSON.parse(fs.readFileSync(path, 'utf8'));
  const trim = url => String(url || '').replace(/\/+$/, '');
  const sha = data.sha256 || {};
  // Igual que reading_cover_store.stale_local: una portada con otros bytes en el repo se publica desde el repo.
  const stale = name => {
    const local = `${localDir}/${name}`;
    return fs.existsSync(local) && crypto.createHash('sha256').update(fs.readFileSync(local)).digest('hex') !== sha[name];
  };
  // Varios almacenes: `almacenes` lista los siguientes al primero y `almacen` da el número (1 = almacenes[0]).
  return { base: trim(data.base_url), stored: new Set((data.archivos || []).filter(n => !stale(n))), extra: (data.almacenes || []).map(trim), where: data.almacen || {} };
}

function urlOf(store, name) {
  const k = (store.where || {})[name];
  return k ? store.extra[k - 1] : store.base;
}

// Sustituye cada referencia a una portada del almacén (ruta del sitio o URL completa) sin construir una regex dinámica.
function rewriteRefs(text, store) {
  let out = '';
  let from = 0;
  for (let at = text.indexOf(PREFIX); at !== -1; at = text.indexOf(PREFIX, from)) {
    let end = at + PREFIX.length;
    while (end < text.length && /[a-z0-9.-]/.test(text[end])) end += 1;
    const name = text.slice(at + PREFIX.length, end);
    const start = text.startsWith(SITE, at - SITE.length) && at >= SITE.length ? at - SITE.length : at;
    if (NAME.test(name) && store.stored.has(name)) {
      out += text.slice(from, start) + `${urlOf(store, name)}/${name}`;
    } else {
      out += text.slice(from, end);
    }
    from = end;
  }
  return out + text.slice(from);
}

// Espejo de scripts/precarga_letras.py: el despliegue precarga las letras en toda página que enlaza v1-fonts.css.
// tests/test_precarga_letras_paridad_js.py compara las dos implementaciones.
const FONTS = ['is-normal-400-latin', 'mr-normal-400-700-latin'];
export function withFontPreload(html) {
  const head = html.split('</head>', 1)[0].replace(/<!--[\s\S]*?-->|<(script|style|noscript)\b[\s\S]*?<\/\1>/gi, m => ' '.repeat(m.length));
  const at = head.search(/<link\b[^>]*\bhref="[^"]*\/v1-fonts\.css/i);
  if (at === -1) return html;
  const present = (head.match(/<link\b(?=[^>]*\brel="?preload)(?=[^>]*\bas="?font)[^>]*>/gi) || []).join(' ');
  const missing = FONTS.filter(font => !present.includes(`/${font}.woff2`))
    .map(font => `<link rel="preload" href="/assets/fonts/${font}.woff2" as="font" type="font/woff2" crossorigin>`).join('');
  return html.slice(0, at) + missing + html.slice(at);
}

export function expectedPublished(text, { html = false, store = loadCoverStore() } = {}) {
  const covers = expectedCovers(text, html, store);
  return html ? withFontPreload(covers) : covers;
}

function expectedCovers(text, html, store) {
  if (!store.stored.size) return text;
  let out = rewriteRefs(text, store);
  if (html) {
    const hosts = [...new Set([store.base, ...(store.extra || [])].map(url => { const u = new URL(url); return `${u.protocol}//${u.host}`; }))];
    out = out.replace(/(img-src[^;"]*?)(?=;|"|$)/g, directive => directive + hosts.filter(h => !directive.includes(h)).map(h => ` ${h}`).join(''));
  }
  // apply_to_dist reads text with Python universal newlines and writes only changed files.
  return out === text ? out : out.replace(/\r\n?/g, '\n');
}

// Mismos sufijos que reescribe el despliegue (scripts/reading_cover_store.py TEXT_SUFFIXES).
const TEXT_SUFFIXES = new Set(['.html', '.json', '.js', '.mjs', '.xml', '.txt', '.css', '.webmanifest', '.rss']);
let cachedStore = null;

// ADR 0006: the deploy hashes the bytes AFTER cover rewriting, recursively for JS/CSS dependencies.
// Mirror huella_assets.py; published-fingerprint-test compares both implementations.
const FINGERPRINT_TEXT = new Set(['.html', '.htm', '.css', '.js', '.mjs', '.webmanifest']);
const REF_SOURCE = String.raw`(?<![\p{L}\p{N}_./~:%-])([A-Za-z0-9_./~-]*[A-Za-z0-9_-]\.(?:css|js|mjs))\?v=([A-Za-z0-9_.-]+)(?![\p{L}\p{N}_.%$+{-])`;

function fingerprintView(file, text, root, store) {
  const hashes = new Map();
  const active = new Set();
  const rewrite = (source, content) => content.replace(new RegExp(REF_SOURCE, 'gu'), (whole, ref) => {
    if (ref.startsWith('//')) return whole;
    const target = ref.startsWith('/') ? path.resolve(root, '.' + ref) : path.resolve(path.dirname(source), ref);
    const relative = path.relative(root, target);
    if (relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative) || !fs.existsSync(target) || !fs.statSync(target).isFile()) return whole;
    return `${ref}?v=${calculate(target)}`;
  });
  const calculate = target => {
    if (hashes.has(target)) return hashes.get(target);
    if (active.has(target)) throw new Error(`ciclo de referencias entre assets: ${path.relative(root, target)}`);
    active.add(target);
    const raw = fs.readFileSync(target);
    let bytes = raw;
    try {
      const decoded = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(raw);
      bytes = Buffer.from(rewrite(target, expectedPublished(decoded, { store })), 'utf8');
    } catch (error) {
      if (!(error instanceof TypeError && error.code === 'ERR_ENCODING_INVALID_ENCODED_DATA')) throw error;
    }
    active.delete(target);
    const hash = crypto.createHash('sha256').update(bytes).digest('hex').slice(0, 10);
    hashes.set(target, hash);
    return hash;
  };
  return rewrite(path.resolve(file), text);
}

// Lee un fichero del repo tal como lo publica el despliegue. Toda auditoría de producción lee con esto:
// leer el fuente crudo hace que las portadas que ya están en el almacén parezcan rotas o distintas en producción.
// encoding null devuelve un Buffer (comparaciones byte a byte); los binarios no se tocan.
export function readPublished(file, { encoding = 'utf8', store, root = process.cwd() } = {}) {
  const raw = fs.readFileSync(file);
  const suffix = path.extname(file).toLowerCase();
  if (!TEXT_SUFFIXES.has(suffix)) return encoding ? raw.toString(encoding) : raw;
  const currentStore = store || (cachedStore ||= loadCoverStore());
  let view = expectedPublished(raw.toString('utf8'), { html: suffix === '.html', store: currentStore });
  if (FINGERPRINT_TEXT.has(suffix) && process.env.HUELLA_ASSETS !== '0') {
    view = fingerprintView(file, view, path.resolve(root), currentStore);
  }
  return encoding ? view : Buffer.from(view, 'utf8');
}
