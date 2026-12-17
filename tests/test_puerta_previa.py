"""Contrato de scripts/puerta_previa.py: qué contratos elige para un cambio dado.

Los dos fallos de #1924 (07/12/2026) son el caso de prueba: un workflow nuevo debe alcanzar al contrato del
registro de departamentos aunque este no nombre el workflow, y un test tocado se elige siempre.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import puerta_previa  # noqa: E402


def _repo(raiz: Path, ficheros: dict) -> Path:
    for ruta, texto in ficheros.items():
        (raiz / ruta).parent.mkdir(parents=True, exist_ok=True)
        (raiz / ruta).write_text(texto, encoding='utf-8')
    return raiz


def test_workflow_nuevo_alcanza_registro_y_transversales(tmp_path: Path) -> None:
    raiz = _repo(tmp_path, {
        'scripts/empleados_latido.py': "WF = ROOT / '.github' / 'workflows'\n",
        'tests/test_empleados_registro.py': 'import empleados_latido\n',
        'tests/test-recorre.py': "for f in Path('.github/workflows').glob('*.yml'): pass\n",
        'tests/test_ajeno.py': 'import json\n',
    })
    elegidos = puerta_previa.elegir(['.github/workflows/metodo-semanal.yml'], raiz)
    assert 'tests/test_empleados_registro.py' in elegidos, elegidos
    assert 'tests/test-recorre.py' in elegidos
    assert 'tests/test_ajeno.py' not in elegidos


def test_tocado_y_modulo_por_import(tmp_path: Path) -> None:
    raiz = _repo(tmp_path, {
        'scripts/agente/guarda.py': '',
        'scripts/cola_fusiones.py': '',
        'tests/test_corte_generados.py': '',
        'tests/test_guarda.py': 'from agente import guarda\n',
        'tests/test_cola.py': 'import cola_fusiones\n',
        # «guarda» suelto es una palabra corriente: no basta para elegir el contrato.
        'tests/test_palabra.py': '# se guarda el estado\n',
    })
    elegidos = puerta_previa.elegir(['tests/test_corte_generados.py', 'scripts/agente/guarda.py',
                                     'scripts/cola_fusiones.py'], raiz)
    assert elegidos['tests/test_corte_generados.py'] == 'tocado'
    assert 'tests/test_guarda.py' in elegidos and 'tests/test_cola.py' in elegidos
    assert 'tests/test_palabra.py' not in elegidos


def test_js_publico_corre_los_verificadores_que_la_pr_ya_no_corre(tmp_path: Path) -> None:
    """#1996 (09/12): un evento de analítica nuevo en v1-shell.js sin registrar solo lo vio la carcasa tras fusionar."""
    raiz = _repo(tmp_path, {'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['assets/v1-shell.js'], raiz)
    assert 'scripts/check-analytics-taxonomy.py --check --solo-versionados' in elegidos, elegidos
    assert 'scripts/check-runtime-scoping.py' in elegidos
    registro = puerta_previa.elegir(['data/analytics-events.json'], raiz)
    assert list(registro) == ['scripts/check-analytics-taxonomy.py --check --solo-versionados'], registro
    assert not puerta_previa.elegir(['assets/reading-catalogue.css', 'assets/sub/x.js'], raiz)


def test_fichero_de_carpeta_recorrida_elige_su_contrato(tmp_path: Path) -> None:
    """#2076 (10/12): el ADR 0005 sin «## Alternativas» solo lo vio test_lecciones en la CI."""
    raiz = _repo(tmp_path, {'tests/test_lecciones.py': "carpeta = RAIZ / 'docs' / 'decisiones'\n",
                            'tests/test_barra.py': "Path('docs/decisiones').glob('*.md')\n",
                            'tests/test_docs.py': "Path('docs').glob('*.md')\n",
                            'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['docs/decisiones/0005-x.md'], raiz)
    assert elegidos.get('tests/test_lecciones.py') == 'recorre docs/decisiones/', elegidos
    assert 'tests/test_barra.py' in elegidos
    assert 'tests/test_docs.py' not in elegidos and 'tests/test_ajeno.py' not in elegidos
    assert not puerta_previa.elegir(['docs/decisiones-viejas/x.md'], raiz)


def test_py_modificado_corre_los_trinquetes_de_su_carpeta(tmp_path: Path) -> None:
    """#2000 (09/12): un `git ls-files` suelto en un script ya existente solo lo vio el trinquete en la CI."""
    raiz = _repo(tmp_path, {'tests/test_trinquete.py': "for f in (ROOT / 'scripts').rglob('*.py'): pass\n",
                            'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['scripts/viejo.py'], raiz)
    assert elegidos.get('tests/test_trinquete.py') == 'recorre scripts/ y cambia un fichero suyo', elegidos
    assert 'tests/test_ajeno.py' not in elegidos
    assert 'tests/test_trinquete.py' not in puerta_previa.elegir(['scripts/datos.json'], raiz)


def test_fichero_tocado_en_qa_o_assets_elige_los_contratos_que_recorren_la_carpeta(tmp_path: Path) -> None:
    """#2381 (17/12): un .mjs tocado en qa/ no arrastraba test_salida_qa_js.py (RECORRE_CARPETA solo cubria scripts/tests)."""
    raiz = _repo(tmp_path, {'tests/test_salida_qa_js.py': "for f in (ROOT / 'qa').glob('*.mjs'): pass\n",
                            'tests/test_assets.py': "for f in Path('assets').rglob('*.js'): pass\n",
                            'tests/test_ajeno.py': 'import json\n'})
    qa = puerta_previa.elegir(['qa/recorrido-clics-escritorio.mjs'], raiz)
    assert qa == {'tests/test_salida_qa_js.py': 'recorre qa/ y cambia un fichero suyo'}, qa
    assets = puerta_previa.elegir(['assets/x.js'], raiz)
    assert assets.get('tests/test_assets.py') == 'recorre assets/ y cambia un fichero suyo', assets
    assert 'tests/test_ajeno.py' not in assets


def test_claves_de_un_modulo_de_paquete() -> None:
    assert puerta_previa.claves('scripts/agente/guarda.py') == [
        'scripts/agente/guarda.py', 'agente.guarda', 'from agente import guarda']
    assert puerta_previa.claves('data/expertos.json') == ['data/expertos.json', 'expertos.json']


if __name__ == '__main__':
    import tempfile
    for prueba in (test_workflow_nuevo_alcanza_registro_y_transversales, test_tocado_y_modulo_por_import,
                   test_js_publico_corre_los_verificadores_que_la_pr_ya_no_corre,
                   test_py_modificado_corre_los_trinquetes_de_su_carpeta):
        with tempfile.TemporaryDirectory() as d:
            prueba(Path(d))
    test_claves_de_un_modulo_de_paquete()
    print('ok test_puerta_previa')
