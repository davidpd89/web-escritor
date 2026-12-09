"""Modo del humo de navegador del catálogo en la puerta obligatoria: none, data o full.

El QA completo del catálogo (recommendations-browser-qa.yml) corre en main tras fusionar (ADR 0003): una PR que
cambiaba solo CSS del catálogo llegó a main con un desbordamiento móvil y lo puso en rojo (09/12, carrusel de
géneros rápidos). Este filtro va dentro de la puerta y no en `paths:` del disparador: un check obligatorio filtrado
en el disparador se queda pendiente para siempre en las PR que no lo cumplen. Tampoco usa la API de ficheros de la
PR (dorny/paths-filter), que corta en 3.000 ficheros: compara el commit de fusión con su primer padre.

- full: código, estilos, plantillas, builder, QA del catálogo o dependencias -> los cuatro scripts de humo.
- data: solo el JSON del catálogo -> el navegador principal.
- none: nada del catálogo -> el job se salta y el agregador exige `skipped`.

Sin diff (workflow_dispatch, git falla) -> full: ante la duda se prueba. Consulta GPT ronda 2, 09/12.
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
import sys

FULL = (
    'assets/reading-catalogue*',
    'assets/css/*',
    'assets/js/*',
    'scripts/build-reading-catalogue.py',
    'scripts/templates/reading-catalogue*',
    'scripts/qa_static_server.py',
    'tests/test-reading-catalogue.py',
    'qa/reading-catalogue-*',
    'qa/catalogue-pagination-shareable-url.mjs',
    'package.json',
    'package-lock.json',
    '.github/workflows/required-merge-gate.yml',
    'scripts/toca_catalogo.py',
)
# El JSON publicado del catálogo es datos aunque viva en assets/: tiene prioridad sobre el patrón de assets.
DATA = (
    'data/reading-catalogue.json',
    'data/reading-catalogue/*',
    'assets/reading-catalogue.json',
)


def _es(ruta, patrones) -> bool:
    return any(fnmatch.fnmatch(ruta, p) for p in patrones)


def modo(rutas) -> str:
    rutas = list(rutas)
    if any(_es(r, FULL) for r in rutas if not _es(r, DATA)):
        return 'full'
    if any(_es(r, DATA) for r in rutas):
        return 'data'
    return 'none'


def cambiadas() -> list[str] | None:
    try:
        salida = subprocess.run(['git', 'diff', '--name-only', '--no-renames', '-z', 'HEAD^1', 'HEAD'],
                                capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, OSError):
        return None
    return [r for r in salida.split('\0') if r]


def main() -> int:
    rutas = cambiadas() if os.environ.get('EVENT_NAME') == 'pull_request' else None
    resultado = 'full' if rutas is None else modo(rutas)
    motivo = 'sin diff de PR' if rutas is None else f'{len(rutas)} ficheros cambiados'
    print(f'catalogue_mode={resultado} | {motivo}')
    destino = os.environ.get('GITHUB_OUTPUT')
    if destino:
        with open(destino, 'a', encoding='utf-8') as f:
            f.write(f'catalogue_mode={resultado}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
