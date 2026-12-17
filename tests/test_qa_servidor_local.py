"""qa/servidor_local.py: el servidor local de QA se para siempre y nadie tiene que adivinar si 4173 quedó ocupado."""
import importlib.util
import socket
import subprocess
import sys
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('servidor_local', ROOT / 'qa' / 'servidor_local.py')
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class ServidorLocal(unittest.TestCase):
    def test_sirve_dentro_y_deja_el_puerto_libre_fuera(self):
        p = puerto_libre()
        with sl.servidor_local(p) as origen:
            self.assertEqual(origen, f'http://127.0.0.1:{p}')
            self.assertTrue(sl.escucha(p))
            self.assertEqual(urllib.request.urlopen(origen + '/robots.txt', timeout=10).status, 200)
        self.assertFalse(sl.escucha(p))
        self.assertFalse(sl._marca(p).exists())

    def test_una_excepcion_dentro_tambien_lo_para(self):
        p = puerto_libre()
        with self.assertRaises(KeyError):
            with sl.servidor_local(p):
                raise KeyError('fallo de la QA')
        self.assertFalse(sl.escucha(p))

    def test_puerto_ocupado_no_se_pisa_ni_se_mata(self):
        with socket.socket() as ajeno:
            ajeno.bind(('127.0.0.1', 0))
            ajeno.listen()
            p = ajeno.getsockname()[1]
            with self.assertRaises(sl.ServidorOcupado):
                with sl.servidor_local(p):
                    pass
            self.assertTrue(sl.escucha(p))          # el ajeno sigue vivo
            self.assertEqual(sl.estado(p), 0)       # y se dice que el dueño es desconocido
            self.assertEqual(sl.parar(p), 1)        # parar no toca lo que no arrancó esta herramienta

    def test_puertos_de_los_navegadores_de_david_estan_prohibidos(self):
        for n in (9224, 9240, 9261, 9263, 9265, 80, 70000):
            with self.assertRaises(ValueError):
                sl.puerto_valido(n)

    def test_correr_exporta_qa_origin_y_devuelve_el_codigo(self):
        p = puerto_libre()
        r = subprocess.run([sys.executable, str(ROOT / 'qa' / 'servidor_local.py'), 'correr', '--puerto', str(p), '--',
                            sys.executable, '-c',
                            'import os,sys,urllib.request as u;o=os.environ["QA_ORIGIN"];u.urlopen(o+"/robots.txt",timeout=10);sys.exit(7)'],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 7, r.stderr)
        self.assertFalse(sl.escucha(p))

    def test_estado_libre(self):
        self.assertEqual(sl.estado(puerto_libre()), 1)


if __name__ == '__main__':
    unittest.main()
