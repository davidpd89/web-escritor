"""Barredor de listados de Amazon (fase 3 de docs/decisiones/0011-amazon-fuentes-edge.md).

Una página de resultados /s de amazon.es ordenada por fecha trae, sin abrir ninguna ficha, unos 16 libros con su
título, autores (con el /e/ID de su página), fecha de publicación, formatos con ASIN, precio y PVP, valoración e
imagen. El barredor la lee con el Edge lector (sin scroll: la página se mira y se toma entera, como Vine) y apunta
cada libro en `amazon-listados.json`; la ingesta nocturna (`catalogo_amazon.semillas_amazon_listados`) pone en la
cola de altas los que el catálogo aún no tiene, con su fecha, para que entren por orden de cercanía a hoy.

Trozos: departamento × castellano, del más nuevo al más viejo. Cada día se recorre cada trozo desde la página 1
hasta que la mitad de la página cae por debajo de hoy − FRESH_BACK (lo futuro, aunque sea lejano, también se apunta). Si un
trozo llega al tope de páginas de Amazon sin alcanzar ese corte, se parte en los departamentos hijos que muestra su
propio panel de filtros y al día siguiente se recorren ellos. El estado vive en `.local/amazon-listados/`.

Fondo de catálogo (`fondo=True`): cuando el barrido de novedades del día termina, el barredor sigue con todo
Amazon, sin corte de fecha. Baja por el árbol de departamentos hasta las hojas (en la página 1 de un departamento
con hijos se pasa a los hijos: así cada libro queda en su categoría más fina) y recorre cada hoja del más nuevo al
más viejo. Al terminar el árbol empieza otro ciclo: es el barrido de mantenimiento (precios, opiniones, formatos).
Cada fila va a `fondo.jsonl` (todas, sin olvidar ninguna; se sube una vez al día como `fondo.jsonl.gz` a la release
`amazon-fondo`); las de libros del catálogo y las novedades van además al listado que se publica en la rama. El
árbol de categorías con sus nombres se publica aparte (`amazon-categorias.json`) para cruzarlo con las nuestras.

Carriles de la carga (`carriles_fondo`, una vez al día al publicar): del fondo pasan al listado todos los libros
que el catálogo no tiene con fecha desde hoy − VENTANA_CARGA (la misma ventana que la carga nocturna, futuro incluido)
y, además, PASADO_DIA libros del pasado, del más reciente al más viejo, con un cursor que baja cada día: presente y
futuro primero, el pasado poco a poco. La copia de la rama solo lleva lo que la carga usa (CAMPOS_RAMA).

Barrido rápido (`importar`): las tarjetas de .local/amazon-barrido/tarjetas.jsonl (una por línea, con su nodo) entran
en el fondo por la misma `libros()`, desde donde se quedó la vez anterior; su árbol va a ARBOL_BARRIDO.

Más vendidos (`preparar_mas_vendidos`, una vez al día tras las novedades): el distintivo «Más vendido»
(rio-badge-style-BEST_SELLER, con su categoría) solo sale en el orden por defecto de Amazon, no en el de fecha ni en
el de popularidad. Cada día se leen MV_PAGINAS páginas de cada departamento (las hojas de las novedades) en ese
orden, con la misma pestaña, y las tarjetas con el distintivo van a MAS_VENDIDOS ({isbn13: fila}, MV_GUARDAR días);
amazon_listados_aplicar.filas_locales las pone en la fila del libro y de ahí van a `mas_vendidos_amazon`.

Campos: CAMPOS_TARJETA son las claves que devuelve el extractor y CAMPOS_FILA dice de cada campo de la fila quién lo
usa, si está pendiente de una fase o si se descarta (tests/test_amazon_campos_contrato.py lo comprueba).

Sin cupo propio: si Amazon pide captcha, el bucle que lo llama (scripts/reading-amazon-audit.py) espera.
"""
from __future__ import annotations

import gzip
import json
import random
import subprocess
import re
import sys
import time
from collections.abc import MutableMapping
from datetime import date, datetime, timedelta, timezone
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
PRECIOS_ASIN = LOCAL / 'precios-asin.json'  # amazon_lotes: {isbn13: {formato: {asin, precio_centimos, visto}}}
FONDO = LOCAL / 'fondo.jsonl'  # todas las filas del fondo de catálogo, una por línea; se compacta al subir
CATEGORIAS = 'amazon-categorias.json'  # árbol de departamentos de Libros: nodo -> nombre y padre
RELEASE = 'amazon-fondo'  # release de GitHub con el fondo comprimido (sin historial: se sustituye cada día)
EXTRACTOR = Path(__file__).with_name('amazon_listados_extraer.js')
CASTELLANO = '15428535031'  # p_n_feature_browse-bin «Español» en Libros de amazon.es
FRESH_BACK = 7  # días hacia atrás que aún cuentan como novedad: como semillas_fechas
FILTROS = frozenset({CASTELLANO})  # ids de filtros del rh que no son departamentos: nunca entran en el árbol
TOPE_PAGINAS = 75  # Amazon no sirve más de 75 páginas de un listado: el trozo que llega a la 75 se parte
VENTANA_CARGA = 60  # días atrás que la carga nocturna aún acepta (catalogo_amazon.FRESH_BACK): pasan al listado
PASADO_DIA = 1000  # libros del pasado que pasan cada día al listado, del más reciente al más viejo
PASADO_GUARDAR = 7  # días que una fila del pasado sigue en el listado (la carga ya la tiene en su cola)
CAMPOS_RAMA = ('fecha', 'visto', 'pasado', 'otras_ediciones')  # lo que lee catalogo_amazon.semillas_amazon_listados de la copia de la rama
ARBOL_BARRIDO = LOCAL / 'arbol-barrido.json'  # árbol de departamentos del barrido rápido (importar)
IMPORTADO = LOCAL / 'importado.json'  # hasta qué byte de cada tarjetas.jsonl se importó
ARBOL_ISBN = LOCAL / 'arbol-isbn.json'  # migas de las fichas buscadas por ISBN (amazon_isbn_sueltos.py), debajo del resto
IMPRESOS_B0 = LOCAL / 'impresos-b0.json'  # {asin B0…: fila} de tapas sin ISBN en el listado; amazon_isbn_sueltos lo resuelve
MAS_VENDIDOS = LOCAL / 'mas-vendidos.json'  # {isbn13: fila} de las tarjetas con el distintivo «Más vendido»
MV_PAGINAS = 2  # páginas de cada departamento en el orden por defecto: el nº 1 de cada categoría sale arriba
MV_GUARDAR = 9  # días que dura un distintivo sin volver a verlo (como BESTSELLER_DAYS de build-reading-catalogue.py)
# Nombre de formato de papel en la tarjeta (tapa dura, tapa blanda, bolsillo, rústica, cartoné…); Kindle y audio no.
IMPRESO = re.compile(r'\b(tapa|r[uú]stica|bolsillo|cart[oó]n[eé]?|encuadernaci[oó]n)\b', re.I)
# Claves de cada tarjeta que devuelve amazon_listados_extraer.js.
CAMPOS_TARJETA = ('asin', 'patrocinado', 'titulo', 'autores', 'fecha', 'formatos', 'valoracion', 'opiniones',
                  'insignia', 'insignia_tipo', 'insignia_en', 'edad', 'otras_ofertas', 'opciones', 'imagen')
# Cada campo de una fila del listado/fondo: ('usa', 'módulo') si un consumidor lo lee (el test busca 'campo' en su
# fuente), ('pendiente', 'fase') si lo usará una fase anotada en .ci/PENDIENTES.md, ('descartado', 'motivo').
CAMPOS_FILA = {
    'asin': ('usa', 'amazon_listados_aplicar'),
    'fecha': ('usa', 'catalogo_amazon'),
    'fecha_propia': ('usa', 'amazon_listados_aplicar'),
    'visto': ('usa', 'amazon_listados_aplicar'),
    'pasado': ('usa', 'catalogo_amazon'),
    'nodos': ('usa', 'amazon_listados_aplicar'),
    'formato': ('usa', 'amazon_listados_aplicar'),
    'formatos': ('usa', 'amazon_listados_aplicar'),
    'precio_centimos': ('usa', 'amazon_listados_aplicar'),
    'pvp_centimos': ('usa', 'amazon_listados_aplicar'),
    'valoracion': ('usa', 'amazon_listados_aplicar'),
    'opiniones': ('usa', 'amazon_listados_aplicar'),
    'imagen': ('usa', 'amazon_listados_aplicar'),
    'titulo': ('descartado', 'la ficha trae el título entero de la página del producto; en la fila solo sirve para leerla a mano'),
    'autores': ('usa', 'amazon_listados_aplicar'),  # /e/ID -> amazon_autor_id (autores_amazon)
    'insignia': ('usa', 'amazon_listados_aplicar'),
    'insignia_tipo': ('usa', 'amazon_listados_aplicar'),
    'insignia_en': ('usa', 'amazon_listados_aplicar'),
    'insignia_visto': ('usa', 'amazon_listados_aplicar'),  # día en que se vio el distintivo (filas_locales)
    'otras_ediciones': ('usa', 'catalogo_amazon'),  # otra edición de un libro del catálogo: no gasta altas
    'edad': ('pendiente', 'fase 3 de docs/PROCESO-CARGA-LIBROS.md: edad del público'),
    'segunda_mano_centimos': ('pendiente', 'fase 3 de docs/PROCESO-CARGA-LIBROS.md: segunda mano desde'),
    'opciones': ('descartado', 'el extractor casi nunca lo encuentra y formatos ya trae cada edición'),
    'edicion': ('descartado', 'sale del título, que la ficha ya tiene entero'),
}
GUARDAR_DIAS = 45  # lo visto hace más y ya publicado hace más se olvida (el catálogo ya lo tiene o no lo quiso)
PUBLICAR_CADA = 3600  # segundos entre subidas a la rama mientras hay barrido
# El barrido rápido (amazon_barrido.py, 24 h en el mismo proceso) pasa al fondo y a la ventana del listado cada
# IMPORTAR_CADA segundos y una vez más desde ANTES_CARGA_UTC: la carga nocturna lee la rama a las 22:17 UTC.
IMPORTAR_CADA = 3 * 3600
ANTES_CARGA_UTC = (21, 30)
MADRID = ZoneInfo('Europe/Madrid')
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')


def url_trozo(nodo, pagina=1, orden='date-desc-rank'):
    """Página de un departamento en castellano; `orden=None` es el orden por defecto de Amazon (el único que pinta
    el distintivo «Más vendido»: sondeo del 23/12, 2 en la página 1 sin `s=` y 0 con s=date-desc-rank)."""
    rh = quote(f'n:{nodo},p_n_feature_browse-bin:{CASTELLANO}', safe='')
    return f'https://www.amazon.es/s?i=stripbooks&rh={rh}' + (f'&s={orden}' if orden else '') + f'&page={pagina}'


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


def impreso_b0(formatos):
    """ASIN B0… de un formato impreso de la tarjeta («Tapa dura» con ASIN B0H8Z34ZBR, 21/12), o None. Ese libro sí es
    de papel, pero el listado no da su ISBN: hay que abrir su ficha (amazon_isbn_sueltos, cola de impresos)."""
    return next((f['asin'] for f in formatos if isinstance(f.get('asin'), str) and re.fullmatch(r'B0[A-Z0-9]{8}', f['asin'])
                 and IMPRESO.search(f.get('nombre') or '')), None)


def segunda_mano(texto):
    """«20,66 €(12+ ofertas usadas y nuevas)» -> 2066: desde cuánto se vende por otros vendedores, si alguno es usado."""
    m = re.match(r'([\d.]+,\d{2})\s*€\s*\(.*usad', str(texto or ''))
    return centimos(m.group(1)) if m else None


def libros(datos, nodo, hoy, impresos=None):
    """Tarjetas de una página -> {isbn13: fila}; con el recuento de lo que no se pudo usar. Patrocinadas fuera: no
    siguen el orden por fecha ni son del trozo. Un impreso con ASIN B0… (sin ISBN en la tarjeta) no cuenta como
    solo_digital: su fila va a `impresos` ({asin: fila}) para que el lector abra su ficha y lea el ISBN-13."""
    filas, solo_digital, sin_fecha, impreso_sin_isbn = {}, 0, 0, 0
    for t in datos.get('tarjetas') or []:
        if t.get('patrocinado'):
            continue
        fecha = fecha_iso(t.get('fecha'))
        formatos = t.get('formatos') or []
        # El ASIN de la tarjeta primero (es la edición que Amazon pone delante); si es Kindle, el primer impreso.
        candidatos = [t.get('asin')] + [f.get('asin') for f in formatos]
        asin = next((a for a in candidatos if isbn_de_asin(a)), None) or impreso_b0(formatos)
        if not asin:
            solo_digital += 1
            continue
        if isbn_de_asin(asin) and not fecha:
            sin_fecha += 1
        formato = next((f for f in formatos if f.get('asin') == asin), {})
        fila = {'asin': asin, 'titulo': t.get('titulo'), 'fecha': fecha, 'nodos': [nodo], 'visto': hoy,
                'autores': [{k: v for k, v in a.items() if v} for a in t.get('autores') or [] if a.get('nombre')]}
        if t.get('asin') == asin:
            fila['fecha_propia'] = 1  # la fecha de la tarjeta es la de su ASIN: la de un Kindle no vale para el papel
        # Todos los formatos de la tarjeta (tapa, Kindle, audiolibro) con su ASIN, precio y PVP en céntimos.
        todos = [{k: v for k, v in (('asin', f.get('asin')), ('nombre', f.get('nombre')),
                                    ('precio_centimos', centimos(f.get('precio'))), ('pvp_centimos', centimos(f.get('pvp'))),
                                    ('suscripcion', bool(f.get('suscripcion'))), ('tachado_centimos', centimos(f.get('tachado'))))
                  if v} for f in formatos if f.get('asin')]
        edicion = EDICION.search(t.get('titulo') or '')
        for clave, valor in (('formato', formato.get('nombre')), ('precio_centimos', centimos(formato.get('precio'))),
                             ('pvp_centimos', centimos(formato.get('pvp'))), ('valoracion', t.get('valoracion')),
                             ('opiniones', opiniones(t.get('opiniones'))), ('insignia', t.get('insignia')),
                             ('insignia_tipo', t.get('insignia_tipo')), ('insignia_en', t.get('insignia_en')),
                             ('edad', t.get('edad')), ('segunda_mano_centimos', segunda_mano(t.get('otras_ofertas'))),
                             ('opciones', t.get('opciones')), ('edicion', edicion.group(1).lower() if edicion else None),
                             ('formatos', todos if len(todos) > 1 else None), ('imagen', t.get('imagen'))):
            if valor:
                fila[clave] = valor
        otros = sorted({isbn_de_asin(a) for a in candidatos if a != asin and isbn_de_asin(a)} - {isbn_de_asin(asin)})
        if otros:
            fila['otras_ediciones'] = otros
        if isbn_de_asin(asin):
            filas[isbn_de_asin(asin)] = fila
        else:
            impreso_sin_isbn += 1
            if impresos is not None:
                impresos[asin] = fila
    return filas, {'solo_digital': solo_digital, 'sin_fecha': sin_fecha, 'impreso_sin_isbn': impreso_sin_isbn}


def en_ventana(fila, hoy=None):
    """La fecha de la fila cae en la ventana de la carga (de hoy − VENTANA_CARGA en adelante)."""
    desde = (date.fromisoformat(hoy) if hoy else date.today()) - timedelta(days=VENTANA_CARGA)
    return isinstance(fila, dict) and (fila.get('fecha') or '') >= desde.isoformat()


def guardar_impresos(impresos, path=None, hoy=None):
    """Suma las filas de impresos B0… a IMPRESOS_B0 ({asin: fila}): la fila nueva manda y los departamentos se suman.
    Solo las que amazon_isbn_sueltos puede abrir (`en_ventana`): el barrido del fondo guardaba también las de 1993 en
    adelante, el fichero llegó a 117 MB (218.000 filas, 27.600 útiles) y se reescribía entero en cada página de
    listado, con picos de más de 1 GB de memoria (25/12/2026)."""
    impresos = {asin: fila for asin, fila in impresos.items() if en_ventana(fila, hoy)}
    if not impresos:
        return
    path = Path(path or IMPRESOS_B0)
    todos = {asin: fila for asin, fila in _leer(path, {}).items() if en_ventana(fila, hoy)}
    for asin, fila in impresos.items():
        nodos = sorted(set((todos.get(asin) or {}).get('nodos') or []) | set(fila.get('nodos') or []))
        todos[asin] = {**fila, 'nodos': nodos}
    _escribir(path, todos)


def hojas(estado):
    """Trozos que se recorren: la raíz, o los hijos en los que se partió, hasta abajo. `estado` es el estado entero
    (novedades) o su rama `fondo`: cada uno tiene su propio árbol de partidos."""
    partidos = estado.get('partidos', {})
    pila, salida = [BOOKS_NODE], []
    while pila:
        nodo = pila.pop(0)
        if partidos.get(nodo):
            pila.extend(partidos[nodo])
        else:
            salida.append(nodo)
    return salida


def sembrar(rama, path=None):
    """Sin partidos (estado nuevo o perdido), la rama toma el árbol del barrido rápido (ARBOL_BARRIDO): se recorren
    sus hojas desde el primer día en vez de la raíz, que se corta en la página 2 y deja la tienda sin leer.
    Devuelve True si sembró."""
    if rama.get('partidos'):
        return False
    hijos = {}
    for nodo, info in (_leer(Path(path or ARBOL_BARRIDO), {}) or {}).items():
        padre = (info or {}).get('padre')
        if padre and nodo != BOOKS_NODE:
            hijos.setdefault(str(padre), []).append(str(nodo))
    if not hijos.get(BOOKS_NODE):
        return False
    rama['partidos'] = hijos
    return True


def preparar(estado, hoy):
    """Barrido nuevo cada día: todos los trozos desde la página 1. Lo que se partió se queda partido."""
    if sembrar(estado) or estado.get('dia') != hoy:
        estado['dia'] = hoy
        estado['trozos'] = {nodo: {'pagina': 1} for nodo in hojas(estado)}
    return estado


def siguiente(estado):
    """(nodo, página) por leer, o None si el barrido de hoy terminó."""
    for nodo, trozo in estado.get('trozos', {}).items():
        if not trozo.get('hecho'):
            return nodo, trozo['pagina']
    return None


def preparar_fondo(estado, hoy):
    """Rama `fondo` del estado: sigue donde se quedó (no se reinicia cada día). Con el árbol entero leído, empieza
    otro ciclo desde las hojas ya conocidas: el de mantenimiento."""
    fondo = estado.setdefault('fondo', {})
    if not fondo.get('trozos') or siguiente(fondo) is None:
        sembrar(fondo)
        fondo['ciclo'] = int(fondo.get('ciclo') or 0) + 1
        fondo['inicio'] = hoy
        fondo['trozos'] = {nodo: {'pagina': 1} for nodo in hojas(fondo)}
    return fondo


def es_mas_vendido(fila):
    """¿La tarjeta trae el distintivo «Más vendido»? Por su clase (BEST_SELLER) o por su texto."""
    return (fila.get('insignia_tipo') == 'BEST_SELLER'
            or str(fila.get('insignia') or '').strip().casefold() == 'más vendido')


def preparar_mas_vendidos(estado, hoy):
    """Rama `mas_vendidos` del estado: cada día, cada departamento (las hojas de las novedades) desde la página 1 en
    el orden por defecto, hasta MV_PAGINAS."""
    rama = estado.setdefault('mas_vendidos', {})
    if rama.get('dia') != hoy:
        rama['dia'] = hoy
        rama['trozos'] = {nodo: {'pagina': 1} for nodo in hojas(estado)}
    return rama


def avanzar_mas_vendidos(rama, nodo, datos):
    """Mueve el trozo de más vendidos tras leer su página: 'captcha', 'vacia', 'fin' o 'sigue'."""
    trozo = rama['trozos'][nodo]
    if datos.get('captcha'):
        return 'captcha'  # misma página: el bucle espera y vuelve
    if not [t for t in datos.get('tarjetas') or [] if not t.get('patrocinado')]:
        trozo['hecho'] = 'vacia'
        return 'vacia'
    pedida = int(trozo.get('pagina') or 1)
    pagina = int(datos.get('pagina') or pedida)
    if pagina >= pedida and datos.get('siguiente') and pagina < MV_PAGINAS:
        trozo['pagina'] = pagina + 1
        return 'sigue'
    trozo['hecho'] = 'fin'
    return 'fin'


def guardar_mas_vendidos(filas, hoy, path=None):
    """Suma a MAS_VENDIDOS las filas con el distintivo (la nueva manda, los departamentos se suman) y olvida las no
    vistas en MV_GUARDAR días. Devuelve cuántas filas de `filas` lo traían."""
    path = Path(path or MAS_VENDIDOS)
    nuevas = {isbn: fila for isbn, fila in filas.items() if es_mas_vendido(fila)}
    limite = (date.fromisoformat(hoy) - timedelta(days=MV_GUARDAR)).isoformat()
    todos = {isbn: fila for isbn, fila in _leer(path, {}).items() if (fila.get('visto') or '') >= limite}
    for isbn, fila in nuevas.items():
        nodos = sorted(set((todos.get(isbn) or {}).get('nodos') or []) | set(fila.get('nodos') or []))
        todos[isbn] = {**fila, 'nodos': nodos}
    if nuevas or path.exists():
        _escribir(path, todos)
    return len(nuevas)


def leer_mas_vendidos(hoy=None, path=None):
    """MAS_VENDIDOS sin lo visto hace más de MV_GUARDAR días."""
    hoy = hoy or datetime.now(MADRID).date().isoformat()
    limite = (date.fromisoformat(hoy) - timedelta(days=MV_GUARDAR)).isoformat()
    return {isbn: fila for isbn, fila in (_leer(Path(path or MAS_VENDIDOS), {}) or {}).items()
            if (fila.get('visto') or '') >= limite}


def sanear(estado):
    """Quita del estado los nodos que son filtros y no departamentos (un extractor viejo tomaba el id del filtro de
    idioma como departamento): fuera del árbol, de los partidos y de los trozos, en novedades y en el fondo. Un
    departamento que se queda sin hijos vuelve a leerse desde la página 1."""
    arbol = estado.get('arbol') or {}
    for nodo in FILTROS & set(arbol):
        del arbol[nodo]
    for rama in (estado, estado.get('fondo') or {}):
        partidos = rama.get('partidos') or {}
        trozos = rama.get('trozos') or {}
        for padre in list(partidos):
            hijos = [h for h in partidos[padre] if h not in FILTROS]
            if hijos and padre not in FILTROS:
                partidos[padre] = hijos
                continue
            del partidos[padre]
            if padre not in FILTROS and padre in trozos:
                trozos[padre] = {'pagina': 1}
        for nodo in FILTROS & set(trozos):
            del trozos[nodo]
    return estado


def registrar(estado, nodo, datos):
    """Apunta en el árbol de categorías los departamentos del panel. Se baja desde la raíz, así que los antepasados
    ya están: un departamento nuevo en el panel de `nodo` es hijo suyo."""
    arbol = estado.setdefault('arbol', {})
    arbol.setdefault(BOOKS_NODE, {'nombre': 'Libros', 'padre': None})
    for d in datos.get('departamentos') or []:
        hijo, nombre = d.get('nodo'), str(d.get('nombre') or '').lstrip('‹ ').strip()
        if not hijo or not nombre or hijo in FILTROS:
            continue
        if hijo == nodo or hijo in arbol:
            arbol.setdefault(hijo, {'nombre': nombre, 'padre': None})
            if hijo == nodo and hijo != BOOKS_NODE:
                arbol[hijo]['nombre'] = nombre
            continue
        arbol[hijo] = {'nombre': nombre, 'padre': nodo}
    return [h for h, d in arbol.items() if d.get('padre') == nodo]


def avanzar(estado, nodo, datos, hoy, fondo=False):
    """Mueve el trozo tras leer su página. Devuelve lo que pasó: 'captcha', 'vacia', 'fin', 'partido' o 'sigue'.
    Con `fondo`, el trozo es de la rama `fondo` (sin corte de fecha, y un departamento con hijos se parte ya en la
    página 1 para que cada libro quede en su categoría más fina)."""
    raiz, estado = estado, (estado['fondo'] if fondo else estado)
    trozo = estado['trozos'][nodo]
    if datos.get('captcha'):
        return 'captcha'  # el trozo se queda en la misma página: el bucle espera y vuelve
    hijos = registrar(raiz, nodo, datos)
    if fondo and int(trozo.get('pagina') or 1) == 1 and hijos:
        estado.setdefault('partidos', {})[nodo] = hijos
        trozo['hecho'] = 'partido'
        for hijo in hijos:
            estado['trozos'].setdefault(hijo, {'pagina': 1})
        return 'partido'
    tarjetas = [t for t in datos.get('tarjetas') or [] if not t.get('patrocinado')]
    if not tarjetas:
        trozo['hecho'] = 'sin_resultados' if datos.get('sin_resultados') else 'vacia'
        return 'vacia'  # una página sin tarjetas ni aviso de Amazon es maqueta nueva: se cuenta, no se insiste hoy
    corte = (date.fromisoformat(hoy) - timedelta(days=FRESH_BACK)).isoformat()
    fechas = [f for f in (fecha_iso(t.get('fecha')) for t in tarjetas) if f]
    # Corta cuando la mitad de la página ya es vieja: «date-desc» de Amazon mezcla reediciones y una sola tarjeta
    # vieja cortaba hojas con libros frescos detrás (barrido 22/12: 16 % de las novedades perdidas; con la mediana,
    # 0,9 %, que recoge el fondo).
    if not fondo and fechas and sorted(fechas)[len(fechas) // 2] < corte:
        trozo['hecho'] = 'corte'
        return 'fin'
    pedida = int(trozo.get('pagina') or 1)
    pagina = int(datos.get('pagina') or pedida)
    if pagina < pedida:
        trozo['hecho'] = 'fin'  # Amazon sirvió otra página que la pedida (no hay tantas): sin esto se relee en bucle
        return 'fin'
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


def fusionar(viejo, nuevo, hoy, olvidar=True):
    """Une dos listados (el remoto y el local): de cada libro, la fila vista más tarde. Se olvida lo visto hace más de
    GUARDAR_DIAS días cuya fecha también queda atrás: ya pasó por la cola de altas (el fondo, `olvidar=False`, no
    olvida nada). Una fila del pasado (`pasado`: el día que la soltó `carriles_fondo`) dura PASADO_GUARDAR días."""
    limite = (date.fromisoformat(hoy) - timedelta(days=GUARDAR_DIAS)).isoformat()
    pasado = (date.fromisoformat(hoy) - timedelta(days=PASADO_GUARDAR)).isoformat()
    junto = dict(viejo)
    for isbn, fila in nuevo.items():
        antes = junto.get(isbn)
        if antes is None or fila.get('visto', '') >= antes.get('visto', ''):
            junto[isbn] = dict(fila)
        marca = max((antes or {}).get('pasado') or '', fila.get('pasado') or '')
        if marca:
            junto[isbn]['pasado'] = marca
        # Los departamentos se suman: un libro está en todos los que lo listaron (así se cruza con las categorías).
        if antes is not None:
            nodos = sorted(set(antes.get('nodos') or []) | set(fila.get('nodos') or []))
            if nodos:
                junto[isbn] = dict(junto[isbn], nodos=nodos)
    return {isbn: fila for isbn, fila in sorted(junto.items())
            if not olvidar or fila.get('visto', '') >= limite or (fila.get('fecha') or '') >= limite
            or (fila.get('pasado') or '') >= pasado}


def carriles_fondo(conocidos, estado, hoy, path=None, cupo=PASADO_DIA, pasado=True):
    """Filas del fondo que pasan hoy al listado (lo que la carga nocturna pone en su cola), en dos carriles:
    - ventana: todo lo que el catálogo no tiene con fecha desde hoy − VENTANA_CARGA, futuro incluido;
    - pasado: `cupo` libros más viejos, del más reciente al más viejo (los sin fecha al final), marcados con
      `pasado: hoy`. El cursor estado['pasado'] baja cada día; al acabar el fondo empieza otra vuelta (lo que entró
      en el catálogo ya es conocido y no vuelve). El mismo día devuelve lo mismo.
    Con `pasado=False` (las importaciones del barrido a lo largo del día) solo la ventana, sin tocar el cursor."""
    corte = (date.fromisoformat(hoy) - timedelta(days=VENTANA_CARGA)).isoformat()
    if not pasado:
        return {isbn: fila for isbn, fila in leer_fondo(path).items()
                if isbn not in conocidos and (fila.get('fecha') or '') >= corte}
    cursor = estado.setdefault('pasado', {})
    if cursor.get('dia') != hoy:
        cursor.update(dia=hoy, inicio=cursor.get('hasta'))
    inicio = tuple(cursor['inicio']) if cursor.get('inicio') else None
    salida, viejas, filas = {}, [], leer_fondo(path)
    for isbn, fila in filas.items():
        if isbn in conocidos:
            continue
        clave = (fila.get('fecha') or '', isbn)
        if clave[0] >= corte:
            salida[isbn] = fila
        elif inicio is None or clave < inicio:
            viejas.append(clave)
    viejas.sort(reverse=True)
    elegidas = viejas[:cupo]
    cursor['hasta'] = list(elegidas[-1]) if elegidas else None  # sin nada más viejo: mañana otra vuelta
    if elegidas:
        for _, isbn in elegidas:
            salida[isbn] = dict(filas[isbn], pasado=hoy)
    return salida


_FONDO_LEIDO = {}  # ruta -> (inodo, bytes leídos, últimos bytes leídos, filas)


class Filas(MutableMapping):
    """{isbn13: fila} con cada fila guardada como texto JSON y descifrada al pedirla.

    24/12/2026: las 272.000 filas del fondo como diccionarios ocupaban 660 MB del lector de Amazon, todo el día, para
    consultarse un rato cada media hora; como texto son 150 MB. Lo que devuelve `filas[isbn]` es una copia: para
    cambiar una fila hay que volver a asignarla."""

    def __init__(self, textos=None):
        self._textos = dict(textos or {})

    def __getitem__(self, isbn):
        return json.loads(self._textos[isbn])

    def __setitem__(self, isbn, fila):
        self._textos[isbn] = json.dumps(fila, ensure_ascii=False, sort_keys=True).encode('utf-8')

    def __delitem__(self, isbn):
        del self._textos[isbn]

    def __iter__(self):
        return iter(self._textos)

    def __len__(self):
        return len(self._textos)

    def __contains__(self, isbn):  # sin descifrar la fila
        return isbn in self._textos

    def copy(self):
        return Filas(self._textos)


def _unir_linea(filas, linea):
    try:
        isbn, fila = json.loads(linea)
    except (ValueError, TypeError, UnicodeDecodeError):
        return  # una línea a medias (corte de luz a mitad de escritura) no tumba el resto
    antes = filas.get(isbn)
    if antes is not None:
        nodos = sorted(set(antes.get('nodos') or []) | set(fila.get('nodos') or []))
        fila = fila if fila.get('visto', '') >= antes.get('visto', '') else antes
        fila = dict(fila, nodos=nodos) if nodos else fila
    filas[isbn] = fila


def leer_fondo(path=None):
    """fondo.jsonl -> {isbn13: fila}, con la fila más reciente de cada libro y sus departamentos sumados.

    Incremental: el fichero solo crece por el final (se compacta al subir, con otro inodo), así que de una llamada a
    otra se leen solo las líneas nuevas. 23/12: el lector de Amazon releía entero un fondo de 225 MB cada 30 min
    (poner_cola) y, con la RAM justa, el hilo principal pasaba más de una hora dentro y no llegaba a publicar.
    Si el fichero se reescribe (otro inodo, más corto o distinto antes de lo ya leído) se relee desde cero.
    Devuelve unas `Filas` nuevas: quien las modifica no toca la caché."""
    path = Path(path or FONDO)
    clave = str(path.resolve()) if path.exists() else str(path)
    try:
        st = path.stat()
        with open(path, 'rb') as f:
            ino, pos, cola, filas = _FONDO_LEIDO.get(clave, (None, 0, b'', None))
            valido = filas is not None and ino == st.st_ino and st.st_size >= pos
            if valido and cola:
                f.seek(pos - len(cola))
                valido = f.read(len(cola)) == cola
            if not valido:
                pos, filas = 0, Filas()
            f.seek(pos)
            for linea in f:
                if not linea.endswith(b'\n'):
                    break  # la última línea aún a medias: se relee entera la próxima vez
                _unir_linea(filas, linea.decode('utf-8', errors='replace'))
                pos += len(linea)
                cola = linea[-64:]
    except OSError:
        _FONDO_LEIDO.pop(clave, None)
        return Filas()
    _FONDO_LEIDO[clave] = (st.st_ino, pos, cola if pos else b'', filas)
    return filas.copy()


def compactar_fondo(path=None):
    """Reescribe fondo.jsonl con una línea por libro; devuelve las filas."""
    path = path or FONDO
    filas = leer_fondo(path)
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        for isbn in sorted(filas):
            f.write(json.dumps([isbn, filas[isbn]], ensure_ascii=False, sort_keys=True) + '\n')
    tmp.replace(path)
    return filas


def subir_fondo(path=None):
    """Sube el fondo compactado y comprimido a la release `amazon-fondo` (sin historial: se sustituye). Si la release
    no existe se crea, como prerelease y sin marcarla como la última."""
    path = path or FONDO
    filas = compactar_fondo(path)
    gz = path.with_name('fondo.jsonl.gz')
    with open(path, 'rb') as origen, gzip.open(gz, 'wb') as destino:
        destino.write(origen.read())
    if subprocess.run(['gh', 'release', 'view', RELEASE], cwd=ROOT, capture_output=True).returncode != 0:
        subprocess.run(['gh', 'release', 'create', RELEASE, '--prerelease', '--latest=false', '--title',
                        'Fondo de catálogo de Amazon', '--notes',
                        'Todas las filas del barredor de listados (scripts/amazon_listados.py). Se sustituye cada día.'],
                       cwd=ROOT, check=True, capture_output=True)
    subprocess.run(['gh', 'release', 'upload', RELEASE, str(gz), '--clobber'], cwd=ROOT, check=True, capture_output=True)
    return len(filas)


def arbol_completo(estado=None):
    """Árbol de departamentos: manda el del barrido rápido (ARBOL_BARRIDO, baja desde «Libros»), luego las migas de las
    fichas buscadas por ISBN (ARBOL_ISBN) y, solo para los nodos que nadie más trae, lo que apuntó el barredor.

    El barredor entra directo en departamentos sueltos y, si el panel le enseña antes al antepasado, lo apunta como
    hijo: 138 de sus 302 nodos tenían el padre al revés. Mandaba él y, mezclado con el bueno, 1.391 nodos acababan
    siendo antepasados de sí mismos y 4.815 libros con rutas en bucle (24/12/2026)."""
    arbol = dict((estado if estado is not None else _leer(ESTADO, {})).get('arbol') or {})
    arbol.update(_leer(ARBOL_ISBN, {}))
    arbol.update(_leer(ARBOL_BARRIDO, {}))
    return arbol


def importar(origen, hoy=None, arbol=None, fondo=None, importado=None):
    """Tarjetas de un barrido rápido (una por línea, con su `nodo`) -> fondo.jsonl, por la misma `libros()` que el
    barredor. Sigue desde el byte donde se quedó (el barrido no para de añadir); si el fichero encogió, empieza de
    nuevo. `arbol`: el estado.json del barrido, cuyo árbol se guarda en ARBOL_BARRIDO. Devuelve el recuento."""
    origen, fondo, importado = Path(origen), Path(fondo or FONDO), Path(importado or IMPORTADO)
    hoy = hoy or datetime.now(MADRID).date().isoformat()
    marcas = _leer(importado, {})
    desde = int(marcas.get(str(origen.resolve())) or 0)
    if desde > origen.stat().st_size:
        desde = 0
    cuenta = {'lineas': 0, 'libros': 0, 'solo_digital': 0, 'sin_fecha': 0, 'impreso_sin_isbn': 0, 'rotas': 0}
    impresos = {}
    fondo.parent.mkdir(parents=True, exist_ok=True)
    with open(origen, 'rb') as f, open(fondo, 'a', encoding='utf-8') as destino:
        f.seek(desde)
        for linea in f:
            if not linea.endswith(b'\n'):
                break  # línea a medio escribir por el barrido: la próxima vez
            desde += len(linea)
            cuenta['lineas'] += 1
            try:
                tarjeta = json.loads(linea)
            except ValueError:
                cuenta['rotas'] += 1
                continue
            filas, otras = libros({'tarjetas': [tarjeta]}, str(tarjeta.get('nodo') or BOOKS_NODE), hoy, impresos)
            for clave, n in otras.items():
                cuenta[clave] += n
            cuenta['libros'] += len(filas)
            destino.writelines(json.dumps([isbn, fila], ensure_ascii=False, sort_keys=True) + '\n'
                               for isbn, fila in filas.items())
    guardar_impresos(impresos)
    marcas[str(origen.resolve())] = desde
    _escribir(importado, marcas)
    if arbol:
        nodos = (_leer(Path(arbol), {}) or {}).get('arbol') or {}
        if nodos:
            _escribir(ARBOL_BARRIDO, nodos)
            cuenta['departamentos'] = len(nodos)
    return cuenta


def _leer(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _escribir(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    # Sin sangrado: con él, json no usa su codificador en C. 31/12/2026: guardar una página de listado gastaba 13 s de
    # procesador en los dos ficheros grandes (44 y 13 MB); así, 3 s.
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')
    tmp.replace(path)


def para_rama(listado):
    """La copia de la rama catalogo-estado: solo CAMPOS_RAMA, una fila por línea (diferencias pequeñas en git)."""
    filas = [json.dumps(isbn) + ':' + json.dumps({k: fila[k] for k in CAMPOS_RAMA if fila.get(k)},
                                                 ensure_ascii=False, sort_keys=True, separators=(',', ':'))
             for isbn, fila in sorted(listado.items())]
    return ('{\n' + ',\n'.join(filas) + '\n}\n').encode('utf-8')


class Barredor:
    """Lee una página de listado por turno; el bucle de la auditoría intercala estos turnos con las fichas."""

    def __init__(self, lector, extractor=None, pausa=(1.5, 4.0), fondo=False, rapido=False):
        self.lector = lector  # amazon_edge.Lector (o un doble en los tests): cargar(url) y evaluar(js)
        self.fondo = fondo  # seguir con el fondo de catálogo cuando las novedades del día terminan
        # 23/12: con el barrido rápido en el mismo Edge (scripts/amazon_barrido.py, varias pestañas) el fondo lo lee él;
        # este barredor solo lee las novedades del día y sigue publicando el fondo (importar_barrido, carriles, release).
        self.rapido = rapido
        self.conocidos = set()  # ISBN del catálogo (los pone el bucle): sus filas del fondo van al listado publicado
        self.forzar = False
        self.extractor = extractor or EXTRACTOR.read_text(encoding='utf-8')
        self.pausa = pausa
        self.estado = sanear(_leer(ESTADO, {}))
        self.listado = _leer(SALIDA, {})
        self.publicado = time.time()
        self.cambios = 0

    def pendiente(self, hoy):
        # Una vuelta entera del fondo y a dormir (David, 22/12): el motor no se queda 24 h abierto releyendo lo que ya
        # leyó; al día siguiente la tarea arranca otra vuelta (preparar_fondo siembra el ciclo nuevo).
        if siguiente(preparar(self.estado, hoy)) is not None:
            return True
        if siguiente(preparar_mas_vendidos(self.estado, hoy)) is not None:
            return True  # el trozo diario de más vendidos va también con el barrido rápido (una sola pestaña)
        return self.fondo and not self.rapido and (self.estado.get('fondo') or {}).get('terminado') != hoy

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
        paso, fondo = siguiente(self.estado), False
        if paso is None and (mv := siguiente(preparar_mas_vendidos(self.estado, hoy))) is not None:
            return self.turno_mas_vendidos(hoy, *mv)
        if paso is None and self.fondo and not self.rapido:
            paso, fondo = siguiente(preparar_fondo(self.estado, hoy)), True
        if paso is None:
            return None
        nodo, pagina = paso
        datos = self.leer(url_trozo(nodo, pagina))
        resultado = avanzar(self.estado, nodo, datos, hoy, fondo=fondo)
        if resultado != 'captcha':
            impresos = {}
            filas, cuenta = libros(datos, nodo, hoy, impresos)
            guardar_impresos(impresos, hoy=hoy)  # tapas B0… sin ISBN: amazon_isbn_sueltos abre su ficha
            if fondo:
                FONDO.parent.mkdir(parents=True, exist_ok=True)
                with open(FONDO, 'a', encoding='utf-8') as f:
                    f.writelines(json.dumps([isbn, fila], ensure_ascii=False, sort_keys=True) + '\n'
                                 for isbn, fila in filas.items())
                corte = (date.fromisoformat(hoy) - timedelta(days=VENTANA_CARGA)).isoformat()
                filas = {isbn: fila for isbn, fila in filas.items()
                         if isbn in self.conocidos or (fila.get('fecha') or '') >= corte}
                if siguiente(self.estado['fondo']) is None:  # última hoja del ciclo: vuelta completa
                    self.estado['fondo']['terminado'] = hoy
                    self.forzar = True
            elif siguiente(self.estado) is None:
                self.forzar = True  # novedades del día leídas: se publican sin esperar la hora
            self.listado = fusionar(self.listado, filas, hoy)
            self.cambios += len(filas) or (resultado == 'partido')
            dia = self.estado.setdefault('recuento', {})
            if dia.get('dia') != hoy:
                dia.clear()
                dia['dia'] = hoy
            for clave, n in (('paginas', 1), ('libros', len(filas)), *cuenta.items(), (resultado, 1)):
                dia[clave] = dia.get(clave, 0) + n
            _escribir(SALIDA, self.listado)
        _escribir(ESTADO, self.estado)
        print(f'Listado{" fondo" if fondo else ""} {nodo} p{pagina}: {resultado}, '
              f'{len(datos.get("tarjetas") or [])} tarjetas', flush=True)
        return resultado

    def turno_mas_vendidos(self, hoy, nodo, pagina):
        """Una página de un departamento en el orden por defecto: las tarjetas con «Más vendido» -> MAS_VENDIDOS."""
        datos = self.leer(url_trozo(nodo, pagina, orden=None))
        resultado = avanzar_mas_vendidos(self.estado['mas_vendidos'], nodo, datos)
        if resultado != 'captcha':
            filas, _ = libros(datos, nodo, hoy)
            n = guardar_mas_vendidos(filas, hoy)
            dia = self.estado.setdefault('recuento', {})
            if dia.get('dia') != hoy:
                dia.clear()
                dia['dia'] = hoy
            for clave, cuanto in (('paginas_mas_vendidos', 1), ('mas_vendidos', n)):
                dia[clave] = dia.get(clave, 0) + cuanto
            print(f'Más vendidos {nodo} p{pagina}: {resultado}, {len(datos.get("tarjetas") or [])} tarjetas, '
                  f'{n} con distintivo', flush=True)
        _escribir(ESTADO, self.estado)
        return resultado

    def fondo_al_listado(self, hoy, ahora=None):
        """Lo nuevo del barrido rápido -> fondo -> listado, dentro del bucle (sin tarea aparte). La primera vez del día
        van los dos carriles (ventana y pasado con su cupo); después, cada IMPORTAR_CADA y otra vez desde
        ANTES_CARGA_UTC, solo la ventana si el barrido trajo libros: el cupo del pasado no crece en el día y la carga
        nocturna lee en la rama lo que el barrido vio hasta poco antes. Devuelve True si hay que publicar ya."""
        diario = self.estado.get('carriles') != hoy
        if not diario and not toca_importar(self.estado, ahora):
            return False
        cuenta = importar_barrido(hoy)
        self.estado['importado_en'] = (ahora or datetime.now(timezone.utc)).isoformat(timespec='seconds')
        _escribir(ESTADO, self.estado)
        if not FONDO.exists() or not (diario or (cuenta or {}).get('libros')):
            return False
        filas = carriles_fondo(self.conocidos, self.estado, hoy, cupo=PASADO_DIA, pasado=diario)
        nuevas = sum(1 for isbn in filas if isbn not in self.listado)
        self.listado = fusionar(self.listado, filas, hoy)
        if diario:
            self.estado['carriles'] = hoy
        self.cambios += len(filas) if diario else nuevas
        _escribir(SALIDA, self.listado)
        _escribir(ESTADO, self.estado)
        print(f'Carriles del fondo{"" if diario else " (solo ventana)"}: {len(filas)} libros al listado, {nuevas} nuevos '
              f'({sum(1 for f in filas.values() if f.get("pasado"))} del pasado)', flush=True)
        return diario or nuevas > 0

    def publicar(self, forzar=False):
        """Sube el listado a la rama catalogo-estado si hay cambios y toca (cada hora, o al acabar el barrido)."""
        forzar, self.forzar = forzar or self.forzar, False
        hoy = datetime.now(MADRID).date().isoformat()
        if self.fondo and self.conocidos and self.fondo_al_listado(hoy):
            forzar = True
        if not self.cambios or (not forzar and time.time() - self.publicado < PUBLICAR_CADA):
            return False
        import catalogo_estado
        propio = self.listado
        arbol = arbol_completo(self.estado)
        if arbol:
            catalogo_estado.escribir(CATEGORIAS, (json.dumps(arbol, ensure_ascii=False, indent=1,
                                                             sort_keys=True) + '\n').encode('utf-8'),
                                     f'Categorías de Amazon {hoy}: {len(arbol)} departamentos')
        if self.fondo and self.estado.get('fondo_subido') != hoy and FONDO.exists():
            try:
                n = subir_fondo()
                self.estado['fondo_subido'] = hoy
                _escribir(ESTADO, self.estado)
                print(f'Fondo subido a la release {RELEASE}: {n} libros', flush=True)
            except (OSError, subprocess.CalledProcessError) as exc:  # se reintenta en la próxima publicación
                print(f'Fondo sin subir: {exc}', flush=True)

        def rehacer(remoto):
            try:
                viejo = json.loads(remoto.decode('utf-8')) if remoto else {}
            except ValueError:
                viejo = {}
            return para_rama(fusionar(viejo, propio, hoy))

        catalogo_estado.escribir(NOMBRE, rehacer(None), f'Listados de Amazon {hoy}: {len(propio)} libros', rehacer=rehacer)
        self.publicado, self.cambios = time.time(), 0
        return True


def raices_locales():
    """Carpetas .local donde puede estar un barrido: la de este checkout y la del checkout principal (los worktrees
    comparten el barrido de C:/GIT/web-escritor/.local/amazon-barrido)."""
    raices = [(ROOT / '.local').resolve()]
    try:
        comun = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=ROOT,
                               capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        raices.append((Path(comun).parent / '.local').resolve())
    except (OSError, subprocess.SubprocessError):
        pass
    return raices


def ruta_local(ruta):
    """La ruta de la CLI, resuelta y solo si cae dentro de un .local (no lee ni escribe marcas fuera)."""
    ruta = Path(ruta).resolve()
    if not any(ruta.is_relative_to(raiz) for raiz in raices_locales()):
        raise SystemExit(f'{ruta}: fuera de .local (solo se importan barridos de .local/)')
    return ruta


def barrido_compartido():
    """tarjetas.jsonl del barrido rápido continuo: en el .local del checkout principal (lo comparten los worktrees)."""
    return raices_locales()[-1] / 'amazon-barrido' / 'tarjetas.jsonl'


def heredar_marca(rotado, actual, importado=None):
    """El barrido continuo rota tarjetas.jsonl a tarjetas-SELLO.jsonl (amazon_barrido.rotar). La primera vez que se ve
    un rotado, hereda la marca de bytes que tenía el actual (era el mismo fichero) y el actual, que es nuevo, vuelve a
    0. Los rotados se leen del más viejo al más nuevo, así que con dos rotaciones seguidas el segundo hereda el 0."""
    importado = Path(importado or IMPORTADO)
    marcas = _leer(importado, {})
    clave_rotado, clave_actual = str(Path(rotado).resolve()), str(Path(actual).resolve())
    if clave_rotado in marcas:
        return False
    marcas[clave_rotado] = min(int(marcas.get(clave_actual) or 0), Path(rotado).stat().st_size)
    marcas[clave_actual] = 0
    _escribir(importado, marcas)
    return True


def toca_importar(estado, ahora=None):
    """¿Toca pasar el barrido rápido al fondo? Sin importación anterior, a las IMPORTAR_CADA de la última, o la
    primera vez desde ANTES_CARGA_UTC de hoy (la que llega a la carga nocturna)."""
    ahora = ahora or datetime.now(timezone.utc)
    try:
        previo = datetime.fromisoformat(estado.get('importado_en') or '')
    except ValueError:
        return True
    if previo.tzinfo is None:
        previo = previo.replace(tzinfo=timezone.utc)
    if (ahora - previo).total_seconds() >= IMPORTAR_CADA:
        return True
    hora, minuto = ANTES_CARGA_UTC
    previa = ahora.astimezone(timezone.utc).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return previo < previa <= ahora


def importar_barrido(hoy=None, origen=None):
    """Lo nuevo del barrido rápido -> fondo, antes de los carriles del día (así la carga nocturna siempre usa el
    barrido sin lanzar nada a mano). Sin barrido o con error de disco, sigue con el fondo que haya."""
    from amazon_barrido import ficheros_tarjetas
    origen = Path(origen) if origen else barrido_compartido()
    ficheros = ficheros_tarjetas(origen)
    if not ficheros:
        return None
    estado = origen.with_name('estado.json')
    cuenta = {}
    try:
        for fichero in ficheros:
            if fichero != origen:
                heredar_marca(fichero, origen)
            parte = importar(fichero, hoy=hoy, arbol=estado if fichero == origen and estado.exists() else None)
            for clave, n in parte.items():
                cuenta[clave] = n if clave == 'departamentos' else cuenta.get(clave, 0) + n
    except OSError as exc:
        print(f'Barrido rápido sin importar ({origen}): {exc}', flush=True)
        return None
    print(f'Barrido rápido importado: {json.dumps(cuenta, ensure_ascii=False)}', flush=True)
    return cuenta


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='Barredor de listados de Amazon: barrido rápido continuo e importación.')
    sub = parser.add_subparsers(dest='orden', required=True)
    imp = sub.add_parser('importar', help='tarjetas.jsonl del barrido rápido -> fondo.jsonl')
    imp.add_argument('tarjetas', type=Path)
    imp.add_argument('--estado', type=Path, help='estado.json del barrido (su árbol de departamentos)')
    bar = sub.add_parser('barrer', help='barrido rápido continuo de Libros (castellano) -> tarjetas.jsonl')
    bar.add_argument('--pestanas', type=int, default=4, help='pestañas (trabajadores) del Edge')
    bar.add_argument('--puerto', type=int, default=9290, help='puerto CDP del Edge propio del barrido')
    bar.add_argument('--horas', type=float, help='parar al cabo de estas horas (la tarea de Windows lo relanza)')
    args = parser.parse_args(argv)
    if args.orden == 'barrer':
        import amazon_barrido
        amazon_barrido.barrer(pestanas=args.pestanas, puerto=args.puerto, horas=args.horas)
        return 0
    cuenta = importar(ruta_local(args.tarjetas), arbol=ruta_local(args.estado) if args.estado else None)
    print(json.dumps(cuenta, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
