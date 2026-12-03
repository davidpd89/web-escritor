#!/usr/bin/env python3
"""Worktrees locales ligeros en .worktrees/ (el disco se llenó el 02/12/2026 durante un checkout).

Un checkout completo pesa ~1,3 GB y ~46.000 ficheros: `recomendaciones/` (18.000 páginas generadas), `pagefind/`
(18.800 ficheros) y `assets/reading-covers/`. Casi ninguna tarea los necesita en disco: se regeneran con los builders
y lo que ya está en commit sigue en la rama aunque no esté descargado.

  python scripts/worktrees.py nuevo <nombre> <rama> [--desde origin/main]   # worktree en checkout parcial
  python scripts/worktrees.py ligero <nombre>                                # pasar uno existente a parcial
  python scripts/worktrees.py limpiar [--borrar] [--repo RUTA ...]          # PR MERGED/CLOSED y limpio = fuera

`limpiar` recorre todos los worktrees de cada repo (este y los `--repo`, estén en .worktrees/ o fuera, p. ej.
C:/GIT/wt-*, C:/GIT/ash-*) y nunca toca: el worktree principal, uno bloqueado o sin rama, uno con cambios o
ficheros nuevos sin commit, ni uno que un proceso vivo menciona en su línea de órdenes.
En Windows `git worktree remove` deja a veces `node_modules` (rutas largas, ficheros abiertos): el resto se borra
en la misma pasada y, si no se puede, se apunta en `restos.txt` y se reintenta en la siguiente (así se acumularon
~60 carpetas huérfanas en C:/GIT antes del 03/12/2026).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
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


RESTOS = Path(__file__).with_name('restos.txt')


def worktrees(repo: Path = REPO) -> list[dict]:
    out, cur, res = git('worktree', 'list', '--porcelain', cwd=repo).stdout, {}, []
    for line in out.splitlines() + ['']:
        if not line:
            if cur:
                res.append(cur)
            cur = {}
        else:
            k, _, v = line.partition(' ')
            cur[k] = v
    return res


def slug(repo: Path) -> str:
    """owner/nombre del remoto origin ('' si no es GitHub): `gh -R` explícito, el cwd no basta fuera del repo."""
    url = git('remote', 'get-url', 'origin', cwd=repo, check=False).stdout.strip()
    if 'github.com' not in url:
        return ''
    return url.split('github.com', 1)[1].lstrip(':/').removesuffix('.git')


def estado_pr(rama: str, repo: Path = REPO) -> str:
    estado, _cabeza = pr_de_rama(rama, repo)
    return estado


def pr_de_rama(rama: str, repo: Path = REPO) -> tuple[str, str]:
    """(estado, headRefOid) de la última PR de la rama; ('DESCONOCIDO', '') si gh falla."""
    gh_repo = slug(repo)
    r = subprocess.run(['gh', 'pr', 'list', '--head', rama, '--state', 'all', '--json', 'state,headRefOid', '-L', '1']
                       + (['-R', gh_repo] if gh_repo else []),
                       cwd=repo, capture_output=True, text=True, encoding='utf-8', **SIN_VENTANA)
    if r.returncode:
        return 'DESCONOCIDO', ''
    prs = json.loads(r.stdout or '[]')
    return (prs[0]['state'], prs[0].get('headRefOid') or '') if prs else ('SIN-PR', '')


def punta_a_salvo(path: Path, cabeza_pr: str) -> bool:
    """La punta local es la cabeza final de la PR (o ya está en origin/main): un commit posterior a la fusión
    no se pierde al borrar la rama (Codex P1 en #1772)."""
    punta = git('rev-parse', 'HEAD', cwd=path, check=False).stdout.strip()
    if punta and punta == cabeza_pr:
        return True
    return git('merge-base', '--is-ancestor', 'HEAD', 'origin/main', cwd=path, check=False).returncode == 0


def lineas_de_procesos() -> str | None:
    """Órdenes de los procesos vivos en minúsculas; None si no se pueden leer (entonces no se borra nada)."""
    if os.name != 'nt':
        r = subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True, errors='replace')
    else:
        r = subprocess.run(['powershell', '-NoProfile', '-Command',
                            'Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', **SIN_VENTANA)
    return r.stdout.lower().replace('\\', '/') if r.returncode == 0 else None


def en_uso(path: Path, procesos: str | None) -> bool:
    return procesos is None or str(path).lower().replace('\\', '/') in procesos


def rmtree(path: Path) -> bool:
    """Borra un resto de worktree: quita el solo-lectura y usa el prefijo de rutas largas en Windows."""
    def quitar_solo_lectura(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass  # lo que no se pueda borrar queda en el disco: rmtree() lo detecta y se apunta como resto
    destino = str(path.resolve())
    if os.name == 'nt' and not destino.startswith('\\\\?\\'):
        destino = '\\\\?\\' + destino
    gancho = {'onexc' if sys.version_info >= (3, 12) else 'onerror': quitar_solo_lectura}
    shutil.rmtree(destino, **gancho)
    return not path.exists()


def restos_pendientes() -> list[Path]:
    if not RESTOS.is_file():
        return []
    return [Path(x) for x in RESTOS.read_text(encoding='utf-8').splitlines() if x.strip()]


def limpiar_restos(nuevos: list[Path], borrar: bool, procesos: str | None) -> None:
    """Restos que dejó un `worktree remove`: solo si siguen sin .git y nadie los usa."""
    quedan = []
    for path in dict.fromkeys(restos_pendientes() + nuevos):
        if not path.exists():
            continue
        if (path / '.git').exists() or en_uso(path, procesos) or not borrar:
            quedan.append(path)
            continue
        if not rmtree(path):
            quedan.append(path)
    if quedan:
        RESTOS.write_text('\n'.join(map(str, quedan)) + '\n', encoding='utf-8')
        print(f'{len(quedan)} resto(s) pendiente(s) en {RESTOS.name}')
    elif RESTOS.is_file():
        RESTOS.unlink()


def limpiar(borrar: bool, repos: list[Path] | None = None) -> int:
    quitados, restos = 0, []
    procesos = lineas_de_procesos()
    for repo in dict.fromkeys([REPO, *(repos or [])]):
        if not (repo / '.git').exists():
            continue
        lista = worktrees(repo)
        for wt in lista[1:]:  # el primero es el worktree principal
            path = Path(wt['worktree'])
            if 'locked' in wt or 'prunable' in wt or not path.is_dir():
                continue
            rama = wt.get('branch', '').removeprefix('refs/heads/')
            estado, cabeza = pr_de_rama(rama, repo) if rama else ('SIN-RAMA', '')
            # --porcelain incluye los ficheros sin seguimiento: un fichero nuevo sin commit también conserva.
            sucio = bool(git('status', '--porcelain', cwd=path, check=False).stdout.strip())
            usado = en_uso(path, procesos)
            cerrada = estado in ('MERGED', 'CLOSED')
            nuevo_commit = cerrada and not punta_a_salvo(path, cabeza)
            apto = cerrada and not sucio and not usado and not nuevo_commit
            nota = (' (cambios sin commit)' if sucio else ' (en uso)' if usado
                    else ' (commits tras la PR)' if nuevo_commit else '')
            print(f"{'fuera ' if apto else 'queda '} {path.name:24} {rama:42} {estado}{nota}")
            if apto and borrar:
                r = git('worktree', 'remove', '--force', str(path), cwd=repo, check=False)
                if r.returncode and (path / '.git').exists():
                    print('   no se pudo quitar:', r.stderr.strip()[:200])
                    continue
                if path.exists():
                    restos.append(path)
                git('branch', '-D', rama, cwd=repo, check=False)
                quitados += 1
        git('worktree', 'prune', cwd=repo, check=False)
    limpiar_restos(restos, borrar, procesos)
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
    lim = sub.add_parser('limpiar')
    lim.add_argument('--borrar', action='store_true')
    lim.add_argument('--repo', action='append', type=Path, default=[], help='otro repo cuyos worktrees revisar')
    a = p.parse_args(argv)
    os.environ.setdefault('MSYS_NO_PATHCONV', '1')
    if a.orden == 'nuevo':
        print(nuevo(a.nombre, a.rama, a.desde))
        return 0
    if a.orden == 'ligero':
        ligero(BASE / a.nombre)
        return 0
    return limpiar(a.borrar, a.repo)


if __name__ == '__main__':
    sys.exit(main())
