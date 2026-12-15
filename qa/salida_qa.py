"""Ruta de salida de los informes de QA (16/12/2026).

Los recorridos aceptan `--json NOMBRE` o `--salida DIR` y escribían donde dijera el argumento: SonarCloud lo
marca como path traversal (#2326, #2327). Todos los informes van a qa-artifacts/ (ignorado por git); del
argumento solo cuenta el último componente.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR = RAIZ / 'qa-artifacts'


def _nombre(nombre: str) -> str:
    base = Path(nombre).name
    if not base or base in ('.', '..'):
        raise ValueError(f'nombre de informe no válido: {nombre!r}')
    return base


def ruta(nombre: str) -> Path:
    """Fichero de informe dentro de qa-artifacts/."""
    DIR.mkdir(parents=True, exist_ok=True)
    return DIR / _nombre(nombre)


def directorio(nombre: str) -> Path:
    """Carpeta de informe (capturas + resultados) dentro de qa-artifacts/, ya creada."""
    d = DIR / _nombre(nombre)
    d.mkdir(parents=True, exist_ok=True)
    return d
