"""Cancela los runs en cola o en curso de una PR cuyo commit ya no es la cabeza de su rama.

`cancel-in-progress` no basta (03/12): con la cola llena, el run del commit viejo sigue «queued» y el del nuevo
espera «pending» detrás de él en el mismo grupo; se vieron 3-6 por hora ocupando runners. Y `gh run cancel` no saca
de la cola un run que no ha arrancado (sigue «queued»): se aplica force-cancel de la API. Lo corre la tarea local
horaria (night-autorepair.cmd), sin gastar un runner de Actions. Nunca toca main ni ramas que nunca tuvieron PR.

04/12: los runs de una rama cuya PR ya se cerró o fusionó (y sin otra abierta) tampoco sirven y seguían ocupando
runners delante de la carga nocturna (p. ej. la puerta de #1775 cerrada). Se cancelan si los lanzó un push o la PR;
un `workflow_dispatch` a mano sobre esa rama (ensayo dry_run) se respeta.

Uso: python scripts/cancelar_obsoletos.py [--aplicar]   (sin --aplicar solo lista)
"""
import json
import subprocess
import sys

REPO = 'davidpd89/web-escritor'
ESTADOS = ('queued', 'in_progress', 'waiting', 'pending')


def gh(*args):
    salida = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=False).stdout
    return json.loads(salida or 'null') or []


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


def orden_cancelar(run):
    # También en curso: un gate en espera desde hacía 2 h siguió «in_progress» tras gh run cancel (03/12). El commit
    # ya está superado, así que no hay pasos de limpieza que merezca la pena esperar.
    return ['gh', 'api', '-X', 'POST', f"repos/{REPO}/actions/runs/{run['databaseId']}/force-cancel"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cabezas = {p['headRefName']: p['headRefOid'] for p in gh(
        'pr', 'list', '-R', REPO, '--state', 'open', '-L', '200', '--json', 'headRefName,headRefOid')}
    cerradas = {p['headRefName'] for p in gh(
        'pr', 'list', '-R', REPO, '--state', 'closed', '-L', '300', '--json', 'headRefName')}
    runs = []
    for estado in ESTADOS:
        runs += gh('run', 'list', '-R', REPO, '--status', estado, '-L', '300',
                   '--json', 'databaseId,headBranch,headSha,workflowName,status,event')
    viejos = superados(cabezas, runs)
    sueltos = huerfanos(cabezas, cerradas, runs)
    print(f'{len(runs)} activos, {len(viejos)} de commits superados, {len(sueltos)} de PR cerradas')
    viejos += sueltos
    for r in viejos:
        print(f"  {r['databaseId']} {r['headBranch'][:40]} {r['workflowName'][:40]}")
        if '--aplicar' in argv:
            subprocess.run(orden_cancelar(r), capture_output=True, check=False)
    return 0


if __name__ == '__main__':
    sys.exit(main())
