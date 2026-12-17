"""Los scripts qa/*.mjs no escriben donde diga el argumento (16/12/2026, lección qa-salida-por-argumento).

SonarCloud marcó «path traversal» en 4 PR por scripts de QA que escribían en la ruta recibida por argumento; cada
script repetía a mano `path.basename` + `['', '.', '..']`. Ahora todos pasan por qa/lib/salida-qa.mjs (gemelo de
qa/salida_qa.py). Este test lanza el test offline del helper y exige que todo script de qa/ que lea argumentos y
escriba ficheros use el helper, salvo los de EXENTOS (el argumento no decide la ruta).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = 'salida-qa.mjs'
LEE_ARGUMENTOS = re.compile(r'process\.argv(\[[2-9]\]|\.slice\(\s*2|\.indexOf|\.includes|\.find)|\bparseArgs\s*\(')
ESCRIBE = re.compile(r'\b(writeFile(Sync)?|appendFile(Sync)?|createWriteStream)\s*\(')
# Fichero → por qué el argumento no decide dónde se escribe.
EXENTOS = {
    'qa/enlaces-compra-lector.mjs': 'argv es la URL base y el tamaño de la muestra; escribe en .ci/ fijo',
    'qa/visual-regression-browser.mjs': 'argv solo trae --update-baseline; rutas fijas',
}


@pytest.mark.skipif(shutil.which('node') is None, reason='sin node')
def test_helper_js_offline():
    r = subprocess.run(['node', 'qa/lib/salida-qa.test.mjs'], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'salida-qa.test: OK' in r.stdout


def test_scripts_qa_que_escriben_por_argumento_usan_el_helper():
    sin_helper = []
    for fichero in sorted((ROOT / 'qa').rglob('*.mjs')):
        rel = fichero.relative_to(ROOT).as_posix()
        if rel.startswith('qa/lib/') or rel.endswith('.test.mjs') or rel in EXENTOS:
            continue
        texto = fichero.read_text(encoding='utf-8')
        if LEE_ARGUMENTOS.search(texto) and ESCRIBE.search(texto) and HELPER not in texto:
            sin_helper.append(rel)
    assert not sin_helper, (
        f'scripts de QA que leen argumentos y escriben sin qa/lib/{HELPER} (Sonar path traversal): {sin_helper}. '
        'Usa rutaInforme(nombre) para informes o rutaSalidaSegura(ruta) para rutas completas; si el argumento '
        'no decide la ruta, añádelo a EXENTOS con el motivo.')


def test_sin_validacion_de_nombre_a_mano():
    """La lista ['', '.', '..'] a mano es la señal de que alguien vuelve a reimplementar el helper."""
    a_mano = []
    patron = re.compile(r"""\[\s*(['"])\1\s*,\s*(['"])\.\2\s*,\s*(['"])\.\.\3\s*\]""")
    for fichero in sorted((ROOT / 'qa').rglob('*.mjs')):
        if fichero.name == HELPER:
            continue
        if patron.search(fichero.read_text(encoding='utf-8')):
            a_mano.append(fichero.relative_to(ROOT).as_posix())
    assert not a_mano, f'validación de nombre de informe a mano (usa qa/lib/{HELPER}): {a_mano}'


def test_exentos_existen():
    for rel in EXENTOS:
        assert (ROOT / rel).is_file(), f'EXENTOS apunta a un fichero que ya no existe: {rel}'
