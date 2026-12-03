"""Precio del botón principal y Offer del JSON-LD: la misma cifra vigente que muestra la caja de formatos (03/12)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_main_offer', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

URL = 'https://www.amazon.es/dp/8433999999?tag=x-21'


def libro(**oferta):
    return {'formato_edicion': 'tapa-blanda',
            'formatos_compra': [{'formato': 'tapa-blanda', 'url': URL, 'fecha_verificacion': '2026-12-02', **oferta},
                                {'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B0ABCDEFGH?tag=x-21',
                                 'precio_centimos': 599, 'fecha_verificacion': '2026-12-02'}]}


class MainOfferTest(unittest.TestCase):
    def test_oferta_del_boton_con_precio_vigente(self):
        o = builder.main_offer(libro(precio_centimos=1890), '2026-12-03')
        self.assertEqual((o['formato'], o['precio_centimos']), ('tapa-blanda', 1890))

    def test_sin_precio_no_hay_oferta_aunque_otro_formato_lo_tenga(self):
        # El ebook tiene precio, pero el botón lleva a la tapa blanda: declarar 5,99 € sería falso.
        self.assertIsNone(builder.main_offer(libro(), '2026-12-03'))

    def test_precio_caducado_no_se_declara(self):
        self.assertIsNone(builder.main_offer(libro(precio_centimos=1890), '2026-12-30'))


if __name__ == '__main__':
    unittest.main()
