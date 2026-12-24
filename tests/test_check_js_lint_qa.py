"""ESLint (no-undef) también sobre los recorridos de QA (qa/**/*.mjs).

23/12: #2695 metió el bloque de género de qa/recorrido-bugs-movil.mjs en un `else { ... }` con su `let s` dentro;
el buscador y el orden asignaban `s` fuera de ese ámbito y el recorrido lanzaba ReferenceError en cada
dispositivo, así que no probaba nada. El lint del sitio solo miraba assets/*.js.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def _modulo(nombre: str, ruta: str):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_check_js_lint_incluye_los_recorridos_de_qa():
    ficheros = _modulo('check_js_lint', 'scripts/check-js-lint.py').lista_ficheros()
    assert 'qa/recorrido-bugs-movil.mjs' in ficheros
    assert any(f.startswith('assets/') and f.endswith('.js') for f in ficheros)


def test_la_config_de_eslint_cubre_qa_con_no_undef():
    texto = (RAIZ / 'eslint.config.mjs').read_text(encoding='utf-8')
    assert "files: ['qa/**/*.mjs']" in texto
    assert "'no-undef': 'error'" in texto


def test_la_puerta_previa_lanza_el_lint_al_tocar_qa():
    patron = _modulo('puerta_previa', 'scripts/puerta_previa.py').VERIFICADORES_TRAS_FUSIONAR['scripts/check-js-lint.py']
    assert patron.match('qa/recorrido-bugs-movil.mjs')
    assert patron.match('qa/lib/salida-qa.mjs')
    assert not patron.match('qa/notas.md')


def test_s_del_recorrido_movil_se_declara_fuera_del_bloque_de_un_paso():
    texto = (RAIZ / 'qa/recorrido-bugs-movil.mjs').read_text(encoding='utf-8')
    declaracion = texto.index('\n    let s;\n')
    assert declaracion < texto.index("s = await coherencia('busqueda quijote')")
    # El paso de los chips de género se retiró con sus páginas (#2909); el último que la usa es el del orden.
    assert declaracion < texto.index("s = await coherencia(`orden ${val}`)")


@pytest.mark.skipif(not (RAIZ / 'node_modules/eslint/bin/eslint.js').exists() or not shutil.which('node'),
                    reason='sin node_modules/eslint (worktree sin npm ci): lo corre js-lint.yml')
def test_eslint_no_ve_variables_sin_declarar_en_qa():
    r = subprocess.run([shutil.which('node'), 'node_modules/eslint/bin/eslint.js', 'qa'], cwd=RAIZ,
                       capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
    assert r.returncode == 0, r.stdout + r.stderr
