"""Bucle de textos con Meta AI que se mantiene solo (11/12/2026).

El 10/12 a las 18:23 se cayó el Edge 9265 y el bucle de Meta no volvió a producir (1048 textos ese día, 0 al
siguiente) hasta que alguien lo miró. Este supervisor cubre la clase de fallo, no el caso:

- El Edge (cerrado, colgado o sin sesión) lo recupera `scripts/meta_web.py` dentro de cada lote; aquí se vigila lo que
  queda fuera: que el proceso del bucle muera (como el 10/12) o se quede sin progreso.
- Trabaja en tandas de TANDA_H horas. Entre tandas actualiza su árbol a `origin/main` (fetch + checkout desvinculado,
  como `bucle.py`), de modo que un cambio fusionado entra sin reiniciar a mano. Si el propio supervisor cambió, se
  relanza con el código nuevo.
- Un proceso que muere se relanza con espera creciente (1, 2, 5 y 10 min) para no girar en vacío si algo está roto.
- Un proceso vivo sin una sola línea nueva en el registro durante SIN_PROGRESO_S se mata (con su árbol y el Edge de su
  perfil) y se relanza.
- Si Meta pide iniciar sesión, `meta_web` avisa por ntfy y sigue probando cada pocos minutos; el supervisor no hace más.

Escribe los textos en la carpeta del bucle de ChatGPT (`META_OUT`, por defecto la de wt-textos-bucle): la publicación de
las 21 h de ese bucle los recoge. Los lotes se reparten con las reservas de esa carpeta, sin pisarse.

Uso (tarea `web-escritor-textos-meta`): pythonw -u scripts\\meta_bucle.py
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from meta_control import Control

sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
import proceso as proceso_ci  # noqa: E402  (git con plazo que mata el árbol entero)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
SALIDA = Path(os.environ.get('META_OUT', r'C:\GIT\wt-textos-bucle\.local\reading-texts\out'))
REGISTRO = ROOT / '.local/reading-texts/bucle_meta.log'
PID = ROOT / '.local/reading-texts/bucle_meta.pid'
TANDA_H = 1.0
SIN_PROGRESO_S = 90 * 60   # un lote dura hasta ~1 h con sus turnos; más de 90 min sin escribir nada es un proceso colgado
SONDEO_S = 30
ESPERAS = (60, 120, 300, 600)
MUERTE_RAPIDA_S = 180      # una tanda que muere antes de esto con error cuenta como fallo seguido


def ahora():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def log(texto):
    print(f'--- {ahora()} {texto}', flush=True)


def huella(ruta):
    try:
        return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()
    except OSError:
        return ''


def espera_tras_fallo(fallos):
    """Espera creciente tras fallos seguidos de la tanda: 1, 2, 5 y 10 min (tope)."""
    return ESPERAS[min(max(fallos, 1), len(ESPERAS)) - 1]


def refrescar_arbol(root=ROOT, ejecutar=proceso_ci.run, ahora_s=time.time):
    """Deja el árbol en `origin/main` (los cambios fusionados entran sin reiniciar a mano). True si quedó actualizado.
    Un `index.lock` de más de 1 h es de un git muerto y se aparta (mismo criterio que bucle.py). Un fallo de git no
    para el bucle: sigue con el árbol que tenga. Los cambios versionados se conservan en una rama local de
    respaldo antes del checkout; nunca se usa la pila compartida de stash ni un checkout forzado."""
    fase = 'git-dir'
    def git(*args):
        return ejecutar(['git', *args], cwd=root, check=True, timeout=300, capture_output=True,
                        text=True, encoding='utf-8', errors='replace').stdout.strip()
    try:
        lock = Path(ejecutar(['git', 'rev-parse', '--absolute-git-dir'], cwd=root, capture_output=True, text=True,
                             encoding='utf-8', timeout=60).stdout.strip()) / 'index.lock'
        if lock.exists() and ahora_s() - lock.stat().st_mtime > 3600:
            os.replace(lock, str(lock) + '.caducado')
            log('index.lock caducado, apartado')
        fase = 'fetch'
        git('fetch', '-q', 'origin', 'main')
        fase = 'respaldo'
        if git('status', '--porcelain', '--untracked-files=no'):
            rama = f'respaldo/meta-{datetime.now():%Y%m%d-%H%M%S-%f}-{os.getpid()}'
            git('switch', '-q', '-c', rama)
            # El índice puede contener una versión distinta tanto de HEAD como del árbol: conservarla antes de add.
            if git('diff', '--cached', '--name-only', '-z', '--no-renames'):
                git('commit', '-qm', 'Respaldo local del índice operativo Meta antes de actualizar')
            git('add', '-u')
            if git('diff', '--cached', '--name-only', '-z', '--no-renames'):
                git('commit', '-qm', 'Respaldo local del árbol operativo Meta antes de actualizar')
            log(f'cambios locales conservados en {rama} ({git("rev-parse", "HEAD")})')
        fase = 'checkout'
        git('checkout', '-q', '--detach', 'origin/main')
        log(f'árbol actualizado a origin/main ({git("rev-parse", "HEAD")})')
        return True
    except Exception as exc:  # noqa: BLE001 - sin red o con git ocupado se sigue con el árbol actual
        log(f'árbol sin actualizar en {fase}: {type(exc).__name__}')
        return False


def orden_tanda(horas, puerto, salida=SALIDA, estado=None, agrupar_autor=False, batch=None):
    orden = [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(SCRIPTS / 'reading-texts.py'), 'run',
            '--proveedor', 'meta', '--meta-port', str(puerto), '--out', str(salida), '--refresh-data',
            '--hours', f'{horas:.2f}', '--wait-min', '20', '--worker-id', '1']
    if estado is not None:
        orden += ['--estado', str(estado)]
    if agrupar_autor:
        orden.append('--agrupar-autor')
    if batch is not None:
        orden += ['--batch', str(batch)]
    return orden


def matar_arbol(proceso, puerto, ejecutar=subprocess.run):
    """Mata el proceso y sus hijos y cierra el Edge de su perfil (nunca otros Edge)."""
    ejecutar(['taskkill', '/PID', str(proceso.pid), '/T', '/F'], capture_output=True)
    sys.path.insert(0, str(SCRIPTS))
    import meta_web
    Control(puerto).when_idle(lambda: meta_web.matar_perfil(puerto))


def tanda(horas, puerto, popen=subprocess.Popen, dormir=time.sleep, reloj=time.time, mtime=None, matar=matar_arbol,
          registro=None, salida=SALIDA, estado=None, agrupar_autor=False, batch=None):
    """Una tanda de `reading-texts.py run --proveedor meta`. Devuelve su código, o None si se mató por falta de
    progreso (el registro no crece en SIN_PROGRESO_S)."""
    registro = registro or REGISTRO
    mtime = mtime or (lambda: registro.stat().st_mtime if registro.exists() else 0)
    with open(registro, 'a', encoding='utf-8', buffering=1) as stream:
        proceso = popen(orden_tanda(horas, puerto, salida, estado, agrupar_autor, batch), cwd=ROOT,
                        stdout=stream, stderr=stream,
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        visto, desde = mtime(), reloj()
        while proceso.poll() is None:
            dormir(SONDEO_S)
            actual = mtime()
            if actual != visto:
                visto, desde = actual, reloj()
            elif reloj() - desde > SIN_PROGRESO_S:
                if Control(puerto).remaining() > 0:
                    # Dormir por Retry-After no es un cuelgue ni autoriza a reiniciar el perfil.
                    desde = reloj()
                    continue
                log(f'sin progreso en {SIN_PROGRESO_S // 60} min: se mata y se relanza')
                matar(proceso, puerto)
                proceso.wait()
                return None
        return proceso.returncode


def otro_vivo(pid_file=PID):
    """True si ya hay un supervisor vivo (la tarea tiene IgnoreNew, pero un arranque a mano no)."""
    try:
        pid = int(pid_file.read_text(encoding='utf-8').strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return False
    from salida_windows import pid_en_tasklist
    return pid_en_tasklist(pid)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--meta-port', '--puerto', type=int, default=int(os.environ.get('META_PUERTO', '9265')))
    ap.add_argument('--estado', type=Path, default=os.environ.get('META_ESTADO') or None,
                    help='estado exclusivo; también determina los ficheros .log y .pid del supervisor')
    ap.add_argument('--out', type=Path, default=SALIDA)
    ap.add_argument('--perfil', type=Path, default=os.environ.get('META_EDGE_PROFILE'))
    ap.add_argument('--tanda-h', type=float, default=float(os.environ.get('META_TANDA_H', TANDA_H)))
    ap.add_argument('--una-tanda', action='store_true', help='una sola tanda y salir (pruebas)')
    ap.add_argument('--agrupar-autor', action='store_true', default=os.environ.get('META_AGRUPAR_AUTOR') == '1')
    ap.add_argument('--batch', type=int, default=os.environ.get('META_BATCH') or None,
                    help='5; con --agrupar-autor: 20')
    args = ap.parse_args(argv)
    if args.batch is not None and args.batch < 1:
        ap.error('--batch debe ser positivo')
    args.out = args.out.resolve()
    if args.perfil:
        os.environ['META_EDGE_PROFILE'] = str(args.perfil.resolve())
    estado = args.estado.resolve() if args.estado else None
    reg = Path(str(estado) + '.log') if estado else REGISTRO
    pid = Path(str(estado) + '.pid') if estado else PID
    reg.parent.mkdir(parents=True, exist_ok=True)
    registro = open(reg, 'a', encoding='utf-8', buffering=1)  # skipcq: PTC-W6004 - vive lo que el proceso
    sys.stdout = sys.stderr = registro
    if not os.environ.get('META_BUCLE_HIJO') and otro_vivo(pid):
        log('ya hay un supervisor de Meta vivo: salgo')
        return 0
    pid.write_text(str(os.getpid()), encoding='utf-8')
    inicial, fallos = huella(__file__), 0
    log(f'supervisor de Meta (Edge {args.meta_port}, tandas de {args.tanda_h} h)')
    while True:
        refrescar_arbol()
        if huella(__file__) != inicial:
            log('el supervisor ha cambiado en main: se relanza con el código nuevo')
            registro.flush()
            return subprocess.call([sys.executable, '-u', str(Path(__file__).resolve())]
                                   + (['--una-tanda'] if args.una_tanda else []),
                                   env={**os.environ, 'META_BUCLE_HIJO': '1', 'META_PUERTO': str(args.meta_port),
                                        'META_TANDA_H': str(args.tanda_h), 'META_OUT': str(args.out.resolve()),
                                        'META_ESTADO': str(estado) if estado else '',
                                        'META_AGRUPAR_AUTOR': '1' if args.agrupar_autor else '0',
                                        'META_BATCH': str(args.batch) if args.batch is not None else ''},
                                   stdout=registro, stderr=registro,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        inicio = time.time()
        log(f'tanda de {args.tanda_h} h')
        codigo = tanda(args.tanda_h, args.meta_port, registro=reg, salida=args.out, estado=estado,
                       agrupar_autor=args.agrupar_autor, batch=args.batch)
        log(f'fin de la tanda ({codigo})')
        if args.una_tanda:
            return 0 if codigo == 0 else 1
        if codigo == 0 or time.time() - inicio > MUERTE_RAPIDA_S:
            fallos = 0
            continue
        fallos += 1
        pausa = espera_tras_fallo(fallos)
        log(f'fallo {fallos} seguido: espero {pausa // 60} min')
        time.sleep(pausa)


if __name__ == '__main__':
    raise SystemExit(main())
