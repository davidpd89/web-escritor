"""Mide Actions en una ventana (por defecto 7 días): minutos por workflow, push→gate, cola frente a ejecución.

Uso: python .ci/medir-actions-7d.py [--dias 7] [--hasta 2026-12-16T12:00:00Z] [--json salida.json]
Solo lectura (gh api). La API corta en 1000 resultados por consulta: se pide en ventanas de 3 h.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import json
import statistics
import subprocess
import sys
from pathlib import Path

REPO = 'davidpd89/web-escritor'
GATE = 'Required merge gate'


def gh_json(ruta: str):
    r = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        raise RuntimeError(r.stderr[:300])
    return json.loads(r.stdout)


def t(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def iso(d):
    return d.strftime('%Y-%m-%dT%H:%M:%SZ')


def runs_ventana(a, b):
    out, page = [], 1
    while True:
        d = gh_json(f'repos/{REPO}/actions/runs?created={iso(a)}..{iso(b)}&per_page=100&page={page}')
        out += d['workflow_runs']
        if len(d['workflow_runs']) < 100 or page >= 10:
            if d['total_count'] > 1000:
                print(f'AVISO: ventana {iso(a)} con {d["total_count"]} runs (>1000)', file=sys.stderr)
            return out
        page += 1


def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p / 100 * len(xs)))], 1)


def jobs(run_id):
    try:
        return gh_json(f'repos/{REPO}/actions/runs/{run_id}/jobs?per_page=100&filter=latest')['jobs']
    except RuntimeError:
        return []


def sin_paths(workflows_dir: Path):
    import yaml
    res = []
    for f in sorted(workflows_dir.glob('*.yml')):
        d = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        on = d.get('on', d.get(True))
        if not isinstance(on, dict):
            continue
        for ev in ('push', 'pull_request'):
            if ev in on:
                cfg = on[ev] or {}
                if not ('paths' in cfg or 'paths-ignore' in cfg):
                    res.append(f'{f.name}:{ev}')
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dias', type=float, default=7)
    ap.add_argument('--hasta')
    ap.add_argument('--json')
    ap.add_argument('--workflows', default='.github/workflows')
    a = ap.parse_args()
    hasta = t(a.hasta) if a.hasta else dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    desde = hasta - dt.timedelta(days=a.dias)
    ventanas, x = [], desde
    while x < hasta:
        y = min(x + dt.timedelta(hours=3), hasta)
        ventanas.append((x, y - dt.timedelta(seconds=1) if y < hasta else y))
        x = y
    with cf.ThreadPoolExecutor(8) as ex:
        runs = [r for lote in ex.map(lambda v: runs_ventana(*v), ventanas) for r in lote]
    runs = list({r['id']: r for r in runs}.values())
    hechos = [r for r in runs if r['status'] == 'completed']
    print(f'Ventana {iso(desde)} → {iso(hasta)}: {len(runs)} runs ({len(hechos)} completados)')

    por_wf = collections.defaultdict(lambda: {'n': 0, 'min': 0.0, 'cancel': 0, 'fail': 0, 'ev': collections.Counter()})
    for r in hechos:
        w = por_wf[r['name']]
        dur = max(0.0, (t(r['updated_at']) - t(r['run_started_at'] or r['created_at'])).total_seconds() / 60)
        w['n'] += 1
        w['min'] += dur
        w['ev'][r['event']] += 1
        w['cancel'] += r['conclusion'] == 'cancelled'
        w['fail'] += r['conclusion'] == 'failure'
    total_min = sum(w['min'] for w in por_wf.values())
    print(f'\nMinutos de reloj de run (suma, aprox. de coste): {total_min:,.0f}')
    print(f'{"workflow":45} {"runs":>5} {"min":>7} {"%":>5} {"canc":>5} {"fail":>5}  eventos')
    top = sorted(por_wf.items(), key=lambda kv: -kv[1]['min'])
    for k, w in top[:25]:
        evs = ','.join(f'{e}:{n}' for e, n in w['ev'].most_common(3))
        print(f'{k[:45]:45} {w["n"]:5} {w["min"]:7.0f} {100*w["min"]/total_min:5.1f} {w["cancel"]:5} {w["fail"]:5}  {evs}')

    # Puerta: push→veredicto, y cola frente a ejecución por job (solo runs de PR no cancelados).
    gates = [r for r in hechos if r['name'] == GATE and r['event'] == 'pull_request']
    fin = [r for r in gates if r['conclusion'] in ('success', 'failure')]
    p2g = [(t(r['updated_at']) - t(r['created_at'])).total_seconds() / 60 for r in fin]
    print(f'\nPuerta ({GATE}) en PR: {len(gates)} runs, {len(fin)} con veredicto, '
          f'{sum(r["conclusion"] == "cancelled" for r in gates)} cancelados, '
          f'{sum(r["conclusion"] == "failure" for r in gates)} rojos')
    print(f'push→veredicto min: p50={pct(p2g, 50)} p90={pct(p2g, 90)} max={pct(p2g, 100)}')
    with cf.ThreadPoolExecutor(8) as ex:
        js = list(ex.map(lambda r: jobs(r['id']), fin))
    cola, ejec, por_job = [], [], collections.defaultdict(lambda: [[], []])
    for lista in js:
        c = e = 0.0
        for j in lista:
            if not j.get('started_at') or not j.get('completed_at') or j['conclusion'] == 'skipped':
                continue
            q = max(0.0, (t(j['started_at']) - t(j['created_at'])).total_seconds() / 60)
            x = max(0.0, (t(j['completed_at']) - t(j['started_at'])).total_seconds() / 60)
            c += q
            e += x
            base = j['name'].split(' (')[0]
            por_job[base][0].append(q)
            por_job[base][1].append(x)
        if lista:
            cola.append(c)
            ejec.append(e)
    print(f'por run de la puerta (suma de jobs) — cola p50={pct(cola, 50)} p90={pct(cola, 90)} | '
          f'ejecución p50={pct(ejec, 50)} p90={pct(ejec, 90)}')
    print(f'{"job de la puerta":40} {"n":>4} {"cola50":>7} {"cola90":>7} {"ejec50":>7} {"ejec90":>7}')
    for k, (q, x) in sorted(por_job.items(), key=lambda kv: -sum(kv[1][1])):
        print(f'{k[:40]:40} {len(x):4} {pct(q, 50):7} {pct(q, 90):7} {pct(x, 50):7} {pct(x, 90):7}')

    sp = sin_paths(Path(a.workflows))
    print(f'\nDisparadores push/pull_request sin paths ni paths-ignore: {len(sp)}')
    for s in sp:
        print('  ', s)

    if a.json:
        Path(a.json).write_text(json.dumps({
            'desde': iso(desde), 'hasta': iso(hasta), 'runs': len(runs), 'total_min': round(total_min),
            'por_workflow': {k: {**{kk: vv for kk, vv in w.items() if kk != 'ev'}, 'ev': dict(w['ev'])} for k, w in top},
            'puerta': {'runs': len(gates), 'p2g_p50': pct(p2g, 50), 'p2g_p90': pct(p2g, 90),
                       'cola_p50': pct(cola, 50), 'cola_p90': pct(cola, 90),
                       'ejec_p50': pct(ejec, 50), 'ejec_p90': pct(ejec, 90),
                       'jobs': {k: {'n': len(x), 'cola50': pct(q, 50), 'cola90': pct(q, 90),
                                    'ejec50': pct(x, 50), 'ejec90': pct(x, 90)} for k, (q, x) in por_job.items()}},
            'sin_paths': sp,
        }, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
