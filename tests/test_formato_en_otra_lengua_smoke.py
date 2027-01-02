import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reparar_en_origen  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
from reading_formato_idioma import detecta_formato_en_otra_lengua, repara_formato_en_otra_lengua  # noqa: E402


def libro(isbn, idiomas, asins):
    return {'id': f'isbn-{isbn}', 'isbn13': isbn, 'estado': 'publicado', 'titulo': 'T', 'idioma': 'es',
            'otros_idiomas': [{'idioma': c, 'asin': a} for c, a in idiomas],
            'formatos_compra': [{'formato': f, 'url': f'https://www.amazon.es/dp/{a}'} for f, a in asins]}


class FormatoEnOtraLengua(unittest.TestCase):
    def asins(self, book):
        return [o['url'][-10:] for o in book['formatos_compra']]

    def test_el_kindle_en_ingles_no_es_el_kindle_de_la_ficha(self):
        book = libro('9788466355513', [('en', 'B004GUS9DS')], [('bolsillo', '8466355510'), ('ebook', 'B004GUS9DS')])
        self.assertTrue(detecta_formato_en_otra_lengua(book))
        reparar_en_origen.reparar_uno_a_uno([book])
        self.assertEqual(self.asins(book), ['8466355510'])
        self.assertEqual(book['asin_ajenos'], ['B004GUS9DS'])  # la lectura siguiente no lo vuelve a poner
        self.assertEqual(len(book['otros_idiomas']), 1)        # sigue siendo la traducción de la obra
        self.assertIsNone(detecta_formato_en_otra_lengua(book))

    def test_la_propia_edicion_no_es_una_traduccion_de_si_misma(self):
        book = libro('9788466355513', [('en', '8466355510')], [('bolsillo', '8466355510')])
        self.assertEqual(repara_formato_en_otra_lengua(book), 1)
        self.assertNotIn('otros_idiomas', book)
        self.assertEqual(self.asins(book), ['8466355510'])

    def test_un_isbn_defectuoso_no_tumba_el_lote(self):
        for malo in ('97884123456X0', '978841234567', '978-84-1234567', '', None):
            book = libro(malo, [('en', 'B004GUS9DS')], [('bolsillo', '8466355510')])
            reparar_en_origen.reparar([book, libro('9788466355513', [], [('bolsillo', '8466355510')])])
            self.assertEqual(self.asins(book), ['8466355510'])

    def test_un_asin_que_no_es_texto_no_tumba_el_lote(self):
        for malo in ([], {}, None, 7):
            with self.subTest(malo=malo):
                book = libro('9788466355513', [('en', malo), ('en', 'B004GUS9DS')], [('bolsillo', '8466355510'), ('ebook', 'B004GUS9DS')])
                reparar_en_origen.reparar([book])
                self.assertEqual(self.asins(book), ['8466355510'])

    def test_un_isbn_hispano_en_otra_lengua_solo_es_creible_si_es_peninsular(self):
        # Rebeca 8475309380 («francés») y La Silla del Águila 9681912020 («inglés») son ediciones en castellano;
        # Choque de reyes 8420409812 sí es la edición catalana.
        for lengua, asin, se_queda in (('fr', '8475309380', True), ('en', '9681912020', True), ('ca', '8420409812', False)):
            with self.subTest(asin=asin):
                book = libro('9788466355513', [(lengua, asin)], [('tapa-blanda', asin), ('bolsillo', '8466355510')])
                repara_formato_en_otra_lengua(book)
                self.assertEqual(asin in self.asins(book), se_queda)
                self.assertEqual('otros_idiomas' in book, not se_queda)

    def test_la_edicion_inglesa_de_una_editorial_espanola_sigue_siendo_traduccion(self):
        # Cuento de Luz publica «Hermanos» también en inglés (8418302461): sin botón de compra, la lengua se respeta.
        book = libro('9788418302442', [('en', '8418302461')], [('tapa-dura', '8418302445')])
        self.assertIsNone(detecta_formato_en_otra_lengua(book))

    def test_ningun_libro_publicado_vende_una_traduccion_como_su_formato(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        incumplen('formato de compra de una edición en otra lengua',
                  {b['id']: motivo for b in catalogue['libros']
                   if b.get('estado') == 'publicado' and (motivo := detecta_formato_en_otra_lengua(b))})


if __name__ == '__main__':
    unittest.main()
