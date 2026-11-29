#!/usr/bin/env python3
"""Reparte tests/test_reading*.py en trozos equilibrados por tiempo para reading-intake-qa.yml.

La suite entera crece con el catálogo (853 pruebas, 44 min el 29/11) y chocaba con el corte de 45 min del job, que
cancelaba la CI de cada PR de datos. En vez de subir el corte, el número de trozos sale del tiempo estimado: cada trozo
apunta a OBJETIVO_S segundos, así que si la suite crece, salen más trozos y cada uno sigue lejos del corte.

    python scripts/reparto_tests_intake.py matriz        -> {"trozo": [0, 1, ...]} para strategy.matrix
    python scripts/reparto_tests_intake.py trozo I N     -> módulos del trozo I de N, separados por espacios

Los tiempos viven en tests/tiempos-reading-intake-qa.json (segundos por módulo, medidos en Actions). Un módulo que no
figura pesa la mediana, para que un fichero nuevo no se quede fuera ni caiga siempre en el mismo trozo.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TIEMPOS = RAIZ / 'tests' / 'tiempos-reading-intake-qa.json'
# 10 min por trozo deja más de 4x de margen hasta el corte de 45 min del job.
OBJETIVO_S = int(os.environ.get('REPARTO_OBJETIVO_S') or 600)


def modulos() -> list[str]:
    return sorted(p.stem for p in (RAIZ / 'tests').glob('test_reading*.py'))


def pesos(mods: list[str]) -> dict[str, float]:
    medidos = json.loads(TIEMPOS.read_text(encoding='utf-8')) if TIEMPOS.exists() else {}
    conocidos = [float(v) for k, v in medidos.items() if k in mods and float(v) > 0]
    por_defecto = statistics.median(conocidos) if conocidos else 1.0
    return {m: float(medidos[m]) if m in medidos else por_defecto for m in mods}


def numero_trozos(p: dict[str, float]) -> int:
    return max(1, math.ceil(sum(p.values()) / OBJETIVO_S))


def repartir(p: dict[str, float], n: int) -> list[list[str]]:
    """El más pesado primero al trozo más ligero (LPT); determinista ante empates."""
    trozos: list[list[str]] = [[] for _ in range(n)]
    carga = [0.0] * n
    for m in sorted(p, key=lambda k: (-p[k], k)):
        i = min(range(n), key=lambda j: (carga[j], j))
        trozos[i].append(m)
        carga[i] += p[m]
    return [sorted(t) for t in trozos]


def main(argv: list[str]) -> int:
    mods = modulos()
    p = pesos(mods)
    if argv[:1] == ['matriz']:
        print(json.dumps({'trozo': list(range(numero_trozos(p)))}))
        return 0
    if len(argv) == 3 and argv[0] == 'trozo':
        i, n = int(argv[1]), int(argv[2])
        if not 0 <= i < n:
            print(f'trozo {i} fuera de 0..{n - 1}', file=sys.stderr)
            return 2
        print(' '.join(repartir(p, n)[i]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
