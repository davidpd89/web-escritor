"""Recommendations browser QA en rojo desde el 15/12/2026: `qa/reading-upcoming-browser.mjs` leía el total con
`/^(\\d+)/` y la web escribe «1.787 libros» (miles con punto): leía 1 y fallaba «hay más de una página de próximos».
Ahora usa qa/lib/numero-es.mjs.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROXIMOS = (ROOT / 'qa' / 'reading-upcoming-browser.mjs').read_text(encoding='utf-8')

def test_proximos_no_lee_el_total_con_regex_ingenua():
    assert 'match(/^(\\d+)/)' not in PROXIMOS, 'el contador agrupa miles con punto: «1.787 libros» se leería como 1'
    assert 'numero-es.mjs' in PROXIMOS


@pytest.mark.skipif(shutil.which('node') is None, reason='sin node')
def test_numero_es_offline():
    r = subprocess.run(['node', 'qa/lib/numero-es.test.mjs'], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'numero-es.test: OK' in r.stdout
