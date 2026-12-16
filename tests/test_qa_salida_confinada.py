"""Los informes de QA no se escriben donde diga un argumento (lección salida-qa-confinada, 16/12/2026).

SonarCloud marcó «path traversal» en cuatro PR seguidas (#2325-#2329): recorridos de qa/ que aceptaban `--json RUTA`
o `--salida DIR` y escribían allí. La clase se cierra con dos piezas: los ayudantes qa/salida_qa.py y
qa/lib/salida-qa.mjs (solo cuenta el último componente) y este control estático sobre qa/.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
QA = RAIZ / 'qa'

# process.argv leído como valor (no `process.argv.includes('--flag')` ni el `process.argv[1]` de «¿es CLI?»)
ARGV_VALOR = re.compile(r"process\.argv(?!\.includes\()(?!\[1\])")
ESCRIBE = re.compile(r"\b(writeFile|writeFileSync|createWriteStream|appendFile|appendFileSync)\b")
CONFINA = re.compile(r"\bbasename\(|salida-qa\.mjs")


def _scripts_qa() -> list[Path]:
    return sorted(p for p in QA.rglob('*.mjs') if 'node_modules' not in p.parts)


def test_scripts_qa_que_escriben_lo_que_dice_argv_confinan_la_salida():
    culpables = []
    for p in _scripts_qa():
        s = p.read_text(encoding='utf-8')
        if ARGV_VALOR.search(s) and ESCRIBE.search(s) and not CONFINA.search(s):
            culpables.append(p.relative_to(RAIZ).as_posix())
    assert not culpables, (
        'Estos scripts de qa/ escriben en una ruta que puede venir de la línea de órdenes; usa '
        'rutaInforme/directorioInforme de qa/lib/salida-qa.mjs (o basename) para que solo cuente el nombre: '
        + ', '.join(culpables)
    )


def test_el_control_detecta_el_caso_que_marcó_sonar():
    malo = "const out = process.argv[2];\nawait writeFile(out, 'x');\n"
    bueno = "import { rutaInforme } from './lib/salida-qa.mjs';\nawait writeFile(rutaInforme(process.argv[2]), 'x');\n"
    bandera = "const U = process.argv.includes('--update');\nawait writeFile(OUT, 'x');\n"
    assert ARGV_VALOR.search(malo) and ESCRIBE.search(malo) and not CONFINA.search(malo)
    assert CONFINA.search(bueno)
    assert not ARGV_VALOR.search(bandera)


@pytest.mark.skipif(shutil.which('node') is None, reason='sin node')
def test_ayudante_js_confina_a_qa_artifacts(tmp_path):
    modulo = (QA / 'lib' / 'salida-qa.mjs').as_uri()
    base = tmp_path.as_posix()
    codigo = (
        f"import {{ rutaInforme, directorioInforme }} from '{modulo}';\n"
        "const r = {};\n"
        f"for (const n of ['../fuera.json', '/etc/x.json', 'C:/Windows/y.json', 'ok.json']) r[n] = rutaInforme(n, '{base}');\n"
        f"r.dir = directorioInforme('../../capturas', '{base}');\n"
        "for (const n of ['..', '.', '']) { try { rutaInforme(n, '" + base + "'); r[n] = 'ACEPTADO'; } catch { r[n] = 'rechazado'; } }\n"
        "console.log(JSON.stringify(r));\n"
    )
    salida = subprocess.run(['node', '--input-type=module', '-e', codigo], capture_output=True, text=True, check=True)
    r = json.loads(salida.stdout)
    for clave in ('../fuera.json', '/etc/x.json', 'C:/Windows/y.json', 'ok.json', 'dir'):
        assert Path(r[clave]).resolve().parent == tmp_path.resolve(), (clave, r[clave])
    assert Path(r['dir']).is_dir()
    assert r['..'] == r['.'] == r[''] == 'rechazado'
