"""Vistas del catálogo (Kindle y Audiolibros, 20/12; Películas y Música, 28/12): son el catálogo con una casilla
marcada y URL propia, no una lista aparte. Mismas tarjetas que el catálogo, solo los libros de esa casilla, botones
de la barra que filtran igual que la casilla, y una cabecera con la prueba gratis y la compra directa; cada enlace a
Amazon lleva el tag de afiliado y rel sponsored."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
spec = importlib.util.spec_from_file_location('catalogue_builder_formats_pages', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

AMAZON_TAG = re.compile(r'<a [^>]*href="https://www\.amazon\.es/[^"]*"[^>]*>')

BUSQUEDA_GENERICA = re.compile(r'amazon\.es/s\?(?!k=97[89]\d{10}(?:&|"))')

def libro_de(tarjeta):
    """El id del libro de una tarjeta: el contrato nombra al libro que falla y la carga aparta solo ese."""
    return re.search(r'data-book-id="([^"]*)"', tarjeta)[1]


def ficha_de_la_obra(tarjeta, f):
    """En la vista Películas, la película o serie que no está en Prime Video enlaza a «Reparto y datos» de su ficha (#3649):
    no hay nada que vender. Solo vale en esa vista; en Música siempre hay disco."""
    return f == f'pantalla:{builder.extras_amazon.EN_PANTALLA}' and bool(re.search(
        rf'data-cell-view="{f}"><a class="catalogue-format" href="/recomendaciones/libros/[^"/]+/#en-la-pantalla" data-obra="[^"]+"', tarjeta))


class CeldasTest(unittest.TestCase):
    def test_el_ahorro_frente_al_papel_se_ve_y_no_exagera(self):
        """LETIZIA (28/12, David): 11,39 € en Kindle frente a 22,70 € en papel y la tarjeta no lo decía."""
        def libro(ebook):
            return {'id': 'x', 'titulo': 'Libro de prueba', 'formatos_compra': [
                {'formato': 'tapa_dura', 'precio_centimos': 2270, 'fecha_verificacion': '2026-12-27', 'url': 'https://www.amazon.es/dp/8467084103?tag=davidporto-21'},
                {'formato': 'ebook', 'precio_centimos': ebook, 'fecha_verificacion': '2026-12-27', 'url': 'https://www.amazon.es/dp/B0BBBBBBBB?tag=davidporto-21'}]}
        texto = lambda b: re.sub(r'<[^>]+>', '', builder.format_box(b, compact=True, anchor='2026-12-28'))  # noqa: E731
        self.assertRegex(texto(libro(1139)), r'-50\s?% que en papel')
        self.assertNotIn('que en papel', texto(libro(2200)))  # un 3 % no es una rebaja que anunciar

    def test_el_mismo_kindle_sale_una_vez_en_su_filtro(self):
        """28/12: «Quizá sí quiero» salía dos veces en Kindle, por la edición normal y por la limitada."""
        def libro(i, titulo, asin, **otros):
            return {'id': i, 'titulo': titulo, 'autores': ['Autora'], 'isbn13': i, 'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2026-01-01',
                    'fecha_actualizacion': '2026-12-27', **otros,
                    'formatos_compra': [{'formato': 'ebook', 'precio_centimos': 799, 'fecha_verificacion': '2026-12-27', 'url': f'https://www.amazon.es/dp/{asin}?tag=davidporto-21'}]}
        libros = [libro('9786073948531', 'Libro', 'B0AAAAAAAA'), libro('9788432251993', 'Libro (edición limitada)', 'B0AAAAAAAA'),
                  libro('9788432251436', 'Libro de siempre', 'B0AAAAAAAA'), libro('9788432200000', 'Otro', 'B0BBBBBBBB')]
        self.assertEqual(builder.digitales_repetidos(libros), {'9786073948531': {'ebook'}, '9788432251993': {'ebook'}})
        self.addCleanup(builder.DIGITAL_REPETIDO.clear)
        builder.DIGITAL_REPETIDO.update(builder.digitales_repetidos(libros))
        self.assertEqual([b['id'] for b in builder.format_page_books(libros, 'ebook')], ['9788432251436', '9788432200000'])
        self.assertEqual(builder.book_formats(libros[0]), {'tapa-blanda'})  # en papel sigue saliendo
        # Una edición que aún no ha salido no se queda la casilla: escondería el Kindle que ya se vende.
        futura = {**libro('9788432299999', 'Futura', 'B0AAAAAAAA'), 'fecha_publicacion': '', 'anio_publicacion': 2099, 'formato_edicion': 'ebook'}
        self.assertIn('9788432299999', builder.digitales_repetidos([*libros, futura]))

    def test_dos_ediciones_de_la_misma_obra_se_distinguen_y_se_enlazan(self):
        """31/12, David: «¿tenemos libros duplicados?». El Principito salía dos veces con la misma portada y nada decía cuál era cuál."""
        def libro(i, titulo, formato, paginas=96, autores=('Autora',), sinopsis='Un farero guarda durante años el secreto de la isla'):
            return {'id': i, 'slug': i, 'titulo': titulo, 'autores': list(autores), 'isbn13': i, 'editorial': 'Sello', 'edicion': formato + ' · Sello',
                    'numero_paginas': paginas, 'fecha_publicacion': '2008-01-18', 'portada_local': '/x.jpg', 'portada_ancho': 300, 'portada_alto': 450, 'pagina_publicada': True,
                    'sinopsis_completa': sinopsis}
        libros = [libro('1', 'El faro (T)', 'Tapa dura'), libro('2', 'El faro (edición original con las acuarelas del autor)', 'Tapa blanda'),
                  libro('3', 'El faro', 'Tapa dura', 300), libro('4', 'El faro', 'Tapa dura', autores=('Otra',)), libro('5', 'La costa', 'Tapa dura'),
                  libro('6', 'Tina: Planes geniales', 'Tapa dura', sinopsis='Tina prepara varios planes geniales para el verano'),
                  libro('7', 'Tina: Mega aventura', 'Tapa dura', sinopsis='Tina prepara otra excursión nocturna hasta la montaña'),
                  libro('8', 'Kiba núm. 5', 'Tapa dura'), libro('9', 'Kiba núm. 6', 'Tapa dura'),
                  libro('10', 'Brujas: La blanca - Edición limitada: La blanca', 'Tapa dura', sinopsis='Una bruja huye de la ciudad con su cazador'),
                  libro('11', 'Brujas: Los hijos - Edición limitada: Los hijos', 'Tapa dura', sinopsis='Ambos buscan aliados para una guerra contra Morgane')]
        with mock.patch.object(builder.portada_provisional, 'en_la_web', return_value=True):
            otras = builder.otras_ediciones(libros)
        self.assertEqual({i: [e['id'] for e in v] for i, v in otras.items()}, {'1': ['2'], '2': ['1']})  # ni la adaptación, ni otro autor, ni otro tomo
        self.addCleanup(builder.OTRAS_EDICIONES.clear)
        builder.OTRAS_EDICIONES.update(otras)
        self.assertIn('Tapa dura', builder.byline(libros[0]))
        self.assertNotIn('Tapa dura', builder.byline(libros[4]))
        fila = builder.editions_carousel(libros[0])
        self.assertIn('Tapa blanda · Sello · 2008', fila)
        self.assertIn(builder.url(libros[1]), fila)
        self.assertEqual(builder.editions_carousel(libros[4]), '')

    def test_el_ahorro_frente_al_papel_solo_usa_precios_vigentes(self):
        def oferta(formato, precio, dia):
            return {'formato': formato, 'precio_centimos': precio, 'fecha_verificacion': dia, 'url': 'https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21'}
        kindle = oferta('ebook', 1139, '2026-12-28')

        def ahorro(dia_papel, **mas):
            b = {'id': 'x', 'titulo': 'X', 'formatos_compra': [kindle, oferta('tapa-dura', 2270, dia_papel)], **mas}
            return builder.ahorro_papel(b, kindle, '2026-12-28')
        self.assertEqual(ahorro('2026-12-28'), 50)
        self.assertIsNone(ahorro('2026-11-01'))
        self.assertEqual(ahorro('2026-11-01', pvp_centimos=2000), 43)  # el precio de portada no caduca


class FormatPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)  # sin validate: no exige portadas locales
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.ctx = builder.hub_context(cls.data, cls.books)
        cls.hub = builder.render_hub(cls.data, cls.books, cls.template, 1, cls.ctx)
        cls.pages = {f: builder.render_hub(cls.data, cls.books, cls.template, 1, cls.ctx, f) for f in builder.FORMAT_PAGES}

    def root(self, html):
        return re.search(r'<main [^>]*data-reading-catalogue[^>]*>', html)[0]

    def test_view_is_the_catalogue_filtered_by_format(self):
        for f, meta in builder.FORMAT_PAGES.items():
            html = self.pages[f]
            self.assertIn('<link rel="canonical" href="' + builder.SITE + meta['url'] + '">', html)
            self.assertEqual(html.count('<h1'), 1)
            self.assertIn('<h1>' + meta['heading'] + '</h1>', html)
            root = self.root(html)
            self.assertIn(f'data-format-mode="{f}"', root)
            self.assertIn(f'data-catalogue-format-page="{f}"', root)
            self.assertIn(f'data-catalogue-page-count="{self.ctx["page_count"]}"', root)
            # Mismo índice y versión que el catálogo: el JS hidrata con los mismos datos y filtra igual.
            self.assertIn(f'data-catalogue-version="{self.ctx["version"]}"', root)
            self.assertIn(f'data-catalogue-total="{len(self.ctx["books"])}"', root)
            # La casilla de la vista llega marcada; las demás, de cualquier filtro, no.
            faceta, valor = builder.view_facet(f)
            self.assertIn(f'id="{builder.ID_CASILLA}{faceta}={valor}" name="{faceta}" value="{valor}" data-facet="{faceta}" checked>', html)
            self.assertEqual(len(re.findall(r'data-facet="[^"]*" checked', html)), 1)
            # Solo libros de esa casilla, en el orden del catálogo y con las mismas tarjetas.
            ids = re.findall(r'<li class="catalogue-card" [^>]*data-book-id="([^"]+)"', html)
            expected = [b['id'] for b in builder.format_page_books(self.ctx['books'], f)][:builder.CATALOGUE_PAGE_SIZE]
            self.assertEqual(ids, expected)
            for formats in re.findall(r'<li class="catalogue-card" [^>]*data-formats="([^"]*)"', html) if faceta == 'formato' else []:
                self.assertIn(f, formats.split())
            self.assertNotIn('data-catalogue-static-pagination', html)
            nodes = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
            self.assertEqual(nodes[0]['@id'], builder.SITE + meta['url'])
            crumbs = next(n for n in nodes if n.get('@type') == 'BreadcrumbList')
            self.assertEqual(crumbs['itemListElement'][-1]['name'], meta['name'])

    def test_la_tarjeta_sale_ya_con_el_boton_de_su_vista(self):
        """28/12: la página decía «Comprar en Amazon» y llevaba al papel hasta que arrancaba el JS (2-5 s en un móvil)."""
        fallos = {}
        for f, meta in builder.FORMAT_PAGES.items():
            tarjetas = re.findall(r'<li class="catalogue-card" .*?class="catalogue-buy-link catalogue-card__buy".*?</a>', self.pages[f], re.S)
            self.assertTrue(tarjetas, f)
            for t in tarjetas:
                if ficha_de_la_obra(t, f):
                    # Película sin Prime Video (#3649): solo enlaza a su ficha; portada, título y botón siguen vendiendo el libro.
                    if 'data-base-href' in t or not re.search(r'class="catalogue-buy-link catalogue-card__buy" href="https://www\.amazon\.es/[^"]*tag=davidporto-21', t):
                        fallos[libro_de(t)] = f'{f}: sin Prime Video, la tarjeta debe seguir vendiendo el libro'
                    continue
                boton = re.search(r'<a class="catalogue-buy-link catalogue-card__buy" href="([^"]*)" data-base-href="([^"]*)" data-base-label="(Comprar en Amazon: [^"]*)" data-base-text="Comprar en Amazon"[^>]*aria-label="([^"]*)"[^>]*>([^<]*) <', t)
                titulo = re.search(r'<h3><a href="([^"]*)" data-base-href=', t)  # el título, al mismo sitio
                if not (boton and boton[5] == meta['boton'] and boton[4].startswith(meta['boton'] + ': ')
                        and 'tag=davidporto-21' in boton[1] and titulo and titulo[1] == boton[1]):
                    fallos[libro_de(t)] = f'{f}: la tarjeta no sale con el botón y el destino de su vista'
        incumplen('botón de la vista', fallos)
        self.assertNotIn('data-base-href', self.hub)
        self.assertEqual({k: v.get('boton') for k, v in json.loads(builder.format_routes()).items() if k},
                         {f: m['boton'] for f, m in builder.FORMAT_PAGES.items()})  # el JS usa el mismo texto

    def test_peliculas_y_musica_solo_ofrecen_lo_que_se_puede_ver_u_oir(self):
        fallos = {}
        for f in (k for k in builder.FORMAT_PAGES if ':' in k):
            for t in re.findall(r'<li class="catalogue-card" .*?class="catalogue-buy-link', self.pages[f], re.S):
                if not re.search(rf'data-cell-view="{f}"[^>]*><a [^>]*data-ver-href="https://www\.amazon\.es/dp/[A-Z0-9]{{10}}\?tag=davidporto-21" data-obra="[^"]+"', t) \
                        and not ficha_de_la_obra(t, f):
                    fallos[libro_de(t)] = f'{f}: sin enlace directo a la obra'
        incumplen('vista de pantalla sin obra', fallos)

    def test_routes_buttons_and_intro_are_shared_by_hub_and_views(self):
        for html, current in [(self.hub, None)] + [(self.pages[f], f) for f in builder.FORMAT_PAGES]:
            routes = json.loads(builder.html.unescape(re.search(r'data-catalogue-format-routes="([^"]*)"', self.root(html))[1]))
            self.assertEqual(routes['']['url'], '/recomendaciones/')
            bar = re.search(r'<nav class="catalogue-views"[^>]*>(.*?)</nav>', html, re.S)[1]
            self.assertRegex(bar, r'<a href="#estado=todos" role="switch" aria-checked="false" data-catalogue-view="todos" data-catalogue-toggle')
            for f, meta in builder.FORMAT_PAGES.items():
                self.assertEqual(routes[f]['url'], meta['url'])
                # El botón pulsado sale de la vista (vuelve al catálogo completo); el otro entra en su formato.
                target = '/recomendaciones/' if f == current else meta['url']
                self.assertIn(f'href="{target}" role="button" aria-pressed="{"true" if f == current else "false"}" data-format-view="{f}"', bar)
                intro = re.search(rf'<div class="catalogue-aviso catalogue-aviso--[a-z]+" data-format-intro="{f}"( hidden)?>', html)
                self.assertEqual(bool(intro[1]), f != current)
            for gone in ('>Ya publicados<', '>Novedades<', '>Próximamente<', '>Todos<'):
                self.assertNotIn(gone, bar)

    def test_every_amazon_link_carries_tag_and_sponsored_rel(self):
        for f, html in self.pages.items():
            links = AMAZON_TAG.findall(html)
            self.assertTrue(links, f'{f}: sin enlaces a Amazon')
            for tag in links:
                self.assertIn('tag=davidporto-21', tag, tag[:160])
                self.assertIn('rel="sponsored', tag, tag[:160])
                self.assertIn('target="_blank"', tag)
                # Buscar por el ISBN exacto vale: es la tapa de esta edición sin precio comprobado (format_box). Prohibirlo
                # apartó un libro y aplazó 4.126 altas (26/12, carga 51978026376). La búsqueda genérica sigue prohibida.
                self.assertNotRegex(tag, BUSQUEDA_GENERICA)

    def test_solo_se_admite_buscar_por_el_isbn_exacto(self):
        self.assertNotRegex('href="https://www.amazon.es/s?k=9781919155074&amp;tag=davidporto-21"', BUSQUEDA_GENERICA)
        for mala in ('s?k=novela+negra&amp;tag=x', 's?i=stripbooks&amp;rh=n', 's?k=978191915507&amp;tag=x', 's?k=9781919155074+kindle'):
            self.assertRegex(f'href="https://www.amazon.es/{mala}"', BUSQUEDA_GENERICA)

    def test_intro_offers_trial_first_then_direct_purchase(self):
        kindle = re.search(r'data-format-intro="ebook">(.*?</a></div><a .*?</a>)</div>', self.pages['ebook'], re.S)[1]
        audio = re.search(r'data-format-intro="audiolibro">(.*?</a></div><a .*?</a>)</div>', self.pages['audiolibro'], re.S)[1]
        self.assertIn('/kindle-dbs/hz/signup?tag=davidporto-21', kindle)
        self.assertIn('data-gc="kindle-unlimited-prueba-vista"', kindle)
        self.assertRegex(audio, r'/hz/audible/mlp/mfpdp/[A-Z0-9]{10}\?actionCode=AMSTM1450129210001&amp;tag=davidporto-21')
        self.assertIn('Pruébalo gratis 30 días', audio)
        self.assertNotIn('30 días', kindle)  # la duración de Kindle la cambia Amazon
        self.assertIn('data-gc="audible-prueba-vista"', audio)
        self.assertIn('data-gc="telegram-canal-kindle"', kindle)
        self.assertIn('data-gc="telegram-canal-audiolibros"', audio)
        for block in (kindle, audio):
            # 27/12 (David): sin la línea «Publicidad · Enlace de afiliado…»; la renovación, en el nombre del botón, y la
            # afiliación, solo en el aviso legal y en la política, enlazados en el pie.
            self.assertNotIn('Publicidad', block)
            self.assertIn('comprarlos? Pulsa el precio', block)
            self.assertIn('se renueva de pago', block)
        for page in (self.hub, *self.pages.values()):
            self.assertNotIn('comisión', page)
            self.assertNotIn('son de afiliado', page)
        legal = (ROOT / 'aviso-legal.html').read_text(encoding='utf-8')
        for dato in ('Amazon', 'Viator', 'pasan a ser de pago', 'comisión'):
            self.assertIn(dato, legal)

    def test_cells_are_tagged_with_their_format_and_audio_keeps_the_purchase(self):
        offer = {'formato': 'audiolibro', 'precio_centimos': 1299, 'url': 'https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21'}
        book = {'id': 'x', 'titulo': 'Libro de prueba', 'formatos_compra': [offer,
                {'formato': 'ebook', 'precio_centimos': 599, 'url': 'https://www.amazon.es/dp/B0BBBBBBBB?tag=davidporto-21'}]}
        for compact in (True, False):
            box = builder.format_box(book, compact=compact)
            self.assertIn('<li data-cell-format="ebook">', box)
            self.assertIn('<li data-cell-format="audiolibro">', box)
            audio = re.search(r'<li data-cell-format="audiolibro">.*?</li>', box, re.S)[0]
            self.assertIn('12,99', audio)
            if compact:  # la casilla abre la prueba de Audible y guarda la compra para la vista Audiolibros
                self.assertIn('data-buy-href="https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21', audio)
                self.assertIn('data-buy-price="12,99', audio)
            else:  # en la ficha la casilla compra y la prueba tiene su propio botón (26/12)
                self.assertIn('href="https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21', audio)
                self.assertNotIn('/hz/audible/', audio)
                self.assertIn('data-gc="audible-prueba-casilla-ficha"', box)
        self.assertIn('id="formatos"', builder.format_box(book))

    def test_views_are_linked_from_llms_map_and_publish_lists(self):
        for name in ('scripts/ci_content_lane.py', 'scripts/publish-reading-refresh.py'):
            text = (ROOT / name).read_text(encoding='utf-8')
            for meta in builder.FORMAT_PAGES.values():
                self.assertIn(meta['url'].lstrip('/') + 'index.html', text, name)


if __name__ == '__main__':
    unittest.main()
