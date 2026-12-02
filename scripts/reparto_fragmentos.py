#!/usr/bin/env python3
"""Número de fragmentos de las QA de navegador que recorren todas las páginas publicadas.

Las dos QA que visitan cada página (section-context-parity y sitewide-reflow) tenían el número de fragmentos fijo
(4 y 8). El catálogo crece cada noche: el 02/12/2026 parity iba a 4.662 páginas por fragmento y uno pasó del corte de
15 min (cancelado, PR bloqueada sin fallo real); reflow iba a ~65 min con corte de 75. Subir el corte solo aplaza el
mismo fallo. Aquí el número de fragmentos sale de las páginas que hay en el commit, así que cada fragmento sigue cerca
de OBJETIVO_S por mucho que crezca el catálogo.

    python scripts/reparto_fragmentos.py parity   -> líneas matriz=... y total=... para $GITHUB_OUTPUT
    python scripts/reparto_fragmentos.py reflow

Solo lista el árbol de git (`git ls-tree`), así que el job plan funciona con un checkout sin blobs. Los segundos por
página están medidos en Actions; si una QA se vuelve más lenta, se corrige aquí su S_POR_PAGINA.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# Mismo criterio que qa/reflow-detail-rotation.mjs (DETAIL_ROUTE).
FICHA = re.compile(r'^recomendaciones/(libros|autores|editoriales)/[^/]+/index\.html$')
FUERA = ('lab/', 'node_modules/', 'assets/no usadas/')

QA = {
    # 02/12: 4.662 páginas en ~510 s de recorrido (≈0,11 s) más ~120 s de arranque. Corte del job: 20 min.
    'parity': {'s_por_pagina': 0.11, 'arranque_s': 120, 'objetivo_s': 360, 'rotacion': 1},
    # 02/12: 382 rutas en ~3.700 s (≈9,7 s, tres anchos y zoom por ruta). Fichas en rotación de 7 franjas
    # (REFLOW_DETAIL_ROTATION del workflow). Corte del job: 75 min. 40 min por fragmento: margen de casi 2x sin
    # ocupar de golpe los 20 jobs simultáneos que comparte la cuenta.
    'reflow': {'s_por_pagina': 9.7, 'arranque_s': 120, 'objetivo_s': 2400, 'rotacion': 7},
}


def paginas(raiz: Path = RAIZ) -> list[str]:
    salida = subprocess.run(['git', 'ls-tree', '-r', '--name-only', 'HEAD'], cwd=raiz, check=True,
                            capture_output=True, text=True, encoding='utf-8').stdout
    return [p for p in salida.splitlines() if p.endswith('.html') and not p.startswith(FUERA)]


def a_recorrer(lista: list[str], rotacion: int) -> int:
    fichas = sum(1 for p in lista if FICHA.match(p))
    return len(lista) - fichas + math.ceil(fichas / max(1, rotacion))


def numero_fragmentos(n_paginas: int, s_por_pagina: float, arranque_s: float, objetivo_s: float, **_) -> int:
    """Cada fragmento paga el arranque y recorre su parte; el objetivo es por fragmento, arranque incluido."""
    util = max(1.0, objetivo_s - arranque_s)
    return max(1, math.ceil(n_paginas * s_por_pagina / util))


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in QA:
        print(__doc__, file=sys.stderr)
        return 2
    cfg = dict(QA[argv[0]])
    if argv[0] == 'reflow' and os.environ.get('REFLOW_DETAIL_ROTATION'):
        cfg['rotacion'] = int(os.environ['REFLOW_DETAIL_ROTATION'])  # env del workflow: una sola fuente
    n = a_recorrer(paginas(), cfg['rotacion'])
    total = numero_fragmentos(n, **cfg)
    lineas = [f'matriz={json.dumps({"shard": list(range(total))})}', f'total={total}']
    print('\n'.join(lineas))
    print(f'{argv[0]}: {n} páginas -> {total} fragmentos', file=sys.stderr)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f'{argv[0]}: {n} páginas a recorrer, {total} fragmentos\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
