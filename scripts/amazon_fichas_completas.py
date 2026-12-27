"""Fase 2 de docs/PROCESO-CARGA-LIBROS.md: la ficha entera de cada libro, guardada una vez, y la cola de los que faltan.

Almacén: `completas/<ASIN>.json.gz` junto al registro de la auditoría, en el PC y fuera de git (lleva opiniones y textos
ajenos: son material de trabajo y no se publican). Cada fichero guarda el bloque del extractor tal cual, así que un dato
que hoy no se usa se puede aprovechar mañana sin volver a pedir la página.

Cola: los libros del documento maestro (fondo.jsonl) que no están en la web. Primero los que salen de hoy en adelante,
semana a semana; después los salidos en los últimos RECIENTE días; al final el fondo, autor por autor (`del_fondo`).
`nuevos.json` apunta cómo quedó cada uno:
  leido          ficha completa guardada: lista para publicar
  sin_portada    Amazon enseña su imagen gris; se relee cuando el listado diario ya traiga cubierta
  autopublicado  lo dice su editorial (KDP, Lulu…, o el propio autor) o su ISBN (978-84-09): apartado
  otro_idioma    no está en español: apartado hasta que exista el filtro de idiomas
  espera         a la ficha le falta otro dato sin el que no se publica; se relee cada día (sin editorial, cada 7)
  descartado     no es un libro de lectura, o la ficha es de otro libro
  error          no se pudo leer; se reintenta al día siguiente
Solo `leido` sale del PC hacia la carga. De los apartados se conserva la ficha entera.
«publicado» no se apunta: lo dice el catálogo, que es quien lo sabe.
"""
import gzip
import json
import re
import sys
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from author_names import author_key, may_have_card  # noqa: E402
from fecha_cercana import cercania, lejana  # noqa: E402
from reading_amazon_market import edge_extract, isbn10, page_ficha, page_is_captcha, page_synopsis  # noqa: E402
from reading_autopublicado import motivo as autopublicado  # noqa: E402
from reading_sinopsis_idioma import codigo_lengua  # noqa: E402
from reading_taxonomy import non_reading_reason  # noqa: E402

ISBN_ESPANOL = ('97884', '97913')  # solo ordena la lectura: si un libro entra lo dicen su idioma y su editorial
PUBLICAR_CADA = 3600     # segundos entre subidas de las fichas listas
# Opiniones con las que un libro del fondo se lee aunque su autor no esté en la web: «Patria» o «El asesinato de
# Pitágoras» no habrían entrado nunca (7.359 así el 26/12/2026).
MUY_LEIDO = 50
ATRAS = 7               # días hacia atrás que se leen sin mirar en qué país se publicó
# Novedad: el 82 % de los clics de Google es de libros de los últimos 90 días. Con 7, los de octubre y noviembre esperaban
# detrás del fondo, que ya llenaba LISTOS_MAX: 1.583 en español y con cubierta sin leer el 27/12 («Diario de un gato asesino»).
RECIENTE = 90
TANDA = 16              # fichas por petición con el lector ligero
# Libros leídos que esperan a la carga: con estos no se abre más fondo, y no se suben más. Son unos 4 KB cada uno y la
# rama pública los guarda en un solo fichero (6.000 son unos 25 MB; GitHub rechaza los de 100). Hasta el 26/12 eran 3.000:
# el lector se paraba con 32.000 libros en cola porque la carga aún no se había llevado los leídos.
LISTOS_MAX = 6000
# Días que espera un leído a la carga. Después no ocupa sitio de otro y su ficha se vuelve a leer: a las preventas les
# falta la encuadernación o llevan una categoría provisional («Libros de texto»). 26/12: 52 de 207 rechazados, por eso.
CADUCA_LISTO = 7
RELEER_ESPERA = 1       # días entre lecturas de una ficha incompleta o con error
RELEER_FONDO = 90       # un libro que salió hace más de FONDO_DIAS ya no va a cambiar de ficha
FONDO_DIAS = 60
RELEER_SIN_EDITORIAL = 7  # una preventa la recibe más tarde; si nunca llega, suele ser autopublicado
SIN_EDITORIAL = 'sin editorial'
ENTRAN = ('leido', 'sin_portada')  # ya o en cuanto tengan cubierta
REGLAS_V = 6            # subirla al cambiar `veredicto`: lo ya leído se vuelve a juzgar sin abrir la página
# Lo que solo pinta el navegador: una lectura sin él no borra lo que ya se tenía.
SOLO_NAVEGADOR = ('formatos', 'carruseles', 'videos')

# Para qué sirve cada dato del bloque que page_ficha no interpreta (los que sí, en reading_amazon_market.CAMPOS_FICHA).
# tests/test_amazon_fichas_completas.py exige que todo lo que devuelve el extractor tenga destino en uno de los dos.
CAMPOS_BLOQUE = {
    'url': 'control', 'titulo_pagina': 'control', 'no_encontrada': 'control', 'captcha': 'control',
    'titulo': 'libro.titulo',
    'descripcion': 'libro.sinopsis_completa (con párrafos la da page_synopsis del HTML)',
    'editorial': 'textos de la editorial (contraportada, críticas): sinopsis si no hay descripción y material para la IA',
    'valoracion': 'nota media (reading-market.json)', 'valoraciones': 'número de opiniones (reading-market.json)',
    'opiniones': 'material para nuestras reseñas (resenas_lectores): texto, estrellas, país y fecha, sin nombres; no se publica',
    'resumen_opiniones': '«Los clientes dicen»: material para el texto de la IA; no se publica',
    'aplus': 'láminas de la editorial y otros libros del autor: material para la ficha; pintarlo es diseño, con David',
    'videos': 'vídeo de la editorial: pintarlo es diseño, con David',
    'imagenes': 'imágenes interiores (id de Amazon): pintarlas es diseño, con David',
    'idiomas_obra': 'page_ficha',
    'numero_uno': 'distintivo «Más vendido» y su categoría', 'serie_texto': 'saga cuando los detalles no la traen',
    'descuento': 'descuento (se calcula del precio y el PVP; sirve de comprobación)',
    'comprados_mes': 'ventas del último mes, si Amazon las enseña: orden de prioridad',
    'muestra': '«Leer muestra»: enlace en la ficha; pintarlo es diseño, con David',
    'migas_nodos': 'nodo de Amazon de cada categoría (amazon_isbn_sueltos)',
    'autores_tarjeta': 'página, foto y biografía de cada autor (page_ficha, amazon_autores)',
    'portada': 'cubierta de este formato', 'precio': 'precio de la edición abierta (audit_book)',
    'precios_audible': 'precio de compra del audiolibro (audible_public_price)',
    'firma': 'autores, traductores e ilustradores (page_ficha)', 'bio_editorial': 'biografía del autor (page_ficha)',
    'detalles': 'page_ficha', 'formatos': 'page_ficha', 'mas_vendidos': 'page_ficha', 'migas': 'page_ficha', 'pvp': 'page_ficha',
    'carruseles': 'page_ficha', 'disponibilidad': 'page_ficha', 'histograma': 'page_ficha', 'segunda_mano': 'page_ficha',
    'comprados_juntos': 'page_ficha',
}


def asin_de(url):
    m = re.search(r'/dp/([A-Z0-9]{10})', url or '')
    return m[1] if m else None


class Almacen:
    """Una ficha por fichero: escribir una no reescribe las demás."""

    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)

    def ruta(self, asin):
        return self.carpeta / f'{asin}.json.gz'

    def leer(self, asin):
        try:
            return json.loads(gzip.decompress(self.ruta(asin).read_bytes()))
        except (OSError, EOFError, ValueError):
            return None

    def guardar(self, asin, bloque, dia, entera=False):
        antes = self.leer(asin) or {}
        previo = antes.get('bloque') or {}
        if not entera and antes.get('entera'):
            bloque = {**bloque, **{k: previo[k] for k in SOLO_NAVEGADOR if previo.get(k)}}
        ficha = {'asin': asin, 'leida': dia, 'entera': dia if entera else antes.get('entera'), 'bloque': bloque}
        self.carpeta.mkdir(parents=True, exist_ok=True)
        ruta = self.ruta(asin)
        tmp = ruta.with_name(f'{asin}.tmp')
        tmp.write_bytes(gzip.compress(json.dumps(ficha, ensure_ascii=False).encode('utf-8'), 6))
        tmp.replace(ruta)
        return ficha

    def guardando(self, fetch, dia, entera=False):
        """`fetch(url)` que además guarda la ficha de cada /dp/ que lee. Un fallo de disco no pierde la lectura."""
        def leer(url):
            documento = fetch(url)
            bloque, asin = edge_extract(documento), asin_de(url)
            if asin and bloque and bloque.get('titulo') and not bloque.get('captcha'):
                try:
                    self.guardar(asin, {**bloque, 'sinopsis': page_synopsis(documento)}, dia(), entera)
                except OSError as exc:
                    print(f'{asin}: ficha sin guardar: {exc}', flush=True)
            return documento
        return leer


def orden(isbn, fila, hoy):
    """Semana a semana desde hoy (David, 25/12: la semana que empieza hoy es la prioridad absoluta; después la siguiente…)
    y al final lo ya salido, lo más reciente primero. Dentro de cada semana, antes lo que ya enseña cubierta."""
    dias = (date.fromisoformat(fila['fecha']) - hoy).days
    semana = (0, dias // 7) if dias >= 0 else (1, (-dias - 1) // 7)
    return (*semana, not portada_real(fila.get('imagen')), not isbn.startswith(ISBN_ESPANOL), abs(dias), isbn)


def faltan(fondo, en_web, hoy, atras=ATRAS):
    """[(isbn, fila)] del maestro con fecha completa desde hace `atras` días y sin publicar, en su orden de lectura."""
    return cola_de(fondo, en_web, hoy, {}, atras)


def cola_de(fondo, en_web, hoy, autores, atras=ATRAS):
    """[(isbn, fila)] sin publicar, en su orden de lectura: `faltan` y, detrás, el fondo (`del_fondo`): los MUY_LEIDO
    y luego autor por autor."""
    desde, reciente = ((hoy - timedelta(days=d)).isoformat() for d in (atras, RECIENTE))
    cerca, viejos = [], []
    for isbn in fondo:  # una sola vuelta: son más de 800.000 filas guardadas como texto
        if isbn in en_web:
            continue
        fila = fondo[isbn]
        fecha = str(fila.get('fecha') or '')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha):
            if opiniones(fila) < MUY_LEIDO:
                continue
            fecha = ''  # el listado no siempre la da; con tantas opiniones ya salió, y su ficha sí la trae
        if fecha >= desde:
            if not lejana(fecha, hoy):
                cerca.append((isbn, fila))
        elif fecha >= reciente and isbn.startswith(ISBN_ESPANOL) and portada_real(fila.get('imagen')):
            cerca.append((isbn, fila))
        elif autores and (suyo := del_fondo(isbn, fila, autores)):
            viejos.append((suyo, isbn, fila))
    leidos = Counter()  # opiniones de los libros de cada autor
    for autor, _, fila in viejos:
        leidos[autor] += opiniones(fila)

    def turno(autor):
        """Por la semana de su libro más próximo y, dentro de ella, antes los más leídos. Los que no publican, juntos."""
        tramo, dias = autores.get(autor, (3, 0))
        return (dias // 7 if tramo < 2 else 9999, -leidos[autor], autor)
    viejos.sort(key=lambda x: str(x[2].get('fecha') or ''), reverse=True)  # dentro de cada autor, lo último primero
    viejos.sort(key=lambda x: turno(x[0]))
    # Lo primero, los más leídos de todo el fondo (David, 26/12): son los que la gente busca. Detrás, autor por autor.
    viejos.sort(key=lambda x: -opiniones(x[2]) if opiniones(x[2]) >= MUY_LEIDO else 0)
    return sorted(cerca, key=lambda x: orden(*x, hoy)) + [(i, f) for _, i, f in viejos]


def opiniones(fila):
    return int(fila.get('opiniones') or 0)


def del_fondo(isbn, fila, autores):
    """El autor de la web al que completa un libro ya salido, o el suyo si es de los MUY_LEIDO; None si no se lee: en
    español por su ISBN, con cubierta y a la venta (sin precio en el listado suele ser un descatalogado, que en la web no
    se podría comprar)."""
    if not isbn.startswith(ISBN_ESPANOL) or not fila.get('precio_centimos') or not portada_real(fila.get('imagen')):
        return None
    suyos = [k for a in fila.get('autores') or [] if (k := author_key(a.get('nombre') or '')) in autores]
    if suyos:
        return min(suyos, key=lambda k: (autores[k], k))
    firmas = [a.get('nombre') or '' for a in fila.get('autores') or []]
    if opiniones(fila) < MUY_LEIDO or sobra(isbn, fila.get('titulo'), autores=firmas):
        return None
    return next((author_key(n) for n in firmas if may_have_card(n)), None)


def autores_por_cercania(libros, hoy):
    """{clave: cercanía de su libro más próximo a hoy} de los autores con libros publicados. Ordena el fondo: primero
    quien publica esta semana. Sin firmas colectivas ni entidades («Varios autores», «Departamento…»)."""
    out = {}
    for libro in libros:
        if libro.get('estado') != 'publicado':
            continue
        cerca = cercania(libro.get('fecha_publicacion') or libro.get('fecha_publicacion_parcial'), hoy)
        for nombre in libro.get('autores') or []:
            if may_have_card(nombre):
                clave = author_key(nombre)
                out[clave] = min(out.get(clave, cerca), cerca)
    return out


def caduca(hoy):
    """El primer día de lectura que aún cuenta como en espera de la carga."""
    return (hoy - timedelta(days=CADUCA_LISTO)).isoformat()


def orden_listo(fecha, hoy):
    """Orden de subida: `cercania`, con todo el fondo (salido hace más de RECIENTE días) igualado."""
    tramo, dias = cercania(fecha, hoy)
    return (tramo, dias) if tramo < 2 or (tramo == 2 and dias <= RECIENTE) else (3, 0)


def portada_real(imagen):
    """El id de la cubierta, o None si es la imagen gris «no disponible» de Amazon. Los ids de Amazon empiezan por el
    tamaño del original: 01 y 11 son miniaturas de menos de 200 px (la gris es 01GmVhVRioL, 60x49), no cubiertas."""
    return imagen if isinstance(imagen, str) and imagen and imagen[0] not in '01' else None


def sobra(isbn, titulo, editorial='', autores=(), migas=()):
    """Por qué un libro no entra en la web, con las reglas de la carga; None si entra. Sin editorial ni migas sirve para
    descartarlo antes de abrir su ficha."""
    if why := autopublicado({'isbn13': isbn, 'editorial': editorial, 'autores': list(autores)}):
        return 'autopublicado: ' + why
    if why := non_reading_reason(titulo or '', migas):
        return 'no es un libro de lectura: ' + why
    return None


def ficha_de(bloque):
    """page_ficha de un bloque guardado."""
    crudo = json.dumps(bloque, ensure_ascii=False).replace('</', '<\\/')
    return page_ficha(f'<script type="application/json" id="edge-extract">{crudo}</script>')


def veredicto(isbn, bloque):
    """(estado, motivo) de la ficha leída para el libro `isbn`."""
    ficha = ficha_de(bloque)
    if ficha.get('isbn13') and ficha['isbn13'] != isbn:
        return 'descartado', f"la ficha es del ISBN {ficha['isbn13']}"
    autores = [a['nombre'] for a in ficha.get('autores_amazon') or []]
    if why := sobra(isbn, bloque.get('titulo'), ficha.get('editorial') or '', autores, ficha.get('migas') or ()):
        return ('autopublicado' if why.startswith('autopublicado') else 'descartado'), why
    lenguas = [i.strip() for i in (ficha.get('idioma') or '').split(',') if i.strip()]
    if lenguas and not any(codigo_lengua(i) == 'es' for i in lenguas):
        return 'otro_idioma', ficha['idioma']
    sin = [nombre for nombre, hay in (('título', bloque.get('titulo')), ('autor', autores),
                                      ('fecha', ficha.get('fecha_publicacion')), ('ISBN', ficha.get('isbn13'))) if not hay]
    if sin:  # sin ISBN ni fecha es que Amazon no pintó los detalles: tampoco se puede decir que no tenga editorial
        return 'espera', 'sin ' + ', '.join(sin)
    if not ficha.get('editorial'):
        return 'espera', SIN_EDITORIAL
    if not portada_real(bloque.get('portada')):
        return 'sin_portada', None
    return 'leido', None


class Nuevos:
    """Los libros que faltan en la web: TANDA por turno del lector ligero, o uno por turno del navegador."""

    def __init__(self, lector, carpeta, fondo, arbol=dict, autores=None, ligero=None):
        """`lector.fetch(url, entera=True)`; `fondo()` -> {isbn: fila} del documento maestro;
        `arbol()` -> departamentos de Amazon (nodo -> nombre y padre); `autores`: amazon_autores.Lector, que lee la página
        de los autores de estos libros (foto, biografía y todos sus libros) antes que las demás.
        `ligero`: amazon_edge.LectorLigero. 26/12, 31 fichas de las dos formas: el mismo estado en todas y los mismos
        datos salvo los carruseles de relacionados; tardó 9 s, y de una en una eran unas 80 por hora."""
        self.lector, self.fondo, self.arbol, self.autores, self.ligero = lector, fondo, arbol, autores, ligero
        self.almacen = Almacen(Path(carpeta) / 'completas')
        self.registro_ruta = Path(carpeta) / 'nuevos.json'
        try:
            self.registro = json.loads(self.registro_ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.registro = {}
        self.cola, self.en_web, self.subido = [], set(), 0
        self.campos_ruta = Path(carpeta) / 'campos-nuevos.json'
        try:
            self.campos = json.loads(self.campos_ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.campos = {}
        self._reglas_nuevas()
        self._sus_autores((isbn, r) for isbn, r in self.registro.items() if r['estado'] in ENTRAN)

    def _sus_autores(self, libros):
        """Los autores de los libros que entran, a la cola de páginas de autor, los primeros."""
        if self.autores is None:
            return
        fichas = [{'asin': r['asin'], 'ficha': ficha_de(g['bloque'])} for _, r in libros if (g := self.almacen.leer(r['asin']))]
        if fichas:
            try:
                self.autores.primero_los_de(fichas, date.today().isoformat())
            except OSError as exc:
                print(f'Autores de los libros nuevos sin guardar: {exc}', flush=True)

    def _datos_desconocidos(self, asin, bloque, hoy):
        """Lo que la ficha trae y nadie usa todavía: a una lista que se revisa a mano. No para nada (David, 25/12)."""
        nuevos = ficha_de(bloque).get('campos_nuevos') or []
        for campo in nuevos:
            fila = self.campos.setdefault(str(campo)[:120], {'veces': 0, 'primera': hoy, 'ejemplo': f'https://www.amazon.es/dp/{asin}'})
            fila.update(veces=fila['veces'] + 1, ultima=hoy)
        if nuevos:
            self.campos_ruta.parent.mkdir(parents=True, exist_ok=True)
            self.campos_ruta.write_text(json.dumps(self.campos, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')

    def _reglas_nuevas(self):
        for isbn, r in self.registro.items():
            if r.get('v') != REGLAS_V and r.get('asin') and (guardada := self.almacen.leer(r['asin'])):
                r.pop('motivo', None)
                r['estado'], why = veredicto(isbn, guardada['bloque'])
                r.update(v=REGLAS_V, **({'motivo': why} if why else {}))

    def toca(self, isbn, hoy, fila=None):
        r = self.registro.get(isbn)
        if not r:
            return True
        dias = (hoy - date.fromisoformat(r['fecha'])).days
        if r['estado'] == 'sin_portada' and not portada_real((fila or {}).get('imagen')):
            return False
        if r['estado'] in ('leido', 'espera') and (r.get('sale') or '9') < (hoy - timedelta(days=FONDO_DIAS)).isoformat():
            return dias >= RELEER_FONDO
        if r['estado'] == 'leido':  # la carga no lo quiso
            return dias >= CADUCA_LISTO
        return r['estado'] in ('espera', 'error', 'sin_portada') and dias >= (
            RELEER_SIN_EDITORIAL if r.get('motivo') == SIN_EDITORIAL else RELEER_ESPERA)

    def esperando(self, desde=''):
        """Los leídos (el día `desde` o después) que aún no están en la web."""
        return [isbn for isbn, r in self.registro.items() if r['estado'] == 'leido' and isbn not in self.en_web and r['fecha'] >= desde]

    def poner_cola(self, en_web, hoy, libros=()):
        """`libros`: los del catálogo. De ellos salen los autores cuyo fondo se lee, si no sobran ya leídos."""
        hoy, self.en_web = date.fromisoformat(hoy), set(en_web)
        autores = autores_por_cercania(libros, hoy) if len(self.esperando(caduca(hoy))) < LISTOS_MAX else {}
        self.cola = [(isbn, fila) for isbn, fila in cola_de(self.fondo(), en_web, hoy, autores)
                     if self.toca(isbn, hoy, fila) and not sobra(isbn, fila.get('titulo'))]
        return len(self.cola)

    def listos(self, hoy):
        """Lo que se lleva la carga: cada libro leído que aún no está en la web, con la forma de la API de Amazon."""
        from amazon_ficha_item import listo
        fondo, arbol, libros, dia = self.fondo(), self.arbol(), {}, date.fromisoformat(hoy)
        # Si no caben todos, los de fecha más cercana; el fondo conserva el orden en que se leyó, autor por autor.
        vivos = set(self.esperando(caduca(dia)))
        for isbn in sorted(self.esperando(), key=lambda i: (i not in vivos, orden_listo(self.registro[i].get('sale'), dia)))[:LISTOS_MAX]:
            r = self.registro[isbn]
            if not (guardada := self.almacen.leer(r['asin'])):
                continue
            try:
                libros[isbn] = {'leida': guardada['leida'], **listo(isbn, r['asin'], guardada['bloque'], fondo.get(isbn), arbol)}
            except (AttributeError, KeyError, TypeError, ValueError) as exc:  # una ficha rara no deja fuera a las demás
                print(f'{isbn}: ficha sin preparar: {type(exc).__name__}: {exc}'[:200], flush=True)
        return {'generado': hoy, 'libros': libros, 'campos_nuevos': self.campos}

    def publicar(self, hoy, forzar=False):
        """Sube las fichas listas a la rama catalogo-estado, de donde las coge la carga. Una vez por hora."""
        if not forzar and time.monotonic() - self.subido < PUBLICAR_CADA and self.subido:
            return False
        import catalogo_estado
        from amazon_ficha_item import FICHERO
        datos = self.listos(hoy)
        self.subido = time.monotonic()
        catalogo_estado.escribir(FICHERO, (json.dumps(datos, ensure_ascii=False, sort_keys=True, indent=0) + '\n').encode('utf-8'),
                                 f"Fichas de Amazon listas {hoy}: {len(datos['libros'])} libros")
        print(f"Fichas listas para la carga: {len(datos['libros'])}", flush=True)
        return True

    def pendiente(self, hoy=None):
        return bool(self.cola)

    def turno(self, hoy):
        """Lee el primero de la cola (con `ligero`, una tanda). 'captcha' (se quedan los primeros) o el último estado."""
        if self.ligero is not None:
            return self._tanda(hoy)
        isbn, fila = self.cola[0]
        asin = fila.get('asin') or isbn10(isbn)
        if not asin:
            self.cola.pop(0)
            return self._apuntar(isbn, fila, None, 'error', 'sin ASIN en el maestro', hoy)
        try:
            documento = self.lector.fetch(f'https://www.amazon.es/dp/{asin}', entera=True)
        except HTTPError as exc:
            self.cola.pop(0)
            return self._apuntar(isbn, fila, asin, 'error', f'http {exc.code}', hoy)
        except (OSError, ValueError) as exc:  # Edge cerrado o red: el siguiente turno abre otra pestaña
            self.cola.append(self.cola.pop(0))
            print(f'Nuevo {isbn}: sin leer ({exc})'[:200], flush=True)
            return 'error'
        if page_is_captcha(documento):
            return 'captcha'
        self.cola.pop(0)
        return self._leida(isbn, fila, asin, documento, hoy, entera=True)

    def _tanda(self, hoy):
        """TANDA fichas de una vez. Un freno de Amazon (control, 429 o 503) deja sus libros los primeros de la cola."""
        from amazon_plano import con_bloque
        van, self.cola = self.cola[:TANDA], self.cola[TANDA:]
        urls = {isbn: f'https://www.amazon.es/dp/{asin}' for isbn, fila in van if (asin := fila.get('asin') or isbn10(isbn))}
        try:
            llegadas = self.ligero.varias(list(urls.values())) if urls else {}
        except (OSError, ValueError) as exc:
            self.cola += van
            print(f'Nuevos: tanda sin leer ({exc})'[:200], flush=True)
            return 'error'
        estado, frenados = 'error', []
        for isbn, fila in van:
            url = urls.get(isbn)
            llega = llegadas.get(url)
            if url is None:
                estado = self._apuntar(isbn, fila, None, 'error', 'sin ASIN en el maestro', hoy)
            elif isinstance(llega, HTTPError) and llega.code not in (429, 503):
                estado = self._apuntar(isbn, fila, asin_de(url), 'error', f'http {llega.code}', hoy)
            elif isinstance(llega, HTTPError) or (isinstance(llega, str) and page_is_captcha(llega)):
                frenados.append((isbn, fila))
            elif not isinstance(llega, str):  # red o pestaña: otra vez, al final de la cola
                self.cola.append((isbn, fila))
            else:
                estado = self._leida(isbn, fila, asin_de(url), con_bloque(llega, url), hoy)
        self.cola = frenados + self.cola
        return 'captcha' if frenados else estado

    def _leida(self, isbn, fila, asin, documento, hoy, entera=False):
        bloque = edge_extract(documento)
        if not bloque.get('titulo'):
            return self._apuntar(isbn, fila, asin, 'error', 'página sin ficha', hoy)
        bloque = {**bloque, 'sinopsis': page_synopsis(documento)}  # con sus párrafos; `descripcion` va seguida
        self.almacen.guardar(asin, bloque, hoy, entera=entera)
        self._datos_desconocidos(asin, bloque, hoy)
        estado, motivo = veredicto(isbn, bloque)
        if estado in ENTRAN:
            self._sus_autores([(isbn, {'asin': asin})])
        return self._apuntar(isbn, fila, asin, estado, motivo, hoy)

    def _apuntar(self, isbn, fila, asin, estado, motivo, hoy):
        self.registro[isbn] = {'estado': estado, 'fecha': hoy, 'asin': asin, 'sale': fila.get('fecha'), 'v': REGLAS_V,
                               **({'motivo': motivo} if motivo else {})}
        self.registro_ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.registro_ruta.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.registro, ensure_ascii=False, indent=0), encoding='utf-8')
        tmp.replace(self.registro_ruta)
        print(f"Nuevo {isbn} ({fila.get('fecha')}): {estado}{' · ' + motivo if motivo else ''}, quedan {len(self.cola)}", flush=True)
        return estado
