"""Fila de grupos de arriba del catálogo: los 8 grupos fijos de la maqueta 4 (David, 23/12/2026, p97).

Contratos:
- `config/generos-jerarquia.json` → `fila_arriba`: los 8 grupos aprobados y en su orden (Novela, Cómic y manga,
  Infantil y juvenil, Historia y ensayo, Salud y crecimiento, Cocina, Ocio y viajes, Estudio y trabajo); cada tipo de
  libro del árbol (ADR 0012) va en un único grupo, así que ningún libro se queda sin botón.
- `route_chips` pinta un botón por grupo con libros; el botón marca el primer tipo del grupo y lleva los demás en
  `data-route-siblings` (Poesía y Teatro en Novela), que la cascada de `assets/reading-catalogue.js` ofrece como hijos.
- Un tipo que la configuración no ponga en ningún grupo sale igualmente como botón propio al final.
- La cascada del JS lee esos atributos y coloca los hermanos detrás de los géneros (sin contar para «Ver todos»).
Sin libros fijos: rutas sintéticas.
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
import generos_jerarquia as gj  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_catalogue_fila_arriba', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

APROBADOS = ['Novela', 'Cómic y manga', 'Infantil y juvenil', 'Historia y ensayo', 'Salud y crecimiento', 'Cocina',
             'Ocio y viajes', 'Estudio y trabajo']

ROUTES = {
    'nombres': {'tipo': {'fantasia': 'Fantasía', 'europea': 'Europea', 'vegana': 'Vegana', 'suelto': 'Suelto'},
                'gen': {}, 'sub': {}},
    'grandes': [['novela', 'Novela'], ['poesia', 'Poesía'], ['teatro', 'Teatro'], ['cocina', 'Cocina'], ['nuevo', 'Tipo nuevo']],
    'rutas': ['fantasia|||novela', 'europea|||poesia', 'europea|||teatro', 'vegana|||cocina', 'suelto|||nuevo'],
    'libros': {'l1': [0], 'l2': [1], 'l3': [2], 'l4': [3], 'l5': [4]},
}


class ConfigFilaArriba(unittest.TestCase):
    def test_ocho_grupos_aprobados_en_orden(self):
        fila = gj.cargar()['fila_arriba']
        self.assertEqual([g['nombre'] for g in fila], APROBADOS)

    def test_cada_tipo_en_un_unico_grupo(self):
        cfg = gj.cargar()
        en_fila = [t for g in cfg['fila_arriba'] for t in g['tipos']]
        self.assertEqual(len(en_fila), len(set(en_fila)), 'un tipo repetido en dos grupos')
        self.assertEqual(set(en_fila), {t['slug'] for t in cfg['tipos']}, 'tipo sin grupo arriba o grupo con tipo inexistente')

    def test_poesia_y_teatro_cuelgan_de_novela(self):
        novela = gj.cargar()['fila_arriba'][0]
        self.assertEqual(novela['tipos'][0], 'novela')
        self.assertEqual(set(novela['tipos'][1:]), {'poesia', 'teatro'})


class RouteChips(unittest.TestCase):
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

    def botones(self, counts=None):
        html = m.route_chips(counts)
        return re.findall(r'<input type="checkbox" value="([^"]+)"[^>]*?(?: data-route-siblings="([^"]*)")? data-route-group="([^"]+)"[^>]*><span>([^<]+)</span>', html)

    def test_un_boton_por_grupo_y_hermanos_en_novela(self):
        self.assertEqual(self.botones(), [('novela', 'poesia teatro', 'Novela', 'Novela'), ('cocina', '', 'Cocina', 'Cocina'),
                                          ('nuevo', '', 'Tipo nuevo', 'Tipo nuevo')])

    def test_sin_libros_de_novela_el_grupo_marca_el_primer_tipo_con_libros(self):
        counts = {('grande', 'poesia'): 3, ('grande', 'teatro'): 0, ('grande', 'cocina'): 1}
        self.assertEqual(self.botones(counts), [('poesia', '', 'Novela', 'Novela'), ('cocina', '', 'Cocina', 'Cocina')])

    def test_grupo_sin_libros_no_sale(self):
        self.assertEqual(self.botones({('grande', 'cocina'): 2}), [('cocina', '', 'Cocina', 'Cocina')])


class CascadaJS(unittest.TestCase):
    """El JS de la cascada usa los atributos del builder (sin ellos, Poesía y Teatro no tendrían botón)."""

    js = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')

    def test_lee_grupo_y_hermanos(self):
        for attr in ('routeSiblings', 'routeGroup'):
            self.assertIn('dataset.' + attr, self.js)

    def test_hermanos_fuera_del_limite_y_marcados(self):
        cuerpo = self.js[self.js.index('function renderCascade'):self.js.index('// La fila de grupos es la raíz de la cascada')]
        self.assertIn("btn.dataset.routeSibling", cuerpo)
        self.assertLess(cuerpo.index("'Ver todos ('"), cuerpo.index('siblings.forEach(addKid)'), 'los hermanos van detrás de «Ver todos»')
        self.assertNotIn('b.n - a.n', cuerpo, 'la cascada ordena alfabéticamente (maqueta 4), no por recuento')


class SeEntiende(unittest.TestCase):
    """24/12: con las categorías de Amazon el panel perdió los subtítulos por tipo de libro («Romántica» era de cómic y no
    lo decía) y 1 de cada 4 tarjetas enseñaba otra categoría que la filtrada. En navegador: qa/catalogo-filtros-se-entienden.mjs."""

    js = CascadaJS.js

    def test_genero_lleva_subtitulo_por_tipo(self):
        creacion = self.js[self.js.index('const mountRoute = '):self.js.index('const mountRoutes = ')]
        self.assertIn('dataset.sectionHead', creacion)
        self.assertIn('label.dataset.section', creacion)
        self.assertIn('span.dataset.context', creacion, 'cada subgénero dice de qué género cuelga')

    def test_la_tarjeta_ensena_la_categoria_filtrada(self):
        pintado = self.js[self.js.index('const highlight = '):]
        self.assertIn('routeTags(page, v)', pintado[:pintado.index('\n')])


if __name__ == '__main__':
    unittest.main()
