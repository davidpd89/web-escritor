#!/usr/bin/env python3
"""Despliegue pendiente: despacha Deploy Pages cuando main va por delante de lo desplegado, y mide cuánto tarda.

Problema (26/12): el cron de Deploy Pages (17,47) se pierde con Actions saturado y el push a main no despliega
(23/12, sin despliegue por push: 58 pushes al día). Una PR fusionada tardaba horas en verse; se despachaba a mano.

`despachar` (lo corre .github/workflows/despliegue-pendiente.yml en cada push a main y cada 10 min):
  - main ya desplegado, o con un despliegue de esa misma punta en cola o en marcha: nada;
  - desde lo desplegado solo cambian rutas que no se publican (.ci/, tests/, docs/, workflows ajenos al despliegue,
    .md de la raíz): nada;
  - la punta de main ya tuvo un despliegue fallido: nada (sin bucle de fallos; lo reintenta el commit siguiente);
  - si no, `gh workflow run deploy-pages.yml --ref main -f before_sha=<último desplegado>` y espera a ver el run
    (así el siguiente disparo, en el mismo grupo de concurrencia, ya lo ve en vuelo y no despacha otro).
Agrupa fusiones seguidas sin esperas: el job `build` de Deploy Pages tiene concurrencia sin cancelar (uno en marcha y
el pendiente más nuevo; un despacho nuevo sustituye al pendiente), así que todo lo fusionado mientras corre un
despliegue (~15 min) sale en el siguiente, nunca dos a la vez ni uno por fusión.

`medir --dias 7`: para cada commit de main (primer padre) que cambia lo publicado, minutos desde la fusión (fecha del
commit) hasta que acaba el primer despliegue con éxito que lo contiene (updated_at del run); mediana, p90 y máximo.
Usa el git local (origin/main) y una lista paginada de runs con éxito: ninguna llamada por run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402
import git_estado  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = 'deploy-pages.yml'
EN_VUELO = {'queued', 'in_progress', 'waiting', 'pending', 'requested'}
# Rutas que no cambian lo publicado. Ante la duda se despliega: scripts/, .github/actions/ y config/ sí cuentan.
NO_PUBLICA = ('.ci/', 'tests/', 'docs/', '.claude/', '.worktrees/', '.github/ISSUE_TEMPLATE/')
WORKFLOWS_QUE_PUBLICAN = {'.github/workflows/deploy-pages.yml'}


def cambia_lo_publicado(rutas) -> bool:
    """True si alguna ruta puede cambiar la web publicada."""
    for r in rutas:
        if r.startswith(NO_PUBLICA):
            continue
        if r.startswith('.github/workflows/') and r not in WORKFLOWS_QUE_PUBLICAN:
            continue
        if '/' not in r and r.lower().endswith('.md'):
            continue
        return True
    return False


def decidir(main_sha: str, exito_sha: str | None, runs: list[dict], rutas: list[str] | None) -> tuple[bool, str]:
    """(despachar, motivo). `runs`: recientes de Deploy Pages {headSha, status, conclusion}; `rutas`: cambiadas desde
    lo desplegado (None si no se pudo calcular: se despliega)."""
    if exito_sha == main_sha:
        return False, f'main {main_sha[:7]} ya desplegado'
    if any(r.get('headSha') == main_sha and r.get('status') in EN_VUELO for r in runs):
        return False, f'main {main_sha[:7]} con despliegue en cola o en marcha'
    if exito_sha and rutas is not None and not cambia_lo_publicado(rutas):
        return False, f'main {main_sha[:7]}: desde {exito_sha[:7]} no cambia nada publicado'
    propios = [r for r in runs if r.get('headSha') == main_sha and r.get('status') == 'completed']
    if propios and propios[0].get('conclusion') == 'failure':
        return False, f'main {main_sha[:7]}: su despliegue falló; lo reintenta el commit siguiente'
    return True, f'main {main_sha[:7]} por delante de {(exito_sha or "nada")[:7]}: se despacha {WORKFLOW}'


def _gh(*args) -> str:
    r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        raise RuntimeError(f'gh {" ".join(args[:3])}: {(r.stderr or "").strip()[:300]}')
    return r.stdout


def _git(*args) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def rutas_entre(desde: str | None, hasta: str) -> list[str] | None:
    """Rutas cambiadas de `desde` a `hasta` (None si `desde` no es ancestro o git no lo tiene)."""
    if not desde:
        return None
    if subprocess.run(['git', 'merge-base', '--is-ancestor', desde, hasta], cwd=ROOT,
                      capture_output=True).returncode != 0:
        return None
    return git_estado.nombres(ROOT, 'diff', '--name-only', desde, hasta, check=False)


def _runs(repo: str, gh=_gh) -> tuple[str | None, list[dict]]:
    exitos = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', WORKFLOW, '-b', 'main', '-s', 'success',
                               '--json', 'headSha', n=1)
    # Ventana: lo que está en vuelo o acaba de terminar siempre cae en los 20 más recientes.
    recientes = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', WORKFLOW,
                                  '--json', 'headSha,status,conclusion,databaseId', n=20)
    return (exitos[0]['headSha'] if exitos else None), recientes


def despachar(repo: str, main_sha: str, simular: bool = False, gh=_gh) -> int:
    exito, recientes = _runs(repo, gh)
    seguir, motivo = decidir(main_sha, exito, recientes, rutas_entre(exito, main_sha))
    print(motivo)
    if not seguir or simular:
        return 0
    args = ['workflow', 'run', WORKFLOW, '-R', repo, '--ref', 'main']
    if exito:
        args += ['-f', f'before_sha={exito}']
    gh(*args)
    for _ in range(12):  # hasta 2 min: el run aparece en segundos
        time.sleep(10)
        _, recientes = _runs(repo, gh)
        if any(r.get('headSha') == main_sha and r.get('status') in EN_VUELO for r in recientes):
            print(f'despliegue de {main_sha[:7]} en cola')
            return 0
    print(f'::warning::despachado {WORKFLOW} para {main_sha[:7]}, pero el run no aparece aún')
    return 0


# --- Medida ---------------------------------------------------------------------------------------------------

def percentil(valores: list[float], p: float) -> float:
    """Percentil por rango más cercano (p en 0..100)."""
    orden = sorted(valores)
    return orden[max(0, math.ceil(p / 100 * len(orden)) - 1)]


def latencias(commits: list[dict], despliegues: list[dict], ahora: dt.datetime) -> dict:
    """commits: main por primer padre, de antiguo a nuevo, {sha, fecha, publica}; despliegues: runs con éxito
    {headSha, fin}. Un commit se publica con el primer despliegue que termina después de él y cuya punta está en
    su misma posición o más adelante de main."""
    pos = {c['sha']: i for i, c in enumerate(commits)}
    desps = sorted((d for d in despliegues if d['headSha'] in pos), key=lambda d: d['fin'])
    medidas, pendientes = [], []
    for i, c in enumerate(commits):
        if not c['publica']:
            continue
        fin = next((d['fin'] for d in desps if pos[d['headSha']] >= i and d['fin'] >= c['fecha']), None)
        if fin is None:
            pendientes.append({'sha': c['sha'][:9], 'min': round((ahora - c['fecha']).total_seconds() / 60)})
        else:
            medidas.append({'sha': c['sha'][:9], 'min': round((fin - c['fecha']).total_seconds() / 60, 1)})
    mins = [m['min'] for m in medidas]
    resumen = {'commits_que_publican': len(medidas) + len(pendientes), 'desplegados': len(medidas),
               'sin_desplegar': pendientes}
    if mins:
        resumen.update(mediana_min=percentil(mins, 50), p90_min=percentil(mins, 90), max_min=max(mins),
                       peor=max(medidas, key=lambda m: m['min'])['sha'],
                       mas_de_60_min=sum(m > 60 for m in mins))
    return resumen


def _fecha(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def medir(repo: str, dias: int, rama: str = 'origin/main') -> dict:
    ahora = dt.datetime.now(dt.timezone.utc)
    desde = ahora - dt.timedelta(days=dias)
    linea = _git('log', '--first-parent', '--reverse', '--format=%H %cI', f'--since={desde.isoformat()}', rama)
    commits = []
    for fila in linea.splitlines():
        sha, fecha = fila.split(' ', 1)
        rutas = git_estado.nombres(ROOT, 'diff-tree', '-r', '--name-only', '--no-commit-id', '-m',
                                   '--first-parent', sha)
        commits.append({'sha': sha, 'fecha': _fecha(fecha), 'publica': cambia_lo_publicado(rutas or [])})
    creado = (desde - dt.timedelta(days=1)).date().isoformat()
    runs = gh_listas.rest_todas(gh_listas.medir_api, f'repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main'
                                f'&status=success&created=%3E%3D{creado}', 'workflow_runs')
    despliegues = [{'headSha': r['head_sha'], 'fin': _fecha(r['updated_at'])} for r in runs]
    resumen = latencias(commits, despliegues, ahora)
    resumen.update(dias=dias, commits_main=len(commits), despliegues_con_exito=len(despliegues))
    return resumen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    d = sub.add_parser('despachar')
    d.add_argument('--repo', required=True)
    d.add_argument('--main-sha', default=None, help='por defecto, HEAD del checkout')
    d.add_argument('--simular', action='store_true', help='solo dice qué haría')
    m = sub.add_parser('medir')
    m.add_argument('--repo', default='davidpd89/web-escritor')
    m.add_argument('--dias', type=int, default=7)
    m.add_argument('--rama', default='origin/main')
    a = ap.parse_args(argv)
    if a.orden == 'despachar':
        return despachar(a.repo, a.main_sha or _git('rev-parse', 'HEAD'), a.simular)
    print(json.dumps(medir(a.repo, a.dias, a.rama), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
