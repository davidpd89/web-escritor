// Ruta de salida de los informes de QA (16/12/2026). Gemelo de qa/salida_qa.py.
// Los recorridos aceptaban `--json RUTA` o `--salida DIR` y escribían donde dijera el argumento: SonarCloud lo marca
// como path traversal (#2325-#2329, cuatro PR seguidas). Todos los informes van a qa-artifacts/ (ignorado por git);
// del argumento solo cuenta el último componente.
import { mkdirSync } from 'node:fs';
import path from 'node:path';

export const QA_ARTIFACTS = path.resolve(import.meta.dirname, '..', '..', 'qa-artifacts');

function nombreSeguro(nombre) {
  const base = path.basename(String(nombre ?? ''));
  if (!base || base === '.' || base === '..') throw new Error(`nombre de informe no válido: ${nombre}`);
  return base;
}

/** Fichero de informe dentro de qa-artifacts/ (la carpeta queda creada). */
export function rutaInforme(nombre, base = QA_ARTIFACTS) {
  mkdirSync(base, { recursive: true });
  return path.join(base, nombreSeguro(nombre));
}

/** Carpeta de informe (capturas + resultados) dentro de qa-artifacts/, ya creada. */
export function directorioInforme(nombre, base = QA_ARTIFACTS) {
  const dir = path.join(base, nombreSeguro(nombre));
  mkdirSync(dir, { recursive: true });
  return dir;
}
