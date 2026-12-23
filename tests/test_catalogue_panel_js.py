"""Los recorridos con ratón no tocan grupos de casillas fuera de escena (#2767, 23/12/2026).

Con las categorías de Amazon, scripts/build-reading-catalogue.py deja el «Género» y el «Tipo de libro» antiguos
fuera de escena (`data-facet-offstage hidden`). qa/recorrido-clics-escritorio.mjs seguía haciendo clic en
`input[data-facet="genero"]`, sin caja, y se cortaba con «scrollIntoViewIfNeeded: Timeout». Clase: un recorrido QA
que apunta a un grupo de casillas por su clave fija en vez de al grupo que ve el lector. Control: qa/lib/catalogue-panel.mjs
elige el grupo visible (visibleFacet) y revealFilter rechaza los de fuera de escena; este test lanza su test offline
y exige que el recorrido de escritorio use el helper.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which('node') is None, reason='sin node')
def test_helper_panel_offline():
    r = subprocess.run(['node', 'qa/lib/catalogue-panel.test.mjs'], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'catalogue-panel.test: OK' in r.stdout


def test_recorrido_escritorio_elige_el_grupo_visible():
    texto = (ROOT / 'qa/recorrido-clics-escritorio.mjs').read_text(encoding='utf-8')
    assert 'visibleFacet(' in texto, 'el recorrido de escritorio debe elegir el grupo de género con visibleFacet()'
    for fijo in ('data-facet="genero"', 'data-facet-group="genero"', 'data-facet="grupo"', 'data-facet-group="grupo"'):
        assert fijo not in texto, f'el recorrido de escritorio apunta a {fijo}: queda fuera de escena con las rutas de Amazon'

