"""IndexNow: la web «antes» es el artefacto del último despliegue en verde, no una reconstrucción (23/12/2026).

El job `indexnow` de deploy-pages.yml reconstruía la web de BEFORE_SHA (worktree + materializar + build-public-dist):
13-23 min por despliegue, ~300 min de runner al día (.ci/optimizar-actions-2026-12-23.md). El último despliegue en
verde ya dejó lo que se publicó: `sitio-publicado` (sitio.tar.zst) y `indexnow-registro-despues` (el registro
regenerado). Descargarlos tarda segundos y además compara con lo publicado de verdad: con los despliegues
coalescidos (un activo y un pendiente), BEFORE_SHA solía ser un commit cuyo despliegue se canceló y sus cambios no se
avisaban nunca.

Sin run anterior válido (artefactos caducados, API caída, SHA que no es ancestro), escribe hay=false y el paso
reconstruye como antes. Nunca falla: IndexNow no puede impedir el despliegue.

Uso: GH_TOKEN, GITHUB_REPOSITORY y GITHUB_RUN_ID en el entorno. Deja DESTINO/dist y
DESTINO/registro/content-registry.json y escribe hay, dir, sha y run en GITHUB_OUTPUT. DESTINO es fijo (carpeta
temporal del sistema): una ruta por argumento es path traversal para Sonar (#2734; lección qa-salida-por-argumento).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

WORKFLOW = 'deploy-pages.yml'
ARTEFACTOS = ('sitio-publicado', 'indexnow-registro-despues')
DESTINO = Path(tempfile.gettempdir()) / 'indexnow-anterior'


def gh_api(ruta: str) -> dict:
    r = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    return json.loads(r.stdout or '{}')


def es_ancestro(sha: str) -> bool:
    return subprocess.run(['git', 'merge-base', '--is-ancestor', sha, 'HEAD'], capture_output=True).returncode == 0


def elegir(runs: list[dict], run_actual: int, artefactos_de, ancestro=es_ancestro) -> dict | None:
    """El despliegue en verde más reciente, anterior a este run, de un ancestro de HEAD y con los dos artefactos
    vivos. `runs` viene de la API (más reciente primero)."""
    for run in runs:
        if run.get('id') == run_actual or run.get('conclusion') != 'success' or run.get('id', 0) > run_actual:
            continue
        sha = str(run.get('head_sha') or '')
        if not sha or not ancestro(sha):
            continue
        vivos = {a.get('name') for a in artefactos_de(run['id']) if not a.get('expired')}
        if all(nombre in vivos for nombre in ARTEFACTOS):
            return run
        # El más reciente en verde sin artefactos: uno más antiguo tampoco los tendrá (caducan antes).
        return None
    return None


def _salida(**valores: str) -> None:
    ruta = os.environ.get('GITHUB_OUTPUT')
    if ruta:
        with open(ruta, 'a', encoding='utf-8') as f:
            for clave, valor in valores.items():
                f.write(f'{clave}={valor}\n')


def descargar(run_id: int, destino: Path) -> None:
    for nombre, sub in (('sitio-publicado', 'tar'), ('indexnow-registro-despues', 'registro')):
        subprocess.run(['gh', 'run', 'download', str(int(run_id)), '-n', nombre, '-D', str(destino / sub)],
                       check=True, timeout=600)
    dist = destino / 'dist'
    dist.mkdir(parents=True, exist_ok=True)
    paquete = destino / 'tar' / 'sitio.tar.zst'
    # tar del sistema: tarfile no lee zstd antes de Python 3.14. El paquete lo generó este mismo workflow en main.
    subprocess.run(['tar', '-I', 'zstd', '-xf', str(paquete), '-C', str(dist)], check=True, timeout=600)
    paquete.unlink()
    if not (destino / 'registro' / 'content-registry.json').is_file():
        raise FileNotFoundError('indexnow-registro-despues sin content-registry.json')


def main() -> None:
    """Nunca falla: sin artefacto anterior escribe hay=false y el paso siguiente reconstruye."""
    repo, run_actual = os.environ['GITHUB_REPOSITORY'], int(os.environ['GITHUB_RUN_ID'])
    try:
        # Una ventana a propósito: los artefactos caducan en un día y el elegido es el primero en verde.
        runs = gh_listas.rest_ultimas(gh_api, f'repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main&status=success',
                                      'workflow_runs', 20)
        run = elegir(runs or [], run_actual,
                     lambda rid: gh_listas.rest_todas(gh_api, f'repos/{repo}/actions/runs/{rid}/artifacts', 'artifacts'))
        if run is None:
            print('IndexNow: sin despliegue anterior con artefactos vivos; se reconstruye la web anterior.')
            _salida(hay='false')
            return
        descargar(run['id'], DESTINO)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
        print(f'::warning title=IndexNow sin artefacto anterior::{type(exc).__name__}: {exc}; se reconstruye.')
        _salida(hay='false')
        return
    print(f'IndexNow: «antes» = despliegue {run["id"]} ({run["head_sha"][:12]}).')
    _salida(hay='true', dir=str(DESTINO), sha=str(run['head_sha']), run=str(run['id']))


if __name__ == '__main__':
    main()
