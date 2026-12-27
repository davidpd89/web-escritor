"""25/12/2026 (David): el Atlas y el catálogo no dependen uno del otro. La portada del Atlas cargaba reading-catalogue.css y
cada cambio de versión de esa hoja dejaba main en rojo hasta regenerarla."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ninguna_pagina_del_atlas_carga_hojas_ni_codigo_del_catalogo():
    paginas = sorted((ROOT / 'atlas-literario').rglob('index.html'))
    assert paginas
    ajenas = [(p.relative_to(ROOT).as_posix(), x) for p in paginas
              for x in re.findall(r'(?:href|src)="/assets/([^"?]+)', p.read_text(encoding='utf-8'))
              # Las portadas (reading-covers/) son imágenes de los libros, no hojas ni código del catálogo (26/12).
              if x.startswith(('reading-', 'v1-recommendations', 'v1-tools')) and not x.startswith('reading-covers/')]
    assert ajenas == []


def test_la_hoja_del_atlas_cubre_lo_que_pinta_su_portada():
    css = (ROOT / 'assets/atlas-base.css').read_text(encoding='utf-8')
    for clase in ('.catalogue-hero', '.catalogue-layout', '.catalogue-card', '.catalogue-facet', '.dp-guia-aviso'):
        assert clase in css
