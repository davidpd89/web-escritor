"""Contrato: el panel de filtros del catálogo enseña Tipo, Género y Subgénero (David, 23/12).

#2701 dejó esas tres facetas «fuera de escena» para que solo se eligieran en la cascada de chips y el panel se quedó
con Formato, Edición, Precio, Páginas y Fecha. Este contrato falla si vuelven a ocultarse, venga de donde venga.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_panel', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

# Rutas sintéticas (sin géneros fijos del catálogo real): un grupo grande, dos tipos, géneros y subgéneros.
ROUTES = {
    'nombres': {
        'tipo': {'tipo-a': 'Tipo A', 'tipo-b': 'Tipo B'},
        'gen': {'gen-a': 'Género A', 'gen-b': 'Género B'},
        'sub': {'sub-a': 'Subgénero A', 'sub-b': 'Subgénero B'},
    },
    'grandes': [['grande-a', 'Grande A']],
    'rutas': ['tipo-a|gen-a|sub-a|grande-a', 'tipo-b|gen-b|sub-b|grande-a'],
    'libros': {'libro-1': [0], 'libro-2': [1]},
}
DATA = {'libro_categorias': [], 'categorias': []}


class PanelFacetsTest(unittest.TestCase):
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

    def test_panel_shows_tipo_genero_subgenero(self):
        html = m.render_filters(DATA, [('novela', 'Novela')])
        visible = m.visible_facet_groups(html)
        for key in ('tipo', 'gen', 'sub'):
            self.assertIn(key, visible, f'el panel tiene que enseñar {key}')
        # El grupo grande va en la fila de arriba y el tipo/género antiguos solo quedan para enlaces viejos.
        self.assertNotIn('grande', visible)
        self.assertNotIn('grupo', visible)
        # La cascada sigue: fila de grupos arriba que marca las mismas casillas.
        self.assertIn('data-facet-for="grande"', html)
        # Y el riel plegado ofrece abrirlas.
        for key in ('tipo', 'gen', 'sub'):
            self.assertIn(f'data-catalogue-unfold="{key}"', html)

    def test_hiding_a_required_facet_breaks_the_build(self):
        html = m.route_filters(None)
        m.check_panel_facets(html, True)
        for key in ('tipo', 'gen', 'sub'):
            hidden = html.replace(f'data-facet-group="{key}" data-route-facet', f'data-facet-group="{key}" data-route-facet data-facet-offstage hidden')
            with self.assertRaises(RuntimeError, msg=key):
                m.check_panel_facets(hidden, True)

    def test_without_routes_the_old_type_filter_must_show(self):
        old = '<details class="catalogue-facet" data-facet-group="grupo" open>'
        m.check_panel_facets(old, False)
        with self.assertRaises(RuntimeError):
            m.check_panel_facets(old.replace(' open>', ' data-facet-offstage hidden>'), False)


if __name__ == '__main__':
    unittest.main()
