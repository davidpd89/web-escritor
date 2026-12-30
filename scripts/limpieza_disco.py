#!/usr/bin/env python3
"""Limpieza programada del disco del PC de trabajo (Windows).

Por qué (03/12/2026): con 90 GB liberados a mano, a los pocos días volvían a quedar ~11 GB. Lo que crecía:
- worktrees de PR ya fusionadas (21 GB en 36 worktrees);
- `%TEMP%\\scoped_dir*` (perfiles temporales de Edge/Chrome que el navegador no borra si se cierra a la fuerza:
  ~0,4 GB cada uno, 66 en dos días), `tmp*` de Python y `ph-*`;
- carpetas de sesiones de Claude en `%TEMP%\\claude`.

Norma: nadie borra a mano. Esta orden corre sola (tarea de Windows, `--instalar`) cada 3 horas y:
1. quita los worktrees (de este repo y de los repos hermanos de la misma carpeta, estén donde estén) cuya PR
   está MERGED/CLOSED, sin cambios sin commit ni proceso que los use, y los restos que `worktree remove` deja;
2. borra en `%TEMP%` lo temporal con más de `--horas` sin tocar y que ningún proceso vivo menciona en su línea
   de órdenes (un perfil de navegador en uso nunca se toca, sea cual sea su edad);
3. quita versiones viejas de cachés regenerables (`~/.cache/puppeteer`, `~/.cache/codex-runtimes`: todas menos la
   más reciente, con más de `--horas-cache` sin tocar y sin proceso que las use) y, con el disco justo, vacía la caché
   de npm. `C:/tmp` solo se lista (`revisar`): es un cajón compartido y no hay forma de saber qué es regenerable;
4. vacía la caché web (`Cache`, `Code Cache`, `GPUCache`...) de los perfiles de navegador CERRADOS que pasan de
   `--minimo-cache-mb` (27/12: 105 perfiles, 14 GB). El navegador la rehace sola. Nunca se tocan cookies, sesiones,
   extensiones ni datos de las webs (Service Worker, IndexedDB, Local Storage);
5. avisa (código 2) si el disco queda por debajo de `--minimo-gb` libres.

  python scripts/limpieza_disco.py --simulacro     # lista lo que borraría (también sin --borrar), no borra nada
  python scripts/limpieza_disco.py                 # informe, no borra nada
  python scripts/limpieza_disco.py --borrar        # limpia
  python scripts/limpieza_disco.py --instalar      # crea/actualiza la tarea programada (cada 3 h)
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_REPO_TXT = Path(__file__).with_name('repo.txt')  # lo escribe --instalar junto a la copia
# Sin ventana de consola por cada git/gh/powershell cuando la tarea programada corre con pythonw.
SIN_VENTANA = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
ROOT = Path(os.environ.get('WEB_ESCRITOR_REPO')
            or (_REPO_TXT.read_text(encoding='utf-8').strip() if _REPO_TXT.is_file() else '')
            or Path(__file__).resolve().parents[1])
COPIA = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'web-escritor-limpieza'
TAREA = 'web-escritor limpieza disco'
# Todo lo que la copia necesita para arrancar fuera del repo (24/12: faltaba `ci` y la tarea moría al importar worktrees).
# tests/test_limpieza_disco.py arranca una copia hecha solo con esto.
PIEZAS = ('limpieza_disco.py', 'worktrees.py', 'gh_listas.py', 'ci')
# El lanzador refresca la copia desde origin/main antes de cada pasada; si git falla o la red se para, sigue con la que hay.
LANZADOR = '''@echo off
rem Lo escribe scripts/limpieza_disco.py --instalar. No editar aqui.
set "D=%~dp0"
set GIT_TERMINAL_PROMPT=0
rem 30/12: un fetch se quedo ocho horas esperando y no hubo limpieza en todo el dia. A los 5 min se corta y se sigue.
"{python}" -c "import subprocess as s;s.run([r'{git}','-C',r'{repo}','-c','http.lowSpeedLimit=1000','-c','http.lowSpeedTime=60','fetch','-q','origin','main'],timeout=300,creationflags=s.CREATE_NO_WINDOW)"
"{git}" -C "{repo}" archive --format=tar -o "%D%copia.tar" origin/main {rutas} && "%SystemRoot%/System32/tar.exe" -xf "%D%copia.tar" --strip-components=1 -C "%D%."
if exist "%D%copia.tar" del /q "%D%copia.tar"
"{python}" "%D%limpieza_disco.py" --borrar --log "%D%limpieza.log"
'''
# Solo lo que crean herramientas de forma desechable. Nunca perfiles con nombre propio (edge-mini-9263, .qa-edge-*)
# ni la carpeta de la sesión de Claude en curso (va por proceso vivo y por edad).
PATRONES = ('scoped_dir*', 'tmp*', 'ph-*', 'pt[0-9]*', 'playwright*', '*.tmp', 'pytest-of-*', 'chrome_*',
            'rrss_test_*')  # 27/12: 83.692 carpetas que dejan las pruebas de RRSS
# Cachés regenerables bajo el HOME: cada hijo es una herramienta y dentro, una carpeta por versión (puppeteer/chrome/win64-X).
# Se conserva siempre la más reciente de cada carpeta.
CACHES_VERSIONADAS = ('.cache/puppeteer/chrome', '.cache/puppeteer/chrome-headless-shell', '.cache/codex-runtimes')
HORAS_CACHE = 24 * 14
# Lo único que se vacía de un perfil de navegador: copias de lo ya descargado, sin sesiones ni datos de las webs.
CACHES_PERFIL = ('Cache', 'Code Cache', 'GPUCache', 'DawnGraphiteCache', 'DawnWebGPUCache')
MINIMO_CACHE_MB = 300  # por debajo no compensa: el navegador tendría que volver a descargarla
AVISO_GB = 10  # el pulso (config/pulso.json, comprobación `disco`) avisa al móvil por debajo de esto
PATRONES_CLAUDE = ('*',)  # dentro de %TEMP%/claude/<proyecto>/: carpetas de sesión


def ultima_escritura(path: Path) -> float:
    """Momento más reciente en que se escribió algo dentro (un perfil vivo se toca aunque la carpeta no)."""
    try:
        newest = path.stat().st_mtime
    except OSError:
        return time.time()
    if path.is_dir():
        for base, dirs, files in os.walk(path):
            for name in files + dirs:
                try:
                    newest = max(newest, os.stat(os.path.join(base, name)).st_mtime)
                except OSError:
                    continue
    return newest


def lineas_de_procesos() -> str:
    """Líneas de órdenes de todos los procesos vivos, en minúsculas. Vacío si no se pueden leer (entonces no se
    borra ningún perfil: ver `candidatos`)."""
    if os.name != 'nt':
        return ''
    r = subprocess.run(['powershell', '-NoProfile', '-Command',
                        'Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', **SIN_VENTANA)
    return r.stdout.lower() if r.returncode == 0 else ''


def candidatos(temp: Path, horas: float, procesos: str | None, ahora: float | None = None) -> list[Path]:
    ahora = ahora or time.time()
    limite = ahora - horas * 3600
    res = []
    entradas = list(temp.iterdir()) if temp.is_dir() else []
    claude = temp / 'claude'
    if claude.is_dir():
        for proyecto in claude.iterdir():
            if proyecto.is_dir():
                entradas += [p for p in proyecto.iterdir() if p.is_dir()]
    for path in entradas:
        nombre = path.name
        de_claude = path.parent.parent == claude
        if not de_claude and not any(fnmatch.fnmatch(nombre.lower(), pat) for pat in PATRONES):
            continue
        # Carpetas y ficheros por igual: un .tmp viejo puede ser la entrada de un proceso vivo (Codex P2 en #1772).
        if procesos is not None:
            if not procesos:
                continue  # sin lista de procesos no se puede saber si algo está en uso
            if nombre.lower() in procesos:
                continue
        if ultima_escritura(path) > limite:
            continue
        res.append(path)
    return res


def caches_viejas(home: Path, horas: float, procesos: str | None, ahora: float | None = None) -> list[Path]:
    """Versiones de caché sin tocar en `horas`, salvo la más reciente de cada carpeta y las que un proceso menciona."""
    limite = (ahora or time.time()) - horas * 3600
    res = []
    if not procesos:
        return res  # sin lista de procesos no se sabe qué está en uso
    for rel in CACHES_VERSIONADAS:
        base = home / rel
        if not base.is_dir():
            continue
        hijos = sorted((d for d in base.iterdir() if d.is_dir()), key=ultima_escritura, reverse=True)
        for d in hijos[1:]:  # la más reciente queda siempre
            if str(d).lower().replace(os.sep, '/') in procesos.replace(os.sep, '/'):
                continue
            if ultima_escritura(d) <= limite:
                res.append(d)
    return res


def bases_de_perfiles() -> list[tuple[Path, int]]:
    """Dónde hay perfiles de navegador y a cuántos niveles como mucho."""
    local = os.environ.get('LOCALAPPDATA')
    return [(Path.home(), 1), (Path('C:/temp'), 1), (ROOT.parent, 2)] + ([(Path(local), 3)] if local else [])


def es_enlace(e: os.DirEntry) -> bool:
    """Enlace o junction (Python 3.11 no trae `is_junction`). Si no se puede leer, cuenta como enlace: no se entra."""
    try:
        return e.is_symlink() or bool(getattr(e.stat(follow_symlinks=False), 'st_file_attributes', 0)
                                      & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True


def perfiles_de_navegador(bases: list[tuple[Path, int]]) -> list[Path]:
    """Carpetas de datos de Chrome/Edge (`Local State` + `Default`). No sigue enlaces ni entra en un perfil."""
    res, pila = set(), list(bases)
    while pila:
        carpeta, nivel = pila.pop()
        try:
            hijos = {e.name: e for e in os.scandir(carpeta)}
        except OSError:
            continue
        if 'Local State' in hijos and 'Default' in hijos:
            res.add(carpeta)
        elif nivel > 0:
            pila += [(Path(e.path), nivel - 1) for e in hijos.values()
                     if e.name not in ('.git', 'node_modules', 'Temp') and not es_enlace(e) and e.is_dir(follow_symlinks=False)]
    return sorted(res)


def perfil_abierto(perfil: Path, procesos: str) -> bool:
    """El navegador mantiene `lockfile` mientras vive; además se mira si algún proceso nombra el perfil."""
    return (perfil / 'lockfile').exists() or str(perfil).lower().replace('\\', '/') in procesos.replace('\\', '/')


def caches_de_perfil(perfil: Path) -> list[Path]:
    subs = [d for d in perfil.iterdir() if d.is_dir() and (d.name == 'Default' or d.name.startswith('Profile '))]
    return [d / c for d in subs for c in CACHES_PERFIL if (d / c).is_dir()]


def limpiar_perfiles(perfiles: list[Path], procesos: str, minimo: int, de_verdad: bool) -> int:
    """Vacía la caché web de los perfiles cerrados. Sin lista de procesos no toca ninguno."""
    total = 0
    for perfil in perfiles if procesos else []:
        try:
            if perfil_abierto(perfil, procesos):
                continue
            medidas = [(c, tamano(c)) for c in caches_de_perfil(perfil)]
        except OSError:
            continue
        size = sum(n for _, n in medidas)
        if size < minimo:
            continue
        print(f"{'borro' if de_verdad else 'borraría'} caché web {perfil} ({size / 1e9:.1f} GB)")
        for cache, n in medidas:
            if (perfil / 'lockfile').exists():  # se ha abierto mientras tanto
                break
            if not de_verdad or borrar(cache):
                total += n
    return total


def cache_npm() -> Path | None:
    base = os.environ.get('LOCALAPPDATA')
    ruta = Path(base) / 'npm-cache' / '_cacache' if base else None
    return ruta if ruta and ruta.is_dir() else None


def a_revisar_en_tmp(tmp: Path, dias: float = 30, minimo: int = 100_000_000) -> list[tuple[Path, int]]:
    """Entradas grandes y viejas de C:/tmp: solo se informan, nunca se borran."""
    limite = time.time() - dias * 86400
    res = []
    for p in (tmp.iterdir() if tmp.is_dir() else []):
        try:
            if p.stat().st_mtime <= limite and (n := tamano(p)) >= minimo:
                res.append((p, n))
        except OSError:
            continue
    return res


def tamano(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.stat(os.path.join(base, name)).st_size
            except OSError:
                continue
    return total


def borrar(path: Path) -> bool:
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        return True
    except OSError:  # algún fichero en uso: se borra lo que se pueda y se reintenta en la siguiente pasada
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        return not path.exists()


def ruta_de_log(valor: str) -> Path | None:
    """El log solo se escribe junto a la copia instalada o dentro del repo: nunca en una ruta arbitraria."""
    ruta = Path(valor).resolve()
    for raiz in (COPIA.resolve(), ROOT.resolve()):
        if ruta.is_relative_to(raiz):
            return ruta
    return None


def copiar_piezas(destino: Path) -> None:
    for name in PIEZAS:
        origen = Path(__file__).with_name(name)
        if origen.is_dir():
            shutil.copytree(origen, destino / name, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
        else:
            shutil.copy2(origen, destino / name)


def instalar() -> int:
    """Copia los scripts fuera del repo (un worktree se borra al fusionar) y, si no existe, programa la tarea cada 3 h."""
    COPIA.mkdir(parents=True, exist_ok=True)
    copiar_piezas(COPIA)
    repo = Path(subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=ROOT,
                               capture_output=True, text=True, check=True, **SIN_VENTANA).stdout.strip()).parent
    (COPIA / 'repo.txt').write_text(str(repo), encoding='utf-8')
    # pythonw: sin ventana de consola cada 3 horas; la salida va a limpieza.log (--log).
    pyw = Path(sys.executable).with_name('pythonw.exe')
    py = pyw if pyw.is_file() else Path(sys.executable)
    texto = LANZADOR.format(repo=repo, python=py, git=shutil.which('git') or 'git',
                            rutas=' '.join(f'scripts/{n}' for n in PIEZAS))
    (COPIA / 'ejecutar.cmd').write_text(texto, encoding='utf-8', newline='\r\n')
    existe = subprocess.run(['schtasks', '/Query', '/TN', TAREA], capture_output=True, **SIN_VENTANA).returncode == 0
    if existe:  # se respeta cómo la lanza (sin ventana): solo se renueva lo que ejecuta
        print(f'{TAREA}: ya programada; copia y lanzador renovados')
        return 0
    accion = f'cmd.exe /c "{COPIA / "ejecutar.cmd"}"'
    r = subprocess.run(['schtasks', '/Create', '/F', '/TN', TAREA, '/SC', 'HOURLY', '/MO', '3', '/TR', accion],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', **SIN_VENTANA)
    print((r.stdout or r.stderr).strip())
    return r.returncode


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--borrar', action='store_true')
    p.add_argument('--instalar', action='store_true')
    p.add_argument('--simulacro', action='store_true', help='lista lo que borraría y no borra nada')
    p.add_argument('--horas', type=float, default=float(os.environ.get('LIMPIEZA_HORAS', 24)))
    p.add_argument('--minimo-gb', type=float, default=float(os.environ.get('LIMPIEZA_MINIMO_GB', 25)))
    p.add_argument('--horas-cache', type=float, default=HORAS_CACHE)
    p.add_argument('--minimo-cache-mb', type=float, default=MINIMO_CACHE_MB)
    p.add_argument('--sin-worktrees', action='store_true')
    p.add_argument('--log', help='añadir la salida a este fichero (la tarea corre con pythonw, sin consola)')
    a = p.parse_args(argv)
    if a.simulacro and a.borrar:
        p.error('--simulacro y --borrar son excluyentes')
    if a.log:
        log = ruta_de_log(a.log)
        if log is None:
            print(f'--log debe ir dentro de {COPIA} o del repo', file=sys.stderr)
            return 1
        sys.stdout = sys.stderr = open(log, 'a', encoding='utf-8', buffering=1)  # noqa: SIM115 vive todo el proceso
    if a.instalar:
        return instalar()
    if not a.sin_worktrees:
        script = Path(__file__).with_name('worktrees.py')
        # Todos los repos hermanos (C:/GIT/*): los worktrees de automatizasinhumo o RRSS también ocupan disco.
        hermanos = sorted(d for d in ROOT.parent.iterdir() if (d / '.git').is_dir()) if ROOT.parent.is_dir() else []
        cmd = [sys.executable, str(script), 'limpiar'] + (['--borrar'] if a.borrar else [])
        # Disco justo antes de empezar: también salen los worktrees de PR abiertas ya en origin e inactivos.
        if shutil.disk_usage(ROOT).free / 1e9 < a.minimo_gb:
            cmd.append('--presion')
        cmd += [x for d in hermanos for x in ('--repo', str(d))]
        subprocess.run(cmd, cwd=ROOT, env={**os.environ, 'WEB_ESCRITOR_REPO': str(ROOT), 'PYTHONIOENCODING': 'utf-8'},
                       stdout=sys.stdout, stderr=sys.stderr, **SIN_VENTANA)
    procesos = lineas_de_procesos()
    cachelib = 0
    for path in caches_viejas(Path.home(), a.horas_cache, procesos):
        size = tamano(path)
        print(f"{'borro' if a.borrar else 'borraría'} caché {path} ({size / 1e9:.1f} GB)")
        if not a.borrar or borrar(path):
            cachelib += size
    cachelib += limpiar_perfiles(perfiles_de_navegador(bases_de_perfiles()), procesos, int(a.minimo_cache_mb * 1e6), a.borrar)
    if shutil.disk_usage(ROOT).free / 1e9 < a.minimo_gb and (npm := cache_npm()):
        size = tamano(npm)
        print(f"{'borro' if a.borrar else 'borraría'} caché npm {npm} ({size / 1e9:.1f} GB)")
        if not a.borrar or borrar(npm):
            cachelib += size
    for path, size in a_revisar_en_tmp(Path(os.environ.get('LIMPIEZA_TMP_REVISAR', 'C:/tmp'))):
        print(f'revisar a mano (no se borra) {path} ({size / 1e9:.1f} GB)')
    temp = Path(tempfile.gettempdir())  # la Temp del usuario (TEMP/TMPDIR), no una ruta fija compartida
    liberado = 0
    for path in candidatos(temp, a.horas, procesos):
        size = tamano(path)
        if a.borrar and not borrar(path):
            continue
        liberado += size
    libre = shutil.disk_usage(ROOT).free / 1e9
    verbo = 'liberados' if a.borrar else 'liberables (--borrar)'
    print(time.strftime('%Y-%m-%d %H:%M'), end=' ')
    print(f'cachés: {cachelib / 1e9:.1f} GB {verbo}; %TEMP%: {liberado / 1e9:.1f} GB {verbo}; libres en disco: {libre:.1f} GB')
    if libre < a.minimo_gb:
        print(f'AVISO: menos de {a.minimo_gb:.0f} GB libres')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
