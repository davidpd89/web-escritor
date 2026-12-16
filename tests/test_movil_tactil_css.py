"""Contratos de CSS de la ronda móvil/táctil (samuel82). El comportamiento real lo miden
qa/modal-bloquea-scroll-movil.mjs y qa/objeto-heredado-boton-quitar-movil.mjs (navegador); aquí, lo que se ve sin él."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def css(nombre: str) -> str:
    return (ROOT / 'assets' / nombre).read_text(encoding='utf-8')


def test_un_dialog_modal_bloquea_el_scroll_de_la_pagina_de_detras():
    """Clase: cualquier showModal() (menú Explorar, hojas de Filtros/Orden, popups) debe congelar el fondo."""
    base = css('v1-base.css')
    assert re.search(r'html\.v1:has\(dialog:modal\)\s*\{[^}]*overflow:\s*hidden', base), 'falta el bloqueo de scroll del fondo con un modal abierto'
    assert re.search(r'dialog:modal\s*\{[^}]*overscroll-behavior:\s*contain', base), 'el modal debe contener el desplazamiento (overscroll-behavior)'


def test_record_remove_no_pierde_su_min_width_contra_la_regla_de_los_hijos_de_record_row():
    """`html.v1 :is(..., .record-row) > *{min-width:0}` empata en especificidad con `html.v1 .record-remove` y gana por
    orden: el botón quedaba en 25 px. La regla propia debe nombrar al padre para ganar."""
    heredado = css('objeto-heredado.css')
    assert re.search(r'html\.v1 \.record-row>\.record-remove\{[^}]*min-width:2\.75rem', heredado)
    assert not re.search(r'(^|\n)html\.v1 \.record-remove\{[^}]*min-width', heredado)
