"""Un solo carril de textos con IA: un proceso y un Edge trabajando a la vez, cambiando de IA cuando una no puede más.

24/12/2026 (David): cinco IA a la vez (dos Meta, Gemini, Copilot y ChatGPT, más el de autores) ocupaban ~6 GB y dejaban
el equipo sin memoria para probar la web. «Un solo explorador, y si se bloquea utilizas otro»: Meta hace las fichas; si
se queda sin cupo, Gemini; si tampoco, ChatGPT, y Copilot de reserva. En cuanto a la primera se le pasa la pausa,
vuelve a ella.

Cada turno es un `reading-texts.py run --salir-sin-cupo` de TURNO_H horas: libros próximos y recientes primero, después
los anteriores, y cada INTERCALAR lotes una ficha de autor o de editorial. Cómo acaba el turno decide el siguiente:

- 0 o 124 (acabó su hora): se vuelve a elegir desde la primera IA disponible.
- 76 (sin cupo o sin sesión): esa IA descansa PAUSA_CUPO_S, o lo que diga su control de pausa, y sigue otra.
- 77 (contesta y no se guarda nada), 125 (colgada) u otro error: descansa PAUSA_FALLO_S, el doble cada vez que se repite.

Entre turno y turno, cada RESENAS_CADA_S, un lote de reseñas de lectores (scripts/resenas_lectores.py): lee opiniones y
las escribe con ChatGPT, abre y cierra su propio Edge y se publica una vez al día.

La publicación de las 21 h también sale de aquí, en segundo plano, para que un cambio de IA no la corte.

Uso (lo lanza la tarea web-escritor-textos): python -u scripts/textos_carril_unico.py --hasta 23.5
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import meta_web
from meta_control import Control, atomic_json, file_lock
from textos_web_bucle import esperar_hijo

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local/reading-texts'
SERVICIO = Path(r'C:\GIT\web-escritor\.worktrees\gemini-verificacion-1213\.local\gemini-meta')  # perfiles con sesión
TURNO_H = 1.0
INTERCALAR = 2  # 25/12: los libros ya tienen ficha (solo se renuevan) y a unos 1.700 autores les falta; con 4 salían 2 o 3 por hora
PAUSA_CUPO_S = 60 * 60
PAUSA_FALLO_S = 20 * 60
PAUSA_MAX_S = 4 * 3600
HORAS_PUBLICAR = [21]
SIN_CUPO, SIN_FRUTO = 76, 77
RESENAS_N = 6
RESENAS_CADA_S = 3600
RESENAS_PLAZO_S = 40 * 60
RESENAS_PUBLICAR = 20  # una PR al día desde esta hora: antes que la de las fichas


@dataclass(frozen=True)
class IA:
    nombre: str
    proveedor: str
    puerto: int
    lote: int
    perfil: Path | None = None  # None: el Edge lo abre y lo cierra el propio driver (ChatGPT, chatgpt_edge)
    conservar: bool = False     # Copilot pide el PingID con cada Edge nuevo: el suyo no se cierra


# Orden de David: Meta, Gemini, ChatGPT. Copilot, el último: su Edge ya está abierto por la sesión y solo cuesta el turno.
IAS = (
    IA('meta', 'meta', 9239, 20, SERVICIO / 'perfil-meta'),
    IA('gemini', 'gemini-web', 9267, 5, SERVICIO / 'perfil-gemini'),
    IA('chatgpt', 'chatgpt', 9240, 5),
    IA('copilot', 'copilot-web', 9264, 6, Path.home() / '.edge-copilot-9264', True),
)


def aviso(texto):
    print(f'--- {datetime.now():%Y-%m-%d %H:%M} {texto}', flush=True)


# ---------------------------------------------------------------- qué IA toca

def elegir(ias, pausas, ahora):
    """La primera de la lista que no está en pausa; None si todas descansan."""
    return next((ia for ia in ias if pausas.get(ia.nombre, {}).get('hasta', 0) <= ahora), None)


def anotar(ia, codigo, pausas, ahora, resto=0):
    """Actualiza las pausas según cómo acabó el turno y devuelve los segundos que descansa esa IA (0 = ninguno)."""
    if codigo in (0, 124):
        pausas.pop(ia.nombre, None)
        return 0
    veces = pausas.get(ia.nombre, {}).get('veces', 0) + 1
    if codigo == SIN_CUPO:
        espera = max(PAUSA_CUPO_S, resto)
    else:
        espera = min(PAUSA_FALLO_S * 2 ** (veces - 1), PAUSA_MAX_S)
    pausas[ia.nombre] = {'hasta': ahora + espera, 'veces': veces, 'codigo': codigo}
    return espera


def orden(ia, out, horas):
    cmd = [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(ROOT / 'scripts/reading-texts.py'), 'run',
           f'--proveedor={ia.proveedor}', f'--port={ia.puerto}', f'--out={out}', f'--hours={horas:.2f}',
           f'--batch={ia.lote}', f'--worker-id={ia.puerto}', f'--estado={LOCAL / f"carril-{ia.nombre}.json"}',
           '--agrupar-autor', '--refresh-data', '--salir-sin-cupo', f'--intercalar={INTERCALAR}']
    if ia.proveedor == 'meta':
        cmd.append(f'--meta-port={ia.puerto}')
    return cmd


# ---------------------------------------------------------------- un turno

def abrir(ia, lanzar=subprocess.Popen, dormir=time.sleep):
    """Edge del perfil de esa IA. Uno propio que ya responde se aprovecha (Copilot); si no responde, se rehace."""
    if ia.perfil is None:
        return
    if meta_web.puerto_abierto(ia.puerto):
        if meta_web.edge_responde(ia.puerto):
            return
        meta_web.matar_perfil(ia.puerto)
        dormir(3)
    lanzar([meta_web.EDGE, *meta_web.edge_args(ia.puerto), 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if meta_web.edge_responde(ia.puerto, timeout=1):
            return
        dormir(1)
    raise RuntimeError(f'el Edge {ia.puerto} no responde')


def turno(ia, out, horas):
    """Un turno de esa IA. Al acabar no queda su proceso ni, salvo que haya que conservarlo, su Edge."""
    previo = os.environ.get('META_EDGE_PROFILE')
    hijo = None
    if ia.perfil is not None:
        os.environ['META_EDGE_PROFILE'] = str(ia.perfil)  # abrir y cerrar solo tocan el Edge de este perfil
    try:
        abrir(ia)
        hijo = subprocess.Popen(orden(ia, out, horas), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stdout,
                                stderr=sys.stderr, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return esperar_hijo(hijo, horas * 3600 + 1200)  # el último lote puede empezar justo antes de la hora
    finally:
        if hijo is not None and hijo.poll() is None:
            subprocess.run(['taskkill', '/PID', str(hijo.pid), '/T', '/F'], capture_output=True, timeout=30)
        if ia.conservar:
            meta_web.vaciar_pestanas(ia.puerto)
        elif ia.perfil is not None:
            meta_web.matar_perfil(ia.puerto)
        if previo is None:
            os.environ.pop('META_EDGE_PROFILE', None)
        else:
            os.environ['META_EDGE_PROFILE'] = previo


# ---------------------------------------------------------------- publicación

def cargar_textos():
    spec = importlib.util.spec_from_file_location('reading_texts_carril', ROOT / 'scripts/reading-texts.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def nuevos(carpetas, desde):
    """Fichas guardadas después de `desde` en las carpetas de libros, autores y editoriales."""
    total = 0
    for carpeta in carpetas:
        try:
            total += sum(e.name.endswith('.json') and e.stat().st_mtime > desde for e in os.scandir(carpeta))
        except FileNotFoundError:
            continue
    return total


class Publicador:
    """Publica a su hora lo guardado desde la última publicación buena. Una aplazada o fallida se reintenta."""
    REINTENTO_FALLO_S = 2 * 3600

    def __init__(self, rt, out, ruta, horas=None, reloj=time.time):
        self.rt, self.ruta, self.reloj = rt, Path(ruta), reloj
        self.horas = horas or HORAS_PUBLICAR
        base = Path(out).resolve().parent.parent
        self.carpetas = [Path(out), base / 'reading-author-texts/out', base / 'reading-publisher-texts/out']
        try:
            self.estado = json.loads(self.ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.estado = {}
        self.proceso, self.reintento, self.lanzada = None, 0, 0

    def paso(self):
        """Una vuelta: recoge la que acabó y lanza la que toca. Devuelve qué hizo, para el registro y las pruebas."""
        ahora = self.reloj()
        if self.proceso is not None:
            codigo = self.proceso.poll()
            if codigo is None:
                return 'en marcha'
            self.proceso = None
            if codigo == 0:
                self.estado['hasta'] = self.lanzada
                atomic_json(self.ruta, self.estado)
                return 'publicada'
            aplazada = codigo == self.rt.PUBLISH_DEFERRED
            self.reintento = ahora + (self.rt.PUBLISH_RETRY if aplazada else self.REINTENTO_FALLO_S)
            return 'aplazada' if aplazada else 'fallida'
        fecha = datetime.fromtimestamp(ahora, ZoneInfo('Europe/Madrid'))
        vigente = self.rt.hora_fija_vigente(self.horas, fecha)
        toca = ahora >= self.reintento if self.reintento else vigente > self.estado.get('last', '')
        if not toca:
            return ''
        if not nuevos(self.carpetas, self.estado.get('hasta', 0)) and not self.rt.unpublished_verdicts():
            return ''
        self.reintento, self.lanzada = 0, ahora
        self.estado['last'] = vigente
        atomic_json(self.ruta, self.estado)
        self.proceso = self.rt.start_publish()
        return 'lanzada'

    def vigilar(self, fin, paso_s=60):
        while not fin.wait(paso_s):
            try:
                hecho = self.paso()
            except Exception as exc:  # noqa: BLE001 - publicar no puede tumbar el carril
                hecho = f'sin comprobar: {type(exc).__name__}: {exc}'
            if hecho and hecho != 'en marcha':
                aviso(f'publicación {hecho}')


# ---------------------------------------------------------------- reseñas

def orden_resenas(accion):
    return [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(ROOT / 'scripts/resenas_lectores.py'), accion,
            *(() if accion == 'publicar' else ('--n', str(RESENAS_N)))]


def lanzar_resenas(accion, plazo_s):
    hijo = subprocess.Popen(orden_resenas(accion), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        return esperar_hijo(hijo, plazo_s)
    finally:
        if hijo.poll() is None:
            subprocess.run(['taskkill', '/PID', str(hijo.pid), '/T', '/F'], capture_output=True, timeout=30)


class Resenas:
    """Un lote de reseñas entre dos turnos de fichas. 24/12/2026: su tarea aparte abría otro Edge (1 GB) a la vez que
    el del carril; David pidió un solo explorador. Un fallo aquí nunca para las fichas."""

    def __init__(self, ruta, lanzar=lanzar_resenas, reloj=time.time):
        self.ruta, self.lanzar, self.reloj, self.ultima = Path(ruta), lanzar, reloj, None
        try:
            self.publicado = json.loads(self.ruta.read_text(encoding='utf-8')).get('publicado', '')
        except (OSError, ValueError):
            self.publicado = ''

    def paso(self, quedan):
        """Hace el lote que toca; devuelve las órdenes que lanzó con su código."""
        ahora = self.reloj()
        if (self.ultima is not None and ahora - self.ultima < RESENAS_CADA_S) or quedan < RESENAS_PLAZO_S:
            return []
        self.ultima, hecho = ahora, []
        fecha = datetime.fromtimestamp(ahora, ZoneInfo('Europe/Madrid'))
        dia = fecha.date().isoformat()
        acciones = ['escanear', 'transformar'] + (['publicar'] if fecha.hour >= RESENAS_PUBLICAR and dia != self.publicado else [])
        for accion in acciones:
            codigo = self.lanzar(accion, RESENAS_PLAZO_S / 2)
            hecho.append((accion, codigo))
            if accion == 'publicar' and codigo == 0:
                self.publicado = dia
                atomic_json(self.ruta, {'publicado': dia})
        return hecho


# ---------------------------------------------------------------- bucle

def servir(args, ias=IAS, turno=turno, reloj=time.time, dormir=time.sleep, resenas=None):
    fin = reloj() + args.hasta * 3600
    ruta = LOCAL / 'carril-pausas.json'
    try:
        pausas = json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pausas = {}
    while (quedan := fin - reloj()) > 600:
        if resenas is not None:
            try:
                if hecho := resenas.paso(quedan):
                    aviso('reseñas: ' + ', '.join(f'{accion} ({codigo})' for accion, codigo in hecho))
                    quedan = fin - reloj()
            except Exception as exc:  # noqa: BLE001 - las reseñas nunca paran las fichas
                aviso(f'reseñas sin hacer: {type(exc).__name__}: {str(exc)[:200]}')
        ia = elegir(ias, pausas, reloj())
        if ia is None:
            pronto = min(p['hasta'] for p in pausas.values())
            espera = max(30, min(pronto - reloj(), quedan, 600))
            aviso('todas las IA descansan; la primera vuelve a las ' + datetime.fromtimestamp(pronto).strftime('%H:%M'))
            dormir(espera)
            continue
        aviso(f'turno de {ia.nombre} ({ia.puerto})')
        try:
            codigo = turno(ia, args.out, min(TURNO_H, quedan / 3600))
        except Exception as exc:  # noqa: BLE001 - un Edge que no abre no para el carril: sigue otra IA
            aviso(f'turno de {ia.nombre} interrumpido: {type(exc).__name__}: {str(exc)[:200]}')
            codigo = 1
        try:
            resto = Control(ia.puerto).remaining()
        except Exception:  # noqa: BLE001 - sin control de pausa, la espera normal
            resto = 0
        espera = anotar(ia, codigo, pausas, reloj(), resto)
        atomic_json(ruta, pausas)
        aviso(f'fin del turno de {ia.nombre} ({codigo})' + (f'; descansa {espera // 60:.0f} min' if espera else ''))
        dormir(5)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--hasta', type=float, default=23.5, help='horas de trabajo')
    parser.add_argument('--out', type=Path, default=LOCAL / 'out')
    args = parser.parse_args(argv)
    LOCAL.mkdir(parents=True, exist_ok=True)
    # Registro propio y en fichero: esperar_hijo mide su tamaño para saber si el turno avanza.
    sys.stdout = sys.stderr = open(LOCAL / 'carril.log', 'a', encoding='utf-8', buffering=1)  # noqa: SIM115 - dura todo el proceso
    try:
        with file_lock(LOCAL / 'carril.lock', blocking=False):
            parar = threading.Event()
            publicador = Publicador(cargar_textos(), args.out, LOCAL / 'carril-publicacion.json')
            hilo = threading.Thread(target=publicador.vigilar, args=(parar,), daemon=True)
            hilo.start()
            try:
                return servir(args, resenas=Resenas(LOCAL / 'carril-resenas.json'))
            finally:
                parar.set()
                hilo.join(5)
                if publicador.proceso is not None:
                    publicador.proceso.wait()
                    publicador.paso()
    except BlockingIOError:
        aviso('ya hay un carril en marcha')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
