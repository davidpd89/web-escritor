"""Un libro autopublicado sale en la web como los demás (David, 02/01/2027), con «Autopublicado» como editorial y sin
página de sello. Sin casilla de filtro propia (David, 23/12). Sin libros reales fijos: se toman dos cualesquiera.
"""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import portada_provisional  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_muestra import PRIMEROS, rutas_del_builder  # noqa: E402

spec = importlib.util.spec_from_file_location('build_catalogue_autopublicados_fuera', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
MUESTRA = 30


def _elegir(libros):
    """Dos libros con página entre los primeros de la muestra, con slug y autores únicos (para que el control no
    comparta enlaces con el autopublicado)."""
    vistos, elegidos = set(), []
    for b in libros[:PRIMEROS]:
        if not portada_provisional.en_la_web(b) or b['slug'] in vistos or set(b['autores']) & vistos:
            continue
        vistos |= {b['slug'], *b['autores']}
        elegidos.append(b)
        if len(elegidos) == 2:
            return elegidos
    raise unittest.SkipTest('la muestra no tiene dos libros con página')


class AutopublicadoEnLaWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        completo = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        auto, control = _elegir(completo['libros'])
        otros = [b for b in completo['libros'][:PRIMEROS] if portada_provisional.en_la_web(b)][:MUESTRA]
        libros = copy.deepcopy(list({b['id']: b for b in [auto, control, *otros]}.values()))
        ids = {b['id'] for b in libros}
        catalogo = {**completo, 'libros': libros,
                    'libro_categorias': [r for r in completo.get('libro_categorias', []) if r['libro_id'] in ids]}
        cls.auto, cls.control = libros[0], libros[1]
        cls.control.pop('autopublicado', None)
        # Con un sello que solo tiene él: se lee «Autopublicado» y no nace ninguna página de sello.
        cls.auto.update(autopublicado=True, editorial='Editorial Letra Minúscula')
        cls.auto.pop('editorial_slug', None)
        cls.auto.pop('editorial_catalogo_slug', None)
        cls.outputs = rutas_del_builder(builder, ROOT, catalogo)

    def url(self, book):
        return builder.url(book)

    def test_tiene_ficha_y_dice_autopublicado(self):
        self.assertTrue(portada_provisional.en_la_web(self.auto))
        ficha = str(self.outputs[self.url(self.auto).lstrip('/') + 'index.html'])
        self.assertIn('Autopublicado', ficha)
        self.assertNotIn('Letra Minúscula', ficha)
        self.assertNotIn('"name":"Autopublicado"', ficha.replace('": "', '":"'), 'no es una empresa para los buscadores')
        self.assertFalse([p for p in self.outputs if p.startswith('recomendaciones/editoriales/letra-minuscula')])

    def test_esta_en_el_registro(self):
        registro = json.loads(self.outputs['data/content-registry.json'])
        urls = {e.get('url') for e in registro['entries'] if e.get('status') != 'deprecated'}
        self.assertIn(self.url(self.auto), urls)

    def test_sin_casilla_de_autopublicados_en_el_panel(self):
        self.assertFalse(hasattr(builder, 'SELF_PUBLISHED'))
        for path, contenido in self.outputs.items():
            if path.endswith('.html') and 'data-facet-group=' in contenido:
                self.assertNotIn('value="autopublicado"', contenido, path)
                self.assertNotIn('Autopublicados', contenido, path)
        script = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertNotIn('autopublicad', script.casefold())


if __name__ == '__main__':
    unittest.main()
