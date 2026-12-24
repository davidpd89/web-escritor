// Recorridos al azar por el catálogo publicado: tras cada paso, lo marcado, lo que se ve y la dirección deben coincidir.
import { chromium, webkit, devices } from 'playwright';
const [motor = 'chromium', nombre = 'escritorio', semilla = '1', pasos = '45', ralenti = '1'] = process.argv.slice(2);
let s = Number(semilla) * 7919; const azar = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
const elige = l => l[Math.floor(azar() * l.length)];
const b = await ({ chromium, webkit })[motor].launch();
const ctx = await b.newContext({ ...(nombre === 'escritorio' ? { viewport: { width: 1366, height: 800 } } : devices[nombre]), serviceWorkers: 'block' });
const p = await ctx.newPage(); const log = [], fallos = [], lentos = [], tiempos = {};
import fs from 'node:fs';
if (fs.existsSync('reading-catalogue.js')) await p.route('**/assets/reading-catalogue.js*', r => r.fulfill({ contentType: 'text/javascript', body: fs.readFileSync('reading-catalogue.js', 'utf8') }));
await p.addInitScript(() => { window.__ev = []; try { new PerformanceObserver(l => window.__ev.push(...l.getEntries().filter(e => e.interactionId).map(e => e.duration))).observe({ type: 'event', durationThreshold: 16, buffered: true }); } catch { /* WebKit no mide */ } });
p.on('pageerror', e => fallos.push('JS: ' + e.message));
await p.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* nada */ } });
if (motor === 'chromium' && Number(ralenti) > 1) await (await ctx.newCDPSession(p)).send('Emulation.setCPUThrottlingRate', { rate: Number(ralenti) });
const listo = () => p.waitForFunction(() => { const r = document.querySelector('[data-reading-catalogue]'); return r && !r.dataset.facetsPending && !r.dataset.cataloguePainting; }, null, { timeout: 60000 });
await p.goto('https://davidportodiaz.com/recomendaciones/', { waitUntil: 'load' }); await listo();
const estado = () => p.evaluate(() => {
  const vis = e => Boolean(e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  const R = ['grande', 'tipo', 'gen', 'sub'], h = new URLSearchParams(location.hash.slice(1));
  const root = document.querySelector('[data-reading-catalogue]');
  return {
    url: location.pathname + location.hash,
    marcadas: [...new Set([...root.querySelectorAll('input[data-facet]:checked')].filter(x => R.includes(x.dataset.facet)).map(x => x.dataset.facet + '=' + x.value))].sort(),
    enUrl: R.flatMap(k => h.getAll(k).map(x => k + '=' + x)).sort(),
    chips: [...root.querySelectorAll('.catalogue-cascade__chip')].filter(vis).map(x => x.innerText.replace(/\s+/g, ' ')),
    fila: vis(root.querySelector('.catalogue-show-only--grandes')), filaMarcada: [...root.querySelectorAll('.catalogue-show-only--grandes input:checked')].map(x => x.value),
    // Grupos del panel que nunca deben verse sueltos: la ruta se elige en la cascada.
    sueltos: [...root.querySelectorAll('details[data-facet-group]')].filter(d => d.open && ['gen', 'sub'].includes(d.dataset.facetGroup)).map(d => d.dataset.facetGroup),
    n: root.querySelector('[data-catalogue-count]')?.textContent.trim(), sobra: document.documentElement.scrollWidth - innerWidth,
  };
});
const visibles = async sel => { const o = []; for (const l of await p.locator(sel).all()) if (await l.isVisible()) o.push(l); return o; };
const cerrarPanel = async () => { const x = p.locator('[data-catalogue-apply]'); if (nombre !== 'escritorio' && await x.isVisible().catch(() => false)) { await x.click({ timeout: 3000 }).catch(() => {}); await p.waitForTimeout(300); } };
const acciones = {
  grupo: async () => { const l = await visibles('.catalogue-show-only--grandes label'); if (!l.length) return null; const x = elige(l), t = (await x.innerText()).trim(); await x.click(); return t; },
  infantil: async () => { const x = p.locator('.catalogue-show-only--grandes label', { hasText: 'Infantil' }); if (!await x.first().isVisible().catch(() => false)) return null; await x.first().click(); return ''; },
  hijo: async () => { const l = await visibles('.catalogue-cascade__kid'); if (!l.length) return null; const x = elige(l), t = (await x.innerText()).trim(); await x.click(); return t; },
  equis: async () => { const l = await visibles('.catalogue-cascade__chip'); if (!l.length) return null; const x = elige(l), t = (await x.innerText()).trim(); await x.click(); return t; },
  dobleEquis: async () => { const l = await visibles('.catalogue-cascade__chip'); if (!l.length) return null; const c = await l[0].boundingBox(); await p.mouse.click(c.x + c.width - 14, c.y + c.height / 2); await p.waitForTimeout(azar() * 500 + 60); const q = await p.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y); return e ? e.tagName + '.' + e.className + ' ' + (e.textContent || '').trim().slice(0, 40) : ''; }, [c.x + c.width - 14, c.y + c.height / 2]); await p.mouse.click(c.x + c.width - 14, c.y + c.height / 2); return 'segundo toque en ' + q; },
  atras: async () => { if (await p.evaluate(() => history.length) < 4) return null; await p.goBack({ waitUntil: 'load' }).catch(() => {}); if (!p.url().includes('/recomendaciones/') || p.url().includes('about:')) { await p.goto('https://davidportodiaz.com/recomendaciones/'); } return ''; },
  adelante: async () => { await p.goForward({ waitUntil: 'load' }).catch(() => {}); return ''; },
  recargar: async () => { await p.reload({ waitUntil: 'load' }); return ''; },
  otraPestana: async () => { const q = await ctx.newPage(); await q.goto('about:blank'); await q.waitForTimeout(700); await q.close(); await p.bringToFront(); await p.evaluate(() => { for (const t of ['visibilitychange']) document.dispatchEvent(new Event(t)); window.dispatchEvent(new Event('focus')); window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })); }); return ''; },
  ficha: async () => { const x = p.locator('[data-catalogue-book] h3 a:visible').first(); if (!await x.count()) return null; await x.click(); await p.waitForLoadState('load'); await p.waitForTimeout(400); await p.goBack({ waitUntil: 'load' }); return ''; },
  vista: async () => { const l = await visibles('[data-catalogue-view], [data-format-view]'); if (!l.length) return null; const x = elige(l), t = (await x.innerText()).trim(); await x.click(); return t; },
  orden: async () => { const x = p.locator('[data-filter="orden"]'); const o = await x.locator('option:not([disabled])').evaluateAll(l => l.map(e => e.value)); const v = elige(o); await x.selectOption(v); return v; },
  chipDeFiltro: async () => { const l = await visibles('.catalogue-active .catalogue-chip, [data-catalogue-active] .catalogue-chip'); if (!l.length) return null; const x = elige(l), t = (await x.innerText()).trim(); await x.click(); return t; },
  casilla: async () => { if (nombre === 'escritorio' && azar() > 0.3) return null; const t = p.locator('[data-catalogue-refine-toggle]'); const movil = await t.isVisible(); if (movil) { await t.click(); await p.waitForTimeout(500); } const l = await visibles('details[data-facet-group][open] label:has(input:not(:disabled))'); if (!l.length) { const d = await visibles('details[data-facet-group] > summary'); if (d.length) await elige(d).click(); await p.waitForTimeout(200); } const m = await visibles('details[data-facet-group][open] label:has(input:not(:disabled))'); if (!m.length) return null; const x = elige(m), n = (await x.innerText()).trim(); await x.click(); return n; },
};
const nombres = ['grupo', 'infantil', 'infantil', 'hijo', 'hijo', 'equis', 'equis', 'equis', 'dobleEquis', 'dobleEquis', 'atras', 'atras', 'adelante', 'recargar', 'otraPestana', 'ficha', 'vista', 'orden', 'casilla', 'chipDeFiltro'];
for (let i = 0; i < Number(pasos); i++) {
  const a = elige(nombres), antes = await estado(); let que;
  if (a !== 'casilla') await cerrarPanel();
  const t0 = Date.now();
  try { que = await acciones[a](); } catch (e) { fallos.push(`${i} ${a}: ${e.message.split('\n')[0].slice(0, 140)}`); que = 'error'; }
  if (que === null) continue;
  await listo().catch(() => fallos.push(`${i} ${a}: no termina de cargar`));
  const ms = Date.now() - t0;
  if (['grupo', 'infantil', 'hijo', 'equis'].includes(a)) { const r = await estado(); if (r.marcadas.length ? r.fila || !r.chips.length : !r.fila) fallos.push(`${i} ${a}: los botones no cambian al momento`); }
  await p.waitForTimeout(900);
  const inp = await p.evaluate(() => { const m = Math.max(0, ...(window.__ev || [])); window.__ev = []; return m; }).catch(() => 0); if (inp) (tiempos[a] ||= []).push(inp);
  const e = await estado(); log.push(`${i} ${a} ${que}`.replace(/\s+/g, ' ').trim());
  const mal = m => fallos.push(`${i} ${a} «${String(que).replace(/\s+/g, ' ')}»: ${m}\n     antes ${JSON.stringify(antes)}\n     ahora ${JSON.stringify(e)}\n     recorrido: ${log.slice(-7).join(' > ')}`);
  if (String(e.marcadas) !== String(e.enUrl)) mal('lo marcado no es lo de la dirección');
  if (e.marcadas.length && (e.fila || !e.chips.length)) mal('hay categoría elegida y no sale su camino con ×');
  if (!e.marcadas.length && (!e.fila || e.filaMarcada.length || e.chips.length)) mal('sin categoría elegida y la fila no está limpia');
  if (!e.marcadas.length && e.sueltos.length && a !== 'casilla' && !antes.sueltos.some(x => !antes.marcadas.length)) mal('grupos de género sueltos en el panel: ' + e.sueltos);
  if (a === 'equis' && e.marcadas.length >= antes.marcadas.length && !(antes.chips[0] || '').startsWith('Novela')) mal('la × no ha quitado nada');
  if (a === 'dobleEquis' && antes.chips.length === 1 && e.marcadas.length) mal('dos toques seguidos en la × eligen otra categoría');
  if (e.sobra > 1) mal('desborde horizontal de ' + e.sobra);
  if (ms > 3000 && !['recargar', 'atras', 'adelante', 'ficha', 'otraPestana'].includes(a)) lentos.push(`${a} ${que}: ${ms} ms`);
}
console.log('  respuesta al toque en ms:', Object.entries(tiempos).map(([k, l]) => `${k} ${l.sort((x, y) => x - y)[Math.floor(l.length / 2)]} (peor ${l.at(-1)})`).join(' | '));
console.log(`${motor} ${nombre} semilla ${semilla}: ${log.length} pasos, ${fallos.length} fallos`); for (const f of [...new Set(fallos)].slice(0, 6)) console.log('  -', f); if (lentos.length) console.log('  lentos:', lentos.slice(0, 5).join(' | '));
await b.close();
