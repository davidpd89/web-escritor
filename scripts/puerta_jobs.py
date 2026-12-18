#!/usr/bin/env python3
"""Jobs de la puerta (`required-merge-gate.yml`): duración p50 y espera de runner por nivel (17/12/2026).

Mismo método que `scripts/ci_tiempos.py` (#2418): espera = `created_at` → `started_at` del job, duración =
`started_at` → `completed_at`; un job arrastrado de un run relanzado (inicio anterior a su creación) no cuenta espera.
El nivel sale de los `needs` del YAML (nivel 1 = sin `needs`). Solo runs de PR en verde: un run cancelado o rojo corta
los jobs y falsea la duración.

  python scripts/puerta_jobs.py --runs 150 --json .ci/puerta-jobs-2026-12-17.json --md -

El resultado alimenta `config/puerta-jobs.json` (p50 por job), que lee `tests/test_ci_arquitectura.py`.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gh_listas import rest_todas  # noqa: E402

REPO = 'davidpd89/web-escritor'
RAIZ = Path(__file__).resolve().parent.parent
GATE = RAIZ / '.github' / 'workflows' / 'required-merge-gate.yml'
CORTO_S = 90


def gh_api(ruta: str):
    p = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8')
    if p.returncode != 0:
        raise RuntimeError(f'gh api {ruta}: {p.stderr.strip()[:300]}')
    return json.loads(p.stdout or 'null')


def t(valor: str) -> datetime:
    return datetime.fromisoformat(valor.replace('Z', '+00:00'))


def niveles(jobs_yaml: dict) -> dict[str, int]:
    """Nivel de cada job por `needs` (1 = arranca con el run). Clave: `name` del job (o su id)."""
    memo: dict[str, int] = {}

    def nivel(jid: str) -> int:
        if jid not in memo:
            needs = jobs_yaml[jid].get('needs') or []
            needs = [needs] if isinstance(needs, str) else needs
            memo[jid] = 1 + max((nivel(n) for n in needs), default=0)
        return memo[jid]

    return {str(j.get('name') or jid): nivel(jid) for jid, j in jobs_yaml.items()}


def percentil(valores: list[float], p: float) -> float | None:
    if not valores:
        return None
    v = sorted(valores)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def resumen(jobs_por_run: list[list[dict]], nivel: dict[str, int]) -> list[dict]:
    """Por job: runs en los que corrió, saltados, duración p50/p90 (s) y espera de runner p50/p90 (min)."""
    dur: dict[str, list[float]] = {}
    esp: dict[str, list[float]] = {}
    saltados: dict[str, int] = {}
    for jobs in jobs_por_run:
        for j in jobs:
            nombre = j['name']
            if j.get('conclusion') == 'skipped' or not j.get('started_at') or not j.get('completed_at'):
                saltados[nombre] = saltados.get(nombre, 0) + 1
                continue
            inicio, fin, creado = t(j['started_at']), t(j['completed_at']), t(j['created_at'])
            dur.setdefault(nombre, []).append((fin - inicio).total_seconds())
            if inicio >= creado:
                esp.setdefault(nombre, []).append((inicio - creado).total_seconds() / 60)
    out = []
    for nombre in sorted(set(dur) | set(saltados), key=lambda n: (nivel.get(n, 99), n)):
        d, e = dur.get(nombre, []), esp.get(nombre, [])
        out.append({
            'job': nombre, 'nivel': nivel.get(nombre), 'corridos': len(d), 'saltados': saltados.get(nombre, 0),
            'duracion_p50_s': round(statistics.median(d)) if d else None,
            'duracion_p90_s': round(percentil(d, 90)) if d else None,
            'espera_p50_min': round(statistics.median(e), 1) if e else None,
            'espera_p90_min': round(percentil(e, 90), 1) if e else None,
            'corto': bool(d) and statistics.median(d) < CORTO_S,
        })
    return out


def recolectar(n_runs: int, api=gh_api) -> list[list[dict]]:
    ruta = f'repos/{REPO}/actions/workflows/required-merge-gate.yml/runs?event=pull_request&status=success'
    runs: list[dict] = []
    pagina = 1
    while len(runs) < n_runs:  # los más recientes primero; a propósito solo los n últimos
        lote = api(f'{ruta}&per_page=100&page={pagina}')['workflow_runs']
        runs += lote
        if len(lote) < 100:
            break
        pagina += 1
    with ThreadPoolExecutor(6) as ex:
        return list(ex.map(lambda r: rest_todas(api, f'repos/{REPO}/actions/runs/{r["id"]}/jobs?filter=latest',
                                                'jobs'), runs[:n_runs]))


def markdown(filas: list[dict], n: int) -> str:
    lineas = [f'Jobs de `required-merge-gate.yml` en {n} runs de PR en verde (duración en s, espera de runner en min).', '',
              '| Nivel | Job | Corridos | Saltados | Duración p50 / p90 | Espera p50 / p90 | < 90 s |',
              '|---|---|---|---|---|---|---|']
    for f in filas:
        lineas.append(f"| {f['nivel']} | {f['job']} | {f['corridos']} | {f['saltados']} | "
                      f"{f['duracion_p50_s']} / {f['duracion_p90_s']} | {f['espera_p50_min']} / {f['espera_p90_min']} | "
                      f"{'sí' if f['corto'] else ''} |")
    return '\n'.join(lineas) + '\n'


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--runs', type=int, default=150)
    ap.add_argument('--json', help='fichero de salida (- = stdout)')
    ap.add_argument('--md', help='tabla markdown (- = stdout)')
    a = ap.parse_args(argv)
    nivel = niveles(yaml.safe_load(GATE.read_text(encoding='utf-8'))['jobs'])
    jobs = recolectar(a.runs)
    filas = resumen(jobs, nivel)
    datos = {'runs': len(jobs), 'jobs': filas}
    for destino, texto in ((a.json, json.dumps(datos, ensure_ascii=False, indent=1)), (a.md, markdown(filas, len(jobs)))):
        if destino == '-':
            sys.stdout.reconfigure(encoding='utf-8')
            print(texto)
        elif destino:
            Path(destino).write_text(texto + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
