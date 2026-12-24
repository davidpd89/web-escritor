"""Catálogo en el móvil, filas 002, 004 y 005 (jefe 24/12, por delegación de David).

Contratos:
- 004: la fila de grupos termina en un chip «Ver todas» que abre la hoja con todos los géneros de los datos (hubs),
  como enlaces <a href> rastreables sin JS; sin géneros no hay chip ni hoja. El CSS ya no la hace deslizar en
  horizontal y el JS esconde lo que no cabe en 2 líneas.
- 005: el estado vacío del catálogo no enlaza al cuaderno y su acción es quitar los filtros.
- 002: en móvil, Telegram y Discord van en la línea del h1 (que sigue siendo texto) y «Resumen de la semana» debajo.
Sin libros fijos: rutas y géneros sintéticos.
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_catalogue_movil_decidido', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ROUTES = {
    'nombres': {'tipo': {'fantasia': 'Fantasía', 'vegana': 'Vegana'}, 'gen': {}, 'sub': {}},
    'grandes': [['novela', 'Novela'], ['cocina', 'Cocina']],
    'rutas': ['fantasia|||novela', 'vegana|||cocina'],
    'libros': {'l1': [0], 'l2': [1]},
}
HUBS = [({'tipo': 'genero', 'id': 'terror', 'slug': 'terror', 'nombre': 'Terror'}, 7), ({'tipo': 'genero', 'id': 'cocina', 'slug': 'cocina', 'nombre': 'Cocina'}, 3),
        ({'tipo': 'genero', 'id': 'vacio', 'slug': 'vacio', 'nombre': 'Vacío'}, 0)]
SOURCE = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
JS = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
CSS = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')


class FilaVerTodas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / 'rutas.json'
        path.write_text(json.dumps(ROUTES), encoding='utf-8')
        self.saved = m.AMAZON_ROUTES_PATH
        m.AMAZON_ROUTES_PATH = path
        m.amazon_routes.cache_clear()

    def tearDown(self):
        m.AMAZON_ROUTES_PATH = self.saved
        m.amazon_routes.cache_clear()
        self.tmp.cleanup()

    def test_ver_todas_es_el_ultimo_chip_y_abre_la_hoja_de_los_datos(self):
        html = m.route_chips(None, HUBS)
        row = re.search(r'<fieldset class="catalogue-show-only catalogue-show-only--grandes".*?</fieldset>', html, re.S).group(0)
        self.assertTrue(row.endswith('data-genres-open aria-haspopup="dialog" aria-expanded="false">Ver todas</button></fieldset>'))
        self.assertTrue(html.startswith('<div class="quick-genres quick-genres--rutas">'), 'el JS busca la hoja dentro de .quick-genres')
        sheet = html.split('</fieldset>', 1)[1]
        self.assertEqual(re.findall(r'<a href="([^"]+)"', sheet), ['/recomendaciones/generos/cocina/', '/recomendaciones/generos/terror/'],
                         'todos los géneros con libros, en orden alfabético y como enlaces')
        self.assertNotIn('<img', sheet)

    def test_sin_generos_no_hay_ver_todas(self):
        html = m.route_chips(None, ())
        self.assertNotIn('Ver todas', html)
        self.assertNotIn('<dialog', html)
        self.assertTrue(html.startswith('<fieldset'))

    def test_el_builder_pasa_los_generos_a_la_fila(self):
        self.assertIn('route_chips(counts, quick) if routes_on', SOURCE)


class FilaSinScroll(unittest.TestCase):
    def test_sin_scroll_lateral_y_js_que_recorta(self):
        self.assertNotIn('show-only--grandes{flex-wrap:nowrap;overflow-x:auto', CSS)
        self.assertIn('function fitGrandRow()', JS)
        self.assertIn('.catalogue-show-only--grandes .catalogue-show-only__item[hidden]{display:none;}', CSS)


class EstadoVacio(unittest.TestCase):
    def test_sin_cuaderno_y_con_quitar_filtros(self):
        self.assertNotIn('href="/cuaderno/#lecturas">Explorar las guías de lectura', SOURCE)
        self.assertIn('data-catalogue-clear-all>Quitar filtros</button>', SOURCE)
        self.assertIn("root.querySelector('[data-catalogue-clear-all]')?.addEventListener('click', clearAll)", JS)


class CabeceraMovil(unittest.TestCase):
    def test_iconos_en_la_linea_del_titulo(self):
        bloque = CSS[CSS.index('(fila 002'):]
        self.assertIn('.catalogue-heading .catalogue-channel{grid-row:1;}', bloque)
        self.assertIn('.catalogue-heading .catalogue-views__week{grid-row:2;grid-column:1/-1;', bloque)
        plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.assertIn('<header class="catalogue-heading"><h1>Catálogo</h1>{{catalogue_shortcuts}}</header>', plantilla)


if __name__ == '__main__':
    unittest.main()
