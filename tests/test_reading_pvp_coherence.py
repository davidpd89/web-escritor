"""El PVP editorial y el precio de Amazon de la misma encuadernación tienen que ser coherentes.

Con la ley del precio fijo, Amazon vende un libro nuevo a su PVP o hasta un 5 % por debajo. Si lo vende a más de
1,5 veces el PVP, el PVP se extrajo mal. 2026-11-04: Nórdica publica en el JSON-LD el precio del ebook que vende su
tienda, y 14 fichas mostraban un PVP de ebook (10,99 €) para un papel de 21,50 €.

Lo repara cada carga (reparar_en_origen.pvp_incoherente quita ese PVP): aquí se mide el catálogo ya reparado, porque
un solo libro (isbn-9783692960166, 24/12/2026) dejó main en rojo y la carga siguiente parada.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from contrato_libros import incumplen  # noqa: E402


def incoherent(books):
    return {b['id']: motivo for b in books if (motivo := origen.detecta_pvp_incoherente(b))}


class PvpCoherence(unittest.TestCase):
    def test_detects_ebook_price_stored_as_pvp(self):
        book = {'id': 'x', 'pvp_centimos': 1099, 'formato_edicion': 'tapa-blanda',
                'formatos_compra': [{'formato': 'tapa-blanda', 'precio_centimos': 2042},
                                    {'formato': 'ebook', 'precio_centimos': 1044}]}
        self.assertEqual(incoherent([book]), {'x': 'tapa-blanda a 2042 céntimos con PVP 1099'})
        book['pvp_centimos'] = 2150
        self.assertEqual(incoherent([book]), {})

    def test_la_carga_quita_el_pvp_que_no_cuadra_y_conserva_el_precio(self):
        book = {'id': 'isbn-9783692960166', 'pvp_centimos': 1699, 'pvp_fecha_verificacion': '2026-12-21',
                'formato_edicion': 'tapa-blanda', 'formatos_compra': [{'formato': 'tapa-blanda', 'precio_centimos': 2707}]}
        self.assertEqual(origen.REGLAS['pvp_incoherente'].repara(book, origen.Contexto()), 1)
        self.assertEqual(incoherent([book]), {})
        self.assertNotIn('pvp_centimos', book)
        self.assertEqual(book['formatos_compra'][0]['precio_centimos'], 2707)

    def test_tras_reparar_ningun_pvp_contradice_a_amazon(self):
        books = catalogue_store.load(ROOT / 'data' / 'reading-catalogue.json')['libros']
        for book in books:
            if origen.detecta_pvp_incoherente(book):
                origen.repara_pvp_incoherente(book, origen.Contexto())
        incumplen('PVP coherente con Amazon', incoherent(books))


if __name__ == '__main__':
    unittest.main()
