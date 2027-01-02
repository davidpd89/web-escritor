#!/usr/bin/env python3
"""Worktrees locales ligeros en .worktrees/ (el disco se llenó el 02/12/2026 durante un checkout).

Un checkout completo pesa ~1,3 GB y ~46.000 ficheros: `recomendaciones/` (18.000 páginas generadas), `pagefind/`
(18.800 ficheros) y `assets/reading-covers/`. Casi ninguna tarea los necesita en disco: se regeneran con los builders
y lo que ya está en commit sigue en la rama aunque no esté descargado.

  python scripts/worktrees.py nuevo <nombre> <rama> [--desde origin/main]   # worktree en checkout parcial
  python scripts/worktrees.py ligero <nombre>                                # pasar uno existente a parcial
  python scripts/worktrees.py node <nombre|ruta>      # node_modules compartido (no hagas `npm ci` en un worktree)
  python scripts/worktrees.py limpiar [--borrar] [--presion] [--repo RUTA ...]  # PR MERGED/CLOSED y limpio = fuera

`limpiar` recorre todos los worktrees de cada repo (este y los `--repo`, estén en .worktrees/ o fuera, p. ej.
C:/GIT/wt-*, C:/GIT/ash-*) y nunca toca: el worktree principal, uno bloqueado o sin rama, uno con cambios o
ficheros nuevos sin commit, ni uno que un proceso vivo o una tarea programada menciona en su línea de órdenes.
Excepción (22/12/2026): uno con rama sin PR o con PR cerrada, o uno a medias (candado «initializing»), que lleva
ABANDONO_HORAS (96) sin mover HEAD sale con sus cambios y su punta respaldados en refs/respaldo/wt/.
En Windows `git worktree remove` deja a veces `node_modules` (rutas largas, ficheros abiertos): el resto se borra
en la misma pasada y, si no se puede, se apunta en `restos.txt` y se reintenta en la siguiente (así se acumularon
~60 carpetas huérfanas en C:/GIT antes del 03/12/2026).

Con `--borrar`, todo worktree limpio y sin uso de este repo que siga completo pasa a parcial (`ligero`, ~1 GB menos).
Con `--presion` (la tarea lo pasa cuando quedan menos de LIMPIEZA_MINIMO_GB libres) también sale uno de PR abierta
si está limpio, sin uso, su punta es la cabeza de la PR (todo está en origin) y nadie lo toca hace INACTIVO_HORAS:
se recrea con `nuevo <nombre> <rama>`. El 04/12/2026 había 32 worktrees de PR abiertas, casi todos completos, y la
limpieza no quitaba ninguno (22 GB libres).

node_modules (16/12/2026): uno por worktree eran 0,24 GB y ~2 min cada vez. Se instala una sola vez por huella de
package.json + lock en `<principal>/.local/node-modules/<huella>/` y cada worktree recibe una unión de directorio
(`git worktree remove` y `rmtree` quitan la unión sin tocar el destino). `limpiar` quita las instalaciones que
ningún worktree enlaza y llevan NODE_ALMACEN_DIAS (3) sin tocar. Un `npm ci` dentro de un worktree enlazado vacía
y rehace la instalación compartida: usa `node` en su lugar.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402
from ci import proceso  # noqa: E402  (git con plazo en red y árbol entero)

# Sin ventana de consola por cada git/gh/powershell cuando la tarea programada corre con pythonw.
SIN_VENTANA = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
# WEB_ESCRITOR_REPO: la tarea programada corre una copia fuera del repo (un worktree puede desaparecer).
ROOT = Path(os.environ.get('WEB_ESCRITOR_REPO') or Path(__file__).resolve().parents[1])
REPO = Path(subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=ROOT,
                           capture_output=True, text=True, check=True, **SIN_VENTANA).stdout.strip()).parent
BASE = REPO / '.worktrees'
# Patrones sin cono, anclados a la raíz. Se pasan como lista a subprocess: en Git Bash un '/x' en la línea de
# órdenes se convertiría en una ruta de Windows ('C:/Program Files/Git/x').
# `recomendaciones/` ya NO se excluye (16/12): lo generado salió de git y solo quedan 3 páginas escritas a mano
# (A_MANO de materializar_generados). Excluirlas dejaba huella() sin ficheros que leer (check-asset-versions y los
# tests de sitemaps caían en todo worktree ligero, 18 informes del 15-16/12) y `bump-asset-version` las daba por
# borradas (#2314). `assets/reading-covers/` (104 MB, 2.752 ficheros versionados) tampoco: build-reading-catalogue exige
# la portada local. Solo se excluye lo que NO está en git; tests/test_worktrees_ligero.py lo impide al revés.
EXCLUIR = ['/*', '!/pagefind/']
# node_modules compartidos por huella de package.json + lock (ver node_modules()); relativo al checkout principal.
ALMACEN_NODE = Path('.local') / 'node-modules'
ALMACEN_DIAS = float(os.environ.get('NODE_ALMACEN_DIAS', 3))


def git(*args: str, cwd: Path = REPO, check: bool = True) -> subprocess.CompletedProcess:
    return proceso.git(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8',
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
    print(f'node_modules: {node_modules(path, instalar=False)}')
    return path


def enlazar(destino: Path, origen: Path) -> None:
    """Unión de directorio en Windows (no pide privilegios); enlace simbólico en el resto."""
    if os.name == 'nt':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(destino), str(origen)], check=True,
                       stdout=subprocess.DEVNULL, **SIN_VENTANA)
    else:
        destino.symlink_to(origen, target_is_directory=True)


def huella_node(path: Path) -> str:
    """Huella de package.json + package-lock.json: dos worktrees con la misma huella instalan lo mismo."""
    h = hashlib.sha256()
    for nombre in ('package.json', 'package-lock.json'):
        f = path / nombre
        h.update(f.read_bytes() if f.is_file() else b'')
    return h.hexdigest()[:12]


def node_modules(path: Path, instalar: bool = True) -> str:
    """Enlaza `path/node_modules` a una instalación compartida en vez de instalar una por worktree.

    16/12/2026: el disco bajaba ~2 GB/h. El checkout principal llevaba 609 commits de retraso, su lock nunca
    coincidía con el de los worktrees y `local-ci` hacía `npm ci` en cada uno (0,24 GB y ~2 min por worktree;
    12 copias reales). Ahora se instala una vez por huella en `<principal>/.local/node-modules/<huella>/` y cada
    worktree recibe una unión. Con `instalar=False` solo enlaza si ya existe (lo usa `nuevo`, que debe ser rápido).
    """
    destino = path / 'node_modules'
    if os.path.lexists(destino) or not (path / 'package-lock.json').is_file():
        return 'ya estaba' if os.path.lexists(destino) else 'sin package-lock.json'
    comun = git('rev-parse', '--path-format=absolute', '--git-common-dir', cwd=path).stdout.strip()
    principal = Path(comun).parent
    huella = huella_node(path)
    if (principal / 'node_modules').is_dir() and huella_node(principal) == huella:
        origen = principal / 'node_modules'
    else:
        almacen = principal / ALMACEN_NODE / huella
        origen = almacen / 'node_modules'
        if not origen.is_dir():
            if not instalar:
                return 'sin instalación compartida aún (se crea en la primera puerta local)'
            origen = instalar_almacen(path, almacen)
    enlazar(destino, origen)
    return f'enlazado a {origen}'


def instalar_almacen(path: Path, almacen: Path) -> Path:
    """`npm ci` en una carpeta temporal junto al almacén y renombrado al final: dos trabajadores a la vez nunca ven
    una instalación a medias (el que llega segundo usa la del primero y borra la suya)."""
    tmp = almacen.with_name(f'{almacen.name}.tmp-{os.getpid()}')
    tmp.mkdir(parents=True, exist_ok=True)
    for nombre in ('package.json', 'package-lock.json'):
        shutil.copy2(path / nombre, tmp / nombre)
    print(f'Instalando node_modules compartido ({almacen.name}, una vez por versión del lock)…', flush=True)
    try:
        subprocess.run('npm ci --no-audit --no-fund', cwd=tmp, shell=True, check=True, **SIN_VENTANA)
        tmp.rename(almacen)
    except (OSError, subprocess.CalledProcessError):
        if not (almacen / 'node_modules').is_dir():
            rmtree(tmp)
            raise
        rmtree(tmp)  # otro proceso terminó antes: se usa el suyo
    return almacen / 'node_modules'


def destino_union(path: Path) -> str:
    try:
        return os.path.normcase(os.path.abspath(os.readlink(path)).removeprefix('\\\\?\\'))
    except (OSError, ValueError):
        return ''


def limpiar_almacenes(repo: Path, borrar: bool, procesos: str | None) -> int:
    """Instalaciones compartidas que ya no enlaza ningún worktree y llevan ALMACEN_DIAS sin tocar (locks viejos)."""
    base = repo / ALMACEN_NODE
    if not base.is_dir():
        return 0
    usados = {destino_union(Path(w['worktree']) / 'node_modules') for w in worktrees(repo)}
    quitados = 0
    for almacen in base.iterdir():
        nm = os.path.normcase(str((almacen / 'node_modules').absolute()))
        viejo = time.time() - almacen.stat().st_mtime > ALMACEN_DIAS * 86400
        if nm in usados or not viejo or en_uso(almacen, procesos):
            continue
        print(f'fuera  node-modules/{almacen.name} (ningún worktree lo enlaza)')
        if borrar and rmtree(almacen):
            quitados += 1
    return quitados


# Junto a los worktrees del repo principal, no junto al script: si el script corre desde un worktree que
# esta misma limpieza borra, su carpeta scripts/ desaparece antes de anotar los restos (08/12).
RESTOS = BASE / 'restos.txt'
INACTIVO_HORAS = float(os.environ.get('WORKTREE_INACTIVO_HORAS', 12))
# 22/12: 77 worktrees y 31 GB libres aunque la limpieza corría cada 3 h. Nunca salían: los SIN-PR de trabajadores (su
# trabajo se fusiona por squash con otra rama, así que la punta nunca está en origin/main), los que tenían cualquier
# cambio sin commit (47 fusionados) y los de candado «initializing» (un `worktree add` cortado no lo suelta nunca).
# Tras ABANDONO_HORAS sin mover HEAD salen igual, con respaldo en refs/respaldo/wt/ (cambios y punta suelta).
ABANDONO_HORAS = float(os.environ.get('WORKTREE_ABANDONO_HORAS', 96))
# Más cambios que esto son salidas generadas (fichas, páginas) o un checkout a medias: no se respaldan en .git.
RESPALDO_MAX_CAMBIOS = 2000


def horas_sin_tocar(path: Path) -> float:
    """Horas desde el último movimiento de HEAD del worktree (checkout, commit, reset, pull).

    El reflog y no el índice: `git status` y el paso a parcial reescriben el índice y reiniciarían el reloj."""
    import time
    gitdir = git('rev-parse', '--absolute-git-dir', cwd=path, check=False).stdout.strip()
    # La carpeta de administración al final: un `worktree add` cortado no llega a escribir HEAD ni el reflog.
    marcas = [Path(gitdir) / 'logs' / 'HEAD', Path(gitdir) / 'HEAD', Path(gitdir)] if gitdir else []
    for marca in marcas:
        if marca.exists():
            return (time.time() - marca.stat().st_mtime) / 3600
    return 0.0


def es_ligero(path: Path) -> bool:
    return git('config', '--get', 'core.sparseCheckout', cwd=path, check=False).stdout.strip() == 'true'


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


def sigue_igual(wt: dict, repo: Path) -> bool:
    """El worktree sigue como se listó (rama, punta y candado). La pasada dura decenas de minutos: el 02/01 quitó uno
    que entre tanto había cambiado de rama, mirando la PR ya fusionada de la anterior."""
    return wt in worktrees(repo)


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
    def gh(*args):
        r = subprocess.run(['gh', *args] + (['-R', gh_repo] if gh_repo else []),
                           cwd=repo, capture_output=True, text=True, encoding='utf-8', **SIN_VENTANA)
        if r.returncode:
            raise RuntimeError(r.stderr)
        return r.stdout
    try:   # la última PR de la rama, a propósito: una ventana de 1, no la lista entera
        prs = gh_listas.ultimas(gh, 'pr', 'list', '--head', rama, '--state', 'all', '--json', 'state,headRefOid', n=1)
    except RuntimeError:
        return 'DESCONOCIDO', ''
    return (prs[0]['state'], prs[0].get('headRefOid') or '') if prs else ('SIN-PR', '')


def punta_a_salvo(path: Path, cabeza_pr: str) -> bool:
    """La punta local es la cabeza final de la PR (o ya está en origin/main): un commit posterior a la fusión
    no se pierde al borrar la rama (Codex P1 en #1772)."""
    punta = git('rev-parse', 'HEAD', cwd=path, check=False).stdout.strip()
    if punta and punta == cabeza_pr:
        return True
    return git('merge-base', '--is-ancestor', 'HEAD', 'origin/main', cwd=path, check=False).returncode == 0


def en_main(path: Path) -> bool:
    """La punta de HEAD ya está en origin/main: la rama está fusionada y borrar el worktree no pierde ningún commit."""
    return git('merge-base', '--is-ancestor', 'HEAD', 'origin/main', cwd=path, check=False).returncode == 0


def respaldar(path: Path, repo: Path, cambios: list[str]) -> bool:
    """Guarda en refs/respaldo/wt/ lo que se perdería al quitar el worktree: los cambios con seguimiento (si no son
    salidas en masa) y una punta que no está en origin/main. La rama local, si la hay, se conserva aparte."""
    nombre = re.sub(r'[^A-Za-z0-9._-]', '_', path.name)
    refs = []
    if 0 < len(cambios) <= RESPALDO_MAX_CAMBIOS:
        sha = git('stash', 'create', cwd=path, check=False).stdout.strip()
        if sha:
            refs.append((f'refs/respaldo/wt/{nombre}-cambios', sha))
    if not en_main(path):
        refs.append((f'refs/respaldo/wt/{nombre}-head', git('rev-parse', 'HEAD', cwd=path, check=False).stdout.strip()))
    return all(sha and git('update-ref', ref, sha, cwd=repo, check=False).returncode == 0 for ref, sha in refs)


def lineas_de_procesos() -> str | None:
    """Órdenes de los procesos vivos en minúsculas; None si no se pueden leer (entonces no se borra nada)."""
    if os.name != 'nt':
        r = subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True, errors='replace')
    else:
        # También las acciones de las tareas programadas: un worktree operativo se usa aunque ahora no corra nada.
        r = subprocess.run(['powershell', '-NoProfile', '-Command',
                            'Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }; '
                            'Get-ScheduledTask -ErrorAction SilentlyContinue | ForEach-Object { $_.Actions } | '
                            'ForEach-Object { "$($_.Execute) $($_.Arguments) $($_.WorkingDirectory)" }'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', **SIN_VENTANA)
    return r.stdout.lower().replace('\\', '/') if r.returncode == 0 else None


LOCAL_DESECHABLE = {'__pycache__', 'materializado.huella', 'materializado.despues.huella'}


def estado_local(path: Path) -> bool:
    """El worktree guarda estado propio en .local/ (registros, logs de bucles), más allá de cachés."""
    try:
        return any(p.name not in LOCAL_DESECHABLE for p in (path / '.local').iterdir())
    except OSError:
        return False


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


def anotar_resto(path: Path) -> None:
    """Se apunta ANTES de `worktree remove`: si lo cortan a medias queda sin .git, fuera de `worktree list`, y
    solo esta lista permite borrarlo después (29/12: una carpeta a medias tras cortar la limpieza colgada)."""
    RESTOS.parent.mkdir(parents=True, exist_ok=True)
    with RESTOS.open('a', encoding='utf-8') as f:
        f.write(f'{path}\n')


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
        RESTOS.parent.mkdir(parents=True, exist_ok=True)
        RESTOS.write_text('\n'.join(map(str, quedan)) + '\n', encoding='utf-8')
        print(f'{len(quedan)} resto(s) pendiente(s) en {RESTOS.name}')
    elif RESTOS.is_file():
        RESTOS.unlink()


def limpiar(borrar: bool, repos: list[Path] | None = None, presion: bool = False) -> int:
    quitados, aligerados, restos = 0, 0, []
    procesos = lineas_de_procesos()
    for repo in dict.fromkeys([REPO, *(repos or [])]):
        if not (repo / '.git').exists():
            continue
        lista = worktrees(repo)
        for wt in lista[1:]:  # el primero es el worktree principal
            path = Path(wt['worktree'])
            a_medias = wt.get('locked') == 'initializing'   # `worktree add` cortado: el candado nunca se suelta
            if ('locked' in wt and not a_medias) or 'prunable' in wt or not path.is_dir():
                continue
            rama = wt.get('branch', '').removeprefix('refs/heads/')
            estado, cabeza = pr_de_rama(rama, repo) if rama else ('SIN-RAMA', '')
            # --porcelain incluye los ficheros sin seguimiento: un fichero nuevo sin commit también conserva.
            sucio = bool(git('--no-optional-locks', 'status', '--porcelain', cwd=path, check=False).stdout.strip())
            usado = en_uso(path, procesos)
            # Sin rama (HEAD suelto) solo si quedó a medias: los operativos (wt-textos-*, wt-amazon-edge-*) van sueltos
            # y una tarea programada puede usarlos sin mover HEAD en días.
            if ((estado in ('SIN-PR', 'MERGED', 'CLOSED') or a_medias) and not usado
                    and horas_sin_tocar(path) >= ABANDONO_HORAS):
                cambios = [c for c in git('--no-optional-locks', 'status', '--porcelain', '-z', '--untracked-files=no',
                                          cwd=path, check=False).stdout.split('\0') if c]
                print(f"{'fuera ' if borrar else 'fuera?'} {path.name:24} {rama:42} {estado} (abandonado"
                      f"{', a medias' if a_medias else ''}, {len(cambios)} cambio(s); respaldo en refs/respaldo/wt/)")
                if borrar and not sigue_igual(wt, repo):
                    print('   ha cambiado durante la pasada: se queda')
                elif borrar and respaldar(path, repo, cambios):
                    if a_medias:
                        git('worktree', 'unlock', str(path), cwd=repo, check=False)
                    anotar_resto(path)
                    git('worktree', 'remove', '--force', '--force', str(path), cwd=repo, check=False)
                    if path.exists():
                        restos.append(path)
                    quitados += 1
                continue
            if a_medias:
                continue
            cerrada = estado in ('MERGED', 'CLOSED')
            nuevo_commit = cerrada and not punta_a_salvo(path, cabeza)
            # Disco justo: una PR abierta cuya punta ya está en origin se recrea con `nuevo` cuando haga falta.
            en_origin = (presion and estado == 'OPEN' and bool(cabeza)
                         and git('rev-parse', 'HEAD', cwd=path, check=False).stdout.strip() == cabeza
                         and horas_sin_tocar(path) >= INACTIVO_HORAS)
            # Sin PR (ci0xx, s19-*, autorepair-*, cabezas sueltas): el 16/12 eran ~60 y nunca salían. Solo si su
            # punta ya está en origin/main (rama fusionada sin PR) e inactiva; una rama solo empujada puede ser
            # trabajo en curso de otro y queda.
            # Un operativo suelto (wt-amazon-edge-*, wt-textos-*) apunta a origin/main y guarda su estado en .local/,
            # que git status no ve: el 22/12 salió así el lector de Amazon con su registro de un mes. Sin rama y con
            # estado local, queda.
            huerfana = (estado in ('SIN-PR', 'SIN-RAMA') and en_main(path) and horas_sin_tocar(path) >= INACTIVO_HORAS
                        and not (estado == 'SIN-RAMA' and estado_local(path)))
            apto = (cerrada and not nuevo_commit or en_origin or huerfana) and not sucio and not usado
            nota = (' (cambios sin commit)' if sucio else ' (en uso)' if usado
                    else ' (commits tras la PR)' if nuevo_commit else ' (abierta, ya en origin)' if apto and en_origin
                    else ' (sin PR, ya en main)' if apto and huerfana else '')
            print(f"{'fuera ' if apto else 'queda '} {path.name:24} {rama:42} {estado}{nota}")
            if apto and borrar and not sigue_igual(wt, repo):
                print('   ha cambiado durante la pasada: se queda')
            elif apto and borrar:
                anotar_resto(path)
                r = git('worktree', 'remove', '--force', str(path), cwd=repo, check=False)
                if r.returncode and (path / '.git').exists():
                    print('   no se pudo quitar:', r.stderr.strip()[:200])
                    continue
                if path.exists():
                    restos.append(path)
                if rama:
                    git('branch', '-D', rama, cwd=repo, check=False)
                quitados += 1
            elif borrar and repo == REPO and not sucio and not usado and not es_ligero(path):
                # Lo generado (fichas, Pagefind, portadas) sale del disco; lo commiteado sigue en la rama.
                if git('sparse-checkout', 'set', '--no-cone', *EXCLUIR, cwd=path, check=False).returncode == 0:
                    print('   pasado a parcial (ligero)')
                    aligerados += 1
        git('worktree', 'prune', cwd=repo, check=False)
    limpiar_restos(restos, borrar, procesos)
    limpiar_almacenes(REPO, borrar, procesos)
    print(f'{quitados} worktree(s) quitado(s), {aligerados} pasado(s) a parcial' if borrar else '(informe; --borrar para quitar los marcados «fuera»)')
    return 0


ARG_REENVIO = re.compile(r'[\w./\\:=,@ ~+-]+')


def autoactualizar(argv: list[str]) -> int | None:
    """Si este script no es el de origin/main, vuelve a lanzarse con el de origin/main (devuelve su código de salida).

    El main local de los trabajadores queda semanas atrás (16/12: 597 commits, sin worktrees.py) y lo copiaban a mano
    cada vez que creaban un worktree. WT_AUTOACTUALIZADO evita el bucle; sin red o sin la rama, sigue con la copia local.
    """
    if os.environ.get('WT_AUTOACTUALIZADO') or os.environ.get('WT_SIN_AUTOACTUALIZAR'):
        return None
    # Sonar S8705: solo se reenvían argumentos de aspecto normal; con otro, se sigue con la copia local.
    seguros = [m.group() for a in argv if (m := ARG_REENVIO.fullmatch(a))]
    if len(seguros) != len(argv):
        return None
    git('fetch', '-q', 'origin', 'main', check=False)
    nuevo_txt = git('show', 'origin/main:scripts/worktrees.py', check=False)
    if nuevo_txt.returncode or nuevo_txt.stdout.splitlines() == Path(__file__).read_text(encoding='utf-8').splitlines():
        return None
    import io
    import tarfile
    import tempfile
    tar = subprocess.run(['git', 'archive', '--format=tar', 'origin/main', 'scripts'], cwd=REPO, capture_output=True,
                         check=False, **SIN_VENTANA)
    if tar.returncode:
        return None
    with tempfile.TemporaryDirectory(prefix='worktrees-origin-') as tmp:
        with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as f:
            f.extractall(tmp, filter='data') if sys.version_info >= (3, 12) else f.extractall(tmp)
        env = {**os.environ, 'WT_AUTOACTUALIZADO': '1', 'WEB_ESCRITOR_REPO': str(REPO), 'PYTHONIOENCODING': 'utf-8'}
        # Se recoge y se reenvía la salida: con el flujo heredado un trabajador lanzado con -p no veía nada (16/12).
        r = subprocess.run([sys.executable, str(Path(tmp) / 'scripts' / 'worktrees.py'), *seguros], env=env,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        return r.returncode


def main(argv: list[str] | None = None) -> int:
    reenviado = autoactualizar(sys.argv[1:]) if argv is None else None   # solo desde la línea de órdenes
    if reenviado is not None:
        return reenviado
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='orden', required=True)
    n = sub.add_parser('nuevo')
    n.add_argument('nombre')
    n.add_argument('rama')
    n.add_argument('--desde', default='origin/main')
    sub.add_parser('ligero').add_argument('nombre')
    sub.add_parser('node', help='enlaza node_modules compartido (lo instala una vez por lock)').add_argument('ruta')
    lim = sub.add_parser('limpiar')
    lim.add_argument('--borrar', action='store_true')
    lim.add_argument('--presion', action='store_true', help='disco justo: también PR abiertas ya en origin e inactivas')
    lim.add_argument('--repo', action='append', type=Path, default=[], help='otro repo cuyos worktrees revisar')
    a = p.parse_args(argv)
    os.environ.setdefault('MSYS_NO_PATHCONV', '1')
    if a.orden == 'nuevo':
        print(nuevo(a.nombre, a.rama, a.desde))
        return 0
    if a.orden == 'ligero':
        ruta = Path(a.nombre) if Path(a.nombre).is_absolute() else BASE / a.nombre
        if not ruta.is_dir():
            # 18/12: un nombre inexistente daba NotADirectoryError (WinError 267) desde subprocess.
            print(f'ligero: no existe el worktree {ruta}. Para crearlo ya en parcial: nuevo <nombre> <rama>', file=sys.stderr)
            return 2
        ligero(ruta)
        return 0
    if a.orden == 'node':
        ruta = Path(a.ruta) if Path(a.ruta).is_absolute() or Path(a.ruta).exists() else BASE / a.ruta
        print(node_modules(ruta.resolve()))
        return 0
    return limpiar(a.borrar, a.repo, a.presion)


if __name__ == '__main__':
    sys.exit(main())
