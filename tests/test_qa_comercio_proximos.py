"""Recommendations browser QA en rojo desde el 15/12/2026: dos aserciones de qa/ no cuadraban con la web.

1. `qa/reading-commerce-browser.mjs` exigía `/book/isbn/<13 dígitos>` en el enlace «Goodreads · ver opiniones», pero
   la ficha enlaza a la búsqueda por ISBN a propósito desde #2334 (la ruta /book/isbn/ da 404 si Goodreads no tiene la
   edición; ver tests/test_enlace_goodreads_ficha.py). El generador es correcto; la aserción estaba desactualizada.
2. `qa/reading-upcoming-browser.mjs` leía el total con `/^(\\d+)/` y la web escribe «1.787 libros» (miles con punto):
   leía 1 y fallaba «hay más de una página de próximos». Ahora usa qa/lib/numero-es.mjs.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')
COMERCIO = (ROOT / 'qa' / 'reading-commerce-browser.mjs').read_text(encoding='utf-8')
PROXIMOS = (ROOT / 'qa' / 'reading-upcoming-browser.mjs').read_text(encoding='utf-8')
ISBN = '9788498382372'


def _href_que_genera_la_ficha() -> str:
    m = re.search(r"ref\.href = '([^']+)' \+ isbn", JS)
    assert m, 'assets/reading-catalogue.js ya no arma el enlace de Goodreads como prefijo + isbn'
    return m.group(1) + ISBN


def test_aserto_goodreads_de_comercio_acepta_el_enlace_que_genera_la_ficha():
    linea = next(l for l in COMERCIO.splitlines() if "ratingLink.getAttribute('href')" in l)
    literal = re.search(r'assert\.match\([^,]+,\s*/(.+)/\)', linea)
    assert literal, f'no encuentro la expresión regular de la aserción en: {linea}'
    patron = re.compile(literal.group(1).replace('\\/', '/'))
    href = _href_que_genera_la_ficha()
    assert patron.search(href), f'la aserción de qa/reading-commerce-browser.mjs rechaza {href}'


def test_proximos_no_lee_el_total_con_regex_ingenua():
    assert 'match(/^(\\d+)/)' not in PROXIMOS, 'el contador agrupa miles con punto: «1.787 libros» se leería como 1'
    assert 'numero-es.mjs' in PROXIMOS


@pytest.mark.skipif(shutil.which('node') is None, reason='sin node')
def test_numero_es_offline():
    r = subprocess.run(['node', 'qa/lib/numero-es.test.mjs'], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'numero-es.test: OK' in r.stdout
