// La fila de grupos del catálogo se ajusta a dos líneas midiendo, y medir recoloca la página entera (330-540 ms por toque
// con CPU 4x, 29/12). Se ejecuta la función REAL: solo mide al empezar y cuando cambian el ancho o la letra.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const from = src.indexOf('  let fitted = false;'), to = src.indexOf("  window.addEventListener('resize', queueFit);");
assert.ok(from > 0 && to > from, 'no se encontró el ajuste de la fila');

const build = perLine => {
  const env = { reads: 0, frames: [], perLine };
  const items = Array.from({ length: 9 }, () => ({ hidden: false }));
  for (const el of items) Object.defineProperty(el, 'offsetTop', { get: () => { env.reads++; return Math.floor(items.filter(x => !x.hidden).indexOf(el) / env.perLine) * 40; } });
  const all = items.at(-1), chips = items.slice(0, -1);
  env.row = { hidden: false, querySelector: () => all, querySelectorAll: () => chips };
  env.shown = () => chips.filter(c => !c.hidden).length;
  Object.assign(env, new Function('grandRow', 'requestAnimationFrame', src.slice(from, to) + 'return {fitGrandRow, queueFit};')(env.row, f => env.frames.push(f)));
  return env;
};

test('deja dos líneas con «Ver todas» y no vuelve a medir en cada toque', () => {
  const env = build(3);
  env.fitGrandRow();
  assert.equal(env.shown(), 5);
  const once = env.reads;
  for (let i = 0; i < 5; i++) env.fitGrandRow();
  assert.equal(env.reads, once);
});

test('al cambiar el ancho se vuelve a ajustar, también si la fila estaba escondida', () => {
  const env = build(3);
  env.fitGrandRow();
  env.row.hidden = true; env.perLine = 4;
  env.queueFit(); env.frames.splice(0).forEach(f => f());
  assert.equal(env.shown(), 5, 'escondida no se mide');
  env.row.hidden = false; env.fitGrandRow();
  assert.equal(env.shown(), 7);
});
