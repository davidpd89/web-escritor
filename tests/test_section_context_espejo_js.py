"""La barra de sección se pinta dos veces: en HTML (scripts/build-section-context-nav.py) y en JS
(assets/v1-editorial-interior-v4.js, buildContextNav). Si las listas de enlaces divergen, el job «parity»
falla en todas las páginas de la sección, pero solo cuando una PR toca esas páginas (#1733 añadió «Géneros»
solo en Python y lo descubrió #1859 con 1949 páginas). Este contrato compara las dos fuentes sin generar nada.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _contextos_python() -> list[tuple[str, str, list[tuple[str, str]]]]:
    spec = importlib.util.spec_from_file_location('section_nav', ROOT / 'scripts/build-section-context-nav.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules['section_nav'] = mod  # dataclasses necesita el módulo registrado
    spec.loader.exec_module(mod)
    return [(c.key, c.label, [tuple(l) for l in c.links]) for c in mod.CONTEXTS]


def _contextos_js() -> list[tuple[str, str, list[tuple[str, str]]]]:
    js = (ROOT / 'assets/v1-editorial-interior-v4.js').read_text(encoding='utf-8')
    salida = []
    for bloque in re.finditer(r"\{\s*key: '([^']+)', label: '([^']+)',(.*?)\]\s*\}", js, re.S):
        enlaces = re.findall(r"\['([^']+)', '([^']+)'\]", bloque.group(3))
        salida.append((bloque.group(1), bloque.group(2), enlaces))
    return salida


def test_las_barras_de_seccion_de_python_y_js_coinciden():
    python = _contextos_python()
    js = _contextos_js()
    assert python, 'No se leyeron contextos de Python'
    assert js == python
