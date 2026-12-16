"""Catálogo en móvil (jefe09, 16/12/2026): :hover residual, hoja «Género» con teclado y pestaña «Próximos».

Clase: «estados que solo existen con ratón y teclado de escritorio». El comportamiento real (Pixel 7 emulado contra la web
publicada) lo cubre qa/catalogo-movil-chip-hoja-pestana.mjs; aquí el contrato sobre el código fuente para la CI sin navegador.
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


def test_la_hoja_de_generos_se_ajusta_al_teclado_virtual():
    assert 'visualViewport' in JS and '--sheet-lift' in JS
    assert '--sheet-lift' in CSS and 'dvh' in CSS


def test_las_pestanas_de_vista_siguen_el_hash_antes_de_que_llegue_el_indice():
    assert 'previewView' in JS
    assert JS.count("window.removeEventListener('hashchange', previewView)") == 1
