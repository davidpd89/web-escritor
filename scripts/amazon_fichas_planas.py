"""Las fichas de Amazon sin navegador, en un hilo del lector (reading-amazon-audit.py run).

25/12/2026: el lector con Edge hacía unas 60 fichas por hora, repartiendo su pestaña con listados y páginas de autor, y
tenía 27.700 libros en cola. Una petición normal trae la misma ficha (scripts/amazon_plano.py). Aquí se piden una cada
~20 s (unas 240 por hora, horas sin un freno), por el orden de `due`, y el Edge queda para lo que sí lo necesita. Si Amazon frena (captcha, 429 o 503), `activa`
pasa a False, el bucle principal vuelve a leer fichas con el Edge y este hilo espera cada vez más y después pide más
despacio (RITMO). La página «Seguir comprando» es un control antirrobots: se respeta, no se pulsa.

Registro propio (audit-plano.json): el del Edge se reescribe entero en cada ficha y con miles sería minutos de disco. Lo
que ya está en main se queda en un resumen: si se borrara, `due` volvería a pedir cada día los libros sin sinopsis.
"""
import threading
import time
from datetime import datetime
from queue import Empty, Queue

GUARDAR_CADA = 90      # segundos
ESPERA = (30 * 60, 4 * 3600)  # primera espera tras un freno de Amazon, y la mayor
# Segundos de más entre fichas al arrancar, y el máximo; cada freno lo dobla y no se vuelve atrás. Antes se arrancaba a 0
# y se aprendía con el primer freno, pero cada reinicio lo olvidaba: tres arranques el 25/12, tres frenos de 30 min.
RITMO = (15, 240)
# Con LectorLigero (Edge sin ejecutar la página): ~6 s por ficha. Un freno de Amazon lo dobla igual.
RITMO_LIGERO = (1, 240)
SIN_COLA = 60
FRENOS = ('http_429', 'http_503')
RESUMEN = ('fecha', 'estado', 'asin', 'sinopsis_v', 'precios_v', 'ficha_v')


def _orden(r):
    return str(r.get('fecha') or ''), r.get('ficha_v') or 0


def mas_reciente(*registros):
    """{id: registro} con el más nuevo de cada libro; a igual fecha, el del extractor más nuevo y, si empatan, el último (el del Edge, que trae más precios)."""
    junto = {}
    for registro in registros:
        for i, r in registro.items():
            if i not in junto or _orden(r) >= _orden(junto[i]):
                junto[i] = r
    return junto


def publicables(registro):
    return {i: r for i, r in registro.items() if not r.get('resumen')}


class FichasPlanas:
    def __init__(self, leer_ficha, pendientes, cargar, guardar, zona, pausa=lambda: 0, espera=ESPERA, ritmo=RITMO):
        """`leer_ficha(libro, dia)` -> registro o None si Amazon frena; `pendientes(data, registros, ahora)` -> cola."""
        self.leer_ficha, self.pendientes, self.guardar, self.zona = leer_ficha, pendientes, guardar, zona
        self.pausa, self.espera, self.ritmo = pausa, espera, ritmo
        self.despacio = ritmo[0]
        self.registro = cargar()
        self.nuevas = Queue()       # las recoge el bucle principal: el almacén de autores es suyo
        self.parar = threading.Event()
        self.activa = False
        self.leidas = 0
        self._turno = threading.Lock()
        self._cola = []
        self._hilo = None

    def actualizar(self, data, vistos):
        """Catálogo y registro publicado recién leídos de main: rehace la cola y resume lo que ya está publicado."""
        with self._turno:
            for i, r in self.registro.items():
                en_main = vistos.get(i) or {}
                # Releído el mismo día con un extractor más nuevo: lo de main es la lectura anterior y esta falta por publicar.
                if (not r.get('resumen') and str(en_main.get('fecha') or '') >= r['fecha']
                        and en_main.get('ficha_v', 0) >= r.get('ficha_v', 0)):
                    self.registro[i] = {**{k: r[k] for k in RESUMEN if k in r}, 'resumen': True}
            self._cola = self.pendientes(data, mas_reciente(vistos, self.registro), datetime.now(self.zona))
        if self._cola and not self._hilo:
            self.activa = True
            self._hilo = threading.Thread(target=self._correr, name='fichas-planas', daemon=True)
            self._hilo.start()

    def leidas_sin_recoger(self):
        out = []
        while True:
            try:
                out.append(self.nuevas.get_nowait())
            except Empty:
                return out

    def siguiente(self):
        """[libro] para que lo lea el Edge mientras este hilo lee el primero; [] si no queda más que uno."""
        with self._turno:
            return self._cola[1:2]

    def quitar(self, libro):
        with self._turno:
            self._cola = [x for x in self._cola if x['id'] != libro['id']]

    def vistas(self):
        with self._turno:
            return dict(self.registro)

    def terminar(self):
        self.parar.set()
        if self._hilo:
            self._hilo.join(60)
        self._guardar()

    def _guardar(self):
        with self._turno:
            copia = dict(self.registro)
        self.guardar(copia)

    def _correr(self):
        guardado, frenos, avisado = time.monotonic(), 0, 0
        while not self.parar.is_set():
            with self._turno:
                libro = self._cola.pop(0) if self._cola else None
            if libro is None:
                self.activa = False
                self.parar.wait(SIN_COLA)
                continue
            try:
                ficha = self.leer_ficha(libro, datetime.now(self.zona).date().isoformat())
            except Exception as exc:  # noqa: BLE001 - una ficha rara no puede parar la cola entera
                print(f'{libro["id"]}: ficha sin navegador {type(exc).__name__}: {exc}'[:200], flush=True)
                continue
            if ficha is None or ficha.get('estado') in FRENOS:
                self.activa = False
                espera = min(self.espera[0] * 2 ** frenos, self.espera[1])
                frenos += 1
                self.despacio = min(self.despacio * 2, self.ritmo[1])
                print(f'Amazon frena las fichas sin navegador: espera {espera / 60:.0f} min y luego una cada '
                      f'{self.despacio:.0f} s; sigue el Edge', flush=True)
                with self._turno:
                    self._cola.insert(0, libro)
                self._guardar()
                self.parar.wait(espera)
                continue
            self.activa, frenos = True, 0
            with self._turno:
                self.registro[libro['id']] = ficha
            self.nuevas.put(ficha)
            self.leidas += 1
            if time.monotonic() - guardado > GUARDAR_CADA:
                self._guardar()
                guardado = time.monotonic()
            if self.leidas - avisado >= 100:
                avisado = self.leidas
                print(f'Fichas sin navegador: {self.leidas} leídas, {len(self._cola)} en cola', flush=True)
            self.parar.wait(self.pausa() + self.despacio)
        self.activa = False
