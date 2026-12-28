#!/usr/bin/env python3
"""Un solo escritor para el directorio del Atlas: consulta Wikidata y publica un PR solo con artefactos generados."""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import git_estado
import ci_checks
import gh_listas
import radar_abrir_pr

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('publication', ROOT / 'scripts/publish-radar-refresh.py')
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)

BRANCH_RE = re.compile(r'automation/atlas-directory-[a-zA-Z0-9-]+')


DATOS = ('data/atlas/directory.json', 'data/atlas/visitas.json')


def allowed_path(path):
    """El directorio cambia la lista de datos, el hub, las páginas de destino (sus lugares nuevos), el mapa del
    sitio y el índice de búsqueda. Las páginas de destino faltaban: 02/11 y 09/11 falló por Dublín y Oxford."""
    if '..' in path.split('/'):
        return False
    return path in {*DATOS, 'atlas-literario/index.html', 'sitemap.xml'} or bool(
        re.fullmatch(r'pagefind/[A-Za-z0-9_./-]+', path) or re.fullmatch(r'sitemap-[a-z0-9]+(?:-[a-z0-9]+)*\.xml', path) or re.fullmatch(r'atlas-literario/[a-z0-9-]+/index\.html', path))


def command(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def revisar_visitas():
    """Quita del atlas las visitas de Viator que ya no se venden. Sin clave no se mira; un fallo no para el directorio."""
    if not os.environ.get('VIATOR_API_KEY'):
        print('Sin VIATOR_API_KEY: visitas sin revisar', flush=True)
        return
    try:  # sale con 1 cuando ha quitado alguna: no es un fallo
        subprocess.run([sys.executable, 'scripts/viator_visitas.py', '--quitar'], cwd=ROOT, check=False, timeout=900)
    except subprocess.TimeoutExpired:
        print('::warning::La revisión de visitas de Viator no terminó', flush=True)


def refresh(*, publish=False):
    # 24/12 (run 51679110718): el job materializa los generados antes de publicar y eso ya deja ficheros tocados; exigir
    # el árbol limpio impedía publicar siempre, y sin decir cuáles. Lo que ya estaba tocado no se publica ni cuenta
    # como cambio de esta ejecución.
    previos = {p for p in git_estado.rutas(ROOT) if not allowed_path(p)} if publish else set()
    if previos:
        print(f'Ya tocados antes de empezar, fuera de la PR ({len(previos)}): ' + ', '.join(sorted(previos)[:20]), flush=True)
    opened = gh_listas.lista(publication.gh, 'pr', 'list', '--state', 'open', '--base', 'main', '--json', 'headRefName')
    pending = [p['headRefName'] for p in opened if BRANCH_RE.fullmatch(p['headRefName'])]
    for branch in pending:
        info = json.loads(publication.gh('pr', 'view', branch, '--json', 'number,mergeStateStatus,author,statusCheckRollup'))
        # Detrás de main o con un check en rojo (2026-11-09: webs muertas en broken-links): conservarla bloquea cada
        # sincronización siguiente; se cierra y se regenera con los datos y el código de hoy.
        # Solo la CI propia y los estados del publicador: un revisor externo en rojo no tira el lote.
        failed = bool(ci_checks.rojos(info.get('statusCheckRollup'), publication.required_contexts(),
                                      rojo={'FAILURE', 'TIMED_OUT', 'ERROR'}))
        stale = info.get('mergeStateStatus') in {'DIRTY', 'BEHIND'} or failed
        by_bot = bool(info['author'].get('is_bot'))  # la App, o github-actions en las de antes
        if not (stale and by_bot):
            print('Carga pendiente conservada: ' + branch)
            return
        publication.gh('pr', 'close', str(info['number']), '--comment',
                       'La rama quedó detrás de main o con un check en rojo: se cierra y se regenera desde main en esta ejecución.')
    command(sys.executable, 'scripts/atlas_wikidata_feed.py', '--apply')
    revisar_visitas()
    changed = subprocess.check_output(['git', 'status', '--porcelain', '--', *DATOS], cwd=ROOT, text=True).strip()
    if not changed:
        print('Sin cambios en el directorio del Atlas')
        return
    if not publish:
        print('Cambios detectados (modo prueba, no se publica)')
        return
    data = 'data/atlas/catalogue.json'
    command(sys.executable, 'scripts/build-atlas-pages.py', '--data', data, '--root', '.')
    command('git', 'add', '--', *DATOS, 'atlas-literario')
    for script in ('build-site-shell.py', 'build-sitemap.py', 'build-pagefind-index.py'):
        command(sys.executable, 'scripts/' + script)
    for check in (['scripts/build-atlas-pages.py', '--data', data, '--root', '.', '--check'],
                  ['scripts/check_atlas_release_contract.py', '--root', '.', '--manifest', 'data/atlas-routes-manifest.json'],
                  ['scripts/build-site-shell.py', '--check'], ['scripts/build-sitemap.py', '--check'],
                  ['scripts/build-pagefind-index.py', '--check']):
        command(sys.executable, *check)
    command(sys.executable, 'tests/test-atlas-pages.py')
    command(sys.executable, 'tests/test-atlas-wikidata-feed.py')
    command('git', 'diff', '--check')
    paths = [p for p in git_estado.rutas(ROOT) if p not in previos]
    outside = [p for p in paths if not allowed_path(p)]
    if not paths:
        print('Sin cambios frente a main tras regenerar el Atlas: no se abre PR', flush=True)
        return
    if outside:
        raise ValueError('Cambios fuera de los artefactos permitidos: ' + str(outside))
    git_estado.preparar(ROOT, paths)
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    branch = publication.fresh_branch('automation/atlas-directory-' + day + '-', cwd=ROOT)
    command('git', 'config', 'user.name', 'github-actions[bot]')
    command('git', 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    command('git', 'switch', '-c', branch)
    command('git', 'commit', '-m', 'Actualizar el directorio del Atlas ' + day)
    # 25/12: aquí se esperaba a toda la CI de la PR; agotaba el plazo y el flujo acababa en rojo cada semana desde el 08/12.
    radar_abrir_pr.abrir_y_terminar(
        branch, 'Actualizar el directorio del Atlas ' + day,
        'Actualiza el directorio del Atlas literario con lugares de Wikidata (datos CC0): librerías, bibliotecas, museos y '
        'casas de escritores con web oficial HTTPS, coordenadas y notoriedad mínima. Retira las visitas guiadas que Viator '
        'ya no vende.\n\n'
        'No crea relaciones obra-lugar ni fichas editoriales. El auto-merge la fusiona cuando pasen las comprobaciones '
        'obligatorias; si no llega a entrar, la siguiente sincronización la cierra y la regenera.\n', publicador=publication)


def main(publish):
    refresh(publish=publish)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    main(args.publish)
