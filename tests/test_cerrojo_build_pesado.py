"""Cerrojo entre worktrees para los builds pesados (17/12/2026): dos procesos, pid muerto = rancio, CI sin cerrojo."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import antes_de_push  # noqa: E402
import cerrojo_build_pesado as cb  # noqa: E402

TENEDOR = ("import sys, time; sys.path.insert(0, r'{scripts}'); import cerrojo_build_pesado as cb\n"
           "with cb.cerrojo('tenedor'):\n"
           "    open(r'{listo}', 'w').close(); time.sleep({seg})\n")
ESPERADOR = ("import sys; sys.path.insert(0, r'{scripts}'); import cerrojo_build_pesado as cb\n"
             "with cb.cerrojo('esperador', tope={tope}, aviso_s=0.2, sondeo_s=0.1):\n"
             "    print('ENTRO')\n")


def _entorno(dir_: str, **extra) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ('GITHUB_ACTIONS', cb.ENV_LLAMANTE, cb.ENV_DUENO)}
    env[cb.ENV_DIR] = dir_
    env.update(extra)
    return env


class CerrojoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.tenedores: list[subprocess.Popen] = []
        self.addCleanup(self._cerrar)

    def _cerrar(self):
        for p in self.tenedores:
            if p.poll() is None:
                p.kill()
            p.wait()

    def _tener(self, seg: float) -> subprocess.Popen:
        listo = Path(self.dir) / 'listo'
        codigo = TENEDOR.format(scripts=ROOT / 'scripts', listo=listo, seg=seg)
        p = subprocess.Popen([sys.executable, '-c', codigo], env=_entorno(self.dir), stderr=subprocess.PIPE)
        self.tenedores.append(p)
        for _ in range(200):
            if listo.exists():
                return p
            time.sleep(0.1)
        self.fail('el primer proceso no llegó a tomar el cerrojo')

    def _esperar(self, tope: float, **env) -> subprocess.CompletedProcess:
        codigo = ESPERADOR.format(scripts=ROOT / 'scripts', tope=tope)
        return subprocess.run([sys.executable, '-c', codigo], env=_entorno(self.dir, **env), capture_output=True,
                              text=True, timeout=60)

    def test_dos_procesos_el_segundo_espera_y_avisa(self):
        dueno = self._tener(60)
        r = self._esperar(tope=1)
        self.assertEqual(r.returncode, cb.SALIDA_OCUPADO, r.stderr)
        self.assertIn(f'ESPERANDO BUILD PESADO DE {dueno.pid}/', r.stderr)
        self.assertNotIn('ENTRO', r.stdout)

    def test_tras_el_tope_la_puerta_delega_en_actions_y_sale_0(self):
        self._tener(60)
        r = self._esperar(tope=1, **{cb.ENV_LLAMANTE: 'puerta_previa'})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('BUILD DELEGADO A ACTIONS: usa regenerar-pr', r.stderr)
        self.assertNotIn('ENTRO', r.stdout)

    def test_el_segundo_entra_cuando_el_primero_termina(self):
        self._tener(1.5)
        r = self._esperar(tope=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('ENTRO', r.stdout)
        self.assertFalse((Path(self.dir) / 'build-pesado.lock').exists(), 'el cerrojo se libera al salir')

    def test_pid_muerto_es_rancio_y_se_pisa(self):
        muerto = subprocess.Popen([sys.executable, '-c', 'pass'])
        muerto.wait()
        (Path(self.dir) / 'build-pesado.lock').write_text(
            json.dumps({'pid': muerto.pid, 'worktree': 'x', 'desde': time.time()}), encoding='utf-8')
        self.assertTrue(cb.es_rancio(cb.leer_cerrojo(Path(self.dir) / 'build-pesado.lock')))
        r = self._esperar(tope=5)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('ENTRO', r.stdout)

    def test_cerrojo_ilegible_o_viejo_es_rancio(self):
        self.assertTrue(cb.es_rancio(None))
        self.assertTrue(cb.es_rancio({'pid': os.getpid(), 'desde': time.time() - cb.TECHO_RANCIO_S - 1}))
        self.assertFalse(cb.es_rancio({'pid': os.getpid(), 'desde': time.time()}))

    def test_en_ci_no_hay_cerrojo(self):
        self._tener(60)
        t = time.monotonic()
        r = self._esperar(tope=1, GITHUB_ACTIONS='true')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('ENTRO', r.stdout)
        self.assertNotIn('ESPERANDO', r.stderr)
        self.assertLess(time.monotonic() - t, 55)

    def test_un_hijo_del_dueno_pasa_sin_esperar(self):
        with mock.patch.dict(os.environ, _entorno(self.dir), clear=True):
            with cb.cerrojo('padre', dir_=Path(self.dir)):
                hijo = subprocess.run([sys.executable, '-c', ESPERADOR.format(scripts=ROOT / 'scripts', tope=1)],
                                      env=dict(os.environ), capture_output=True, text=True, timeout=60)
        self.assertEqual(hijo.returncode, 0, hijo.stderr)
        self.assertIn('ENTRO', hijo.stdout)

    def test_el_tope_es_el_doble_del_build_anterior(self):
        d = Path(self.dir)
        self.assertEqual(cb.tope_s(dir_=d), 2 * cb.DURACION_POR_DEFECTO_S)
        cb.registrar_duracion('build-pesado', 90, d)
        self.assertEqual(cb.tope_s(dir_=d), 180)
        with mock.patch.dict(os.environ, _entorno(self.dir), clear=True):
            with cb.cerrojo('medido', dir_=d):
                time.sleep(0.2)
        self.assertLess(cb.duraciones(d)['build-pesado'], 5)   # se registra lo que tardó de verdad

    def test_los_tres_builds_pesados_usan_el_cerrojo(self):
        for rel in ('scripts/materializar_generados.py', 'scripts/build-reading-catalogue.py',
                    'scripts/build-pagefind-index.py'):
            self.assertIn('cerrojo', (ROOT / rel).read_text(encoding='utf-8'), rel)

    def test_las_puertas_se_declaran_como_llamante(self):
        for rel in ('scripts/puerta_previa.py', 'scripts/antes_de_push.py'):
            self.assertIn('LLAMANTE', (ROOT / rel).read_text(encoding='utf-8'), rel)


class TopeDeLaPuertaTest(unittest.TestCase):
    def test_un_paso_que_no_acaba_se_mata_al_agotar_el_tope(self):
        t = time.monotonic()
        with mock.patch.object(antes_de_push, '_LIMITE', [time.monotonic() + 1.5]):
            nombre, rc, _, salida = antes_de_push._correr(('-c', 'import time; time.sleep(60)'))
        self.assertEqual(rc, 124)
        self.assertIn('sin terminar en', salida)
        self.assertLess(time.monotonic() - t, 30)

    def test_un_nieto_que_retiene_la_salida_no_impide_cortar(self):
        codigo = ("import subprocess, sys, time\n"
                  "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                  "time.sleep(60)\n")
        t = time.monotonic()
        with mock.patch.object(antes_de_push, '_LIMITE', [time.monotonic() + 2]):
            _, rc, _, salida = antes_de_push._correr(('-c', codigo))
        self.assertEqual(rc, 124)
        self.assertLess(time.monotonic() - t, 40)
        self.assertIn('sin terminar en', salida)

    def test_sin_historial_el_tope_es_el_defecto_y_con_historial_el_doble(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(cb.tope_s('antes-de-push', 300, 120, d), 600)
            cb.registrar_duracion('antes-de-push', 8, d)
            self.assertEqual(cb.tope_s('antes-de-push', 300, 120, d), 120)   # 2 x 8 = 16 < mínimo
            cb.registrar_duracion('antes-de-push', 200, d)
            self.assertEqual(cb.tope_s('antes-de-push', 300, 120, d), 400)

    def test_el_gancho_no_bloquea_el_push_si_solo_agota_el_tope(self):
        agotado = ('python -m pytest', 124, 9.0, 'sin terminar en 9 s')
        with mock.patch.object(antes_de_push, '_correr', return_value=agotado), \
                mock.patch.object(antes_de_push, 'cambiados', return_value=[]), \
                mock.patch.object(antes_de_push, 'ya_paso', return_value=False), \
                mock.patch.object(antes_de_push.cerrojo, 'tope_s', return_value=120), \
                mock.patch.dict(os.environ, {}),                 mock.patch('sys.stdout', io.TextIOWrapper(io.BytesIO(), encoding='utf-8')) as out:
            rc = antes_de_push.main(['--desde-gancho'])
            out.flush()
            texto = out.buffer.getvalue().decode('utf-8')
        self.assertEqual(rc, 0)
        self.assertIn('DELEGADA A ACTIONS', texto)
        self.assertIn('TOPE DE LA PUERTA LOCAL AGOTADO', texto)


if __name__ == '__main__':
    unittest.main()
