"""La mitad de las fichas con precio vigente se declaran `Product` además de `Book`; el resto, igual que siempre."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import medir_prueba_producto as medidor  # noqa: E402

spec = importlib.util.spec_from_file_location('jsonld_formatos_base', ROOT / 'tests/test_book_jsonld_formatos_saga.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

PRUEBA = next(f'sint-{n}' for n in range(50) if medidor.en_prueba(f'sint-{n}'))
CONTROL = next(f'sint-{n}' for n in range(50) if not medidor.en_prueba(f'sint-{n}'))


def nodo(slug, precio=1890):
    html = base.render(base.ficha(slug, [base.formato('tapa-blanda', 1, precio)]))
    return base.book_node(html), html


class TipoDeLaFichaTest(unittest.TestCase):
    def setUp(self):
        base.builder.WORK_EDITIONS.clear()
        base.builder.WORK_OF.clear()
        base.builder.AUTHOR_TEXTS.clear()

    def test_con_precio_y_en_la_prueba_es_libro_y_producto_con_nombre_y_oferta(self):
        n, html = nodo(PRUEBA)
        self.assertEqual(n['@type'], ['Book', 'Product'])
        self.assertTrue(n['name'])
        self.assertEqual(n['offers']['priceCurrency'], 'EUR')
        self.assertIn('property="og:type" content="book"', html)  # la cabecera sigue reconociendo el libro

    def test_sin_precio_vigente_nunca_es_producto(self):
        n, _ = nodo(PRUEBA, None)
        self.assertEqual(n['@type'], 'Book')
        self.assertNotIn('offers', n)

    def test_el_control_no_cambia(self):
        self.assertEqual(nodo(CONTROL)[0]['@type'], 'Book')

    def test_constructor_y_medidor_reparten_igual(self):
        for n in range(200):
            self.assertEqual(base.builder.en_prueba_producto({'slug': f'libro-{n}'}), medidor.en_prueba(f'libro-{n}'))


class MedidorTest(unittest.TestCase):
    @staticmethod
    def informe(*filas):
        return {'todas_las_paginas': [{'keys': [f'https://x.es/recomendaciones/{r}'], 'clicks': c, 'impressions': i,
                                       'position': 8} for r, c, i in filas]}

    def test_resta_el_cambio_del_control_y_solo_mira_paginas_comunes(self):
        antes = self.informe((f'libros/{PRUEBA}/', 10, 1000), (f'libros/{CONTROL}/', 10, 1000), ('autores/x/', 9, 9))
        despues = self.informe((f'libros/{PRUEBA}/', 20, 1000), (f'libros/{PRUEBA}/#resenas', 10, 1000),
                               (f'libros/{CONTROL}/', 12, 1000), ('libros/solo-despues/', 500, 1000))
        res = medidor.comparar(antes, despues)
        self.assertEqual(res['producto']['despues']['impresiones'], 2000)
        self.assertAlmostEqual(res['efecto_ctr'], 0.005 - 0.002)
        self.assertGreater(res['ruido'], res['efecto_ctr'])

    def test_sin_paginas_no_falla(self):
        self.assertEqual(medidor.comparar({}, {})['efecto_ctr'], 0)


if __name__ == '__main__':
    unittest.main()
