#!/usr/bin/env python3
"""Valor de cada check obligatorio de la PR: cuánto cuesta y qué caza (ADR 0009).

Solo lee runs que YA existen (`gh api`), no lanza ninguno. Lo usan el análisis del ADR 0009 y la métrica diaria
(`slo_creacion_a_fusion`, `checks_sin_valor`).

Por check (workflow que da un contexto obligatorio) calcula:
- duración y espera en cola (p50 y p90) y minutos de job totales;
- rojos clasificados: real (la PR cambió de commit y el check pasó), flake (un rerun o un run posterior del mismo
  commit lo puso verde), cancelado (cancelado o timeout), sin_resolver (sin verde posterior: PR cerrada, borrador...);
- «único»: rojos en los que ningún otro check más rápido estaba rojo en ese mismo commit (valor marginal);
- los rojos de main de los últimos días y qué check de la PR corre el mismo workflow o job.

Caché en disco (`--cache`): los días cerrados no se vuelven a pedir. Uso:
    python scripts/ci_valor_checks.py --dias 30 --salida .ci/valor-checks.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import gh_listas  # noqa: E402

# Workflow (fichero) -> contextos obligatorios que da. La lista de contextos vive en config/checks-requeridos.json.
CONFIG = ROOT / 'config' / 'checks-requeridos.json'
WORKFLOWS_PR = ['required-merge-gate', 'content-index-check', 'lighthouse-ci', 'pa11y-baseline', 'pr-marcadores',
                'sitewide-reflow-qa', 'visual-regression-qa']
ROJOS = {'failure', 'startup_failure'}
CANCELADOS = {'cancelled', 'timed_out'}
PUERTA_RAPIDA = {'required-merge-gate', 'pr-marcadores'}  # lo que se queda en la PR (ADR 0009)


def gh(*args, reintentos=3):
    for i in range(reintentos):
        r = subprocess.run(['gh', 'api', *args], capture_output=True, text=True, encoding='utf-8')
        if r.returncode == 0:
            return json.loads(r.stdout) if r.stdout.strip() else {}
        if i == reintentos - 1:
            raise RuntimeError(f'gh api {" ".join(args)}: {r.stderr.strip()[:300]}')
    return {}


def repo():
    return json.loads(subprocess.run(['gh', 'repo', 'view', '--json', 'nameWithOwner'], capture_output=True,
                                     text=True, encoding='utf-8', check=True).stdout)['nameWithOwner']


def pct(valores, p):
    if not valores:
        return None
    v = sorted(valores)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 1)


def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def _cache_get(cache: Path, clave, cerrado, pide):
    f = cache / (clave.replace('/', '_').replace(':', '_') + '.json')
    if cerrado and f.exists():
        return json.loads(f.read_text(encoding='utf-8'))
    datos = pide()
    cache.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(datos), encoding='utf-8')
    return datos


def runs_dia(r, workflow, evento, dia: datetime, cache: Path, rama=None):
    ini = dia.strftime('%Y-%m-%dT00:00:00Z')
    fin = (dia + timedelta(days=1)).strftime('%Y-%m-%dT00:00:00Z')
    cerrado = dia.date() < datetime.now(timezone.utc).date()

    def pide():
        ruta = f'repos/{r}/actions/workflows/{workflow}.yml/runs?event={evento}&created={ini}..{fin}'
        if rama:
            ruta += f'&branch={rama}'
        return [{k: x.get(k) for k in ('id', 'name', 'conclusion', 'status', 'created_at', 'run_started_at',
                                       'updated_at', 'head_sha', 'run_attempt', 'event', 'head_branch')}
                | {'prs': [p['number'] for p in x.get('pull_requests') or []], 'workflow': workflow}
                for x in gh_listas.rest_todas(gh, ruta, 'workflow_runs', max_paginas=10)]
    return _cache_get(cache, f'runs_{workflow}_{evento}_{rama or "x"}_{ini[:10]}', cerrado, pide)


def jobs_run(r, run_id, cache: Path):
    def pide():
        jobs = gh_listas.rest_todas(gh, f'repos/{r}/actions/runs/{run_id}/jobs?filter=latest', 'jobs')
        return [{k: j.get(k) for k in ('name', 'conclusion', 'created_at', 'started_at', 'completed_at')}
                for j in jobs]
    return _cache_get(cache, f'jobs_{run_id}', True, pide)


def intento_previo(r, run_id, cache: Path):
    def pide():
        try:
            d = gh(f'repos/{r}/actions/runs/{run_id}/attempts/1')
            return {'conclusion': d.get('conclusion')}
        except RuntimeError:
            return {'conclusion': None}
    return _cache_get(cache, f'attempt1_{run_id}', True, pide)['conclusion']


def clasificar(runs, r, cache: Path, jobs_por_run=None):
    """Añade `clase` a cada run rojo/cancelado y `flake_previo` a los verdes que fueron un rerun tras un rojo."""
    jobs_por_run = jobs_por_run or {}
    # (workflow, rama) -> runs por fecha. Se agrupa por rama de la PR: `pull_requests` llega vacío en los runs de PR
    # ya cerradas (45 d: en el 100 % de los rojos), y agrupar sin clave daba «real» a cualquier verde posterior.
    por_clave = defaultdict(list)
    for x in runs:
        por_clave[(x['workflow'], x['head_branch'])].append(x)
    for lista in por_clave.values():
        lista.sort(key=lambda x: x['created_at'])
    reruns = [x for x in runs if (x['run_attempt'] or 1) > 1 and x['conclusion'] == 'success']
    with ThreadPoolExecutor(8) as ex:
        previos = list(ex.map(lambda x: intento_previo(r, x['id'], cache), reruns))
    for x, c in zip(reruns, previos):
        x['flake_previo'] = c in ROJOS
    for x in runs:
        c = x['conclusion']
        if c in CANCELADOS:
            x['clase'] = 'cancelado'
        elif c in ROJOS and x['id'] in jobs_por_run and not jobs_por_run[x['id']]:
            x['clase'] = 'sin_jobs'  # el workflow no llegó a crear ningún job (no cuesta minutos ni caza nada)
        elif c in ROJOS:
            despues = [y for y in por_clave[(x['workflow'], x['head_branch'])] if y['created_at'] > x['created_at']
                       and y['conclusion'] == 'success']
            mismo = [y for y in despues if y['head_sha'] == x['head_sha']]
            x['clase'] = 'flake' if mismo else ('real' if despues else 'sin_resolver')
    return runs


def resumen_checks(runs, jobs_por_run):
    por = defaultdict(list)
    for x in runs:
        por[x['workflow']].append(x)
    # Valor marginal: orden por duración mediana de run (rápido -> lento).
    dur = {w: statistics.median([(ts(x['updated_at']) - ts(x['run_started_at'] or x['created_at'])).total_seconds() / 60
                                 for x in l if x['conclusion'] == 'success'] or [0]) for w, l in por.items()}
    rojos_sha = defaultdict(set)
    for x in runs:
        if x.get('clase') in ('real', 'flake', 'sin_resolver'):
            rojos_sha[x['head_sha']].add(x['workflow'])
    out = {}
    for w, l in por.items():
        d, esperas, mins = [], [], 0.0
        for x in l:
            for j in jobs_por_run.get(x['id'], []):
                if j['started_at'] and j['completed_at'] and j['conclusion'] in ('success', 'failure'):
                    m = (ts(j['completed_at']) - ts(j['started_at'])).total_seconds() / 60
                    mins += m
                    esperas.append((ts(j['started_at']) - ts(j['created_at'])).total_seconds() / 60)
            if x['conclusion'] == 'success':
                d.append((ts(x['updated_at']) - ts(x['run_started_at'] or x['created_at'])).total_seconds() / 60)
        clases = defaultdict(int)
        unico = 0
        for x in l:
            if x.get('clase'):
                clases[x['clase']] += 1
            if x.get('clase') == 'real':
                otros = rojos_sha[x['head_sha']] - {w}
                if not any(dur.get(o, 0) < dur.get(w, 0) for o in otros):
                    unico += 1
        solo_puerta = sum(1 for x in l if x.get('clase') == 'real'
                          and not (rojos_sha[x['head_sha']] - {w}) & PUERTA_RAPIDA)
        n_job_runs = len([x for x in l if jobs_por_run.get(x['id'])])
        out[w] = {'runs': len(l), 'real_que_la_puerta_rapida_no_vio': solo_puerta,
                  'minutos_estimados': round(mins / n_job_runs * len(l)) if n_job_runs else 0, 'verdes': sum(1 for x in l if x['conclusion'] == 'success'),
                  'duracion_p50_min': pct(d, 50), 'duracion_p90_min': pct(d, 90),
                  'cola_p50_min': pct(esperas, 50), 'cola_p90_min': pct(esperas, 90),
                  'minutos_job_muestra': round(mins), 'rojos': dict(clases),
                  'real_con_valor_marginal': unico,
                  'flake_por_rerun': sum(1 for x in l if x.get('flake_previo'))}
    return out


def resumen_jobs(runs, jobs_por_run):
    por = defaultdict(lambda: {'dur': [], 'cola': [], 'rojos_real': 0, 'rojos': 0})
    for x in runs:
        for j in jobs_por_run.get(x['id'], []):
            k = f"{x['workflow']} :: {j['name']}"
            if j['started_at'] and j['completed_at'] and j['conclusion'] == 'success':
                por[k]['dur'].append((ts(j['completed_at']) - ts(j['started_at'])).total_seconds() / 60)
                por[k]['cola'].append((ts(j['started_at']) - ts(j['created_at'])).total_seconds() / 60)
            if j['conclusion'] == 'failure':
                por[k]['rojos'] += 1
                por[k]['rojos_real'] += x.get('clase') == 'real'
    return {k: {'n_verdes': len(v['dur']), 'dur_p50': pct(v['dur'], 50), 'dur_p90': pct(v['dur'], 90),
                'cola_p50': pct(v['cola'], 50), 'cola_p90': pct(v['cola'], 90),
                'rojos': v['rojos'], 'rojos_en_prs_corregidas': v['rojos_real']} for k, v in sorted(por.items())}


def prs_fusionadas(r, dias, cache: Path):
    """PR fusionadas en los últimos `dias` con su tamaño. REST (la lista GraphQL con tamaños da 502 en los días con
    PR enormes y activa el límite secundario)."""
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()
    out, pag = [], 1
    while pag <= 30:
        d = gh(f'repos/{r}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={pag}')
        for p in d:
            if p.get('merged_at') and p['merged_at'] >= desde:
                out.append(p)
        if len(d) < 100 or all((p['updated_at'] < desde) for p in d):
            break
        pag += 1

    def tam(p):
        return _cache_get(cache, f'pr_{p["number"]}', True, lambda: {
            k: (lambda x: x.get(k))(gh(f'repos/{r}/pulls/{p["number"]}'))
            for k in ('additions', 'deletions', 'changed_files')})
    with ThreadPoolExecutor(4) as ex:
        tams = list(ex.map(tam, out))
    return [{'number': p['number'], 'createdAt': p['created_at'], 'mergedAt': p['merged_at'],
             'bot': (p.get('user') or {}).get('type') == 'Bot' or p['title'].startswith(('chore(', 'Actualizar')),
             'additions': t_['additions'], 'deletions': t_['deletions'], 'changedFiles': t_['changed_files']}
            for p, t_ in zip(out, tams)]


def slo_creacion_a_fusion(r, dias=30, max_ficheros=10, max_lineas=300, cache: Path | None = None):
    """p50/p90 (min) de creación a fusión de las PR pequeñas fusionadas en los últimos `dias`."""
    prs = prs_fusionadas(r, dias, cache or Path.home() / '.cache' / 'ci_valor_checks')
    m = [(ts(p['mergedAt']) - ts(p['createdAt'])).total_seconds() / 60 for p in prs
         if p['changedFiles'] <= max_ficheros and p['additions'] + p['deletions'] <= max_lineas and not p['bot']]
    return {'prs_pequenas': len(m), 'prs_total': len(prs), 'p50_min': pct(m, 50), 'p90_min': pct(m, 90)}


def rojos_main(r, dias, cache: Path):
    """Runs rojos de main (push) con los jobs que fallaron."""
    hoy = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    ini = (hoy - timedelta(days=dias)).strftime('%Y-%m-%d')
    pag = 1
    while pag <= 10:
        d = gh(f'repos/{r}/actions/runs?branch=main&event=push&status=failure&created=>={ini}&per_page=100&page={pag}')
        rs = d.get('workflow_runs', [])
        for x in rs:
            out.append({'id': x['id'], 'workflow': x['name'], 'sha': x['head_sha'][:10], 'created_at': x['created_at']})
        if len(rs) < 100:
            break
        pag += 1
    for x in out:
        x['jobs_rojos'] = [j['name'] for j in jobs_run(r, x['id'], cache) if j['conclusion'] == 'failure']
    return out


def postmerge_sin_valor(r, workflows, dias=30, minimo_runs=5):
    """Workflows que corren tras fusionar (push/noche en main) con >= `minimo_runs` runs y 0 rojos en `dias` días:
    no han cazado nada y toca revisarlos (ADR 0009). Acepta nombres de fichero con o sin .yml."""
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).strftime('%Y-%m-%d')
    muertos = []
    for w in workflows:
        base = f'repos/{r}/actions/workflows/{w if w.endswith(".yml") else w + ".yml"}/runs?branch=main&created=>={desde}'
        # Solo se lee `total_count` (el recuento del filtro): per_page=1 no recorta nada.
        total = gh_listas.rest_ultimas(gh, base + '&status=completed', None, 1).get('total_count', 0)
        rojos = gh_listas.rest_ultimas(gh, base + '&status=failure', None, 1).get('total_count', 0)
        if total >= minimo_runs and rojos == 0:
            muertos.append(w)
    return muertos


def checks_sin_valor(resumen, dias_min=30):
    """Checks con runs en el periodo y 0 rojos reales (candidatos a salir de la PR o a revisar)."""
    return sorted(w for w, v in resumen.items() if v['runs'] >= 20 and not v['rojos'].get('real')
                  and not v.get('flake_por_rerun'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dias', type=int, default=30)
    ap.add_argument('--muestra-jobs', type=int, default=150, help='runs verdes por workflow de los que pedir jobs')
    ap.add_argument('--cache', default=str(Path.home() / '.cache' / 'ci_valor_checks'))
    ap.add_argument('--salida', default='')
    a = ap.parse_args()
    r, cache = repo(), Path(a.cache)
    hoy = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    dias = [hoy - timedelta(days=i) for i in range(a.dias + 1)]
    tareas = [(w, d) for w in WORKFLOWS_PR for d in dias]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda t: runs_dia(r, t[0], 'pull_request', t[1], cache), tareas))
    runs = [x for lista in res for x in lista if x['status'] == 'completed']
    # Jobs: todos los runs rojos o cancelados y una muestra de verdes por workflow.
    pedir = [x for x in runs if x['conclusion'] != 'success']
    for w in WORKFLOWS_PR:
        verdes = [x for x in runs if x['workflow'] == w and x['conclusion'] == 'success']
        pedir += verdes[::max(1, len(verdes) // a.muestra_jobs)][:a.muestra_jobs]
    with ThreadPoolExecutor(8) as ex:
        jl = list(ex.map(lambda x: jobs_run(r, x['id'], cache), pedir))
    jobs_por_run = {x['id']: j for x, j in zip(pedir, jl)}
    clasificar(runs, r, cache, jobs_por_run)
    resumen = resumen_checks(runs, jobs_por_run)
    salida = {'generado': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'dias': a.dias,
              'runs_pr': len(runs), 'checks': resumen, 'jobs': resumen_jobs(runs, jobs_por_run),
              'slo': slo_creacion_a_fusion(r, a.dias, cache=cache), 'rojos_main': rojos_main(r, a.dias, cache),
              'checks_sin_valor': checks_sin_valor(resumen)}
    txt = json.dumps(salida, indent=1, ensure_ascii=False)
    if a.salida:
        Path(a.salida).write_text(txt, encoding='utf-8')
    else:
        print(txt)


if __name__ == '__main__':
    main()
