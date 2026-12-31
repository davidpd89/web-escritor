"""Pestañas al primer toque en el recorrido móvil (26/12): «tarda» mide lo que ve el lector, no la máquina.

El 24 y 25/12 el recorrido avisó de 4,4-11,2 s en «todos», «próximos» y «novedades». Medido con red y CPU de móvil
fijas (qa/medir-pestanas-movil.mjs) y sin limitar con el PC tranquilo (0,3-1,1 s), la mayor parte era de la medida:
esperaba también a los recuentos del panel Filtrar (cerrado en el móvil), sumaba 600 ms de pausa y el sondeo de
Playwright, con el PC cargado. Ahora el tiempo lo apunta la página en el frame en que la vista se ve pintada y la carga
del PC va con el resultado.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RECORRIDO = (RAIZ / 'qa/recorrido-bugs-movil.mjs').read_text(encoding='utf-8')


def _primer_toque() -> str:
    inicio = RECORRIDO.index('async function primerToque(')
    return RECORRIDO[inicio:RECORRIDO.index('\nasync function ', inicio + 1)]


def test_el_tiempo_lo_apunta_la_pagina_al_verse_pintada_sin_pausas_ni_panel():
    cuerpo = _primer_toque()
    # El frame en que se ve: vista aplicada, sin aviso de carga ni tarjetas a medias.
    assert 'requestAnimationFrame(mira)' in cuerpo
    for condicion in ("catalogue-is-loading", 'cataloguePainting', 'Preparando'):
        assert condicion in cuerpo, condicion
    assert re.search(r'tardo: lista == null \? 20000 : Math\.round\(lista - t0\)', cuerpo)
    # Ni la pausa de 600 ms ni la espera del panel (LISTO) van antes de calcular «tardo».
    antes_de_tardo = cuerpo[:cuerpo.index('const { t0, lista }')]
    assert 'waitForTimeout(600)' not in RECORRIDO
    assert 'LISTO' not in antes_de_tardo


def test_con_el_pc_cargado_se_repite_y_no_cuenta_como_bug():
    assert 'os.cpus()' in RECORRIDO and 'const carga = cargaDesde(marca);' in _primer_toque()
    bucle = RECORRIDO[RECORRIDO.index('const pestanas = async () => {'):RECORRIDO.index('\n  };', RECORRIDO.index('const pestanas = async () => {'))]
    assert re.search(r'm\.tardo > PESTANA_LENTA_MS && m\.carga > CARGA_NO_FIABLE\) \{ await m\.ctx2\.close\(\); m = await primerToque', bucle)
    aviso = bucle.index('AVISO no fiable pestana-lenta-')
    assert aviso < bucle.index("bug(`pestana-lenta-${v}`"), 'con el PC cargado se anota y no se llama a bug()'


def test_una_recarga_a_mitad_no_rompe_el_recorrido():
    """29/12 y antes: «Cannot destructure property 't0'» cortaba el iPhone entero al recargarse la página."""
    cuerpo = _primer_toque()
    assert 'window.__pestana || null' in cuerpo and 'recargada: !medida' in cuerpo
    aviso = RECORRIDO.index('AVISO sin medida pestana-')
    assert aviso < RECORRIDO.index('bug(`pestana-primer-toque-${v}`'), 'la vista se comprueba también sin medida'
