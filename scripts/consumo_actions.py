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


def runs_desde(desde, api=_gh, max_paginas=2000):
    """Runs creados desde `desde`, paginando el listado SIN filtros (de más reciente a más antiguo) hasta pasar `desde`.

    El tope de 1.000 resultados de la API solo aplica con actor/branch/created/event/head_sha/status (docs de
    «List workflow runs for a repository»); el 02/12 hubo más de 1.000 runs en un día y partir `created` por franjas
    era un parche. Sin filtros no hay tope: se corta en la primera página que ya llega a antes de `desde`. Los runs nuevos
    desplazan la paginación mientras se lee, así que se quitan repetidos por id."""
    if not isinstance(desde, dt.datetime):
        desde = dt.datetime.combine(desde, dt.time(), dt.timezone.utc)
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=dt.timezone.utc)
    vistos, salida = set(), []
    for pagina in range(1, max_paginas + 1):
        items = api(f'repos/{REPO}/actions/runs?per_page={gh_listas.POR_PAGINA}&page={pagina}')['workflow_runs']
        for r in items:
            if r.get('id') not in vistos and (_fecha(r.get('created_at')) or desde) >= desde:
                vistos.add(r.get('id'))
                salida.append(r)
        fechas = [_fecha(r.get('created_at')) for r in items if r.get('created_at')]
        if len(items) < gh_listas.POR_PAGINA or (fechas and min(fechas) < desde):
            return salida
    raise gh_listas.Truncada(f'runs desde {desde:%Y-%m-%d}: más de {max_paginas} páginas')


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


def fantasmas_de(runs, detalle):
    """Runs fallidos sin ningún job: GitHub crea runs `pull_request` vacíos en PR abiertas con el token del bot y
    los marca `failure` al fusionar (10/12: 55 de 60 rojos de las PR del radar). No gastan runner ni son fallos
    reales; solo se distinguen con el detalle de jobs (`--jobs`): el run no trae ningún campo que los marque."""
    return {r['id'] for r in runs if r.get('status') == 'completed' and r.get('conclusion') == 'failure'
            and detalle.get(r['id']) == []}


def resumir(runs, jobs=None, fantasmas=frozenset()):
    """Agrupa por (workflow, evento). `jobs` opcional: {run_id: minutos de job}. Los `fantasmas` se cuentan
    aparte y no suman runs, reloj ni fallos."""
    g = collections.defaultdict(lambda: {'runs': 0, 'reloj': 0.0, 'cola': 0.0, 'jobs': 0.0, 'cancelados': 0,
                                         'fallidos': 0, 'fantasmas': 0})
    for r in runs:
        if r.get('status') != 'completed':
            continue
        e = g[(r['name'], r['event'])]
        if r.get('id') in fantasmas:
            e['fantasmas'] += 1
            continue
        e['runs'] += 1
        e['reloj'] += minutos(r.get('run_started_at'), r.get('updated_at'))
        e['cola'] += minutos(r.get('created_at'), r.get('run_started_at'))
        e['cancelados'] += r.get('conclusion') == 'cancelled'
        e['fallidos'] += r.get('conclusion') == 'failure'
        if jobs is not None:
            e['jobs'] += jobs.get(r['id'], 0.0)
    return [{'workflow': w, 'evento': ev, **v, 'cola_media': v['cola'] / v['runs'] if v['runs'] else 0.0}
            for (w, ev), v in sorted(g.items(), key=lambda kv: -(kv[1]['jobs'] or kv[1]['reloj']))]


PUERTA = 'Required merge gate'
CONTRATOS_MAIN = 'Contratos en main tras fusionar'


def metodo(runs, ahora=None, fantasmas=frozenset()):
    """Métricas del método (ADR 0001) con los mismos runs, sin llamadas extra:
    - ramas de PR con la puerta en rojo alguna vez / ramas con puerta (incluye los rojos de «Espera a la carga»:
      son PR abiertas o actualizadas durante la carga, otra causa propia evitable);
    - runs relanzados (`run_attempt` > 1): cada uno es trabajo repetido;
    - minutos con main rojo: desde un «Contratos en main» fallido hasta el siguiente verde (o `ahora`)."""
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    hechos = [r for r in runs if r.get('status') == 'completed' and r.get('id') not in fantasmas]
    puerta = [r for r in hechos if r.get('name') == PUERTA and r.get('event') == 'pull_request']
    ramas = {r.get('head_branch') for r in puerta}
    rojas = {r.get('head_branch') for r in puerta if r.get('conclusion') == 'failure'}
    relanzados = sum(1 for r in hechos if (r.get('run_attempt') or 1) > 1)
    main = sorted((r for r in hechos if r.get('name') == CONTRATOS_MAIN and r.get('head_branch') == 'main'
                   and r.get('conclusion') in ('success', 'failure')), key=lambda r: r.get('updated_at') or '')
    rojo, desde = 0.0, None
    for r in main:
        fin = _fecha(r.get('updated_at'))
        if r['conclusion'] == 'failure' and desde is None:
            desde = fin
        elif r['conclusion'] == 'success' and desde is not None:
            rojo += (fin - desde).total_seconds() / 60
            desde = None
    if desde is not None:
        rojo += max(0.0, (ahora - desde).total_seconds() / 60)
    return {'ramas_pr': len(ramas), 'ramas_rojas': len(rojas), 'relanzados': relanzados, 'main_rojo_min': rojo,
            'main_rojo_ahora': desde is not None}


def markdown_metodo(m):
    pct = 100 * m['ramas_rojas'] / m['ramas_pr'] if m['ramas_pr'] else 0.0
    return ('\n### Método (ADR 0001)\n\n'
            f'- PR con la puerta en rojo alguna vez: {m["ramas_rojas"]}/{m["ramas_pr"]} ({pct:.0f} %)\n'
            f'- Runs relanzados: {m["relanzados"]}\n'
            f'- Main en rojo: {m["main_rojo_min"] / 60:.1f} h' + (' (sigue rojo)' if m['main_rojo_ahora'] else '')
            + '\n')


def markdown(filas, dias, con_jobs):
    tot = lambda k: sum(f[k] for f in filas)  # noqa: E731
    cab = f'## Consumo de Actions, últimos {dias} días\n\n'
    cab += (f'Runs: {tot("runs")} · minutos de reloj: {tot("reloj"):.0f}'
            + (f' · minutos de job: {tot("jobs"):.0f}' if con_jobs else '')
            + f' · cancelados: {tot("cancelados")} · fallidos: {tot("fallidos")}'
            + (f' · fantasmas (fallidos sin jobs, no cuentan): {tot("fantasmas")}' if con_jobs else
               ' · sin --jobs los runs fantasma (fallidos sin jobs) cuentan como fallidos')
            + '\n\n')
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
    fantasmas = fantasmas_de(runs, detalle)
    filas = resumir(runs, jobs if a.jobs else None, fantasmas)
    texto = markdown(filas, a.dias, a.jobs) + markdown_metodo(metodo(runs, fantasmas=fantasmas))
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
