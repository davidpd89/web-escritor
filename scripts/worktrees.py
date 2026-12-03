#!/usr/bin/env python3
"""Worktrees locales ligeros en .worktrees/ (el disco se llenó el 02/12/2026 durante un checkout).

Un checkout completo pesa ~1,3 GB y ~46.000 ficheros: `recomendaciones/` (18.000 páginas generadas), `pagefind/`
(18.800 ficheros) y `assets/reading-covers/`. Casi ninguna tarea los necesita en disco: se regeneran con los builders
y lo que ya está en commit sigue en la rama aunque no esté descargado.

  python scripts/worktrees.py nuevo <nombre> <rama> [--desde origin/main]   # worktree en checkout parcial
  python scripts/worktrees.py ligero <nombre>                                # pasar uno existente a parcial
  python scripts/worktrees.py limpiar [--borrar]                             # PR MERGED/CLOSED y limpio = fuera

`limpiar` solo toca .worktrees/ de este repo y nunca un worktree con cambios sin commit.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Sin ventana de consola por cada git/gh/powershell cuando la tarea programada corre con pythonw.
SIN_VENTANA = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
# WEB_ESCRITOR_REPO: la tarea programada corre una copia fuera del repo (un worktree puede desaparecer).
ROOT = Path(os.environ.get('WEB_ESCRITOR_REPO') or Path(__file__).resolve().parents[1])
REPO = Path(subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=ROOT,
                           capture_output=True, text=True, check=True, **SIN_VENTANA).stdout.strip()).parent
BASE = REPO / '.worktrees'
# Patrones sin cono, anclados a la raíz. Se pasan como lista a subprocess: en Git Bash un '/x' en la línea de
# órdenes se convertiría en una ruta de Windows ('C:/Program Files/Git/x').
EXCLUIR = ['/*', '!/recomendaciones/', '!/pagefind/', '!/assets/reading-covers/']


def git(*args: str, cwd: Path = REPO, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', check=check, **SIN_VENTANA)


def ligero(path: Path) -> None:
    git('sparse-checkout', 'set', '--no-cone', *EXCLUIR, cwd=path)


def nuevo(nombre: str, rama: str, desde: str) -> Path:
    path = BASE / nombre
    existe = git('show-ref', '--verify', '--quiet', f'refs/heads/{rama}', check=False).returncode == 0
    args = ['worktree', 'add', '--no-checkout', str(path)] + ([rama] if existe else ['-b', rama, desde])
    git(*args)
    ligero(path)
    # Con --no-checkout el índice está vacío y sparse-checkout no descarga nada: reset rellena índice y árbol
    # respetando los patrones (worktree recién creado, no hay nada que perder).
    git('reset', '--hard', '-q', cwd=path)
    return path


def worktrees() -> list[dict]:
    out, cur, res = git('worktree', 'list', '--porcelain').stdout, {}, []
    for line in out.splitlines() + ['']:
        if not line:
            if cur:
                res.append(cur)
            cur = {}
        elif ' ' in line:
            k, v = line.split(' ', 1)
            cur[k] = v
    return res


def estado_pr(rama: str) -> str:
    r = subprocess.run(['gh', 'pr', 'list', '--head', rama, '--state', 'all', '--json', 'state', '-L', '1'],
                       cwd=REPO, capture_output=True, text=True, encoding='utf-8', **SIN_VENTANA)
    if r.returncode:
        return 'DESCONOCIDO'
    prs = json.loads(r.stdout or '[]')
    return prs[0]['state'] if prs else 'SIN-PR'


def limpiar(borrar: bool) -> int:
    quitados = 0
    for wt in worktrees():
        path = Path(wt['worktree'])
        if path.parent.resolve() != BASE.resolve() or 'locked' in wt:
            continue
        rama = wt.get('branch', '').removeprefix('refs/heads/')
        estado = estado_pr(rama) if rama else 'SIN-RAMA'
        sucio = bool(git('status', '--porcelain', '--untracked-files=no', cwd=path, check=False).stdout.strip())
        apto = estado in ('MERGED', 'CLOSED') and not sucio
        print(f"{'fuera ' if apto else 'queda '} {path.name:18} {rama:42} {estado}{' (cambios sin commit)' if sucio else ''}")
        if apto and borrar:
            r = git('worktree', 'remove', '--force', str(path), check=False)
            if r.returncode:
                print('   no se pudo quitar:', r.stderr.strip()[:200])
                continue
            git('branch', '-D', rama, check=False)
            quitados += 1
    git('worktree', 'prune', check=False)
    print(f'{quitados} worktree(s) quitado(s)' if borrar else '(informe; --borrar para quitar los marcados «fuera»)')
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='orden', required=True)
    n = sub.add_parser('nuevo')
    n.add_argument('nombre')
    n.add_argument('rama')
    n.add_argument('--desde', default='origin/main')
    sub.add_parser('ligero').add_argument('nombre')
    sub.add_parser('limpiar').add_argument('--borrar', action='store_true')
    a = p.parse_args(argv)
    os.environ.setdefault('MSYS_NO_PATHCONV', '1')
    if a.orden == 'nuevo':
        print(nuevo(a.nombre, a.rama, a.desde))
        return 0
    if a.orden == 'ligero':
        ligero(BASE / a.nombre)
        return 0
    return limpiar(a.borrar)


if __name__ == '__main__':
    sys.exit(main())
