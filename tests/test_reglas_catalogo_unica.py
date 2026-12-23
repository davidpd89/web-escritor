"""Una sola copia de la regla del listado del catálogo: la de assets/reading-catalogue.js (bloque <reglas-catalogo>).

La QA del catálogo (recommendations-browser-qa.yml) estuvo en rojo del 20 al 23/12/2026: cinco QA llevaban su propia
regla de «qué sale por defecto» (publicados; próximos con «Incluir próximamente», #2577) y de facetas, y no conocían
las rutas de Amazon (tipo > gen > sub, grande; #2686, #2728). Ahora el motor y los QA usan `catalogueRules`
(los QA, por qa/lib/reglas-catalogo.mjs). Este contrato vigila que el bloque exista, que el motor lo use y que no
vuelvan las copias a los QA; con node, que la regla diga lo que la web promete en casos sintéticos.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'assets/reading-catalogue.js'
LIB = ROOT / 'qa/lib/reglas-catalogo.mjs'
# Copias conocidas que dejaron la QA en rojo: fecha contra hoy a mano y lista fija de cuatro facetas al leer el hash.
COPIAS = [
    re.compile(r'lower\s*<=\s*today'),
    re.compile(r'lower\s*>\s*today'),
    re.compile(r"\['grupo',\s*'genero',\s*'edad',\s*'formato'\]\.includes"),
    re.compile(r"card\.dataset\.categories\.split\(' '\)\.includes\(value\)"),
    # Texto de búsqueda rehecho sin la editorial (el índice v2 ya no trae `search`, #2744): usar reglas.searchSource.
    re.compile(r'search\s*\|\|\s*`\$\{d\.title\}'),
]


class ReglaUnica(unittest.TestCase):
    def test_bloque_en_el_motor(self):
        src = ENGINE.read_text(encoding='utf-8')
        self.assertEqual(src.count('// <reglas-catalogo>'), 1)
        self.assertEqual(src.count('// </reglas-catalogo>'), 1)
        # El motor filtra con el bloque, no con una versión propia.
        for uso in ('catalogueRules.viewOk(', 'catalogueRules.coverOk(', 'catalogueRules.routesMatch(',
                    'catalogueRules.pricedForSort(', 'catalogueRules.releasedBy(', 'catalogueRules.bounds(',
                    'catalogueRules.searchSource('):
            self.assertIn(uso, src, uso)

    def test_sin_copias_en_los_qa(self):
        malas = []
        for path in sorted((ROOT / 'qa').rglob('*.mjs')):
            if path == LIB:
                continue
            text = path.read_text(encoding='utf-8')
            malas += [f'{path.relative_to(ROOT)}: {p.pattern}' for p in COPIAS if p.search(text)]
        self.assertEqual(malas, [], 'regla del listado copiada en un QA: impórtala de qa/lib/reglas-catalogo.mjs')

    @unittest.skipUnless(shutil.which('node'), 'sin node')
    def test_regla_en_casos_sinteticos(self):
        script = """
import {reglas, casaFacetas, enListado} from './qa/lib/reglas-catalogo.mjs';
const day = '2026-12-23';
const pub = {bookId: 'a', published: '2026-12-20', formats: 'ebook', formatPrices: 'ebook:500', group: 'novela comic', categories: 'fantasia', rutas: '0 1'};
const prox = {bookId: 'b', published: '2027-01-10', formats: 'tapa-dura', group: 'novela', categories: 'terror', rutas: '1'};
const mes = {bookId: 'c', publishedMonth: '2026-12', formats: 'tapa-blanda', group: 'ensayo', categories: ''};
const ediciones = {bookId: 'd', dates: '2020-01-01 2027-03-01', formats: 'ebook', group: 'novela', categories: ''};
const sinPortada = {bookId: 'e', published: '2025-01-01', noCover: '', formats: 'ebook', group: 'novela', categories: ''};
const tabla = reglas.routeTable({names: {tipo: [['viajes', 'Viajes', 1], ['comic', 'Cómic', 1]], gen: [['guias', 'Guías', 1], ['manga', 'Manga', 1]], sub: [], grande: [['novela', 'Novela', 2]]}, routes: ['0|0||0', '1|1||0']});
const facetas = ['grupo', 'formato', 'tipo', 'gen', 'sub', 'grande'];
const ctx = {day, tabla, facetas};
const ids = v => [pub, prox, mes, ediciones, sinPortada].filter(d => enListado(d, v, ctx)).map(d => d.bookId).join('');
console.log(JSON.stringify({
  defecto: ids({}), todos: ids({estado: 'todos'}), proximos: ids({estado: 'proximos'}), novedades: ids({estado: 'novedades'}),
  buscar: ['', 'x'].map(q => reglas.view({q})), portadaAlBuscar: reglas.coverOk(sinPortada, {q: 'x'}),
  precio: ids({estado: 'todos', orden: 'precio_ebook'}), grupo: ids({estado: 'todos', grupo: ['comic']}),
  mismaRuta: casaFacetas(pub, {tipo: ['viajes'], gen: ['guias']}, tabla, facetas),
  rutasCruzadas: casaFacetas(pub, {tipo: ['viajes'], gen: ['manga']}, tabla, facetas),
}));
"""
        out = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT, capture_output=True, text=True, timeout=120, check=True)
        got = json.loads(out.stdout)
        self.assertEqual(got['defecto'], 'acd')          # ya publicados: sin próximos ni portada provisional
        self.assertEqual(got['todos'], 'abcd')           # «Incluir próximamente»
        self.assertEqual(got['proximos'], 'bd')          # una edición futura basta
        self.assertEqual(got['novedades'], 'a')          # fecha exacta en los últimos 7 días
        self.assertEqual(got['buscar'], ['publicados', 'todos'])
        self.assertTrue(got['portadaAlBuscar'])
        self.assertEqual(got['precio'], 'a')             # orden por precio: solo con precio en ese formato (d no lo tiene)
        self.assertEqual(got['grupo'], 'a')              # grupo con varios valores
        self.assertTrue(got['mismaRuta'])
        self.assertFalse(got['rutasCruzadas'])           # tipo y gen deben cumplirse en la MISMA ruta


if __name__ == '__main__':
    unittest.main()
