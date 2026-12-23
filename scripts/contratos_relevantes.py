#!/usr/bin/env python3
"""Contratos Python que corre la puerta de una PR: solo los que el diff puede romper (ADR 0013, 23/12/2026).

Por qué: la suite entera (~1.100 contratos, 3 trozos de ~12 min) corría en cada push de cada PR y otra vez en main
tras fusionar (main-contratos.yml, ADR 0010). En la PR era un duplicado que retenía cada cambio 1-3 h en la cola de
runners. Decisión de David (23/12): checks al mínimo en las PR y probar lo ya fusionado; la suite completa sigue en
main-contratos.yml tras cada fusión.

La selección es la de la puerta previa local (scripts/puerta_previa.py, elegir): contratos tocados, los que nombran
o importan lo tocado, los que recorren su carpeta y los de workflows si cambia .github/. Más un núcleo fijo y rápido.

Suite completa (salida «TODOS») si:
  - se toca un fichero transversal (TRANSVERSALES: el runner, requirements, conftest, tests/sin_red...);
  - la selección supera UMBRAL_COMPLETA del total (repartir no ahorra nada);
  - el título de la PR lleva [contratos-completos] (variable PR_TITULO);
  - no se puede calcular el diff (fallo seguro: mejor de más que de menos).

  python scripts/contratos_relevantes.py --desde HEAD^1 --salida lista.txt   # en la puerta (merge commit)
  python scripts/contratos_relevantes.py --desde origin/main --motivos         # en local, con el porqué
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import git_estado  # noqa: E402  lector único de rutas de git (CI-027)
import puerta_previa  # noqa: E402  una sola regla de selección para la puerta local y la de Actions

TODOS = 'TODOS'
ETIQUETA_COMPLETA = '[contratos-completos]'
UMBRAL_COMPLETA = 0.6
# Ficheros que cambian cómo corren TODOS los contratos (o que todos importan): tocarlos pide la suite entera.
TRANSVERSALES = re.compile(r'^(?:'
                           r'scripts/run-python-contracts\.sh|scripts/run-unittest-contract\.py'
                           r'|scripts/confirmar_fallos\.py|scripts/contratos_relevantes\.py|scripts/puerta_previa\.py'
                           r'|scripts/git_estado\.py|scripts/html_eventos\.py|scripts/build-reading-catalogue\.py'
                           r'|scripts/requirements\.(?:txt|in)|requirements[^/]*\.txt|pyproject\.toml|pytest\.ini'
                           r'|setup\.cfg|(?:tests/)?conftest\.py|tests/sin_red/.*|tests/flaky-permitidos\.json'
                           r'|\.github/workflows/required-merge-gate\.yml|\.github/actions/materializar/.*'
                           r')$')
# Núcleo fijo y rápido que corre siempre: arquitectura de CI, lockfile, marcadores, vigilantes de antes del push.
NUCLEO = ('tests/test_ci_arquitectura.py', 'tests/test_puerta_sin_duplicados.py', 'tests/test_requirements_lock.py',
          'tests/test_sin_marcadores_conflicto.py', 'tests/test-required-merge-gate-coverage.py',
          *puerta_previa.ANTES_DE_PUSH)


def cambiados(desde: str, raiz: Path = RAIZ) -> tuple[list[str], list[str]]:
    """(rutas cambiadas, rutas añadidas) entre `desde` y HEAD, con -z (rutas con espacios o acentos intactas)."""
    rutas = git_estado.nombres(raiz, 'diff', '--name-only', desde, 'HEAD')
    nuevas = git_estado.nombres(raiz, 'diff', '--name-only', '--diff-filter=A', desde, 'HEAD')
    return sorted(r for r in rutas if r), sorted(r for r in nuevas if r)


def total_contratos(raiz: Path = RAIZ) -> list[str]:
    return sorted(f'tests/{f.name}' for f in (raiz / 'tests').glob('test[-_]*.py'))


def seleccion(rutas: list[str], nuevas: list[str], titulo: str = '', raiz: Path = RAIZ) -> tuple[list[str] | str, str]:
    """(lista de contratos o TODOS, motivo legible)."""
    if ETIQUETA_COMPLETA in titulo:
        return TODOS, f'el título lleva {ETIQUETA_COMPLETA}'
    trans = [r for r in rutas if TRANSVERSALES.match(r)]
    if trans:
        return TODOS, f'toca un fichero transversal: {", ".join(trans[:5])}'
    existentes = set(total_contratos(raiz))
    elegidos = puerta_previa.elegir(rutas, raiz, tuple(nuevas))
    lista = sorted({c for c in elegidos if c in existentes} | {c for c in NUCLEO if c in existentes})
    if existentes and len(lista) > UMBRAL_COMPLETA * len(existentes):
        return TODOS, f'{len(lista)} de {len(existentes)} contratos (> {UMBRAL_COMPLETA:.0%}): suite completa'
    return lista, f'{len(lista)} de {len(existentes)} contratos ({len(rutas)} ficheros cambiados)'


def ruta_salida(texto: str) -> Path:
    """La lista solo se escribe dentro del repo o de la carpeta temporal (la del runner en Actions)."""
    ruta = Path(texto).resolve()
    permitidas = [RAIZ.resolve(), Path(tempfile.gettempdir()).resolve()]
    if os.environ.get('RUNNER_TEMP'):
        permitidas.append(Path(os.environ['RUNNER_TEMP']).resolve())
    if not any(ruta.is_relative_to(base) for base in permitidas):
        raise SystemExit(f'--salida fuera del repo y de la carpeta temporal: {ruta}')
    return ruta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--desde', default='HEAD^1', help='revisión base del diff (en la puerta, el primer padre del merge)')
    ap.add_argument('--salida', help='fichero donde escribir la lista (una ruta por línea, o TODOS)')
    ap.add_argument('--motivos', action='store_true', help='mostrar por qué entra cada contrato')
    a = ap.parse_args(argv)
    titulo = os.environ.get('PR_TITULO', '')
    try:
        rutas, nuevas = cambiados(a.desde)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        lista, motivo = TODOS, f'no se pudo calcular el diff ({e.__class__.__name__}): suite completa'
    else:
        lista, motivo = seleccion(rutas, nuevas, titulo)
    texto = TODOS + '\n' if lista == TODOS else ''.join(f'{c}\n' for c in lista)
    if a.salida:
        ruta_salida(a.salida).write_text(texto, encoding='utf-8')
    print(f'Contratos relevantes: {motivo}')
    if a.motivos and lista != TODOS:
        elegidos = puerta_previa.elegir(rutas, RAIZ, tuple(nuevas))
        for c in lista:
            print(f'  {c}: {elegidos.get(c, "núcleo fijo")}')
    elif not a.salida:
        sys.stdout.write(texto)
    return 0


if __name__ == '__main__':
    sys.exit(main())
