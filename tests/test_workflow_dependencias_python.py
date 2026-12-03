"""Un job que ejecuta un script de Python del repo instala antes las dependencias de terceros que ese script
importa (directa o transitivamente por módulos locales).

Clase de fallo: reading-growth-simulation.yml ejecutaba qa/reading-growth-simulation.py, que carga el builder del
catálogo, que importa PIL; el job no instalaba scripts/requirements.txt y la simulación nocturna caía con
ModuleNotFoundError (run 47034571558, 03/12/2026).
"""
import ast
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
LOCAL_DIRS = (ROOT / 'scripts', ROOT / 'qa', ROOT)
STDLIB = set(sys.stdlib_module_names) | {'__future__'}

# nombre de paquete en requirements -> módulo que se importa
PAQUETE_A_MODULO = {'pillow': 'PIL', 'pyyaml': 'yaml', 'beautifulsoup4': 'bs4', 'python-dateutil': 'dateutil'}
SCRIPT_RE = re.compile(r'\bpython3?\s+(?:-[A-Za-z]+\s+)*((?:scripts|qa)/[\w./-]+\.py)')
CARGA_POR_RUTA = {'spec_from_file_location', 'run_path', 'SourceFileLoader'}
INSTALA_RE = re.compile(r'pip3?\s+install|uv\s+pip|requirements')


def requisitos():
    mods = set()
    for linea in (ROOT / 'scripts' / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        linea = linea.split('#')[0].strip()
        if not linea:
            continue
        nombre = re.split(r'[<>=!~\[ ;]', linea, maxsplit=1)[0].strip().lower()
        mods.add(PAQUETE_A_MODULO.get(nombre, nombre.replace('-', '_')))
    return mods


def local(nombre):
    for base in LOCAL_DIRS:
        for cand in (base / f'{nombre}.py', base / nombre / '__init__.py'):
            if cand.is_file():
                return cand
    return None


def imports_cerrados(script, terceros):
    """Módulos de terceros importados por script y por los módulos locales que importa (a nivel de módulo o no)."""
    vistos, pendientes, encontrados = set(), [script], set()
    while pendientes:
        f = pendientes.pop()
        if f in vistos:
            continue
        vistos.add(f)
        try:
            arbol = ast.parse(f.read_text(encoding='utf-8'))
        except (SyntaxError, UnicodeDecodeError):
            continue
        nombres = []
        # Solo lo que se ejecuta al importar: nivel de módulo, fuera de funciones, clases y try (un import
        # perezoso o protegido no rompe el arranque del script).
        for nodo in arbol.body:
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Try)):
                continue
            for n in ast.walk(nodo):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    break
                if isinstance(n, ast.Import):
                    nombres += [a.name.split('.')[0] for a in n.names]
                elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                    nombres.append(n.module.split('.')[0])
                elif isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', '')) in CARGA_POR_RUTA:
                    # Carga por ruta: importlib.util.spec_from_file_location('x', ROOT / 'scripts/x.py').
                    for c in ast.walk(n):
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.endswith('.py'):
                            cand = local(Path(c.value).stem)
                            if cand:
                                pendientes.append(cand)
        for nombre in nombres:
            if nombre in STDLIB:
                continue
            cand = local(nombre)
            if cand:
                pendientes.append(cand)
            elif nombre in terceros:
                encontrados.add(nombre)
    return encontrados


def instala_accion_local(uses):
    """Una acción compuesta del repo (uses: ./.github/actions/x) que instala dependencias cuenta como instalación."""
    if not uses.startswith('./'):
        return False
    base = ROOT / uses[2:]
    for nombre in ('action.yml', 'action.yaml'):
        if (base / nombre).is_file():
            return bool(INSTALA_RE.search((base / nombre).read_text(encoding='utf-8')))
    return False


def jobs():
    for wf in sorted(WORKFLOWS.glob('*.yml')):
        datos = yaml.safe_load(wf.read_text(encoding='utf-8')) or {}
        for nombre, job in (datos.get('jobs') or {}).items():
            pasos = job.get('steps') or []
            yield wf.name, nombre, pasos


class DependenciasPythonTest(unittest.TestCase):
    def test_job_instala_lo_que_importan_sus_scripts(self):
        terceros = requisitos()
        fallos = []
        for wf, job, pasos in jobs():
            instalado = False
            for paso in pasos:
                run = str(paso.get('run') or '')
                if INSTALA_RE.search(run) or instala_accion_local(str(paso.get('uses') or '')):
                    instalado = True
                    continue
                if instalado:
                    continue
                for ruta in SCRIPT_RE.findall(run):
                    script = ROOT / ruta
                    if not script.is_file():
                        continue
                    faltan = imports_cerrados(script, terceros)
                    if faltan:
                        fallos.append(f'{wf}:{job}: {ruta} importa {sorted(faltan)} sin pip install previo')
        self.assertEqual([], fallos, '\n'.join(fallos))

    def test_detecta_el_caso_de_la_simulacion(self):
        script = ROOT / 'qa' / 'reading-growth-simulation.py'
        if script.is_file():
            self.assertIn('PIL', imports_cerrados(script, requisitos()))


if __name__ == '__main__':
    unittest.main()
