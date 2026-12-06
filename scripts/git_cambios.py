"""Rutas cambiadas entre dos commits, tal como están en el árbol (CI-006 de la auditoría de Actions, 06/12).

`git diff --name-only` a secas tiene dos trampas para quien decide qué CI correr:
- con core.quotepath (el valor por defecto) una ruta con tilde o ñ sale entre comillas y en octal
  (`"recomendaciones/espa\\303\\261a/…"`), y ninguna regex de rutas casa con ella;
- con la detección de renombrados solo aparece la ruta nueva: el plan no ve que la antigua desaparece.
Aquí: `-z` (rutas literales, sin citar) y `--no-renames` (un renombrado son dos rutas: la que se va y la nueva).
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def nombres(*rango: str, cwd: str | Path | None = None) -> list[str]:
    """`git diff --name-only` de `rango` (p. ej. base, head o 'base...head'); lanza CalledProcessError si falla."""
    salida = subprocess.run(['git', 'diff', '--name-only', '--no-renames', '-z', *rango], cwd=cwd,
                            capture_output=True, check=True).stdout  # skipcq: BAN-B607 - git del PATH del runner
    return [p for p in salida.decode('utf-8', 'surrogateescape').split('\0') if p]
