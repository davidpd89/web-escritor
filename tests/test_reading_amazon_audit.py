import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_amazon_market import audit_book, apply_audit, page_rating, page_synopsis  # noqa: E402
from test_reading_amazon_market import BOOK, SWATCH_PAGE, COVER_PAGE  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
PAGE = '<span id="productTitle"> Coraline (Edición en español) </span>' + SWATCH_PAGE + COVER_PAGE
# Bloque de valoraciones de una ficha de amazon.es (atributos y orden como los sirve la página).
STARS = ('<div id="averageCustomerReviews" data-asin="8498382378"><span class="a-declarative">'
         '<span id="acrPopover" class="reviewCountTextLinkedHistogram noUnderline" title="4,6 de 5 estrellas">'
         '<a href="#customerReviews"><span class="a-size-base a-color-base"> 4,6 </span>'
         '<i class="a-icon a-icon-star a-star-4-5"><span class="a-icon-alt">4,6 de 5 estrellas</span></i></a></span>'
         '<a id="acrCustomerReviewLink" href="#customerReviews">'
         '<span id="acrCustomerReviewText" aria-label="12.345 valoraciones" class="a-size-base">(12.345)</span></a></div>')


# Bloque de descripción tal como lo sirve amazon.es (16/11, ficha 8408331140), recortado.
DESCRIPTION = ('<div id="bookDescription_feature_div" class="celwidget" data-feature-name="bookDescription">'
               '<div data-a-expander-name="book_description_expander" class="a-expander-collapsed-height a-row">'
               '<div data-expanded="false" class="a-expander-content a-expander-partial-collapse-content">'
               '<p><span>Dicen que las princesas son elegantes, encantadoras y un poquito m&aacute;gicas. '
               'Mora Florentina de Florent&iacute;a no es ninguna de esas cosas.</span></p>'
               '<p><span>Es hija del hada m&aacute;s poderosa del reino, pero no tiene ni un solo poder.</span></p></div>'
               '<div class="a-expander-header a-expander-partial-collapse-header"><a data-action="a-expander-toggle">'
               'Leer m&aacute;s</a></div></div></div>')


class AmazonAuditTests(unittest.TestCase):
    def setUp(self):
        # Los registros de estas pruebas no llevan versión de ficha: aquí no cuenta (test_libro_ya_leido_...).
        antes = audit.FICHA_V
        audit.FICHA_V = None
        self.addCleanup(setattr, audit, 'FICHA_V', antes)

    def test_synopsis_is_read_from_the_book_description_block(self):
        text = page_synopsis(PAGE + DESCRIPTION)
        self.assertTrue(text.startswith('Dicen que las princesas son elegantes, encantadoras y un poquito mágicas.'))
        self.assertIn('\n\nEs hija del hada más poderosa', text)
        self.assertNotIn('Leer más', text)
        self.assertEqual(page_synopsis(PAGE), '')
        self.assertEqual(audit_book({**BOOK}, lambda url: PAGE, '2026-11-03')['sinopsis_amazon'], '')

    def test_empty_description_block_never_swallows_what_follows(self):
        # Ficha sin descripción (21/12): el bloque está vacío y detrás viene el carrusel de detalles.
        empty = '<div id="bookDescription_feature_div" class="celwidget"><div class="a-row"></div></div>'
        carousel = ('<div id="rich_product_information"><span>Informar de un problema con este producto</span>'
                    '<span>Diapositiva anterior de detalles del producto</span></div><div id="detailBullets_feature_div">')
        self.assertEqual(page_synopsis(PAGE + empty + carousel), '')
        self.assertEqual(page_synopsis(PAGE + DESCRIPTION + carousel).count('Informar'), 0)
        self.assertEqual(page_synopsis(PAGE + '<div id="bookDescription_feature_div"><p>cortada'), '')

    def test_amazon_synopsis_reaches_only_books_without_one_and_stays_out_of_the_register(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            own = {**BOOK, 'id': 'lib-2', 'sinopsis_breve': 'Propia.', 'sinopsis_completa': 'Propia ' * 20,
                   'sinopsis_tipo': 'extracto_editorial', 'sinopsis_fuente_url': 'https://editorial.example/x'}
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [{**BOOK}, own]}), encoding='utf-8')
            record = audit_book({**BOOK}, lambda url: PAGE + DESCRIPTION, '2026-11-03')
            stats = audit.apply_records(tree, {'lib-1': record, 'lib-2': record}, 'davidporto-21', covers=0)
            self.assertEqual(stats['synopses_added'], 1)
            books = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros']
            self.assertEqual(books[0]['sinopsis_fuente_url'], 'https://www.amazon.es/dp/8498382378')
            self.assertEqual(books[0]['sinopsis_tipo'], 'extracto_editorial')
            self.assertTrue(books[0]['sinopsis_completa'].startswith('Dicen que las princesas'))
            self.assertEqual(books[1]['sinopsis_breve'], 'Propia.')
            public = json.loads((tree / 'data/reading-amazon-audit.json').read_text(encoding='utf-8'))['libros']
            self.assertNotIn('sinopsis_amazon', public['lib-1'])

    def test_a_book_amazon_files_under_children_leaves_with_its_children_label(self):
        # 25/12: la auditoría escribía `publico_amazon` sin rehacer la clasificación y main quedó en rojo.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            cats = [{'id': i, 'slug': i, 'nombre': i, 'tipo': 'genero', 'orden': 1, 'activa': True} for i in ('infantil', 'comic')]
            book = {**BOOK, 'id': 'isbn-9788498382372'}
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({
                'categorias': cats, 'libros': [book],
                'libro_categorias': [{'libro_id': book['id'], 'categoria_id': 'comic'}]}), encoding='utf-8')
            record = {**audit_book({**book}, lambda url: PAGE, '2026-12-25'),
                      'categorias_amazon': ['Infantil > Cómics y novelas gráficas > Ficción']}
            stats = audit.apply_records(tree, {book['id']: record}, 'davidporto-21', covers=0)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')
            self.assertEqual(saved['libros'][0]['publico_amazon'], 'infantil')
            self.assertIn('infantil', {r['categoria_id'] for r in saved['libro_categorias']})
            self.assertEqual(stats['reclassified'], 1)

    def test_publishing_adds_to_the_published_register_instead_of_replacing_it(self):
        # 22/12: el registro local solo tenía lo leído ese día y la PR dejaba 422 libros donde main tenía 4.945.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            gone = {**BOOK, 'id': 'lib-3', 'estado': 'retirado'}
            (tree / 'data/reading-catalogue.json').write_text(
                json.dumps({'libros': [{**BOOK}, {**BOOK, 'id': 'lib-2'}, gone]}), encoding='utf-8')
            old = {'fecha': '2026-12-15', 'estado': 'ok', 'amazon': {}}
            (tree / 'data/reading-amazon-audit.json').write_text(
                json.dumps({'libros': {'lib-2': old, 'lib-3': old, 'lib-1': {**old, 'estado': 'sin_ficha'}}}), encoding='utf-8')
            record = audit_book({**BOOK}, lambda url: PAGE + DESCRIPTION, '2026-12-22')
            audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', covers=0)
            public = json.loads((tree / 'data/reading-amazon-audit.json').read_text(encoding='utf-8'))['libros']
            self.assertEqual(sorted(public), ['lib-1', 'lib-2'])  # el retirado sale; el ya publicado se queda
            self.assertEqual(public['lib-2'], old)
            self.assertEqual(public['lib-1']['fecha'], '2026-12-22')  # lo leído ahora manda

    def test_reader_skips_books_already_audited_in_main_without_a_local_register(self):
        now = datetime(2026, 12, 22, 12, tzinfo=audit.MADRID)
        completo = {**BOOK, 'sinopsis_breve': 'Algo.', 'formatos_compra': [{'formato': 'tapa-blanda', 'precio_centimos': 1990}]}
        data = {'libros': [completo, {**completo, 'id': 'lib-2'}]}
        vistos = {'lib-1': {'fecha': '2026-12-20', 'estado': 'ok', 'amazon': {}}}  # el publicado no lleva sinopsis_v
        self.assertEqual([b['id'] for b in audit.due(data, {**vistos, **{}}, now)], ['lib-2'])

    def test_amazon_synopsis_never_publishes_a_space_before_punctuation(self):
        # Las descripciones de Amazon pegan la etiqueta en línea al signo («<i>mágicas</i> .»): al quitar la
        # etiqueta queda «mágicas .». La ingesta lo limpiaba al escribir, pero la auditoría publica por otra vía;
        # el 17/11 dos fichas (9788410391796, 9791388002106) tumbaron check-reading-data. La limpieza vive ahora
        # en el extractor, común a todas las fuentes, así que ningún escritor puede publicar ese espacio.
        import re
        gate = re.compile(r'\w [,.;:)]')
        styled = DESCRIPTION.replace('poquito m&aacute;gicas.', 'poquito <i>m&aacute;gicas</i> .')
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [{**BOOK}]}), encoding='utf-8')
            record = audit_book({**BOOK}, lambda url: PAGE + styled, '2026-11-03')
            self.assertIsNotNone(gate.search(record['sinopsis_amazon']))  # el texto crudo sí trae el espacio
            audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', covers=0)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            for field in ('sinopsis_breve', 'sinopsis_completa'):
                self.assertIsNone(gate.search(saved.get(field) or ''), (field, saved.get(field)))
            self.assertTrue(saved['sinopsis_completa'].startswith('Dicen que las princesas'))

    def test_amazon_synopsis_gets_the_accents_check_copy_tildes_requires(self):
        # 24/12 (#2883): 641 sinopsis de Amazon entraron con «en cada linea» o «estas paginas» y tumbaron
        # check-copy-tildes en main; esta publicación no pasa por la carga, que es la que las reparaba.
        sin_tildes = DESCRIPTION.replace('Mora Florentina', 'En cada linea y en estas paginas, Mora Florentina')
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [{**BOOK}]}), encoding='utf-8')
            record = audit_book({**BOOK}, lambda url: PAGE + sin_tildes, '2026-11-03')
            self.assertIn('cada linea', record['sinopsis_amazon'])  # la fuente sí la trae sin tilde
            stats = audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', covers=0)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            self.assertIn('En cada línea y en estas páginas', saved['sinopsis_completa'])
            self.assertGreaterEqual(stats['accents_repaired'], 1)

    def test_amazon_synopsis_cut_by_the_source_ends_in_a_full_sentence(self):
        # 24/12: cinco sinopsis de Amazon acabadas a media frase dejaron main en rojo y la carga sin arrancar.
        import reading_sinopsis_corte as corte
        record = audit_book({**BOOK}, lambda url: PAGE + DESCRIPTION, '2026-11-03')
        entera = record['sinopsis_amazon'].rstrip()
        record['sinopsis_amazon'] = entera + ' No siempre recordamos las cosas tal como'
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [{**BOOK}]}), encoding='utf-8')
            stats = audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', covers=0)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
        self.assertIsNone(corte.detecta_sinopsis_cortada(saved))
        self.assertNotIn('tal como', saved['sinopsis_completa'])
        self.assertEqual(stats['repaired'].get('sinopsis_cortada'), 1)

    def test_libro_ya_leido_vuelve_una_vez_por_sus_traducciones(self):
        """25/12: los datos nuevos de la ficha solo llegaban a lo leído desde ese día. Con FICHA_V, todos pasan una vez."""
        audit.FICHA_V = 1
        now = datetime(2026, 12, 26, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        base = {'estado': 'publicado', 'fecha_publicacion': '2026-12-27', 'sinopsis_breve': 'x', 'categorias_amazon': ['y'],
                'formatos_compra': [{'precio_centimos': 1}]}
        books = [{**base, 'id': 'antes'}, {**base, 'id': 'con-idiomas', 'otros_idiomas': [{'idioma': 'en', 'asin': 'B000000000'}]},
                 {**base, 'id': 'despues'}]
        records = {i: {'fecha': '2026-12-25', 'estado': 'ok'} for i in ('antes', 'con-idiomas')}
        records['despues'] = {'fecha': '2026-12-25', 'estado': 'ok', 'ficha_v': 1}
        self.assertEqual({b['id'] for b in audit.due({'libros': books}, records, now)}, {'antes', 'con-idiomas'})

    def test_el_registro_publicado_va_a_un_libro_por_linea(self):
        leidos = {'isbn-2': {'estado': 'ok', 'ficha': {'migas': ['Libros', 'Ficción']}}, 'isbn-1': {'estado': 'sin'}}
        with tempfile.TemporaryDirectory() as tmp:
            for caso in (leidos, {}):
                ruta = Path(tmp) / 'data/registro.json'
                audit.write_registro(ruta, 'Nota «x»', caso)
                texto = ruta.read_text(encoding='utf-8')
                self.assertEqual(json.loads(texto), {'nota': 'Nota «x»', 'libros': caso})
                self.assertEqual([l[:8] for l in texto.splitlines() if l.startswith('"isbn')], [f'"{i}"' for i in sorted(caso)])

    def test_altas_en_pausa_vale_para_el_lector_y_para_la_carga(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'data').mkdir()
            ajuste = Path(tmp) / 'data/reading-intake-config.json'
            self.assertFalse(audit.altas_en_pausa(Path(tmp)))
            ajuste.write_text(json.dumps({'amazon_catalogo': {'altas_en_pausa': 'motivo'}}), encoding='utf-8')
            self.assertEqual(audit.altas_en_pausa(Path(tmp)), 'motivo')

    def test_books_without_synopsis_not_yet_read_for_it_go_first_closest_first(self):
        now = datetime(2026, 11, 3, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        books = [{'id': 'viejo', 'estado': 'publicado', 'fecha_publicacion': '2020-01-01'},
                 {'id': 'cerca', 'estado': 'publicado', 'fecha_publicacion': '2026-11-04'},
                 {'id': 'leido', 'estado': 'publicado', 'fecha_publicacion': '2026-11-03'},
                 {'id': 'con', 'estado': 'publicado', 'sinopsis_breve': 'x', 'formatos_compra': [{'precio_centimos': 1}]}]
        records = {b: {'fecha': '2026-11-02', 'estado': 'ok'} for b in ('viejo', 'cerca', 'con')}
        records['leido'] = {'fecha': '2026-11-02', 'estado': 'ok', 'sinopsis_amazon': '', 'sinopsis_v': 2, 'precios_v': 2}
        # Leído con el extractor viejo (v1 guardaba el carrusel de detalles): se vuelve a leer.
        books.append({'id': 'v1', 'estado': 'publicado', 'fecha_publicacion': '2026-11-03'})
        records['v1'] = {'fecha': '2026-11-02', 'estado': 'ok', 'sinopsis_amazon': 'Informar de un problema'}
        self.assertEqual([b['id'] for b in audit.due({'libros': books}, records, now)], ['v1', 'cerca', 'viejo'])
        self.assertEqual(audit.apply_synopsis(dict(books[-1]), {**records['v1'], 'asin': 'X'}), 0)

    def test_amazon_synopsis_in_another_language_is_not_applied(self):
        # 22/12 (#2689): 8 fichas de Amazon traían la descripción en inglés, francés o catalán y tumbaban el contrato.
        english = ('This is the story of a young woman who travels across the country to find her missing brother, '
                   'and discovers along the way that the family she thought she knew was hiding a terrible secret.')
        record = {'estado': 'ok', 'asin': 'X', 'sinopsis_v': audit.SINOPSIS_V, 'sinopsis_amazon': english}
        self.assertEqual(audit.apply_synopsis({'id': 'x'}, record), 0)

    def test_book_without_formats_is_found_by_its_isbn10_and_completed(self):
        book = {**BOOK}
        urls = []
        record = audit_book(book, lambda url: urls.append(url) or PAGE, '2026-11-03')
        # Después de la ficha abierta, la del Kindle y la del audiolibro, una vez cada una: su portada propia (21/12).
        self.assertEqual(urls, ['https://www.amazon.es/dp/8498382378', 'https://www.amazon.es/dp/B00EBOOK01',
                                'https://www.amazon.es/dp/B0AUDIO001'])
        self.assertEqual(record['estado'], 'ok')
        self.assertEqual(record['faltan'], ['tapa-blanda', 'ebook', 'audiolibro'])
        self.assertEqual(record['portada_amazon'], 'https://m.media-amazon.com/images/I/51qFSR41gJL.jpg')
        self.assertEqual(apply_audit(book, record, 'davidporto-21'), 3)
        self.assertEqual(book['formatos_compra'][1]['url'], 'https://www.amazon.es/dp/B00EBOOK01?tag=davidporto-21')

    def test_isbn10_page_of_another_work_adds_nothing(self):
        record = audit_book({**BOOK}, lambda url: PAGE.replace('Coraline', 'El libro del cementerio'), '2026-11-03')
        self.assertEqual(record['estado'], 'otra_obra')
        self.assertEqual(apply_audit({**BOOK}, record, 'davidporto-21'), 0)

    def test_shown_format_missing_on_amazon_is_reported_not_removed(self):
        book = {**BOOK, 'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378'},
                                            {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/847888579X'}]}
        record = audit_book(book, lambda url: PAGE, '2026-11-03')
        self.assertEqual(record['sin_confirmar'], ['tapa-dura'])
        apply_audit(book, record, 'davidporto-21')
        self.assertIn('tapa-dura', [o['formato'] for o in book['formatos_compra']])

    def test_captcha_is_not_a_record_and_missing_page_is(self):
        self.assertIsNone(audit_book({**BOOK}, lambda url: '<form action="/errors/validateCaptcha">', '2026-11-03'))
        self.assertIsNone(audit_book({**BOOK}, lambda url: 'window.location.href.replace(/[&?]bm-verify=', '2026-11-03'))

        def missing(url):
            raise HTTPError(url, 404, 'Not Found', {}, None)
        self.assertEqual(audit_book({**BOOK}, missing, '2026-11-03')['estado'], 'sin_ficha')
        self.assertEqual(audit_book({**BOOK, 'isbn13': '9791388306181'}, missing, '2026-11-03')['estado'], 'sin_asin')

    def test_every_published_book_is_due_oldest_first_without_a_cap(self):
        books = [{'id': f'b{i}', 'estado': 'publicado', 'sinopsis_breve': 'x', 'formatos_compra': [{'precio_centimos': 1}]} for i in range(500)] + [{'id': 'x', 'estado': 'borrador'}]
        records = {'b0': {'fecha': '2026-11-02', 'estado': 'ok'}, 'b1': {'fecha': '2026-10-01', 'estado': 'ok'},
                   'b2': {'fecha': '2026-11-02', 'estado': 'sin_ficha'}}
        now = datetime(2026, 11, 3, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        ids = [b['id'] for b in audit.due({'libros': books}, records, now)]
        self.assertEqual(len(ids), 499)  # b0 se auditó ayer; el resto, sin límite
        self.assertEqual(ids[-2:], ['b1', 'b2'])

    def test_published_book_without_price_read_with_an_old_extractor_goes_back_first(self):
        # 21/12: 20 de 40 fichas de publicados se leyeron antes de que la caja de compra diera precio (#2653) y se
        # habrían quedado sin precio hasta la revisión mensual.
        now = datetime(2026, 12, 22, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        precio = [{'formato': 'tapa-blanda', 'precio_centimos': 1990}]
        books = [{'id': 'viejo-sin', 'estado': 'publicado', 'sinopsis_breve': 'x'},
                 {'id': 'viejo-con', 'estado': 'publicado', 'sinopsis_breve': 'x', 'formatos_compra': precio},
                 {'id': 'nuevo-sin', 'estado': 'publicado', 'sinopsis_breve': 'x'}]
        records = {'viejo-sin': {'fecha': '2026-12-21', 'estado': 'ok', 'sinopsis_v': 2},
                   'viejo-con': {'fecha': '2026-12-21', 'estado': 'ok', 'sinopsis_v': 2},
                   'nuevo-sin': {'fecha': '2026-12-21', 'estado': 'ok', 'sinopsis_v': 2, 'precios_v': audit.PRECIOS_V}}
        self.assertEqual([b['id'] for b in audit.due({'libros': books}, records, now)], ['viejo-sin'])
        record = audit_book({**BOOK}, lambda url: PAGE, '2026-12-22')
        self.assertEqual(record['precios_v'], audit.PRECIOS_V)  # lo leído ahora no vuelve a la cola

    def test_portada_provisional_cerca_de_su_salida_va_primero_y_se_relee_cada_tres_dias(self):
        # 25/12: 1274 libros con portada provisional sin leer nunca (tras ~23 000) y los leídos sin imagen, una semana.
        now = datetime(2026, 12, 25, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        prov = {'portada_fuente_url': 'https://www.amazon.es/dp/B0HTKC6Q97', 'autorizacion_o_base_uso': 'Portada tipográfica propia'}
        books = [{'id': 'sin-sinopsis', 'estado': 'publicado', 'fecha_publicacion': '2026-12-25'},
                 {'id': 'prov-lejana', 'estado': 'publicado', 'fecha_publicacion': '2024-01-01', 'sinopsis_breve': 'x', **prov},
                 {'id': 'prov-pasada', 'estado': 'publicado', 'fecha_publicacion': '2026-11-20', 'sinopsis_breve': 'x', **prov},
                 {'id': 'prov-enero', 'estado': 'publicado', 'fecha_publicacion': '2027-01-30', 'sinopsis_breve': 'x', **prov},
                 {'id': 'prov-leida-ayer', 'estado': 'publicado', 'fecha_publicacion': '2026-12-26', **prov},
                 {'id': 'prov-leida-hace-3', 'estado': 'publicado', 'fecha_publicacion': '2027-03-20', **prov},
                 {'id': 'real-leida-hace-3', 'estado': 'publicado', 'fecha_publicacion': '2026-12-26', 'sinopsis_breve': 'x',
                  'portada_sustituida': True, **prov}]
        leida = {'estado': 'ok', 'portada_amazon': None, 'sinopsis_v': audit.SINOPSIS_V, 'precios_v': audit.PRECIOS_V}
        records = {'prov-leida-ayer': {**leida, 'fecha': '2026-12-24'}, 'prov-leida-hace-3': {**leida, 'fecha': '2026-12-22'},
                   'real-leida-hace-3': {**leida, 'fecha': '2026-12-22'}}
        self.assertEqual([b['id'] for b in audit.due({'libros': books}, records, now)],
                         ['prov-enero', 'prov-leida-hace-3', 'prov-pasada', 'sin-sinopsis', 'prov-lejana'])

    def test_libro_979_sin_formatos_se_audita_en_la_ficha_de_la_que_salio(self):
        from reading_amazon_market import audit_asin
        book = {**BOOK, 'isbn13': '9791388306181', 'fuente_publicacion_url': 'https://www.amazon.es/dp/B0HW7VQGKC'}
        self.assertEqual(audit_asin(book), 'B0HW7VQGKC')
        urls = []
        audit_book(book, lambda url: urls.append(url) or PAGE, '2026-12-25')
        self.assertEqual(urls[0], 'https://www.amazon.es/dp/B0HW7VQGKC')
        self.assertIsNone(audit_asin({**BOOK, 'isbn13': '9791388306181', 'fuente_publicacion_url': 'https://editorial.example/x'}))

    def test_sin_registro_van_antes_los_libros_sin_sinopsis_aunque_sean_mas_lejanos(self):
        now = datetime(2026, 11, 16, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        books = [{'id': 'cerca-con', 'estado': 'publicado', 'sinopsis_breve': 'x', 'fecha_publicacion': '2026-11-16',
                  'categorias_amazon': [['Libros', 'Historia']]},
                 {'id': 'lejos-sin', 'estado': 'publicado', 'fecha_publicacion': '2019-01-01'}]
        self.assertEqual([b['id'] for b in audit.due({'libros': books}, {}, now)], ['lejos-sin', 'cerca-con'])

    def test_sin_registro_el_proximo_sin_categoria_no_espera_detras_del_fondo_sin_sinopsis(self):
        now = datetime(2026, 12, 25, 12, tzinfo=ZoneInfo('Europe/Madrid'))
        ruta = {'categorias_amazon': [['Libros', 'Historia']]}
        books = [{'id': 'fondo-sin-sinopsis', 'estado': 'publicado', 'fecha_publicacion': '2019-01-01', **ruta},
                 {'id': 'completo', 'estado': 'publicado', 'sinopsis_breve': 'x', 'fecha_publicacion': '2026-12-26', **ruta},
                 {'id': 'proximo-sin-categoria', 'estado': 'publicado', 'sinopsis_breve': 'x', 'fecha_publicacion': '2027-02-04'}]
        self.assertEqual([b['id'] for b in audit.due({'libros': books}, {}, now)],
                         ['proximo-sin-categoria', 'fondo-sin-sinopsis', 'completo'])

    def test_records_reach_the_catalogue_and_the_public_register(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'assets/reading-covers').mkdir(parents=True)
            book = {**BOOK, 'portada_fuente_url': 'https://www.todostuslibros.com/x.jpg', 'portada_local': '/assets/reading-covers/isbn-9788498382372.webp'}
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [book]}), encoding='utf-8')
            record = audit_book(book, lambda url: PAGE, '2026-11-03')
            stats = audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', fetch_bytes=lambda url: b'img',
                                        convert=lambda raw: (b'big', b'small', (800, 1200)))
            self.assertEqual(stats, {'formats_added': 3, 'foreign_formats_dropped': 0, 'covers_replaced': 1, 'synopses_added': 0, 'ages_added': 0, 'pvps_added': 0, 'categories_added': 0, 'pages_added': 0, 'sagas_added': 0, 'ficha_fields': {}, 'retired': {}, 'format_covers_added': 0, 'ratings': 0, 'author_ids_added': 0, 'repaired': {}, 'accents_repaired': 0})
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            self.assertTrue(saved['portada_sustituida'])
            self.assertEqual((tree / saved['portada_local'].lstrip('/').replace('.webp', '-320.webp')).read_bytes(), b'small')
            public = json.loads((tree / 'data/reading-amazon-audit.json').read_text(encoding='utf-8'))['libros']['lib-1']
            self.assertEqual((public['faltan'], public['portada']), ([], 'amazon'))
            self.assertEqual(public['mostrados'], ['tapa-blanda', 'ebook', 'audiolibro'])

    def test_una_sinopsis_de_otra_obra_no_se_publica(self):
        """24/12: Amazon llevaba en la ficha de un manga la sinopsis de otro; main quedó en rojo y la carga no arrancó."""
        from unittest import mock
        import reparar_en_origen
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [dict(BOOK)]}), encoding='utf-8')
            with mock.patch.object(reparar_en_origen, 'reparar_de_lote', return_value={'sinopsis_repetida': 1}) as lote:
                stats = audit.apply_records(tree, {}, 'davidporto-21')
        self.assertEqual([b['id'] for b in lote.call_args.args[0]], ['lib-1'])  # el catálogo entero, no solo lo nuevo
        self.assertEqual(stats['repaired'], {'sinopsis_repetida': 1})

    def test_listing_timestamps_reach_the_book_as_plain_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [dict(BOOK)]}), encoding='utf-8')
            record = {**audit_book(BOOK, lambda url: PAGE, '2026-11-03'), 'fecha': '2026-12-21T00:00:00'}
            audit.apply_records(tree, {'lib-1': record}, 'davidporto-21', covers=0)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            self.assertEqual(saved['formatos_pagina_buscados'], '2026-12-21')
            self.assertNotIn('T00:00:00', json.dumps(saved))

    def test_amazon_stars_are_read_from_the_page_already_downloaded(self):
        self.assertEqual(page_rating(STARS), {'puntuacion': 4.6, 'numero_valoraciones': 12345})
        # Variantes: recuento solo en el texto, una sola valoración, sin título en acrPopover.
        self.assertEqual(page_rating(STARS.replace(' aria-label="12.345 valoraciones"', '').replace('(12.345)', '12.345 valoraciones')),
                         {'puntuacion': 4.6, 'numero_valoraciones': 12345})
        self.assertEqual(page_rating(STARS.replace('12.345', '1')), {'puntuacion': 4.6, 'numero_valoraciones': 1})
        self.assertEqual(page_rating(STARS.replace(' title="4,6 de 5 estrellas"', '')), {'puntuacion': 4.6, 'numero_valoraciones': 12345})
        # Novedad sin valoraciones, o nota imposible: no hay nota.
        self.assertIsNone(page_rating(PAGE))
        self.assertIsNone(page_rating(STARS.replace('4,6 de 5', '7 de 5').replace('4,6', '7')))
        record = audit_book({**BOOK}, lambda url: PAGE + STARS, '2026-11-03')
        self.assertEqual(record['valoracion'], {'puntuacion': 4.6, 'numero_valoraciones': 12345})
        self.assertNotIn('valoracion', audit_book({**BOOK}, lambda url: PAGE, '2026-11-03'))

    def test_amazon_stars_reach_the_market_without_touching_other_sources(self):
        book = {**BOOK, 'portada_fuente_url': 'https://www.penguinlibros.com/c.jpg'}
        with tempfile.TemporaryDirectory() as tmp:
            tree = self.tree_with(tmp, [book, {**BOOK, 'id': 'lib-2'}])
            (tree / 'assets').mkdir(exist_ok=True)
            goodreads = {'libro_id': 'lib-1', 'puntuacion': 3.9, 'numero_valoraciones': 80, 'fuente': 'goodreads',
                         'url': 'https://www.goodreads.com/book/show/1-x', 'actualizado_en': '2026-11-01T00:00:00Z',
                         'caduca_en': '2026-12-01T00:00:00Z'}
            old = {**goodreads, 'fuente': 'amazon', 'puntuacion': 4.0, 'url': 'https://www.amazon.es/dp/8498382378'}
            (tree / 'assets/reading-market.json').write_text(json.dumps({'schema_version': 1, 'offers': [], 'ratings': [goodreads, old]}), encoding='utf-8')
            record = audit_book(book, lambda url: PAGE + STARS, '2026-11-03')
            unrated = audit_book(book, lambda url: PAGE, '2026-11-03')
            stats = audit.apply_records(tree, {'lib-1': record, 'lib-2': unrated}, 'davidporto-21',
                                        fetch_bytes=lambda url: b'img', convert=lambda raw: (b'big', b'small', (800, 1200)))
            self.assertEqual(stats['ratings'], 1)
            ratings = json.loads((tree / 'assets/reading-market.json').read_text(encoding='utf-8'))['ratings']
            self.assertEqual(ratings[0], goodreads)
            self.assertEqual(ratings[1:], [{'libro_id': 'lib-1', 'puntuacion': 4.6, 'numero_valoraciones': 12345, 'fuente': 'amazon',
                                            'url': 'https://www.amazon.es/dp/8498382378?tag=davidporto-21#customerReviews',
                                            'actualizado_en': '2026-11-03T00:00:00Z', 'caduca_en': '2026-12-03T00:00:00Z'}])

    def tree_with(self, tmp, books):
        tree = Path(tmp)
        (tree / 'data').mkdir()
        (tree / 'assets/reading-covers').mkdir(parents=True)
        (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': books}), encoding='utf-8')
        return tree

    def test_cover_follows_the_book_in_main_not_the_kind_stored_in_the_record(self):
        # Registros del 04-07/11: la tipográfica de la ingesta de Amazon quedó como «editorial» y nunca se sustituía.
        typographic = {**BOOK, 'portada_fuente_url': 'https://www.amazon.es/dp/8498382378',
                       'autorizacion_o_base_uso': 'Portada tipográfica propia generada con los datos bibliográficos',
                       'portada_local': '/assets/reading-covers/isbn-9788498382372.webp'}
        editorial = {**BOOK, 'id': 'lib-2', 'portada_fuente_url': 'https://www.penguinlibros.com/c.jpg',
                     'autorizacion_o_base_uso': 'Cubierta proporcionada en la ficha oficial de la edición',
                     'portada_local': '/assets/reading-covers/isbn-9788498382373.webp'}
        with tempfile.TemporaryDirectory() as tmp:
            tree = self.tree_with(tmp, [typographic, editorial])
            record = {**audit_book(typographic, lambda url: PAGE, '2026-11-03'), 'portada': 'editorial'}
            stats = audit.apply_records(tree, {'lib-1': record, 'lib-2': record}, 'davidporto-21', fetch_bytes=lambda url: b'img',
                                        convert=lambda raw: (b'big', b'small', (800, 1200)))
            self.assertEqual(stats['covers_replaced'], 1)
            saved = {b['id']: b for b in catalogue_store.load(tree / 'data/reading-catalogue.json')['libros']}
            self.assertTrue(saved['lib-1']['portada_sustituida'])
            self.assertTrue(saved['lib-1']['autorizacion_o_base_uso'].startswith('Cubierta de la edición tomada de su ficha de Amazon'))
            self.assertNotIn('portada_sustituida', saved['lib-2'])
            self.assertFalse((tree / 'assets/reading-covers/isbn-9788498382373.webp').exists())
            public = json.loads((tree / 'data/reading-amazon-audit.json').read_text(encoding='utf-8'))['libros']
            self.assertEqual((public['lib-1']['portada'], public['lib-2']['portada']), ('amazon', 'editorial'))

    def test_cover_cap_goes_to_the_books_closest_to_today(self):
        dates = {'lib-far': '2024-03-01', 'lib-today': '2026-11-07', 'lib-month': '2026-12', 'lib-none': ''}
        books = [{**BOOK, 'id': i, 'fecha_publicacion': d, 'portada_fuente_url': 'https://www.todostuslibros.com/x',
                  'portada_local': f'/assets/reading-covers/{i}.webp'} for i, d in dates.items()]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self.tree_with(tmp, books)
            record = audit_book(books[0], lambda url: PAGE, '2026-11-03')
            stats = audit.apply_records(tree, {i: record for i in dates}, 'davidporto-21', fetch_bytes=lambda url: b'img',
                                        convert=lambda raw, n=iter(range(99)): (b'big%d' % next(n), b'small', (800, 1200)),
                                        today=datetime(2026, 11, 8).date(), covers=2)
            self.assertEqual(stats['covers_replaced'], 2)
            saved = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros']
            self.assertEqual(sorted(b['id'] for b in saved if b.get('portada_sustituida')), ['lib-month', 'lib-today'])


class PublishOnlyData(unittest.TestCase):
    def test_publish_commits_data_and_regenerates_pages_in_actions_without_local_builds(self):
        # 21/12: la publicación construía y comprobaba las cuatro páginas en este PC y a las 6 h seguía sin PR.
        from unittest import mock
        calls, regenerated = [], []
        gh = mock.Mock(side_effect=lambda *a: 'https://github.com/o/r/pull/77' if a[:2] == ('pr', 'create') else '[]')
        publisher = mock.Mock()
        publisher.publication.gh = gh
        publisher.allowed_path.return_value = True
        publisher.clean_main_tree.return_value = Path('arbol')
        textos = mock.Mock(numero_pr=lambda url: int(url.rsplit('/', 1)[1]),
                           regenerar_en_actions=lambda g, pr, **k: regenerated.append(pr))
        modules = {'publish_reading_refresh': publisher, 'reading_texts': textos}
        stats = dict.fromkeys(['formats_added', 'covers_replaced', 'synopses_added', 'ages_added', 'pvps_added'], 1)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(audit, 'LOCAL', Path(tmp)), \
                mock.patch.object(audit, 'read_json', side_effect=lambda p, d=None: {'x': {}} if p == audit.RECORD else {} if p == audit.RECORD_PLANO else {'amazon_partner_tag': 't'}), \
                mock.patch.object(audit.amazon_listados_aplicar, 'filas_locales', return_value={}), \
                mock.patch.object(audit.amazon_listados_aplicar, 'arbol_local', return_value={}), \
                mock.patch.object(audit, 'load_module', side_effect=lambda name, rel: modules[name]), \
                mock.patch.object(audit, 'apply_records', return_value=stats), \
                mock.patch.object(audit.git_estado, 'rutas', return_value=['data/reading-catalogue.json']), \
                mock.patch.object(audit.git_estado, 'preparar'), \
                mock.patch.object(audit.push_rama, 'empujar'), \
                mock.patch.object(audit.gh_listas, 'lista', return_value=[]), \
                mock.patch.object(audit, 'git'), \
                mock.patch.object(audit.subprocess, 'run', side_effect=lambda cmd, **k: calls.append(cmd)):
            self.assertTrue(audit.publish())
        # Solo la unificación de firmas de autor, que toca datos: ninguna construcción de páginas en este PC.
        self.assertEqual([Path(c[-1]).name for c in calls], ['normalize-reading-authors.py'])
        self.assertEqual(regenerated, [77])
        publisher.run.assert_called_once()


    def test_main_que_avanza_durante_la_ci_se_reintenta_sin_constar_como_fallo(self):
        # 26/12 (avisos 1055): «main avanzó durante la CI de #3186» dejaba la publicación en failure y el pulso avisaba.
        class StaleMerge(RuntimeError):
            pass

        resultados = iter([StaleMerge('main avanzó'), True])

        def publicar():
            r = next(resultados)
            if isinstance(r, Exception):
                raise r
            return r

        self.assertTrue(audit.publicar_con_reintentos(publicar))

        def siempre_viejo():
            raise StaleMerge('main avanzó otra vez')

        with self.assertRaises(StaleMerge):  # tres seguidos ya no es una carrera: fallo de verdad
            audit.publicar_con_reintentos(siempre_viejo, intentos=3)

        llamadas = []

        def otro_fallo():
            llamadas.append(1)
            raise RuntimeError('regeneración en failure')

        with self.assertRaises(RuntimeError):  # otro fallo no se repite
            audit.publicar_con_reintentos(otro_fallo)
        self.assertEqual(llamadas, [1])

    def test_la_publicacion_espera_a_la_carga_y_no_para_siempre(self):
        respuestas, siestas = iter(['[{"databaseId": 1}]', '[{"databaseId": 1}]', '[]']), []
        self.assertTrue(audit.esperar_a_la_carga(lambda *a: next(respuestas), dormir=siestas.append))
        self.assertEqual(siestas, [300, 300])
        self.assertFalse(audit.esperar_a_la_carga(lambda *a: '[{"databaseId": 1}]', tope=600, dormir=siestas.append))

        def roto(*a):
            raise RuntimeError('sin red')
        self.assertTrue(audit.esperar_a_la_carga(roto, dormir=siestas.append))


class UnSoloEdge(unittest.TestCase):
    """23/12 (David): un Edge y un puerto para todo Amazon; el barrido corre en un hilo con el perfil del lector."""

    def test_barrido_en_el_mismo_edge_sin_cerrarlo_y_se_para(self):
        import threading
        from unittest import mock
        visto = {}

        def barrer(**kw):
            visto.update(kw)
            kw['parar'].wait(5)

        lector = mock.Mock()
        edge = mock.Mock(PUERTO=9275, PERFIL=Path('perfil-lector'), lector=mock.Mock(return_value=lector))
        args = mock.Mock(barrido=4, hours=23.5)
        with mock.patch.dict(sys.modules, {'amazon_barrido': mock.Mock(barrer=barrer)}):
            parar, hilo = audit.arrancar_barrido(args, edge)
            self.assertIsInstance(parar, threading.Event)
            parar.set()
            hilo.join(5)
        self.assertFalse(hilo.is_alive())
        lector.abrir.assert_called_once()
        self.assertAlmostEqual(visto['horas'], 23.5, places=2)  # las que quedan: se restan las ya gastadas
        self.assertEqual({k: visto[k] for k in ('pestanas', 'puerto', 'perfil', 'cerrar_edge')},
                         {'pestanas': 4, 'puerto': 9275, 'perfil': Path('perfil-lector'),
                          'cerrar_edge': False})
        self.assertAlmostEqual(visto['horas'], 23.5, places=2)  # recibe las que quedan: unas milésimas menos


class FichaDeOtraObra(unittest.TestCase):
    """28/12: Amazon ofrece bajo un título ediciones que son otro libro. Casos reales de la PR #3355."""

    MONTECRISTO = {'id': 'isbn-9788497941617', 'titulo': 'El Conde de Montecristo: 002', 'isbn13': '9788497941617',
                   'editorial': 'Edimat Libros', 'numero_paginas': 720, 'categorias_amazon': ['Literatura y ficción']}
    GALDOS = {'id': 'isbn-9788475063911', 'titulo': 'La sombra; La fontana de oro; El audaz', 'isbn13': '9788475063911',
              'editorial': 'Turner', 'numero_paginas': 875}

    def leido(self, sinopsis='', **ficha):
        return {'estado': 'ok', 'asin': 'B0HTDPD6RL', 'sinopsis_v': audit.SINOPSIS_V, 'ficha_v': audit.FICHA_V,
                'sinopsis_amazon': sinopsis, 'ficha': ficha}

    def test_otra_obra_no_presta_ni_sinopsis_ni_creditos(self):
        texto = ('Edmundo Dantés, un joven marino injustamente encarcelado, descubre el secreto de un tesoro y regresa '
                 'convertido en conde para vengarse de quienes le traicionaron. ') * 3
        ajena = self.leido(texto, isbn13='9798146203546', paginas=56, editorial='Independently published',
                           ilustradores=['DDGBUILDINGS'], migas=['Libros', 'Cómics, manga y novelas gráficas'])
        libro = dict(self.MONTECRISTO)
        self.assertIn('56 páginas', audit.ficha_de_otra_obra(libro, ajena))
        self.assertEqual(audit.apply_synopsis(libro, ajena), 0)
        audit.apply_ficha(libro, ajena)
        self.assertNotIn('ilustradores', libro)
        self.assertEqual(libro['numero_paginas'], 720)
        propia = self.leido(texto, isbn13='9788497941617', paginas=720)
        self.assertEqual(audit.apply_synopsis(libro, propia), 1)

    def test_lo_ya_heredado_de_otra_obra_se_retira(self):
        ajena = self.leido(isbn13='9798146203546', paginas=56, editorial='Independently published', pvp_centimos=1295,
                           ilustradores=['DDGBUILDINGS'], otros_papeles=[{'nombre': 'X', 'papel': 'Editor'}])
        url = 'https://www.amazon.es/dp/B0HTDPD6RL'
        heredado = dict(self.MONTECRISTO, sinopsis_breve='a', sinopsis_completa='b', sinopsis_tipo='extracto_editorial',
                        sinopsis_fuente_url=url, edad_recomendada='A partir de 6 años', fuente_edad_url=url,
                        pvp_centimos=1295, pvp_fecha_verificacion='2026-12-20', ilustradores=['DDGBUILDINGS'],
                        ilustradores_fuente={'origen': 'amazon_ficha_firma', 'url': url})
        self.assertEqual(audit.retirar_heredado(heredado, ajena), ['sinopsis', 'edad', 'pvp', 'ilustradores'])
        self.assertEqual(heredado, self.MONTECRISTO)
        self.assertEqual(audit.retirar_heredado(heredado, ajena), [])
        # El libro guardado antes de la regla de los apóstrofos también se compara con su nombre ya corregido.
        suelto = self.leido(isbn13='9798146203546', paginas=56, ilustradores=['Alejandro O´Keeffe'])
        viejo = dict(self.MONTECRISTO, ilustradores=['Alejandro O´Keeffe'],
                     ilustradores_fuente={'origen': 'amazon_ficha_firma', 'url': url})
        self.assertEqual(audit.retirar_heredado(viejo, suelto), ['ilustradores'])
        self.assertEqual(viejo, self.MONTECRISTO)
        # Lo que puso otra fuente, o la ficha del propio libro, no se toca.
        propio = dict(self.MONTECRISTO, sinopsis_breve='a', sinopsis_completa='b', pvp_centimos=2000,
                      sinopsis_fuente_url='https://www.edimat.es/montecristo', ilustradores=['Otra persona'])
        antes = dict(propio)
        self.assertEqual(audit.retirar_heredado(propio, ajena), [])
        self.assertEqual(audit.retirar_heredado(propio, self.leido(isbn13='9788497941617', pvp_centimos=2000)), [])
        self.assertEqual(propio, antes)

    def test_un_comic_no_describe_la_novela_de_otro_sello(self):
        comic = self.leido(isbn13='9798146203546', editorial='Independently published',
                           migas=['Libros', 'Cómics, manga y novelas gráficas'])
        self.assertIn('cómic', audit.ficha_de_otra_obra(self.MONTECRISTO, comic))
        # El mismo sello: su propia edición especial, mal colocada por Amazon.
        self.assertIsNone(audit.ficha_de_otra_obra(dict(self.MONTECRISTO, editorial='Norma Editorial'), self.leido(
            isbn13='9788467969795', editorial='NORMA EDITORIAL, S.A.', migas=['Libros', 'Cómics, manga y novelas gráficas'])))
        # Sin categorías en el libro no se puede asegurar.
        self.assertIsNone(audit.ficha_de_otra_obra(dict(self.MONTECRISTO, categorias_amazon=[]), comic))

    def test_las_palabras_genericas_no_hacen_el_mismo_sello(self):
        def mismo(suyo, leido):
            return audit._mismo_sello({'editorial': suyo}, {'ficha': {'editorial': leido}})
        for suyo, leido in (('Editorial Alma', 'Editorial Anagrama'), ('Ediciones Akal, S.L.', 'Ediciones Valdemar SL'),
                            ('Alma', None), (None, None)):
            self.assertFalse(mismo(suyo, leido), (suyo, leido))
        for suyo, leido in (('Alma', 'Editorial Alma'), ('Norma Editorial', 'NORMA EDITORIAL, S.A.'),
                            ('Grupo Libro', 'Grupo Libro')):
            self.assertTrue(mismo(suyo, leido), (suyo, leido))

    def test_la_sinopsis_que_cita_dos_veces_otra_obra(self):
        fortunata = '«Fortunata y Jacinta» retrata el Madrid de la Restauración. En «Fortunata y Jacinta», Galdós culmina.'
        ficha = {'isbn13': '9788446018957', 'paginas': 1216, 'editorial': 'Akal'}
        self.assertIn('Fortunata', audit.ficha_de_otra_obra(self.GALDOS, self.leido(fortunata, **ficha)))
        for valida in ('«Fortunata y Jacinta» es otra de sus novelas.',
                       fortunata + ' Antes había escrito «La fontana de oro».'):
            self.assertIsNone(audit.ficha_de_otra_obra(self.GALDOS, self.leido(valida, **ficha)))
        # Con el mismo ISBN, o sin ISBN en la ficha (libro electrónico), no hay otra edición que valga.
        for isbn in ('9788475063911', None):
            self.assertIsNone(audit.ficha_de_otra_obra(self.GALDOS, self.leido(fortunata, isbn13=isbn, paginas=20)))

    def test_otra_edicion_de_la_misma_obra(self):
        libro = {'id': 'isbn-9788477020998', 'titulo': 'La compañia blanca', 'isbn13': '9788477020998',
                 'editorial': 'Valdemar', 'numero_paginas': 315}
        ficha = {'isbn13': '9788477026754', 'paginas': 612, 'traductores': ['Amando Lázaro Ros'], 'saga': 'Gótica'}
        self.assertEqual(audit.ficha_aplicable(libro, self.leido(editorial='Valdemar', **ficha))['traductores'],
                         ['Amando Lázaro Ros'])
        de_otro = audit.ficha_aplicable(libro, self.leido(editorial='Alba', **ficha))
        self.assertNotIn('traductores', de_otro)
        self.assertEqual(de_otro['saga'], 'Gótica')


if __name__ == '__main__':
    unittest.main()
