"""Cancela los runs en cola o en curso de una PR cuyo commit ya no es la cabeza de su rama.

`cancel-in-progress` no basta (03/12): con la cola llena, el run del commit viejo sigue «queued» y el del nuevo
espera «pending» detrás de él en el mismo grupo; se vieron 3-6 por hora ocupando runners. Y `gh run cancel` no saca
de la cola un run que no ha arrancado (sigue «queued»): se aplica force-cancel de la API. Lo corre la tarea local
horaria (night-autorepair.cmd), sin gastar un runner de Actions. Nunca toca main ni ramas que nunca tuvieron PR.

04/12: los runs de una rama cuya PR ya se cerró o fusionó (y sin otra abierta) tampoco sirven y seguían ocupando
runners delante de la carga nocturna (p. ej. la puerta de #1775 cerrada). Se cancelan si los lanzó un push o la PR;
un `workflow_dispatch` a mano sobre esa rama (ensayo dry_run) se respeta.

04/12: jobs «in_progress» desde hacía 2 días (y uno desde el 15/11) seguían contando en las 20 plazas. Un runner
alojado corta un job a las 6 h, así que un job en curso con más de ZOMBI_HORAS ya no corre: su run se fuerza a cerrar,
sea de la rama que sea (main incluido: no hay nada vivo que proteger).

06/12 (CI-024): un gh caído o colgado no es «lista vacía». Si la lista de PR abiertas salía vacía por error y la de
cerradas no, toda rama con una PR cerrada antigua parecía huérfana y se cancelaban runs de PR vivas. Ahora cualquier
fallo de lectura aborta sin cancelar nada (rc 2) y una cancelación rechazada se cuenta (rc 1).

Uso: python scripts/cancelar_obsoletos.py [--aplicar]   (sin --aplicar solo lista)
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

REPO = 'davidpd89/web-escritor'
ESTADOS = ('queued', 'in_progress', 'waiting', 'pending')


GH_TIMEOUT = 120  # s por llamada


class GhError(RuntimeError):
    """gh falló, no respondió o devolvió algo que no es JSON: nunca se trata como lista vacía."""


def gh(*args):
    try:
        r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=False,
                           timeout=GH_TIMEOUT)
    except (subprocess.TimeoutExpired, OSError) as err:
        raise GhError(f'gh {" ".join(args[:3])}: {err}') from err
    if r.returncode:
        raise GhError(f'gh {" ".join(args[:3])}: rc {r.returncode}: {r.stderr.strip()[:200]}')
    try:
        return json.loads(r.stdout or 'null') or []
    except ValueError as err:
        raise GhError(f'gh {" ".join(args[:3])}: respuesta no JSON') from err


def superados(cabezas, runs):
    """Runs de ramas con PR abierta cuyo commit no es la cabeza actual (sin repetir ids)."""
    vistos, fuera = set(), []
    for r in runs:
        rama = r.get('headBranch')
        if rama in cabezas and rama != 'main' and r.get('headSha') != cabezas[rama] and r['databaseId'] not in vistos:
            vistos.add(r['databaseId'])
            fuera.append(r)
    return fuera


EVENTOS_DE_PR = ('push', 'pull_request', 'pull_request_target')


def huerfanos(cabezas, cerradas, runs):
    """Runs lanzados por push/PR en ramas cuya PR está cerrada o fusionada y sin otra PR abierta."""
    vistos, fuera = set(), []
    for r in runs:
        rama = r.get('headBranch')
        if (rama in cerradas and rama not in cabezas and rama != 'main' and r.get('event') in EVENTOS_DE_PR
                and r['databaseId'] not in vistos):
            vistos.add(r['databaseId'])
            fuera.append(r)
    return fuera


ZOMBI_HORAS = 6.5  # tope de GitHub para un job en runner alojado: 6 h; margen de media hora


def _fecha(texto):
    return datetime.fromisoformat(texto.replace('Z', '+00:00')) if texto else None


def zombis(runs, jobs_de, ahora=None):
    """Runs con algún job «in_progress» arrancado hace más de ZOMBI_HORAS: ya no corre, solo ocupa plaza.
    `jobs_de(id)` devuelve los jobs del run; solo se piden para runs en curso creados antes del límite."""
    ahora = ahora or datetime.now(timezone.utc)
    limite = ahora - timedelta(hours=ZOMBI_HORAS)
    vistos, fuera = set(), []
    for r in runs:
        creado = _fecha(r.get('createdAt'))
        if r.get('status') != 'in_progress' or r['databaseId'] in vistos or not creado or creado > limite:
            continue
        vistos.add(r['databaseId'])
        if any(j.get('status') == 'in_progress' and (_fecha(j.get('started_at')) or ahora) < limite
               for j in jobs_de(r['databaseId'])):
            fuera.append(r)
    return fuera


def _jobs(run_id):
    return gh_listas.rest_todas(lambda ruta: gh('api', ruta), f'repos/{REPO}/actions/runs/{run_id}/jobs', 'jobs')


def orden_cancelar(run):
    # También en curso: un gate en espera desde hacía 2 h siguió «in_progress» tras gh run cancel (03/12). El commit
    # ya está superado, así que no hay pasos de limpieza que merezca la pena esperar.
    return ['gh', 'api', '-X', 'POST', f"repos/{REPO}/actions/runs/{run['databaseId']}/force-cancel"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        viejos = a_cancelar()
    except (GhError, gh_listas.Truncada) as err:
        print(f'sin cancelar nada: no se pudo leer el estado ({err})', file=sys.stderr)
        return 2
    fallidas = 0
    for r in viejos:
        print(f"  {r['databaseId']} {r['headBranch'][:40]} {r['workflowName'][:40]}")
        if '--aplicar' in argv:
            try:
                hecho = subprocess.run(orden_cancelar(r), capture_output=True, text=True, check=False,
                                       timeout=GH_TIMEOUT)
                ok = hecho.returncode == 0 or 'completed' in (hecho.stderr or '').lower()  # ya había terminado
            except subprocess.TimeoutExpired:
                ok = False
            if not ok:
                fallidas += 1
                print(f"    NO cancelado {r['databaseId']}", file=sys.stderr)
    return 1 if fallidas else 0


def a_cancelar():
    cabezas = {p['headRefName']: p['headRefOid'] for p in gh_listas.lista(
        gh, 'pr', 'list', '-R', REPO, '--state', 'open', '--json', 'headRefName,headRefOid', tope=500)}
    # Las cerradas más recientes bastan: una rama con runs vivos se cerró hace poco (ventana a propósito).
    cerradas = {p['headRefName'] for p in gh_listas.ultimas(
        gh, 'pr', 'list', '-R', REPO, '--state', 'closed', '--json', 'headRefName', n=300)}
    runs = []
    for estado in ESTADOS:
        runs += gh_listas.lista(gh, 'run', 'list', '-R', REPO, '--status', estado,
                                '--json', 'databaseId,headBranch,headSha,workflowName,status,event,createdAt',
                                tope=1000)
    viejos = superados(cabezas, runs)
    sueltos = huerfanos(cabezas, cerradas, runs)
    muertos = [r for r in zombis(runs, _jobs) if r not in viejos and r not in sueltos]
    print(f'{len(runs)} activos, {len(viejos)} de commits superados, {len(sueltos)} de PR cerradas, '
          f'{len(muertos)} zombis')
    return viejos + sueltos + muertos


if __name__ == '__main__':
    sys.exit(main())
