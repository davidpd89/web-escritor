"""Lanzador de un carril web propio: estado, perfil y puerto explícitos; Edge se cierra entre tandas (salvo
Copilot, que lo conserva para no perder la sesión ni el chat: MANTENER_EDGE).

No adopta navegadores abiertos ni cambia el checkout. --una-tanda permite una ejecución acotada.
Sin esa opción mantiene el carril activo; las reservas de --out lo coordinan con otros trabajadores.
"""
import argparse
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

from meta_control import file_lock
import meta_web

ROOT = Path(__file__).resolve().parents[1]
PROVEEDORES = {'gemini-web': 'gemini-web', 'copilot-web': 'copilot-web', 'meta': 'meta'}


def parte_valida(texto):
    """K/N con enteros: lo único que llega a la línea de órdenes del hijo (Sonar S8705, inyección de argumentos)."""
    m = re.fullmatch(r'(\d{1,3})/(\d{1,3})', texto)
    if not m or int(m[1]) >= int(m[2]):
        raise argparse.ArgumentTypeError('--parte es K/N con 0 <= K < N, p. ej. 0/2')
    return f'{int(m[1])}/{int(m[2])}'


def orden(args):
    # Cada valor va pegado a su opción (--opcion=valor): ninguno puede pasar por una opción nueva del hijo
    # (Sonar S8705, inyección de argumentos), y los números salen de int()/float(), no del texto recibido.
    puerto = int(args.puerto)
    result = [sys.executable.replace('pythonw.exe', 'python.exe'), '-u',
              str(ROOT / 'scripts/reading-texts.py'), 'run', f'--proveedor={PROVEEDORES[args.proveedor]}',
              f'--port={puerto}', f'--meta-port={puerto}',
              f'--estado={args.estado}', f'--out={args.out}', f'--hours={float(args.horas)}',
              f'--worker-id={puerto}', '--refresh-data', '--autores-si-vacio']
    if args.parte:
        result.append(f'--parte={parte_valida(args.parte)}')
    if args.desde_final:
        result.append('--desde-final')
    if getattr(args, 'agrupar_autor', False):
        result.append('--agrupar-autor')
    if getattr(args, 'batch', None) is not None:
        result += ['--batch', str(args.batch)]
    return result


def lanzar_hijo(args):
    # CREATE_NO_WINDOW no hereda implícitamente los handles redirigidos del padre en Windows.
    # La tarea guardaba fichas pero sus logs solo tenían las cabeceras, sin lotes ni errores del driver.
    # Sonar pythonsecurity:S8705 marcado como seguro (guía de Sonar: «Safe»/NOSONAR tras revisión): el ejecutable es
    # sys.executable y el script es scripts/reading-texts.py (rutas propias); argv es una lista (sin shell) y cada valor
    # de usuario va pegado a su opción (--opcion=valor), con int()/float() y --parte validada por regex K/N, así que
    # ningún valor puede abrir una opción nueva del hijo. El lanzador solo lo ejecuta el propio operador en local.
    cmd = orden(args)
    return subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr, creationflags=subprocess.CREATE_NO_WINDOW)  # NOSONAR


def cerrar_edge_huerfano(args):
    """18/12: si se mata el bucle sin pasar por su finally (reinicio de la tarea), su Edge queda abierto y cada tanda
    fallaba con «puerto ocupado» para siempre. Solo se cierra el Edge cuyo perfil es el propio del carril (nunca otro
    Edge que use el puerto); True si el puerto queda libre."""
    previous = os.environ.get('META_EDGE_PROFILE')
    os.environ['META_EDGE_PROFILE'] = str(args.perfil)
    try:
        if not meta_web.matar_perfil(args.puerto):
            return False
    finally:
        if previous is None:
            os.environ.pop('META_EDGE_PROFILE', None)
        else:
            os.environ['META_EDGE_PROFILE'] = previous
    for _ in range(20):
        if not meta_web.puerto_abierto(args.puerto):
            print(f'Edge huérfano del perfil propio cerrado en {args.puerto}', flush=True)
            return True
        time.sleep(0.5)
    return False


SIN_AVANCE_S = 30 * 60  # un turno dura como mucho 20 min y cada turno escribe una línea al acabar
# Copilot acota cada turno a 6 min (copilot_web.TURNO_MAX_S): 15 min sin escribir ya es un cuelgue (19/12: tres
# cuelgues de 30 min en una tarde dejaban el carril parado media hora cada vez).
SIN_AVANCE_POR_PROVEEDOR = {'copilot-web': 15 * 60}


def tamano_salida(stream=None):
    """Bytes escritos en el registro del carril; None si la salida no es un fichero (consola o tubería)."""
    stream = stream or sys.stdout
    try:
        st = os.fstat(stream.fileno())
    except (OSError, ValueError, AttributeError):
        return None
    return st.st_size if stat.S_ISREG(st.st_mode) else None


def esperar_hijo(child, plazo_s, sin_avance_s=SIN_AVANCE_S, medir=tamano_salida, clock=time.monotonic, paso_s=60):
    """Espera al hijo con dos límites: el plazo de la tanda y el tiempo sin escribir nada en el registro.

    18/12: el hijo de Copilot 9264 se quedó 25 min dentro de una llamada de Playwright sin plazo, con 6 libros
    reservados, y solo lo habría cortado el plazo de la tanda (1 h 7 min). Un hijo que no escribe en 30 min está
    colgado: se corta y la siguiente tanda arranca con navegador nuevo."""
    fin = clock() + plazo_s
    ultimo, desde = medir(), clock()
    while True:
        try:
            return child.wait(timeout=max(0.0, min(paso_s, fin - clock())))
        except subprocess.TimeoutExpired:
            pass
        if clock() >= fin:
            print('Tanda fuera de plazo; se cierra el árbol del hijo y el perfil propio', flush=True)
            return 124
        actual = medir()
        if actual is None or actual != ultimo:
            ultimo, desde = actual, clock()
        elif clock() - desde >= sin_avance_s:
            print(f'Hijo sin escribir nada en {sin_avance_s // 60} min: colgado, se cierra y se reinicia la tanda',
                  flush=True)
            return 125


# 19/12 (David): Copilot pierde la sesión del chat con cada Edge nuevo y vuelve a pedir el PingID; su Edge se conserva
# entre tandas (la pestaña con el chat sigue abierta y el hijo siguiente la adopta). Se cierra si el hijo se colgó
# (125), si la tanda falla o si Edge deja de responder.
MANTENER_EDGE = {'copilot-web'}


def edge_vivo(browser, puerto):
    try:
        return browser is not None and browser.poll() is None and meta_web.edge_responde(puerto, timeout=2)
    except Exception:  # proceso o CDP en mal estado: se trata como muerto
        return False


def tanda(args, vivo=None):
    """El puerto debe estar libre (salvo el Edge propio que se conserva en vivo). Solo se cierran los procesos del
    perfil propio lanzado aquí."""
    vivo = {} if vivo is None else vivo
    mantener = args.proveedor in MANTENER_EDGE
    browser = vivo.pop('browser', None)
    if browser is not None and not (mantener and edge_vivo(browser, args.puerto)):
        cerrar_edge(browser, args)
        browser = None
    if browser is None and meta_web.puerto_abierto(args.puerto) and not cerrar_edge_huerfano(args):
        raise RuntimeError(f'Puerto {args.puerto} ocupado; no se adopta ni se cierra')
    child = None
    code = None
    previous = os.environ.get('META_EDGE_PROFILE')
    os.environ['META_EDGE_PROFILE'] = str(args.perfil)
    try:
        if browser is None:
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            browser = subprocess.Popen([meta_web.EDGE, *meta_web.edge_args(args.puerto), 'about:blank'],
                startupinfo=startup, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(40):
                if meta_web.edge_responde(args.puerto, timeout=1):
                    break
                time.sleep(1)
            else:
                raise RuntimeError('Edge propio no responde')
        else:
            print(f'Edge propio conservado en {args.puerto} (misma sesión y chat)', flush=True)
        child = lanzar_hijo(args)
        # El plazo del bucle solo se comprueba entre lotes: también acotar un driver/fetch bloqueado.
        code = esperar_hijo(child, args.horas * 3600 + 420,
                            sin_avance_s=SIN_AVANCE_POR_PROVEEDOR.get(args.proveedor, SIN_AVANCE_S))
        return code
    finally:
        try:
            try:
                if child is not None and child.poll() is None:
                    subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], capture_output=True, timeout=30)
                    child.wait(timeout=30)
            finally:
                if mantener and code is not None and code != 125 and edge_vivo(browser, args.puerto):
                    vivo['browser'] = browser
                elif browser is not None:
                    cerrar_edge(browser, args)
        finally:
            if previous is None:
                os.environ.pop('META_EDGE_PROFILE', None)
            else:
                os.environ['META_EDGE_PROFILE'] = previous


def cerrar_edge(browser, args):
    """Cierra el árbol del Edge propio y lo que quede de su perfil."""
    previous = os.environ.get('META_EDGE_PROFILE')
    os.environ['META_EDGE_PROFILE'] = str(args.perfil)
    try:
        try:
            subprocess.run(['taskkill', '/PID', str(browser.pid), '/T', '/F'], capture_output=True, timeout=30)
            browser.wait(timeout=30)
        finally:
            meta_web.matar_perfil(args.puerto)
    finally:
        if previous is None:
            os.environ.pop('META_EDGE_PROFILE', None)
        else:
            os.environ['META_EDGE_PROFILE'] = previous


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proveedor', choices=sorted(PROVEEDORES), required=True)
    parser.add_argument('--puerto', type=int, required=True)
    parser.add_argument('--perfil', type=Path, required=True)
    parser.add_argument('--estado', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--horas', type=float, default=1)
    parser.add_argument('--parte', type=parte_valida)
    parser.add_argument('--desde-final', action='store_true')
    parser.add_argument('--agrupar-autor', action='store_true')
    parser.add_argument('--batch', type=int, help='5; con --agrupar-autor: 20')
    parser.add_argument('--una-tanda', action='store_true')
    args = parser.parse_args(argv)
    if not 1 <= args.puerto <= 65535 or args.horas <= 0:
        parser.error('Puerto u horas no válidos')
    if args.batch is not None and args.batch < 1:
        parser.error('--batch debe ser positivo')
    for key in ('perfil', 'estado', 'out'):
        setattr(args, key, getattr(args, key).resolve())
    args.estado.parent.mkdir(parents=True, exist_ok=True)
    # La lease pertenece al lanzador, separada de las leases de lotes del driver.
    try:
        with file_lock(str(args.estado) + '.launcher.lock', blocking=False):
            vivo = {}
            try:
                while True:
                    print(f'--- {time.strftime("%Y-%m-%d %H:%M:%S")} {args.proveedor} {args.puerto}', flush=True)
                    try:
                        code = tanda(args, None if args.una_tanda else vivo)
                    except Exception as exc:  # sin mensajes de sesión ni datos de página en el log del supervisor
                        print(f'Tanda interrumpida: {type(exc).__name__}', flush=True)
                        code = 1
                    if args.una_tanda:
                        return code
                    # Fin de plazo (124) con Edge conservado: se sigue al momento, sin perder la sesión.
                    time.sleep(5 if code in (0, 124) else 60)
            finally:
                if vivo.get('browser') is not None:
                    cerrar_edge(vivo.pop('browser'), args)
    except BlockingIOError:
        print('Ya existe un lanzador para este estado', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
