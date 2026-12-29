"""Ficha de sello paginada de CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE (issue #1828).

Penguin Bolsillo (895 libros) pesaba 856 KB en una sola página: la simulación de crecimiento la marcaba en rojo.
Cada página lista solo su trozo; la primera conserva el texto del sello y las siguientes viven en .../pagina/N/.
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_publisher_pages', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
pspec = importlib.util.spec_from_file_location('publish_refresh_pages', ROOT / 'scripts/publish-reading-refresh.py')
publish = importlib.util.module_from_spec(pspec)
pspec.loader.exec_module(publish)

PUB = {'slug': 'sello-sur', 'nombre': 'Sello Sur', 'grupo': 'Grupo Faro', 'fuentes': []}
SIZE = builder.CATALOGUE_PAGE_SIZE


def libros(n, autores=1):
    return [{'id': str(i), 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': [f'Autor {i % autores}'],
             'editorial_catalogo_slug': 'sello-sur', 'fecha_publicacion': f'{2000 + i // 365:04d}-01-01',
             'fecha_actualizacion': '2026-12-01', 'portada_local': f'/assets/portadas/libro-{i}.webp',
             'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': 'Sinopsis de prueba.'}
            for i in range(n)]


class TituloCortoTest(unittest.TestCase):
    def test_el_titulo_corto_no_deja_un_parentesis_abierto(self):
        # 28/12: «…entre ellas «Harry Potter y el Misterio del Príncipe (Harry Potter»» en la ficha de su traductora.
        for titulo, corto in (
                ('Harry Potter y el Misterio del Príncipe (Harry Potter [edición ilustrada] 6): Edición de lujo', 'Harry Potter y el Misterio del Príncipe'),
                ('Culpa mía (Campaña de verano edición limitada) (Culpables 1)', 'Culpa mía'),
                ('Escritos de cine (pack con: Un oficio)', 'Escritos de cine'),
                ('Dune (Las crónicas de Dune 1)', 'Dune')):
            with self.subTest(titulo):
                self.assertEqual(builder.short_titles(titulo)[-1], corto)


class PublisherPagesTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        self.books = libros(2 * SIZE + 8)
        textos = mock.patch.dict(builder.PUBLISHER_TEXTS, {}, clear=True)
        textos.start()
        self.addCleanup(textos.stop)
        portada = mock.patch.object(builder, 'image', return_value='')  # la portada no es lo que se prueba
        portada.start()
        self.addCleanup(portada.stop)

    def page(self, n, books=None):
        return builder.render_publisher(PUB, self.data, self.books if books is None else books, self.template, page_number=n)

    @staticmethod
    def schema(page):
        return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))

    def test_cuenta_de_paginas(self):
        self.assertEqual(builder.publisher_page_count(PUB, self.books), 3)
        self.assertEqual(builder.publisher_page_count(PUB, []), 1)
        self.assertEqual(builder.publisher_page_count(PUB, libros(SIZE)), 1)
        self.assertEqual(builder.publisher_page_url(PUB, 1), '/recomendaciones/editoriales/sello-sur/')
        self.assertEqual(builder.publisher_page_url(PUB, 3), '/recomendaciones/editoriales/sello-sur/pagina/3/')

    def test_titulo_con_las_palabras_que_se_buscan(self):
        titulo = builder.publisher_title
        self.assertEqual(titulo({'nombre': 'Crossbooks'}, True), 'Crossbooks, editorial: catálogo de libros y novedades')
        for nombre in ('Editorial Reverté', 'Ediciones Nobel', 'Lunwerg Editores'):
            self.assertEqual(titulo({'nombre': nombre}, False), nombre + ': catálogo de libros y autores')
        self.assertIn('<title>Sello Sur, editorial: catálogo de libros', self.page(1))

    def test_un_nombre_largo_no_acaba_con_un_codigo(self):
        largo = 'Servicio de Publicaciones y Divulgación Científica de la Universidad de Málaga'
        for nombre in ('Planeta Gastro', 'Centro de Investigaciones Sociológicas', largo[:62]):
            with self.subTest(nombre=nombre), mock.patch.dict(PUB, nombre=nombre):
                for n in (1, 2):
                    titulo = re.search('<title>(.*?)</title>', self.page(n)).group(1)
                    self.assertTrue(titulo.startswith(nombre) and len(titulo) <= 75, titulo)
                    self.assertNotRegex(titulo, r'· [0-9a-f]{8}$')

    def test_parecidos_y_sagas_acortan_por_palabras(self):
        cabe = builder.title_that_fits
        titulo = 'Comunismo queer: Notas para una subversión de la heterosexualidad'
        self.assertEqual(cabe('Libros parecidos a ' + t for t in builder.short_titles(titulo)), 'Libros parecidos a Comunismo queer')
        # 27/12: sin subtítulo que quitar seguía saliendo «… Monedas Raras de 2 · 7d531741» (7 de 50 en la web).
        largo = 'Guía de Coleccionismo de Monedas Raras de 2 Euros de toda Europa'
        self.assertEqual(cabe('Libros parecidos a ' + t for t in builder.short_titles(largo)), 'Libros parecidos a Guía de Coleccionismo de Monedas Raras…')
        self.assertEqual(cabe(['x' * 90, 'y' * 80]), 'y' * 61 + '…')

    def test_la_descripcion_nombra_a_los_autores_mas_valorados(self):
        books = libros(6, autores=6)
        with mock.patch.object(builder, 'amazon_ratings', return_value={'5': (4.5, 900), '3': (4.0, 50)}):
            meta = re.search(r'<meta name="description" content="([^"]*)"', self.page(1, books)).group(1)
        self.assertIn('Autores: Autor 5, Autor 3 y Autor 0.', meta)

    def test_cada_pagina_lista_solo_su_trozo(self):
        vistos = []
        for n in (1, 2, 3):
            page = self.page(n)
            enlaces = re.findall(r'href="/recomendaciones/libros/(libro-\d+)/"', page)
            parte = [h['@id'] for h in self.schema(page)['@graph'][1]['hasPart']]
            self.assertEqual(len(parte), SIZE if n < 3 else 8, n)
            self.assertEqual(len(set(enlaces)), len(parte), n)
            vistos += enlaces
        self.assertEqual(len(set(vistos)), len(self.books))

    def test_canonical_paginador_y_entidad_comun(self):
        segunda = self.page(2)
        self.assertIn('<link rel="canonical" href="https://davidportodiaz.com/recomendaciones/editoriales/sello-sur/pagina/2/"', segunda)
        self.assertIn('href="/recomendaciones/editoriales/sello-sur/pagina/3/"', segunda)
        self.assertIn('rel="prev"', segunda)
        self.assertIn('rel="next"', segunda)
        self.assertIn('Sello Sur: página 2', segunda)
        self.assertIn(f'Mostrando {SIZE + 1}–{2 * SIZE} de {len(self.books)} libros', segunda)
        org = self.schema(segunda)['@graph'][0]
        self.assertEqual(org['@id'], 'https://davidportodiaz.com/recomendaciones/editoriales/sello-sur/#org')
        self.assertNotIn('rel="prev"', self.page(1))

    def test_ningun_libro_se_repite_en_la_ficha(self):
        """QA 24/12: las novedades y los próximos salían otra vez en «Libros de X» (Lastura: 3 de 4 libros, dos veces)."""
        fechas = ['2027-01-15', '2027-02-01', '2026-11-20', '2026-10-30', '2026-12-01']  # 2 próximos y 3 recientes
        for total in (5, 8, SIZE + 20):
            books = libros(total)
            for b, f in zip(books, fechas):
                b['fecha_publicacion'] = f
            books.sort(key=lambda b: b['fecha_publicacion'], reverse=True)
            pages = builder.publisher_page_count(PUB, books)
            vistos = []
            for n in range(1, pages + 1):
                page = self.page(n, books)
                ids = re.findall(r'data-book-id="([^"]+)"', page)
                self.assertEqual(len(ids), len(set(ids)), (total, n))
                vistos += ids
            self.assertEqual(sorted(vistos), sorted(b['id'] for b in books), total)
        solo_novedades = libros(2)
        solo_novedades[0]['fecha_publicacion'], solo_novedades[1]['fecha_publicacion'] = '2027-01-15', '2026-11-20'
        self.assertIn('Todos sus libros del catálogo están en las secciones de arriba.', self.page(1, solo_novedades))

    def test_pocos_libros_sin_paginador(self):
        page = self.page(1, libros(5))
        self.assertNotIn('Mostrando', page)
        self.assertNotIn('/pagina/', page)

    def test_fuera_de_rango(self):
        for n in (0, 4, '2'):
            with self.assertRaises(builder.ValidationError):
                self.page(n)

    def test_muchos_autores_se_resumen(self):
        page = self.page(1, libros(60, autores=40))
        self.assertIn(f'y {40 - builder.PUBLISHER_AUTHORS_SHOWN} autores más', page)

    def test_mapa_enlaza_las_continuaciones(self):
        original = (ROOT / 'mapa-del-sitio/index.html').read_text(encoding='utf-8')
        mapa = builder.render_map(original, self.books, [], [PUB], 1)
        for n in (2, 3):
            self.assertIn(f'href="/recomendaciones/editoriales/sello-sur/pagina/{n}/"', mapa)


class PublisherPagesPublicationTest(unittest.TestCase):
    def test_la_publicacion_admite_las_continuaciones(self):
        self.assertTrue(publish.allowed_path('recomendaciones/editoriales/penguin-bolsillo/pagina/2/index.html'))
        self.assertFalse(publish.allowed_path('recomendaciones/editoriales/penguin-bolsillo/pagina/x/index.html'))

    def test_la_cuarentena_retira_las_que_sobran(self):
        import reading_quarantine as q
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in (2, 3):
                f = root / f'recomendaciones/editoriales/sello-sur/pagina/{n}/index.html'
                f.parent.mkdir(parents=True)
                f.write_text('x', encoding='utf-8')
            data = {'libros': [dict(b, estado='publicado') for b in libros(SIZE + 1)]}
            with mock.patch.object(q.build, 'author_records', return_value=[]), \
                    mock.patch.object(q.build, 'publisher_records', return_value=[PUB]):
                self.assertEqual(q.retired_pages(data, root), ['recomendaciones/editoriales/sello-sur/pagina/3/index.html'])


if __name__ == '__main__':
    unittest.main()
