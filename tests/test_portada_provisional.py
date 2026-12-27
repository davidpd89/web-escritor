"""Portada provisional: un solo componente (scripts/portada_provisional.py) para la web y para la imagen."""
import importlib.util
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import portada_provisional as portada  # noqa: E402
from reading_ttl_source import typographic_cover  # noqa: E402

spec = importlib.util.spec_from_file_location('amazon_audit', ROOT / 'scripts' / 'reading-amazon-audit.py')
AUDIT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(AUDIT)

LIBRO = {'id': 'isbn-9788466396080', 'isbn13': '9788466396080',
         'titulo': 'IV Congreso de la Bajada (Santa Cruz): Libro de actas, volumen III (Actas)',
         'autores': ['Manuel Poggio Capote', 'Antonio Lorenzo Tena', 'Luis Regueira Benítez'],
         'editorial': 'Cartas Diferentes Ediciones',
         'portada_fuente_url': 'https://www.amazon.es/dp/B0TEST', 'autorizacion_o_base_uso': 'Portada tipográfica propia'}


class PortadaProvisionalTest(unittest.TestCase):
    def test_title_drops_the_series_and_splits_the_subtitle(self):
        self.assertEqual(portada.titulo_y_subtitulo(LIBRO['titulo']), ('IV Congreso de la Bajada', 'Libro de actas, volumen III'))
        self.assertEqual(portada.titulo_y_subtitulo('Coraline'), ('Coraline', ''))
        self.assertEqual(portada.titulo_y_subtitulo('(Solo colección)'), ('(Solo colección)', ''))

    def test_long_texts_are_cut_by_word_not_clipped_by_css(self):
        largo = 'palabra ' * 40
        corto, _ = portada.titulo_y_subtitulo(largo)
        self.assertLessEqual(len(corto), portada.MAX_TITULO + 1)
        self.assertTrue(corto.endswith('…'))
        self.assertEqual(portada.recortar('Corto', 10), 'Corto')
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        seccion = css.split('Portada provisional propia', 1)[1].split('/* ----------', 1)[0]
        self.assertIn('.pcover', seccion)
        self.assertNotIn('line-clamp', seccion)

    def test_authors_collapse_after_two(self):
        self.assertEqual(portada.autoria(['A', 'B']), 'A y B')
        self.assertEqual(portada.autoria(LIBRO['autores']), 'Manuel Poggio Capote y otros')
        self.assertEqual(portada.autoria([]), '')

    def test_variant_depends_only_on_the_isbn(self):
        self.assertEqual(portada.variante('9788466396080'), portada.variante('9788466396080'))
        self.assertIn(portada.variante('9788466396080'), portada.VARIANTES)
        self.assertEqual(portada.VARIANTES, ('a',), 'solo la variante A (crema con doble filete), decidida el 11/12/2026')

    def test_html_is_escaped_and_named(self):
        libro = dict(LIBRO, titulo='<b>Uno</b> & "Dos"', editorial='A&B')
        marcado = portada.html(libro)
        self.assertNotIn('<b>', marcado)
        self.assertIn('&lt;b&gt;Uno&lt;/b&gt; &amp; &quot;Dos&quot;', marcado)
        self.assertIn('role="img"', marcado)
        self.assertIn('pcover--a', marcado)
        self.assertIn('aria-hidden="true"', portada.html(libro, ''))
        self.assertNotIn('role="img"', portada.html(libro, ''))

    def test_image_is_paper_with_gold_frame_whatever_the_isbn(self):
        from PIL import Image
        esquinas = set()
        for isbn in ('9788466396080', '9791399234695', '9780000000002', '9781111111118'):
            imagen, previa, medidas = typographic_cover(dict(LIBRO, isbn13=isbn))
            self.assertEqual(medidas, (800, 1200))
            dibujo = Image.open(io.BytesIO(imagen))
            self.assertEqual(dibujo.size, (800, 1200))
            self.assertEqual(Image.open(io.BytesIO(previa)).size[0], 320)
            esquinas.add(dibujo.getpixel((700, 600)))
        # antes cada ISBN daba un fondo de color distinto: ahora siempre papel crema
        self.assertEqual(len(esquinas), 1)
        r, g, b = next(iter(esquinas))
        self.assertTrue(r > 230 and g > 225 and b > 215, f'no es papel crema: {(r, g, b)}')

    def test_image_is_reproducible(self):
        self.assertEqual(typographic_cover(LIBRO)[0], typographic_cover(LIBRO)[0])

    def test_builder_draws_it_for_generated_covers_only(self):
        spec = importlib.util.spec_from_file_location('brc_portada', ROOT / 'scripts/build-reading-catalogue.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        propia = dict(LIBRO, portada_local='/assets/reading-covers/x.webp', portada_ancho=800, portada_alto=1200, edicion='Tapa blanda')
        self.assertIn('class="pcover-box"', m.image(propia))
        self.assertNotIn('<img', m.image(propia))
        editorial = dict(propia, portada_fuente_url='https://images-na.ssl-images-amazon.com/images/I/x.jpg',
                         autorizacion_o_base_uso='Cubierta de la edición tomada de su ficha de Amazon.es')
        self.assertIn('<img class="catalogue-book-cover"', m.image(editorial))
        self.assertNotIn('pcover', m.image(editorial))
        sustituida = dict(propia, portada_sustituida=True)
        self.assertIn('<img', m.image(sustituida))


class TituloProvisionalTest(unittest.TestCase):
    LIBRO = {'estado': 'publicado', 'titulo': 'Untitled Zz1234', 'portada_fuente_url': 'https://m.media-amazon.com/images/I/x.jpg'}

    def test_a_working_title_is_not_on_the_web(self):
        self.assertFalse(portada.en_la_web(self.LIBRO))
        for titulo in ('El faro', 'Untitled', '1984'):
            self.assertTrue(portada.en_la_web({**self.LIBRO, 'titulo': titulo}), titulo)

    def test_the_final_title_from_amazon_replaces_it(self):
        registro = {'estado': 'ok', 'asin': '8400000000', 'titulo_amazon': 'El faro', 'ficha': {}}
        libro = dict(self.LIBRO)
        self.assertIn('titulo', AUDIT.apply_ficha(libro, registro))
        self.assertTrue(portada.en_la_web(libro))
        otro = {**self.LIBRO, 'titulo': 'La torre'}
        AUDIT.apply_ficha(otro, registro)
        self.assertEqual(otro['titulo'], 'La torre')


if __name__ == '__main__':
    unittest.main()
