"""Fichas de sello finas (15/12; umbral 5 desde el 23/12): hasta PUBLISHER_THIN_MAX_BOOKS libros, sin texto propio y sin próximos lanzamientos salen noindex,follow.

La página sigue existiendo (los libros la enlazan); fuera del sitemap (lo decide el noindex) y del índice de búsqueda
(searchIndex del registro). Con más libros, texto propio o un lanzamiento próximo se indexa sola.
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_publisher_thin', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
sspec = importlib.util.spec_from_file_location('build_sitemap_thin', ROOT / 'scripts/build-sitemap.py')
sitemap = importlib.util.module_from_spec(sspec)
sspec.loader.exec_module(sitemap)

PUB = {'slug': 'sello-sur', 'nombre': 'Sello Sur', 'grupo': 'Grupo Faro', 'fuentes': []}
OWN = {'slug': 'sello-sur', 'intro': 'Sello pequeño con voz propia.', 'historia': 'Historia.', 'faq': [], 'fuentes': []}


def libros(n, fecha='2020-01-01'):
    return [{'id': str(i), 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': ['Autora'], 'editorial_catalogo_slug': 'sello-sur',
             'fecha_publicacion': fecha, 'fecha_actualizacion': '2026-12-01', 'portada_local': f'/assets/portadas/libro-{i}.webp',
             'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': 'Sinopsis de prueba.'} for i in range(n)]


class PublisherThinTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.PUBLISHER_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)

    def page(self, books):
        return builder.render_publisher(PUB, self.data, books, self.template)

    def test_un_libro_sin_texto_es_noindex_y_sale_del_sitemap(self):
        page = self.page(libros(1))
        self.assertIn('<meta name="robots" content="noindex,follow" />', page)
        self.assertNotIn('index,follow,max-image', page)
        self.assertTrue(sitemap.extract_meta(page)[1])  # build-sitemap excluye las páginas noindex
        self.assertTrue(builder.publisher_is_thin(PUB, libros(1), '2026-12-15'))

    def test_hasta_el_umbral_sin_texto_tambien(self):
        self.assertIn('noindex,follow', self.page(libros(builder.PUBLISHER_THIN_MAX_BOOKS)))

    def test_umbral_medido_en_search_console(self):
        # 23/12: con 3-5 libros Google no indexaba ninguna (muestra de URL Inspection); no bajarlo sin otra medición.
        self.assertGreaterEqual(builder.PUBLISHER_THIN_MAX_BOOKS, 5)
        self.assertTrue(builder.publisher_is_thin(PUB, libros(5), '2026-12-15'))

    def test_un_libro_con_texto_propio_es_indexable(self):
        builder.PUBLISHER_TEXTS['sello-sur'] = OWN
        page = self.page(libros(1))
        self.assertIn('index,follow,max-image-preview:large', page)
        self.assertFalse(sitemap.extract_meta(page)[1])

    def test_un_libro_con_lanzamiento_proximo_es_indexable(self):
        books = libros(1, fecha='2027-03-01')
        self.assertFalse(builder.publisher_is_thin(PUB, books, '2026-12-15'))
        with mock.patch.object(builder, 'data_anchor', return_value='2026-12-15'):
            self.assertIn('index,follow,max-image-preview:large', self.page(books))

    def test_por_encima_del_umbral_son_indexables(self):
        n = builder.PUBLISHER_THIN_MAX_BOOKS + 1
        page = self.page(libros(n))
        self.assertIn('index,follow,max-image-preview:large', page)
        self.assertFalse(builder.publisher_is_thin(PUB, libros(n), '2026-12-15'))

    def test_el_mapa_del_sitio_no_enlaza_el_sello_fino(self):
        # Un sello noindex queda fuera del sitemap; si el mapa lo enlazara, el chequeo de cobertura lo marcaría «excluded article linked».
        original = '<main><!-- reading-catalogue-map:start --><!-- reading-catalogue-map:end --></main>'
        for books, enlazado in ((libros(1), False), (libros(builder.PUBLISHER_THIN_MAX_BOOKS + 1), True)):
            with mock.patch.object(builder, 'data_anchor', return_value='2026-12-15'):
                bloque = builder.render_map(original, books, (), [PUB], 1, (), 1)
            self.assertEqual('/recomendaciones/editoriales/sello-sur/' in bloque, enlazado)


if __name__ == '__main__':
    unittest.main()
