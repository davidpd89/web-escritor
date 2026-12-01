"""30/11: la clave del almacén, guardada desde Windows con CRLF, dejó las cargas sin almacén («error in libcrypto»).

Ejecuta la línea real del flujo con una clave CRLF y exige que escriba los bytes originales.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FLUJO = Path(__file__).resolve().parents[1] / '.github/workflows/reading-catalogue-sync.yml'
DESTINO = '~/.ssh/covers_store'


def bash():
    """En Windows, `bash` del PATH puede ser WSL: se usa el de Git."""
    if os.name != 'nt':
        return shutil.which('bash')
    git = shutil.which('git')
    rutas = [p / 'bin' / 'bash.exe' for p in Path(git).resolve().parents] if git else []
    return next((str(r) for r in rutas if r.is_file()), None)


class ClaveCrlf(unittest.TestCase):
    @unittest.skipUnless(bash(), 'sin bash')
    def test_la_linea_del_flujo_quita_los_cr(self):
        lineas = [linea.strip() for linea in FLUJO.read_text(encoding='utf-8').splitlines()
                  if '"$COVERS_KEY"' in linea and DESTINO in linea]
        self.assertEqual(len(lineas), 1, lineas)
        clave = 'CABECERA\nlinea uno\nlinea dos\nPIE\n'
        for valor in (clave, clave.replace('\n', '\r\n'), clave.rstrip('\n')):
            with self.subTest(valor=valor), tempfile.TemporaryDirectory() as tmp:
                orden = lineas[0].replace(DESTINO, 'salida')
                subprocess.run([bash(), '-c', orden], check=True, cwd=tmp, env={**os.environ, 'COVERS_KEY': valor})
                escrito = (Path(tmp) / 'salida').read_bytes()
                self.assertNotIn(b'\r', escrito)
                self.assertEqual(escrito.rstrip(b'\n'), clave.rstrip('\n').encode())
                self.assertTrue(escrito.endswith(b'\n'))


if __name__ == '__main__':
    unittest.main()
