"""Contrato: con las cargas pausadas a mano, `despachar_carga.sh` no despacha ni falla; en cualquier otro caso, despacha.

29/12/2026: el workflow de la carga estaba desactivado a propósito y el segador pedía otra carga cada hora. GitHub
respondía 422 y dejaba un rojo que no era un fallo."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which('bash')
GH = '''#!/usr/bin/env bash
if [ "$1" = api ]; then
  if [ "$ESTADO" = ilegible ]; then exit 1; fi
  echo "$ESTADO"
else
  echo "$*" >> "$LLAMADAS"
  exit "$SALIDA"
fi
'''


@unittest.skipUnless(BASH and 'system32' not in BASH.lower(), 'sin bash')
class CargaPausada(unittest.TestCase):
    def correr(self, estado, salida='0'):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            (carpeta / 'gh').write_text(GH, encoding='utf-8', newline='\n')
            (carpeta / 'gh').chmod(0o755)
            llamadas, resumen = carpeta / 'llamadas', carpeta / 'resumen'
            entorno = {**os.environ, 'PATH': f'{carpeta}{os.pathsep}{os.environ["PATH"]}', 'ESTADO': estado,
                       'SALIDA': salida, 'LLAMADAS': llamadas.as_posix(), 'GITHUB_REPOSITORY': 'o/r',
                       'GITHUB_STEP_SUMMARY': resumen.as_posix(), 'REPARADOR_APP_ID': ''}
            r = subprocess.run([BASH, 'scripts/despachar_carga.sh', 'reintento'], cwd=ROOT, env=entorno, timeout=60,
                               capture_output=True, text=True, encoding='utf-8')
            leer = [f.read_text(encoding='utf-8') if f.exists() else '' for f in (llamadas, resumen)]
            return r.returncode, *leer

    def test_pausada_a_mano_no_despacha_ni_falla(self):
        codigo, llamadas, resumen = self.correr('disabled_manually')
        self.assertEqual((codigo, llamadas), (0, ''))
        self.assertIn('Cargas pausadas', resumen)
        self.assertNotIn('Carga despachada', resumen)

    def test_activa_o_ilegible_despacha(self):
        for estado in ('active', 'disabled_inactivity', 'ilegible'):
            with self.subTest(estado):
                codigo, llamadas, resumen = self.correr(estado)
                self.assertEqual(codigo, 0)
                self.assertIn('motivo=reintento', llamadas)
                self.assertIn('Carga despachada: reintento', resumen)

    def test_si_el_despacho_falla_se_ve_en_rojo(self):
        codigo, _, resumen = self.correr('active', salida='1')
        self.assertNotEqual(codigo, 0)
        self.assertNotIn('Carga despachada', resumen)


if __name__ == '__main__':
    unittest.main()
