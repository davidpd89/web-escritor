"""Ficha del libro, D4 tarea 8 (diseño aprobado por David, 23/12): sección «Datos de la edición», ISBN fuera de lo
visible (sí en el JSON-LD Book y en <meta property="book:isbn">), «Empieza a leer» solo con enlace al fragmento oficial
y botón «Ver en Amazon · precio» con el enlace de afiliado de siempre y rel="sponsored nofollow".

Contratos sintéticos: una fila sin dato no sale; sin filas no hay sección; el ISBN no se ve y sí está en el JSON-LD."""
import html as htmllib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('build_catalogue_datos_edicion', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

FULL = {'id': 'x', 'autores': ['Ana Autora'], 'editorial': 'Minotauro', 'fecha_publicacion': '2024-03-12',
        'traductores': ['Luis Traductor'], 'titulo_original': 'The Book', 'titulo_original_anio': 1954,
        'otros_papeles': [{'nombre': 'Eva Cubierta', 'papel': 'ilustrador de cubierta'},
                          {'nombre': 'Pau Prólogo', 'papel': 'prólogo'},
                          {'nombre': 'Rita Interior', 'papel': 'ilustrador'}],
        'coleccion': 'Biblioteca Tolkien'}


PENGUIN = 'https://www.penguinlibros.com/es/x/1-libro-x-9788400000000'


def recurso(tipo, ambito, url):
    return {'tipo': tipo, 'url': url, 'ambito': ambito, 'fuente_url': PENGUIN, 'fecha_verificacion': '2026-12-29'}


FICHA = recurso('ficha_editorial', 'edicion', PENGUIN)
FRAGMENTO = recurso('fragmento', 'edicion', PENGUIN + '/fragmento')
AVANCE = recurso('avance_obra', 'obra', 'https://preview.milkywayediciones.com/book/x/')


def visible_text(page):
    """Texto que se ve en <main>: sin scripts, sin atributos y sin las etiquetas."""
    main = page[page.index('<main'):page.index('</main>')]
    main = re.sub(r'<script\b[\s\S]*?</script>', ' ', main)
    return htmllib.unescape(re.sub(r'<[^>]+>', ' ', main))


class FilasDatosEdicion(unittest.TestCase):
    def test_orden_y_etiquetas_del_diseno(self):
        rows = m.edition_data_rows(FULL)
        self.assertEqual([k for k, _ in rows], ['Traducción', 'Título original', 'Ilustración de cubierta',
                                                'Prólogo o notas', 'Colección', 'Publicación'])
        self.assertEqual(dict(rows)['Título original'], 'The Book (1954)')
        self.assertEqual(dict(rows)['Publicación'], 'Minotauro, 12 de marzo de 2024')

    def test_fila_sin_dato_no_sale(self):
        rows = dict(m.edition_data_rows({'editorial': 'Minotauro', 'traductores': ['  '], 'coleccion': ' ',
                                         'otros_papeles': [{'nombre': 'Rita', 'papel': 'ilustrador'}]}))
        self.assertEqual(rows, {'Publicación': 'Minotauro'})
        section = m.edition_data_section({'editorial': 'Minotauro'})
        self.assertEqual(section.count('<dt>'), 1)
        self.assertNotIn('Traducción', section)

    def test_sin_filas_no_hay_seccion(self):
        self.assertEqual(m.edition_data_rows({'id': 'y', 'autores': ['A']}), [])
        self.assertEqual(m.edition_data_section({'id': 'y', 'autores': ['A']}), '')

    def test_sin_coletilla_de_fuente(self):
        self.assertIn('<h2 id="ficha-tecnica">Ficha técnica</h2>', m.edition_data_section(FULL))
        self.assertNotIn('según', m.edition_data_section(FULL))

    def test_papeles_no_se_repiten_en_mas_datos(self):
        otros = [k for k, _ in m.amazon_edition_rows(FULL)]
        self.assertEqual(otros, ['Ilustrador'])
        self.assertNotIn('Traducción', otros)

    def test_empieza_a_leer_solo_con_enlace(self):
        self.assertEqual(m.sample_link({}), '')
        self.assertEqual(m.sample_link({'fragmento_url': 'http://inseguro.example/f'}), '')
        link = m.sample_link({'fragmento_url': 'https://www.penguinlibros.com/es/x/fragmento', 'fragmento_texto': 'Érase'})
        self.assertIn('href="https://www.penguinlibros.com/es/x/fragmento"', link)
        self.assertIn('Empieza a leer', link)
        self.assertNotIn('Érase', link)

    def test_el_avance_de_la_obra_se_dice_y_no_pasa_por_fragmento_del_libro(self):
        link = m.sample_link({'recursos_oficiales': [AVANCE]})
        self.assertIn('Leer un avance de la obra', link)
        self.assertNotIn('Empieza a leer', link)
        propio = m.sample_link({'recursos_oficiales': [AVANCE, FRAGMENTO]})
        self.assertIn(f'href="{FRAGMENTO["url"]}"', propio)
        self.assertIn('Empieza a leer', propio)

    def test_la_ficha_editorial_acompana_a_la_fuente_en_same_as_sin_repetirse(self):
        self.assertEqual(m.paginas_del_libro({}), [])
        self.assertEqual(m.paginas_del_libro({'fuente_bibliografica_url': PENGUIN, 'recursos_oficiales': [FICHA]}), [PENGUIN])
        self.assertEqual(m.paginas_del_libro({'fuente_bibliografica_url': 'https://otra.example/x', 'recursos_oficiales': [FICHA]}),
                         ['https://otra.example/x', PENGUIN])


class FichaRenderizada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.data = data
        m.index_categories(data, reparto=True)  # sin el índice, cada ficha recalcula los parecidos de todo el catálogo (minutos)
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.original = next(b for b in data['libros'] if b['estado'] == 'publicado' and b.get('isbn13') and m.amazon_destination(b))

    def render(self, **extra):
        book = {k: v for k, v in self.original.items() if k not in ('traductores', 'otros_papeles', 'fragmento_url', 'recursos_oficiales')}
        return m.render_book(self.data, {**book, **extra}, self.template)

    def test_isbn_en_la_ficha_tecnica_en_jsonld_y_meta(self):
        page = self.render()
        isbn = self.original['isbn13']
        # A la vista desde el 26/12 (David): hay quien busca el libro por su ISBN.
        self.assertIn(f'<div><dt>ISBN</dt><dd>{isbn}</dd></div>', page)
        self.assertEqual(visible_text(page).count(isbn), 1)
        ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page)[1])
        book = next(n for n in ld['@graph'] if n['@type'] in ('Book', ['Book', 'Product']))
        self.assertEqual(book['isbn'], isbn)
        self.assertIn(f'<meta property="book:isbn" content="{isbn}">', page)

    def test_seccion_en_la_ficha_y_filas_vacias_fuera(self):
        page = self.render(traductores=['Luis Traductor'])
        section = page[page.index('aria-labelledby="ficha-tecnica"'):]
        section = section[:section.index('</section>')]
        self.assertIn('<dt>Traducción</dt><dd>Luis Traductor</dd>', section)
        self.assertNotIn('Título original', section)
        self.assertNotIn('Colección', section)

    def test_todos_los_datos_a_la_vista_y_la_sinopsis_primero(self):
        page = self.render(numero_paginas=321, peso_g=450, edad_recomendada='A partir de 12 años', narradores=['Eva Voz'], duracion_audiolibro_min=750)
        self.assertNotIn('Más datos de la edición', page)  # plegado no lo abría nadie (David, 26/12)
        section = page[page.index('aria-labelledby="ficha-tecnica"'):]
        section = section[:section.index('</section>')]
        for row in ('<dt>Páginas</dt><dd>321</dd>', '<dt>Peso</dt><dd>450 g</dd>', '<dt>Idioma</dt>', '<dt>Formato</dt>',
                    '<dt>Edad recomendada</dt><dd>A partir de 12 años</dd>', '<dt>Duración del audiolibro</dt><dd>12 h 30 min</dd>'):
            self.assertIn(row, section)
        labels = re.findall('<dt>(.*?)</dt>', section)
        self.assertEqual(len(labels), len(set(labels)), 'una fila repetida')
        self.assertLess(page.index('catalogue-synopsis-heading'), page.index('id="ficha-tecnica"'))
        self.assertIn('Lo narra Eva Voz y dura 12 h 30 min.', page)
        self.assertIn('La edad recomendada en Amazon es a partir de 12 años.', page)

    def test_orden_de_la_saga_en_las_preguntas_solo_sin_huecos(self):
        tomos = [{**self.original, 'id': f's{n}', 'titulo': f'Tomo {n} (Serie [edición de lujo] {n}): Con regalo'} for n in (1, 2, 3)]
        antes = m.saga_of
        try:
            m.saga_of = lambda data, b: ('Serie', [(n, [x]) for n, x in enumerate(tomos, 1)], 1)
            pregunta, respuesta = m.saga_faq(tomos[1], self.data)
            self.assertEqual(pregunta, '¿Cuántos libros son y en qué orden se lee la saga «Serie»?')
            self.assertEqual(respuesta, 'Tomo 2 es el libro 2 de la saga «Serie», que en este catálogo tiene 3. Orden de lectura: 1. Tomo 1; 2. Tomo 2; 3. Tomo 3.')
            m.saga_of = lambda data, b: ('Serie', [(3, [tomos[1]]), (4, [tomos[2]])], 0)
            self.assertEqual(m.saga_faq(tomos[1], self.data), ('¿Qué número de la saga «Serie» es Tomo 2?',
                                                               'Tomo 2 es el libro 3 de la saga «Serie». Después, Tomo 3 (libro 4).'))
        finally:
            m.saga_of = antes

    def test_la_pagina_de_autor_dice_cuantos_libros_son_y_el_orden(self):
        tomos = [{**self.original, 'id': f's{n}', 'titulo': f'Tomo {n} (Serie {n})', 'fecha_publicacion': f'202{n + 4}-03-01'} for n in (1, 2, 3)]
        entregas = [(n, [x]) for n, x in enumerate(tomos, 1)]
        antes, ancla = m.saga_of, m.data_anchor
        try:
            m.data_anchor = lambda books: '2026-12-26'
            m.saga_of = lambda data, b: ('Serie', entregas, 0)
            self.assertEqual(m.author_saga_faq(self.data, tomos), [('¿Cuántos libros son y en qué orden se lee «Serie»?',
                             'En este catálogo son 3 libros. Orden de lectura: 1. Tomo 1; 2. Tomo 2; 3. Tomo 3 (sale el 1 de marzo de 2027).')])
            propia = {'faq': [{'pregunta': '¿En qué orden se lee la Serie de Ana?', 'respuesta': 'Por orden.'}]}
            self.assertEqual(m.author_saga_faq(self.data, tomos, propia), [])
            m.saga_of = lambda data, b: ('Serie', entregas[1:], 0)  # falta el primero: no se dice «orden de lectura»
            self.assertEqual(m.author_saga_faq(self.data, tomos), [])
        finally:
            m.saga_of, m.data_anchor = antes, ancla

    def test_empieza_aqui_en_la_cabecera_del_autor(self):
        libro = {**self.original, 'titulo': 'Marfil (Enfrentados 1)', 'fecha_publicacion': '2020-01-01'}
        own = {'por_donde_empezar': [{'titulo': 'Marfil', 'motivo': 'Abre la saga. Luego viene Ébano.'}]}
        anchor = m.data_anchor(m.published_books(self.data))
        card = m.author_start_card(own, [libro], anchor)
        self.assertIn('Empieza aquí', card)
        self.assertIn('<p>Abre la saga.</p>', card)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', card)
        self.assertIn('href="#empezar"', card)
        self.assertEqual(m.author_start_card(own, [{**libro, 'fecha_publicacion': '2999-01-01'}], anchor), '')
        self.assertEqual(m.author_start_card(own, [{**libro, 'titulo': 'Otro'}], anchor), '')
        self.assertEqual(m.author_start_card(None, [libro], anchor), '')
        especial = {**libro, 'id': 'especial', 'slug': 'marfil-especial', 'titulo': 'Marfil (edición limitada Black Friday) (Enfrentados 1)'}
        self.assertEqual(m.edition_key(especial['titulo']), m.edition_key(libro['titulo']))
        for orden in ([especial, libro], [libro, especial]):
            self.assertIn(f'href="{m.url(libro)}"', m.author_start_card(own, orden, anchor))

    def test_puesto_en_mas_vendidos_solo_si_es_bueno(self):
        def ranks(*xs):
            return {'mas_vendidos_amazon': {'fecha': '2026-12-26', 'puestos': [{'categoria': c, 'puesto': p} for c, p in xs]}}
        self.assertIn('<strong>Nº 3 más vendido</strong> en Fantasía', m.bestseller_line(ranks(('Libros', 1), ('Terror', 80), ('Fantasía', 3))))
        self.assertEqual(m.bestseller_line(ranks(('Terror', 80))), '')
        self.assertEqual(m.bestseller_line({}), '')

    def test_empieza_a_leer_en_la_ficha(self):
        self.assertNotIn('Empieza a leer', self.render())
        self.assertIn('Empieza a leer', self.render(fragmento_url='https://www.penguinlibros.com/es/x/fragmento'))

    def test_boton_ver_en_amazon(self):
        page = self.render()
        buy = re.search(r'<a class="catalogue-buy-link" href="([^"]+)"[^>]*aria-label="([^"]*)"[^>]*rel="([^"]+)"[^>]*>([^<]*)', page)
        self.assertRegex(buy[4], r'^Ver en Amazon( · \d+,\d{2} €)? $')
        self.assertTrue(buy[2].startswith(buy[4].strip()), 'el nombre accesible empieza por el texto visible')
        self.assertIn('sponsored', buy[3].split())
        self.assertIn('nofollow', buy[3].split())
        self.assertEqual(htmllib.unescape(buy[1]), m.amazon_destination(self.original))
        self.assertIn('tag=davidporto-21', htmllib.unescape(buy[1]))

    def test_recursos_oficiales_solo_si_los_tiene(self):
        sin = visible_text(self.render(recursos_oficiales=[]))
        for rotulo in ('Ficha de la editorial', 'Guía de lectura', 'Empieza a leer', 'Leer un avance'):
            self.assertNotIn(rotulo, sin)
        page = self.render(recursos_oficiales=[FICHA, FRAGMENTO])
        self.assertIn('Ficha de la editorial', visible_text(page))
        self.assertIn(f'href="{PENGUIN}"', page)
        self.assertIn(f'href="{FRAGMENTO["url"]}"', page)
        self.assertNotIn('Guía de lectura', visible_text(page))
        libro = next(n for d in re.findall(r'<script type="application/ld[+]json"[^>]*>(.*?)</script>', page, re.S)
                     for n in json.loads(d).get('@graph', []) if n.get('@type') in ('Book', ['Book', 'Product']))
        self.assertIn(PENGUIN, libro['sameAs'])


if __name__ == '__main__':
    unittest.main()
