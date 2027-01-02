"""Comparador de ediciones (D4, tarea 7; diseño aprobado por David el 23/12/2026): «Compara las ediciones» y
«Preguntas sobre las ediciones» en la ficha de un libro cuya obra tiene 2+ ediciones publicables.

Solo datos sintéticos (nada de libros del catálogo): 2, 3 y 5 ediciones; el ISBN no se ve y sí va en el JSON-LD;
el FAQPage repite exactamente lo visible; los botones llevan el enlace de afiliado con tag; sin dato, «—» o nada."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from html_eventos import HTMLParser  # noqa: E402  (parser con caché que exige test_html_eventos)
spec = importlib.util.spec_from_file_location('catalogue_builder_compare', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
check_spec = importlib.util.spec_from_file_location('check_no_faqpage', ROOT / 'scripts/check-recomendaciones-no-faqpage.py')
check_faq = importlib.util.module_from_spec(check_spec)
check_spec.loader.exec_module(check_faq)
TEMPLATE = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
TAG = 'tag=prueba-21'


def isbn(n):
    """ISBN-13 sintético válido (prefijo 979-10-99999), distinto por `n`."""
    core = f'97910999{n:04d}'
    check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10
    return core + str(check)


def edition(n, fmt='tapa-blanda', pages=300, price=1500, year=2020, sufijo='', editorial=None, traductores=None):
    i = f'sintetica-{n}'
    b = {'id': i, 'slug': i, 'titulo': 'Obra de Prueba Sintética' + sufijo, 'autores': ['Autora Sintética'],
         'estado': 'publicado', 'edicion': {'tapa-dura': 'Tapa dura', 'tapa-blanda': 'Tapa blanda'}[fmt] + ' · ' + (editorial or f'Sello {n}'),
         'editorial': editorial or f'Sello {n}', 'formato_edicion': fmt, 'fecha_publicacion': f'{year}-03-0{n % 9 + 1}',
         'fecha_actualizacion': '2026-12-20', 'idioma': 'es', 'isbn13': isbn(n), 'descripcion_breve': 'Descripción sintética. ' * 4,
         'portada_local': f'/assets/reading-covers/{i}.webp', 'portada_ancho': 120, 'portada_alto': 180, 'formatos_compra': []}
    if pages:
        b['numero_paginas'] = pages
    if price:
        b['formatos_compra'] = [{'formato': fmt, 'precio_centimos': price, 'fecha_verificacion': '2026-12-20', 'disponibilidad': 'InStock',
                                 'url': f'https://www.amazon.es/dp/B0SINT{n:04d}?{TAG}'}]
    if traductores:
        b['traductores'] = traductores
    return b


class Visible(HTMLParser):
    """Texto que ve el lector: sin scripts, estilos ni atributos."""
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ('script', 'style')

    def handle_endtag(self, tag):
        self.skip -= tag in ('script', 'style') and self.skip > 0

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def visible(html):
    p = Visible()
    p.feed(html)
    return re.sub(r'\s+', ' ', ' '.join(p.parts))


def section(html, cls):
    m = re.search(r'<section class="' + cls + r'"[\s\S]*?</section>', html)
    return m.group(0) if m else ''


def graph(html):
    return json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', html).group(1))['@graph']


def render(editions, current=0):
    builder.WORK_EDITIONS.clear()
    builder.WORK_OF.clear()
    if len(editions) >= 2:
        builder.WORK_EDITIONS['w_test'] = ('Obra de Prueba Sintética', ['Autora Sintética'], editions)
        builder.WORK_OF.update({e['id']: 'w_test' for e in editions})
    data = {'libros': editions, 'libro_categorias': [], 'categorias': []}
    # 24/12: con CATALOGO_HOY del entorno (main-contratos lo fija con el día de Madrid) las ofertas sintéticas del
    # 20/12 caducaban a los OFFER_MAX_DAYS y desaparecían «La más económica» y su pregunta. El día de los datos manda.
    hoy, builder.HOY = builder.HOY, None
    try:
        return builder.render_book(data, editions[current], TEMPLATE)
    finally:
        builder.HOY = hoy
        builder.WORK_EDITIONS.clear()
        builder.WORK_OF.clear()


class ComparadorEdicionesTest(unittest.TestCase):
    def columns(self, html):
        table = section(html, 'catalogue-editions')
        return len(re.findall(r'<th scope="col">', table)), table

    def test_dos_tres_y_cinco_ediciones(self):
        for n in (2, 3, 5):
            with self.subTest(ediciones=n):
                eds = [edition(i, year=2015 + i, price=1000 + 100 * i) for i in range(1, n + 1)]
                cols, table = self.columns(render(eds))
                self.assertEqual(cols, n)
                self.assertIn('Compara las ediciones', table)
                self.assertIn(f'data-editions="{n}"', table)
                # De 2 a 4 columnas se reparten; desde 5, desplazamiento lateral con la primera columna fija.
                self.assertEqual('data-editions-scroll' in table, n >= 5)
                self.assertEqual(table.count('Ver en Amazon</a>'), n)

    def test_sin_otra_edicion_no_hay_bloque_ni_faqpage(self):
        html = render([edition(1)])
        self.assertNotIn('catalogue-editions', html)
        self.assertNotIn('FAQPage', html)

    def test_isbn_solo_en_el_json_ld(self):
        eds = [edition(1, year=2024), edition(2, year=2018), edition(3, year=2010)]
        html = render(eds)
        shown = visible(section(html, 'catalogue-editions'))
        page = visible(html)
        for e in eds:
            self.assertNotIn(e['isbn13'], shown)
            if e is not eds[0]:
                self.assertNotIn(e['isbn13'], page)  # el de las otras ediciones no se ve en ninguna parte
        book = graph(html)[0]
        self.assertEqual(book['isbn'], eds[0]['isbn13'])
        examples = book['exampleOfWork']['workExample']
        self.assertEqual({x['isbn'] for x in examples}, {eds[1]['isbn13'], eds[2]['isbn13']})

    def test_work_example_por_edicion_sin_valoraciones(self):
        eds = [edition(1, fmt='tapa-dura', year=2024, traductores=['Traductora Sintética']), edition(2, year=2018, price=None)]
        node = {x['@id']: x for x in graph(render(eds, current=1))[0]['exampleOfWork']['workExample']}
        ex = node[builder.SITE + builder.url(eds[0]) + '#book']
        self.assertEqual(ex['bookFormat'], 'https://schema.org/Hardcover')
        self.assertEqual((ex['numberOfPages'], ex['datePublished'], ex['inLanguage']), (300, eds[0]['fecha_publicacion'], 'es'))
        self.assertEqual(ex['publisher']['name'], 'Sello 1')
        self.assertEqual(ex['translator'], [{'@type': 'Person', 'name': 'Traductora Sintética'}])
        self.assertEqual((ex['offers']['price'], ex['offers']['priceCurrency'], ex['offers']['availability']),
                         ('15.00', 'EUR', 'https://schema.org/InStock'))
        self.assertIn(TAG, ex['offers']['url'])
        self.assertNotIn('name', ex)  # check-canonical-entity-ids: la obra y la edición homónima no chocan
        for key in ('aggregateRating', 'review'):
            self.assertNotIn(key, ex)

    def test_faqpage_igual_a_lo_visible(self):
        eds = [edition(1, fmt='tapa-dura', year=2024, price=2500, traductores=['Ana Traductora']),
               edition(2, year=2019, price=990, traductores=['Bea Traductora']), edition(3, year=2012, price=1290)]
        html = render(eds)
        faq_html = html[html.index('id="book-faq"'):html.index('</main>')]
        shown = [(visible(q).strip(), visible(a).strip()) for q, a in
                 re.findall(r'<details[^>]*><summary>([\s\S]*?)</summary><p>([\s\S]*?)</p></details>', faq_html)]
        de_ediciones = ['¿Qué edición es más barata?', '¿Cuál tiene tapa dura?', '¿Quién traduce cada edición?']
        shown = [x for x in shown if x[0] in de_ediciones]
        self.assertEqual([q for q, _ in shown], de_ediciones)
        faq = [n for n in graph(html) if n.get('@type') == 'FAQPage']
        self.assertEqual(len(faq), 1)
        self.assertTrue(faq[0]['@id'].endswith('#preguntas-ediciones'))
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq[0]['mainEntity']]
        self.assertEqual(schema, shown)
        self.assertIn('Sello 2', shown[0][1].split(':')[0])  # la más barata, primero
        # El guardián de la retirada de FAQPage solo admite esta excepción, y solo en fichas de libro.
        self.assertTrue(check_faq.allowed_faq('recomendaciones/libros/x/index.html', html))
        self.assertFalse(check_faq.allowed_faq('recomendaciones/index.html', html))

    def test_pregunta_sin_dato_no_sale(self):
        eds = [edition(1, year=2024, price=None), edition(2, year=2019, price=None)]
        html = render(eds)
        self.assertNotIn('¿Qué edición es más barata?', html)
        self.assertFalse([n for n in graph(html) if n.get('@type') == 'FAQPage'])
        table = section(html, 'catalogue-editions')
        for row in ('Precio', 'Traducción', 'Extras'):
            self.assertNotIn(f'<th scope="row">{row}</th>', table)  # fila sin datos en ninguna columna: fuera
        self.assertNotIn('La más económica', table)

    def test_bolsillo_que_la_editorial_llama_tapa_blanda(self):
        """28/12, «El palacio del agua»: la tabla decía «Precio —» debajo de un botón de 11,35 €."""
        b = edition(1, 'tapa-blanda', price=1135)
        b['isbn13'] = '9788492918003'
        b['formatos_compra'][0].update(formato='bolsillo', url=f'https://www.amazon.es/dp/8492918004?{TAG}')
        self.assertEqual(builder.edition_price(b, '2026-12-20')['precio_centimos'], 1135)
        # El bolsillo de otro ISBN es otra edición: su precio no es el de esta.
        otra = {**b, 'formatos_compra': [{**b['formatos_compra'][0], 'url': f'https://www.amazon.es/dp/8419130257?{TAG}'}]}
        self.assertIsNone(builder.edition_price(otra, '2026-12-20'))
        # Una tapa dura no toma el precio del bolsillo que agrupa la ficha.
        b['formato_edicion'] = 'tapa-dura'
        self.assertIsNone(builder.edition_price(b, '2026-12-20'))

    def test_celda_sin_dato_y_insignias(self):
        eds = [edition(1, fmt='tapa-dura', year=2025, price=2900, sufijo=' (edición especial conmemorativa)'),
               edition(2, year=2020, price=890, pages=None), edition(3, year=2016, price=1200)]
        table = section(render(eds, current=1), 'catalogue-editions')
        pages = re.search(r'<th scope="row">Páginas</th>(.*?)</tr>', table).group(1)
        self.assertEqual(re.findall(r'<td>(.*?)</td>', pages), ['300 páginas', '—', '300 páginas'])
        heads = re.findall(r'<th scope="col">([\s\S]*?)</th>', table)
        self.assertIn('Novedad', heads[0])
        self.assertIn('Para regalar', heads[0])
        self.assertIn('Edición especial conmemorativa', heads[0])  # subtítulo de la edición
        self.assertIn('La más económica', heads[1])
        self.assertNotIn('catalogue-editions__badge', heads[2])

    def test_botones_con_tag_y_rel_de_afiliado(self):
        eds = [edition(i, year=2015 + i) for i in range(1, 4)]
        table = section(render(eds), 'catalogue-editions')
        buttons = re.findall(r'<a class="catalogue-buy-link catalogue-editions__buy" href="([^"]+)"[^>]*rel="([^"]+)"', table)
        self.assertEqual(len(buttons), 3)
        for href, rel in buttons:
            self.assertIn(TAG, href)
            self.assertTrue(rel.startswith('sponsored nofollow'))
        # El mismo helper de afiliado que las tarjetas (amazon_destination), una columna por edición.
        self.assertEqual({h for h, _ in buttons}, {builder.esc(builder.amazon_destination(e)) for e in eds})

    def test_cabecera_blanca_en_la_hoja_de_estilos(self):
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        self.assertIn('.catalogue-editions__table thead :is(th,td){background:#fff;}', css)
        self.assertIn('[data-editions-scroll] :is(th[scope="row"],thead td:first-child){position:sticky;left:0', css)


if __name__ == '__main__':
    unittest.main()
