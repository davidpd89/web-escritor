// Buscar en un móvil lento (31/12): con la mitad del índice aún por llegar no se sabía el fichero de cada tarjeta y se
// bajaban 20 páginas enteras (900 KB); y a los 2,5 s la lista se quedaba en blanco.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const source = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const block = name => {
  const start = source.indexOf(`  const ${name} = `);
  assert.ok(start >= 0, `falta ${name}`);
  return source.slice(start, source.indexOf('\n  };\n', start) + 6);
};

// Monta planCards y materialize con `paginas` libros, cada uno en una página estática distinta.
const montar = ({resto, paginas = 20, restoFalla = false}) => {
  const pedidos = [], cards = Array.from({length: paginas}, (_, i) => ({dataset: {bookId: `b${i}`}}));
  const lazyCards = new Map(cards.map((card, i) => [card, {page: i + 2, promise: null}]));
  const html = new Map(cards.map(card => [card.dataset.bookId, 'tarjeta']));
  const estado = {llega: null};
  const espera = new Promise((ok, mal) => { estado.llega = restoFalla ? () => mal(new Error('sin red')) : ok; });
  const make = new Function('cards', 'lazyCards', 'pedidos', 'html', 'espera', 'resto', `
    let restCols = resto ? ['rutas'] : null;
    const LEAD = 4, SHARDS_PER_PAGE = 5, routeData = {}, pageCache = new Map(), root = {dataset: {catalogueTarjetas: '20'}};
    const shards = () => restCols ? null : new Map(cards.map((card, i) => [card, i]));
    const addRest = () => espera.then(() => { restCols = null; });
    const elementOf = card => card.el ||= {style: {}, firstChild: true};
    const fillCard = (el, texto) => { el.html = texto; };
    const pageHtml = async n => { pedidos.push('pagina ' + n); return html; };
    const shardHtml = async n => { pedidos.push('fichero ' + n); return html; };
    ${block('planCards')}
    ${block('materialize')}
    return planCards;`);
  return {cards, pedidos, estado, planCards: make(cards, lazyCards, pedidos, html, espera, resto)};
};

test('sin el resto del índice se espera a él y se piden ficheros, no páginas enteras', async () => {
  const m = montar({resto: true}), jobs = m.planCards(m.cards);
  await Promise.resolve();
  assert.deepEqual(m.pedidos, []);
  m.estado.llega();
  await Promise.all(jobs);
  assert.equal(m.pedidos.filter(p => p.startsWith('fichero')).length, 20);
  assert.equal(m.pedidos.filter(p => p.startsWith('pagina')).length, 0);
  assert.ok(m.cards.every(card => card.el.html === 'tarjeta'));
});

test('si el resto del índice no llega, las tarjetas salen de sus páginas', async () => {
  const m = montar({resto: true, restoFalla: true}), jobs = m.planCards(m.cards);
  m.estado.llega();
  await Promise.all(jobs);
  assert.equal(m.pedidos.filter(p => p.startsWith('pagina')).length, 20);
  assert.ok(m.cards.every(card => card.el.html === 'tarjeta'));
});

test('con pocas páginas que pedir no se espera', async () => {
  const m = montar({resto: true, paginas: 3});
  await Promise.all(m.planCards(m.cards));
  assert.equal(m.pedidos.filter(p => p.startsWith('pagina')).length, 3);
});

test('las tarjetas de una búsqueda no esperan a que acaben los textos para unir el resto', () => {
  const warm = block('warmSearch').slice(0, 900);
  assert.ok(warm.indexOf('addRest()') > 0 && warm.indexOf('addRest()') < warm.indexOf('await addTexts()'));
});

test('la guía no se ofrece mientras una lista busca o carga', () => {
  const guia = readFileSync(new URL('../assets/guia-web.js', import.meta.url), 'utf8');
  assert.match(guia, /const enUso = .*aria-busy="true".*data-catalogue-painting/);
  // Ni el aviso ni la guía automática de la primera visita salen con una búsqueda o un filtro puestos.
  assert.match(guia, /const puedeOfrecer = \(\) => !yaBusca\(\)/);
  assert.match(guia, /if \(noOfrecer\(\) \|\| yaBusca\(\)\) return;/);
});
