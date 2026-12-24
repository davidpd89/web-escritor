#!/usr/bin/env python3
"""Reanuda la PR de datos roja en cuanto main-contratos vuelve a verde (hueco 1 del 17/12, .ci/cargas-2407-2399).

Una PR de datos que cae en la puerta por un rojo de main (no de sus datos) quedaba esperando a la carga de la noche
siguiente: `resume_pending` solo corre dentro de una carga y el reloj no carga de día. El 17/12 #2407 esperó de 06:00
a 01:17 con main ya arreglado. Lo lanza el job `reintentar-carga` de main-contratos.yml tras un verde y despacha
reading-catalogue-sync.yml con motivo=reintento solo si:

  1. este verde sigue a un rojo: el intento anterior de esta misma ejecución (la autorreparación relanza el rojo) o, si
     es el primero, la última ejecución terminada anterior en main (sin contar canceladas ni omitidas) fue failure;
  2. hay una PR de lote propio (OWN_BATCH) abierta con algún contexto obligatorio en failure/error en su cabeza;
     o, sin ella, la última carga de esta noche paró por main rojo antes de abrir su PR (24/12, 51543633601);
  3. no hay otra carga en cola ni en curso;
  4. el libro de la noche (`noche.py main-verde`) no la reintentó ya con esa cabeza y ese verde de main, ni tiene otro
     despacho pendiente ni la noche agotada. Él anota el pendiente que deja cargar a la carga despachada de día.

Sin bucles: cada verde tras un rojo despacha como mucho una vez por cabeza de PR. Falla cerrado: ante cualquier duda
(gh caído, listados ilegibles) no despacha; la noche siguiente sigue reanudándola como siempre.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

AQUI = Path(__file__).resolve().parent
FLUJO_MAIN = 'main-contratos.yml'
FLUJO_CARGA = 'reading-catalogue-sync.yml'
# Mismo patrón que refresh-reading-catalogue.OWN_BATCH (los lotes de la carga, no textos ni otras automatizaciones).
OWN_BATCH = re.compile(r'automation/reading-catalogue-\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+')
ACTIVOS = {'queued', 'in_progress', 'waiting', 'pending', 'requested'}
INTERRUMPIDA = 'publicación interrumpida'  # publish-radar-refresh.INTERRUMPIDA: no es un rojo
SIN_PR = 'sin-pr'  # = noche.SIN_PR: la carga paró por main rojo antes de abrir su PR de datos
NO_CUENTAN = {'cancelled', 'skipped', 'stale', None, ''}


def gh(*args):
    return subprocess.run(['gh', *args], capture_output=True, text=True, check=True, timeout=120).stdout


def contextos_obligatorios():
    """Los de REQUIRED_JOBS del publicador: la misma lista que exige el ruleset (comprobar_ruleset)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('publication', AQUI / 'publish-radar-refresh.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.required_contexts()


def tras_rojo(gh, repo, run_id, intento):
    """True si este verde de main-contratos sigue a un rojo."""
    if intento > 1:
        previo = json.loads(gh('api', f'repos/{repo}/actions/runs/{run_id}/attempts/{intento - 1}'))
        return previo.get('conclusion') == 'failure'
    runs = gh_listas.ultimas(gh, 'run', 'list', '--workflow', FLUJO_MAIN, '--branch', 'main',
                           '--json', 'databaseId,status,conclusion', n=30)
    anteriores = sorted((r for r in runs if r['databaseId'] < run_id and r.get('status') == 'completed'
                         and r.get('conclusion') not in NO_CUENTAN), key=lambda r: r['databaseId'], reverse=True)
    return bool(anteriores) and anteriores[0]['conclusion'] == 'failure'


def carga_activa(gh):
    runs = gh_listas.ultimas(gh, 'run', 'list', '--workflow', FLUJO_CARGA, '--json', 'databaseId,status', n=30)
    return [r['databaseId'] for r in runs if r.get('status') in ACTIVOS]


def pr_roja(gh, repo, obligatorios):
    """(número, cabeza, contextos rojos) de la PR de lote propio abierta con un obligatorio en failure/error, o None."""
    prs = gh_listas.lista(gh, 'pr', 'list', '--state', 'open', '--base', 'main',
                          '--json', 'number,headRefName,headRefOid', tope=100)
    for pr in sorted(prs, key=lambda p: p['number']):
        if not OWN_BATCH.fullmatch(pr['headRefName']):
            continue
        sha = pr['headRefOid']
        estados = json.loads(gh('api', '--paginate', '--slurp', f'repos/{repo}/commits/{sha}/status?per_page=100'))
        malos = {s['context'] for pagina in estados for s in pagina.get('statuses', [])
                 if s.get('state') in ('failure', 'error') and s.get('context') in obligatorios
                 and s.get('description') != INTERRUMPIDA}
        checks = json.loads(gh('api', '--paginate', '--slurp', f'repos/{repo}/commits/{sha}/check-runs?per_page=100'))
        malos |= {c['name'] for pagina in checks for c in pagina.get('check_runs', [])
                  if c.get('conclusion') in ('failure', 'timed_out') and c.get('name') in obligatorios}
        if malos:
            return pr['number'], sha, sorted(malos)
    return None


def anotar(cabeza, main):
    """`noche.py main-verde`: 0 si toca (y el pendiente quedó anotado)."""
    return subprocess.run([sys.executable, str(AQUI / 'noche.py'), 'main-verde', '--cabeza', cabeza, '--main', main],
                          timeout=300).returncode


def despachar():
    subprocess.run(['bash', str(AQUI / 'despachar_carga.sh'), 'reintento'], check=True, timeout=300)


def decidir(gh, entorno, obligatorios, anotar=anotar, despachar=despachar, imprimir=print):
    repo, main = entorno['GITHUB_REPOSITORY'], entorno['GITHUB_SHA']
    run_id, intento = int(entorno['GITHUB_RUN_ID']), int(entorno.get('GITHUB_RUN_ATTEMPT') or 1)
    try:
        if not tras_rojo(gh, repo, run_id, intento):
            imprimir('Main verde sin rojo previo: nada que reanudar.')
            return 'sin_rojo'
        roja = pr_roja(gh, repo, obligatorios)
        activas = carga_activa(gh)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, KeyError) as error:
        imprimir(f'::warning::No se pudo decidir el reintento por main verde ({error}); lo reanuda la noche.')
        return 'error'
    if roja is None:
        # 24/12 (51543633601): la carga paró por main rojo ANTES de abrir su PR de datos; sin PR roja no se reanudaba
        # y esperaba a la noche con main ya verde. El libro dice si la última carga de esta noche paró así.
        if activas:
            imprimir('Main volvió a verde sin PR de datos roja y hay una carga activa: nada que reanudar.')
            return 'sin_pr'
        if anotar(SIN_PR, main) != 0:
            imprimir('Main volvió a verde y no hay PR de datos propia con obligatorios en rojo.')
            return 'sin_pr'
        despachar()
        imprimir(f'Reintento despachado: main volvió a verde ({main[:12]}) y la última carga había parado por main rojo.')
        return 'despachado_sin_pr'
    numero, cabeza, malos = roja
    if activas:
        imprimir(f'PR #{numero} roja ({", ".join(malos)}), pero hay una carga activa ({activas[0]}): ella la reanuda.')
        return 'carga_activa'
    if anotar(cabeza, main) != 0:
        return 'libro'
    despachar()
    imprimir(f'Reintento despachado: main volvió a verde ({main[:12]}) y #{numero} sigue roja ({", ".join(malos)}).')
    return 'despachado'


def main():
    resultado = decidir(gh, os.environ, contextos_obligatorios())
    destino = os.environ.get('GITHUB_STEP_SUMMARY')
    if destino:
        with open(destino, 'a', encoding='utf-8') as fh:
            fh.write(f'Reintento por main verde: {resultado}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
