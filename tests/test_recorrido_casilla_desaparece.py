"""Una casilla que se va del panel no aborta el recorrido móvil (avisos 23/12 y 26/12, lote 1055).

El 23/12 `isChecked` sin plazo y el 26/12 `evaluate` (scrollIntoView) sin plazo agotaron 30 s con la casilla tipo=gay
fuera del panel: «recorrido-roto» en el Pixel 7 y el resto del recorrido sin hacer, mientras en el iPhone la misma
casilla salía como hallazgo propio. Cada espera sobre la casilla lleva plazo corto y, si falla, es «casilla-desaparece».
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RECORRIDO = (RAIZ / 'qa/recorrido-bugs-movil.mjs').read_text(encoding='utf-8')


def _bucle_casillas() -> str:
    inicio = RECORRIDO.index('for (const g of grupos) {')
    return RECORRIDO[inicio:RECORRIDO.index("paso(`casilla ${F}=${g.v} -> ${marcada}`)", inicio)]


def test_ninguna_espera_sobre_la_casilla_va_sin_plazo():
    bucle = _bucle_casillas()
    for m in re.finditer(r'caja2\.(evaluate|isChecked|waitFor)\(', bucle):
        llamada = bucle[m.start():bucle.index('\n', m.start())]
        assert 'timeout' in llamada, llamada


def test_la_casilla_que_no_se_puede_mostrar_es_hallazgo_y_sigue():
    bucle = _bucle_casillas()
    evaluar = bucle.index('caja2.evaluate(')
    resto = bucle[evaluar:bucle.index('caja2.locator(\'xpath=ancestor::label\')', evaluar)]
    assert 'casilla-desaparece-' in resto and 'continue;' in resto
