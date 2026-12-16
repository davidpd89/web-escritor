// Recorrido de lector por las herramientas: sin errores de consola y con resultados coherentes.
// Uso: node qa/herramientas-recorrido.mjs [publicada|local] [informe.json]
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseKey = process.argv[2] || 'local';
if (!Object.hasOwn(BASES, baseKey)) { console.error('Base: publicada o local'); process.exit(2); }
const BASE = BASES[baseKey];
let informe = null;
if (process.argv[3]) {
  const nombre = path.basename(process.argv[3]);
  if (['', '.', '..'].includes(nombre)) { console.error('Nombre de informe no válido'); process.exit(2); }
  informe = path.join('qa-artifacts', nombre);
}

const PAGINAS = ['contador-palabras', 'legibilidad', 'repeticiones', 'dialogo', 'limpiador-manuscritos',
  'nombres-personajes', 'metadatos-libro', 'json-ld-escritores', 'eventos-ics', 'que-tipo-de-lector-eres',
  'tarjeta-estoy-leyendo', 'variedad-lexica', 'tiempo-lectura-voz-alta', 'distribucion-pov'];
const fallos = [];
const browser = await chromium.launch();
try {
  const ctx = await browser.newContext();
  for (const slug of PAGINAS) {
    const pg = await ctx.newPage();
    pg.on('console', (m) => { if (m.type() === 'error') fallos.push(`${slug}: consola ${m.text().slice(0, 120)}`); });
    pg.on('pageerror', (e) => fallos.push(`${slug}: excepción ${e.message}`));
    pg.on('response', (r) => { if (r.status() >= 400) fallos.push(`${slug}: ${r.status()} ${r.url()}`); });
    await pg.goto(`${BASE}/herramientas/${slug}/`, { waitUntil: 'load' });
    if (slug === 'contador-palabras') {
      await pg.locator('textarea').first().fill('Hola');
      await pg.locator('form').first().evaluate((f) => f.requestSubmit());
      const t = await pg.locator('[role=status], #status, .status').first().innerText().catch(() => '');
      if (/1 palabras/.test(t)) fallos.push(`contador: plural incorrecto «${t}»`);
    }
    if (slug === 'legibilidad') {
      await pg.locator('textarea').first().fill('La casa era grande y vieja. El perro dormía en el patio. '.repeat(8));
      await pg.locator('form').first().evaluate((f) => f.requestSubmit());
      await pg.locator('.readability-metric__score').first().waitFor();
      const t = await pg.locator('.readability-metric__score').allInnerTexts();
      if (t.some((x) => /^\d+\.\d{1,2}$/.test(x.trim()))) fallos.push('legibilidad: decimal con punto en vez de coma: ' + t.join('|'));
    }
    await pg.close();
  }
} finally { await browser.close(); }
if (informe) { fs.mkdirSync('qa-artifacts', { recursive: true }); fs.writeFileSync(informe, JSON.stringify({ base: baseKey, fallos }, null, 2)); }
console.log(fallos.length ? fallos.join('\n') : 'herramientas: sin fallos');
process.exit(fallos.length ? 1 : 0);
