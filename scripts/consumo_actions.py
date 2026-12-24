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
  python scripts/consumo_actions.py --dias 3 --cancelados   # por qué se cancelan: cruce con el run siguiente
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_listas  # noqa: E402

REPO = os.environ.get('GITHUB_REPOSITORY', 'davidpd89/web-escritor')
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _acotar(ruta):
    """--datos/--desde-datos solo dentro del repo o del temporal (Sonar S8707: ruta de argv sin acotar)."""
    import tempfile
    from pathlib import Path
    real = Path(ruta).resolve()
    for base in (RAIZ, os.environ.get('RUNNER_TEMP'), tempfile.gettempdir()):
        if base and real.is_relative_to(Path(base).resolve()):
            return str(real)
    raise SystemExit(f'consumo_actions: {ruta} fuera del repo y del temporal')


# Llamadas por hora que esta medida deja a los demás: el cupo (5.000) es de toda la cuenta y `--jobs` hace una por run.
# El 24/12 una medida de 3 días lo agotó y la carga del catálogo no se pudo lanzar en media hora.
RESERVA = 2000
_cupo_bajo = threading.Event()


def _gh(ruta):
    """Una página de `gh api` (JSON); las páginas las recorre gh_listas.rest_todas, que avisa si se corta.

    El cupo se lee de la cabecera de cada respuesta: el 24/12 `gh api rate_limit` decía 4.900 libres con el resto de
    llamadas ya rechazadas."""
    r = subprocess.run(['gh', 'api', '-i', ruta], capture_output=True, text=True, encoding='utf-8')
    cabecera, _, cuerpo = r.stdout.replace('\r\n', '\n').partition('\n\n')
    quedan = re.search(r'^x-ratelimit-remaining: *(\d+)', cabecera, re.I | re.M)
    if quedan and int(quedan.group(1)) < RESERVA:
        _cupo_bajo.set()
    if r.returncode:
        raise subprocess.CalledProcessError(r.returncode, ['gh', 'api', ruta], r.stdout, r.stderr)
    return json.loads(cuerpo)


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
    if _cupo_bajo.is_set():
        return None  # lo que queda del cupo es de los demás: la medida sale parcial y lo dice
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


def percentil(valores, q):
    """Percentil `q` (0-100) por interpolación lineal; 0.0 si no hay valores."""
    v = sorted(valores)
    if not v:
        return 0.0
    k = (len(v) - 1) * q / 100
    i = int(k)
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (k - i)


def medidas_job(runs, jobs_por_run):
    """Filas por (workflow, job): ejecuciones, minutos de runner, mediana y p90 de la cola (creado -> empieza) y de la
    duración (empieza -> acaba), y conclusiones. Es la tabla que pide «tiempos de cola y jobs lentos» (24/12)."""
    nombre = {r['id']: r.get('name', '?') for r in runs}
    g = collections.defaultdict(lambda: {'cola': [], 'dur': [], 'concl': collections.Counter()})
    for rid, jobs in jobs_por_run.items():
        for j in jobs:
            e = g[(nombre.get(rid, '?'), j.get('name', '?'))]
            if j.get('started_at') and j.get('completed_at'):
                e['cola'].append(minutos(j.get('created_at'), j.get('started_at')))
                e['dur'].append(minutos(j.get('started_at'), j.get('completed_at')))
            e['concl'][j.get('conclusion') or j.get('status') or '?'] += 1
    filas = [{'workflow': w, 'job': n, 'jobs': sum(v['concl'].values()), 'minutos': sum(v['dur']),
              'cola_p50': percentil(v['cola'], 50), 'cola_p90': percentil(v['cola'], 90),
              'dur_p50': percentil(v['dur'], 50), 'dur_p90': percentil(v['dur'], 90),
              'conclusiones': dict(v['concl'])} for (w, n), v in g.items()]
    return sorted(filas, key=lambda f: -f['minutos'])


def firmas_rojas(runs, jobs_por_run, minimo=2):
    """Rojos que se repiten con la misma firma (workflow, job, primer paso fallido): {firma: [run_id, ...]} con al
    menos `minimo` runs distintos. El error concreto se mira luego con `gh run view --log-failed`."""
    nombre = {r['id']: r.get('name', '?') for r in runs}
    g = collections.defaultdict(set)
    for rid, jobs in jobs_por_run.items():
        for j in jobs:
            if j.get('conclusion') != 'failure':
                continue
            paso = next((s.get('name') for s in j.get('steps') or [] if s.get('conclusion') == 'failure'), '(sin paso)')
            g[(nombre.get(rid, '?'), j.get('name', '?'), paso)].add(rid)
    return {k: sorted(v) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1])) if len(v) >= minimo}


def markdown_medidas(filas, firmas, top=10):
    fmt = lambda c: ' '.join(f'{k}:{n}' for k, n in sorted(c.items(), key=lambda kv: -kv[1]))  # noqa: E731
    t = ('\n### Por workflow y job (minutos)\n\n| workflow | job | jobs | min runner | cola p50 | cola p90 | '
         'dur p50 | dur p90 | conclusiones |\n|---|---|---|---|---|---|---|---|---|\n')
    for f in filas:
        t += (f'| {f["workflow"]} | {f["job"]} | {f["jobs"]} | {f["minutos"]:.0f} | {f["cola_p50"]:.1f} | '
              f'{f["cola_p90"]:.1f} | {f["dur_p50"]:.1f} | {f["dur_p90"]:.1f} | {fmt(f["conclusiones"])} |\n')
    t += f'\n### Top {top} jobs por minutos de runner\n\n'
    for i, f in enumerate(filas[:top], 1):
        t += f'{i}. {f["workflow"]} / {f["job"]}: {f["minutos"]:.0f} min en {f["jobs"]} jobs\n'
    t += '\n### Rojos repetidos (misma firma: workflow / job / paso)\n\n'
    for (w, n, paso), ids in firmas.items():
        t += f'- {len(ids)}× {w} / {n} / «{paso}» (runs {", ".join(map(str, ids[-5:]))})\n'
    return t + ('- ninguno\n' if not firmas else '')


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


CONTROLADOR = 'web-escritor-reparador[bot]'  # token de la App con que el controlador de fusión hace update-branch


def _siguientes(runs):
    """{run_id: run siguiente del mismo workflow y la misma rama (por creación)} o None si no lo hay."""
    g = collections.defaultdict(list)
    for r in runs:
        g[(r.get('name'), r.get('head_branch'))].append(r)
    sig = {}
    for v in g.values():
        v.sort(key=lambda r: (r.get('created_at') or '', r.get('id') or 0))
        for a, b in zip(v, v[1:] + [None]):
            sig[a.get('id')] = b
    return sig


def causa_cancelado(r, siguiente):
    """Por qué se canceló `r`, leyendo el run siguiente de su workflow y rama (la concurrencia cancela el viejo):
    - sin siguiente: a mano, por la API o al cerrar la PR;
    - mismo commit: otro disparo del mismo SHA (reopened, ready_for_review, relanzado);
    - en main: push seguido (otra fusión) o programado;
    - en una PR, según el commit nuevo: update-branch por la API (committer «GitHub») del controlador de fusión o de
      otro actor (cola local, worker), merge de main hecho en local y empujado, o push nuevo de la rama."""
    if siguiente is None:
        return 'sin run posterior (a mano, API o PR cerrada)'
    if siguiente.get('head_sha') == r.get('head_sha'):
        return 'mismo commit: otro disparo (reopened/ready/relanzado)'
    if r.get('head_branch') == 'main' or r.get('event') in ('push', 'schedule'):
        evento = siguiente.get('event')
        return 'main: push nuevo (fusión seguida)' if evento == 'push' else f'main: {evento}'
    hc = siguiente.get('head_commit') or {}
    merge = (hc.get('message') or '').startswith('Merge')
    actor = (siguiente.get('triggering_actor') or siguiente.get('actor') or {}).get('login', '?')
    if merge and (hc.get('committer') or {}).get('name') == 'GitHub':
        return ('update-branch del controlador de fusión' if actor == CONTROLADOR
                else f'update-branch por la API ({actor})')
    if merge:
        return 'merge de main en local, empujado'
    return 'push nuevo en la rama'


def cancelados(runs, jobs=None, workflows=None):
    """Filas por (workflow, evento, causa) de los runs cancelados: runs y minutos de job (si hay `jobs`, {id: min})
    o de reloj. `workflows` limita a esos nombres."""
    sig = _siguientes(runs)
    g = collections.defaultdict(lambda: {'runs': 0, 'minutos': 0.0})
    for r in runs:
        if r.get('conclusion') != 'cancelled' or (workflows and r.get('name') not in workflows):
            continue
        e = g[(r.get('name'), r.get('event'), causa_cancelado(r, sig.get(r.get('id'))))]
        e['runs'] += 1
        e['minutos'] += jobs.get(r['id'], 0.0) if jobs is not None else minutos(r.get('run_started_at'),
                                                                                r.get('updated_at'))
    return [{'workflow': w, 'evento': ev, 'causa': c, **v}
            for (w, ev, c), v in sorted(g.items(), key=lambda kv: -kv[1]['minutos'])]


def markdown_cancelados(filas, con_jobs):
    tipo = 'job' if con_jobs else 'reloj'
    t = ('\n### Cancelados por causa (run siguiente de su workflow y rama)\n\n'
         f'| workflow | evento | causa | runs | min {tipo} |\n|---|---|---|---|---|\n')
    for f in filas:
        t += f'| {f["workflow"]} | {f["evento"]} | {f["causa"]} | {f["runs"]} | {f["minutos"]:.0f} |\n'
    por = collections.defaultdict(lambda: [0, 0.0])
    for f in filas:
        por[f['causa']][0] += f['runs']
        por[f['causa']][1] += f['minutos']
    t += f'\n| causa (total) | runs | min {tipo} |\n|---|---|---|\n'
    for c, (n, m) in sorted(por.items(), key=lambda kv: -kv[1][1]):
        t += f'| {c} | {n} | {m:.0f} |\n'
    return t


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
    p.add_argument('--medidas', action='store_true',
                   help='con --jobs: mediana/p90 de cola y duración por workflow y job, top 10 y rojos repetidos')
    p.add_argument('--cancelados', action='store_true',
                   help='tabla de cancelados por causa; sin --jobs pide los jobs solo de los runs cancelados')
    p.add_argument('--datos', help='guarda runs y jobs recogidos en este JSON (para analizar sin red)')
    p.add_argument('--desde-datos', help='analiza un JSON guardado con --datos, sin llamar a la API')
    a = p.parse_args(argv)
    a.datos = a.datos and _acotar(a.datos)
    a.desde_datos = a.desde_datos and _acotar(a.desde_datos)
    if a.desde_datos:
        with open(a.desde_datos, encoding='utf-8') as fh:
            d = json.load(fh)
        runs, detalle = d['runs'], {int(k): v for k, v in d['jobs'].items()}
        a.jobs = d.get('todos_jobs', True)  # False: guardado con --cancelados sin --jobs (solo los cancelados)
    else:
        desde = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.dias)
        runs = [r for r in runs_desde(desde) if _fecha(r['created_at']) >= desde]
        hechos = [r['id'] for r in runs if r.get('status') == 'completed' and
                  (a.jobs or (a.cancelados and r.get('conclusion') == 'cancelled'))]
        with ThreadPoolExecutor(max_workers=8) as ex:
            detalle = dict(zip(hechos, ex.map(jobs_de, hechos)))
        if a.datos:
            with open(a.datos + '.tmp', 'w', encoding='utf-8') as fh:  # atómico: nadie lee un JSON a medias
                json.dump({'runs': runs, 'jobs': detalle, 'todos_jobs': a.jobs}, fh)
            os.replace(a.datos + '.tmp', a.datos)
    sin_detalle = [i for i, js in detalle.items() if js is None]
    detalle = {i: js for i, js in detalle.items() if js is not None}
    jobs = {i: sum(minutos(j.get('started_at'), j.get('completed_at')) for j in js) for i, js in detalle.items()}
    fantasmas = fantasmas_de(runs, detalle)
    filas = resumir(runs, jobs if a.jobs else None, fantasmas)
    texto = markdown(filas, a.dias, a.jobs) + markdown_metodo(metodo(runs, fantasmas=fantasmas))
    if a.cancelados:
        texto += markdown_cancelados(cancelados(runs, jobs if detalle else None), bool(detalle))
    if a.jobs:
        texto += ('\n### Por job (top 30)\n\n| job | ejecuciones | min de runner | cola media (min) |\n'
                  '|---|---|---|---|\n')
        if sin_detalle:
            texto = f'> {len(sin_detalle)} runs sin detalle de jobs (API caída, run borrado o cupo de la API por debajo de {RESERVA}).\n\n' + texto
        for f in por_job(detalle)[:30]:
            texto += f'| {f["job"]} | {f["jobs"]} | {f["minutos"]:.0f} | {f["cola_media"]:.1f} |\n'
        if a.medidas:
            texto += markdown_medidas(medidas_job(runs, detalle), firmas_rojas(runs, detalle))
    print(texto)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(texto)
    return 0


if __name__ == '__main__':
    sys.exit(main())
