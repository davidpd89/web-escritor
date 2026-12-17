// Ruta pública → fichero, como la sirve Cloudflare Workers (`html_handling: auto-trailing-slash`, #1825).
// Gemelo de scripts/rutas_publicas.py:fichero_de_ruta. Todo servidor local de QA resuelve con esto, para que
// `/autor` (canónica sin `.html`) dé `autor.html` igual que en producción en vez de un 404 que solo existe en CI.
import fs from 'node:fs';
import path from 'node:path';

/**
 * Fichero que sirve `pathname` bajo `root`, o null si se sale de `root`.
 * `/` → index.html; `/a/` → a/index.html; `/autor` → autor.html si no existe `autor` tal cual.
 */
export function publicFile(root, pathname) {
  const base = path.resolve(root);
  let clean = String(pathname || '/').split('?')[0].split('#')[0];
  try { clean = decodeURIComponent(clean); } catch { /* se queda tal cual: el fichero no existirá */ }
  const rel = clean.replace(/^\/+/, '');
  let file;
  if (!rel) file = path.join(base, 'index.html');
  else if (clean.endsWith('/')) file = path.join(base, rel, 'index.html');
  else {
    file = path.join(base, rel);
    const last = rel.split('/').pop();
    if (!last.includes('.') && !fs.existsSync(file) && fs.existsSync(file + '.html')) file += '.html';
  }
  const resolved = path.resolve(file);
  return resolved === base || resolved.startsWith(base + path.sep) ? resolved : null;
}
