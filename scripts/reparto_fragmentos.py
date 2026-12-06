#!/usr/bin/env python3
"""Número de fragmentos de las QA de navegador que recorren todas las páginas publicadas.

section-context-parity visita cada página y tenía 4 fragmentos fijos. El catálogo crece cada noche: el 02/12/2026
iba a 4.662 páginas por fragmento y uno pasó del corte de 15 min (cancelado, PR bloqueada sin fallo real). Subir el
corte solo aplaza el mismo fallo. Aquí el número de fragmentos sale de las páginas que hay en el commit, así que cada
fragmento sigue cerca de OBJETIVO_S por mucho que crezca el catálogo.

sitewide-reflow no lo usa: recorre un presupuesto fijo de fichas por run (#1715) y su plan por job (scripts/ci_plan.py)
decide los shards; su duración ya no depende del tamaño del catálogo.

    python scripts/reparto_fragmentos.py parity   -> líneas matriz=... y total=... para $GITHUB_OUTPUT

Solo lista el árbol de git (`git ls-tree`), así que el job plan funciona con un checkout sin blobs. Los segundos por
página están medidos en Actions; si una QA se vuelve más lenta, se corrige aquí su S_POR_PAGINA.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (CI-027: rutas de git leídas con -z)

RAIZ = Path(__file__).resolve().parent.parent
FUERA = ('lab/', 'node_modules/', 'assets/no usadas/')

QA = {
    # 02/12: 4.662 páginas en ~510 s de recorrido (≈0,11 s) más ~120 s de arranque. Corte del job: 20 min.
    'parity': {'s_por_pagina': 0.11, 'arranque_s': 120, 'objetivo_s': 360},
}


def paginas(raiz: Path = RAIZ) -> list[str]:
    return [p for p in git_estado.nombres(raiz, 'ls-tree', '-r', '--name-only', 'HEAD')
            if p.endswith('.html') and not p.startswith(FUERA)]


def numero_fragmentos(n_paginas: int, s_por_pagina: float, arranque_s: float, objetivo_s: float, **_) -> int:
    """Cada fragmento paga el arranque y recorre su parte; el objetivo es por fragmento, arranque incluido."""
    util = max(1.0, objetivo_s - arranque_s)
    return max(1, math.ceil(n_paginas * s_por_pagina / util))


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in QA:
        print(__doc__, file=sys.stderr)
        return 2
    cfg = dict(QA[argv[0]])
    n = len(paginas())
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
