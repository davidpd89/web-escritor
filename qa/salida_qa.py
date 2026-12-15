"""Ruta de salida de los informes de QA (16/12/2026).

Los recorridos aceptan `--json NOMBRE` y escribían donde dijera el argumento: SonarCloud lo marca como path
traversal (#2326, #2327). Todos los informes van a qa-artifacts/ (ignorado por git); del argumento solo cuenta
el nombre del fichero.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR = RAIZ / 'qa-artifacts'


def ruta(nombre: str) -> Path:
    base = Path(nombre).name
    if not base or base in ('.', '..'):
        raise ValueError(f'nombre de informe no válido: {nombre!r}')
    DIR.mkdir(parents=True, exist_ok=True)
    return DIR / base
