"""Un libro autopublicado no sale en la web (David, 23/12), salvo los de la lista de los que traen tráfico (01/01/2027):
esos tienen ficha, con «Autopublicado» como editorial y sin enlace ni página de sello.

Regla única: portada_provisional.en_la_web (la misma que deja fuera los de portada provisional, #2703). El dato se
conserva en data/ con `autopublicado: true`; solo no se publica. Sin libros reales fijos: se toman dos libros
cualesquiera con página del catálogo, a uno se le pone `autopublicado: true` y al otro no (control).

- Ni ficha, ni enlace a su ficha, ni tarjeta en ninguna salida del builder (listados, autores, sellos, géneros,
  feeds, calendario .ics, mapa del sitio).
- Ni entrada en el registro de contenidos (de él salen el índice de búsqueda y el sitemap) ni URL en el sitemap
  (build-sitemap.collect_urls sobre las páginas generadas).
- El panel de filtros no tiene casilla de autopublicados.
"""
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import portada_provisional  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_muestra import PRIMEROS, rutas_del_builder  # noqa: E402

spec = importlib.util.spec_from_file_location('build_catalogue_autopublicados_fuera', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
sspec = importlib.util.spec_from_file_location('build_sitemap_autopublicados_fuera', ROOT / 'scripts/build-sitemap.py')
sitemap = importlib.util.module_from_spec(sspec)
sspec.loader.exec_module(sitemap)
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


class AutopublicadoFueraDeLaWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        completo = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        # Catálogo pequeño (los dos elegidos y unos pocos más con página): el contrato es de exclusión, no de tipos
        # de página, y pintar la muestra entera costaba minutos.
        auto, control = _elegir(completo['libros'])
        otros = [b for b in completo['libros'][:PRIMEROS] if portada_provisional.en_la_web(b)][:MUESTRA]
        libros = copy.deepcopy(list({b['id']: b for b in [auto, control, *otros]}.values()))
        ids = {b['id'] for b in libros}
        catalogo = {**completo, 'libros': libros,
                    'libro_categorias': [r for r in completo.get('libro_categorias', []) if r['libro_id'] in ids]}
        cls.auto, cls.control = libros[0], libros[1]
        cls.auto['autopublicado'] = True
        cls.control.pop('autopublicado', None)
        # Tercer libro: autopublicado de la lista, con un sello que solo tiene él.
        cls.de_la_lista = next(b for b in libros[2:] if not b.get('autopublicado') and len(b['autores']) == 1)
        cls.de_la_lista.update(autopublicado=True, editorial='Editorial Letra Minúscula')
        cls.enterClassContext(mock.patch.object(portada_provisional, 'AUTOPUBLICADOS_CON_PAGINA',
                                                frozenset({cls.de_la_lista['isbn13']})))
        cls.outputs = rutas_del_builder(builder, ROOT, catalogo)

    def url(self, book):
        return builder.url(book)

    def test_regla_unica(self):
        self.assertFalse(portada_provisional.en_la_web(self.auto))
        self.assertTrue(portada_provisional.en_la_web(self.control))
        self.assertEqual(self.auto['estado'], 'publicado', 'el dato no se toca: solo no se publica')

    def test_ninguna_pagina_ni_enlace(self):
        ficha = self.url(self.auto).lstrip('/') + 'index.html'
        self.assertNotIn(ficha, self.outputs)
        self.assertIn(self.url(self.control).lstrip('/') + 'index.html', self.outputs)
        marcas = (self.url(self.auto), f'data-book-id="{self.auto["id"]}"')
        for path, contenido in self.outputs.items():
            # Un libro que ya tenía página conserva su entrada `deprecated` en el registro (retirada, no borrado):
            # el registro lo juzga test_ni_registro_ni_sitemap. Aquí dependía de qué libro tocara en la muestra.
            if path == 'data/content-registry.json':
                continue
            texto = contenido if isinstance(contenido, str) else contenido.decode('utf-8', 'replace')
            for marca in marcas:
                self.assertNotIn(marca, texto, f'{path} enseña el autopublicado ({marca})')
        self.assertTrue(any(self.url(self.control) in str(c) for p, c in self.outputs.items() if p != 'data/content-registry.json'))

    def test_el_de_la_lista_tiene_ficha_y_dice_autopublicado(self):
        ficha = str(self.outputs[self.url(self.de_la_lista).lstrip('/') + 'index.html'])
        self.assertIn('Autopublicado', ficha)
        self.assertNotIn('Letra Minúscula', ficha)
        self.assertNotIn('"name":"Autopublicado"', ficha.replace('": "', '":"'), 'no es una empresa para los buscadores')
        self.assertFalse([p for p in self.outputs if p.startswith('recomendaciones/editoriales/letra-minuscula')])

    def test_ni_registro_ni_sitemap(self):
        registro = json.loads(self.outputs['data/content-registry.json'])
        urls = {e.get('url') for e in registro['entries'] if e.get('status') != 'deprecated'}
        self.assertNotIn(self.url(self.auto), urls)
        self.assertIn(self.url(self.control), urls)
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            for path, contenido in self.outputs.items():
                if path.startswith('recomendaciones/libros/') and path.endswith('.html'):
                    destino = raiz / path
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_text(contenido, encoding='utf-8')
            locs = ' '.join(sitemap.collect_urls(raiz))
        self.assertNotIn(self.url(self.auto), locs)
        self.assertIn(self.url(self.control), locs)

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
