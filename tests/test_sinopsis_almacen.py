"""Sinopsis recogidas fuera de la carga: se guardan sin tocar el catálogo y se colocan sin red."""
import sys
import unittest
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_estado
import sinopsis_almacen as sa
from test_sinopsis_ttl import ficha, libro

HOY = date(2026, 12, 25)
A, B, C = '9788491058571', '9788408331148', '9788419848260'


class Almacen(unittest.TestCase):
    def recoger(self, respuestas, almacen=None, segundos=60, reloj=None):
        self.catalogo = {'libros': [libro(i, '2026-12-26') for i in (A, B, C)]}
        self.pedidos, self.guardados, almacen = [], [], {} if almacen is None else almacen

        def consulta(isbn):
            self.pedidos.append(isbn)
            r = respuestas.get(isbn, '')
            if isinstance(r, Exception):
                raise r
            return r
        cuenta = sa.recoger(self.catalogo, almacen, HOY, consulta=consulta, segundos=segundos,
                            guardar=lambda a, c: self.guardados.append(dict(a)), **({'reloj': reloj} if reloj else {}))
        return cuenta, almacen

    def test_recoge_apunta_lo_que_no_hay_y_no_toca_el_catalogo(self):
        cuenta, almacen = self.recoger({A: ficha(A), B: '', C: None})
        self.assertEqual((cuenta['encontradas'], cuenta['sin_sinopsis'], cuenta['errores']), (1, 1, 1))
        self.assertEqual(almacen[B], {'hasta': '2026-12-26', 'mirado': '2026-12-25', 'miradas': ['todostuslibros']},
                         'sale mañana: se vuelve a mirar el día de su salida, no a los 30 días')
        self.assertNotIn(C, almacen, 'un fallo pasajero vuelve en la próxima pasada')
        self.assertFalse(any('sinopsis_breve' in b for b in self.catalogo['libros']))
        self.assertEqual(self.guardados[-1], almacen)
        self.assertEqual(sa.aplicar(self.catalogo, almacen), 1)
        puesto = next(b for b in self.catalogo['libros'] if b['isbn13'] == A)
        self.assertEqual(puesto['sinopsis_tipo'], 'extracto_editorial')
        self.assertTrue(puesto['sinopsis_fuente_url'].endswith(A))
        self.assertEqual(sa.aplicar(self.catalogo, almacen), 0, 'no pisa una sinopsis puesta')
        sa.podar(self.catalogo, almacen)
        self.assertEqual(set(almacen), {B})

    def test_no_repite_lo_ya_pedido(self):
        self.recoger({}, almacen={A: '2027-01-24', B: {'url': 'https://x', 'breve': 'b', 'completa': 'c'}, C: '2026-12-20'})
        self.assertEqual(self.pedidos, [C], 'solo el reintento vencido')

    def test_un_freno_de_la_fuente_para_y_guarda(self):
        cuenta, _ = self.recoger({i: HTTPError('https://x', 429, 'x', {}, None) for i in (A, B, C)})
        self.assertEqual((cuenta['freno'], len(self.pedidos), len(self.guardados)), (1, 1, 1))

    def test_respeta_el_plazo(self):
        horas = iter(range(0, 10_000, 40))
        self.recoger({}, segundos=60, reloj=lambda: next(horas))
        self.assertLess(len(self.pedidos), 3)

    def test_el_estado_de_la_ingesta_conserva_el_fichero(self):
        self.assertIn(sa.NOMBRE, catalogo_estado.AJENOS)
        self.assertIn('sinopsis-revision.json', catalogo_estado.AJENOS)


if __name__ == '__main__':
    unittest.main()
