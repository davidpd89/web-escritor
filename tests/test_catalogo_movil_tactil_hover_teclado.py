"""Catálogo en móvil (jefe09, 16/12/2026): :hover residual, pestaña «Próximos».

Clase: «estados que solo existen con ratón y teclado de escritorio». Contrato sobre el código fuente para la CI sin
navegador; la hoja «Género» y su prueba con navegador se quitaron con los filtros en bloques (#2675).
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CSS = (RAIZ / 'assets' / 'reading-catalogue.css').read_text(encoding='utf-8')
JS = (RAIZ / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')


def hover_con_fondo_fuera_de_media(css: str) -> list[str]:
    """Reglas con :hover que cambian background/color de relleno sin envolverse en @media(hover:hover)."""
    out = []
    for linea in css.splitlines():
        if ':hover' not in linea or linea.lstrip().startswith('@media(hover:hover)'):
            continue
        cuerpo = linea[linea.find('{') + 1:]
        if re.search(r'(?<![-\w])background(-color)?:', cuerpo) and not re.search(r'background(-color)?:(none|transparent)', cuerpo):
            out.append(linea[:90])
    return out


def test_los_hover_con_fondo_del_catalogo_solo_valen_con_puntero_fino():
    assert hover_con_fondo_fuera_de_media(CSS) == []


def test_las_pestanas_de_vista_siguen_el_hash_antes_de_que_llegue_el_indice():
    assert 'previewView' in JS
    assert JS.count("window.removeEventListener('hashchange', previewView)") == 1
