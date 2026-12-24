"""Fable R4-12 (F9): ninguna lista de GitHub se corta en silencio.

`gh ... list --limit N` y `per_page=N` devuelven como mucho N sin avisar. La guarda recorre scripts/**/*.py por AST y
exige que toda lista pase por scripts/gh_listas.py, que pagina, falla al llegar al tope o declara una ventana.
R5-15: también los workflows y los scripts que no son Python (shell, cmd, PowerShell, JS), por texto; ahí no hay
ayudante, así que cada lista es `gh api --paginate` o una ventana declarada en VENTANAS con su motivo.
"""
import ast
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import gh_listas  # noqa: E402

AYUDANTES = {'lista', 'ultimas', 'rest_todas', 'rest_ultimas'}
# `gh secret list` y `gh variable list` no tienen --limit: devuelven todo, no hay corte silencioso que vigilar (03/12).
LISTABLES = {'run', 'pr', 'issue', 'release', 'workflow', 'label', 'repo', 'cache'}


def _nombre(func):
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')


def _textos(nodo):
    """Literales de texto de un nodo (también las partes fijas de un f-string)."""
    for x in ast.walk(nodo):
        if isinstance(x, ast.Constant) and isinstance(x.value, str):
            yield x.value


def infracciones(fuente, nombre='x.py'):
    arbol = ast.parse(fuente)
    padres = {hijo: padre for padre in ast.walk(arbol) for hijo in ast.iter_child_nodes(padre)}

    def llamada(nodo):
        while nodo in padres and not isinstance(nodo, ast.Call):
            nodo = padres[nodo]
        return nodo if isinstance(nodo, ast.Call) else None

    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            if nodo.value in ('--limit', '-L'):
                yield f'{nombre}:{nodo.lineno} --limit'
            elif 'per_page=' in nodo.value:
                c = llamada(nodo)
                # `&page=` en la misma URL: el código recorre las páginas él mismo (consumo_actions.runs_desde).
                if (c is None or '--paginate' not in list(_textos(c))) and not (c and any('&page=' in t for t in _textos(c))):
                    yield f'{nombre}:{nodo.lineno} per_page sin --paginate'
        elif isinstance(nodo, ast.Call) and _nombre(nodo.func) not in AYUDANTES:
            fijos = [a.value for a in nodo.args if isinstance(a, ast.Constant)]
            for x in nodo.args:
                if isinstance(x, (ast.List, ast.Tuple)):
                    fijos += [e.value for e in x.elts if isinstance(e, ast.Constant)]
            if any(a in LISTABLES and b == 'list' for a, b in zip(fijos, fijos[1:])):
                yield f'{nombre}:{nodo.lineno} lista de gh sin gh_listas'


_LISTA_TEXTO = re.compile(r'\bgh\s+(?:' + '|'.join(sorted(LISTABLES)) + r')\s+list\b')
TEXTOS = ('.yml', '.yaml', '.sh', '.cmd', '.bat', '.ps1', '.mjs', '.js', '.cjs')
CONTINUACION = ('\\', '^', '`')  # bash, cmd, PowerShell

# Ventanas declaradas fuera de Python: (fichero, trozo de la línea) -> por qué cortar no cambia la respuesta.
VENTANAS = {
    ('.github/workflows/radar-source-monitor.yml', 'gh issue list --state open --search'):
        'solo pregunta si existe una issue con ese título: si hay alguna, la primera página la trae',
    ('.github/workflows/reading-coverage-check.yml', 'gh issue list --state open --search'):
        'solo pregunta si existe una issue con ese título: si hay alguna, la primera página la trae',
    ('.github/workflows/radar-clock-refresh.yml', 'gh issue list --state open --search'):
        'solo pregunta si existe una issue con ese título: si hay alguna, la primera página la trae',
    ('.github/workflows/reading-growth-simulation.yml', 'gh issue list --state open --search'):
        'solo pregunta si existe una issue con ese título: si hay alguna, la primera página la trae',
    ('.github/workflows/weekly-full-audit.yml', '--event workflow_dispatch --limit 10 '):
        'la más reciente de las últimas 4 h en ese workflow, rama y evento: una por noche, sobran 10',
    ('.github/workflows/reading-catalogue-reaper.yml', 'gh run list --workflow reading-catalogue-sync.yml --limit 20'):
        'cargas sin terminar: son las más recientes y la carga corre pocas veces al día; 20 sobran',
    ('.github/workflows/deploy-pages.yml', '--branch main --status success -L 1'):
        'solo el último despliegue en verde (el SHA «antes» del disparo de cada 30 min)',
}


def lineas_logicas(texto):
    """Líneas con las continuaciones unidas, con el número de la primera."""
    actual, inicio = '', None
    for n, linea in enumerate(texto.splitlines(), 1):
        inicio = inicio or n
        if linea.rstrip().endswith(CONTINUACION):
            actual += linea.rstrip()[:-1] + ' '
            continue
        yield inicio, actual + linea
        actual, inicio = '', None
    if actual:
        yield inicio, actual


def infracciones_texto(texto, nombre):
    for n, linea in lineas_logicas(texto):
        if _LISTA_TEXTO.search(linea) or ('per_page=' in linea and '--paginate' not in linea and 'gh ' in linea):
            yield nombre, n, ' '.join(linea.split())


def _ficheros_texto():
    for base in (ROOT / '.github' / 'workflows', ROOT / 'scripts'):
        for f in sorted(base.rglob('*')):
            if f.suffix in TEXTOS and 'node_modules' not in f.parts:
                yield f


class GuardaTest(unittest.TestCase):
    def test_ningun_script_corta_una_lista_en_silencio(self):
        fuera = [i for f in sorted((ROOT / 'scripts').rglob('*.py'))
                 if f.name != 'gh_listas.py' and '__pycache__' not in f.parts
                 for i in infracciones(f.read_text(encoding='utf-8'), str(f.relative_to(ROOT)))]
        self.assertEqual(fuera, [], 'usar gh_listas.lista/ultimas/rest_todas/rest_ultimas')

    def test_ningun_workflow_ni_script_de_texto_corta_una_lista_en_silencio(self):
        usadas, fuera = set(), []
        for f in _ficheros_texto():
            rel = f.relative_to(ROOT).as_posix()
            for _, n, linea in infracciones_texto(f.read_text(encoding='utf-8', errors='replace'), rel):
                ventana = next((k for k in VENTANAS if k[0] == rel and k[1] in linea), None)
                if ventana:
                    usadas.add(ventana)
                else:
                    fuera.append(f'{rel}:{n} {linea[:120]}')
        self.assertEqual(fuera, [], 'usar gh api --paginate o declarar la ventana en VENTANAS con su motivo')
        self.assertEqual(sorted(set(VENTANAS) - usadas), [], 'ventanas muertas: quitarlas de VENTANAS')

    def test_la_guarda_de_texto_ve_cada_forma(self):
        malos = ['n=$(gh run list --workflow x.yml --limit 30 \\\n  --json databaseId)',
                 'gh pr list --state open',
                 'gh api "repos/$R/actions/runs?per_page=100" --jq .total_count',
                 'gh issue ^\n  list --state open']
        for malo in malos:
            with self.subTest(malo=malo):
                self.assertTrue(list(infracciones_texto(malo, 'x.yml')))
        buenos = ['gh api --paginate "repos/$R/actions/workflows/x.yml/runs?status=failure&per_page=100"',
                  'gh run view 1 --json status', 'gh workflow run x.yml --ref main']
        for bueno in buenos:
            with self.subTest(bueno=bueno):
                self.assertEqual(list(infracciones_texto(bueno, 'x.yml')), [])

    def test_la_guarda_ve_cada_forma(self):
        malos = ["gh('run', 'list', '--limit', '20')",
                 "gh('pr', 'list', '--state', 'open')",                 # sin --limit: gh corta en 30
                 "subprocess.run(['gh', 'issue', 'list', '--json', 'n'])",
                 "api(f'/repos/{r}/runs?per_page=50')",
                 "gh('api', f'repos/{r}/pulls/1/files?per_page=100')"]
        for malo in malos:
            with self.subTest(malo=malo):
                self.assertTrue(list(infracciones(malo)))
        buenos = ["gh_listas.lista(gh, 'pr', 'list', '--state', 'open')",
                  "ultimas(gh, 'run', 'list', n=1)",
                  "gh('api', '--paginate', '--slurp', f'repos/{r}/pulls/1/files?per_page=100')",
                  "gh('pr', 'view', '1')"]
        for bueno in buenos:
            with self.subTest(bueno=bueno):
                self.assertEqual(list(infracciones(bueno)), [])


class AyudantesTest(unittest.TestCase):
    def test_lista_completa_o_truncada(self):
        def gh(*args):
            n = int(args[args.index('--limit') + 1])
            return json.dumps(list(range(min(n, 7))))
        self.assertEqual(len(gh_listas.lista(gh, 'pr', 'list', tope=8)), 7)
        with self.assertRaises(gh_listas.Truncada):
            gh_listas.lista(gh, 'pr', 'list', tope=7)
        self.assertEqual(gh_listas.ultimas(gh, 'run', 'list', n=3), [0, 1, 2])

    def test_rest_todas_sigue_las_paginas(self):
        pedidas = []

        def api(ruta):
            pedidas.append(ruta)
            pagina = int(ruta.rsplit('page=', 1)[1])
            return {'jobs': list(range(100)) if pagina < 3 else [1, 2]}
        self.assertEqual(len(gh_listas.rest_todas(api, '/r/jobs?filter=all', 'jobs')), 202)
        self.assertEqual(pedidas[0], '/r/jobs?filter=all&per_page=100&page=1')
        with self.assertRaises(gh_listas.Truncada):
            gh_listas.rest_todas(lambda r: {'jobs': list(range(100))}, '/r', 'jobs', max_paginas=2)

    def test_rest_todas_no_repite_lo_que_la_lista_viva_empuja(self):
        # Entre la página 1 y la 2 llega un elemento nuevo: el último de la 1 reaparece al principio de la 2.
        paginas = {1: [{'id': i} for i in range(100, 0, -1)], 2: [{'id': 1}, {'id': 0}]}
        todas = gh_listas.rest_todas(lambda r: paginas[int(r.rsplit('page=', 1)[1])], '/r')
        self.assertEqual([x['id'] for x in todas], list(range(100, -1, -1)))


class ExistingPrTest(unittest.TestCase):
    """R5-11 (hallazgo 30): si no se sabe si la PR ya existe, no se crea otra."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('publish_radar_refresh', ROOT / 'scripts' / 'publish-radar-refresh.py')
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def _con_gh(self, stdout=None, error=None):
        import subprocess
        from unittest import mock

        def run(cmd, **kw):
            if error:
                raise error
            n = int(cmd[cmd.index('--limit') + 1])
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(stdout(n)), stderr='')
        return mock.patch.object(self.mod.subprocess, 'run', run)

    def test_mas_resultados_que_el_tope_no_es_no_hay(self):
        args = ('pr', 'create', '--head', 'rama')
        with self._con_gh(lambda n: [{'url': f'u{i}'} for i in range(n)]):
            with self.assertRaises(gh_listas.Truncada):
                self.mod._existing_pr(args)

    def test_si_gh_falla_no_es_no_hay(self):
        import subprocess
        with self._con_gh(error=subprocess.CalledProcessError(1, 'gh')):
            with self.assertRaises(subprocess.CalledProcessError):
                self.mod._existing_pr(('pr', 'create', '--head', 'rama'))

    def test_encuentra_la_que_llego_a_crearse(self):
        with self._con_gh(lambda n: [{'url': 'https://x/pull/1'}]):
            self.assertEqual(self.mod._existing_pr(('pr', 'create', '--head', 'rama')), 'https://x/pull/1')


class ReservaDeCupo(unittest.TestCase):
    """24/12: una medida gastó las 5.000 llamadas por hora de la cuenta y la carga del catálogo no se pudo lanzar."""

    def setUp(self):
        self.addCleanup(gh_listas._cupo_bajo.clear)
        gh_listas._cupo_bajo.clear()

    def respuesta(self, quedan, limite=5000, codigo=0):
        texto = f'HTTP/2.0 200 OK\r\nX-Ratelimit-Limit: {limite}\r\nX-Ratelimit-Remaining: {quedan}\r\n\r\n{{"id": 1}}'
        return mock.patch.object(gh_listas.subprocess, 'run',
                                 return_value=mock.Mock(returncode=codigo, stdout=texto, stderr='HTTP 403'))

    def test_stops_asking_when_only_the_reserve_is_left(self):
        with self.respuesta(2000):
            self.assertEqual(gh_listas.medir_api('x'), {'id': 1})
            self.assertEqual(gh_listas.medir_api('x'), {'id': 1})
        with self.respuesta(1999):
            self.assertEqual(gh_listas.medir_api('x'), {'id': 1})
        with self.respuesta(5000) as run, self.assertRaises(gh_listas.CupoBajo):
            gh_listas.medir_api('x')
        run.assert_not_called()

    def test_the_reserve_follows_the_limit_of_each_token(self):
        with self.respuesta(900, limite=1000):  # GITHUB_TOKEN de un workflow
            gh_listas.medir_api('x')
            self.assertEqual(gh_listas.medir_api('x'), {'id': 1})

    def test_a_rejected_call_stops_the_rest(self):
        with self.respuesta(0, codigo=1), self.assertRaisesRegex(RuntimeError, '403'):
            gh_listas.medir_api('x')
        with self.assertRaises(gh_listas.CupoBajo):
            gh_listas.medir_api('x')

    def test_measures_that_ask_once_per_run_use_it(self):
        for nombre in ('consumo_actions', 'ci_tiempos', 'ci_valor_checks', 'puerta_jobs'):
            with self.subTest(nombre):
                texto = (ROOT / 'scripts' / f'{nombre}.py').read_text(encoding='utf-8')
                self.assertIn('medir_api', texto)
                self.assertNotIn("['gh', 'api'", texto)


if __name__ == '__main__':
    unittest.main()
