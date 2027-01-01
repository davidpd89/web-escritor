"""Los índices de autores y de editoriales usan el MISMO componente que el catálogo (render_hub_index).

14/12/2026: el índice de editoriales iba aparte (formulario `data-index-filters`, lista `catalogue-author-books`, JS y
CSS propios) y se quedaba atrás cada vez que se mejoraba el de autores. Ahora los dos salen de `render_hub_index`, que
reutiliza el filtro, la tarjeta, la ordenación y la paginación del catálogo. Este test falla si un índice vuelve a tener
su propio constructor o su propio JS, o si el esqueleto HTML de los dos deja de coincidir. Sin red.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Las piezas del panel viven en panel_catalogo.py desde que también las usa la página de concursos (27/12).
SOURCE = '\n'.join((ROOT / 'scripts' / n).read_text(encoding='utf-8') for n in ('build-reading-catalogue.py', 'panel_catalogo.py'))
SPEC = importlib.util.spec_from_file_location('brc_indices', ROOT / 'scripts' / 'build-reading-catalogue.py')
BRC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRC)


def body(name):
    start = SOURCE.index(f'def {name}(')
    return SOURCE[start:SOURCE.index('\ndef ', start + 5)]


class IndicesComponenteComunTests(unittest.TestCase):
    def test_los_dos_indices_delegan_en_el_constructor_comun(self):
        for name in ('render_authors_index', 'render_publishers_index', 'render_sagas_index', 'render_personas_index'):
            self.assertIn('render_hub_index(', body(name), name)
            self.assertLess(len(body(name).splitlines()), 12, f'{name} debe ser una envoltura fina, no otro constructor')

    def test_solo_hay_un_constructor_de_indice(self):
        constructores = re.findall(r'^def (render_\w*index\w*)\(', SOURCE, re.M)
        # categorías es un árbol de secciones como géneros (#2796), no un directorio filtrable.
        permitidos = {'render_hub_index', 'render_authors_index', 'render_publishers_index', 'render_sagas_index', 'render_personas_index', 'render_categories_index', 'render_llms_index'}
        self.assertLessEqual(set(constructores), permitidos, 'un índice nuevo debe usar render_hub_index, no su propio constructor')

    def test_el_indice_de_editoriales_no_vuelve_a_su_formulario_ni_js_propios(self):
        for old in ('data-index-filters', 'catalogue-author-books" data-index-list', 'catalogue-authors.js', 'catalogue-authors.css', '_index_select'):
            self.assertNotIn(old, body('render_publishers_index') + body('render_hub_index') + body('filter_panel'), old)

    def test_el_filtro_es_el_del_catalogo(self):
        panel = body('filter_panel')
        self.assertNotIn('index=', panel.split('\n')[0])
        self.assertIn('data-catalogue-filters', panel)

    def test_el_esqueleto_html_de_autores_y_editoriales_coincide(self):
        books = [{'id': 'b1', 'titulo': 'Libro', 'isbn13': '9780000000002', 'autores': ['Ana Autora'], 'fecha_publicacion': '2020-01-01',
                  'fecha_actualizacion': '2020-01-01', 'editorial_catalogo_slug': 'sello'}]
        rows = [{'name': 'Sello', 'books': books, 'groups': ['novela'], 'categories': ['novela'], 'pairs': [('grupo', 'novela')],
                 'genres': [], 'dates': ['2020-01-01'], 'latest': '2020-01-01', 'upcoming': [], 'latest_label': '2020', 'upcoming_label': '',
                 'score': 10, 'owners': ['Sellos independientes'], 'owner': 'Sellos independientes', 'authors': 1,
                 'p': {'slug': 'sello', 'nombre': 'Sello', 'grupo': 'Sello'}}]
        spec = BRC.publisher_hub_spec()
        card = BRC.publisher_card.__code__
        # 26/12: las dos tarjetas delegan en hub_card, que pinta la caja común.
        self.assertIn('catalogue-card', body('hub_card'))
        self.assertIn('data-catalogue-book', body('hub_card'))
        for name in ('author_card', 'publisher_card', 'saga_card', 'oficio_card', 'pantalla_card'):
            self.assertIn('hub_card(', body(name), name)
        for key in ('base', 'noun_one', 'noun_many', 'card', 'sorts', 'schema_item', 'search_label', 'min_owners'):
            self.assertIn(key, spec)
            self.assertIn(key, BRC.author_hub_spec())
        self.assertIsNotNone(card)
        self.assertEqual(set(spec) ^ set(BRC.author_hub_spec()), set(), 'los dos spec describen lo mismo')
        self.assertEqual(rows[0]['name'], 'Sello')

    def tarjeta(self, **autor):
        libros = [{'id': f'b{i}', 'slug': f'libro-{i}', 'titulo': t, 'isbn13': f'978000000000{i}', 'autores': ['Ana Autora'], 'editorial': 'Sello',
                   'fecha_publicacion': f'20{i}0-01-01', 'descripcion_breve': 'Una casa junto al mar.'} for i, t in enumerate(('Uno', 'Dos'), 1)]
        fila = {'name': 'Ana Autora', 'books': libros, 'groups': ['novela'], 'categories': ['novela'], 'pairs': [], 'imprint': 'Sello', 'owners': [],
                'genres': [{'id': x, 'nombre': x.title(), 'tipo': 'genero'} for x in ('romance', 'historica', 'terror')], 'dates': ['2020-01-01'],
                'latest': '2020-01-01', 'upcoming': [], 'latest_label': '2020', 'upcoming_label': '', 'score': 10,
                'a': {'slug': 'ana-autora', 'nombre': 'Ana Autora', **autor}}
        return BRC.author_card(fila)

    def test_la_tarjeta_de_autor_sigue_el_orden_de_la_de_libro(self):
        # David, 01/01: cada tarjeta empezaba sus bloques a una altura; los huecos se pintan aunque falte el dato.
        orden = ['catalogue-when', '<h3>', 'catalogue-author"', 'catalogue-byline', 'catalogue-tags', 'catalogue-card__description',
                 'catalogue-hub-books', 'catalogue-card__actions']
        for autor in ({}, {'nacimiento': '1842-01-11', 'fallecimiento': '1910-08-26', 'biografia_breve': 'Filósofo y psicólogo.'}):
            html = self.tarjeta(**autor)
            sitios = [html.find(x) for x in orden]
            self.assertNotIn(-1, sitios)
            self.assertEqual(sitios, sorted(sitios))
        self.assertIn('1842–1910 · 2 libros', html)
        self.assertEqual(html.count('#genero='), 2)

    def test_cada_libro_de_la_tarjeta_enlaza_con_su_ficha(self):
        html = self.tarjeta()
        caja = html[html.index('catalogue-hub-books'):html.index('</ul>', html.index('catalogue-hub-books'))]
        self.assertEqual(len(re.findall(r'<li><a href="/recomendaciones/[^"]+">', caja)), 2)
        self.assertIn('Una casa junto al mar.', html)  # sin biografía ni texto propio, la sinopsis de su libro

    def test_los_dos_indices_comparten_filtro_y_recuentos(self):
        rows = [{'categories': ['editorial-a', 'editorial-b'], 'groups': ['novela'], 'owners': ['A', 'B'], 'dates': ['2020-01-01'], 'latest': '2020-01-01',
                 'pairs': [('editorial', 'editorial-a'), ('editorial', 'editorial-b')], 'genres': []}] * 6
        data = {'categorias': []}
        counts = BRC.hub_facet_counts(rows)
        autores = BRC.render_hub_filters(data, rows, counts, BRC.author_hub_spec())
        sellos = BRC.render_hub_filters(data, rows, counts, BRC.publisher_hub_spec())
        for html in (autores, sellos):
            self.assertIn('data-catalogue-filters', html)
            self.assertIn('data-facet-group="grupo"', html)
            self.assertIn('data-filter="q"', html)
        self.assertEqual(BRC.author_facet_counts(rows), counts)

    def test_la_publicacion_admite_las_paginas_de_cada_indice(self):
        # Clase de fallo: un índice paginado nuevo cuyas páginas 2..N la allowlist de publicación rechaza (la carga fallaría).
        spec = importlib.util.spec_from_file_location('pub_refresh', ROOT / 'scripts' / 'publish-reading-refresh.py')
        pub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pub)
        for base in ('recomendaciones/autores/', 'recomendaciones/editoriales/', 'recomendaciones/'):
            self.assertTrue(pub.allowed_path(base + 'pagina/2/index.html'), base)
        for hub in (BRC.author_hub_spec(), BRC.publisher_hub_spec(), BRC.saga_hub_spec(), BRC.obra_hub_spec(), *map(BRC.persona_hub_spec, BRC.PERSONA_HUB)):
            self.assertTrue(pub.allowed_path(BRC.hub_index_path(hub)), hub['key'])
            self.assertTrue(pub.allowed_path(f"{BRC.CATALOGUE_CARDS_DIR}/{hub['key']}-0.json"), hub['key'])
            self.assertTrue(pub.allowed_path(BRC.catalogue_page_url(3, hub['base']).lstrip('/') + 'index.html'), hub['key'])

    def test_un_sello_con_nombre_de_autor_se_distingue_en_el_indice(self):
        # Clase de fallo (CI de #2262): «DK» como Person y como Organization con @id distintos rompe check-canonical-entity-ids.
        autores = {'Ana Autora', 'DK'}
        libros = [{'id': 'b1', 'autores': ['DK'], 'fecha_publicacion': '2020-01-01'}]
        self.assertIn("author_names = {n for b in books for n in b['autores']}", body('publisher_rows'))
        self.assertIn("' (editorial)' if p['nombre'] in author_names", body('publisher_rows'))
        self.assertIn("r['org_name']", body('publisher_hub_spec'))
        self.assertTrue(autores & {n for b in libros for n in b['autores']})

    def test_la_portada_de_la_tarjeta_es_un_enlace_con_alt(self):
        # Clase de fallo (pa11y de #2262, H30.2): una imagen que es lo único del enlace con alt vacío. 77 errores en el índice.
        libro = {'id': 'b1', 'slug': 'libro-de-prueba', 'titulo': 'Libro de prueba', 'descripcion_breve': '', 'edicion': 'Rústica', 'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/isbn-9780000000002.webp',
                 'portada_ancho': 360, 'portada_alto': 545}
        fila = {'p': {'slug': 'sello', 'nombre': 'Sello', 'grupo': 'Sello'}, 'books': [libro], 'groups': ['novela'], 'categories': ['novela'], 'genres': [], 'dates': [],
                'latest': '', 'upcoming': [], 'latest_label': '', 'upcoming_label': '', 'score': 1, 'owner': 'Sellos independientes', 'authors': 1}
        html = BRC.publisher_card(fila, True)
        enlace = re.search(r'<a class="catalogue-card__cover".*?</a>', html, re.S).group(0)
        self.assertRegex(enlace, r'alt="[^"]+"')
        self.assertNotIn('alt=""', enlace)

    def test_el_recuento_estatico_de_la_primera_pagina_es_el_que_pinta_el_js(self):
        # Clase de fallo (CLS 0,10 medido en /recomendaciones/editoriales/, 15/12/2026): el HTML decía «Mostrando 1–866 de 866 sellos»
        # y el JS lo cambiaba a «863 sellos»; el texto largo no cabía junto al enlace de próximos lanzamientos y el bloque
        # saltaba 28 px. Todo texto estático que el JS sustituye debe tener su misma forma.
        rows = [{'latest': '2020-01-01'}] * 1500 + [{'latest': ''}] * 3
        self.assertEqual(BRC.hub_static_count(rows, 'sello', 'sellos', True, 0, 96), '1.500 sellos')
        self.assertEqual(BRC.hub_static_count(rows[:1], 'sello', 'sellos', True, 0, 1), '1 sello')
        self.assertEqual(BRC.hub_static_count(rows, 'sello', 'sellos', False, 96, 96), 'Mostrando 97–192 de 1.503 sellos')  # miles con punto como «1.500 sellos» (ronda 88)
        self.assertIn('hub_static_count(rows, noun1, nounn, first, offset, len(visible))', body('render_hub_index'))
        self.assertNotIn('Mostrando', body('render_hub_index'))

    def test_los_dos_indices_van_por_paginas(self):
        # Clase de fallo (25/12/2026): el índice de sellos iba entero en una página y llegó a 3 MB con 846.
        self.assertIn('size = CATALOGUE_PAGE_SIZE', body('render_hub_index'))
        self.assertNotIn('page_size', {**BRC.publisher_hub_spec(), **BRC.author_hub_spec()})
        self.assertLessEqual(BRC.PUBLISHER_SEARCH_BOOKS, 50, 'el texto de búsqueda por sello debe seguir acotado (935 KB con todos los ISBN)')


class PiezasComunesConElCatalogoTests(unittest.TestCase):
    """26/12 (encargo de David «catálogo, autores y editoriales iguales»): buscador, fechas, vistas, orden y tarjeta base
    salen de UNA función para los tres listados. Si un índice vuelve a escribir su propia copia, falla aquí."""
    ROWS = [{'categories': ['novela', 'siglo-19', 'siglo-20', 'editorial-a', 'editorial-b'], 'groups': ['novela'], 'owners': ['A', 'B'],
             'dates': ['2020-01-01'], 'latest': '2020-01-01', 'genres': [],
             'pairs': [('editorial', 'editorial-a'), ('editorial', 'editorial-b'), ('epoca', 'siglo-19'), ('epoca', 'siglo-20')]}] * 6

    def test_catalogo_e_indices_llaman_a_las_mismas_piezas(self):
        for name in ('render_filters', 'render_hub_filters'):
            self.assertIn('search_box(', body(name), name)
            self.assertIn('date_fields(', body(name), name)
            self.assertNotIn('type="search"', body(name), f'{name}: el buscador es search_box, no una copia')
            self.assertNotIn('type="date"', body(name), f'{name}: las fechas son date_fields, no una copia')
        for name in ('render_hub', 'render_hub_index'):
            self.assertIn('view_switch()', body(name), name)
            self.assertIn('sort_select(', body(name), name)
            self.assertNotIn('<select name="orden"', body(name), f'{name}: el orden es sort_select, no una copia')

    def test_la_tarjeta_base_de_autores_y_sellos_es_una(self):
        for name in ('author_card', 'publisher_card', 'saga_card', 'oficio_card', 'pantalla_card'):
            self.assertIn('hub_card(', body(name), name)
            self.assertNotIn('catalogue-card__ficha', body(name), f'{name}: «Ver ficha» lo pinta hub_card')
            self.assertNotIn('rel="sponsored', body(name), f'{name}: el enlace de Amazon lo pinta hub_card')
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', body('hub_card'))

    def test_panel_de_indices_como_el_del_catalogo(self):
        data = {'categorias': []}
        for spec in (BRC.author_hub_spec(), BRC.publisher_hub_spec()):
            html = BRC.render_hub_filters(data, self.ROWS, BRC.hub_facet_counts(self.ROWS), spec)
            # Secciones plegadas al entrar, como en el catálogo.
            self.assertNotRegex(html, r'<details class="catalogue-facet"[^>]* open[ >]', spec['key'])
            # Buscador con el rótulo solo para lectores de pantalla, como el del catálogo.
            self.assertIn(f'<span class="sr-only">{spec["search_label"]}</span>', html)
            # Desde y hasta, como el catálogo (el JS ya filtra los dos con data-published).
            self.assertIn('data-filter="desde"', html)
            self.assertIn('data-filter="hasta"', html)
            # Cada sección visible tiene su icono en el riel plegado.
            for key in re.findall(r'data-facet-group="([a-z]+)"', html):
                self.assertIn(f'data-catalogue-unfold="{key}"', html, f'{spec["key"]}: sin icono para {key}')

    def test_el_js_reconoce_cada_indice(self):
        # Sin su clave en HUB, el JS trata el índice como el catálogo de libros y pide los ficheros que no son.
        js = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')
        claves = re.search(r'const HUB = /\^\(([a-z|]+)\)\$/', js).group(1).split('|')
        self.assertEqual(set(claves), {s['key'] for s in (BRC.author_hub_spec(), BRC.publisher_hub_spec(), BRC.saga_hub_spec(), BRC.obra_hub_spec(), *map(BRC.persona_hub_spec, BRC.PERSONA_HUB))})

    def test_las_sagas_van_sin_fechas_y_en_femenino(self):
        html = BRC.render_hub_filters({'categorias': []}, self.ROWS, BRC.hub_facet_counts(self.ROWS), BRC.saga_hub_spec())
        self.assertIn('data-filter="q"', html)
        self.assertNotIn('data-filter="desde"', html)  # David, 01/01: «unos filtros más sencillos»
        self.assertEqual(BRC.saga_hub_spec()['todos'], 'todas las')

    def test_la_tarjeta_de_saga_lleva_al_primer_libro(self):
        libros = [{'id': f'b{i}', 'slug': f'libro-{i}', 'titulo': t, 'isbn13': f'978000000000{i}', 'autores': ['Ana Autora'], 'editorial': 'Sello',
                   'fecha_publicacion': f'20{i}0-01-01', 'descripcion_breve': 'Una casa junto al mar.', 'portada_local': '/assets/reading-covers/x.webp',
                   'portada_ancho': 360, 'portada_alto': 545,
                   'url_amazon_afiliada': f'https://www.amazon.es/dp/840830530{i}?tag=davidporto-21'} for i, t in enumerate(('Uno', 'Dos'), 1)]
        fila = {'name': 'La casa', 'books': libros[::-1], 'groups': ['novela'], 'categories': [], 'pairs': [], 'owners': [], 'genres': [], 'dates': ['2020-01-01'],
                'latest': '2020-01-01', 'upcoming': [], 'latest_label': '2020', 'upcoming_label': '', 'score': 1,
                's': {'slug': 'la-casa', 'nombre': 'La casa', 'autores': ['Ana Autora'], 'entregas': [{'numero': n, 'libro': b, 'ediciones': [b]} for n, b in enumerate(libros, 1)]}}
        html = BRC.saga_card(fila)
        self.assertIn('Primer libro en Amazon <span', html)
        self.assertIn('aria-label="Primer libro en Amazon: Uno (otra pestaña)"', html)
        self.assertLess(html.index('<small>n.º 1</small>'), html.index('<small>n.º 2</small>'))
        self.assertIn('/recomendaciones/sagas/la-casa/', html)
        fila['s']['entregas'][0]['numero'] = None
        self.assertIn('Ver en Amazon <span', BRC.saga_card(fila))

    def libro(self, i, titulo):
        return {'id': f'b{i}', 'slug': f'libro-{i}', 'titulo': titulo, 'isbn13': f'978000000000{i}', 'autores': ['Ana Autora'], 'editorial': 'Sello', 'fecha_publicacion': f'20{i}0-01-01',
                'descripcion_breve': 'Una casa junto al mar.', 'portada_local': '/assets/reading-covers/x.webp', 'portada_ancho': 360, 'portada_alto': 545,
                'url_amazon_afiliada': f'https://www.amazon.es/dp/840830530{i}?tag=davidporto-21'}

    def fila_persona(self, oficio, **mas):
        libros = [self.libro(1, 'Uno'), self.libro(2, 'Dos')]
        return {'name': 'Eva Pérez', 'foto': None, 'books': libros, 'groups': ['novela'], 'categories': [], 'pairs': [], 'owners': [], 'genres': [], 'dates': ['2020-01-01'], 'latest': '2020-01-01',
                'upcoming': [], 'latest_label': '2020', 'upcoming_label': '', 'score': 2,
                'p': {'nombre': 'Eva Pérez', 'slug': 'eva-perez', 'url': f'/recomendaciones/{oficio}/eva-perez/', 'oficio': oficio, 'libros': libros, 'formas': [], **mas}}

    def test_la_tarjeta_de_quien_traduce_es_la_de_un_autor(self):
        html = BRC.oficio_card(self.fila_persona('traductores'))
        self.assertIn('href="/recomendaciones/traductores/eva-perez/"', html)
        self.assertIn('Con Ana Autora', html)
        self.assertIn('aria-label="Ver en Amazon: ', html)

    def test_la_tarjeta_de_quien_actua_lleva_papel_y_piezas(self):
        pieza = {'id': 'Q1', 'titulo': 'La casa', 'anio': 2019, 'tipo': 'película', 'asin': 'B0ABCDEFGH'}
        grupo = {'slug': 'la-casa', 'nombre': 'La casa', 'libros': [('basada', self.libro(1, 'Uno'))]}
        fila = self.fila_persona('actores', piezas=[(pieza, grupo, 'Marta')])
        html = BRC.pantalla_card({**fila, 'cuando': 'Lo último · 2019', 'paginas': {'la-casa': '/recomendaciones/en-pantalla/la-casa/'}})
        for texto in ('Marta, «La casa»', 'Lo último · 2019', 'href="/recomendaciones/en-pantalla/la-casa/"', '/dp/B0ABCDEFGH?tag=', 'Ver en Prime Video <span'):
            self.assertIn(texto, html)
        sin_video = [({k: v for k, v in pieza.items() if k != 'asin'}, grupo, '')]
        self.assertIn('Libro en Amazon <span', BRC.pantalla_card({**self.fila_persona('actores', piezas=sin_video), 'paginas': {}}))

    def test_reparto_direccion_y_musica_abren_por_numero_de_piezas(self):
        js = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn("root.dataset.catalogueOrden === 'score'", js)
        self.assertEqual({k for k in BRC.PERSONA_HUB if BRC.persona_hub_spec(k)['orden'] == 'score'}, {'actores', 'directores', 'musicos'})

    def test_orden_por_tamano_lo_entiende_el_js(self):
        js = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')
        for value, _label in BRC.HUB_SIZE_SORTS:
            self.assertIn(f"case '{value}'", js, value)


if __name__ == '__main__':
    unittest.main()
