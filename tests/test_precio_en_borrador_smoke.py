"""Un libro que no está publicado no lleva precio (contrato test_market_catalogue_offer_references).

02/01/2027, Contratos del catálogo rojo en main (run 53300426945): #3745 retiró a borrador isbn-9788497429009 («Cuentos
de la selva», edición repetida) y #3751 isbn-9788415821168 («Naruto Català n. 11/72»), los dos fuera de la cuarentena,
que sí quita el precio al retirar (reading_quarantine.unprice). El ebook del primero y los dos formatos del segundo
conservaron su precio. La regla `precio_en_borrador` de reparar_en_origen lo quita en la carga y en la publicación.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reparar_en_origen  # noqa: E402
from contrato_libros import incumplen  # noqa: E402

CASOS = ('isbn-9788497429009', 'isbn-9788415821168')


def libro(ident, estado, precios):
    return {'id': ident, 'isbn13': ident[5:], 'estado': estado, 'titulo': 'Cuentos de la selva',
            'formatos_compra': [{'formato': f, 'url': f'https://www.amazon.es/dp/{i:010d}', 'fecha_verificacion': '2027-01-01',
                                 **({'precio_centimos': p} if p else {})} for i, (f, p) in enumerate(precios)]}


class PrecioEnBorrador(unittest.TestCase):
    def test_los_borradores_del_02_01_pierden_el_precio_y_conservan_la_oferta(self):
        selva = libro(CASOS[0], 'borrador', [('tapa-blanda', None), ('ebook', 94), ('audiolibro', None)])
        selva['formatos_compra'][1]['precio_referencia_centimos'] = 120
        naruto = libro(CASOS[1], 'borrador', [('tapa-blanda', 807), ('ebook', 474)])
        for book in (selva, naruto):
            self.assertTrue(reparar_en_origen.detecta_precio_en_borrador(book))
        reparar_en_origen.reparar_uno_a_uno([selva, naruto])
        for book in (selva, naruto):
            with self.subTest(book=book['id']):
                self.assertIsNone(reparar_en_origen.detecta_precio_en_borrador(book))
                self.assertEqual(reparar_en_origen.sin_reparar(book), [])
                self.assertTrue(all('precio_centimos' not in o and 'precio_referencia_centimos' not in o
                                    for o in book['formatos_compra']))
        self.assertEqual(len(naruto['formatos_compra']), 2)  # la oferta sigue: si se vuelve a publicar, el barrido la reprecia

    def test_un_publicado_conserva_su_precio(self):
        book = libro(CASOS[0], 'publicado', [('ebook', 94)])
        antes = copy.deepcopy(book)
        self.assertIsNone(reparar_en_origen.detecta_precio_en_borrador(book))
        reparar_en_origen.reparar_uno_a_uno([book])
        self.assertEqual(book['formatos_compra'][0].get('precio_centimos'), antes['formatos_compra'][0]['precio_centimos'])

    def test_formatos_raros_no_tumban_el_lote(self):
        for formatos in (None, [], ['texto'], [None, {'formato': 'ebook', 'precio_centimos': 5}]):
            with self.subTest(formatos=formatos):
                book = {'id': 'isbn-x', 'estado': 'borrador', 'formatos_compra': formatos}
                reparar_en_origen.reparar_uno_a_uno([book])
                self.assertIsNone(reparar_en_origen.detecta_precio_en_borrador(book))

    def test_ningun_libro_sin_publicar_del_catalogo_lleva_precio(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        incumplen('precio en un libro sin publicar',
                  {b['id']: motivo for b in catalogue['libros'] if (motivo := reparar_en_origen.detecta_precio_en_borrador(b))})


if __name__ == '__main__':
    unittest.main()
