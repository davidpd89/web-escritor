#!/usr/bin/env python3
"""Fusiona origin/main en la rama y rehace los artefactos generados en vez de resolverlos a mano.

El bot fusiona fichas y pagefind varias veces al día, así que cualquier PR que también los toque queda en
conflicto. Aquí los conflictos en ficheros generados se resuelven con la versión de main y luego se regeneran
desde los datos ya fusionados; un conflicto en cualquier otro fichero aborta la fusión para revisarlo a mano.

  python scripts/merge-main.py           # fusiona, regenera, comprueba y deja el commit hecho
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import git_estado  # noqa: E402
from ci import proceso  # noqa: E402  (git con plazo en red y árbol entero)
import materializar_generados as materializar  # noqa: E402


def git(*args, check=True):
    # Rutas literales: un `[` o `*` en el nombre de una ficha no se expande como patrón.
    return proceso.git(['git', *args], cwd=ROOT, check=check, capture_output=True, text=True, encoding='utf-8',
                       env={**os.environ, 'GIT_LITERAL_PATHSPECS': '1'})


def nul(*args):
    """Salida -z de git partida por NUL: rutas con espacios o tildes enteras y sin comillas."""
    return [item for item in git(*args).stdout.split('\0') if item]


def main():
    if git('status', '--porcelain', '--untracked-files=no').stdout.strip():
        raise SystemExit('Hay cambios sin commit; guárdalos antes de fusionar.')
    git('fetch', '-q', 'origin', 'main')
    merge = git('merge', '--no-edit', '--no-ff', 'origin/main', check=False)
    if merge.returncode:
        conflicts = nul('diff', '--no-renames', '--name-only', '-z', '--diff-filter=U')
        if not conflicts or git('rev-parse', '-q', '--verify', 'MERGE_HEAD', check=False).returncode:
            # Git se negó antes de fusionar (p. ej. un fichero sin seguimiento ocupa una ruta nueva de main): no hay
            # conflictos que resolver y seguir dejaría la rama sin main dentro, como si hubiera ido bien (#1312).
            if git('rev-parse', '-q', '--verify', 'MERGE_HEAD', check=False).returncode == 0:
                git('merge', '--abort')
            raise SystemExit('La fusión con origin/main falló sin conflictos que resolver:\n'
                             + (merge.stderr or merge.stdout).strip())
        manual = [f for f in conflicts if not materializar.regenerable(f)]
        if manual:
            git('merge', '--abort')
            raise SystemExit('Conflictos en ficheros no generados, resuélvelos a mano: ' + ', '.join(manual))
        stages = {}
        for line in nul('ls-files', '-u', '-z'):
            meta, path = line.split('\t', 1)
            stages.setdefault(path, set()).add(meta.split()[2])
        for f in conflicts:
            # Borrado en un lado y cambiado en el otro (fichas retiradas aquí y retocadas en main, fragmentos de
            # pagefind): se va; los builders vuelven a crear lo que sigan generando.
            if stages.get(f, set()) != {'1', '2', '3'}:
                git('rm', '-q', '--', f)
            else:
                git('checkout', '--theirs', '--', f)
                git('add', '--', f)
        print(f'{len(conflicts)} conflictos en generados: versión de main, se regeneran.', flush=True)
    materializar.construir(ROOT)
    materializar.comprobar(ROOT, assets=False)
    # Los hijos del índice sitemap.xml pueden ser nuevos (un grupo que se trocea): `add -u` no los vería.
    git_estado.preparar(ROOT, ['pagefind', 'recomendaciones', 'editoriales', 'editoriales-sitemap.xml', 'mapa-del-sitio',
                               'assets/page-order.generated.js',
                               *(p.name for p in ROOT.glob('sitemap-*.xml'))])
    git('add', '-u')
    staged = git('diff', '--cached', '--quiet', check=False).returncode
    if git('rev-parse', '-q', '--verify', 'MERGE_HEAD', check=False).returncode == 0:
        git('commit', '--no-edit')
    elif staged:
        git('commit', '-m', 'Regenera artefactos tras fusionar main')
    print(git('log', '--oneline', '-1').stdout.strip())


if __name__ == '__main__':
    main()
