"""Escáner de Amazon → ficha de autor (fila 2026-12-22-escaner-de-fichas-aprovechar-todo, 24/12).

Cada campo de la página de autor que el escáner deja en data/reading-authors.json, con su destino en la web:
- amazon_libro_popular → frase en «Su obra en este catálogo», enlazada a su ficha;
- amazon_total_libros → misma frase, solo si Amazon le cuenta más títulos de los que tenemos;
- amazon_autor_id + amazon_leido → sameAs del Person (página de autor de Amazon.es, sin etiqueta de afiliado);
- amazon_biografia / amazon_libros → no se pintan (ver el informe .ci/escaner-aprovechar-todo-2-2026-12-24.md).
Datos sintéticos: ningún libro ni autor real.
"""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_autor_amazon', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

BIO = 'Biografía de Amazon que nunca debe aparecer copiada en la página del autor, ni en el JSON-LD.'
AUTORA = {'slug': 'autora-norte', 'nombre': 'Autora Norte', 'tipo': 'bibliografico', 'descripcion': 'Autora de prueba.',
          'amazon_autor_id': 'B0AUTOR001', 'amazon_leido': '2026-12-20', 'amazon_libro_popular': 'l2',
          'amazon_libros': ['l2', 'l1'], 'amazon_total_libros': 1234, 'amazon_biografia': BIO, 'amazon_biografia_origen': 'pagina'}


def libro(i, fecha):
    return {'id': f'l{i}', 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': ['Autora Norte'], 'editorial': 'Sello Norte',
            'fecha_publicacion': fecha, 'fecha_actualizacion': '2026-12-01', 'portada_local': f'/assets/portadas/libro-{i}.webp',
            'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': f'Sinopsis del libro {i}.'}


class FichaAutorConEscaner(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.AUTHOR_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)
        self.books = [libro(1, '2024-03-01'), libro(2, '2025-06-01')]

    def page(self, autor=AUTORA):
        return builder.render_author(autor, self.data, self.books, self.template, [autor], '2026-12-23')

    def person(self, page):
        for bloque in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
            for nodo in json.loads(bloque).get('@graph', []):
                if nodo.get('@id', '').endswith('#person'):
                    return nodo
        self.fail('sin Person en el JSON-LD')

    def contexto(self, page):
        return page[page.index('id="author-context"'):page.index('</section>', page.index('id="author-context"'))]

    def test_libro_popular_en_su_obra(self):
        self.assertIn('el más popular en Amazon es <a href="' + builder.url(self.books[1]) + '">Libro 2</a>.', self.contexto(self.page()))

    def test_libro_popular_ajeno_o_unico_no_se_dice(self):
        self.assertNotIn('más popular', self.page(dict(AUTORA, amazon_libro_popular='otro', amazon_libros=['otro'])))
        self.books = self.books[:1]
        self.assertNotIn('más popular', self.page(dict(AUTORA, amazon_libro_popular='l1', amazon_libros=['l1'])))

    def test_total_de_amazon(self):
        self.assertIn('recoge 1.234 títulos', self.contexto(self.page()))
        self.assertNotIn('recoge', self.page(dict(AUTORA, amazon_total_libros=2)))  # no más que los nuestros

    def test_sameas_amazon_solo_si_se_leyo(self):
        url = 'https://www.amazon.es/stores/author/B0AUTOR001'
        self.assertIn(url, self.person(self.page()).get('sameAs', []))
        sin_leer = {k: v for k, v in AUTORA.items() if k != 'amazon_leido'}
        self.assertNotIn(url, self.person(self.page(sin_leer)).get('sameAs', []))
        self.assertTrue(all('tag=' not in u for u in self.person(self.page())['sameAs']))

    def test_biografia_de_amazon_nunca_copiada(self):
        self.assertNotIn(BIO, self.page())
        self.assertNotIn(BIO[:40], self.page())

    def test_sin_campos_de_amazon_la_ficha_no_cambia(self):
        limpio = {k: v for k, v in AUTORA.items() if not k.startswith('amazon_')}
        self.assertEqual(builder.amazon_author_line(limpio, self.books), '')
        self.assertEqual(builder.amazon_author_sameas(limpio), [])


class ContratoCamposAutor(unittest.TestCase):
    """Cada campo que amazon_autores.CAMPOS_AUTOR escribe tiene destino en la web o motivo en el informe."""

    def test_cada_campo_clasificado(self):
        import amazon_autores
        fuente = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def amazon_author_line('):fuente.index('def render_author(')]
        informe = (ROOT / '.ci/escaner-aprovechar-todo-2-2026-12-24.md').read_text(encoding='utf-8')
        for campo in amazon_autores.CAMPOS_AUTOR:
            self.assertTrue(campo in cuerpo or '`' + campo + '`' in informe, campo)
        for campo in ('amazon_libro_popular', 'amazon_total_libros', 'amazon_leido'):
            self.assertIn(campo, cuerpo)


if __name__ == '__main__':
    unittest.main()
