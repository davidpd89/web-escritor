"""Varios bucles de textos (ChatGPT, Meta AI, Groq, Gemini) en la misma carpeta no consultan el mismo libro a la vez.

Cada libro en consulta tiene una reserva atómica en `out/.reservas/<id>`; se libera al acabar el lote y caduca si el
proceso muere. Sin red ni navegador.
"""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_texts_reservas', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


def libros(*ids):
    return [{'id': i} for i in ids]


class Reservas(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())

    def test_dos_bucles_se_reparten_la_cola_sin_pisarse(self):
        cola = libros('a', 'b', 'c', 'd')
        primero = texts.next_batch(cola, set(), 2, out=self.out)
        segundo = texts.next_batch(cola, set(), 2, out=self.out)
        self.assertEqual([b['id'] for b in primero], ['a', 'b'])
        self.assertEqual([b['id'] for b in segundo], ['c', 'd'])
        self.assertEqual(texts.next_batch(cola, set(), 2, out=self.out), [])

    def test_liberar_devuelve_los_libros_a_la_cola(self):
        cola = libros('a', 'b')
        texts.next_batch(cola, set(), 2, out=self.out)
        texts.liberar(self.out, ['a'])
        self.assertEqual([b['id'] for b in texts.next_batch(cola, set(), 2, out=self.out)], ['a'])

    def test_la_reserva_de_un_proceso_muerto_caduca(self):
        self.assertTrue(texts.reservar(self.out, 'a'))
        viejo = time.time() - texts.RESERVA_TTL - 60
        os.utime(self.out / '.reservas' / 'a', (viejo, viejo))
        self.assertTrue(texts.reservar(self.out, 'a'))
        self.assertFalse(texts.reservar(self.out, 'a'))

    def test_la_caducidad_cubre_varias_renovaciones_y_no_horas(self):
        # 18/12: con 2 h, reiniciar los carriles dejaba fuera de todos los bucles los autores de los hijos cerrados.
        import inspect
        intervalo = inspect.signature(texts.mantener_reservas).parameters['intervalo'].default
        self.assertGreaterEqual(texts.RESERVA_TTL, 5 * intervalo)
        self.assertLessEqual(texts.RESERVA_TTL, 15 * 60)

    def test_una_reserva_renovada_no_caduca(self):
        with texts.mantener_reservas(self.out, ['a'], intervalo=0.05):
            self.assertTrue(texts.reservar(self.out, 'a'))
            viejo = time.time() - texts.RESERVA_TTL + 5
            os.utime(self.out / '.reservas' / 'a', (viejo, viejo))
            time.sleep(0.3)
            self.assertFalse(texts.reservar(self.out, 'a'))

    def test_los_apartados_solo_si_no_queda_otro(self):
        cola = libros('a', 'b', 'c')
        self.assertEqual([b['id'] for b in texts.next_batch(cola, {'a'}, 5, out=self.out)], ['b', 'c'])
        texts.liberar(self.out, ['b', 'c'])
        self.assertEqual([b['id'] for b in texts.next_batch(cola, {'a', 'b', 'c'}, 5, out=self.out)], ['a', 'b', 'c'])

    def test_las_reservas_no_cuentan_como_textos(self):
        texts.reservar(self.out, 'a')
        self.assertEqual(sorted(self.out.glob('*.json')), [])

    def test_sin_sesion_de_meta_espera_como_la_de_chatgpt(self):
        class SinSesion(RuntimeError):
            pass
        self.assertEqual(texts.idle_seconds(SinSesion()), texts.LOGIN_WAIT)


if __name__ == '__main__':
    unittest.main()
