"""«Otros libros de…» y Kindle Unlimited en la ficha (David, 25/12). Libros sintéticos."""
import unittest
from unittest import mock

from test_ficha_por_donde_empezar import HOY, builder, ficha


class CarruselDelAutor(unittest.TestCase):
    def html(self, books, b, ratings=None):
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'audit_ratings', lambda root=None: ratings or {}):
            return builder.author_carousel(data, b), [x['titulo'] for x in builder.author_carousel_books(data, b)]

    def test_proximos_y_mas_valorados_sin_repetir_obra(self):
        books = [ficha(1, 'Este'), ficha(2, 'Poco leída'), ficha(3, 'Muy leída'), ficha(4, 'La próxima', fecha_publicacion='2027-02-01'),
                 ficha(5, 'Muy leída', formato_edicion='bolsillo'), ficha(6, 'Este', formato_edicion='tapa-dura'), ficha(7, 'De otra', autores=('Otra Firma',))]
        html, titulos = self.html(books, books[0], {books[2]['id']: (4.5, 900), books[1]['id']: (5.0, 3)})
        self.assertEqual(titulos, ['La próxima', 'Muy leída', 'Poco leída'])
        self.assertIn('<h2 id="author-books">Otros libros de Autora Sintética</h2>', html)
        self.assertIn('aria-controls="author-books-list"', html)

    def test_con_menos_de_tres_no_hay_carrusel(self):
        books = [ficha(1, 'Este'), ficha(2, 'Uno'), ficha(3, 'Dos')]
        self.assertEqual(self.html(books, books[0]), ('', []))

    def test_kindle_unlimited_solo_si_se_vio_hace_poco(self):
        oferta = {'ebook': {'formato': 'ebook', 'precio_centimos': 499, 'url': 'https://www.amazon.es/dp/B0DP5K257N?tag=prueba-21'}}
        with mock.patch.object(builder, 'HOY', HOY):
            for seen, texto in (('2026-12-10', '</strong> Incluido: léelo con la prueba gratis'), ('2026-10-01', '<strong>Kindle Unlimited</strong> Prueba gratis'), (None, '<strong>Kindle Unlimited</strong> Prueba gratis')):
                b = ficha(1, 'Este', **({'formatos_en_suscripcion': {'ebook': seen}} if seen else {}))
                self.assertIn(texto, builder.trial_links(b, oferta))


if __name__ == '__main__':
    unittest.main()
