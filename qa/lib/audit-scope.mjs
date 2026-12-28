// Ámbito de las auditorías de producción que recorren páginas públicas (ADR 0004, 08/12/2026).
//
// Tras cada despliegue (AUDIT_SCOPE=muestra) basta validar la versión viva: todas las páginas que no son fichas
// de recomendaciones (plantillas distintas, unas pocas centenas) y una muestra de fichas que rota con el SHA, de
// modo que despliegues seguidos cubren fichas distintas. El recorrido del sitio entero (AUDIT_SCOPE=completo, por
// defecto) se queda en el cron nocturno y en el lanzamiento manual. Motivo: con 24.000 fichas, integrity y
// semantic parity tardaban 20-35 min cada una y el job no terminó ni una vez en 150 runs (corte a los 45 min).
//
// 28/12: con 67.171 páginas el recorrido nocturno tampoco cabía: 2 h 47 min en la primera auditoría, corte y diez
// comprobaciones sin correr. De noche va una tanda (AUDIT_SCOPE=tanda): las páginas fijas y un trozo de las fichas que
// cambia cada día. El número de trozos sale del tamaño del catálogo: la noche dura lo mismo aunque crezca y el sitio
// entero se completa cada N noches (N se imprime). `completo` queda para lanzarlo a mano.

const MASIVA = /^recomendaciones\//;
const DEFAULT_SAMPLE = 1500;
const DEFAULT_TANDA = 5000;
const DIA_MS = 86400000;

function fnv(s) {
  let h = 0x811c9dc5;
  for (const ch of String(s)) { h ^= ch.codePointAt(0); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}

export function auditScope(env = process.env) {
  const mode = String(env.AUDIT_SCOPE || 'completo').trim().toLowerCase();
  if (!['completo', 'muestra', 'tanda'].includes(mode)) throw new Error(`AUDIT_SCOPE desconocido: ${mode}`);
  const n = Number.parseInt(env.AUDIT_SAMPLE || '', 10);
  const sample = Number.isFinite(n) && n > 0 ? n : mode === 'tanda' ? DEFAULT_TANDA : DEFAULT_SAMPLE;
  const seed = String(env.EXPECTED_RELEASE_SHA || env.GITHUB_SHA || '').trim().toLowerCase();
  const dia = Number.parseInt(env.AUDIT_DIA || '', 10);
  return { mode, sample, seed, dia: Number.isFinite(dia) ? dia : Math.floor(Date.now() / DIA_MS) };
}

// pages: entradas del registro (con sourceFile) o rutas de fichero. Devuelve el subconjunto a auditar.
export function scopePages(pages, { label = 'audit', env = process.env, key = x => x?.sourceFile ?? x } = {}) {
  const { mode, sample, seed, dia } = auditScope(env);
  if (mode === 'completo') {
    console.log(`${label}: ámbito completo, ${pages.length} páginas`);
    return pages;
  }
  const fijas = [], masivas = [];
  for (const x of pages) (MASIVA.test(String(key(x) || '')) ? masivas : fijas).push(x);
  if (mode === 'tanda') {
    const trozos = Math.max(1, Math.ceil(masivas.length / sample));
    const toca = dia % trozos;
    const deHoy = new Set([...fijas, ...masivas.filter(x => fnv(key(x)) % trozos === toca)]);
    console.log(`${label}: ámbito tanda ${toca + 1}/${trozos}, ${fijas.length} páginas fijas + ${deHoy.size - fijas.length} de ${masivas.length} fichas; el sitio entero se completa cada ${trozos} noches`);
    return pages.filter(x => deHoy.has(x));
  }
  const elegidas = masivas
    .map(x => [fnv(seed + '|' + key(x)), x])
    .sort((a, b) => a[0] - b[0])
    .slice(0, sample)
    .map(([, x]) => x);
  const set = new Set([...fijas, ...elegidas]);
  const out = pages.filter(x => set.has(x));
  console.log(`${label}: ámbito muestra, ${fijas.length} páginas fijas + ${elegidas.length} de ${masivas.length} fichas (semilla ${seed.slice(0, 12) || 'vacía'}); el resto lo recorre por tandas el cron nocturno`);
  return out;
}
