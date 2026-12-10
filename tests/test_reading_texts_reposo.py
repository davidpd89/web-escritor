"""El Edge del chat web se cierra cuando el bucle lleva REPOSO_S esperando sin lotes (10/12, memoria)."""
import argparse
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_texts', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class Send:
    def __init__(self):
        self.reposos = 0

    def reposo(self):
        self.reposos += 1
        return True


class ReposoTest(unittest.TestCase):
    def test_esperas_cortas_no_cierran_y_acumuladas_si(self):
        args, dormido = argparse.Namespace(send=Send()), []
        for _ in range(4):
            rt.esperar(args, 60, dormir=dormido.append)
        self.assertEqual(args.send.reposos, 0)
        rt.esperar(args, 60, dormir=dormido.append)
        self.assertEqual(args.send.reposos, 1)
        self.assertEqual(dormido, [60] * 5)

    def test_espera_larga_cierra_antes_de_dormir(self):
        args = argparse.Namespace(send=Send())
        rt.esperar(args, 600, dormir=lambda s: None)
        self.assertEqual(args.send.reposos, 1)

    def test_chatgpt_sin_reposo_solo_duerme(self):
        args, dormido = argparse.Namespace(send=None), []
        rt.esperar(args, 600, dormir=dormido.append)
        self.assertEqual(dormido, [600])

    def test_las_esperas_del_bucle_pasan_por_esperar(self):
        texto = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        cuerpo = texto[texto.index('def consult_batch'):]
        self.assertNotIn('time.sleep(60)', cuerpo)
        self.assertNotIn('time.sleep(600)', cuerpo)
        self.assertNotIn('time.sleep(wait)', cuerpo)
        self.assertIn('streak, args.ocioso = {}, 0', texto)  # un lote hecho reinicia la cuenta


if __name__ == '__main__':
    unittest.main()
