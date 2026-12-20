"""Todo fichero de data/ que escribe un módulo de la carga nocturna lo puede publicar la carga.

Causa (14/12, run 49306223561): #2263 hizo que la carga escribiera data/reading-reglas-por-reparar.json, pero la
política del publicador (publish-reading-refresh.EXACT) no lo admitía; la carga entera cayó al ensamblar la PR con
«Cambios fuera de los artefactos permitidos». La clase es «un módulo de la carga escribe un fichero nuevo y nadie lo
añade a la política»: el control recorre los módulos que importa refresh-reading-catalogue.py (también los cargados
con spec_from_file_location) y exige que cada constante data/*.json que una función del módulo escribe esté admitida.
"""
import ast
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
ENTRADA = SCRIPTS / 'refresh-reading-catalogue.py'
ESCRITURA = re.compile(r"\.write_text\(|\.write_bytes\(|json\.dump\(|write_if_changed\(|write_changed\(|open\([^)]*['\"][wa]b?['\"]")
RUTA_DATOS = re.compile(r"data/[A-Za-z0-9_./-]+\.json")

# Ficheros que algún módulo de la carga escribe pero que la carga NO debe publicar, con su motivo.
NO_SE_PUBLICAN = {
    'data/editoriales-wikidata-fuente.json': 'solo lo escribe el subcomando manual `editoriales_wikidata.py descargar`',
    'data/editoriales-wikidata.json': 'solo lo escribe el subcomando manual `editoriales_wikidata.py emparejar`',
    'data/editoriales.json': 'reading_intake_fetch solo lo lee (configuración por defecto)',
    'data/reading-intake-sources.example.json': 'reading_intake_fetch solo lo lee (configuración por defecto)',
}


def _modulos_de_la_carga():
    vistos, pendientes = set(), [ENTRADA]
    while pendientes:
        ruta = pendientes.pop()
        if ruta in vistos or not ruta.exists():
            continue
        vistos.add(ruta)
        arbol = ast.parse(ruta.read_text(encoding='utf-8'))
        for nodo in ast.walk(arbol):
            nombres = []
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
                nombres = [nodo.module]
            elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and re.fullmatch(r'scripts/[\w-]+\.py', nodo.value):
                pendientes.append(ROOT / nodo.value)
            for n in nombres:
                pendientes.append(SCRIPTS / (n.split('.')[0] + '.py'))
    return sorted(vistos)


def _texto_constante(valor):
    if isinstance(valor, ast.Constant) and isinstance(valor.value, str):
        return valor.value
    if isinstance(valor, ast.BinOp) and isinstance(valor.op, ast.Div):
        return _texto_constante(valor.right)
    return None


def _rutas_escritas(ruta):
    """Constantes de módulo data/*.json que alguna función del módulo nombra y que además escribe algo."""
    fuente = ruta.read_text(encoding='utf-8')
    arbol = ast.parse(fuente)
    constantes = {}
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
            texto = _texto_constante(nodo.value)
            if texto and RUTA_DATOS.fullmatch(texto):
                constantes[nodo.targets[0].id] = texto
    funciones = [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    # También escribe la función que llama a un ayudante local que escribe: 20/12 (run 50567045622),
    # normalize-reading-authors.record_retirements guardaba con `write(RETIREMENTS, …)` y el control no lo veía.
    escritoras = {f.name for f in funciones if ESCRITURA.search(ast.get_source_segment(fuente, f) or '')}
    while True:
        nuevas = {f.name for f in funciones if f.name not in escritoras and any(
            isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in escritoras for c in ast.walk(f))}
        if not nuevas:
            break
        escritoras |= nuevas
    escritas = set()
    for nodo in funciones:
        if nodo.name not in escritoras:
            continue
        usados = {n.id for n in ast.walk(nodo) if isinstance(n, ast.Name)}
        escritas |= {constantes[c] for c in usados & constantes.keys()}
    return escritas


class CargaEscribeSoloLoPublicable(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('publicador_carga', SCRIPTS / 'publish-reading-refresh.py')
        self.publicador = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.publicador)

    def test_recorre_los_modulos_de_la_carga(self):
        nombres = {p.name for p in _modulos_de_la_carga()}
        for esperado in ('reparar_en_origen.py', 'reading_quarantine.py', 'publish-reading-refresh.py'):
            self.assertIn(esperado, nombres)

    def test_todo_fichero_de_datos_que_escribe_la_carga_es_publicable(self):
        fuera = sorted(f'{r} ({m.name})' for m in _modulos_de_la_carga() for r in _rutas_escritas(m)
                       if r not in NO_SE_PUBLICAN and not self.publicador.allowed_path(r))
        self.assertEqual(fuera, [], 'La carga escribe ficheros que su publicador rechazaría: añádelos a '
                                    'publish-reading-refresh.EXACT y ci_content_lane.CONTENT_GLOBS, o a NO_SE_PUBLICAN con motivo')

    def test_el_registro_de_reglas_nuevas_es_publicable(self):
        import sys
        sys.path.insert(0, str(SCRIPTS))
        import reparar_en_origen
        self.assertTrue(self.publicador.allowed_path(reparar_en_origen.REGISTRO))


if __name__ == '__main__':
    unittest.main()
