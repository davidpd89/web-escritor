"""Textos con IA: un proceso por cada IA, todas a la vez, y un supervisor que las relanza y publica.

24/12/2026 (David): cinco IA a la vez ocupaban ~6 GB y se dejó una sola con relevo. 25/12/2026 (David): «ponlas a crear
fichas a todas»: Meta, Gemini, ChatGPT y Copilot trabajan a la vez, cada una en su proceso y con su registro
(carril-<ia>.log), y el límite pasa a ser el que importaba: ninguna abre turno con menos de MEMORIA_MIN_MB libres. No se
pisan: cada libro se reserva y cada autor se queda con la IA que lo empezó (reading-texts.py).

Cada turno es un `reading-texts.py run --salir-sin-cupo` de TURNO_H horas: libros próximos y recientes primero, después
los anteriores, y cada INTERCALAR lotes una ficha de autor o de editorial. Cómo acaba el turno decide el siguiente:

- 0 o 124 (acabó su hora): otro turno.
- 76 (sin cupo o sin sesión): esa IA descansa PAUSA_CUPO_S, o lo que diga su control de pausa. Las demás siguen.
- 77 (contesta y no se guarda nada), 125 (colgada) u otro error: descansa PAUSA_PRIMER_FALLO_S; si se repite, PAUSA_FALLO_S y el doble cada vez.

Entre los turnos de ChatGPT, cada RESENAS_CADA_S, un lote de reseñas de lectores (scripts/resenas_lectores.py): lee opiniones y
las escribe con ChatGPT, abre y cierra su propio Edge y se publica una vez al día.

La publicación (HORAS_PUBLICAR) sale del supervisor, en segundo plano, para que un cambio de turno no la corte.

Uso (lo lanza la tarea web-escritor-textos): python -u scripts/textos_carril_unico.py --hasta 23.5
"""
import argparse
import ctypes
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
import edge_memoria
from textos_web_bucle import esperar_hijo
from ci import proceso

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local/reading-texts'
SERVICIO = Path(r'C:\GIT\web-escritor\.worktrees\gemini-verificacion-1213\.local\gemini-meta')  # perfiles con sesión
TURNO_H = 1.0
INTERCALAR = 2  # 25/12: los libros ya tienen ficha (solo se renuevan) y a unos 1.700 autores les falta; con 4 salían 2 o 3 por hora
PAUSA_CUPO_S = 60 * 60
PAUSA_PRIMER_FALLO_S = 2 * 60  # 26/12: un Edge caído o un choque de ficheros se arregla solo en el turno siguiente, que reabre el Edge
PAUSA_FALLO_S = 20 * 60
PAUSA_MAX_S = 4 * 3600
# 25/12: a las 14 h había 838 libros recientes escritos y sin publicar, esperando a las 21 h.
HORAS_PUBLICAR = [8, 14, 21]
MEMORIA_MIN_MB = 400  # 26/12: con el catálogo en un preparador aparte (#3177) un turno ocupa ~95 MB, no 600; con 900 Copilot y Gemini no arrancaban
ESPERA_MEMORIA_S = 120
ESCALON_S = 45       # entre arranques: cada carril lee el catálogo entero (~600 MB de pico)
RELANZAR_S = 5 * 60  # un carril que acaba antes de tiempo se vuelve a lanzar
SIN_CUPO, SIN_FRUTO = 76, 77
RESENAS_N = 6
RESENAS_CADA_S = 3600
RESENAS_PLAZO_S = 40 * 60
RESENAS_PUBLICAR = 20  # una PR al día desde esta hora: antes que la de las fichas
# 26/12/2026: la clasificación (reading-classification-verdicts.py) era una tarea aparte con su Edge 9262 (~1,9 GB) a la
# vez que los carriles y hubo que pararla. Ahora, una franja tras cada turno de ChatGPT: ~8 lotes de 30 libros
# (~120 veredictos) a cambio de ~45 fichas de ChatGPT por hora (de ~150-200/h); las otras tres IA no se tocan.
CLASIF_CADA_S = 3600
CLASIF_MIN = 15
CLASIF_MEMORIA_MB = 1800  # la franja carga el catálogo entero (~850 MB) y los demás carriles necesitan sus 900
CLASIF_PLAZO_S = (CLASIF_MIN + 15) * 60  # la franja no empieza lotes pasado CLASIF_MIN; el último acaba en 10 min como mucho
# 26/12/2026: sinopsis documentada de los libros ya publicados que ninguna fuente tiene (scripts/sinopsis_documentada.py).
# Misma idea que la clasificación: una franja tras un turno de ChatGPT, con su conductor y su Edge, nunca otro. Un lote
# de 8 libros tarda ~3,5 min (medido el 26/12): ~4 lotes y ~30 libros por franja.
SINOPSIS_CADA_S = 3600
SINOPSIS_MIN = 15
SINOPSIS_PLAZO_S = (SINOPSIS_MIN + 12) * 60  # no empieza lotes pasado SINOPSIS_MIN; uno tarda ~3,5 min y como mucho 2 x 10


@dataclass(frozen=True)
class IA:
    nombre: str
    proveedor: str
    puerto: int
    lote: int
    perfil: Path | None = None  # None: el Edge lo abre y lo cierra el propio driver (ChatGPT, chatgpt_edge)
    # Copilot pide el PingID con cada Edge nuevo: el suyo no se cierra y se queda en esta página. En blanco (24/12, por
    # ahorrar sus 600 MB) no mantenía la sesión, que es para lo que está abierto (David, 27/12).
    conservar: str = ''


# 26/12/2026: con lotes de 10, Copilot tardaba por lote lo mismo que Meta con 20 (65 y 69 s) y hacía la mitad de fichas.
# Orden de arranque. Copilot conserva su Edge: solo él pide el PingID con cada uno nuevo.
IAS = (
    IA('meta', 'meta', 9239, 20, SERVICIO / 'perfil-meta'),
    IA('gemini', 'gemini-web', 9267, 10, SERVICIO / 'perfil-gemini'),
    IA('chatgpt', 'chatgpt', 9240, 20),
    IA('copilot', 'copilot-web', 9264, 20, Path.home() / '.edge-copilot-9264', 'https://copilot.cloud.microsoft/home'),
)


def aviso(texto):
    print(f'--- {datetime.now():%Y-%m-%d %H:%M} {texto}', flush=True)


def memoria_libre_mb():
    """Memoria física disponible; None si no se puede saber (fuera de Windows no se frena)."""
    if os.name != 'nt':
        return None

    class Estado(ctypes.Structure):
        _fields_ = [('largo', ctypes.c_ulong), ('uso', ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ('total', 'libre', 'pag_total', 'pag_libre', 'virt_total', 'virt_libre', 'ext')]
    e = Estado()
    e.largo = ctypes.sizeof(e)
    return e.libre // 2 ** 20 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e)) else None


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
        espera = PAUSA_PRIMER_FALLO_S if veces == 1 else min(PAUSA_FALLO_S * 2 ** (veces - 2), PAUSA_MAX_S)
    pausas[ia.nombre] = {'hasta': ahora + espera, 'veces': veces, 'codigo': codigo}
    return espera


def orden(ia, out, horas):
    cmd = [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(ROOT / 'scripts/reading-texts.py'), 'run',
           f'--proveedor={ia.proveedor}', f'--port={ia.puerto}', f'--out={out}', f'--hours={horas:.2f}',
           f'--batch={ia.lote}', f'--worker-id={ia.puerto}', f'--estado={LOCAL / f"carril-{ia.nombre}.json"}',
           '--agrupar-autor', '--refresh-data', '--salir-sin-cupo', '--autores-si-vacio',
           f'--intercalar={INTERCALAR}']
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
            meta_web.vaciar_pestanas(ia.puerto, ia.conservar)
        elif ia.perfil is not None:
            meta_web.cerrar_guardando(ia.puerto)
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

    def __init__(self, rt, out, ruta, horas=None, reloj=time.time, al_dia=lambda: None):
        self.rt, self.ruta, self.reloj, self.al_dia = rt, Path(ruta), reloj, al_dia
        self.horas = horas or HORAS_PUBLICAR
        base = Path(out).resolve().parent.parent
        self.carpetas = [Path(out), base / 'reading-author-texts/out', base / 'reading-publisher-texts/out',
                         base / 'reading-screen-texts/out', base / 'reading-saga-texts/out', base / 'reading-places/out']
        try:
            self.estado = json.loads(self.ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.estado = {}
        # 25/12: con la de las 21 h aplazada por la carga, un reinicio olvidaba el reintento y esperaba a las 8.
        self.proceso, self.reintento, self.lanzada = None, reloj() if self.estado.get('sin_acabar') else 0, 0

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
                self.estado.pop('sin_acabar', None)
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
        self.estado.update(last=vigente, sin_acabar=True)
        atomic_json(self.ruta, self.estado)
        self.al_dia()  # las reglas ya fusionadas, sin esperar al arranque de mañana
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
        self.ruta, self.lanzar, self.reloj = Path(ruta), lanzar, reloj
        try:
            guardado = json.loads(self.ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            guardado = {}
        # 25/12: la hora del último lote solo vivía en memoria y cada relanzamiento del carril volvía a contar una hora:
        # de 14 a 17 h, con cuatro relanzamientos, no hubo ningún lote de reseñas.
        self.publicado, self.ultima = guardado.get('publicado', ''), guardado.get('ultima')

    def guardar(self):
        atomic_json(self.ruta, {'publicado': self.publicado, 'ultima': self.ultima})

    def paso(self, quedan):
        """Hace el lote que toca; devuelve las órdenes que lanzó con su código."""
        ahora = self.reloj()
        if (self.ultima is not None and ahora - self.ultima < RESENAS_CADA_S) or quedan < RESENAS_PLAZO_S:
            return []
        self.ultima, hecho = ahora, []
        self.guardar()
        fecha = datetime.fromtimestamp(ahora, ZoneInfo('Europe/Madrid'))
        dia = fecha.date().isoformat()
        acciones = ['escanear', 'transformar'] + (['publicar'] if fecha.hour >= RESENAS_PUBLICAR and dia != self.publicado else [])
        for accion in acciones:
            codigo = self.lanzar(accion, RESENAS_PLAZO_S / 2)
            hecho.append((accion, codigo))
            if accion == 'publicar' and codigo == 0:
                self.publicado = dia
                self.guardar()
        return hecho


# ---------------------------------------------------------------- clasificación

def orden_clasificacion():
    return [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(ROOT / 'scripts/reading-classification-verdicts.py'),
            'run', '--carril', f'--minutos={CLASIF_MIN}']


def lanzar_clasificacion(plazo_s):
    hijo = subprocess.Popen(orden_clasificacion(), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr,
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        return esperar_hijo(hijo, plazo_s)
    finally:
        if hijo.poll() is None:
            subprocess.run(['taskkill', '/PID', str(hijo.pid), '/T', '/F'], capture_output=True, timeout=30)


class Clasificacion:
    """Una franja de veredictos de clasificación entre dos turnos de fichas, con el mismo Edge y conductor (9240). Su
    estado sigue en .local/clasificacion-veredictos/ y lo publica la publicación de las 21 h como antes. Un fallo aquí
    nunca para las fichas: lo recoge servir() y el turno siguiente es de fichas."""
    ACCION, CADA_S, PLAZO_S, MEMORIA_MB = 'clasificar', CLASIF_CADA_S, CLASIF_PLAZO_S, CLASIF_MEMORIA_MB

    def __init__(self, ruta, lanzar=None, reloj=time.time, memoria=memoria_libre_mb):
        lanzar = lanzar or type(self).lanzar_por_defecto
        self.ruta, self.lanzar, self.reloj, self.memoria = Path(ruta), lanzar, reloj, memoria
        try:
            self.ultima = json.loads(self.ruta.read_text(encoding='utf-8')).get('ultima')
        except (OSError, ValueError, AttributeError):
            self.ultima = None

    def paso(self, quedan):
        """Hace la franja que toca; devuelve [('clasificar', código)] o [] si no toca."""
        ahora = self.reloj()
        if (self.ultima is not None and ahora - self.ultima < self.CADA_S) or quedan < self.PLAZO_S:
            return []
        if (libre := self.memoria()) is not None and libre < self.MEMORIA_MB:
            return []  # sin gastar la franja: se vuelve a mirar tras el turno siguiente
        self.ultima = ahora  # antes de lanzar: una franja que cae no se repite en bucle tras cada turno
        atomic_json(self.ruta, {'ultima': self.ultima})
        return [(self.ACCION, self.lanzar(self.PLAZO_S))]

    @staticmethod
    def lanzar_por_defecto(plazo_s):
        return lanzar_clasificacion(plazo_s)


def orden_sinopsis():
    return [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(ROOT / 'scripts/sinopsis_documentada.py'),
            '--carril', f'--minutos={SINOPSIS_MIN}']


def lanzar_sinopsis(plazo_s):
    hijo = subprocess.Popen(orden_sinopsis(), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr,
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        return esperar_hijo(hijo, plazo_s)
    finally:
        if hijo.poll() is None:
            subprocess.run(['taskkill', '/PID', str(hijo.pid), '/T', '/F'], capture_output=True, timeout=30)


class Sinopsis(Clasificacion):
    """Una franja de sinopsis documentada (scripts/sinopsis_documentada.py --carril) entre dos turnos de fichas: mismo
    Edge y conductor, misma regla de memoria (carga el catálogo entero). Escribe en catalogo-estado; un fallo nunca
    para las fichas."""
    ACCION, CADA_S, PLAZO_S, MEMORIA_MB = 'sinopsis', SINOPSIS_CADA_S, SINOPSIS_PLAZO_S, CLASIF_MEMORIA_MB

    @staticmethod
    def lanzar_por_defecto(plazo_s):
        return lanzar_sinopsis(plazo_s)


# ---------------------------------------------------------------- bucle

def servir(args, ias=IAS, turno=turno, reloj=time.time, dormir=time.sleep, resenas=None, clasificacion=None, sinopsis=None,
           memoria=memoria_libre_mb):
    fin = reloj() + args.hasta * 3600
    ruta = LOCAL / ('carril-pausas.json' if len(ias) > 1 else f'carril-pausas-{ias[0].nombre}.json')
    frenado = False
    try:
        pausas = json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pausas = {}
    while (quedan := fin - reloj()) > 600:
        for nombre, extra in (('reseñas', resenas), ('clasificación', clasificacion), ('sinopsis', sinopsis)):
            if extra is None:
                continue
            try:
                if hecho := extra.paso(quedan):
                    aviso(f'{nombre}: ' + ', '.join(f'{accion} ({codigo})' for accion, codigo in hecho))
                    quedan = fin - reloj()
            except Exception as exc:  # noqa: BLE001 - las reseñas y la clasificación nunca paran las fichas
                aviso(f'{nombre} sin hacer: {type(exc).__name__}: {str(exc)[:200]}')
        ia = elegir(ias, pausas, reloj())
        if ia is None:
            pronto = min(p['hasta'] for p in pausas.values())
            espera = max(30, min(pronto - reloj(), quedan, 600))
            aviso('todas las IA descansan; la primera vuelve a las ' + datetime.fromtimestamp(pronto).strftime('%H:%M'))
            dormir(espera)
            continue
        if (libre := memoria()) is not None and libre < MEMORIA_MIN_MB:
            if not frenado:
                aviso(f'{ia.nombre} espera: {libre} MB libres, hacen falta {MEMORIA_MIN_MB}')
            frenado = True
            dormir(ESPERA_MEMORIA_S)
            continue
        frenado = False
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


def carril(ia, args):
    """Una IA hasta la hora de fin, en este proceso y con su registro (esperar_hijo mide su tamaño para saber si avanza)."""
    sys.stdout = sys.stderr = open(LOCAL / f'carril-{ia.nombre}.log', 'a', encoding='utf-8', buffering=1)  # noqa: SIM115 - dura todo el proceso
    try:
        with file_lock(LOCAL / f'carril-{ia.nombre}.lock', blocking=False):
            # Las reseñas escriben con ChatGPT: van en su carril, entre turno y turno, y no abren otro a la vez.
            resenas = clasificacion = sinopsis = None
            if ia.nombre == 'chatgpt':
                resenas = Resenas(LOCAL / 'carril-resenas.json')
                if resenas.ultima is None:
                    resenas.ultima = time.time()  # primero un turno de fichas: al arrancar pasaba 40 min con reseñas
                # La clasificación también escribe con ChatGPT: su franja va en este carril, nunca con otro Edge.
                clasificacion = Clasificacion(LOCAL / 'carril-clasificacion.json')
                if clasificacion.ultima is None:
                    clasificacion.ultima = time.time()
                # Y la sinopsis documentada (libros ya publicados sin sinopsis en ninguna fuente): media hora después.
                sinopsis = Sinopsis(LOCAL / 'carril-sinopsis.json')
                if sinopsis.ultima is None:
                    sinopsis.ultima = time.time() - SINOPSIS_CADA_S / 2
            return servir(args, ias=(ia,), resenas=resenas, clasificacion=clasificacion, sinopsis=sinopsis)
    except BlockingIOError:
        aviso(f'ya hay un carril de {ia.nombre} en marcha')
        return 0


def supervisar(args, ias=IAS, lanzar=subprocess.Popen, reloj=time.time, dormir=time.sleep):
    """Mantiene un proceso por IA hasta la hora de fin y no deja ninguno al salir."""
    fin = reloj() + args.hasta * 3600
    hijos, toca = {}, {ia.nombre: reloj() + i * ESCALON_S for i, ia in enumerate(ias)}
    mirar_edge = reloj() + edge_memoria.CADA_S
    try:
        while (quedan := fin - reloj()) > 600:
            for ia in ias:
                hijo = hijos.get(ia.nombre)
                if hijo is not None and hijo.poll() is not None:
                    aviso(f'carril de {ia.nombre} terminado ({hijo.poll()}); se relanza en {RELANZAR_S // 60} min')
                    hijos[ia.nombre], toca[ia.nombre] = None, reloj() + RELANZAR_S
                elif hijo is None and reloj() >= toca[ia.nombre]:
                    hijos[ia.nombre] = lanzar(
                        [sys.executable.replace('pythonw.exe', 'python.exe'), '-u', str(Path(__file__).resolve()),
                         f'--ia={ia.nombre}', f'--hasta={quedan / 3600:.2f}', f'--out={args.out}'],
                        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    aviso(f'carril de {ia.nombre} lanzado')
            if reloj() >= mirar_edge:
                edge_memoria.renovar(avisar=aviso)
                mirar_edge = reloj() + edge_memoria.CADA_S
            dormir(15)
        for hijo in hijos.values():  # acaban solos: su plazo es el mismo
            if hijo is not None:
                try:
                    hijo.wait(timeout=1800)
                except subprocess.TimeoutExpired:
                    pass
    finally:
        for hijo in hijos.values():
            if hijo is not None and hijo.poll() is None:
                subprocess.run(['taskkill', '/PID', str(hijo.pid), '/T', '/F'], capture_output=True, timeout=30)
    return 0


PRORROGA_H = 1


def turnos(args, publicador, supervisar=supervisar):
    """El turno del día y, mientras quede una publicación en marcha, prórrogas de una hora con las IA escribiendo.

    28/12: al acabar el día se esperaba a la publicación con las cuatro IA cerradas. La de las 21 h aguardaba el CI de su
    PR y las dejó paradas; ahora solo se cierra (y se renueva el código) cuando ya no hay publicación que esperar."""
    codigo = supervisar(args)
    # `proceso` se lee una vez por vuelta: el hilo del publicador lo pone a None al recoger el resultado.
    while (proceso := publicador.proceso) is not None and proceso.poll() is None:
        aviso('fin del día con una publicación en marcha: las IA siguen')
        codigo = supervisar(argparse.Namespace(**{**vars(args), 'hasta': PRORROGA_H}))
    return codigo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--hasta', type=float, default=23.5, help='horas de trabajo')
    parser.add_argument('--out', type=Path, default=LOCAL / 'out')
    parser.add_argument('--ia', choices=[ia.nombre for ia in IAS], help='solo esta IA (lo usa el supervisor)')
    args = parser.parse_args(argv)
    LOCAL.mkdir(parents=True, exist_ok=True)
    if args.ia:
        return carril(next(ia for ia in IAS if ia.nombre == args.ia), args)
    sys.stdout = sys.stderr = open(LOCAL / 'carril.log', 'a', encoding='utf-8', buffering=1)  # noqa: SIM115 - dura todo el proceso
    try:
        with file_lock(LOCAL / 'carril.lock', blocking=False):
            parar = threading.Event()
            publicador = Publicador(cargar_textos(), args.out, LOCAL / 'carril-publicacion.json',
                                    al_dia=lambda: proceso.arbol_en_main(ROOT))
            hilo = threading.Thread(target=publicador.vigilar, args=(parar,), daemon=True)
            hilo.start()
            try:
                return turnos(args, publicador)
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
