"""Línea base del consumo de GitHub Actions: runs, minutos de ejecución y espera en cola por workflow y evento.

Sin esto no se puede decir si un cambio de CI ahorra (P0 de las rondas GPT r18/r20). Lee la API pública de runs
(`gh api`, sin dependencias) y resume:
- por workflow y evento: runs, minutos de reloj (inicio → fin) y espera en cola del run (poco fiable: GitHub la pone a 0;
  la real sale por job con `--jobs`);
- con `--jobs`, además minutos por job y cola real por job: es lo que ocupa los 20 huecos del plan gratuito
  (un job que espera, como «Espera a la carga», ocupa runner aunque no haga nada).

Uso:
  python scripts/consumo_actions.py --dias 7                # resumen en markdown
  python scripts/consumo_actions.py --dias 1 --jobs         # con minutos por job (1 llamada extra por run)
  python scripts/consumo_actions.py --dias 7
"""
import argparse
import collections
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_listas  # noqa: E402

REPO = os.environ.get('GITHUB_REPOSITORY', 'davidpd89/web-escritor')


def _gh(ruta):
    """Una página de `gh api` (JSON); las páginas las recorre gh_listas.rest_todas, que avisa si se corta."""
    out = subprocess.run(['gh', 'api', ruta], check=True, capture_output=True, text=True, encoding='utf-8').stdout
    return json.loads(out)


def _fecha(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def minutos(a, b):
    a, b = _fecha(a), _fecha(b)
    if not a or not b or b < a:
        return 0.0
    return (b - a).total_seconds() / 60


def _franja(api, ini, fin, minima=dt.timedelta(minutes=10)):
    """Runs creados en [ini, fin]. Si pasan de 1.000 (el tope de la búsqueda) parte la franja en dos (03/12: el 02/12
    tuvo más de 1.000 runs y el día entero salía Truncada)."""
    rango = f'{ini:%Y-%m-%dT%H:%M:%S}Z..{fin:%Y-%m-%dT%H:%M:%S}Z'
    try:
        return gh_listas.rest_todas(api, f'repos/{REPO}/actions/runs?created={rango}', 'workflow_runs',
                                    max_paginas=10)  # 10 x 100 = tope de la búsqueda: más es Truncada, no media franja
    except gh_listas.Truncada:
        if fin - ini <= minima:
            raise
        medio = ini + (fin - ini) / 2
        medio = medio.replace(microsecond=0)
        return _franja(api, ini, medio, minima) + _franja(api, medio + dt.timedelta(seconds=1), fin, minima)


def runs_desde(desde, api=_gh, hoy=None):
    """Runs creados desde `desde`, un día por consulta (partido si hace falta): la búsqueda de la API corta en 1.000
    resultados y un `created>=` de una semana (~3.000 runs) salía truncado sin avisar. Sin repetidos por id."""
    hoy = hoy or dt.datetime.now(dt.timezone.utc).date()
    dia, vistos, salida = desde.date() if isinstance(desde, dt.datetime) else desde, set(), []
    while dia <= hoy:
        ini = dt.datetime.combine(dia, dt.time())
        for r in _franja(api, ini, ini + dt.timedelta(days=1, seconds=-1)):
            if r.get('id') not in vistos:
                vistos.add(r.get('id'))
                salida.append(r)
        dia += dt.timedelta(days=1)
    return salida


def jobs_de(run_id, api=_gh):
    """Jobs ejecutados de un run, con los intentos anteriores (`filter=all`): un relanzamiento también gastó runner."""
    try:
        jobs = gh_listas.rest_todas(api, f'repos/{REPO}/actions/runs/{run_id}/jobs?filter=all', 'jobs')
    except subprocess.CalledProcessError:  # run borrado o API caída: se cuenta aparte, no tumba la medida
        return None
    return [j for j in jobs if j.get('conclusion') != 'skipped']


def por_job(jobs_por_run):
    """{run_id: [jobs]} -> filas por nombre de job: minutos ocupando runner y cola real (creado -> empieza)."""
    g = collections.defaultdict(lambda: {'jobs': 0, 'minutos': 0.0, 'cola': 0.0})
    for jobs in jobs_por_run.values():
        for j in jobs:
            e = g[j.get('name', '?')]
            e['jobs'] += 1
            e['minutos'] += minutos(j.get('started_at'), j.get('completed_at'))
            e['cola'] += minutos(j.get('created_at'), j.get('started_at'))
    return [{'job': n, **v, 'cola_media': v['cola'] / v['jobs']}
            for n, v in sorted(g.items(), key=lambda kv: -kv[1]['minutos'])]


def resumir(runs, jobs=None):
    """Agrupa por (workflow, evento). `jobs` opcional: {run_id: minutos de job}."""
    g = collections.defaultdict(lambda: {'runs': 0, 'reloj': 0.0, 'cola': 0.0, 'jobs': 0.0, 'cancelados': 0,
                                         'fallidos': 0})
    for r in runs:
        if r.get('status') != 'completed':
            continue
        e = g[(r['name'], r['event'])]
        e['runs'] += 1
        e['reloj'] += minutos(r.get('run_started_at'), r.get('updated_at'))
        e['cola'] += minutos(r.get('created_at'), r.get('run_started_at'))
        e['cancelados'] += r.get('conclusion') == 'cancelled'
        e['fallidos'] += r.get('conclusion') == 'failure'
        if jobs is not None:
            e['jobs'] += jobs.get(r['id'], 0.0)
    return [{'workflow': w, 'evento': ev, **v, 'cola_media': v['cola'] / v['runs'] if v['runs'] else 0.0}
            for (w, ev), v in sorted(g.items(), key=lambda kv: -(kv[1]['jobs'] or kv[1]['reloj']))]


def markdown(filas, dias, con_jobs):
    tot = lambda k: sum(f[k] for f in filas)  # noqa: E731
    cab = f'## Consumo de Actions, últimos {dias} días\n\n'
    cab += (f'Runs: {tot("runs")} · minutos de reloj: {tot("reloj"):.0f}'
            + (f' · minutos de job: {tot("jobs"):.0f}' if con_jobs else '')
            + f' · cancelados: {tot("cancelados")} · fallidos: {tot("fallidos")}\n\n')
    cab += '| workflow | evento | runs | min reloj | ' + ('min job | ' if con_jobs else '') + \
        'cola media (min) | cancel. | fallos |\n|---|---|---|---|' + ('---|' if con_jobs else '') + '---|---|---|\n'
    for f in filas:
        cab += (f'| {f["workflow"]} | {f["evento"]} | {f["runs"]} | {f["reloj"]:.0f} | '
                + (f'{f["jobs"]:.0f} | ' if con_jobs else '')
                + f'{f["cola_media"]:.1f} | {f["cancelados"]} | {f["fallidos"]} |\n')
    return cab


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--dias', type=int, default=7)
    p.add_argument('--jobs', action='store_true', help='suma minutos por job (una llamada por run)')
    a = p.parse_args(argv)
    desde = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.dias)
    runs = [r for r in runs_desde(desde) if _fecha(r['created_at']) >= desde]
    detalle = {r['id']: jobs_de(r['id']) for r in runs if r.get('status') == 'completed'} if a.jobs else {}
    sin_detalle = [i for i, js in detalle.items() if js is None]
    detalle = {i: js for i, js in detalle.items() if js is not None}
    jobs = {i: sum(minutos(j.get('started_at'), j.get('completed_at')) for j in js) for i, js in detalle.items()}
    filas = resumir(runs, jobs if a.jobs else None)
    texto = markdown(filas, a.dias, a.jobs)
    if a.jobs:
        texto += ('\n### Por job (top 30)\n\n| job | ejecuciones | min de runner | cola media (min) |\n'
                  '|---|---|---|---|\n')
        if sin_detalle:
            texto = f'> {len(sin_detalle)} runs sin detalle de jobs (API caída o run borrado).\n\n' + texto
        for f in por_job(detalle)[:30]:
            texto += f'| {f["job"]} | {f["jobs"]} | {f["minutos"]:.0f} | {f["cola_media"]:.1f} |\n'
    print(texto)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(texto)
    return 0


if __name__ == '__main__':
    sys.exit(main())
