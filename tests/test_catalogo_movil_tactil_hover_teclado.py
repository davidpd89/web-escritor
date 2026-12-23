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


def test_la_lista_atenuada_mientras_carga_el_indice_sigue_recibiendo_toques():
    """El índice completo empieza a cargarse en el pointerdown de un control, también de los de la tarjeta («Compartir»).

    Con pointer-events:none en la rejilla durante esa carga, el click del mismo toque caía en el contenedor y el primer
    «Compartir» en móvil no hacía nada (recorrido móvil, 23/12). Atenuar sí; bloquear los toques, no.
    """
    reglas = [r for r in CSS.split('}') if '.catalogue-is-loading' in r.split('{')[0]]
    assert reglas, 'no se encontró la regla de carga del catálogo'
    assert [r.strip()[:90] for r in reglas if re.search(r'pointer-events\s*:\s*none', r)] == []


def test_el_paginador_estatico_sube_al_listado_al_cambiar_de_pagina():
    """Tocar «Siguiente» al pie dejaba la vista abajo, lejos de la página nueva (recorrido móvil, 23/12)."""
    inicio = JS.index('const goPage = n =>')
    cuerpo = JS[inicio:JS.index('};', inicio)]
    assert 'scrollIntoView' in cuerpo, 'goPage del paginador estático no sube al título del listado'
