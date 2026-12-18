"""Clase de fallo: el worktree ligero deja fuera ficheros versionados que otros scripts leen (15-16/12: 18 informes).

`recomendaciones/` se excluía del checkout parcial y sus 3 páginas escritas a mano (fuentes de huella() y de los
tests de sitemaps) desaparecían del disco. Aquí: ninguna exclusión de worktrees.EXCLUIR puede tapar un fichero
versionado, y el autoactualizador no entra en bucle ni sin red.
"""
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import arbol_publicado  # noqa: E402


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre.replace('-', '_'), ROOT / 'scripts' / f'{nombre}.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


wt = cargar('worktrees')


class Ligero(unittest.TestCase):
    def test_ninguna_exclusion_tapa_una_fuente_versionada(self):
        excluidas = [p[2:] for p in wt.EXCLUIR if p.startswith('!/')]
        versionados = arbol_publicado.versionados(ROOT)
        tapados = [f for f in versionados if any(f.startswith(d) for d in excluidas)]
        self.assertEqual(tapados, [], 'el checkout parcial esconde fuentes versionadas')

    def test_ligero_de_un_worktree_inexistente_da_error_claro(self):
        # 18/12: `ligero <nombre inexistente>` caia en NotADirectoryError (WinError 267) dentro de subprocess.
        with mock.patch.object(wt, 'autoactualizar', return_value=None):
            r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'worktrees.py'), 'ligero', 'no-existe-w4'],
                               capture_output=True, text=True, env={**os.environ, 'WT_AUTOACTUALIZADO': '1'})
        self.assertEqual(r.returncode, 2)
        self.assertIn('no existe el worktree', r.stderr)
        self.assertNotIn('Traceback', r.stderr)

    def test_recomendaciones_no_se_excluye(self):
        self.assertNotIn('!/recomendaciones/', wt.EXCLUIR)

    def test_autoactualizar_respeta_la_variable_anti_bucle(self):
        with mock.patch.dict(os.environ, {'WT_AUTOACTUALIZADO': '1'}), mock.patch.object(wt, 'git') as g:
            self.assertIsNone(wt.autoactualizar(['limpiar']))
            g.assert_not_called()

    def test_autoactualizar_sin_origin_sigue_con_la_copia_local(self):
        falla = subprocess.CompletedProcess([], 128, '', 'no existe')
        env = {k: v for k, v in os.environ.items() if k not in ('WT_AUTOACTUALIZADO', 'WT_SIN_AUTOACTUALIZAR')}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(wt, 'git', return_value=falla):
            self.assertIsNone(wt.autoactualizar(['limpiar']))

    def test_autoactualizar_con_el_mismo_texto_no_reenvia(self):
        igual = subprocess.CompletedProcess([], 0, Path(wt.__file__).read_text(encoding='utf-8'), '')
        env = {k: v for k, v in os.environ.items() if k not in ('WT_AUTOACTUALIZADO', 'WT_SIN_AUTOACTUALIZAR')}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(wt, 'git', return_value=igual), \
                mock.patch.object(subprocess, 'run') as run:
            self.assertIsNone(wt.autoactualizar(['limpiar']))
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
