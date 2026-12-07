"""Contratos sin red (tests/sin_red/sitecustomize.py): fuera de la máquina se corta y se anota; el bucle local no."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIN_RED = ROOT / 'tests' / 'sin_red'

PRUEBA = r'''
import socket, socketserver, threading, urllib.request
resultado = []
try:
    socket.create_connection(('example.com', 80), timeout=5)
    resultado.append('nombre:sale')
except OSError as exc:
    resultado.append('nombre:' + type(exc).__name__)
try:
    socket.create_connection(('93.184.215.14', 443), timeout=5)
    resultado.append('ip:sale')
except OSError as exc:
    resultado.append('ip:' + type(exc).__name__)
try:
    urllib.request.urlopen('https://example.com/', timeout=5)
    resultado.append('url:sale')
except OSError as exc:
    resultado.append('url:' + type(getattr(exc, 'reason', exc)).__name__)

class Eco(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(b'ok')

with socketserver.TCPServer(('127.0.0.1', 0), Eco) as srv:
    threading.Thread(target=srv.handle_request, daemon=True).start()
    with socket.create_connection(('localhost', srv.server_address[1]), timeout=5) as c:
        resultado.append('local:' + c.recv(2).decode())
print(' '.join(resultado))
'''


def correr(activo, log):
    env = dict(os.environ, PYTHONPATH=str(SIN_RED), CONTRATOS_SIN_RED='1' if activo else '0',
               CONTRATOS_RED_LOG=str(log), CONTRATO_ACTUAL='tests/test_x.py')
    hecho = subprocess.run([sys.executable, '-c', PRUEBA], env=env, capture_output=True, text=True, timeout=60,
                           check=False)
    return hecho.stdout.strip(), hecho.stderr


class ContratosSinRedTest(unittest.TestCase):
    def test_corta_lo_externo_lo_anota_y_deja_el_bucle_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'red'
            salida, err = correr(True, log)
            self.assertEqual(salida, 'nombre:RedBloqueada ip:RedBloqueada url:RedBloqueada local:ok', err)
            lineas = log.read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(lineas), 3)
            self.assertTrue(all(linea.startswith('tests/test_x.py\t') for linea in lineas), lineas)
            self.assertIn('example.com:80', lineas[0])

    def test_sin_la_variable_no_toca_nada(self):
        sonda = ('import socket, sitecustomize; '
                 'print(sitecustomize.ACTIVO, socket.getaddrinfo.__module__, socket.socket.connect.__qualname__)')
        env = dict(os.environ, PYTHONPATH=str(SIN_RED), CONTRATOS_SIN_RED='0')
        salida = subprocess.run([sys.executable, '-c', sonda], env=env, capture_output=True, text=True, timeout=60,
                                check=False)
        self.assertEqual(salida.stdout.split(), ['False', 'socket', 'socket.connect'], salida.stderr)

    def test_el_runner_lo_activa_para_cada_contrato(self):
        texto = (ROOT / 'scripts' / 'run-python-contracts.sh').read_text(encoding='utf-8')
        self.assertIn('tests/sin_red', texto)
        self.assertIn('CONTRATOS_SIN_RED="${CONTRATOS_SIN_RED:-1}"', texto)
        # Las dos formas (guion y subrayado) lanzan python con CONTRATO_ACTUAL, con o sin supervisor (timeout) delante.
        self.assertEqual(len(re.findall(r'CONTRATO_ACTUAL="\$f" [^\n]*\bpython\b', texto)), 2)


if __name__ == '__main__':
    unittest.main()
