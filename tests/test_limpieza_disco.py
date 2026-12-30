"""Limpieza del disco: solo temporales desechables, viejos y que ningún proceso vivo usa."""
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import limpieza_disco as ld  # noqa: E402
import worktrees as wt  # noqa: E402

DIA = 86400


def envejecer(path, segundos):
    t = time.time() - segundos
    for base, dirs, files in os.walk(path) if path.is_dir() else [(str(path.parent), [], [path.name])]:
        for name in files + dirs:
            os.utime(os.path.join(base, name), (t, t))
    os.utime(path, (t, t))


class CopiaInstaladaTest(unittest.TestCase):
    def test_la_copia_arranca_sola_fuera_del_repo(self):
        # Un import nuevo en worktrees.py que no esté en PIEZAS deja la tarea muerta sin que nadie lo vea (24/12).
        with tempfile.TemporaryDirectory() as tmp:
            ld.copiar_piezas(Path(tmp))
            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'} | {'WEB_ESCRITOR_REPO': str(ROOT)}
            for guion in ('limpieza_disco.py', 'worktrees.py'):
                r = subprocess.run([sys.executable, str(Path(tmp) / guion), '--help'], cwd=tmp, env=env, check=False,
                                   capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
                self.assertEqual(r.returncode, 0, f'{guion}: {r.stderr[-600:]}')

    def test_el_lanzador_trae_todas_las_piezas_y_no_espera_a_una_red_parada(self):
        texto = ld.LANZADOR.format(repo='R', python='P', git='G', rutas=' '.join(f'scripts/{n}' for n in ld.PIEZAS))
        for pieza in ld.PIEZAS:
            self.assertIn(f'scripts/{pieza}', texto)
        self.assertIn('http.lowSpeedTime', texto)

    @unittest.skipUnless(os.name == 'nt', 'el lanzador es un .cmd de Windows')
    def test_un_fetch_colgado_se_corta_y_el_lanzador_sigue(self):
        # 30/12: git esperó ocho horas sin gastar CPU; http.lowSpeedTime solo vigila una descarga ya empezada.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            git = Path(tmp) / 'git.cmd'
            git.write_text('@ping -n 12 127.0.0.1 >nul\n', encoding='utf-8')
            texto = ld.LANZADOR.format(repo=tmp, python=sys.executable, git=git, rutas='x')
            linea = next(x for x in texto.splitlines() if 'timeout=300' in x)
            lanzador = Path(tmp) / 'prueba.cmd'
            lanzador.write_text(f"@echo off\n{linea.replace('timeout=300', 'timeout=1')}\necho sigue\n", encoding='utf-8')
            t0 = time.monotonic()
            r = subprocess.run(['cmd.exe', '/c', str(lanzador)], capture_output=True, text=True, timeout=60)
            self.assertIn('sigue', r.stdout)
            self.assertIn('TimeoutExpired', r.stderr)
            self.assertLess(time.monotonic() - t0, 10)


class CandidatosTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.temp = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def carpeta(self, rel, edad):
        path = self.temp / rel
        path.mkdir(parents=True)
        (path / 'f.bin').write_bytes(b'x' * 10)
        envejecer(path, edad)
        return path

    def nombres(self, procesos='python.exe algo'):
        return sorted(p.name for p in ld.candidatos(self.temp, 24, procesos))

    def test_perfil_viejo_y_sin_uso_se_borra(self):
        self.carpeta('scoped_dir1_2', 2 * DIA)
        self.assertEqual(self.nombres(), ['scoped_dir1_2'])

    def test_lo_reciente_se_conserva(self):
        self.carpeta('scoped_dir1_2', 3600)
        self.assertEqual(self.nombres(), [])

    def test_un_fichero_reciente_dentro_protege_la_carpeta(self):
        path = self.carpeta('tmpabc', 3 * DIA)
        (path / 'nuevo').write_text('vivo')
        self.assertEqual(self.nombres(), [])

    def test_perfil_en_uso_nunca_se_toca(self):
        self.carpeta('scoped_dir9_9', 5 * DIA)
        self.assertEqual(self.nombres(procesos='msedge.exe --user-data-dir=c:\\temp\\scoped_dir9_9'), [])

    def test_sin_lista_de_procesos_no_se_borran_carpetas(self):
        self.carpeta('scoped_dir1_2', 5 * DIA)
        self.assertEqual(self.nombres(procesos=''), [])

    def test_fichero_temporal_en_uso_se_conserva(self):
        f = self.temp / 'trabajo-largo.tmp'
        f.write_text('x')
        envejecer(f, 3 * DIA)
        self.assertEqual(self.nombres(procesos='worker.exe --input c:/temp/trabajo-largo.tmp'), [])
        self.assertEqual(self.nombres(procesos=''), [])
        self.assertEqual(self.nombres(), ['trabajo-largo.tmp'])

    def test_perfiles_con_nombre_propio_quedan(self):
        self.carpeta('edge-mini-9263', 30 * DIA)
        self.carpeta('vscode-stable-user-x64', 30 * DIA)
        self.assertEqual(self.nombres(), [])

    def test_sesiones_viejas_de_claude(self):
        self.carpeta('claude/proyecto/sesion-vieja', 3 * DIA)
        self.carpeta('claude/proyecto/sesion-viva', 60)
        self.assertEqual(self.nombres(), ['sesion-vieja'])

    def test_borrar_quita_la_carpeta(self):
        path = self.carpeta('tmpzz', 2 * DIA)
        self.assertTrue(ld.borrar(path))
        self.assertFalse(path.exists())


class RestosTest(unittest.TestCase):
    """`git worktree remove` en Windows deja node_modules: el resto se borra o se reintenta, nunca uno vivo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.viejo = wt.RESTOS
        wt.RESTOS = self.base / 'restos.txt'

    def tearDown(self):
        wt.RESTOS = self.viejo
        self.tmp.cleanup()

    def resto(self, nombre, con_git=False):
        path = self.base / nombre
        (path / 'node_modules' / 'a' / 'b').mkdir(parents=True)
        (path / 'node_modules' / 'a' / 'b' / 'x.js').write_text('x')
        os.chmod(path / 'node_modules' / 'a' / 'b' / 'x.js', stat.S_IRUSR)  # solo lectura, como deja npm a veces
        if con_git:
            (path / '.git').write_text('gitdir: otra')
        return path

    def test_resto_huerfano_se_borra_aunque_sea_solo_lectura(self):
        path = self.resto('ash-x')
        wt.limpiar_restos([path], borrar=True, procesos='')
        self.assertFalse(path.exists())
        self.assertFalse(wt.RESTOS.exists())

    def test_resto_en_uso_o_con_git_se_aplaza(self):
        vivo, repo = self.resto('wt-vivo'), self.resto('wt-repo', con_git=True)
        wt.limpiar_restos([vivo, repo], borrar=True, procesos=f'node {vivo}'.lower().replace(os.sep, '/'))
        self.assertTrue(vivo.exists() and repo.exists())
        self.assertEqual(len(wt.RESTOS.read_text(encoding='utf-8').split()), 2)

    def test_sin_lista_de_procesos_no_se_borra_nada(self):
        path = self.resto('ash-y')
        wt.limpiar_restos([path], borrar=True, procesos=None)
        self.assertTrue(path.exists())

    def test_restos_fuera_de_la_carpeta_del_script(self):
        # El script puede correr desde un worktree que la propia limpieza borra (08/12).
        self.assertEqual(self.viejo.parent, wt.BASE)
        self.assertNotEqual(self.viejo.parent, Path(wt.__file__).resolve().parent)

    def test_pendiente_de_la_pasada_anterior_se_reintenta(self):
        path = self.resto('ash-z')
        wt.RESTOS.write_text(str(path) + chr(10), encoding='utf-8')
        wt.limpiar_restos([], borrar=True, procesos='')
        self.assertFalse(path.exists())

    def test_informe_no_borra(self):
        path = self.resto('ash-w')
        wt.limpiar_restos([path], borrar=False, procesos='')
        self.assertTrue(path.exists())


class PuntaASalvoTest(unittest.TestCase):
    """Un commit hecho tras fusionar la PR no se pierde al borrar la rama (Codex P1 en #1772)."""
    def setUp(self):
        import subprocess
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        def g(*a):
            return subprocess.run(['git', *a], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()
        self.g = g
        g('init', '-q', '-b', 'main')
        g('config', 'user.name', 't'); g('config', 'user.email', 't@example.invalid')
        (self.repo / 'a').write_text('1')
        g('add', 'a'); g('commit', '-q', '-m', 'base')
        g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        g('switch', '-q', '-c', 'rama')
        (self.repo / 'a').write_text('2')
        g('commit', '-q', '-am', 'pr')
        self.cabeza_pr = g('rev-parse', 'HEAD')

    def tearDown(self):
        self.tmp.cleanup()

    def test_punta_igual_a_la_cabeza_de_la_pr(self):
        self.assertTrue(wt.punta_a_salvo(self.repo, self.cabeza_pr))

    def test_commit_posterior_a_la_pr_conserva(self):
        (self.repo / 'a').write_text('3')
        self.g('commit', '-q', '-am', 'tras fusionar')
        self.assertFalse(wt.punta_a_salvo(self.repo, self.cabeza_pr))

    def test_punta_ya_en_main(self):
        self.g('switch', '-q', 'main')
        self.assertTrue(wt.punta_a_salvo(self.repo, ''))


class PresionDeDiscoTest(unittest.TestCase):
    """04/12: 32 worktrees de PR abiertas (~1,3 GB c/u) y la limpieza no quitaba ninguno con 22 GB libres."""
    def setUp(self):
        import subprocess
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / 'repo'
        self.repo.mkdir()
        def g(*a, cwd=self.repo):
            return subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
        self.g = g
        g('init', '-q', '-b', 'main')
        g('config', 'user.name', 't'); g('config', 'user.email', 't@example.invalid')
        (self.repo / 'pagefind').mkdir()
        (self.repo / 'pagefind/f.html').write_text('x')
        (self.repo / 'a').write_text('1')
        g('add', '-A'); g('commit', '-q', '-m', 'base')
        self.wt = self.repo / '.worktrees' / 'abierta'
        g('worktree', 'add', '-q', '-b', 'abierta', str(self.wt))
        self.cabeza = g('rev-parse', 'HEAD', cwd=self.wt)
        envejecer(Path(g('rev-parse', '--absolute-git-dir', cwd=self.wt)) / 'logs' / 'HEAD', 13 * 3600)

    def tearDown(self):
        self.tmp.cleanup()

    def limpiar(self, presion, cabeza=None):
        m = unittest.mock
        with m.patch.object(wt, 'REPO', self.repo), \
                m.patch.object(wt, 'pr_de_rama', return_value=('OPEN', cabeza or self.cabeza)), \
                m.patch.object(wt, 'lineas_de_procesos', return_value=''), \
                m.patch.object(wt, 'limpiar_restos'):
            wt.limpiar(True, [self.repo], presion=presion)

    def test_sin_presion_la_pr_abierta_queda_pero_pasa_a_parcial(self):
        self.limpiar(presion=False)
        self.assertTrue(self.wt.exists())
        self.assertTrue(wt.es_ligero(self.wt))
        self.assertTrue((self.wt / 'a').exists())
        self.assertFalse((self.wt / 'pagefind/f.html').exists())

    def test_con_presion_sale_si_ya_esta_en_origin_e_inactiva(self):
        self.limpiar(presion=True)
        self.assertFalse(self.wt.exists())

    def test_con_presion_conserva_commits_sin_subir(self):
        self.limpiar(presion=True, cabeza='0' * 40)
        self.assertTrue(self.wt.exists())

    def test_con_presion_conserva_lo_tocado_hace_poco(self):
        envejecer(Path(self.g('rev-parse', '--absolute-git-dir', cwd=self.wt)) / 'logs' / 'HEAD', 3600)
        self.limpiar(presion=True)
        self.assertTrue(self.wt.exists())


class SinPrTest(unittest.TestCase):
    """16/12: ~60 worktrees sin PR (ci0xx, s19-*, autorepair-*) no salían nunca: solo se quitaban los de PR cerrada."""
    def setUp(self):
        import subprocess
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / 'repo'
        self.repo.mkdir()
        def g(*a, cwd=self.repo):
            return subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
        self.g = g
        g('init', '-q', '-b', 'main')
        g('config', 'user.name', 't'); g('config', 'user.email', 't@example.invalid')
        (self.repo / 'a').write_text('1')
        g('add', '-A'); g('commit', '-q', '-m', 'base')
        self.wt = self.repo / '.worktrees' / 'ci099'
        g('worktree', 'add', '-q', '-b', 'ci099/x', str(self.wt))
        (self.wt / 'a').write_text('2')
        g('commit', '-q', '-am', 'trabajo', cwd=self.wt)
        envejecer(Path(g('rev-parse', '--absolute-git-dir', cwd=self.wt)) / 'logs' / 'HEAD', 13 * 3600)

    def tearDown(self):
        self.tmp.cleanup()

    def subir(self):
        """Empujada a su rama remota, pero NO fusionada: es trabajo en curso."""
        self.g('update-ref', 'refs/remotes/origin/ci099/x', 'ci099/x')

    def fusionar(self):
        self.g('update-ref', 'refs/remotes/origin/main', 'ci099/x')

    def limpiar(self, procesos=''):
        m = unittest.mock
        with m.patch.object(wt, 'REPO', self.repo),                 m.patch.object(wt, 'pr_de_rama', return_value=('SIN-PR', '')),                 m.patch.object(wt, 'lineas_de_procesos', return_value=procesos),                 m.patch.object(wt, 'limpiar_restos'):
            wt.limpiar(True, [self.repo])

    def test_sin_pr_fusionada_en_main_e_inactiva_sale(self):
        self.fusionar()
        self.limpiar()
        self.assertFalse(self.wt.exists())

    def test_sin_pr_solo_empujada_queda(self):
        self.subir()
        self.limpiar()
        self.assertTrue(self.wt.exists())

    def test_sin_pr_con_commits_sin_empujar_queda(self):
        self.limpiar()
        self.assertTrue(self.wt.exists())

    def test_sin_pr_con_cambios_sin_commit_queda(self):
        self.fusionar()
        (self.wt / 'nuevo.txt').write_text('x')
        self.limpiar()
        self.assertTrue(self.wt.exists())

    def test_sin_pr_en_uso_o_tocada_hace_poco_queda(self):
        self.fusionar()
        self.limpiar(procesos=str(self.wt).lower().replace(os.sep, '/'))
        self.assertTrue(self.wt.exists())
        envejecer(Path(self.g('rev-parse', '--absolute-git-dir', cwd=self.wt)) / 'logs' / 'HEAD', 3600)
        self.limpiar()
        self.assertTrue(self.wt.exists())


class CachesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        for v, edad in (('win64-1', 40 * DIA), ('win64-2', 30 * DIA), ('win64-3', 20 * DIA)):
            d = self.home / '.cache/puppeteer/chrome' / v
            d.mkdir(parents=True)
            (d / 'chrome.exe').write_bytes(b'x' * 10)
            envejecer(d, edad)

    def tearDown(self):
        self.tmp.cleanup()

    def nombres(self, procesos='python.exe'):
        return sorted(p.name for p in ld.caches_viejas(self.home, 24 * 14, procesos))

    def test_versiones_viejas_salen_menos_la_mas_reciente(self):
        self.assertEqual(self.nombres(), ['win64-1', 'win64-2'])

    def test_la_mas_reciente_queda_aunque_sea_vieja(self):
        for v in ('win64-1', 'win64-2', 'win64-3'):
            envejecer(self.home / '.cache/puppeteer/chrome' / v, 90 * DIA + int(v[-1]))
        self.assertEqual(self.nombres(), ['win64-2', 'win64-3'])

    def test_una_version_en_uso_o_sin_lista_de_procesos_queda(self):
        usada = str(self.home / '.cache/puppeteer/chrome/win64-1').lower().replace(os.sep, '/')
        self.assertEqual(self.nombres(procesos=usada + '/chrome.exe'), ['win64-2'])
        self.assertEqual(self.nombres(procesos=''), [])

    def test_simulacro_no_borra_y_lista(self):
        import io, contextlib
        buf = io.StringIO()
        with unittest.mock.patch.object(ld.Path, 'home', return_value=self.home),                 unittest.mock.patch.object(ld, 'lineas_de_procesos', return_value='python.exe'), unittest.mock.patch.object(ld, 'bases_de_perfiles', return_value=[]), \
                unittest.mock.patch.object(ld.tempfile, 'gettempdir', return_value=str(self.home / 'no-existe')), \
                                unittest.mock.patch.dict(os.environ, {'LIMPIEZA_TMP_REVISAR': str(self.home / 'no-existe')}),                 contextlib.redirect_stdout(buf):
            ld.main(['--simulacro', '--sin-worktrees', '--minimo-gb', '0'])
        self.assertIn('borraría caché', buf.getvalue())
        self.assertEqual(len(list((self.home / '.cache/puppeteer/chrome').iterdir())), 3)

    def test_simulacro_y_borrar_son_excluyentes(self):
        with self.assertRaises(SystemExit):
            ld.main(['--simulacro', '--borrar'])

    def test_tmp_compartido_solo_se_informa(self):
        grande = self.home / 'grande.bin'
        grande.write_bytes(b'x' * 200)
        envejecer(grande, 40 * DIA)
        self.assertEqual([p.name for p, _ in ld.a_revisar_en_tmp(self.home, 30, 100)], ['grande.bin'])
        self.assertTrue(grande.exists())


class CachesDeNavegadorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.perfil = self.base / 'grupo' / '.edge-prueba'
        for rel in ('Local State', 'Default/Cache/Cache_Data/f', 'Default/Code Cache/js/f', 'Default/Network/Cookies',
                    'Default/Service Worker/CacheStorage/f', 'Default/IndexedDB/f', 'Default/Extensions/f'):
            ruta = self.perfil / rel
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(b'x' * 1000)

    def tearDown(self):
        self.tmp.cleanup()

    def limpiar(self, procesos='python.exe', minimo=1, de_verdad=True):
        with unittest.mock.patch('builtins.print'):
            return ld.limpiar_perfiles([self.perfil], procesos, minimo, de_verdad)

    def test_encuentra_el_perfil_hasta_el_nivel_pedido(self):
        self.assertEqual(ld.perfiles_de_navegador([(self.base, 2)]), [self.perfil])
        self.assertEqual(ld.perfiles_de_navegador([(self.base, 1)]), [])

    def test_solo_sale_la_cache_y_quedan_sesiones_y_datos(self):
        self.assertEqual(self.limpiar(), 2000)
        self.assertFalse((self.perfil / 'Default/Cache').exists())
        for rel in ('Local State', 'Default/Network/Cookies', 'Default/Service Worker/CacheStorage/f',
                    'Default/IndexedDB/f', 'Default/Extensions/f'):
            self.assertTrue((self.perfil / rel).exists(), rel)

    def test_perfil_abierto_no_se_toca(self):
        for procesos in (f'msedge.exe --user-data-dir="{self.perfil}"'.lower(),
                         f'msedge.exe --user-data-dir={self.perfil.as_posix()}'.lower()):
            self.assertEqual(self.limpiar(procesos), 0)
        (self.perfil / 'lockfile').write_text('')
        self.assertEqual(self.limpiar(), 0)
        self.assertTrue((self.perfil / 'Default/Cache/Cache_Data/f').exists())

    def test_sin_procesos_pequena_o_simulacro_no_borra(self):
        self.assertEqual(self.limpiar(procesos=''), 0)
        self.assertEqual(self.limpiar(minimo=5000), 0)
        self.assertEqual(self.limpiar(de_verdad=False), 2000)
        self.assertTrue((self.perfil / 'Default/Cache/Cache_Data/f').exists())


class SlugTest(unittest.TestCase):
    def test_remotos_https_y_ssh(self):
        for url in ('https://github.com/o/r.git', 'git@github.com:o/r.git', 'https://github.com/o/r'):
            with unittest.mock.patch.object(wt, 'git', return_value=unittest.mock.Mock(stdout=url + chr(10))):
                self.assertEqual(wt.slug(Path('.')), 'o/r')


class RutaDeLogTest(unittest.TestCase):
    def test_solo_junto_a_la_copia_o_en_el_repo(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(ld, 'COPIA', Path(d)):
            self.assertEqual(ld.ruta_de_log(str(Path(d) / 'limpieza.log')), (Path(d) / 'limpieza.log').resolve())
            self.assertIsNotNone(ld.ruta_de_log(str(ld.ROOT / 'x.log')))
            self.assertIsNone(ld.ruta_de_log(str(Path(d) / '..' / 'fuera.log')))
            self.assertEqual(ld.main(['--log', str(Path(d).parent / 'fuera.log'), '--sin-worktrees']), 1)


if __name__ == '__main__':
    unittest.main()
