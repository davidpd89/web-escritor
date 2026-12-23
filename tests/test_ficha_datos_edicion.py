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
        self.assertIn('<h2 id="datos-edicion">Datos de la edición</h2>', m.edition_data_section(FULL))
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


class FichaRenderizada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.data = data
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.original = next(b for b in data['libros'] if b['estado'] == 'publicado' and b.get('isbn13') and m.amazon_destination(b))

    def render(self, **extra):
        book = {k: v for k, v in self.original.items() if k not in ('traductores', 'otros_papeles', 'fragmento_url')}
        return m.render_book(self.data, {**book, **extra}, self.template)

    def test_isbn_no_visible_y_si_en_jsonld_y_meta(self):
        page = self.render()
        isbn = self.original['isbn13']
        # La nota de metodología nombra el ISBN-13 como dato de origen; lo que no se ve es el número.
        self.assertNotIn(isbn, visible_text(page).replace(' ', '').replace('-', ''))
        self.assertNotIn('<dt>ISBN-13</dt>', page)
        ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page)[1])
        book = next(n for n in ld['@graph'] if n['@type'] == 'Book')
        self.assertEqual(book['isbn'], isbn)
        self.assertIn(f'<meta property="book:isbn" content="{isbn}">', page)

    def test_seccion_en_la_ficha_y_filas_vacias_fuera(self):
        page = self.render(traductores=['Luis Traductor'])
        section = page[page.index('<section class="catalogue-edition-data"'):]
        section = section[:section.index('</section>')]
        self.assertIn('<dt>Traducción</dt><dd>Luis Traductor</dd>', section)
        self.assertNotIn('Título original', section)
        self.assertNotIn('Colección', section)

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


if __name__ == '__main__':
    unittest.main()
