"""Fichas de autor iguales que el catálogo y fotos de Wikidata con más pruebas de identidad (23/12, «autores homogéneos»).

La ficha de autor pintaba su propia lista (list_book, ul.catalogue-author-books): sin precio por formato, valoración,
géneros, sinopsis, insignias ni botón de compartir. Ahora usa la misma tarjeta (book_card) y el mismo orden que el
catálogo. Y la búsqueda de foto prueba también el título sin el ruido de edición («nº 05», «Edición especial»).
Datos sintéticos: ningún libro ni autor real.
"""
import datetime as dt
import importlib.util
import inspect
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_autores_homogeneos', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec_e = importlib.util.spec_from_file_location('enrich_autores_homogeneos', ROOT / 'scripts/enrich-reading-authors.py')
enrich = importlib.util.module_from_spec(spec_e)
spec_e.loader.exec_module(enrich)
spec_a = importlib.util.spec_from_file_location('auditar_autores_homogeneos', ROOT / 'scripts/auditar_fichas_autor.py')
auditar = importlib.util.module_from_spec(spec_a)
spec_a.loader.exec_module(auditar)

AUTORA = {'slug': 'autora-sur', 'nombre': 'Autora Sur', 'tipo': 'bibliografico', 'descripcion': 'Autora de prueba.'}


def libro(i, fecha, **extra):
    return {'id': f'l{i}', 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': ['Autora Sur'], 'editorial': 'Sello Sur',
            'fecha_publicacion': fecha, 'fecha_actualizacion': '2026-12-01', 'portada_local': f'/assets/portadas/libro-{i}.webp',
            'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': f'Sinopsis del libro {i}.', **extra}


class FichaAutorComoCatalogoTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.AUTHOR_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)
        # Dos ediciones del mismo título (una obra, una tarjeta) y un próximo.
        self.books = [libro(1, '2024-03-01'), libro(2, '2025-06-01'), libro(3, '2025-06-01', titulo='Libro 2 (Edición especial)'),
                      libro(4, '2099-01-01')]

    def page(self):
        return builder.render_author(AUTORA, self.data, self.books, self.template, [AUTORA], '2026-12-23')

    def test_cada_obra_publicada_es_una_tarjeta_del_catalogo_en_su_orden(self):
        """02/01 (David): cada obra una vez, con sus ediciones dentro para elegir."""
        page = self.page()
        _, obras = builder.author_works(self.books, '2026-12-23')
        self.assertEqual([1 + len(demas) for _, demas in obras], [2, 1])
        cards = [builder.book_card(b, builder.categories(self.data, b), '2026-12-23', i > 1, [b, *demas] if demas else ())
                 for i, (b, demas) in enumerate(obras)]
        for card in cards:
            self.assertIn(card, page)
        self.assertEqual([page.index(c) for c in cards], sorted(page.index(c) for c in cards))
        self.assertIn(builder.book_card(self.books[3], [], '2026-12-23', False), page)  # el próximo, en su sección
        self.assertEqual(page.count('data-card="libro"'), 3)
        self.assertEqual(page.count('<summary>2 ediciones</summary>'), 1)
        desplegable = page.split('<details class="catalogue-card__ediciones">')[1].split('</details>')[0]
        for b in self.books[1:3]:  # también la que se enseña: se comparan todas juntas
            self.assertEqual(desplegable.count(f'href="{builder.url(b)}"'), 1)

    def test_la_reedicion_por_salir_no_esconde_la_que_se_vende(self):
        proximas, publicadas = builder.author_works([libro(1, '2024-03-01'), libro(2, '2099-01-01', titulo='Libro 1')], '2026-12-23')
        self.assertEqual(([b['id'] for b, _ in proximas], [b['id'] for b, _ in publicadas]), (['l2'], ['l1']))

    def test_las_ediciones_que_reconoce_la_ficha_de_libro_son_una_obra(self):
        """«Emma: 496 (Club Victoria)» y «Emma (Pocket)»: la ficha de libro ya las daba por la misma obra."""
        suelta, uno, dos = libro(3, '2024-01-01'), libro(1, '2024-03-01', titulo='Emma (Pocket)'), libro(2, '2025-01-01', titulo='Emma: 496 (Club Victoria)')
        with mock.patch.dict(builder.OTRAS_EDICIONES, {'l1': [dos], 'l2': [uno]}, clear=True):
            _, obras = builder.author_works([uno, dos, suelta], '2026-12-23')
        self.assertEqual(sorted(sorted(b['id'] for b in [x, *demas]) for x, demas in obras), [['l1', 'l2'], ['l3']])

    def test_manda_la_edicion_que_se_compra_en_espana(self):
        espana = libro(1, '2024-03-01', isbn13='9788408328834')
        mexico = libro(2, '2025-01-01', titulo='Libro 1', isbn13='9786073953238')
        _, obras = builder.author_works([espana, mexico], '2026-12-23')
        self.assertEqual([(b['id'], [x['id'] for x in demas]) for b, demas in obras], [('l1', ['l2'])])
        _, solo = builder.author_works([mexico], '2026-12-23')
        self.assertEqual([b['id'] for b, _ in solo], ['l2'])

    def test_el_formato_largo_no_se_come_la_editorial(self):
        self.assertEqual(builder.formato_corto({'edicion': 'Tapa dura sin sobrecubierta (cartoné) · Destino'}), 'Tapa dura')

    def test_el_comic_y_la_novela_son_obras_distintas(self):
        for aparte in ('Libro 1 (Cómic europeo)', 'Libro 1 (Cómic clásico)', 'Libro 1 (Cómic)', 'Libro 1 (la novela gráfica)', 'Libro 1: Novela Gráfica/ Graphic Novel'):
            _, obras = builder.author_works([libro(1, '2024-03-01'), libro(2, '2025-01-01', titulo=aparte)], '2026-12-23')
            self.assertEqual(len(obras), 2, aparte)

    def test_sin_la_lista_propia(self):
        page = self.page()
        for viejo in ('catalogue-list-book', 'catalogue-list-ficha', '<ul class="catalogue-author-books">', 'Otras ediciones'):
            self.assertNotIn(viejo, page)
        self.assertIn('<ul class="catalogue-grid" data-pagefind-ignore>', page)

    def test_un_solo_componente_y_el_mismo_orden(self):
        self.assertIn('card_grid(', inspect.getsource(builder.render_author))
        self.assertNotIn('list_book(', inspect.getsource(builder.render_author))
        self.assertIn('catalogue_order(', inspect.getsource(builder.hub_context))
        self.assertIn('catalogue_order(', inspect.getsource(builder.render_author))

    def test_el_auditor_lee_la_rejilla(self):
        facts = auditar.page_facts(self.page())
        # Primero «Próximas ediciones» y después los publicados, como en la página.
        self.assertEqual(facts.book_links, [builder.url(b) for b, _ in sum(builder.author_works(self.books, '2026-12-23'), [])])
        self.assertEqual(facts.dates, sorted(facts.dates, reverse=True))


TEXTO = {'slug': 'autora-sur', 'intro': 'Novelista de prueba.', 'biografia': 'Nació junto al mar.', 'fuentes': [{'url': 'https://ejemplo.invalid/', 'titulo': 'Ficha'}],
         'por_donde_empezar': [{'titulo': 'Libro 1', 'motivo': 'Es la entrada natural.'}, {'titulo': 'Libro perdido', 'motivo': 'Para seguir.'}],
         'obras': [{'titulo': 'Libro 1', 'anio': 2024}, {'titulo': 'Libro 2', 'anio': 2025}],
         'sagas': [{'nombre': 'La costa', 'libros': ['Libro 1', 'Libro 2', 'Libro perdido']}],
         'parecidos': [{'nombre': 'Autor Norte', 'motivo': 'Comparte el tono.'}],
         'faq': [{'pregunta': '¿En qué orden se leen los libros de Autora Sur?', 'respuesta': 'Se pueden leer sueltos.'}]}


class FichaAutorSinListasPlanasTest(unittest.TestCase):
    """David, 31/12: «diseño plano de Word» y «preguntas duplicadas». Sagas, por dónde empezar y parecidos llevan
    portada, y cada pregunta sale una vez."""
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        otro = {**AUTORA, 'slug': 'autor-norte', 'nombre': 'Autor Norte'}
        self.autores = [AUTORA, otro]
        self.books = [libro(1, '2024-03-01'), libro(2, '2025-06-01'), {**libro(3, '2025-01-01'), 'autores': ['Autor Norte']}]
        for patch in (mock.patch.dict(builder.AUTHOR_TEXTS, {'autora-sur': TEXTO}, clear=True),
                      mock.patch.object(builder, 'similar_authors', lambda *a, **k: []),
                      mock.patch.object(builder, 'amazon_destination', lambda b: 'https://www.amazon.es/dp/' + b['id']),
                      mock.patch.object(builder, 'image', lambda b, *a, **k: f'<img data-portada="{b["titulo"]}">')):
            patch.start()
            self.addCleanup(patch.stop)
        self.page = builder.render_author(AUTORA, self.data, self.books, self.template, self.autores, '2026-12-23')

    def trozo(self, desde, hasta):
        return self.page[self.page.index(desde):].split(hasta, 1)[0]

    def test_empezar_y_parecidos_con_portada_y_motivo(self):
        for ancla, cierre, n in (('id="empezar"', '</ol>', 2), ('id="parecidos"', '</ul>', 1)):
            bloque = self.trozo(ancla, cierre)
            self.assertEqual((bloque.count('<li>'), bloque.count('data-portada='), bloque.count('<p>')), (n, n, n), bloque)
        # No está entre los del cálculo de hoy (similar_authors, vacío aquí) y sale igual: tiene ficha.
        self.assertIn('data-portada="Libro 3"', self.trozo('id="parecidos"', '</ul>'))

    def test_cada_saga_es_una_fila_de_portadas_con_lo_que_falta(self):
        bloque = self.trozo('<div id="sagas">', 'id="parecidos"')
        self.assertIn('data-related-carousel', bloque)
        for titulo in TEXTO['sagas'][0]['libros']:
            self.assertIn(f'data-portada="{titulo}"', bloque)

    def test_cada_pregunta_una_vez_y_el_orden_dentro_de_la_suya(self):
        preguntas = re.findall(r'<summary[^>]*>(¿.*?)</summary>', self.page)
        self.assertEqual(len(preguntas), len(set(preguntas)))
        self.assertEqual(sum('orden' in q for q in preguntas), 1, preguntas)
        self.assertEqual(self.page.count('id="obras"'), 1)
        self.assertLess(self.page.index('id="author-faq"'), self.page.index('id="obras"'))
        # Plegada no se veía: la pestaña y el enlace de la lista la abren (el navegador despliega el <details> que
        # contiene el ancla; si la lleva el propio <details>, no: visto en Edge el 02/01).
        self.assertIn('<a href="#orden">En orden</a>', self.trozo('<nav class="bk-pestanas"', '</nav>'))
        self.assertIn('<a href="#orden">Ver los libros de Autora Sur en orden de publicación</a>', self.page)
        self.assertIn('id="orden"', self.trozo('<details id="obras"', '</details>').split('</summary>')[1])

    def test_la_biografia_va_entera_en_la_cabecera(self):
        """David, 01/01: ni caja plegada aparte, ni «Fuentes… Revisado», ni enlaces que se llevan al lector."""
        texto = self.trozo('<div class="bk-texto">', '</article>')
        self.assertIn('<h2 id="biografia" class="sr-only">Biografía de Autora Sur</h2>', texto)
        self.assertIn('<p>Novelista de prueba.</p><p>Nació junto al mar.</p>', texto)
        for fuera in ('bk-biografia', 'Fuentes:', 'Revisado', 'Más sobre Autora Sur'):
            self.assertNotIn(fuera, self.page)

    def test_caja_de_compra_primero_que_libro_comprar(self):
        caja = self.trozo('<div class="bk-compra"', '<div class="bk-texto">')
        orden = [caja.index(x) for x in ('catalogue-start-card', 'catalogue-milestones', 'Autora Sur (otra pestaña)')]
        self.assertEqual(orden, sorted(orden))
        self.assertIn('data-portada="Libro 2"', caja[orden[1]:])

    def test_las_sagas_antes_que_las_tarjetas_y_la_pregunta_larga_al_final(self):
        self.assertLess(self.page.index('<div id="sagas">'), self.page.index('id="author-books"'))
        pestanas = self.trozo('<nav class="bk-pestanas"', '</nav>')
        self.assertLess(pestanas.index('href="#sagas"'), pestanas.index('href="#author-books"'))
        self.assertLess(self.page.index('id="author-context"'), self.page.index('bk-larga'))


class ClavesDeTituloTest(unittest.TestCase):
    def test_sin_ruido_de_edicion_se_anade_la_clave_limpia(self):
        casos = {'Saga del Faro nº 05': 'saga del faro', 'El jardín de cobre. Volumen II': 'el jardin de cobre',
                 'Mareas de sal. Edición especial': 'mareas de sal', 'Canción del páramo 3': 'cancion del paramo',
                 'Cuentos del faro (2.ª edición)': 'cuentos del faro', 'Estrella menor nº 04/07': 'estrella menor'}
        for titulo, limpia in casos.items():
            with self.subTest(titulo=titulo):
                self.assertIn(limpia, enrich.title_keys([titulo]))

    def test_la_clave_original_se_conserva_y_lo_corto_no_vale(self):
        self.assertIn('ciudad 451', enrich.title_keys(['Ciudad 451']))
        self.assertEqual(enrich.title_keys(['Mar 2']), set())  # «mar» no prueba nada

    def test_una_mencion_del_titulo_limpio_prueba_la_identidad(self):
        entity = {'id': 'Q1', 'sitelinks': {'eswiki': {'title': 'Autora Sur'}}}
        texto = lambda lang, article, keys: 'saga del faro' in keys  # noqa: E731 - su artículo cita «Saga del faro»
        with mock.patch.object(enrich, 'mentions', side_effect=texto), mock.patch.object(enrich, 'works', return_value=set()):
            self.assertTrue(enrich.same_person(entity, ['Saga del Faro nº 05']))
            self.assertFalse(enrich.same_person(entity, ['Otra historia distinta nº 05']))

    def test_los_ya_buscados_se_vuelven_a_mirar(self):
        autor = {'slug': 'autora-sur', 'nombre': 'Autora Sur'}
        viejo = {'qid': 'Q1', 'ids': [], 'descripcion': enrich.DESCRIPCION, 'fotos': enrich.PHOTO_SEARCH - 1}
        self.assertTrue(enrich.unfinished(autor, viejo, True, dt.date(2026, 12, 23)))
        self.assertFalse(enrich.unfinished(autor, {**viejo, 'fotos': enrich.PHOTO_SEARCH}, True, dt.date(2026, 12, 23)))


if __name__ == '__main__':
    unittest.main()
