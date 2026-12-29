"""Enlaces literales del builder del catálogo que abren otra pestaña: lo anuncian ya en el código (WCAG G201).

tests/test_reading_new_tab_hint.py lo mira en las páginas construidas (solo en Actions, tras la construcción entera);
este contrato ve en segundos el caso que lo puso rojo en main el 29/12/2026: la nota de fuentes de los premios
(«<a … target="_blank">Wikidata</a>») sin el aviso para lectores de pantalla.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BUILDER = (RAIZ / 'scripts' / 'build-reading-catalogue.py').read_text(encoding='utf-8')
LITERAL = re.compile(r'<a [^<>]*target="_blank"[^<>]*>([^<>{}\'"+]+)</a>')


def sin_aviso(fuente: str) -> list[str]:
    return [m.group(0)[:120] for m in LITERAL.finditer(fuente) if 'otra pestaña' not in m.group(0)]


def test_los_enlaces_literales_a_otra_pestana_lo_anuncian():
    assert sin_aviso(BUILDER) == []


def test_el_detector_ve_el_caso_de_wikidata():
    assert sin_aviso('<a href="https://www.wikidata.org/" rel="noopener" target="_blank">Wikidata</a>')
    assert not sin_aviso('<a href="x" target="_blank">Wikidata<span class="sr-only"> (otra pestaña)</span></a>')
