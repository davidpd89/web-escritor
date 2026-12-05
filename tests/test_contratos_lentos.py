"""Reparto de contratos por tiempos reales: la lista sale de los logs y los trozos de guion se equilibran."""
import importlib.util
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contratos_lentos', ROOT / 'scripts/contratos_lentos.py')
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)
SCRIPT = (ROOT / 'scripts/run-python-contracts.sh').read_text(encoding='utf-8')

LOG = """2026-12-05T04:10:00.1Z Contratos más lentos:
2026-12-05T04:10:00.1Z 297 s tests/test-reading-publication.py
2026-12-05T04:10:00.2Z ##[group]Tiempos de todos los contratos
2026-12-05T04:10:00.2Z 297 s tests/test-reading-publication.py
2026-12-05T04:10:00.2Z 12 s tests/test-a.py
2026-12-05T04:10:00.2Z ##[endgroup]
2026-12-05T04:10:00.3Z 999 s tests/fuera-del-grupo.py
"""


class ContratosLentos(unittest.TestCase):
    def test_lee_solo_el_grupo_de_tiempos(self):
        self.assertEqual(cl.tiempos_de_log(LOG), {'tests/test-reading-publication.py': 297, 'tests/test-a.py': 12})

    def test_lee_lineas_con_colores_ansi(self):
        log = '##[group]Tiempos de todos los contratos\n\x1b[31m7 s tests/test-b.py\x1b[0m\n##[endgroup]\n'
        self.assertEqual(cl.tiempos_de_log(log), {'tests/test-b.py': 7})

    def test_ordena_por_mediana_y_desempata_por_nombre(self):
        obs = {'tests/b.py': [10, 500, 12], 'tests/a.py': [100], 'tests/c.py': [100]}
        self.assertEqual(cl.ordenar(obs), ['tests/a.py', 'tests/c.py', 'tests/b.py'])

    def test_el_script_imprime_el_grupo_que_se_lee(self):
        self.assertIn("echo '::group::Tiempos de todos los contratos'", SCRIPT)

    @unittest.skipUnless(shutil.which('bash'), 'hace falta bash')
    def test_serpiente_cubre_todo_una_vez_y_equilibra(self):
        awk = re.search(r"awk -v n=\"\$n_trozo\" -v m=\"\$m_trozo\"\s+('[^'\n]*')", SCRIPT).group(1)
        tiempos = [300, 290, 280, 270, 100, 90, 80, 70, 10, 5]
        entrada = '\n'.join(str(t) for t in tiempos)
        for m in (2, 3):
            trozos = []
            for n in range(1, m + 1):
                salida = subprocess.run(['bash', '-c', f'awk -v n={n} -v m={m} {awk}'], input=entrada,
                                        capture_output=True, text=True, check=True).stdout.split()
                trozos.append([int(x) for x in salida])
            self.assertEqual(sorted(sum(trozos, [])), sorted(tiempos), f'm={m}')
            sumas = [sum(t) for t in trozos]
            alterno = [sum(tiempos[i::m]) for i in range(m)]  # el reparto anterior, (NR - 1) % m
            self.assertLess(max(sumas) - min(sumas), max(alterno) - min(alterno), (m, sumas, alterno))


if __name__ == '__main__':
    unittest.main()
