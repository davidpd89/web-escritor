"""El recorrido móvil no da bugs por una página que tarda en pintar (avisos lote 20270101-0754).

El 01/01/2027 a las 07:21 salieron «recorrido-roto» (page.goto agotó 30 s dos veces esperando a «load», que incluye
las portadas) y cuatro «casilla-desaparece» (el panel se repinta tras cada toque y pasaba de 5 s); el mismo recorrido
a otra hora dio 0 hallazgos.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RECORRIDO = (RAIZ / 'qa/recorrido-bugs-movil.mjs').read_text(encoding='utf-8')


def test_abrir_no_espera_a_load():
    inicio = RECORRIDO.index('const abrir = async')
    abrir = RECORRIDO[inicio:RECORRIDO.index('\n};', inicio)]
    esperas = re.findall(r"waitUntil: '(\w+)'", abrir)
    assert esperas and set(esperas) == {'domcontentloaded'}, esperas


def test_cada_casilla_desaparece_se_mira_otra_vez_tras_esperar():
    inicio = RECORRIDO.index('const otraVez')
    bucle = RECORRIDO[inicio:RECORRIDO.index("paso(`casilla ${F}=${g.v} -> ${marcada}`)", inicio)]
    assert 'await esperar(30000)' in bucle[:bucle.index('\n')]
    hallazgos = [m.start() for m in re.finditer(r'bug\(`casilla-desaparece-', bucle)]
    assert len(hallazgos) == 3, hallazgos
    for pos in hallazgos:
        linea_previa = bucle[:pos].rstrip().rsplit('\n', 2)[-2:]
        assert any('otraVez(' in l for l in linea_previa + [bucle[bucle.rfind('\n', 0, pos):pos]]), linea_previa
