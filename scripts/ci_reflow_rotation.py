#!/usr/bin/env python3
"""Cursor de fichas desde el que audita este run del reflow completo (ver qa/reflow-detail-rotation.mjs).

Cada run recorre un presupuesto fijo de fichas (REFLOW_DETAIL_BUDGET) avanzando un cursor sobre el orden por hash de
las rutas. Al acabar, el shard 0 deja el artefacto `reflow-cursor-<siguiente>`. Aquí, cada run de main arranca en el
cursor que dejó el último run de main terminado en verde: un run que falla no avanza el cursor y el siguiente repite
su ventana, así que no quedan huecos. Dos runs simultáneos arrancan en el mismo punto: se repite una ventana, pero no
se salta ninguna.

02/12/2026: sustituye a las K franjas fijas, porque con K fijo cada run recorría 1/K del catálogo y la duración crecía
con él (60-70 min por shard con 17.291 libros, contra un límite de 70).

Un PR usa un cursor derivado de run_number (su cobertura no cuenta para main). Si la API falla, el mismo cálculo:
este paso nunca bloquea el reflow.

Entorno: GITHUB_REPOSITORY, GITHUB_TOKEN, EVENT_NAME, RUN_NUMBER, RUN_ID.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

ARTIFACT = re.compile(r'^reflow-cursor-(\d+)$')
WORKFLOW = 'sitewide-reflow-qa.yml'
MAIN_EVENTS = {'push', 'schedule', 'workflow_dispatch'}
LOOKBACK = 30
SPACE = 2 ** 32


def spread(number: int) -> int:
    """Cursor repartido por todo el espacio a partir de un número (Knuth): runs seguidos caen lejos unos de otros."""
    return (number * 2654435761) % SPACE


def pick_cursor(history: list[dict]) -> int | None:
    """history: runs de main, del más reciente al más antiguo, con `cursor` (o None) y `state` ('done' o 'running').
    El cursor que dejó el último run terminado en verde; None si ninguno dejó cursor."""
    for run in history:
        if run.get('state') == 'done' and run.get('cursor') is not None:
            return run['cursor'] % SPACE
    return None


def api(path: str, token: str) -> dict:
    req = urllib.request.Request(f'https://api.github.com{path}', headers={
        'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def main_history(repo: str, token: str, run_id: str) -> list[dict]:
    # Ventana a propósito: las LOOKBACK ejecuciones más recientes de main.
    runs = gh_listas.rest_ultimas(lambda p: api(p, token), f'/repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main',
                                  'workflow_runs', LOOKBACK)
    history = []
    for run in runs:
        if str(run['id']) == run_id or run.get('event') not in MAIN_EVENTS or run.get('head_branch') != 'main':
            continue
        if run.get('status') == 'completed':
            if run.get('conclusion') != 'success':
                continue
            state = 'done'
        else:
            continue  # en curso: todavía no ha dejado cursor
        names = [a['name'] for a in gh_listas.rest_todas(lambda p: api(p, token), f"/repos/{repo}/actions/runs/{run['id']}/artifacts",
                                                         'artifacts')]
        cursors = [int(m.group(1)) for m in map(ARTIFACT.match, names) if m]
        history.append({'number': run['run_number'], 'state': state, 'cursor': cursors[0] if cursors else None})
        if cursors:
            break  # basta el más reciente con cursor
    return history


def main() -> int:
    number = int(os.environ.get('RUN_NUMBER') or 0)
    cursor, reason = spread(number), 'pull_request: cursor por run_number (no cuenta para main)'
    if os.environ.get('EVENT_NAME') in MAIN_EVENTS:
        try:
            history = main_history(os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_TOKEN'], os.environ.get('RUN_ID', ''))
            picked = pick_cursor(history)
            if picked is None:
                reason = 'ningún run reciente de main dejó cursor: cursor por run_number'
            else:
                cursor, reason = picked, 'donde lo dejó el último run de main en verde'
        except Exception as exc:  # noqa: BLE001 - la rotación nunca bloquea el reflow
            reason = f'API no disponible ({type(exc).__name__}): cursor por run_number'
    print(f'cursor={cursor} | {reason}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f'cursor={cursor}\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f'### Rotación de fichas: cursor {cursor}\n{reason}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
