"""CI-027: toda lista de rutas que sale de git se lee con -z (y --no-renames si git detecta renombrados).

Sin -z, git entrecomilla y escapa las rutas con tildes, espacios, tabuladores o saltos de línea, y `splitlines()` las
parte o las deja con comillas. Sin --no-renames, `diff --name-only` de un renombrado solo da el destino: una página
publicada movida a docs/ parecía un cambio de solo documentación y la PR se saltaba la auditoría de contenido.
"""
import ast
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import git_estado  # noqa: E402
import arbol_publicado  # noqa: E402


def _cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


RARAS = ['recomendaciones/ñandú/index.html', 'con espacio.html', 'tab\tdentro.html', 'salto\nde línea.html',
         'comillas "dobles".html', 'barra\\invertida.html']


def _git(repo, *args, entrada=None):
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True, input=entrada).stdout


def _repo(base: Path) -> Path:
    repo = base / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'config', 'user.email', 'test@example.invalid')
    _git(repo, 'config', 'user.name', 'test')
    _git(repo, 'config', 'core.quotepath', 'true')   # el valor por defecto de git: el que escapa las tildes
    _git(repo, 'config', 'core.protectNTFS', 'false')   # Git for Windows rechaza si no tabuladores y barras en el índice
    return repo


def _indexar(repo: Path, rutas, contenido=b'x'):
    """Rutas en el índice sin tocar el disco: Windows no admite tabuladores ni saltos de línea en un nombre."""
    sha = _git(repo, 'hash-object', '-w', '--stdin', entrada=contenido).decode().strip()
    for ruta in rutas:
        _git(repo, 'update-index', '--add', '--cacheinfo', f'100644,{sha},{ruta}')


class LectorUnicoTest(unittest.TestCase):
    def setUp(self):
        self.repo = _repo(Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))))

    def test_rutas_raras_vuelven_intactas(self):
        _indexar(self.repo, ['base.html'])
        _git(self.repo, 'commit', '-qm', 'base')
        _indexar(self.repo, RARAS)
        _git(self.repo, 'commit', '-qm', 'raras')
        self.assertEqual(sorted(git_estado.nombres(self.repo, 'diff', '--name-only', 'HEAD~1', 'HEAD')), sorted(RARAS))
        self.assertEqual(sorted(git_estado.nombres(self.repo, 'ls-tree', '-r', '--name-only', 'HEAD')),
                         sorted([*RARAS, 'base.html']))
        self.assertEqual(sorted(git_estado.nombres(self.repo, 'ls-files')), sorted([*RARAS, 'base.html']))
        # Lo que se hacía antes pierde rutas: la prueba de que el test mira el fallo real.
        viejo = _git(self.repo, 'diff', '--name-only', 'HEAD~1', 'HEAD').decode('utf-8').splitlines()
        self.assertNotEqual(sorted(viejo), sorted(RARAS))

    def test_borrado_y_renombrado_traen_los_dos_extremos(self):
        _indexar(self.repo, ['recomendaciones/libros/x/index.html', 'se/borra.html'], b'pagina publicada\n' * 20)
        _git(self.repo, 'commit', '-qm', 'base')
        _git(self.repo, 'rm', '-q', '--cached', 'se/borra.html')
        _git(self.repo, 'rm', '-q', '--cached', 'recomendaciones/libros/x/index.html')
        _indexar(self.repo, ['docs/x.html'], b'pagina publicada\n' * 20)
        _git(self.repo, 'commit', '-qm', 'mover a docs')
        con_renombrados = _git(self.repo, 'diff', '-M', '--name-only', 'HEAD~1', 'HEAD').decode().split()
        self.assertNotIn('recomendaciones/libros/x/index.html', con_renombrados, 'git detecta el renombrado')
        self.assertEqual(sorted(git_estado.nombres(self.repo, 'diff', '--name-only', 'HEAD~1', 'HEAD')),
                         ['docs/x.html', 'recomendaciones/libros/x/index.html', 'se/borra.html'])

    def test_check_false_devuelve_none(self):
        self.assertIsNone(git_estado.nombres(self.repo, 'diff', '--name-only', 'no-existe', 'tampoco', check=False))
        with self.assertRaises(subprocess.CalledProcessError):
            git_estado.nombres(self.repo, 'diff', '--name-only', 'no-existe', 'tampoco')

    def test_partir_acepta_bytes_no_utf8(self):
        self.assertEqual(git_estado.partir(b'a\0b\xff\0\0'), ['a', 'b\udcff'])
        self.assertEqual(git_estado.partir('a\0b\0'), ['a', 'b'])


class RenombradoADocsTest(unittest.TestCase):
    """Una página publicada movida a docs/ no puede pasar por un cambio de solo documentación."""

    def setUp(self):
        self.repo = _repo(Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))))
        pagina = b'<html><body>pagina publicada</body></html>\n' * 20
        _indexar(self.repo, ['recomendaciones/libros/x/index.html'], pagina)
        _git(self.repo, 'commit', '-qm', 'base')
        _git(self.repo, 'rm', '-q', '--cached', 'recomendaciones/libros/x/index.html')
        _indexar(self.repo, ['docs/x.html'], pagina)
        _git(self.repo, 'commit', '-qm', 'mover a docs')
        self.base = _git(self.repo, 'rev-parse', 'HEAD~1').decode().strip()
        self.head = _git(self.repo, 'rev-parse', 'HEAD').decode().strip()

    def _con_root(self, modulo):
        viejo = modulo.ROOT
        modulo.ROOT = self.repo
        self.addCleanup(setattr, modulo, 'ROOT', viejo)
        return modulo

    def test_ci_plan_ve_origen_y_destino(self):
        plan = self._con_root(_cargar('ci_plan_027', 'ci_plan.py'))
        self.assertEqual(sorted(plan.changed_files(self.base, self.head)),
                         ['docs/x.html', 'recomendaciones/libros/x/index.html'])
        self.assertTrue(plan.tracked(self.head)('docs/x.html'))
        self.assertFalse(plan.tracked(self.head)('recomendaciones/libros/x/index.html'))

    def test_via_de_contenido_no_lo_toma_por_documentacion(self):
        lane = self._con_root(_cargar('ci_content_lane_027', 'ci_content_lane.py'))
        self.assertEqual(sorted(lane.cambiados(f'{self.base}...{self.head}')),
                         ['docs/x.html', 'recomendaciones/libros/x/index.html'])
        self.assertEqual(lane.decide('pull_request', self.base, self.head, 'x')[0], 'full')


# Llamadas a git sin -z que no leen rutas: solo miran si la salida está vacía o reenvían la salida tal cual.
SIN_LISTA = {
    ('scripts/arbol_publicado.py', '_materializar_si_falta'): '¿está versionado el testigo? (vacío o no)',
    ('scripts/arbol_publicado.py', 'main'): 'CLI que reenvía los argumentos y la salida de git tal cual',
    ('scripts/materializar_generados.py', 'asegurar'): '¿está versionado el testigo?',
    ('scripts/refresh-reading-catalogue.py', 'discard_intake_writes'): '¿está versionada cada ruta fija?',
    ('scripts/reading_catalogue_store.py', None): 'ls-files --error-unmatch: solo el código de salida',
}


def _constantes(nodo):
    return [c.value for a in nodo.args if not isinstance(a, ast.Call) for c in ast.walk(a)
            if isinstance(c, ast.Constant) and isinstance(c.value, str)]


def _llamadas_sin_nul(rel: str, fuente: str):
    arbol = ast.parse(fuente)
    padre = {}
    for nodo in ast.walk(arbol):
        for hijo in ast.iter_child_nodes(nodo):
            padre[hijo] = nodo
    for nodo in sorted((n for n in ast.walk(arbol) if isinstance(n, ast.Call)), key=lambda n: (n.lineno, n.col_offset)):
        nombre = ast.unparse(nodo.func)
        if nombre.endswith('nombres'):
            continue   # el lector único añade -z y --no-renames
        valores = _constantes(nodo)
        lista = '--name-only' in valores or 'ls-files' in valores
        if not lista:
            continue
        falta = [] if '-z' in valores else ['-z']
        if '--name-only' in valores and set(valores) & git_estado.CON_RENOMBRADOS and '--no-renames' not in valores:
            falta.append('--no-renames')
        if not falta:
            continue
        funcion, n = None, nodo
        while n in padre:
            n = padre[n]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcion = n.name
                break
        if (rel, funcion) in SIN_LISTA or (rel, None) in SIN_LISTA and '--error-unmatch' in valores:
            continue
        yield f'{rel}:{nodo.lineno} {nombre} sin {" ".join(falta)}'


class TrinqueteTest(unittest.TestCase):
    def test_ninguna_lista_de_rutas_de_git_sin_nul(self):
        # Solo inspecciona código versionado; no necesita construir HTML ni Pagefind.
        ficheros = arbol_publicado.versionados(ROOT, 'scripts/*.py', 'scripts/**/*.py', 'qa/*.py')
        malos = []
        for rel in ficheros:
            fuente = (ROOT / rel).read_text(encoding='utf-8')
            if '--name-only' in fuente or 'ls-files' in fuente:
                malos.extend(_llamadas_sin_nul(rel, fuente))
        self.assertEqual(malos, [], 'usa git_estado.nombres() o arbol_publicado.versionados() (CI-027)')

    def test_el_trinquete_detecta_el_patron_viejo(self):
        viejo = ("import subprocess\n"
                 "def f():\n"
                 "    return subprocess.run(['git', 'diff', '--name-only', 'a', 'b'], text=True).stdout.splitlines()\n"
                 "def g():\n"
                 "    return subprocess.run(['git', 'diff', '-z', '--name-only', 'a'], text=True).stdout\n"
                 "def h(r):\n"
                 "    return r(['git', 'ls-files'], text=True).stdout.splitlines()\n")
        self.assertEqual([m.split(' sin ')[1] for m in _llamadas_sin_nul('scripts/x.py', viejo)],
                         ['-z --no-renames', '--no-renames', '-z'])

    def test_las_excepciones_siguen_existiendo(self):
        for (rel, funcion) in SIN_LISTA:
            fuente = (ROOT / rel).read_text(encoding='utf-8')
            if funcion:
                self.assertTrue(f'def {funcion}(' in fuente, f'{rel}: excepción huérfana, quitarla de SIN_LISTA')


if __name__ == '__main__':
    unittest.main()
