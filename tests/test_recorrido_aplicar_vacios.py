"""Fila 024 (23/12): el recorrido de bugs móvil cuenta recargas al pulsar Aplicar y comprueba que los valores de
filtro sin libros no se pueden pulsar; y el motor calcula los límites de precio y fecha solo con la vista activa.

En la web publicada, «Publicado desde» dejaba elegir hasta 2027-10-26 en la vista de publicados (0 libros): sin
filtro de fecha la condición era `dateV === v || baseMatch(...)` y entraban también los próximos.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RECORRIDO = (RAIZ / 'qa/recorrido-bugs-movil.mjs').read_text(encoding='utf-8')
MOTOR = (RAIZ / 'assets/reading-catalogue.js').read_text(encoding='utf-8')


def _cuerpo(nombre: str) -> str:
    inicio = RECORRIDO.index(f'async function {nombre}(')
    fin = RECORRIDO.index('\nasync function ', inicio + 1)
    return RECORRIDO[inicio:fin]


def test_el_recorrido_llama_a_las_dos_comprobaciones_en_cada_dispositivo():
    recorrer = RECORRIDO[RECORRIDO.index('async function recorrer('):RECORRIDO.index('\nasync function ', RECORRIDO.index('async function recorrer(') + 1)]
    for nombre in ('aplicarSinRecarga', 'valoresSinLibros'):
        assert recorrer.count(f'await {nombre}(page, bug, paso, esperar, estado, nombreDisp)') == 2  # normal y QA_SOLO=filtros


def test_aplicar_falla_si_hay_un_load_o_se_pierde_la_marca():
    cuerpo = _cuerpo('aplicarSinRecarga')
    assert "page.on('load'" in cuerpo and "page.off('load'" in cuerpo
    assert 'window.__sinRecarga' in cuerpo
    assert "button[type=submit]" in cuerpo and '[data-catalogue-apply]' in cuerpo
    assert re.search(r"if \(cargas \|\| marca !== 'marca'\) bug\(`aplicar-recarga-", cuerpo)


def test_valores_sin_libros_cubre_casillas_solo_mostrar_paginas_precio_y_fechas():
    cuerpo = _cuerpo('valoresSinLibros')
    assert "dataset.count === '0'" in cuerpo
    assert 'input[data-show-only]' in cuerpo
    for k in ('paginas', 'precio_min', 'precio_max', 'desde', 'hasta'):
        assert k in cuerpo
    assert 'valor-vacio-pulsable-' in cuerpo and 'if (base && !s.total) bug(' in cuerpo


def test_los_limites_de_precio_y_fecha_salen_de_la_vista_activa():
    assert 'dateV === v ||' not in MOTOR and 'priceV === v ||' not in MOTOR
    # Que los límites salgan solo de la vista activa lo comprueba tests/test-motor-filtros.mjs ejecutando el motor
    # (lowDate, highDate, lowPrice y highPrice contra la cuenta libro a libro, con cada estado y con o sin filtro).
