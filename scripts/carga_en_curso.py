#!/usr/bin/env python3
"""¿Hay una carga de libros en curso? Consultarlo ANTES de fusionar cualquier PR.

Cada avance de main mientras la PR de datos está en CI repite su ciclo (~75 min) y la ingesta sale con código 75.
23/11: #1535 y #1537 se fusionaron durante la carga y fueron tres cargas seguidas sin entrar un libro. Fusionar
con una carga activa casi nunca compensa: se encola hasta que acabe. Desde el 24/11 lo hace cumplir el check de PR
«Espera a la carga» (.github/workflows/required-merge-gate.yml, scripts/congelar_main.py), que espera en la PR.

    python scripts/carga_en_curso.py     # código 0 = libre, 1 = carga en curso (dice por qué), 2 = no se pudo mirar
"""
import json
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import gh_listas  # noqa: E402
import congelar_main  # noqa: E402

WORKFLOW = 'reading-catalogue-sync.yml'
# 04/12: solo miraba la carga. La cola fusionó #1737 y #1766 durante la CI del radar (run 47272756287), el radar cayó
# en StaleMerge, nunca entró y la carga de esa noche falló entera por «radar public output is stale». Los flujos que
# escriben en main salen de un único sitio, el mismo que usa el check «Espera a la carga».
FLUJOS = congelar_main.FLUJOS
PREFIJO = 'automation/reading-catalogue-'
ENSAYO = 'Ensayo sin publicar'  # run-name de un dry_run: no escribe en main, no hay que esperarlo
TEXTOS = 'automation/reading-catalogue-textos-'  # la PR de textos propios es de otro flujo, no es una carga


def gh(*args):
    return subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=True, timeout=120).stdout


def motivos(ejecuciones, prs):
    """Por qué hay carga: ejecuciones sin terminar del workflow y PR de datos abiertas del bot."""
    razones = [f"{e.get('flujo', WORKFLOW)} {e['databaseId']} {e['status']} (desde {e['createdAt']})"
               for e in ejecuciones if e.get('status') != 'completed'
               and not (e.get('flujo', WORKFLOW) == WORKFLOW and e.get('displayTitle') == ENSAYO)]
    # 07/12: la carga 47834119154 falló a las 15:15 y su PR #1926 quedó abierta y roja; nadie la mueve ya, pero
    # contaba como carga y frenó las fusiones casi dos horas. La puerta («Espera a la carga») solo mira ejecuciones;
    # aquí una PR de datos cuenta mientras su ejecución (el número al final de la rama) no haya terminado.
    terminadas = {str(e['databaseId']) for e in ejecuciones if e.get('status') == 'completed'}
    razones += [f"PR #{p['number']} de datos abierta ({p['headRefName']})" for p in prs
                if p['headRefName'].startswith(PREFIJO) and not p['headRefName'].startswith(TEXTOS)
                and run_de_rama(p['headRefName']) not in terminadas]
    return razones


def run_de_rama(rama):
    """El número de la ejecución que abrió la PR de datos (…-2026-12-07-47834119154), o None si no lo lleva."""
    m = re.search(r'-(\d{8,})(?:-r\d+)?$', rama)
    return m.group(1) if m else None


def main():
    try:
        ejecuciones = [{**e, 'flujo': flujo} for flujo in FLUJOS
                       for e in gh_listas.ultimas(gh, 'run', 'list', '-w', flujo,
                                                  '--json', 'databaseId,status,createdAt,displayTitle', n=10)]
        prs = gh_listas.lista(gh, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName', tope=1000)
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada) as exc:
        print(f'No se pudo mirar la carga ({type(exc).__name__}): tratarla como en curso.', file=sys.stderr)
        return 2
    razones = motivos(ejecuciones, prs)
    for r in razones:
        print('Carga en curso: ' + r)
    if razones:
        print('No fusionar otras PR hasta que acabe: cada avance de main repite la CI de la carga o del radar.')
    return 1 if razones else 0


if __name__ == '__main__':
    raise SystemExit(main())
