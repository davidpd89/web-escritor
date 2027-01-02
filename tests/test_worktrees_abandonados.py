"""Clase de fallo: worktrees que la limpieza nunca quitaba (22/12: 77 worktrees, 31 GB libres con la tarea cada 3 h).

Los SIN-PR de trabajadores (fusionados por squash con otra rama), los que tenían cualquier cambio sin commit y los de
candado «initializing» (un `worktree add` cortado) se quedaban para siempre. Tras ABANDONO_HORAS salen, con respaldo
en refs/respaldo/wt/; un worktree sin rama (operativo) o usado por un proceso o tarea sigue sin tocarse.
"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('worktrees_abandonados', ROOT / 'scripts' / 'worktrees.py')
wt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wt)


def git(*a, cwd):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


class Abandonados(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / 'repo'
        self.repo.mkdir()
        git('init', '-q', '-b', 'main', cwd=self.repo)
        (self.repo / 'a.txt').write_text('a\n')
        git('add', '.', cwd=self.repo)
        git('commit', '-qm', 'base', cwd=self.repo)
        git('update-ref', 'refs/remotes/origin/main', 'HEAD', cwd=self.repo)

    def nuevo(self, nombre, rama=None):
        path = self.tmp / nombre
        git('worktree', 'add', '-q', *(['-b', rama] if rama else ['--detach']), str(path), cwd=self.repo)
        return path

    def limpiar(self, estado='SIN-PR', procesos=''):
        with mock.patch.object(wt, 'REPO', self.repo), mock.patch.object(wt, 'RESTOS', self.tmp / 'restos.txt'), \
                mock.patch.object(wt, 'ABANDONO_HORAS', 0), mock.patch.object(wt, 'lineas_de_procesos', lambda: procesos), \
                mock.patch.object(wt, 'pr_de_rama', lambda rama, repo: (estado, '')):
            wt.limpiar(True)

    def test_sin_pr_con_commit_y_cambios_sale_con_respaldo(self):
        path = self.nuevo('trabajador', 'w/tarea')
        (path / 'b.txt').write_text('b\n')
        git('add', '.', cwd=path)
        git('commit', '-qm', 'trabajo', cwd=path)
        (path / 'a.txt').write_text('cambiado\n')
        self.limpiar()
        self.assertFalse(path.exists())
        refs = git('for-each-ref', '--format=%(refname)', 'refs/respaldo/wt/', cwd=self.repo).splitlines()
        self.assertEqual(sorted(refs), ['refs/respaldo/wt/trabajador-cambios', 'refs/respaldo/wt/trabajador-head'])
        self.assertIn('cambiado', git('show', 'refs/respaldo/wt/trabajador-cambios:a.txt', cwd=self.repo))
        self.assertTrue(git('branch', '--list', 'w/tarea', cwd=self.repo))   # la rama local se conserva

    def test_candado_initializing_no_lo_retiene(self):
        path = self.nuevo('a-medias', 'w/medias')
        git('worktree', 'lock', '--reason', 'initializing', str(path), cwd=self.repo)
        self.limpiar()
        self.assertFalse(path.exists())

    def test_otro_candado_sin_rama_o_en_uso_se_quedan(self):
        bloqueado = self.nuevo('evidencia', 'w/evidencia')
        git('worktree', 'lock', '--reason', 'conservar evidencias', str(bloqueado), cwd=self.repo)
        suelto = self.nuevo('wt-operativo')
        usado = self.nuevo('usado', 'w/usado')
        self.limpiar(estado='SIN-PR', procesos=f'python {str(usado).lower().replace(chr(92), "/")}/x.py')
        self.assertTrue(bloqueado.exists())
        self.assertTrue(suelto.exists())
        self.assertTrue(usado.exists())

    def test_pr_abierta_no_se_toca(self):
        path = self.nuevo('abierta', 'w/abierta')
        (path / 'a.txt').write_text('cambiado\n')
        self.limpiar(estado='OPEN')
        self.assertTrue(path.exists())

    def test_el_que_cambia_durante_la_pasada_se_queda(self):
        # 02/01: la pasada lo listó en una rama ya fusionada y, al llegarle el turno, ya estaba en otra recién creada.
        cambios = {'cambia-rama': ('switch', '-qc', 'w/nueva'), 'se-bloquea': ('worktree', 'lock', '.')}
        for horas in (0, 10 ** 6):   # las dos salidas: la de abandonados y la de PR cerrada
            for nombre, orden in cambios.items():
                with self.subTest(nombre=nombre, horas=horas):
                    path = self.nuevo(f'{nombre}-{horas}', f'w/{nombre}-{horas}')
                    orden = (*orden[:-1], f'w/nueva-{horas}') if orden[0] == 'switch' else orden

                    def pr(rama, repo, path=path, orden=orden):
                        if rama == f'w/{path.name}':
                            git(*orden, cwd=path)
                        return 'MERGED', ''
                    with mock.patch.object(wt, 'REPO', self.repo), mock.patch.object(wt, 'pr_de_rama', pr), \
                            mock.patch.object(wt, 'RESTOS', self.tmp / 'restos.txt'), \
                            mock.patch.object(wt, 'ABANDONO_HORAS', horas), \
                            mock.patch.object(wt, 'lineas_de_procesos', lambda: ''):
                        wt.limpiar(True)
                    self.assertTrue((path / 'a.txt').exists())
                    git('worktree', 'lock', str(path), cwd=self.repo) if orden[0] == 'switch' else None

    def test_operativo_suelto_con_estado_local_se_queda(self):
        # 22/12: wt-amazon-edge-lector (suelto, en origin/main) salió como «sin PR, ya en main» con su registro en .local.
        with open(self.repo / '.git' / 'info' / 'exclude', 'a') as f:
            f.write('.local/\n')   # como en el repo: git status no lo ve
        operativo, vacio = self.nuevo('wt-amazon-edge-lector'), self.nuevo('wt-suelto')
        (operativo / '.local' / 'reading-amazon-audit').mkdir(parents=True)
        (operativo / '.local' / 'reading-amazon-audit' / 'audit.json').write_text('{}')
        (vacio / '.local' / '__pycache__').mkdir(parents=True)
        with mock.patch.object(wt, 'INACTIVO_HORAS', 0), mock.patch.object(wt, 'ABANDONO_HORAS', 10 ** 6):
            with mock.patch.object(wt, 'REPO', self.repo), mock.patch.object(wt, 'RESTOS', self.tmp / 'restos.txt'), \
                    mock.patch.object(wt, 'lineas_de_procesos', lambda: ''), \
                    mock.patch.object(wt, 'pr_de_rama', lambda rama, repo: ('SIN-PR', '')):
                wt.limpiar(True)
        self.assertTrue(operativo.exists())
        self.assertFalse(vacio.exists())   # solo cachés en .local: sigue saliendo


if __name__ == '__main__':
    unittest.main()
