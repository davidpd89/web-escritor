// Ruta de salida de los scripts de QA (16/12/2026). Gemelo JS de qa/salida_qa.py.
// Los recorridos escribían donde dijera el argumento y SonarCloud lo marcó como path traversal en 4 PR
// (#2326, #2327...). Cada script repetía a mano `path.basename` + la lista ['', '.', '..']; ahora todos pasan por
// aquí: los informes van a qa-artifacts/ (ignorado por git) y una ruta completa solo vale si queda dentro de la
// carpeta permitida (por defecto, el repo).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const DIR_QA = path.join(RAIZ, 'qa-artifacts');

function dentro(base, ruta) {
  const rel = path.relative(base, ruta);
  return !path.isAbsolute(rel) && rel.split(path.sep)[0] !== '..';
}

/**
 * Resuelve `arg` (relativa a `base`) y exige que quede dentro de `base` o de alguna carpeta de `permitidas`.
 * Lanza Error si se sale (`../`, absoluta fuera, otra unidad). Devuelve la ruta absoluta.
 */
export function rutaSalidaSegura(arg, base = RAIZ, permitidas = []) {
  if (typeof arg !== 'string' || !arg.trim()) throw new Error(`ruta de salida no válida: ${JSON.stringify(arg)}`);
  const raiz = path.resolve(base);
  const ruta = path.resolve(raiz, arg);
  const bases = [raiz, ...permitidas.map((d) => path.resolve(d))];
  if (!bases.some((b) => dentro(b, ruta))) {
    throw new Error(`ruta de salida fuera de ${bases.join(' | ')}: ${arg}`);
  }
  return ruta;
}

/** Último componente de `nombre` (o `porDefecto`); lanza Error si queda vacío, `.` o `..`. */
export function nombreInforme(nombre, porDefecto = '') {
  const base = path.basename(String(nombre || porDefecto));
  if (!base || base === '.' || base === '..') throw new Error(`nombre de informe no válido: ${JSON.stringify(nombre)}`);
  return base;
}

/** Fichero de informe dentro de qa-artifacts/ (la carpeta queda creada). Del argumento solo cuenta el nombre. */
export function rutaInforme(nombre, porDefecto = '') {
  fs.mkdirSync(DIR_QA, { recursive: true });
  return path.join(DIR_QA, nombreInforme(nombre, porDefecto));
}

/** Carpeta de informe (capturas + resultados) dentro de qa-artifacts/, ya creada. */
export function directorioInforme(nombre, porDefecto = '') {
  const dir = path.join(DIR_QA, nombreInforme(nombre, porDefecto));
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}
