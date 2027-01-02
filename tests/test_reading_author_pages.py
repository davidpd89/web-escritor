"""Ficha de autor paginada de CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE, como las de sello (23/12).

«Varios autores» listaba 354 libros (649 KB) en producción y ~1100 con los datos del 21/12: la simulación de
crecimiento (qa/reading-growth-simulation.py) fallaba ya con +0 libros. La primera página no cambia de URL y conserva
lo editorial; las siguientes viven en .../pagina/N/ con canonical propio y el mismo paginador que el catálogo.
Datos sintéticos generados en el test: ningún libro ni autor real, nunca una muestra fija del catálogo.
"""
import gzip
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
spec = importlib.util.spec_from_file_location('builder_author_pages', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

AUTORA = {'slug': 'autora-sur', 'nombre': 'Autora Sur', 'tipo': 'bibliografico', 'descripcion': 'Autora de prueba.'}
SIZE = builder.CATALOGUE_PAGE_SIZE
ANCLA = '2026-12-23'
PROXIMOS = 3


def libros(publicados, proximos=0, autora='Autora Sur'):
    """`publicados` libros con fecha pasada y `proximos` con fecha futura, todos de la misma autora."""
    def libro(i, fecha):
        return {'id': f'l{i}', 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': [autora], 'editorial': 'Sello Sur',
                'fecha_publicacion': fecha, 'fecha_actualizacion': '2026-12-01', 'portada_local': f'/assets/portadas/libro-{i}.webp',
                'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': f'Sinopsis del libro {i}.'}
    pasados = [libro(i, f'{2000 + i // 300:04d}-{i % 12 + 1:02d}-01') for i in range(publicados)]
    return pasados + [libro(publicados + i, f'2099-0{i % 9 + 1}-01') for i in range(proximos)]


class AuthorPagesTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.AUTHOR_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)
        # Más libros que dos páginas: 2 páginas llenas y una tercera con 8 + los próximos repartidos desde la primera.
        self.books = libros(2 * SIZE + 8 - PROXIMOS, PROXIMOS)

    def page(self, n, books=None):
        return builder.render_author(AUTORA, self.data, self.books if books is None else books, self.template, [AUTORA], ANCLA, n)

    @staticmethod
    def schema(page):
        return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))

    def test_cuenta_y_urls(self):
        self.assertEqual(builder.author_page_count(len(self.books)), 3)
        self.assertEqual(builder.author_page_count(0), 1)
        self.assertEqual(builder.author_page_count(SIZE), 1)
        self.assertEqual(builder.author_page_count(SIZE + 1), 2)
        self.assertEqual(builder.author_page_url(AUTORA, 1), '/recomendaciones/autores/autora-sur/')
        self.assertEqual(builder.author_page_url(AUTORA, 3), '/recomendaciones/autores/autora-sur/pagina/3/')
        self.assertEqual(builder.author_book_counts(self.books + libros(2, autora='Otro Autor')), {'Autora Sur': len(self.books), 'Otro Autor': 2})

    def test_cada_pagina_lista_solo_su_trozo_y_todos_salen_una_vez(self):
        vistos = []
        for n in (1, 2, 3):
            page = self.page(n)
            enlaces = list(dict.fromkeys(re.findall(r'href="/recomendaciones/libros/(libro-\d+)/"', page.split('<main', 1)[1])))
            parte = [h['@id'] for h in self.schema(page)['@graph'][1]['hasPart']]
            self.assertEqual(len(parte), SIZE if n < 3 else 8, n)
            self.assertEqual(page.count('data-card="libro"'), len(parte), n)
            vistos += [p.split('/libros/')[1].strip('/').split('/')[0] for p in parte]
            if n > 1:
                self.assertEqual(set(enlaces), set(vistos[-len(parte):]), n)
        self.assertEqual(sorted(vistos), sorted(b['slug'] for b in self.books))

    def test_los_proximos_van_primero_en_la_pagina_1(self):
        primera, segunda = self.page(1), self.page(2)
        self.assertIn('id="author-upcoming"', primera)
        self.assertNotIn('id="author-upcoming"', segunda)
        for b in self.books[-PROXIMOS:]:
            self.assertIn(f'/recomendaciones/libros/{b["slug"]}/', primera)

    def test_canonical_paginador_y_entidad_comun(self):
        segunda = self.page(2)
        self.assertIn('<link rel="canonical" href="https://davidportodiaz.com/recomendaciones/autores/autora-sur/pagina/2/"', segunda)
        self.assertIn('href="/recomendaciones/autores/autora-sur/pagina/3/"', segunda)
        self.assertIn('href="/recomendaciones/autores/autora-sur/" target="_self" data-catalogue-page rel="prev"', segunda)
        self.assertIn('rel="next"', segunda)
        self.assertIn('<nav class="catalogue-pagination catalogue-static-pagination"', segunda)  # el mismo componente que el catálogo
        self.assertIn('<h1>Autora Sur: página 2</h1>', segunda)
        self.assertIn(f'Mostrando {SIZE + 1}–{2 * SIZE} de {len(self.books)} obras', segunda)
        graph = self.schema(segunda)['@graph']
        self.assertEqual(graph[0]['@id'], 'https://davidportodiaz.com/recomendaciones/autores/autora-sur/#person')
        self.assertEqual(graph[1]['@id'], 'https://davidportodiaz.com/recomendaciones/autores/autora-sur/pagina/2/')
        self.assertEqual(graph[2]['itemListElement'][-1]['name'], 'Página 2')
        self.assertNotIn('id="author-faq"', segunda)  # lo editorial vive en la página 1
        primera = self.page(1)
        self.assertIn('<link rel="canonical" href="https://davidportodiaz.com/recomendaciones/autores/autora-sur/"', primera)
        self.assertNotIn('rel="prev"', primera)
        self.assertIn('href="/recomendaciones/autores/autora-sur/pagina/2/" target="_self" data-catalogue-page rel="next"', primera)

    def test_pocos_libros_sin_paginador(self):
        page = self.page(1, libros(5, 1))
        self.assertNotIn('Mostrando', page)
        self.assertNotIn('/pagina/', page)
        self.assertNotIn('catalogue-pagination', page)

    def test_fuera_de_rango(self):
        for n in (0, 4, '2'):
            with self.assertRaises(builder.ValidationError):
                self.page(n)

    def test_mapa_enlaza_las_continuaciones(self):
        original = (ROOT / 'mapa-del-sitio/index.html').read_text(encoding='utf-8')
        mapa = builder.render_map(original, self.books, [], [], 1, author_continuations=[(AUTORA, 3)])
        for n in (2, 3):
            self.assertIn(f'href="/recomendaciones/autores/autora-sur/pagina/{n}/"', mapa)
        self.assertNotIn('href="/recomendaciones/autores/autora-sur/pagina/4/"', mapa)


class AuthorPagesContractsTest(unittest.TestCase):
    def test_la_cuarentena_retira_las_que_sobran(self):
        import reading_quarantine as q
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in (2, 3):
                f = root / f'recomendaciones/autores/autora-sur/pagina/{n}/index.html'
                f.parent.mkdir(parents=True)
                f.write_text('x', encoding='utf-8')
            data = {'libros': [dict(b, estado='publicado') for b in libros(SIZE + 1)]}
            with mock.patch.object(q.build, 'author_records', return_value=[AUTORA]), \
                    mock.patch.object(q.build, 'publisher_records', return_value=[]), \
                    mock.patch.object(q.build, 'directory_publisher_records', return_value=[]):
                self.assertEqual(q.retired_pages(data, root), ['recomendaciones/autores/autora-sur/pagina/3/index.html'])

    def test_las_ediciones_de_una_obra_no_gastan_pagina(self):
        """La ficha, el número de páginas y la cuarentena cuentan obras: 48 obras con una reedición caben en una página."""
        import reading_quarantine as q
        libros_ = libros(SIZE)
        reedicion = dict(libros_[0], id='otra', slug='otra', titulo=libros_[0]['titulo'] + ' (Edición especial)')
        self.assertEqual(builder.author_pages_total([*libros_, reedicion], '2026-12-23'), 1)
        self.assertEqual(builder.author_pages_total(libros(SIZE + 1), '2026-12-23'), 2)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'recomendaciones/autores/autora-sur/pagina/2/index.html'
            f.parent.mkdir(parents=True)
            f.write_text('x', encoding='utf-8')
            data = {'libros': [dict(b, estado='publicado') for b in [*libros_, reedicion]]}
            with mock.patch.object(q.build, 'author_records', return_value=[AUTORA]), \
                    mock.patch.object(q.build, 'publisher_records', return_value=[]), \
                    mock.patch.object(q.build, 'directory_publisher_records', return_value=[]):
                self.assertEqual(q.retired_pages(data, Path(tmp)), ['recomendaciones/autores/autora-sur/pagina/2/index.html'])

    def test_wikidata_admite_el_qid_en_las_continuaciones(self):
        wspec = importlib.util.spec_from_file_location('wikidata_author_pages', ROOT / 'scripts/check-wikidata-sameas.py')
        wikidata = importlib.util.module_from_spec(wspec)
        wspec.loader.exec_module(wikidata)
        autores = {'autora-sur': 'Q1'}
        self.assertTrue(wikidata.author_verified('Q1', [('recomendaciones/autores/autora-sur/pagina/2/index.html', 1)], autores))
        self.assertFalse(wikidata.author_verified('Q1', [('recomendaciones/autores/pagina/2/index.html', 1)], autores))

    def test_el_builder_genera_y_registra_las_continuaciones(self):
        fuente = Path(builder.__file__).read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def render_outputs('):fuente.index('def main(')]
        self.assertIn("render_author(a, data, books, template, listed_authors, anchor, number)", cuerpo)
        self.assertIn("'id':f'reading-page-autor-", cuerpo)  # registro: searchIndex false (Pagefind) y sitemap por canonical
        self.assertIn("glob('*/pagina/*/index.html')", cuerpo)

    def test_el_publicador_de_la_carga_admite_las_continuaciones(self):
        pspec = importlib.util.spec_from_file_location('publish_author_pages', ROOT / 'scripts/publish-reading-refresh.py')
        publish = importlib.util.module_from_spec(pspec)
        pspec.loader.exec_module(publish)
        self.assertTrue(publish.allowed_path('recomendaciones/autores/autora-sur/pagina/2/index.html'))
        self.assertFalse(publish.allowed_path('recomendaciones/autores/autora-sur/pagina/x/index.html'))
        self.assertTrue(publish.allowed_path('recomendaciones/editoriales/sello-sur/pagina/2/index.html'))


class GrowthSimulationMeasuresIndexTest(unittest.TestCase):
    """El simulador mide el índice de filtros (lo que baja el móvil) y la mayor página de autor o sello ya paginada."""

    @classmethod
    def setUpClass(cls):
        sspec = importlib.util.spec_from_file_location('growth_sim_author_pages', ROOT / 'qa/reading-growth-simulation.py')
        cls.sim = importlib.util.module_from_spec(sspec)
        sspec.loader.exec_module(cls.sim)

    def test_presupuestos(self):
        self.assertIn('indice_gzip_mb', self.sim.PRESUPUESTOS)
        self.assertNotIn('hidratacion_gzip_mb', self.sim.PRESUPUESTOS)
        # El presupuesto deja margen sobre lo medido a +5000 y no es un número suelto: la medida va documentada.
        medido = dict((extra, gz) for extra, _, _, gz in self.sim.INDICE_MEDIDO_23_12)
        self.assertIn(5000, medido)
        self.assertGreaterEqual(self.sim.PRESUPUESTOS['indice_gzip_mb'], 1.5 * medido[5000])

    def test_mide_el_indice_y_la_mayor_pagina_paginada(self):
        indice = json.dumps({'libros': [{'id': f'x{i}', 't': 'título ' * (i % 7)} for i in range(3000)]})
        outputs = {
            self.sim.builder.CATALOGUE_INDEX_PATH: indice,
            'recomendaciones/index.html': 'a' * 2048,
            'recomendaciones/pagina/2/index.html': 'b' * 10 ** 6,             # el catálogo ya no cuenta como descarga
            'recomendaciones/autores/autora-sur/index.html': 'c' * 4096,
            'recomendaciones/autores/autora-sur/pagina/2/index.html': 'd' * 9 * 1024,
            'recomendaciones/autores/pagina/2/index.html': 'e' * 10 ** 6,     # índice de autores, no una ficha
            'recomendaciones/editoriales/pagina/2/index.html': 'f' * 10 ** 6,  # índice de sellos, no una ficha
            'recomendaciones/editoriales/sello-sur/pagina/3/index.html': 'g' * 5 * 1024,
        }
        with mock.patch.object(self.sim.builder, 'render_outputs', return_value=([{}] * 7, outputs)):
            fila = self.sim.medir({})
        self.assertEqual(fila['indice_gzip_mb'], round(len(gzip.compress(indice.encode('utf-8'), 6)) / 2**20, 2))
        self.assertEqual(fila['indice_mb'], round(len(indice.encode('utf-8')) / 2**20, 2))
        self.assertNotIn('hidratacion_gzip_mb', fila)
        self.assertEqual(fila['pagina_editorial_mayor'], 'recomendaciones/autores/autora-sur/pagina/2/index.html')
        self.assertEqual(fila['pagina_editorial_kb'], 9)
        self.assertEqual(fila['paginas_editoriales'], 3)


if __name__ == '__main__':
    unittest.main()
