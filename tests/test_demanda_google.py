"""Las búsquedas de Google que ordenan lo que escriben las IA."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import demanda_google as dg  # noqa: E402

WEB = 'https://davidportodiaz.com/recomendaciones/'
INFORME = {'todas_las_paginas': [{'keys': [u], 'impressions': n} for u, n in (
    (WEB + 'autores/ana/', 10), (WEB + 'autores/ana/#sagas', 5), (WEB + 'libros/uno-1/', 7), (WEB + 'autores/', 99), (WEB + 'sagas/el-faro/', 4), ('https://davidportodiaz.com/mapa-del-sitio/', 900))]}


class DemandaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_suma_por_ficha_y_solo_baja_una_vez_por_semana(self):
        self.assertEqual(dg.impresiones('autores', self.base), {})
        self.assertTrue(dg.renovar(self.base, lambda: INFORME))
        self.assertEqual(dg.impresiones('autores', self.base), {'ana': 15})
        self.assertEqual(dg.impresiones('libros', self.base), {'uno-1': 7})
        self.assertFalse(dg.renovar(self.base, lambda: self.fail('no se vuelve a bajar')))

    def test_una_seccion_nueva_no_espera_a_la_semana_siguiente(self):
        dg.renovar(self.base, lambda: INFORME)
        ruta = self.base / dg.FICHERO
        guardado = dg.resenas_lectores.leer(ruta)
        del guardado['paginas']['sagas']
        dg.resenas_lectores.escribir(ruta, guardado)
        self.assertTrue(dg.renovar(self.base, lambda: INFORME))
        self.assertEqual(dg.impresiones('sagas', self.base), {'el-faro': 4})

    def test_sin_red_o_vacio_no_pisa_lo_que_hay(self):
        def sin_red():
            raise OSError
        self.assertFalse(dg.renovar(self.base, sin_red))
        self.assertFalse(dg.renovar(self.base, dict))
        self.assertFalse((self.base / dg.FICHERO).exists())


if __name__ == '__main__':
    unittest.main()
