"""¿Hace falta la auditoría post-deploy completa hoy? (24/12, fila «Post-deploy deep audit sin ningún run»).

Desde #2754 la auditoría solo corre por cron y a mano. Los cron de GitHub llegan con horas de retraso o se
descartan con carga (del 09/12 al 23/12 ningún cron de este workflow terminó en success), así que hay dos
cron: el nocturno y uno de respaldo. Este script decide en un job de segundos si el cron debe auditar:
solo si hoy (UTC) no hay ya una auditoría que haya llegado a correr production-parity (success o failure;
skipped y cancelled no cuentan). workflow_dispatch siempre audita.

Dice también qué commit auditar: el último desplegado con éxito (`publicado`). Con la punta de main, si se había
fusionado algo hacía un rato, la auditoría esperaba 5 min un despliegue en marcha, salía en rojo y contaba como hecha
(24, 25 y 26/12).

Escribe «correr=true|false» y «sha=<commit>» en $GITHUB_OUTPUT (o en stdout sin Actions).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

WORKFLOW = 'postdeploy-deep-audit.yml'
JOB_CLAVE = 'production-parity'
DESPLIEGUE = 'deploy-pages.yml'
TERMINADAS = {'success', 'failure'}


def ya_auditado(runs: list[dict], hoy: str, run_actual: int | None = None) -> int | None:
    """Id de un run de hoy cuyo production-parity corrió de verdad, o None.

    runs: [{'id', 'created_at', 'jobs': [{'name', 'conclusion'}]}].
    """
    for run in runs:
        if run_actual is not None and run.get('id') == run_actual:
            continue
        if not str(run.get('created_at', '')).startswith(hoy):
            continue
        for job in run.get('jobs', []):
            if job.get('name') == JOB_CLAVE and job.get('conclusion') in TERMINADAS:
                return run.get('id')
    return None


def decidir(evento: str, runs: list[dict], hoy: str, run_actual: int | None = None) -> tuple[bool, str]:
    if evento != 'schedule':
        return True, f'evento {evento}: siempre audita'
    previo = ya_auditado(runs, hoy, run_actual)
    if previo is not None:
        return False, f'ya hay auditoría completa hoy ({hoy}): run {previo}'
    return True, f'sin auditoría completa hoy ({hoy})'


def publicado(runs: list[dict]) -> str:
    """Commit del despliegue terminado con éxito más reciente, o '' (entonces, la punta de main)."""
    buenos = [r for r in runs if r.get('conclusion') == 'success' and r.get('head_sha')]
    return max(buenos, key=lambda r: str(r.get('created_at')), default={}).get('head_sha', '')


def _gh_json(ruta: str) -> dict:
    salida = subprocess.run(['gh', 'api', ruta], check=True, capture_output=True, text=True).stdout
    return json.loads(salida)


def _runs_de_hoy(repo: str, hoy: str) -> list[dict]:
    todos = gh_listas.rest_todas(_gh_json, f'repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main&created=%3E%3D{hoy}',
                                 'workflow_runs')
    runs = []
    for run in todos:
        if run.get('status') != 'completed':
            continue
        jobs = gh_listas.rest_todas(_gh_json, f'repos/{repo}/actions/runs/{run["id"]}/jobs', 'jobs')
        runs.append({'id': run['id'], 'created_at': run['created_at'],
                     'jobs': [{'name': j.get('name'), 'conclusion': j.get('conclusion')} for j in jobs]})
    return runs


def main() -> int:
    evento = os.environ.get('GITHUB_EVENT_NAME', 'workflow_dispatch')
    hoy = dt.datetime.now(dt.timezone.utc).date().isoformat()
    runs: list[dict] = []
    if evento == 'schedule':
        try:
            runs = _runs_de_hoy(os.environ['GITHUB_REPOSITORY'], hoy)
        except (subprocess.CalledProcessError, KeyError, json.JSONDecodeError, gh_listas.Truncada) as exc:
            # Sin poder leer el historial se audita: mejor una de más que un día sin ninguna.
            print(f'::warning::No se pudo leer el historial ({exc}); se audita.')
    actual = os.environ.get('GITHUB_RUN_ID')
    correr, motivo = decidir(evento, runs, hoy, int(actual) if actual else None)
    print(motivo)
    try:
        repo = os.environ['GITHUB_REPOSITORY']
        sha = publicado(gh_listas.rest_ultimas(_gh_json, f'repos/{repo}/actions/workflows/{DESPLIEGUE}/runs?branch=main&status=success',
                                               'workflow_runs', 10))
    except (subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as exc:
        print(f'::warning::No se sabe qué commit está publicado ({exc}); se audita la punta de main.')
        sha = ''
    linea = f'correr={"true" if correr else "false"}\nsha={sha}\n'
    destino = os.environ.get('GITHUB_OUTPUT')
    if destino:
        with open(destino, 'a', encoding='utf-8') as fh:
            fh.write(linea)
    else:
        sys.stdout.write(linea)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
