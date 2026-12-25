"""Fase 2 de docs/PROCESO-CARGA-LIBROS.md: la ficha entera de cada libro, guardada una vez, y la cola de los que faltan.

Almacén: `completas/<ASIN>.json.gz` junto al registro de la auditoría, en el PC y fuera de git (lleva opiniones y textos
ajenos: son material de trabajo y no se publican). Cada fichero guarda el bloque del extractor tal cual, así que un dato
que hoy no se usa se puede aprovechar mañana sin volver a pedir la página.

Cola: los libros del documento maestro (fondo.jsonl) que salen de hoy en adelante, o salieron en los últimos ATRAS días,
y no están en la web. `nuevos.json` apunta cómo quedó cada uno:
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
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reading_amazon_market import edge_extract, isbn10, page_ficha, page_is_captcha, page_synopsis  # noqa: E402
from reading_autopublicado import motivo as autopublicado  # noqa: E402
from reading_sinopsis_idioma import codigo_lengua  # noqa: E402
from reading_taxonomy import non_reading_reason  # noqa: E402

ISBN_ESPANOL = ('97884', '97913')  # solo ordena la lectura: si un libro entra lo dicen su idioma y su editorial
PUBLICAR_CADA = 3600     # segundos entre subidas de las fichas listas
ATRAS = 7               # días hacia atrás que aún se dan de alta
RELEER_ESPERA = 1       # días entre lecturas de una ficha incompleta o con error
RELEER_SIN_EDITORIAL = 7  # una preventa la recibe más tarde; si nunca llega, suele ser autopublicado
SIN_EDITORIAL = 'sin editorial'
ENTRAN = ('leido', 'sin_portada')  # ya o en cuanto tengan cubierta
REGLAS_V = 4            # subirla al cambiar `veredicto`: lo ya leído se vuelve a juzgar sin abrir la página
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
    desde = (hoy - timedelta(days=atras)).isoformat()
    out = []
    for isbn in fondo:
        if isbn in en_web:
            continue
        fila = fondo[isbn]
        fecha = str(fila.get('fecha') or '')
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha) and fecha >= desde:
            out.append((isbn, fila))
    return sorted(out, key=lambda x: orden(*x, hoy))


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
    """Los libros que faltan en la web, uno por turno del lector con navegador."""

    def __init__(self, lector, carpeta, fondo, arbol=dict, autores=None):
        """`lector.fetch(url, entera=True)`; `fondo()` -> {isbn: fila} del documento maestro;
        `arbol()` -> departamentos de Amazon (nodo -> nombre y padre); `autores`: amazon_autores.Lector, que lee la página
        de los autores de estos libros (foto, biografía y todos sus libros) antes que las demás."""
        self.lector, self.fondo, self.arbol, self.autores = lector, fondo, arbol, autores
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
        return r['estado'] in ('espera', 'error', 'sin_portada') and dias >= (
            RELEER_SIN_EDITORIAL if r.get('motivo') == SIN_EDITORIAL else RELEER_ESPERA)

    def poner_cola(self, en_web, hoy):
        hoy, self.en_web = date.fromisoformat(hoy), set(en_web)
        self.cola = [(isbn, fila) for isbn, fila in faltan(self.fondo(), en_web, hoy)
                     if self.toca(isbn, hoy, fila) and not sobra(isbn, fila.get('titulo'))]
        return len(self.cola)

    def listos(self, hoy):
        """Lo que se lleva la carga: cada libro leído que aún no está en la web, con la forma de la API de Amazon."""
        from amazon_ficha_item import listo
        fondo, arbol, libros = self.fondo(), self.arbol(), {}
        for isbn, r in self.registro.items():
            if r['estado'] != 'leido' or isbn in self.en_web or not (guardada := self.almacen.leer(r['asin'])):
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
        """Lee el primero de la cola. 'captcha' (el libro se queda el primero) o el estado en que queda."""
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
        bloque = edge_extract(documento)
        if not bloque.get('titulo'):
            return self._apuntar(isbn, fila, asin, 'error', 'página sin ficha', hoy)
        bloque = {**bloque, 'sinopsis': page_synopsis(documento)}  # con sus párrafos; `descripcion` va seguida
        self.almacen.guardar(asin, bloque, hoy, entera=True)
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
