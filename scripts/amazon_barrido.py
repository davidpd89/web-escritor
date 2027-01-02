"""Barrido rápido y continuo de Libros (castellano) de amazon.es: árbol de categorías + todas las tarjetas de cada hoja.

Un Edge (puerto propio, 9290; perfil temporal en OUT/perfiles; sin imágenes, minimizado, JS de la página desactivado)
con varias pestañas. Cada pestaña es un trabajador; el coordinador reparte (nodo, página):
- página 1 de cada nodo: apunta sus hijos del panel; si tiene hijos, baja a ellos; si no, es hoja y se reparten
  sus páginas 2..min(última, 75) (orden por fecha, de lo nuevo a lo viejo).
- hoja con más de 75 páginas: Amazon no sirve el resto por fecha, así que se lee además entera por cada orden de
  ORDENES_EXTRA (precio ascendente y descendente): cada orden trae otros 75 × 16 libros de la misma hoja. La tarea
  sigue siendo (nodo, página): la página lleva el orden en las centenas (101 = página 1 por precio ascendente).
- cada tarjeta no patrocinada de una hoja (también Kindle/audiolibro sin ISBN) va a OUT/tarjetas.jsonl con su nodo.

Vueltas cortas y completas (02/01/2027): una completa son 155.000 páginas y más de cuatro días, y la cuarta solo
traía un 0,5 % de productos sin ver. Cada CADA_COMPLETA_DIAS hay una completa; las demás son cortas: en cada hoja,
solo el orden por fecha y solo mientras la página traiga algún libro por salir o de los últimos RECIENTE_DIAS (unas
12.700 páginas).

Una vuelta por día: al terminar una vuelta (no queda nada por leer) y ser ya otro día, empieza otra con `hechas` vacío y su número y fecha
en `vuelta`. La vuelta nueva empieza por lo nuevo: las páginas 1 van primero y, en cada hoja, mientras una página
traiga sobre todo ASIN que no estaban en la cabeza de la vuelta anterior (páginas 1..CABEZA), la siguiente pasa
delante del resto. Sin topes propios: solo frena por captcha o 429 (espera creciente) y una página que falla
5 veces queda para la vuelta siguiente.

tarjetas.jsonl rota por tamaño (BARRIDO_ROTAR_MB) a tarjetas-AAAAMMDD-HHMMSS.jsonl; importar_barrido lee los
rotados antes que el actual y les pasa la marca de bytes ya importados. Se guardan los ARCHIVOS más recientes.

Estado reanudable en OUT/estado.json (mismo formato que el barrido a mano del 22/12: arbol, hechas, hojas; se
añaden vuelta y vueltas). Uso: python scripts/amazon_listados.py barrer [--pestanas 4] [--puerto 9290] [--horas H]
OUT: BARRIDO_OUT o .local/amazon-barrido del checkout principal (el que lee importar_barrido).
"""
from __future__ import annotations

import heapq
import json
import os
import random
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

SCRIPTS = Path(__file__).resolve().parent
RAIZ = '599364031'  # Libros
CASTELLANO = '15428535031'
TOPE = 75  # Amazon no sirve más de 75 páginas por categoría
ORDEN = 'date-desc-rank'
# 23/12: las hojas en el tope perdían todo lo que pasaba de la página 75 (fila «Ramas de más de 400 páginas»).
ORDENES_EXTRA = ('price-asc-rank', 'price-desc-rank')
ORDENES = (ORDEN,) + ORDENES_EXTRA
SALTO = 100  # página codificada = índice del orden × SALTO + página real (TOPE < SALTO)
CABEZA = 3  # páginas de cada hoja cuyos ASIN se recuerdan para reconocer lo nuevo en la vuelta siguiente
NUEVO = 0.5  # una página con menos de esta parte de ASIN conocidos es «nueva»: la siguiente pasa delante
REINTENTOS = 5
VENCIDA_S = 180  # una tarea sin respuesta en este tiempo (pestaña colgada o trabajador muerto) se reparte otra vez
GUARDAR_S = 20
AVISO_ESPERA_S = 3600
ROTAR_MB = float(os.environ.get('BARRIDO_ROTAR_MB', '1024'))
ARCHIVOS = int(os.environ.get('BARRIDO_ARCHIVOS', '3'))
# Las pestañas del barrido no descargan imágenes (la tarjeta trae la URL de la portada en el HTML).
IMAGENES = ['*.jpg', '*.jpeg', '*.png', '*.gif', '*.webp', '*.svg', '*.ico', '*.woff', '*.woff2']
CADA_COMPLETA_DIAS = 30  # una vuelta entera (todas las páginas y órdenes) para el fondo antiguo
RECIENTE_DIAS = 30       # la vuelta corta avanza por fecha mientras haya libros de estos días o por salir
# prioridades de la cola
P1, NOVEDAD, RESTO = 0, 1, 2


def orden_de(pagina):
    return ORDENES[pagina // SALTO]


def pagina_real(pagina):
    return pagina % SALTO


def url(nodo, pagina):
    rh = quote(f'n:{nodo},p_n_feature_browse-bin:{CASTELLANO}', safe='')
    return f'https://www.amazon.es/s?i=stripbooks&rh={rh}&s={orden_de(pagina)}&page={pagina_real(pagina)}'


def log(*a):
    print(datetime.now().strftime('%H:%M:%S'), *a, flush=True)


def ahora_iso():
    return datetime.now().isoformat(timespec='seconds')


def carpeta_defecto():
    env = os.environ.get('BARRIDO_OUT')
    if env:
        return Path(env)
    from amazon_listados import raices_locales
    return raices_locales()[-1] / 'amazon-barrido'


def ficheros_tarjetas(actual):
    """Rotados (del más viejo al más nuevo) y después el actual, si existen. Definida en amazon_rutas_catalogo."""
    from amazon_rutas_catalogo import ficheros_tarjetas as ficheros
    return ficheros(actual)


def fila_tarjeta(t, nodo, pagina):
    from amazon_listados import fecha_iso, isbn_de_asin
    isbn = next((isbn_de_asin(x) for x in [t.get('asin')] + [f.get('asin') for f in t.get('formatos') or []]
                 if isbn_de_asin(x)), None)
    return dict(t, nodo=nodo, pagina=pagina_real(pagina), orden=orden_de(pagina), isbn=isbn,
                fecha_iso=fecha_iso(t.get('fecha')))


# ---------------------------------------------------------------- coordinador
class Coordinador:
    """Reparte (nodo, página) y anota resultados sobre `est` (el dict de estado.json). Sin Edge ni procesos: el
    bucle de `barrer` (o un test) le pide tareas con tomar() y le devuelve cada resultado con anotar()."""

    def __init__(self, est, escribir, reloj=time.time, fecha=ahora_iso):
        self.est, self.escribir, self.reloj, self.fecha = est, escribir, reloj, fecha
        self.arbol = est.setdefault('arbol', {RAIZ: {'nombre': 'Libros', 'padre': None}})
        self.hechas = set(map(tuple, est.setdefault('hechas', [])))
        self.hojas = est.setdefault('hojas', {})  # nodo -> {ultima, tope, resumen, cabeza...}
        self.vuelta = est.setdefault('vuelta', {'n': 1, 'inicio': fecha()})
        self.cola, self.orden = [], 0
        self.en_vuelo = {}  # (nodo, página) -> hora de reparto
        self.reintentos = {}
        self.paginas = self.tarjetas = self.captchas = 0
        self.sembrar()

    def meter(self, nodo, pagina, prio=None):
        if (nodo, pagina) in self.hechas:
            return
        self.orden += 1
        prio = (P1 if pagina == 1 else RESTO) if prio is None else prio
        heapq.heappush(self.cola, (prio, pagina, self.orden, nodo, pagina))

    def sembrar(self):
        """Lo que falta de la vuelta: páginas 1 de todo el árbol y las páginas de las hojas cuya página 1 ya se leyó."""
        self.meter(RAIZ, 1)
        for nodo in self.arbol:
            self.meter(nodo, 1)
        for nodo, h in self.hojas.items():
            if self.corta():
                if (nodo, 1) in self.hechas and h.get('sigue'):
                    self.meter(nodo, h['sigue'])
            elif (nodo, 1) in self.hechas:
                for p in range(2, min(int(h.get('ultima') or 1), TOPE) + 1):
                    self.meter(nodo, p)
                if h.get('tope'):
                    self._otros_ordenes(nodo)

    def _otros_ordenes(self, nodo):
        """Hoja en el tope: sus 75 páginas por cada orden extra, detrás de las páginas por fecha."""
        for i in range(1, len(ORDENES)):
            for p in range(1, TOPE + 1):
                self.meter(nodo, i * SALTO + p)

    def tomar(self, n):
        tareas = []
        while self.cola and len(tareas) < n:
            *_, nodo, pagina = heapq.heappop(self.cola)
            k = (nodo, pagina)
            if k in self.hechas or k in self.en_vuelo:
                continue
            self.en_vuelo[k] = self.reloj()
            tareas.append(k)
        return tareas

    def vencidas(self, limite=VENCIDA_S):
        """Tareas repartidas hace más de `limite` s sin respuesta: vuelven a la cola."""
        t = self.reloj()
        viejas = [k for k, desde in self.en_vuelo.items() if t - desde > limite]
        for k in viejas:
            del self.en_vuelo[k]
            self.meter(*k)
        return viejas

    def terminada(self):
        return not self.cola and not self.en_vuelo

    def toca_otra_vuelta(self):
        """Una vuelta empezada por día (David, 02/01/2027): la siguiente a una de hoy espera a mañana, porque releer lo
        mismo el mismo día no trae nada y gasta peticiones a Amazon."""
        return str(self.vuelta.get('inicio') or '')[:10] < self.fecha()[:10]

    def corta(self):
        return bool(self.vuelta.get('corta'))

    def nueva_vuelta(self):
        fin = self.fecha()
        historia = self.est.setdefault('vueltas', [])
        historia.append({'n': self.vuelta['n'], 'inicio': self.vuelta.get('inicio'), 'fin': fin,
                         'paginas': len(self.hechas), **({'corta': True} if self.corta() else {})})
        del historia[:-30]
        if not self.corta():
            self.est['completa_fin'] = fin
        self.vuelta = self.est['vuelta'] = {'n': int(self.vuelta['n']) + 1, 'inicio': fin}
        hace = (date.fromisoformat(fin[:10]) - timedelta(days=CADA_COMPLETA_DIAS)).isoformat()
        if str(self.est.get('completa_fin') or '')[:10] > hace:
            self.vuelta['corta'] = True
        for h in self.hojas.values():
            h.pop('sigue', None)
        self.hechas.clear()
        self.reintentos.clear()
        self.sembrar()

    def anotar(self, nodo, pagina, datos, err=None):
        """Resultado de una tarea. Devuelve los segundos que conviene esperar (captcha o 429) o 0."""
        k = (nodo, pagina)
        self.en_vuelo.pop(k, None)
        captcha = bool(datos and datos.get('captcha'))
        if err or datos is None or captcha:
            self.reintentos[k] = self.reintentos.get(k, 0) + 1
            self.captchas += captcha
            if self.reintentos[k] <= REINTENTOS:
                self.meter(nodo, pagina)
            frenar = captcha or '429' in str(err or '') or '503' in str(err or '')
            return min(30 * self.reintentos[k], 300) if frenar else 0
        self.hechas.add(k)
        self.paginas += 1
        if pagina == 1:
            self._pagina1(nodo, datos)
        if nodo in self.hojas:
            self._hoja(nodo, pagina, datos)
        return 0

    def _pagina1(self, nodo, datos):
        for d in datos.get('departamentos') or []:
            hijo = d.get('nodo')
            nombre = str(d.get('nombre') or '').lstrip('‹ ').strip()
            if not hijo or not nombre or hijo == CASTELLANO:
                continue
            if hijo == nodo:
                self.arbol.setdefault(hijo, {'nombre': nombre, 'padre': None})['nombre'] = nombre
            elif hijo not in self.arbol:
                self.arbol[hijo] = {'nombre': nombre, 'padre': nodo}
        hijos = [h for h, d in self.arbol.items() if d.get('padre') == nodo]
        if hijos:
            self.hojas.pop(nodo, None)  # dejó de ser hoja: sus tarjetas van ahora en los hijos
            for h in hijos:
                self.meter(h, 1)
            return
        ultima = int(datos.get('ultima_pagina') or 1) if datos.get('siguiente') else 1
        hoja = self.hojas.setdefault(nodo, {})
        hoja.update(ultima=ultima, tope=ultima >= TOPE, resumen=datos.get('resumen'))
        if self.corta():
            return  # la siguiente página la pide _hoja si esta aún trae algo reciente
        for p in range(2, min(ultima, TOPE) + 1):
            self.meter(nodo, p)
        if hoja['tope']:
            self._otros_ordenes(nodo)

    def _hoja(self, nodo, pagina, datos):
        hoja = self.hojas[nodo]
        n = self.vuelta['n']
        if hoja.get('cabeza_vuelta') != n:  # primera página de esta hoja en la vuelta: la cabeza vieja pasa a previa
            if hoja.get('cabeza_vuelta') is not None:
                hoja['cabeza_previa'] = hoja.get('cabeza') or []
            hoja['cabeza'], hoja['cabeza_vuelta'] = [], n
        asins = []
        for t in datos.get('tarjetas') or []:
            if t.get('patrocinado'):
                continue
            asins.append(t.get('asin'))
            self.escribir(fila_tarjeta(t, nodo, pagina))
            self.tarjetas += 1
        if pagina >= SALTO:
            return  # otro orden: solo aporta tarjetas; la cabeza y lo nuevo se miden por fecha
        if pagina <= CABEZA:
            hoja['cabeza'] = sorted(set(hoja['cabeza']) | {a for a in asins if a})
        previa = set(hoja.get('cabeza_previa') or [])
        ultima = min(int(hoja.get('ultima') or 1), TOPE)
        if self.corta():
            if pagina < ultima and self._trae_reciente(datos):
                hoja['sigue'] = pagina + 1
                self.meter(nodo, pagina + 1)
            else:
                hoja.pop('sigue', None)
            return
        if previa and asins and pagina < ultima and sum(a in previa for a in asins) < NUEVO * len(asins):
            self.meter(nodo, pagina + 1, NOVEDAD)  # aún sale lo nuevo: la página siguiente pasa delante

    def _trae_reciente(self, datos):
        """Alguna tarjeta por salir o de los últimos RECIENTE_DIAS. Si ninguna trae fecha, se sigue: no se sabe."""
        from amazon_listados import fecha_iso
        fechas = [f for t in datos.get('tarjetas') or [] if not t.get('patrocinado') and (f := fecha_iso(t.get('fecha')))]
        if not fechas:
            return bool(datos.get('tarjetas'))
        desde = date.fromisoformat(str(self.vuelta['inicio'])[:10]) - timedelta(days=RECIENTE_DIAS)
        return max(fechas) >= desde.isoformat()

    def guardable(self):
        self.est['hechas'] = sorted(self.hechas)
        return self.est

    def avance(self):
        """Línea de progreso que cuenta el pulso (PATRONES['barrido']); el bucle solo la escribe si hubo páginas nuevas."""
        return f'páginas {self.paginas} {self.resumen()}'

    def resumen(self):
        return (f'vuelta {self.vuelta["n"]}{" corta" if self.corta() else ""} páginas {self.paginas} tarjetas {self.tarjetas} nodos {len(self.arbol)} '
                f'hojas {len(self.hojas)} cola {len(self.cola)} captchas {self.captchas}')


# ---------------------------------------------------------------- disco
def leer_estado(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def guardar_estado(path, est):
    """Escribe el estado; True si quedó guardado. 28/12 09:26: un lector tenía abierto estado.json, el «Acceso denegado»
    de Windows al reemplazarlo mató el hilo del barrido y estuvo 3 h parado. Se reintenta (meta_control.replace_retry)
    y, si sigue ocupado, el barrido sigue: el estado se guarda en la vuelta siguiente."""
    from meta_control import replace_retry  # noqa: PLC0415 - mismo directorio scripts/
    path = Path(path)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(est, ensure_ascii=False), encoding='utf-8')
    try:
        replace_retry(tmp, path)
    except PermissionError as exc:
        print(f'estado sin guardar esta vez (ocupado): {exc}', file=sys.stderr, flush=True)
        return False
    return True


def rotar(actual, rotar_mb=ROTAR_MB, archivos=ARCHIVOS, sello=None):
    """Si `actual` pasa de `rotar_mb`, lo renombra a actual-SELLO.jsonl y borra los rotados que sobran (se quedan los
    `archivos` más recientes). Devuelve el nombre nuevo o None. Con el fichero abierto por otro (importar leyendo),
    no rota: lo intentará en el siguiente guardado."""
    actual = Path(actual)
    try:
        if actual.stat().st_size < rotar_mb * 1024 * 1024:
            return None
        nuevo = actual.with_name(f'{actual.stem}-{sello or datetime.now().strftime("%Y%m%d-%H%M%S")}{actual.suffix}')
        actual.rename(nuevo)
    except OSError:
        return None
    for viejo in ficheros_tarjetas(actual)[:-archivos] if archivos else []:
        if viejo != actual:
            try:
                viejo.unlink()
            except OSError:
                pass
    return nuevo


# ---------------------------------------------------------------- trabajador (una pestaña del Edge)
LISTO_JS = ("(()=>{const d=document;if(window.__viejo)return 0;if(d.readyState==='complete')return 1;"
            "if(!/\\/s\\?/.test(location.href))return 0;"
            # selectores primero; el texto solo si no hay paginador (innerText del body obliga a maquetar todo)
            "if(d.querySelector('.s-pagination-strip, .s-pagination-container, form[action*=\"validateCaptcha\"]'))return 1;"
            "return /no hay resultados|no se han encontrado/i.test((d.body&&d.body.textContent||'').slice(0,20000))?1:0})()")


def cargar_rapido(lector, direccion):
    """Navega y vuelve en cuanto la lista y el paginador están en el DOM (sin esperar a que acabe todo)."""
    try:
        lector.evaluar('window.__viejo=1')  # la página anterior queda marcada: no se confunde con la nueva
    except Exception:  # noqa: BLE001
        pass
    lector.send('Page.navigate', {'url': direccion})
    limite = time.time() + 30
    time.sleep(0.4)
    while time.time() < limite:
        if lector.evaluar(LISTO_JS) == 1:
            return
        time.sleep(0.25)


def preparar_edge(puerto, perfil):
    """amazon_edge apuntando al Edge del barrido, con un lanzador ligero (sin imágenes, sin extensiones)."""
    os.environ['AMAZON_EDGE_PUERTO'] = str(puerto)
    os.environ['AMAZON_EDGE_PERFIL'] = str(perfil)
    import amazon_edge
    amazon_edge.PUERTO, amazon_edge.PERFIL = int(puerto), Path(perfil)

    # Lanzador común de amazon_edge (minimizado sin robar el foco, sin aviso de «restaurar páginas», espera a un Edge
    # ocupado antes de matarlo); el barrido solo añade sus opciones ligeras.
    amazon_edge.EXTRA_FLAGS = ['--disable-sync', '--disable-background-networking', '--disable-component-update',
                               '--disable-features=BackForwardCache,Translate,OptimizationHints,MediaRouter,'
                               'msEdgeSidebarV2', '--disk-cache-size=33554432', '--disable-gpu', '--mute-audio']
    # Sin imágenes por pestaña (IMAGENES en trabajador), no para todo el Edge: el lector de fichas comparte este Edge.
    return amazon_edge


def soltar_salida_heredada():
    """Pasa stdin/stdout/stderr de este proceso a NUL.

    23/12: los hijos spawn_main heredan el stdout del lector (bucle.log, redirigido por amazon-edge.cmd) y, si el
    lector muere, siguen vivos con el log bloqueado: el siguiente arranque de la tarea moría sin una línea. El
    trabajador informa por la cola de resultados, así que no necesita consola.
    """
    for flujo in (sys.stdout, sys.stderr):
        try:
            if flujo is not None:
                flujo.flush()
        except (OSError, ValueError):
            pass
    nulo = os.open(os.devnull, os.O_RDWR)
    try:
        for fd in (0, 1, 2):
            os.dup2(nulo, fd)
    finally:
        os.close(nulo)


def trabajador_proceso(*args):
    """Destino de mp.Process: suelta el log heredado y hace de trabajador."""
    soltar_salida_heredada()
    trabajador(*args)


def trabajador(i, puerto, perfil, tareas, resultados):
    if i:
        time.sleep(8)  # la pestaña 0 arranca el Edge; así no se lanzan dos con el mismo perfil
    amazon_edge = preparar_edge(puerto, perfil)
    extractor = (SCRIPTS / 'amazon_listados_extraer.js').read_text(encoding='utf-8')
    lector = amazon_edge.Lector()
    hechas_aqui = 0
    while True:
        tarea = tareas.get()
        if tarea is None:
            break
        nodo, pagina = tarea
        try:
            if lector.ws is None:
                lector.abrir()
                # la lista viene en el HTML: sin JS de la página salen las mismas tarjetas y gasta mucha menos CPU
                lector.send('Emulation.setScriptExecutionDisabled', {'value': True})
                lector.send('Network.enable')
                lector.send('Network.setBlockedURLs', {'urls': IMAGENES})
            cargar_rapido(lector, url(nodo, pagina))
            datos = json.loads(lector.evaluar(extractor) or '{}')
            if not datos.get('tarjetas') and not datos.get('sin_resultados') and not datos.get('captcha'):
                time.sleep(1.5)  # aún pintando: segunda lectura antes de darla por fallida
                datos = json.loads(lector.evaluar(extractor) or '{}')
                if not datos.get('tarjetas') and not datos.get('sin_resultados') and not datos.get('captcha'):
                    raise ValueError('página sin tarjetas')
            resultados.put((i, nodo, pagina, datos, None))
            hechas_aqui += 1
            if hechas_aqui % 100 == 0:  # pestaña nueva cada 100 páginas: la vieja acumula memoria
                lector.cerrar()
        except Exception as exc:  # noqa: BLE001
            lector.cerrar()
            resultados.put((i, nodo, pagina, None, repr(exc)[:200]))
        time.sleep(random.uniform(0.05, 0.2))
    lector.cerrar()


# ---------------------------------------------------------------- bucle
def barrer(pestanas=4, puerto=9290, horas=None, out=None, perfil=None, cerrar_edge=True, parar=None):
    """Bucle del barrido. Con `perfil` usa ese Edge (el del lector, que lo comparte: un solo Edge para todo Amazon) y
    con `cerrar_edge=False` no lo cierra al parar; `parar` (threading.Event) lo corta antes del plazo."""
    import multiprocessing as mp
    import queue
    out = Path(out) if out else carpeta_defecto()
    out.mkdir(parents=True, exist_ok=True)
    perfil = Path(perfil) if perfil else out / 'perfiles' / f'p{puerto}'
    est_path, tarjetas_path = out / 'estado.json', out / 'tarjetas.jsonl'
    est = leer_estado(est_path)
    f = open(tarjetas_path, 'a', encoding='utf-8')

    def escribir(fila):
        f.write(json.dumps(fila, ensure_ascii=False) + '\n')

    coord = Coordinador(est, escribir)
    tareas, resultados = mp.Queue(), mp.Queue()

    def arrancar(i):
        p = mp.Process(target=trabajador_proceso, args=(i, puerto, str(perfil), tareas, resultados), daemon=True)
        p.start()
        return p

    procs = [arrancar(i) for i in range(pestanas)]
    limite = time.time() + horas * 3600 if horas else None
    guardado, ultimo_log, aviso_espera = time.time(), -1, 0.0
    log(f'arranque: {pestanas} pestañas, Edge {puerto}, OUT {out}; {coord.resumen()}')
    try:
        while (not limite or time.time() < limite) and not (parar is not None and parar.is_set()):
            for t in coord.tomar(pestanas * 2 - len(coord.en_vuelo)):
                tareas.put(t)
            try:
                i, nodo, pagina, datos, err = resultados.get(timeout=30)
            except queue.Empty:
                for n, p in enumerate(procs):
                    if not p.is_alive():
                        log(f'pestaña {n} muerta (código {p.exitcode}): otra')
                        procs[n] = arrancar(n)
                for nodo, pagina in coord.vencidas():
                    log(f'{nodo} p{pagina}: sin respuesta, otra vez a la cola')
                datos = None
            else:
                espera = coord.anotar(nodo, pagina, datos, err)
                if err or (datos and datos.get('captcha')):
                    log(f'p{i} {nodo} p{pagina}: {"captcha" if datos else err} (intento {coord.reintentos.get((nodo, pagina))})')
                if espera:
                    time.sleep(espera)
            if coord.terminada():
                if coord.toca_otra_vuelta():
                    log(f'FIN VUELTA {coord.resumen()}')
                    coord.nueva_vuelta()
                elif time.time() - aviso_espera > AVISO_ESPERA_S:
                    # Se repite cada hora para que el pulso vea una parada a propósito y no un barrido colgado.
                    log(f'vuelta de hoy terminada ({ahora_iso()}), la siguiente mañana; {coord.resumen()}')
                    aviso_espera = time.time()
            if time.time() - guardado > GUARDAR_S:
                f.flush()
                guardar_estado(est_path, coord.guardable())
                guardado = time.time()
                if coord.paginas != ultimo_log:  # solo con avance: el pulso cuenta estas líneas
                    log(coord.avance())
                    ultimo_log = coord.paginas
                if tarjetas_path.stat().st_size >= ROTAR_MB * 1024 * 1024:
                    f.close()
                    nuevo = rotar(tarjetas_path)
                    if nuevo:
                        log(f'rotado {nuevo.name}')
                    f = open(tarjetas_path, 'a', encoding='utf-8')
    finally:
        f.close()
        guardar_estado(est_path, coord.guardable())
        for _ in procs:
            tareas.put(None)
        for p in procs:
            p.join(timeout=10)
            if p.is_alive():
                p.terminate()
        if cerrar_edge:
            preparar_edge(puerto, perfil).cerrar_perfil_colgado()  # solo los msedge de este perfil
        log(f'parada {coord.resumen()}')
    return coord
