// La búsqueda en una sola cadena (bloque <pajar-busqueda> de assets/reading-catalogue.js, 30/12) sustituye a mirar libro a
// libro el texto normalizado. Aquí corre el bloque REAL contra esa cuenta ingenua, con textos llenos de tildes, signos,
// letras raras y marcas sueltas: los mismos libros, y en las erratas ni uno perdido de los que la regla de parecido acepta.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8').replaceAll('\r\n', '\n');
const cut = (from, to) => { const i = src.indexOf(from), j = src.indexOf(to, i); assert.ok(i >= 0 && j > i, `no se encontró ${from}`); return src.slice(i, j); };
const line = name => { const found = new RegExp(`\\n {2}const ${name} = .*\\n`).exec(src)?.[0]; assert.ok(found, `no se encontró ${name}`); return found; };

const build = texts => new Function('texts', `
  const cards = texts.map((text, order) => ({text, order, dataset: {}})), sourceOf = card => card.text;
  ${line('normalize')}${line('compact')}${line('searchOf')}${line('NO_WORD')}${line('wordsOf')}${line('compactOf')}${line('hasTerm')}
  ${cut('  const nearWord = ', '  const fuzzyTerm = ')}
  ${cut('  // <pajar-busqueda>', '  // </pajar-busqueda>')}
  return {cards, normalize, compact, searchOf, wordsOf, nearTerm, fuzzyMax, formsOf, rowsWith, rowsNear, hasTerm, setHaystack, start: v => { fuzzyStart = v; }};`)(texts);

let seed = 20261230;
const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n); };
const WORDS = ['Sánderson', 'BRANDON', 'hobbit', 'Año', 'niño', 'niN\u0303o', 'Œuvre', 'Bjørn', 'Straße', 'l’été', "O'Brien", 'Spider-Man', 'AT&T', 'ciencia', 'ficción', 'İstanbul', 'Łódź', 'Dvořák', '1984', '978-84-663-7954-0',
  'C++', 'el', 'la', 'a', 'Ño', 'Åsa', 'K\u0301afka', '\u0301suelta', 'Достоевский', '東京', 'ﬁn', 'ª', '½', 'Nguyễn', 'e\u0301\u0323', 'x\u0001'.slice(0, 1), '😀', 'cañón', 'CANÓNIGO', 'habitamos', 'hóbbit', 'Kelvin\u212A', '\u212Bngström'];
const JOIN = [' ', ' ', ', ', '-', '', ' · ', '\n', '…', '\u00a0', '\u200b'];
const texts = Array.from({ length: 900 }, () => { let s = ''; for (let i = rnd(8); i >= 0; i--) s += WORDS[rnd(WORDS.length)] + JOIN[rnd(JOIN.length)]; return s; });
texts.push('', ' ', '---', 'final');
const on = rows => [...rows].flatMap((x, i) => x ? [i] : []);

test('cada término da los mismos libros que mirar uno a uno el texto normalizado', () => {
  const b = build(texts), all = texts.map(b.normalize).join(' '), terms = new Set(['sanderson', 'bjørn', 'ano', 'nino', 'ete', 'obrien', 'spiderman', '9788466379540', 'istanbul', 'lodz', 'c', 'final', 'zzz', 'достоевский', '東京', 'ß']);
  for (let i = 0; i < 400; i++) { const at = rnd(all.length - 12), term = all.slice(at, at + 1 + rnd(11)).trim(); if (term && !term.includes(' ')) terms.add(term); }
  let exact = 0;
  for (const term of terms) {
    const flat = b.compact(term);
    const want = b.cards.filter(c => b.normalize(c.text).includes(term) || (flat && b.compact(c.text).includes(flat))).map(c => c.order);
    assert.deepEqual(b.cards.filter(c => b.hasTerm(c, term, flat)).map(c => c.order), want, JSON.stringify(term));
    if (flat && b.rowsWith(flat)) exact++;
  }
  assert.ok(exact > 150, `casi todos deben salir de la pasada única (${exact} de ${terms.size})`);
});

test('las erratas no pierden ningún libro con una palabra parecida', () => {
  const b = build(texts), base = ['sanderson', 'brandon', 'hobbit', 'ciencia', 'ficcion', 'canonigo', 'habitamos', 'dvorak', 'kafka', 'angstrom', '1984', 'nguyen'];
  let found = 0;
  for (let i = 0; i < 260; i++) {
    let term = base[rnd(base.length)];
    for (let k = rnd(3); k >= 0; k--) { const at = rnd(term.length), ch = 'abcdeinorst'[rnd(11)]; term = [term.slice(0, at) + term.slice(at + 1), term.slice(0, at) + ch + term.slice(at), term.slice(0, at) + ch + term.slice(at + 1)][rnd(3)]; }
    const max = b.fuzzyMax(term), rows = max && b.rowsNear(term, max);
    if (!rows) continue;
    for (const start of [false, true]) {
      b.start(start);
      const want = b.cards.filter(c => b.wordsOf(c.text).some(w => b.nearTerm(term, w, max))).map(c => c.order), kept = new Set(on(rows));
      found += want.length;
      assert.deepEqual(want.filter(i => !kept.has(i)), [], `${term} (principio: ${start})`);
    }
  }
  assert.ok(found > 1000, `la prueba tiene que encontrar parecidos (${found})`);
});

test('la tabla de letras tiene todas las formas del plano básico', () => {
  const b = build(['a']), forms = b.formsOf(), missing = [];
  for (let i = 1; i < 0x10000; i++) {
    if (i >= 0xd800 && i < 0xe000) continue;
    const ch = String.fromCharCode(i), folded = b.normalize(ch);
    for (const f of folded) if (forms.has(f) && !forms.get(f).includes(ch)) missing.push(ch);
  }
  assert.deepEqual(missing, []);
});

test('al cambiar la lista de libros no se reutilizan resultados', () => {
  const b = build(['uno', 'dos']);
  assert.deepEqual(on(b.rowsWith('dos')), [1]);
  b.cards.reverse(); b.cards.forEach((c, i) => { c.order = i; }); b.setHaystack(null);
  assert.deepEqual(on(b.rowsWith('dos')), [0]);
});
