"""El lote siguiente se prepara mientras la IA escribe (reading-texts.Lotes): al llegar la respuesta solo hay que enviar."""
import importlib.util
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_texts_lotes', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class LotesAdelantados(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = Path(d.name) / 'out'
        self.out.mkdir()
        self.libros = [{'id': f'isbn-{i}', 'autores': [f'A{i}'], 'titulo': f'T{i}'} for i in range(8)]
        self.hechos, self.hilos = [], []

        def pendientes(data, out=None, state=None, only=None):
            return [b for b in self.libros if b['id'] not in self.hechos and (only is None or b['id'] in only)]

        def guardar(payloads, rows, state, out=None, origen=None):
            self.hilos.append(threading.current_thread().name)
            time.sleep(self.tarda)
            self.hechos += [p['id'] for p in payloads]
            return len(payloads), 0
        self.tarda = 0
        for nombre, valor in (('pending', pendientes), ('payload', lambda data, b: b), ('save_results', guardar),
                              ('cabe_en_el_chat', lambda ps, state, tope: ps), ('worn_section', lambda **k: '')):
            p = mock.patch.object(rt, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        args = SimpleNamespace(batch=2, max_books=100, refresh_data=False, send=None)
        self.lotes = rt.Lotes(args, self.out, {}, self.out.parent / 'estado.json', 'ia', 'ia:1', time.time() + 60)
        self.lotes.data, self.lotes.adelantar = {}, True

    def reservas(self):
        return {p.name for p in (self.out / '.reservas').glob('isbn-*')}

    def test_responde_sin_esperar_a_guardar_y_no_repite_ni_pierde_libros(self):
        lote = self.lotes.abrir()
        vistos = [b['id'] for b in lote]
        self.lotes.esperar_hilo()  # la IA tarda más que esto
        self.assertEqual(len(self.reservas()), 4, 'el lote en curso y el siguiente están reservados')
        self.tarda = .5
        antes = time.time()
        lote = self.lotes.siguiente([])
        self.assertLess(time.time() - antes, .3)
        while lote:
            vistos += [b['id'] for b in lote]
            lote = self.lotes.siguiente([])
        self.assertEqual(sorted(vistos), [b['id'] for b in self.libros])
        self.assertEqual(sorted(self.hechos), sorted(vistos))
        self.assertIn('lote-siguiente', self.hilos)
        self.lotes.cerrar()
        self.assertEqual(self.reservas(), set())

    def test_al_cerrar_devuelve_lo_adelantado(self):
        self.lotes.abrir()
        self.lotes.guardar([])
        self.lotes.cerrar()
        self.assertEqual(self.reservas(), set())
        self.assertEqual(len(self.hechos), 2)

    def test_un_fallo_al_guardar_no_se_calla(self):
        self.lotes.abrir()
        with mock.patch.object(rt, 'save_results', side_effect=OSError('disco')):
            self.lotes.siguiente([])
            with self.assertRaises(OSError):
                self.lotes.esperar_hilo()


if __name__ == '__main__':
    unittest.main()
