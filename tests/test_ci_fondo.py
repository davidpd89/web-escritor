"""scripts/ci_fondo.py: los chequeos de un grupo de content-index-check corren a la vez (10/12/2026).

Contratos: el lanzador elige solo pasos posteriores a él, de su grupo exacto y sin env/shell/expresiones; un paso
lanzado reproduce la salida y el código del lanzamiento; uno no lanzado corre en el momento; y el shell del job es
el de ci_fondo, para que el reparto no dependa de que alguien recuerde envolver cada comando.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ci_fondo  # noqa: E402

WF = ROOT / '.github' / 'workflows' / 'content-index-check.yml'

MINI = """
jobs:
  grupo:
    steps:
      - name: antes
        if: matrix.grupo == 'a'
        run: echo antes
      - name: Lanzar chequeos en paralelo
        run: python scripts/ci_fondo.py lanzar
      - name: ok
        if: matrix.grupo == 'a'
        run: echo hola-ok
      - name: rojo
        if: matrix.grupo == 'a'
        run: |
          echo hola-rojo
          exit 3
      - name: otro grupo
        if: matrix.grupo == 'b'
        run: echo b
      - name: condicion extra
        if: matrix.grupo == 'a' && github.event_name != 'pull_request'
        run: echo extra
      - name: con env
        if: matrix.grupo == 'a'
        env: {X: '1'}
        run: echo env
      - name: expresion
        if: matrix.grupo == 'a'
        run: echo ${{ matrix.grupo }}
"""


class Seleccion(unittest.TestCase):
    def test_solo_posteriores_de_su_grupo_y_sin_env_shell_ni_expresiones(self):
        with tempfile.TemporaryDirectory() as tmp:
            wf = Path(tmp) / 'w.yml'
            wf.write_text(MINI, encoding='utf-8')
            self.assertEqual([n for n, _r in ci_fondo.pasos_del_grupo(wf, 'grupo', 'a')], ['ok', 'rojo'])
            self.assertEqual([n for n, _r in ci_fondo.pasos_del_grupo(wf, 'grupo', 'b')], ['otro grupo'])

    def test_clave_ignora_finales_de_linea_y_espacios_de_borde(self):
        self.assertEqual(ci_fondo.clave('python a.py --x\n'), ci_fondo.clave('python a.py --x'))
        self.assertEqual(ci_fondo.clave('a\r\nb  \n'), ci_fondo.clave('a\nb'))
        self.assertNotEqual(ci_fondo.clave('a'), ci_fondo.clave('b'))

    def test_el_workflow_real_reparte_los_chequeos_lentos(self):
        jobs = yaml.safe_load(WF.read_text(encoding='utf-8'))['jobs']
        self.assertEqual(jobs['grupo']['defaults']['run']['shell'], 'python scripts/ci_fondo.py paso {0}')
        nombres = [p.get('name') or p.get('uses') for p in jobs['grupo']['steps']]
        lanzador = nombres.index(ci_fondo.PASO_LANZADOR)
        self.assertGreater(lanzador, nombres.index('Materializar generados'), 'los chequeos leen lo materializado')
        self.assertGreater(lanzador, nombres.index('Caché de eventos HTML (una tokenización por job)'))
        for grupo, lento in (('catalogo', 'Check static reading catalogue and book pages are up to date'),
                             ('paginas', 'Check indexable pages are not orphaned')):
            elegidos = [n for n, _r in ci_fondo.pasos_del_grupo(WF, 'grupo', grupo)]
            self.assertIn(lento, elegidos)
            self.assertGreater(len(elegidos), 3, f'{grupo}: casi nada en paralelo')


@unittest.skipIf(os.name == 'nt', 'los procesos en segundo plano del lanzador se prueban en Linux (CI)')
class Ejecucion(unittest.TestCase):
    def test_lanzado_reproduce_salida_y_codigo_y_lo_no_lanzado_corre_aqui(self):
        with tempfile.TemporaryDirectory() as tmp:
            wf, destino = Path(tmp) / 'w.yml', Path(tmp) / 'fondo'
            wf.write_text(MINI, encoding='utf-8')
            env = dict(os.environ, GITHUB_ENV=str(Path(tmp) / 'env'))
            script = str(ROOT / 'scripts' / 'ci_fondo.py')
            subprocess.run([sys.executable, script, 'lanzar', '--workflow', str(wf), '--job', 'grupo',
                            '--grupo', 'a', '--dir', str(destino)], check=True, env=env, capture_output=True)
            self.assertIn(f'CI_FONDO_DIR={destino}', Path(env['GITHUB_ENV']).read_text(encoding='utf-8'))
            env['CI_FONDO_DIR'] = str(destino)
            pasos = {n: r for n, r in ci_fondo.pasos_del_grupo(wf, 'grupo', 'a')}
            pasos['no lanzado'] = 'echo directo\nexit 5\n'
            resultados = {}
            for nombre, run in pasos.items():
                f = Path(tmp) / f'{ci_fondo.clave(run)}.paso.sh'
                f.write_text(run, encoding='utf-8')
                r = subprocess.run([sys.executable, script, 'paso', str(f)], env=env, capture_output=True,
                                   text=True, timeout=60)
                resultados[nombre] = (r.returncode, r.stdout)
            self.assertEqual(resultados['ok'][0], 0)
            self.assertIn('hola-ok', resultados['ok'][1])
            self.assertIn('[ci_fondo] ejecutado en paralelo', resultados['ok'][1])
            self.assertEqual(resultados['rojo'][0], 3)
            self.assertIn('hola-rojo', resultados['rojo'][1])
            self.assertEqual(resultados['no lanzado'], (5, 'directo\n'))

    def test_supervisor_caido_sin_resultado_ejecuta_aqui(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp)
            run = 'echo rescate'
            k = ci_fondo.clave(run)
            (destino / f'{k}.lanzado').touch()
            (destino / 'supervisor.pid').write_text('999999', encoding='utf-8')
            f = destino / 'paso.sh'
            f.write_text(run, encoding='utf-8')
            inicio = time.monotonic()
            r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'ci_fondo.py'), 'paso', str(f)],
                               env=dict(os.environ, CI_FONDO_DIR=str(destino)), capture_output=True, text=True,
                               timeout=30)
            self.assertEqual(r.returncode, 0)
            self.assertIn('rescate', r.stdout)
            self.assertLess(time.monotonic() - inicio, 20)


if __name__ == '__main__':
    unittest.main()
