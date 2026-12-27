"""«¿Se puede leer X gratis o en PDF?»: solo en libros publicados con edición Kindle, y sin prometer una copia gratis."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_book_jsonld_formatos_saga import HOY, builder, ficha, formato  # noqa: E402

PREGUNTA = '¿Se puede leer Libro Sintético kindle gratis o en PDF?'


def respuestas(formatos, **extra):
    with mock.patch.object(builder, 'HOY', HOY):
        return dict(builder.book_faq(ficha('kindle', formatos, **extra)))


class GratisOPdf(unittest.TestCase):
    def test_con_kindle_dice_donde_leerlo_legalmente(self):
        texto = respuestas([formato('ebook', 1, 799)])[PREGUNTA]
        self.assertIn('no enlazamos copias en PDF', texto)
        self.assertIn('eBiblio', texto)
        self.assertNotIn('Unlimited', texto)

    def test_kindle_unlimited_solo_si_amazon_lo_ofrecia_hace_poco(self):
        texto = respuestas([formato('ebook', 1, 799)], formatos_en_suscripcion={'ebook': HOY})[PREGUNTA]
        self.assertIn('Con Kindle+ (antes Kindle Unlimited) se lee sin pagarlo aparte', texto)
        self.assertNotIn('Unlimited', respuestas([formato('ebook', 1, 799)], formatos_en_suscripcion={'ebook': '2026-01-01'})[PREGUNTA])

    def test_sin_kindle_o_sin_publicar_no_sale(self):
        self.assertNotIn(PREGUNTA, respuestas([formato('tapa-blanda', 2, 1995)]))
        self.assertNotIn(PREGUNTA, respuestas([formato('ebook', 1, 799)], fecha_publicacion='2027-02-01'))


if __name__ == '__main__':
    unittest.main()
