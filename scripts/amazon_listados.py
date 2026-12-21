"""Barredor de listados de Amazon (fase 3 de docs/decisiones/0011-amazon-fuentes-edge.md).

Una página de resultados /s de amazon.es ordenada por fecha trae, sin abrir ninguna ficha, unos 16 libros con su
título, autores (con el /e/ID de su página), fecha de publicación, formatos con ASIN, precio y PVP, valoración e
imagen. El barredor la lee con el Edge lector (sin scroll: la página se mira y se toma entera, como Vine) y apunta
cada libro en `amazon-listados.json`; la ingesta nocturna (`catalogo_amazon.semillas_amazon_listados`) pone en la
cola de altas los que el catálogo aún no tiene, con su fecha, para que entren por orden de cercanía a hoy.

Trozos: departamento × castellano, del más nuevo al más viejo. Cada día se recorre cada trozo desde la página 1
hasta que las fechas caen por debajo de hoy − FRESH_BACK (lo futuro, aunque sea lejano, también se apunta). Si un
trozo llega al tope de páginas de Amazon sin alcanzar ese corte, se parte en los departamentos hijos que muestra su
propio panel de filtros y al día siguiente se recorren ellos. El estado vive en `.local/amazon-listados/`.

Sin cupo propio: si Amazon pide captcha, el bucle que lo llama (scripts/reading-amazon-audit.py) espera.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from reading_amazon_radar import BOOKS_NODE  # noqa: E402
from reading_ratings_refresh import isbn13  # noqa: E402

LOCAL = ROOT / '.local/amazon-listados'
ESTADO = LOCAL / 'estado.json'
SALIDA = LOCAL / 'amazon-listados.json'
NOMBRE = 'amazon-listados.json'  # en la rama catalogo-estado (scripts/catalogo_estado.py, AJENOS)
EXTRACTOR = Path(__file__).with_name('amazon_listados_extraer.js')
CASTELLANO = '15428535031'  # p_n_feature_browse-bin «Español» en Libros de amazon.es
FRESH_BACK = 7  # días hacia atrás que aún cuentan como novedad: como semillas_fechas
TOPE_PAGINAS = 400  # Amazon no sirve más allá: el trozo que no termina antes se parte
GUARDAR_DIAS = 45  # lo visto hace más y ya publicado hace más se olvida (el catálogo ya lo tiene o no lo quiso)
PUBLICAR_CADA = 3600  # segundos entre subidas a la rama mientras hay barrido
MADRID = ZoneInfo('Europe/Madrid')
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')


def url_trozo(nodo, pagina=1):
    rh = quote(f'n:{nodo},p_n_feature_browse-bin:{CASTELLANO}', safe='')
    return f'https://www.amazon.es/s?i=stripbooks&rh={rh}&s=date-desc-rank&page={pagina}'


def fecha_iso(texto):
    """«3 de marzo de 2027» -> «2027-03-03»; lo que no sea una fecha real, None."""
    m = re.fullmatch(r'\s*(\d{1,2}) de ([a-zé]+) de (\d{4})\s*', str(texto or '').lower())
    if not m or m.group(2) not in MESES:
        return None
    try:
        return date(int(m.group(3)), MESES.index(m.group(2)) + 1, int(m.group(1))).isoformat()
    except ValueError:
        return None


def isbn_de_asin(asin):
    """El ASIN de un libro impreso es su ISBN-10: se pasa a ISBN-13. Los B0… (Kindle, Audible) no tienen ISBN."""
    asin = str(asin or '').upper()
    return isbn13(asin) if re.fullmatch(r'\d{9}[\dX]', asin) else None


def centimos(texto):
    m = re.fullmatch(r'(\d{1,3}(?:\.\d{3})*),(\d{2})', str(texto or '').strip())
    return int(m.group(1).replace('.', '')) * 100 + int(m.group(2)) if m else None


def opiniones(texto):
    """«497» -> 497; «1,2 mil» -> 1200; «20.345» -> 20345."""
    m = re.fullmatch(r'\s*(\d{1,3}(?:[.,]\d{3})*|\d+(?:,\d+)?)\s*(mil)?\s*', str(texto or ''))
    if not m:
        return None
    if m.group(2):
        return round(float(m.group(1).replace('.', '').replace(',', '.')) * 1000)
    return int(re.sub(r'[.,]', '', m.group(1)))


EDICION = re.compile(r'\b(edici[oó]n (?:especial|limitada|de coleccionista|coleccionista|ilustrada|exclusiva|aniversario|'
                     r'conmemorativa|deluxe)|cantos tintados|cantos pintados)\b', re.I)


def libros(datos, nodo, hoy):
    """Tarjetas de una página -> {isbn13: fila}; con el recuento de lo que no se pudo usar. Patrocinadas fuera: no
    siguen el orden por fecha ni son del trozo."""
    filas, solo_digital, sin_fecha = {}, 0, 0
    for t in datos.get('tarjetas') or []:
        if t.get('patrocinado'):
            continue
        fecha = fecha_iso(t.get('fecha'))
        formatos = t.get('formatos') or []
        # El ASIN de la tarjeta primero (es la edición que Amazon pone delante); si es Kindle, el primer impreso.
        candidatos = [t.get('asin')] + [f.get('asin') for f in formatos]
        asin = next((a for a in candidatos if isbn_de_asin(a)), None)
        if not asin:
            solo_digital += 1
            continue
        if not fecha:
            sin_fecha += 1
        formato = next((f for f in formatos if f.get('asin') == asin), {})
        fila = {'asin': asin, 'titulo': t.get('titulo'), 'fecha': fecha, 'nodos': [nodo], 'visto': hoy,
                'autores': [{k: v for k, v in a.items() if v} for a in t.get('autores') or [] if a.get('nombre')]}
        # Todos los formatos de la tarjeta (tapa, Kindle, audiolibro) con su ASIN, precio y PVP en céntimos.
        todos = [{k: v for k, v in (('asin', f.get('asin')), ('nombre', f.get('nombre')),
                                    ('precio_centimos', centimos(f.get('precio'))), ('pvp_centimos', centimos(f.get('pvp'))))
                  if v} for f in formatos if f.get('asin')]
        edicion = EDICION.search(t.get('titulo') or '')
        for clave, valor in (('formato', formato.get('nombre')), ('precio_centimos', centimos(formato.get('precio'))),
                             ('pvp_centimos', centimos(formato.get('pvp'))), ('valoracion', t.get('valoracion')),
                             ('opiniones', opiniones(t.get('opiniones'))), ('insignia', t.get('insignia')),
                             ('insignia_tipo', t.get('insignia_tipo')), ('insignia_en', t.get('insignia_en')),
                             ('opciones', t.get('opciones')), ('edicion', edicion.group(1).lower() if edicion else None),
                             ('formatos', todos if len(todos) > 1 else None), ('imagen', t.get('imagen'))):
            if valor:
                fila[clave] = valor
        otros = sorted({isbn_de_asin(a) for a in candidatos if a != asin and isbn_de_asin(a)} - {isbn_de_asin(asin)})
        if otros:
            fila['otras_ediciones'] = otros
        filas[isbn_de_asin(asin)] = fila
    return filas, {'solo_digital': solo_digital, 'sin_fecha': sin_fecha}


def hojas(estado):
    """Trozos que se recorren: la raíz, o los hijos en los que se partió, hasta abajo."""
    partidos = estado.get('partidos', {})
    pila, salida = [BOOKS_NODE], []
    while pila:
        nodo = pila.pop(0)
        if partidos.get(nodo):
            pila.extend(partidos[nodo])
        else:
            salida.append(nodo)
    return salida


def preparar(estado, hoy):
    """Barrido nuevo cada día: todos los trozos desde la página 1. Lo que se partió se queda partido."""
    if estado.get('dia') != hoy:
        estado['dia'] = hoy
        estado['trozos'] = {nodo: {'pagina': 1} for nodo in hojas(estado)}
    return estado


def siguiente(estado):
    """(nodo, página) por leer, o None si el barrido de hoy terminó."""
    for nodo, trozo in estado.get('trozos', {}).items():
        if not trozo.get('hecho'):
            return nodo, trozo['pagina']
    return None


def avanzar(estado, nodo, datos, hoy):
    """Mueve el trozo tras leer su página. Devuelve lo que pasó: 'captcha', 'vacia', 'fin', 'partido' o 'sigue'."""
    trozo = estado['trozos'][nodo]
    if datos.get('captcha'):
        return 'captcha'  # el trozo se queda en la misma página: el bucle espera y vuelve
    tarjetas = [t for t in datos.get('tarjetas') or [] if not t.get('patrocinado')]
    if not tarjetas:
        trozo['hecho'] = 'sin_resultados' if datos.get('sin_resultados') else 'vacia'
        return 'vacia'  # una página sin tarjetas ni aviso de Amazon es maqueta nueva: se cuenta, no se insiste hoy
    corte = (date.fromisoformat(hoy) - timedelta(days=FRESH_BACK)).isoformat()
    fechas = [f for f in (fecha_iso(t.get('fecha')) for t in tarjetas) if f]
    if fechas and min(fechas) < corte:
        trozo['hecho'] = 'corte'
        return 'fin'
    pagina = int(datos.get('pagina') or trozo['pagina'])
    tope = pagina >= TOPE_PAGINAS or int(datos.get('ultima_pagina') or 1) >= TOPE_PAGINAS
    if datos.get('siguiente') and pagina < TOPE_PAGINAS:
        trozo['pagina'] = pagina + 1
        return 'sigue'
    if not tope:
        trozo['hecho'] = 'fin'  # el trozo entero cabe: lo ha leído todo
        return 'fin'
    # Tope de Amazon sin llegar al corte: se parte en sus departamentos hijos (los del panel que no están ya en el
    # árbol; el panel de un hijo muestra también «‹ Libros» y él mismo).
    partidos = estado.get('partidos', {})
    conocidos = {BOOKS_NODE, nodo} | set(partidos) | {h for hijos in partidos.values() for h in hijos}
    hijos = [d['nodo'] for d in datos.get('departamentos') or [] if d.get('nodo') and d['nodo'] not in conocidos]
    trozo['hecho'] = 'tope'
    if not hijos:
        return 'fin'
    estado.setdefault('partidos', {})[nodo] = hijos
    for hijo in hijos:
        estado['trozos'].setdefault(hijo, {'pagina': 1})
    return 'partido'


def fusionar(viejo, nuevo, hoy):
    """Une dos listados (el remoto y el local): de cada libro, la fila vista más tarde. Se olvida lo visto hace más de
    GUARDAR_DIAS días cuya fecha también queda atrás: ya pasó por la cola de altas."""
    limite = (date.fromisoformat(hoy) - timedelta(days=GUARDAR_DIAS)).isoformat()
    junto = dict(viejo)
    for isbn, fila in nuevo.items():
        antes = junto.get(isbn)
        if antes is None or fila.get('visto', '') >= antes.get('visto', ''):
            junto[isbn] = dict(fila)
        # Los departamentos se suman: un libro está en todos los que lo listaron (así se cruza con las categorías).
        if antes is not None:
            nodos = sorted(set(antes.get('nodos') or []) | set(fila.get('nodos') or []))
            if nodos:
                junto[isbn] = dict(junto[isbn], nodos=nodos)
    return {isbn: fila for isbn, fila in sorted(junto.items())
            if fila.get('visto', '') >= limite or (fila.get('fecha') or '') >= limite}


def _leer(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _escribir(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    tmp.replace(path)


class Barredor:
    """Lee una página de listado por turno; el bucle de la auditoría intercala estos turnos con las fichas."""

    def __init__(self, lector, extractor=None, pausa=(1.5, 4.0)):
        self.lector = lector  # amazon_edge.Lector (o un doble en los tests): cargar(url) y evaluar(js)
        self.extractor = extractor or EXTRACTOR.read_text(encoding='utf-8')
        self.pausa = pausa
        self.estado = _leer(ESTADO, {})
        self.listado = _leer(SALIDA, {})
        self.publicado = time.time()
        self.cambios = 0

    def pendiente(self, hoy):
        return siguiente(preparar(self.estado, hoy)) is not None

    def leer(self, url):
        if getattr(self.lector, 'ws', True) is None:
            self.lector.abrir()
        try:
            self.lector.cargar(url)
            time.sleep(random.uniform(*self.pausa))  # mirar la página, sin bajar: lo que se lee ya está pintado
            return json.loads(self.lector.evaluar(self.extractor) or '{}')
        except (OSError, ValueError):
            self.lector.cerrar()  # pestaña perdida: el siguiente turno abre otra
            raise
        except Exception as exc:  # websocket cerrado a mitad: fallo de red de este turno
            self.lector.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc

    def turno(self, hoy):
        """Lee la página que toca. Devuelve lo que pasó (ver `avanzar`) o None si no quedaba nada hoy."""
        preparar(self.estado, hoy)
        paso = siguiente(self.estado)
        if paso is None:
            return None
        nodo, pagina = paso
        datos = self.leer(url_trozo(nodo, pagina))
        resultado = avanzar(self.estado, nodo, datos, hoy)
        if resultado != 'captcha':
            filas, cuenta = libros(datos, nodo, hoy)
            self.listado = fusionar(self.listado, filas, hoy)
            self.cambios += len(filas)
            dia = self.estado.setdefault('recuento', {})
            if dia.get('dia') != hoy:
                dia.clear()
                dia['dia'] = hoy
            for clave, n in (('paginas', 1), ('libros', len(filas)), *cuenta.items(), (resultado, 1)):
                dia[clave] = dia.get(clave, 0) + n
            _escribir(SALIDA, self.listado)
        _escribir(ESTADO, self.estado)
        print(f'Listado {nodo} p{pagina}: {resultado}, {len(datos.get("tarjetas") or [])} tarjetas', flush=True)
        return resultado

    def publicar(self, forzar=False):
        """Sube el listado a la rama catalogo-estado si hay cambios y toca (cada hora, o al acabar el barrido)."""
        if not self.cambios or (not forzar and time.time() - self.publicado < PUBLICAR_CADA):
            return False
        import catalogo_estado
        hoy = datetime.now(MADRID).date().isoformat()
        propio = self.listado

        def rehacer(remoto):
            try:
                viejo = json.loads(remoto.decode('utf-8')) if remoto else {}
            except ValueError:
                viejo = {}
            return (json.dumps(fusionar(viejo, propio, hoy), ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')

        catalogo_estado.escribir(NOMBRE, rehacer(None), f'Listados de Amazon {hoy}: {len(propio)} libros', rehacer=rehacer)
        self.publicado, self.cambios = time.time(), 0
        return True
