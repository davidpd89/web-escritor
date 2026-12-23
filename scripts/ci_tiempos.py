#!/usr/bin/env python3
"""Por qué una PR pequeña tarda horas en fusionarse, con números (17/12/2026, tarea del jefe).

Solo mide: no cambia workflows ni lanza nada. Para cada PR fusionada en los últimos N días calcula, con la API de
GitHub (`gh api`, sin jq):

  - minutos desde el último push hasta la fusión;
  - de esos minutos: espera en borrador, concurrencia/rerun antes del primer job, espera de runner (nivel 1 y niveles
    en serie), ejecución de jobs, huecos entre niveles y cola de fusión;
  - reintentos antes del último push (main rojo, base vieja, update-branch, fallo propio, cancelado por otro push);
  - workflows, runs y jobs que disparó cada push (exacto para el último; estimado para los anteriores);
  - el check que fue el último en ponerse verde (camino crítico) y la cadena de niveles que lo produjo.

Salida: JSON (`--json`) y resumen markdown (`--md`). Con `--datos` guarda lo recogido de la API; con `--desde-datos`
analiza ese fichero sin red (es lo que usan los tests). `--inventario` añade el inventario de workflows.

  python scripts/ci_tiempos.py --dias 7 --json .ci/actions-causas-2026-12-17.json --md -
  python scripts/ci_tiempos.py --desde-datos datos.json --md -

El tiempo de reloj no se suma entre PR en paralelo: son minutos de espera de cada PR (lo que ve quien la espera).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gh_listas import rest_todas  # noqa: E402

REPO = 'davidpd89/web-escritor'
RAIZ = Path(__file__).resolve().parent.parent
ROJOS = ('failure', 'timed_out', 'startup_failure')
VERDES = ('success', 'skipped', 'neutral')
CORTO_S = 90  # un job de menos de 90 s solo ocupa cola
GATE_RUTA = '.github/workflows/required-merge-gate.yml'

CAUSAS = {
    'espera_runner_niveles_serie': 'Espera de runner en los niveles 2..n (plan → matriz → resumen)',
    'espera_runner_nivel1': 'Espera de runner del primer nivel',
    'ejecucion_jobs': 'Ejecución real de los jobs del camino crítico',
    'pendiente_concurrencia': 'Run creado pero sin jobs (grupo de concurrencia / retraso de GitHub)',
    'rerun': 'Relanzamiento (attempt > 1): tiempo hasta que se relanzó el run o un job caído',
    'hueco_entre_niveles': 'Hueco entre el fin de un nivel y la creación del siguiente',
    'cola_fusion': 'Del último check verde a la fusión (auto-merge / cola)',
    'borrador_espera_ready': 'PR en borrador tras el último push, esperando gh pr ready',
    'reintento_main_rojo': 'Push abandonado: falló mientras main estaba rojo',
    'reintento_base_vieja': 'Push abandonado: falló y el siguiente push fue un merge de main',
    'reintento_update_branch_gate_verde': 'Push abandonado con la puerta ya verde: el siguiente push fue un merge de main',
    'reintento_update_branch': 'Push abandonado con la CI sin terminar: el siguiente push fue un merge de main',
    'reintento_fallo_propio': 'Push abandonado: falló y se corrigió con un commit propio',
    'reintento_cancelado_por_push': 'Push abandonado sin fallo, sustituido por otro push (CI cancelada)',
    'residuo': 'No atribuido (jobs fuera de la ventana o sin datos)',
}


# ----------------------------------------------------------------------------------------------------- utilidades
def t(valor):
    """ISO de GitHub a datetime con zona; None si no hay."""
    if not valor:
        return None
    return datetime.fromisoformat(str(valor).replace('Z', '+00:00'))


def minutos(a, b) -> float:
    return (b - a).total_seconds() / 60.0


def mediana(valores):
    valores = [v for v in valores if v is not None]
    return round(statistics.median(valores), 1) if valores else None


def percentil(valores, p):
    valores = sorted(v for v in valores if v is not None)
    if not valores:
        return None
    k = (len(valores) - 1) * p / 100.0
    i = int(k)
    j = min(i + 1, len(valores) - 1)
    return round(valores[i] + (valores[j] - valores[i]) * (k - i), 1)


def es_merge_de_main(commit: dict) -> bool:
    """Un commit de update-branch o de «traer main»: dos padres o mensaje de merge desde main."""
    if len(commit.get('padres') or []) > 1:
        return True
    m = (commit.get('mensaje') or '').lower()
    return m.startswith(("merge branch 'main'", 'merge remote-tracking branch', 'merge branch "main"')) or \
        m.startswith('merge main into')


# --------------------------------------------------------------------------------------------------- recolección
_INMUTABLE = ('/jobs?', '/commits?', '/timeline?', '/commits/')


def gh_api(ruta: str):
    """`gh api <ruta>` ya leído; un fallo de red o de cuota es un error, nunca «no hay datos».

    Con CI_TIEMPOS_CACHE=<carpeta> guarda en disco lo que no cambia (jobs de un run, commits y línea de tiempo de una
    PR fusionada) para repetir el análisis sin gastar cuota."""
    cache = os.environ.get('CI_TIEMPOS_CACHE')
    fichero = None
    if cache and any(x in ruta for x in _INMUTABLE):
        fichero = Path(cache) / (hashlib.sha256(ruta.encode()).hexdigest() + '.json')
        if fichero.exists():
            return json.loads(fichero.read_text(encoding='utf-8'))
    p = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8')
    if p.returncode != 0:
        raise RuntimeError(f'gh api {ruta}: {p.stderr.strip()[:300]}')
    datos = json.loads(p.stdout or 'null')
    if fichero:
        fichero.parent.mkdir(parents=True, exist_ok=True)
        fichero.write_text(json.dumps(datos), encoding='utf-8')
    return datos


def _ventanas_runs(api, desde: datetime, hasta: datetime, runs: dict):
    """Runs creados en [desde, hasta]. La API corta en 1000 resultados por consulta: si una ventana los llena, se parte."""
    ruta = f'repos/{REPO}/actions/runs?created={desde:%Y-%m-%dT%H:%M:%SZ}..{hasta:%Y-%m-%dT%H:%M:%SZ}'
    items = rest_todas(api, ruta, 'workflow_runs', max_paginas=11)
    if len(items) >= 1000 and (hasta - desde) > timedelta(minutes=2):
        medio = desde + (hasta - desde) / 2
        _ventanas_runs(api, desde, medio, runs)
        _ventanas_runs(api, medio + timedelta(seconds=1), hasta, runs)
        return
    for r in items:
        runs[r['id']] = r


def _run_compacto(r: dict) -> dict:
    return {
        'id': r['id'], 'workflow': r.get('name'), 'ruta': r.get('path'), 'evento': r.get('event'),
        'sha': r.get('head_sha'), 'rama': r.get('head_branch'), 'estado': r.get('status'),
        'conclusion': r.get('conclusion'), 'creado': r.get('created_at'), 'inicio': r.get('run_started_at'),
        'fin': r.get('updated_at'), 'intento': r.get('run_attempt') or 1,
        'prs': [p.get('number') for p in r.get('pull_requests') or []],
    }


def _job_compacto(j: dict) -> dict:
    return {
        'id': j['id'], 'nombre': j.get('name'), 'estado': j.get('status'), 'conclusion': j.get('conclusion'),
        'creado': j.get('created_at'), 'inicio': j.get('started_at'), 'fin': j.get('completed_at'),
        'intento': j.get('run_attempt') or 1, 'etiquetas': j.get('labels') or [],
    }


def requeridos_de_main(api) -> list[str]:
    reglas = api(f'repos/{REPO}/rules/branches/main')
    return sorted({c['context'] for r in reglas if r.get('type') == 'required_status_checks'
                   for c in r['parameters']['required_status_checks']})


def recolectar(dias: int, api=gh_api, ahora: datetime | None = None, margen_dias: int = 3, hilos: int = 6,
               muestra_main: int = 3,
               avisar=lambda m: print(m, file=sys.stderr)) -> dict:
    """Todo lo que hace falta de la API, compacto y sin interpretar."""
    ahora = ahora or datetime.now(timezone.utc)
    corte = ahora - timedelta(days=dias)
    # PR cerradas, de la más reciente a la más antigua por actualización: se para al pasar el corte
    prs_num, vistos = [], set()
    cerradas = rest_todas(api, f'repos/{REPO}/pulls?state=closed&sort=updated&direction=desc', None, max_paginas=80)
    for p in cerradas:
        if p.get('merged_at') and t(p['merged_at']) >= corte and p['number'] not in vistos and p['base']['ref'] == 'main':
            vistos.add(p['number'])
            prs_num.append(p['number'])
    avisar(f'{len(prs_num)} PR fusionadas desde {corte:%Y-%m-%d %H:%M}')
    def una_pr(n: int) -> dict:
        p = api(f'repos/{REPO}/pulls/{n}')
        commits = rest_todas(api, f'repos/{REPO}/pulls/{n}/commits')
        eventos = rest_todas(api, f'repos/{REPO}/issues/{n}/timeline')
        return {
            'numero': n, 'titulo': p['title'], 'rama': p['head']['ref'], 'autor': p['user']['login'],
            'bot': p['user'].get('type') == 'Bot' or p['head']['ref'].startswith(('automation/', 'dependabot/')),
            'creada': p['created_at'], 'fusionada': p['merged_at'], 'head_sha': p['head']['sha'],
            'ficheros': p.get('changed_files'), 'adiciones': p.get('additions'), 'borrados': p.get('deletions'),
            'commits': [{'sha': c['sha'], 'fecha': (c['commit'].get('committer') or {}).get('date'),
                         'mensaje': ((c['commit'].get('message') or '').splitlines() or [''])[0],
                         'padres': [x['sha'] for x in c.get('parents') or []]} for c in commits],
            'eventos': [{'evento': e.get('event'), 'fecha': e.get('created_at') or e.get('submitted_at')}
                        for e in eventos if e.get('event') in (
                            'ready_for_review', 'convert_to_draft', 'auto_merge_enabled', 'auto_merge_disabled',
                            'labeled', 'unlabeled')],
        }

    with ThreadPoolExecutor(hilos) as ex:
        prs = list(ex.map(una_pr, sorted(prs_num)))
    avisar(f'{len(prs)} PR leídas')
    desde_runs = min([t(p['creada']) for p in prs] + [corte]) - timedelta(days=0)
    desde_runs = max(desde_runs, corte - timedelta(days=margen_dias))
    runs: dict[int, dict] = {}
    _ventanas_runs(api, desde_runs, ahora, runs)
    avisar(f'{len(runs)} runs desde {desde_runs:%Y-%m-%d %H:%M}')
    compactos = [_run_compacto(r) for r in runs.values()]
    # jobs solo del último commit de cada PR (los runs de su último push) y de main para el inventario
    final = {p['head_sha'] for p in prs}
    # solo el último run de cada workflow en el último commit de cada PR: los anteriores los cancela la concurrencia
    ultimos: dict[tuple, dict] = {}
    for r in sorted((r for r in compactos if r['sha'] in final and r['evento'] == 'pull_request'),
                    key=lambda r: r['creado']):
        ultimos[(r['sha'], r['ruta'])] = r
    pedir = list(ultimos.values())

    def jobs_de(r: dict):
        lista = rest_todas(api, f'repos/{REPO}/actions/runs/{r["id"]}/jobs?filter=latest', 'jobs')
        return str(r['id']), [_job_compacto(j) for j in lista]

    # inventario: hasta `muestra_main` runs terminados recientes por workflow que no son de PR, para medir sus jobs
    por_ruta: dict[str, list[dict]] = {}
    for r in sorted(compactos, key=lambda r: r['creado'], reverse=True):
        if r['evento'] != 'pull_request' and r['estado'] == 'completed' and r['conclusion'] in ('success', 'failure'):
            if len(por_ruta.setdefault(r['ruta'], [])) < muestra_main:
                por_ruta[r['ruta']].append(r)
    pedir += [r for v in por_ruta.values() for r in v]
    with ThreadPoolExecutor(hilos) as ex:
        jobs = dict(ex.map(jobs_de, pedir))
    avisar(f'jobs de {len(pedir)} runs')
    return {
        'generado': ahora.isoformat(), 'repo': REPO, 'dias': dias, 'desde': corte.isoformat(),
        'requeridos': requeridos_de_main(api), 'prs': prs, 'runs': compactos, 'jobs': jobs,
    }


# --------------------------------------------------------------------------------------------------------- análisis
def intervalos_main_rojo(runs: list[dict]) -> list[tuple[datetime, datetime | None, str]]:
    """Tramos en que main estuvo en rojo según «Contratos en main tras fusionar»: del primer fallo al siguiente verde."""
    por = [r for r in runs if r.get('rama') == 'main' and r.get('evento') == 'push'
           and r.get('workflow') == 'Contratos en main tras fusionar' and r.get('conclusion') in ROJOS + ('success',)]
    por.sort(key=lambda r: r['creado'])
    tramos, abierto = [], None
    for r in por:
        if r['conclusion'] in ROJOS and abierto is None:
            abierto = (t(r['creado']), r['id'])
        elif r['conclusion'] == 'success' and abierto is not None:
            tramos.append((abierto[0], t(r['creado']), abierto[1]))
            abierto = None
    if abierto is not None:
        tramos.append((abierto[0], None, abierto[1]))
    return tramos


def _en_main_rojo(momento: datetime, tramos) -> int | None:
    for a, b, rid in tramos:
        if a <= momento and (b is None or momento <= b):
            return rid
    return None


def _ultimo_run_por_workflow(runs: list[dict]) -> list[dict]:
    """Por workflow, el run más reciente: los anteriores los cancela la concurrencia."""
    ultimo: dict[str, dict] = {}
    for r in sorted(runs, key=lambda r: r['creado']):
        ultimo[r.get('ruta') or r.get('workflow')] = r
    return list(ultimo.values())


def _normalizar(j: dict) -> dict:
    """En un run relanzado, el job que no se repitió conserva sus horas de entonces y su `created_at` es el del
    relanzamiento (posterior a su `started_at`): se toma como creado cuando arrancó."""
    j = dict(j)
    if j.get('inicio') and j.get('creado') and t(j['inicio']) < t(j['creado']):
        j['creado'] = j['inicio']
        j['arrastrado'] = True
    return j


def _cadena(trabajos: list[dict], critico: dict) -> list[dict]:
    """Cadena de niveles que lleva al job crítico: cada predecesor es el job del mismo run que acabó justo antes de
    que se creara el siguiente (la API no da `needs`)."""
    cadena = [critico]
    while True:
        actual = cadena[0]
        ref = t(actual['creado'])
        previos = [j for j in trabajos if j is not actual and j.get('fin') and t(j['fin']) <= ref + timedelta(seconds=3)
                   and j['id'] not in {c['id'] for c in cadena}]
        if not previos:
            return cadena
        cadena.insert(0, max(previos, key=lambda j: t(j['fin'])))


def analizar_pr(pr: dict, runs: list[dict], jobs: dict, requeridos: set[str], tramos_main_rojo,
                jobs_por_workflow: dict) -> dict:
    fusion = t(pr['fusionada'])
    runs_pr = [r for r in runs if r.get('evento') == 'pull_request']
    por_sha: dict[str, list[dict]] = {}
    for r in runs_pr:
        por_sha.setdefault(r['sha'], []).append(r)
    commits = pr.get('commits') or []
    cdict = {c['sha']: c for c in commits}
    final = pr['head_sha']
    # pushes = commits con runs de PR (más el último aunque no los tenga)
    pushes = []
    for c in commits:
        rs = por_sha.get(c['sha'])
        if rs:
            pushes.append({'sha': c['sha'], 'cuando': min(t(r['creado']) for r in rs), 'runs': rs})
        elif c['sha'] == final:
            pushes.append({'sha': c['sha'], 'cuando': t(c['fecha']) or fusion, 'runs': []})
    if not pushes:
        pushes.append({'sha': final, 'cuando': t(pr['creada']), 'runs': por_sha.get(final, [])})
    pushes.sort(key=lambda p: p['cuando'])
    if pushes[-1]['sha'] != final:  # el último commit no tiene runs de PR: su push es la fecha del commit
        pushes.append({'sha': final, 'cuando': t((cdict.get(final) or {}).get('fecha')) or pushes[-1]['cuando'],
                       'runs': []})
    t0 = pushes[-1]['cuando']
    listos = sorted(t(e['fecha']) for e in pr.get('eventos', []) if e['evento'] == 'ready_for_review' and e['fecha'])
    inicio = max(pushes[0]['cuando'], listos[0]) if listos else pushes[0]['cuando']
    t_ci = max([t0] + [x for x in listos if x <= fusion])
    total = max(0.0, minutos(t0, fusion))
    res = {'numero': pr['numero'], 'titulo': pr['titulo'], 'bot': pr.get('bot', False),
           'ficheros': pr.get('ficheros'), 'lineas': (pr.get('adiciones') or 0) + (pr.get('borrados') or 0),
           'pequena': (pr.get('ficheros') or 0) <= 10 and ((pr.get('adiciones') or 0) + (pr.get('borrados') or 0)) <= 300
           and not pr.get('bot', False),
           'ultimo_push': t0.isoformat(), 'fusionada': fusion.isoformat(),
           'ultimo_push_a_fusion_min': round(total, 1),
           'ciclo_desde_listo_min': round(max(0.0, minutos(inicio, fusion)), 1),
           'pushes': len(pushes), 'segmentos': {}, 'ejemplos_run': {}}
    seg = {k: 0.0 for k in CAUSAS}

    # ---- reintentos: vida de cada push abandonado desde que la PR estaba lista
    abandonados = []
    for i, p in enumerate(pushes[:-1]):
        sig = pushes[i + 1]
        a, b = max(p['cuando'], inicio), sig['cuando']
        vida = max(0.0, minutos(a, b))
        if vida <= 0:
            continue
        fallos = [r for r in p['runs'] if r.get('conclusion') in ROJOS and t(r['creado']) >= inicio]
        siguiente_es_merge = es_merge_de_main(cdict.get(sig['sha'], {})) if sig['sha'] in cdict else False
        if fallos:
            rid = next((_en_main_rojo(t(r['creado']), tramos_main_rojo) for r in fallos
                        if _en_main_rojo(t(r['creado']), tramos_main_rojo)), None)
            if rid:
                causa, ref = 'reintento_main_rojo', fallos[0]['id']
            elif siguiente_es_merge:
                causa, ref = 'reintento_base_vieja', fallos[0]['id']
            else:
                causa, ref = 'reintento_fallo_propio', fallos[0]['id']
        else:
            gate_verde = any(r.get('ruta') == GATE_RUTA and r.get('conclusion') == 'success' for r in p['runs'])
            if siguiente_es_merge:
                causa = 'reintento_update_branch_gate_verde' if gate_verde else 'reintento_update_branch'
            else:
                causa = 'reintento_cancelado_por_push'
            ref = (p['runs'][0]['id'] if p['runs'] else None)
        seg[causa] += vida
        res['ejemplos_run'].setdefault(causa, ref)
        abandonados.append({'sha': p['sha'][:10], 'minutos': round(vida, 1), 'causa': causa, 'run': ref})
    res['pushes_abandonados'] = abandonados

    # ---- el último push: camino crítico
    finales = _ultimo_run_por_workflow(por_sha.get(final, []))
    trabajos_run = {r['id']: [_normalizar(j) for j in jobs.get(str(r['id']), [])] for r in finales}
    todos = [(r, j) for r in finales for j in trabajos_run[r['id']]
             if j.get('fin') and j.get('conclusion') in VERDES]
    req = [(r, j) for r, j in todos if j['nombre'] in requeridos]
    res['requeridos_encontrados'] = len({j['nombre'] for _, j in req})
    pool = req or todos
    res['workflows_ultimo_push'] = len({r.get('ruta') or r.get('workflow') for r in finales})
    res['runs_ultimo_push'] = len(finales)
    res['jobs_ultimo_push'] = sum(len(v) for v in trabajos_run.values())
    res['min_job_ultimo_push'] = round(sum(minutos(t(j['inicio']), t(j['fin'])) for v in trabajos_run.values() for j in v
                                          if j.get('inicio') and j.get('fin')), 1)
    if not pool:
        seg['residuo'] += total
        res['camino_critico'] = None
    else:
        run, crit = max(pool, key=lambda x: t(x[1]['fin']))
        cadena = _cadena([j for j in trabajos_run[run['id']] if j.get('fin')], crit)
        res['camino_critico'] = {
            'check': crit['nombre'], 'run': run['id'], 'workflow': run['workflow'], 'niveles': len(cadena),
            'cadena': [j['nombre'] for j in cadena], 'verde': crit['fin'],
            'solo_requeridos_visibles': bool(req)}
        c0 = t(cadena[0]['creado'])
        antes = max(0.0, minutos(t_ci, c0))
        seg['borrador_espera_ready'] += max(0.0, minutos(t0, t_ci))
        res['ejemplos_run'].setdefault('borrador_espera_ready', None)
        if run.get('intento', 1) > 1:
            seg['rerun'] += antes
            res['ejemplos_run'].setdefault('rerun', run['id'])
        else:
            seg['pendiente_concurrencia'] += antes
            res['ejemplos_run'].setdefault('pendiente_concurrencia', run['id'])
        for i, j in enumerate(cadena):
            espera = max(0.0, minutos(t(j['creado']), t(j['inicio']))) if j.get('inicio') else 0.0
            seg['espera_runner_nivel1' if i == 0 else 'espera_runner_niveles_serie'] += espera
            seg['ejecucion_jobs'] += max(0.0, minutos(t(j['inicio']), t(j['fin']))) if j.get('inicio') else 0.0
            if i:
                hueco = max(0.0, minutos(t(cadena[i - 1]['fin']), t(j['creado'])))
                relanzado = run.get('intento', 1) > 1 or j.get('intento', 1) > 1
                seg['rerun' if relanzado and hueco > 5 else 'hueco_entre_niveles'] += hueco
        for causa in ('espera_runner_nivel1', 'espera_runner_niveles_serie', 'ejecucion_jobs', 'hueco_entre_niveles',
                      'cola_fusion', 'rerun'):
            res['ejemplos_run'].setdefault(causa, run['id'])
        seg['cola_fusion'] += max(0.0, minutos(t(crit['fin']), fusion))
        res['esperas_nivel'] = [{'job': j['nombre'], 'espera_min': round(minutos(t(j['creado']), t(j['inicio'])), 1)
                                 if j.get('inicio') else None} for j in cadena]
    # lo que no se pudo atribuir al último push
    ultimo_push = sum(v for k, v in seg.items() if not k.startswith('reintento_') and k != 'residuo')
    seg['residuo'] += max(0.0, total - ultimo_push)
    # si la suma pasa del total (jobs previos al t_ci), se anota negativa en vez de ocultarla
    if ultimo_push > total + 1:
        seg['residuo'] -= ultimo_push - total
    res['segmentos'] = {k: round(v, 1) for k, v in seg.items() if abs(v) >= 0.05}
    # cuánto disparó cada push
    est = []
    for p in pushes:
        wf = {r.get('ruta') or r.get('workflow') for r in p['runs']}
        if p['sha'] == final:
            nj, exacto = res['jobs_ultimo_push'], True
        else:
            nj, exacto = sum(jobs_por_workflow.get(w, 0) for w in
                             [(r.get('ruta') or r.get('workflow')) for r in p['runs']]), False
        est.append({'sha': p['sha'][:10], 'cuando': p['cuando'].isoformat(), 'runs': len(p['runs']),
                    'workflows': len(wf), 'jobs': nj, 'jobs_exacto': exacto,
                    'runs_cancelados': sum(1 for r in p['runs'] if r.get('conclusion') == 'cancelled')})
    res['por_push'] = est
    res['reruns'] = sum(1 for p in pushes for r in p['runs'] if r.get('intento', 1) > 1)
    return res


def analizar(datos: dict) -> dict:
    runs = datos['runs']
    requeridos = set(datos.get('requeridos') or [])
    tramos = intervalos_main_rojo(runs)
    por_pr: dict[int, list[dict]] = {}
    por_sha: dict[str, list[dict]] = {}
    for r in runs:
        por_sha.setdefault(r['sha'], []).append(r)
    # jobs por workflow, de los últimos pushes (para estimar los pushes anteriores)
    cuenta: dict[str, list[int]] = {}
    for r in runs:
        js = datos['jobs'].get(str(r['id']))
        if js is not None:
            cuenta.setdefault(r.get('ruta') or r.get('workflow'), []).append(len(js))
    jobs_wf = {w: int(statistics.median(v)) for w, v in cuenta.items() if v}
    prs = []
    for pr in datos['prs']:
        shas = {c['sha'] for c in pr.get('commits') or []} | {pr['head_sha']}
        runs_pr = [r for s in shas for r in por_sha.get(s, [])]
        por_pr[pr['numero']] = runs_pr
        prs.append(analizar_pr(pr, runs_pr, datos['jobs'], requeridos, tramos, jobs_wf))
    dias = max(1, datos.get('dias') or 7)
    # ---- causas
    causas = []
    for clave, texto in CAUSAS.items():
        filas = [(p['segmentos'].get(clave, 0.0), p) for p in prs]
        total = sum(v for v, _ in filas if v > 0)
        if total <= 0:
            continue
        filas.sort(key=lambda x: -x[0])
        causas.append({
            'causa': clave, 'descripcion': texto, 'minutos_total': round(total, 1),
            'minutos_por_dia': round(total / dias, 1),
            'minutos_pequenas': round(sum(v for v, p in filas if v > 0 and p['pequena']), 1),
            'prs_afectadas': sum(1 for v, _ in filas if v >= 1),
            'mediana_por_pr_afectada': mediana([v for v, _ in filas if v >= 1]),
            'ejemplos': [{'pr': p['numero'], 'minutos': round(v, 1), 'run': p['ejemplos_run'].get(clave),
                          'titulo': p['titulo'][:80]} for v, p in filas[:3] if v >= 1]})
    causas.sort(key=lambda c: -c['minutos_total'])
    # ---- camino crítico
    crit: dict[str, dict] = {}
    for p in prs:
        c = p.get('camino_critico')
        if c:
            e = crit.setdefault(c['check'], {'check': c['check'], 'veces': 0, 'prs': [], 'niveles': []})
            e['veces'] += 1
            e['niveles'].append(c['niveles'])
            if len(e['prs']) < 3:
                e['prs'].append({'pr': p['numero'], 'run': c['run']})
    criticos = sorted(crit.values(), key=lambda e: -e['veces'])
    for e in criticos:
        e['niveles_medianos'] = mediana(e.pop('niveles'))
    # espera de runner por nombre de job (los jobs de las cadenas críticas)
    por_job: dict[str, list[float]] = {}
    for p in prs:
        for e in p.get('esperas_nivel', []):
            if e['espera_min'] is not None:
                por_job.setdefault(e['job'], []).append(e['espera_min'])
    espera_por_job = sorted(
        ({'job': n, 'veces': len(v), 'minutos_total': round(sum(v), 1), 'mediana': mediana(v),
          'p90': percentil(v, 90)} for n, v in por_job.items()), key=lambda x: -x['minutos_total'])[:15]
    # carga de main: workflows distintos por push
    push_main: dict[str, set] = {}
    for r in runs:
        if r.get('rama') == 'main' and r.get('evento') == 'push':
            push_main.setdefault(r['sha'], set()).add(r.get('ruta'))
    cancelados = [minutos(t(r['inicio']), t(r['fin'])) for r in runs
                  if r.get('evento') == 'pull_request' and r.get('conclusion') == 'cancelled'
                  and r.get('inicio') and r.get('fin')]
    # saltados por el plan: runs de PR del último push cuyos jobs, salvo el plan, están todos saltados
    saltado: dict[str, list[int]] = {}
    for p in datos['prs']:
        for r in _ultimo_run_por_workflow([x for x in por_sha.get(p['head_sha'], []) if x['evento'] == 'pull_request']):
            js = datos['jobs'].get(str(r['id']))
            if js:
                pesados = [j for j in js if not j['nombre'].startswith('plan')]
                if pesados:
                    saltado.setdefault(r['ruta'], []).append(
                        1 if all(j['conclusion'] == 'skipped' for j in pesados) else 0)
    totales = [p['ultimo_push_a_fusion_min'] for p in prs]
    pequenas = [p['ultimo_push_a_fusion_min'] for p in prs if p['pequena']]
    ciclos = [p['ciclo_desde_listo_min'] for p in prs]
    jobs_push = [p['jobs_ultimo_push'] for p in prs]
    wf_push = [p['workflows_ultimo_push'] for p in prs]
    todos_push = [x for p in prs for x in p['por_push']]
    resumen = {
        'prs': len(prs), 'prs_pequenas': len(pequenas), 'dias': dias,
        'ultimo_push_a_fusion_min': {'mediana': mediana(totales), 'p90': percentil(totales, 90),
                                      'max': round(max(totales), 1) if totales else None},
        'pequenas_ultimo_push_a_fusion_min': {'mediana': mediana(pequenas), 'p90': percentil(pequenas, 90)},
        'ciclo_desde_listo_min': {'mediana': mediana(ciclos), 'p90': percentil(ciclos, 90)},
        'pushes_por_pr': {'mediana': mediana([p['pushes'] for p in prs]),
                          'max': max((p['pushes'] for p in prs), default=0)},
        'jobs_ultimo_push': {'mediana': mediana(jobs_push), 'p90': percentil(jobs_push, 90)},
        'workflows_ultimo_push': {'mediana': mediana(wf_push), 'p90': percentil(wf_push, 90)},
        'jobs_total_pushes_estimados': sum(x['jobs'] for x in todos_push),
        'runs_total_pushes': sum(x['runs'] for x in todos_push),
        'runs_cancelados_en_pushes': sum(x['runs_cancelados'] for x in todos_push),
        'prs_con_rerun': sum(1 for p in prs if p['reruns']),
        'min_job_ultimo_push_total': round(sum(p['min_job_ultimo_push'] for p in prs), 1),
        'prs_con_borrador': sum(1 for pr in datos['prs'] if any(e['evento'] == 'ready_for_review' for e in pr['eventos'])),
        'minutos_de_run_cancelados_pr': round(sum(cancelados), 1), 'runs_pr_cancelados': len(cancelados),
        'workflows_por_push_a_main': {'pushes': len(push_main),
                                      'mediana': mediana([len(v) for v in push_main.values()]),
                                      'max': max((len(v) for v in push_main.values()), default=0)},
        'runs_pr_saltados_por_plan': {k.split('/')[-1]: {'runs': len(v), 'saltados': sum(v)}
                                      for k, v in sorted(saltado.items())},
        'main_rojo_tramos': [{'desde': a.isoformat(), 'hasta': b.isoformat() if b else None, 'run': rid,
                              'min': round(minutos(a, b or t(datos['generado'])), 1)} for a, b, rid in tramos],
    }
    return {'meta': {'generado': datos.get('generado'), 'repo': datos.get('repo'), 'dias': dias,
                     'desde': datos.get('desde'), 'requeridos': sorted(requeridos)},
            'resumen': resumen, 'causas': causas, 'camino_critico': criticos, 'espera_por_job': espera_por_job,
            'prs': prs}


# ------------------------------------------------------------------------------------------------------ inventario
def _disparadores(on) -> dict:
    """`on:` normalizado: {evento: {ramas, rutas, tipos, cron}}; PyYAML lee la clave `on` como True."""
    if isinstance(on, str):
        return {on: {}}
    if isinstance(on, list):
        return {e: {} for e in on}
    out = {}
    for ev, cfg in (on or {}).items():
        cfg = cfg if isinstance(cfg, dict) else {}
        d = {k: cfg[k] for k in ('branches', 'paths', 'paths-ignore', 'types') if k in cfg}
        if ev == 'schedule':
            d = {'cron': [c.get('cron') for c in (cfg if isinstance(cfg, list) else on[ev]) if isinstance(c, dict)]}
        out[str(ev)] = d
    return out


def inventario(datos: dict, analisis: dict, raiz: Path = RAIZ, vigilados: set[str] | None = None) -> list[dict]:
    """Un registro por workflow: disparadores, jobs, duración y espera medianas, obligatorio y marcas."""
    import yaml
    requeridos = set(datos.get('requeridos') or [])
    runs = datos['runs']
    por_ruta: dict[str, list[dict]] = {}
    for r in runs:
        por_ruta.setdefault(r.get('ruta'), []).append(r)
    trabajos_por_ruta: dict[str, list[dict]] = {}
    for r in runs:
        for j in datos['jobs'].get(str(r['id']), []):
            trabajos_por_ruta.setdefault(r.get('ruta'), []).append(j)
    salida = []
    for f in sorted((raiz / '.github' / 'workflows').glob('*.yml')):
        rel = f'.github/workflows/{f.name}'
        try:
            y = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        except yaml.YAMLError:
            y = {}
        on = y.get('on', y.get(True))
        disp = _disparadores(on)
        yjobs = y.get('jobs') or {}
        nombres_yaml = {(j.get('name') if isinstance(j, dict) and j.get('name') else k) for k, j in yjobs.items()}
        rs = por_ruta.get(rel, [])
        js = trabajos_por_ruta.get(rel, [])
        nombres_obs = {j['nombre'] for j in js}
        obligatorio = sorted((nombres_yaml | nombres_obs) & requeridos)
        durs = [minutos(t(r['inicio']), t(r['fin'])) for r in rs
                if r.get('conclusion') == 'success' and r.get('inicio') and r.get('fin')]
        esperas = [minutos(t(j['creado']), t(j['inicio'])) for j in js if j.get('inicio') and j.get('creado')]
        dur_job = {}
        for j in js:
            if j.get('inicio') and j.get('fin') and j.get('conclusion') != 'cancelled':
                dur_job.setdefault(j['nombre'], []).append((t(j['fin']) - t(j['inicio'])).total_seconds())
        cortos = sorted(n for n, v in dur_job.items() if statistics.median(v) < CORTO_S)
        pr_runs = [r for r in rs if r.get('evento') == 'pull_request']
        main_runs = sorted((r for r in rs if r.get('rama') == 'main' and r.get('evento') in ('push', 'schedule', 'workflow_dispatch')
                            and r.get('conclusion') in ROJOS + ('success',)), key=lambda r: r['creado'])
        racha, desde, ultimo_ok = 0, None, None
        for r in main_runs:
            if r['conclusion'] in ROJOS:
                racha += 1
                desde = desde or r['creado']
            else:
                racha, desde, ultimo_ok = 0, None, r['creado']
        pr_cfg = disp.get('pull_request')
        marcas = []
        if pr_cfg is not None and not obligatorio:
            marcas.append('pr_no_obligatorio' + ('_sin_paths' if not (pr_cfg.get('paths') or pr_cfg.get('paths-ignore')) else '_con_paths'))
        if pr_cfg is not None and 'push' in disp and any('main' in (disp['push'].get('branches') or ['main'])
                                                         for _ in [0]):
            marcas.append('duplicado_pr_y_main')
        if racha >= 2:
            marcas.append('rojo_en_main')
        salida.append({
            'archivo': rel, 'nombre': y.get('name') or f.stem, 'disparadores': disp,
            'jobs_yaml': {k: {'name': (j or {}).get('name'), 'needs': (j or {}).get('needs')} for k, j in yjobs.items()},
            'obligatorio': bool(obligatorio), 'checks_obligatorios': obligatorio,
            'runs_ventana': len(rs), 'runs_pr': len(pr_runs), 'runs_main': len(main_runs),
            'duracion_mediana_min': mediana(durs), 'espera_runner_mediana_min': mediana(esperas),
            'jobs_muestreados': len(js), 'jobs_cortos_90s': cortos,
            'rojo_main_racha': racha, 'rojo_main_desde': desde, 'ultimo_verde_main': ultimo_ok,
            'vigilado': (rel in vigilados or y.get('name') in vigilados) if vigilados is not None else None,
            'marcas': marcas})
    return salida


# --------------------------------------------------------------------------------------------------------- markdown
def markdown(analisis: dict, inv: list[dict] | None = None, tope: int = 10) -> str:
    r, m = analisis['resumen'], analisis['meta']
    L = [f'# Tiempos de CI de las PR fusionadas ({m["dias"]} días hasta {str(m["generado"])[:16]} UTC)', '']
    u, pq = r['ultimo_push_a_fusion_min'], r['pequenas_ultimo_push_a_fusion_min']
    L += [f'- {r["prs"]} PR fusionadas ({r["prs_pequenas"]} pequeñas: ≤ 10 ficheros, ≤ 300 líneas, sin bots).',
          f'- Último push → fusión: mediana {u["mediana"]} min, p90 {u["p90"]}, máx {u["max"]}. '
          f'Pequeñas: mediana {pq["mediana"]}, p90 {pq["p90"]}.',
          f'- Desde que la PR estaba lista: mediana {r["ciclo_desde_listo_min"]["mediana"]} min, '
          f'p90 {r["ciclo_desde_listo_min"]["p90"]}.',
          f'- Pushes por PR: mediana {r["pushes_por_pr"]["mediana"]}, máx {r["pushes_por_pr"]["max"]}. '
          f'Último push: {r["workflows_ultimo_push"]["mediana"]} workflows y {r["jobs_ultimo_push"]["mediana"]} jobs '
          f'(mediana; p90 {r["workflows_ultimo_push"]["p90"]} y {r["jobs_ultimo_push"]["p90"]}).',
          f'- Todos los pushes: {r["runs_total_pushes"]} runs, {r["jobs_total_pushes_estimados"]} jobs (estimado), '
          f'{r["runs_cancelados_en_pushes"]} runs cancelados; {r["prs_con_rerun"]} PR con rerun.', '',
          f'## Top {tope} causas (minutos de espera de las PR, no de runner)', '',
          '| # | Causa | Min total | Min/día | PR | Mediana/PR | Ejemplos (PR, min, run) |',
          '|---|---|---|---|---|---|---|']
    for i, c in enumerate(analisis['causas'][:tope], 1):
        ej = '; '.join(f'#{e["pr"]} {e["minutos"]} min' + (f' run {e["run"]}' if e['run'] else '') for e in c['ejemplos'])
        L.append(f'| {i} | {c["descripcion"]} | {c["minutos_total"]} | {c["minutos_por_dia"]} | '
                 f'{c["prs_afectadas"]} | {c["mediana_por_pr_afectada"]} | {ej} |')
    L += ['', '## Último check en ponerse verde (camino crítico)', '', '| Check | Veces | Niveles (mediana) | Ejemplos |',
          '|---|---|---|---|']
    for e in analisis['camino_critico'][:8]:
        L.append(f'| {e["check"]} | {e["veces"]} | {e["niveles_medianos"]} | '
                 + ', '.join(f'#{x["pr"]} run {x["run"]}' for x in e['prs']) + ' |')
    L += ['', '## Espera de runner por job (cadenas críticas)', '', '| Job | Veces | Mediana min | p90 | Min total |',
          '|---|---|---|---|---|']
    L += [f'| {e["job"]} | {e["veces"]} | {e["mediana"]} | {e["p90"]} | {e["minutos_total"]} |'
          for e in analisis.get('espera_por_job', [])[:10]]
    if r['main_rojo_tramos']:
        L += ['', '## Tramos con main en rojo («Contratos en main tras fusionar»)', '']
        L += [f'- {x["desde"][:16]} → {(x["hasta"] or "sigue")[:16]} ({x["min"]} min), run {x["run"]}'
              for x in r['main_rojo_tramos']]
    if inv:
        L += ['', '## Inventario de workflows', '',
              '| Workflow | Disparadores | Obligatorio | Runs PR/main | Dur. mediana | Espera mediana | Marcas |',
              '|---|---|---|---|---|---|---|']
        for w in inv:
            L.append(f'| {w["archivo"].split("/")[-1]} | {", ".join(sorted(w["disparadores"]))} | '
                     f'{"sí" if w["obligatorio"] else "no"} | {w["runs_pr"]}/{w["runs_main"]} | '
                     f'{w["duracion_mediana_min"]} | {w["espera_runner_mediana_min"]} | {", ".join(w["marcas"])} |')
    return '\n'.join(L) + '\n'


def _disp_corto(disp: dict) -> str:
    partes = []
    for ev, cfg in disp.items():
        extra = []
        if cfg.get('branches'):
            extra.append(','.join(cfg['branches']))
        if cfg.get('paths') or cfg.get('paths-ignore'):
            extra.append('paths')
        if cfg.get('cron'):
            extra.append(f'{len(cfg["cron"])} cron')
        partes.append(ev.replace('workflow_dispatch', 'manual').replace('workflow_call', 'llamado')
                      + (f'[{"; ".join(extra)}]' if extra else ''))
    return ', '.join(partes)


def markdown_inventario(inv: list[dict]) -> str:
    """Tabla del inventario de workflows (una fila por workflow)."""
    def n(x):
        return 'n/m' if x is None else x
    L = ['| Workflow | Disparadores | Jobs (YAML) | Oblig. | Runs PR / main | Dur. med. min | Espera med. min | '
         'Jobs < 90 s | Rojo en main | Marcas |', '|---|---|---|---|---|---|---|---|---|---|']
    for w in inv:
        rojo = f'{w["rojo_main_racha"]} runs desde {w["rojo_main_desde"][:10]}' if w['rojo_main_racha'] else ''
        L.append(f'| {w["archivo"].split("/")[-1]} | {_disp_corto(w["disparadores"])} | {len(w["jobs_yaml"])} | '
                 f'{"sí" if w["obligatorio"] else "no"} | {w["runs_pr"]} / {w["runs_main"]} | '
                 f'{n(w["duracion_mediana_min"])} | {n(w["espera_runner_mediana_min"])} | '
                 f'{len(w["jobs_cortos_90s"]) or ""} | {rojo} | {", ".join(w["marcas"])} |')
    return '\n'.join(L) + '\n'


def _ruta_segura(valor: str) -> Path:
    """Ruta de un argumento de CLI: se resuelve y debe quedar dentro del repo o de la carpeta temporal (patrón de #2455)."""
    ruta = (RAIZ / valor).resolve()  # una ruta absoluta sustituye a RAIZ; se valida abajo
    for base in (RAIZ.resolve(), Path(tempfile.gettempdir()).resolve()):
        if ruta.is_relative_to(base):
            return ruta
    raise SystemExit(f'ruta fuera del repo ({RAIZ}) y de la carpeta temporal: {valor}')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dias', type=int, default=7)
    ap.add_argument('--json', help='fichero de salida del análisis (- = stdout)')
    ap.add_argument('--md', help='resumen markdown (- = stdout)')
    ap.add_argument('--datos', help='guarda aquí lo recogido de la API')
    ap.add_argument('--desde-datos', help='analiza este fichero en vez de llamar a la API')
    ap.add_argument('--inventario', action='store_true', help='añade el inventario de workflows')
    ap.add_argument('--compacto', action='store_true', help='en el JSON, sin el detalle por push ni por nivel de cada PR')
    ap.add_argument('--md-inventario', help='tabla markdown del inventario (- = stdout); implica --inventario')
    a = ap.parse_args(argv)
    if a.desde_datos:
        datos = json.loads(_ruta_segura(a.desde_datos).read_text(encoding='utf-8'))
    else:
        datos = recolectar(a.dias)
        if a.datos:
            _ruta_segura(a.datos).write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
    analisis = analizar(datos)
    inv = inventario(datos, analisis) if (a.inventario or a.md_inventario) else None
    if inv is not None:
        analisis['inventario'] = inv
    if a.compacto:
        for p in analisis['prs']:
            p.pop('por_push', None)
            p.pop('esperas_nivel', None)
    if a.json:
        txt = json.dumps(analisis, ensure_ascii=False, indent=1)
        sys.stdout.write(txt + '\n') if a.json == '-' else _ruta_segura(a.json).write_text(txt + '\n', encoding='utf-8')
    if a.md_inventario:
        txt = markdown_inventario(inv)
        sys.stdout.write(txt) if a.md_inventario == '-' else _ruta_segura(a.md_inventario).write_text(txt, encoding='utf-8')
    if a.md:
        txt = markdown(analisis, inv if a.inventario else None)
        sys.stdout.write(txt) if a.md == '-' else _ruta_segura(a.md).write_text(txt, encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
