"""Contratos de Sitewide Reflow QA (rojo en main 21-24/12; runs 51305839496 y 51507069879).

Toque (WCAG 2.5.8, 24 px): tres familias de enlaces de 17-23 px de alto, unos pegados a otros
(undersized_and_too_close). El arreglo es `padding-block` en el enlace inline: amplía la caja que mide
qa/target-size-audit.mjs (getBoundingClientRect) y la zona de toque sin mover el texto ni la maquetación,
como ya hacía `.catalogue-author a`. Que nadie lo cambie por `display:inline-block`+`min-height` sin querer
cambiar el aspecto.

Reflow: la línea de autores de las tarjetas recorta con overflow:hidden + ellipsis (diseño aprobado, #2779);
el QA debe medir solo la parte visible de lo que recorta un antepasado, o da cientos de falsos positivos.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def leer(rel: str) -> str:
    return (ROOT / rel).read_text(encoding='utf-8')


REGLAS_TOQUE = [
    # (css, selector exacto, min padding-block en px, enlace de 17-23 px que la necesita)
    ('assets/reading-catalogue.css', 'html.v1 .catalogue-details li>a:not(.catalogue-buy-link)', 3, 22),
    ('assets/reading-catalogue.css', 'html.v1 .catalogue-editions__name a', 3, 19),
    ('assets/v1-components.css', 'html.v1 .book-breadcrumb a', 4, 17),
]


@pytest.mark.parametrize('css,selector,minimo,alto', REGLAS_TOQUE)
def test_enlaces_en_lista_alcanzan_24px_con_padding_sin_mover_la_maquetacion(css, selector, minimo, alto):
    m = re.search(re.escape(selector) + r'\{([^}]*)\}', leer(css))
    assert m, f'falta la regla de toque {selector} en {css}'
    pad = re.search(r'padding-block:\s*(\d+)px', m.group(1))
    assert pad and int(pad.group(1)) >= minimo, f'{selector}: padding-block >= {minimo}px'
    assert alto + 2 * int(pad.group(1)) >= 24, f'{selector}: {alto}px + padding no llega a 24 px'
    assert 'display' not in m.group(1), f'{selector}: cambiar display altera la maquetación (no aprobado)'


def test_miga_corta_alcanza_24px_de_ancho_sin_mover_la_maquetacion():
    """Run 51520905332: «DK» de /recomendaciones/editoriales/dk/pagina/2/ medía 15x25 px. El relleno va solo al final,
    compensado con el mismo margen negativo, y cabe en el hueco del separador: a los dos lados, «Inicio» se salía 5 px
    por la izquierda donde la miga empieza en el borde (/las-manecillas-del-recuerdo/ a 390 y 768 px, 24/12)."""
    m = re.search(re.escape('html.v1 .book-breadcrumb a') + r'\{([^}]*)\}', leer('assets/v1-components.css'))
    assert m
    pad = re.search(r'padding-inline-end:\s*(\d+)px', m.group(1))
    assert pad and 15 + int(pad.group(1)) >= 24, 'la miga de 15 px no llega a 24 px de ancho'
    assert f'margin-inline-end:-{pad.group(1)}px' in m.group(1), 'sin margen negativo igual, la miga se desplaza'
    assert not re.search(r'margin-inline(?:-start)?:\s*-', m.group(1)), 'un margen negativo al principio se sale de la pantalla'


def test_aviso_de_formato_puede_encoger_con_texto_al_200():
    """F.2 en /recomendaciones/kindle/ y /audiolibros/ a 320 px (200 % + text-spacing): el aviso, ítem flex con
    min-width:auto, medía 305-313 px en un padre de 256 px por el mínimo de contenido del botón de prueba."""
    m = re.search(r'html\.v1 \.catalogue-format-intro\{([^}]*)\}', leer('assets/reading-catalogue.css'))
    assert m and 'min-width:0' in m.group(1) and 'overflow-wrap:anywhere' in m.group(1)


def test_el_generador_sigue_pintando_estos_enlaces_como_inline():
    """Si el HTML cambia de forma, las reglas de arriba dejan de cubrirlo: revisarlas."""
    build = leer('scripts/build-reading-catalogue.py')
    assert '<details class="catalogue-details"><summary>Fuentes</summary><ul>' in build
    assert re.search(r'Opiniones y referencias externas[^\n]*<ul>[^\n]*<li><a ', build)
    assert 'catalogue-editions__name' in build


def test_titulo_del_portal_puede_encoger_para_no_echar_la_flecha_fuera():
    """F.2 en / a 320 y 768 px (200 % + text-spacing): la flecha flex:none salía 17-60 px de la tarjeta."""
    m = re.search(r'html\.v1 \.portal-tile__title\{([^}]*)\}', leer('assets/v1-portal.css'))
    assert m and 'min-width:0' in m.group(1) and 'overflow-wrap:anywhere' in m.group(1)


def test_el_gate_f2_cuenta_aparte_solo_los_avances_de_tarjeta_y_la_etiqueta_oculta_de_telegram():
    gate = leer('qa/text-resilience-report-gate.mjs')
    assert "'telegram-fab-hidden-label'" in gate
    assert "'catalogue-card-designed-truncation'" in gate
    assert "selector.includes('li.catalogue-card')" in gate, 'la excepción debe quedarse dentro de las tarjetas'


def test_reflow_qa_descuenta_lo_que_recorta_un_antepasado_overflow_hidden():
    qa = leer('qa/sitewide-reflow-browser.mjs')
    assert 'function clippedHorizontalBounds' in qa
    assert re.search(r"overflowX === 'hidden' \|\| style\.overflowX === 'clip'", qa)
    assert re.search(r'const rightOverflow = visible\.right / zoom - vw;', qa), 'el desbordamiento debe medirse sobre la parte visible'
