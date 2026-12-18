#!/usr/bin/env python3
"""Métricas por etapas de las últimas N PR fusionadas (fila fusion-013).

Por PR: espera de runner y duración de cada job obligatorio, tiempo desde el último verde obligatorio hasta la
fusión, y total (creación → fusión). Lo que la API no da sale como `None` en el JSON y «desconocido» en el
resumen: nunca 0 (un 0 inventado ocultaría una cola o un reintento).

Fuentes (gh api, sin jq): `gh pr list` (fusionadas), `issues/N/timeline` (listo para revisar, borrador, pushes),
`commits/<sha>/check-runs` (obligatorios, con el id de job en details_url) y `actions/jobs/<id>` (created_at,
para la espera de runner).

Uso:
  python scripts/metricas_pr.py --n 20                 # JSON a stdout y resumen de 10 líneas a stderr
  python scripts/metricas_pr.py --n 20 --salida .ci/metricas-pr.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_listas  # noqa: E402

REPO = os.environ.get('GITHUB_REPOSITORY', 'davidpd89/web-escritor')
DESCONOCIDO = 'desconocido'
VERDES = ('success', 'skipped', 'neutral')  # un obligatorio omitido cuenta como verde para la fusión
_JOB = re.compile(r'/actions/runs/\d+/job/(\d+)')


def _gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8').stdout


def _api(ruta):
    return json.loads(_gh('api', ruta))


def _fecha(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def minutos(a, b):
    """Minutos entre dos fechas ISO; None si falta alguna o el orden es imposible."""
    a, b = _fecha(a), _fecha(b)
    if a is None or b is None or b < a:
        return None
    return round((b - a).total_seconds() / 60, 1)


def obligatorios(api=_api, rama='main') -> set[str]:
    reglas = api(f'repos/{REPO}/rules/branches/{rama}')
    return {c['context'] for r in reglas if r.get('type') == 'required_status_checks'
            for c in r['parameters']['required_status_checks']}


def id_job(check_run):
    m = _JOB.search(check_run.get('details_url') or '')
    return int(m.group(1)) if m else None


def etapas_timeline(timeline):
    """Fechas clave de la timeline: listo para revisar (la última), conversiones a borrador y pushes."""
    listo = [e.get('created_at') for e in timeline if e.get('event') == 'ready_for_review']
    return {
        'listo_para_revisar': max(listo) if listo else None,
        'veces_a_borrador': sum(1 for e in timeline if e.get('event') == 'convert_to_draft'),
        'pushes_forzados': sum(1 for e in timeline if e.get('event') == 'head_ref_force_pushed'),
        'updates_de_rama': sum(1 for e in timeline if e.get('event') == 'merged_with_main'
                               or (e.get('event') == 'committed' and 'Merge branch' in (e.get('message') or ''))),
    }


def jobs_obligatorios(check_runs, requeridos, job_por_id):
    """Un registro por check obligatorio (el último run de cada nombre). `job_por_id(id)` da el job de Actions o None."""
    ultimo = {}
    for c in check_runs:
        if c.get('name') in requeridos:
            previo = ultimo.get(c['name'])
            if previo is None or (c.get('started_at') or '') >= (previo.get('started_at') or ''):
                ultimo[c['name']] = c
    filas = []
    for nombre in sorted(ultimo):
        c = ultimo[nombre]
        job = job_por_id(id_job(c)) if id_job(c) else None
        creado = (job or {}).get('created_at')
        filas.append({
            'job': nombre,
            'conclusion': c.get('conclusion'),
            'espera_runner_min': minutos(creado, c.get('started_at')),
            'duracion_min': minutos(c.get('started_at'), c.get('completed_at')),
            'terminado': c.get('completed_at'),
        })
    return filas


def metricas_pr(pr, timeline, check_runs, requeridos, job_por_id):
    jobs = jobs_obligatorios(check_runs, requeridos, job_por_id)
    verdes = [j['terminado'] for j in jobs if j['conclusion'] in VERDES and j['terminado']]
    todos_verdes = bool(jobs) and len(verdes) == len(jobs) and requeridos <= {j['job'] for j in jobs}
    ultimo_verde = max(verdes) if todos_verdes else None
    t = etapas_timeline(timeline)
    for j in jobs:
        j.pop('terminado')
    return {
        'pr': pr['number'],
        'titulo': pr.get('title'),
        'jobs_obligatorios': jobs,
        'faltan_obligatorios': sorted(requeridos - {j['job'] for j in jobs}) if jobs else None,
        'ultimo_verde_a_fusion_min': minutos(ultimo_verde, pr.get('mergedAt')),
        'listo_a_fusion_min': minutos(t['listo_para_revisar'], pr.get('mergedAt')),
        'total_min': minutos(pr.get('createdAt'), pr.get('mergedAt')),
        **{k: t[k] for k in ('veces_a_borrador', 'pushes_forzados', 'updates_de_rama')},
    }


def _f(x):
    return DESCONOCIDO if x is None else f'{x:g}'


def resumen(filas):
    """Diez líneas como máximo: cabecera, hasta 8 PR y una línea de medianas."""
    def mediana(vals):
        v = sorted(x for x in vals if x is not None)
        return None if not v else (v[len(v) // 2] if len(v) % 2 else round((v[len(v) // 2 - 1] + v[len(v) // 2]) / 2, 1))

    lineas = [f'{len(filas)} PR fusionadas (min; «{DESCONOCIDO}» = la API no lo da)']
    for f in filas[:8]:
        esperas = [j['espera_runner_min'] for j in f['jobs_obligatorios']]
        duros = [j for j in f['jobs_obligatorios'] if j['duracion_min'] is not None]
        mayor = max(duros, key=lambda j: j['duracion_min']) if duros else None
        lineas.append(f"#{f['pr']}: total {_f(f['total_min'])}, verde→fusión {_f(f['ultimo_verde_a_fusion_min'])}, "
                      f"espera máx {_f(max((e for e in esperas if e is not None), default=None))}, "
                      f"job más largo {mayor['job'] + ' ' + _f(mayor['duracion_min']) if mayor else DESCONOCIDO}")
    lineas.append(f"medianas: total {_f(mediana(f['total_min'] for f in filas))}, "
                  f"verde→fusión {_f(mediana(f['ultimo_verde_a_fusion_min'] for f in filas))}")
    return '\n'.join(lineas[:10])


def recoger(n, api=_api, gh=_gh):
    requeridos = obligatorios(api)
    prs = gh_listas.ultimas(gh, 'pr', 'list', '--state', 'merged', '--json', 'number,title,createdAt,mergedAt,headRefOid',
                            n=n)
    cache = {}

    def job_por_id(i):
        if i not in cache:
            try:
                cache[i] = api(f'repos/{REPO}/actions/jobs/{i}')
            except Exception:
                cache[i] = None
        return cache[i]

    filas = []
    for pr in prs:
        timeline = gh_listas.rest_todas(api, f"repos/{REPO}/issues/{pr['number']}/timeline")
        runs = gh_listas.rest_todas(api, f"repos/{REPO}/commits/{pr['headRefOid']}/check-runs", 'check_runs')
        filas.append(metricas_pr(pr, timeline, runs, requeridos, job_por_id))
    return filas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--n', type=int, default=20)
    ap.add_argument('--salida')
    a = ap.parse_args(argv)
    filas = recoger(a.n)
    texto = json.dumps(filas, ensure_ascii=False, indent=2)
    if a.salida:
        # Solo un nombre de fichero dentro del directorio actual (sin rutas ni «..»).
        destino = os.path.join(os.getcwd(), os.path.basename(a.salida))
        with open(destino, 'w', encoding='utf-8') as fh:
            fh.write(texto + '\n')
    else:
        print(texto)
    print(resumen(filas), file=sys.stderr)


if __name__ == '__main__':
    main()
