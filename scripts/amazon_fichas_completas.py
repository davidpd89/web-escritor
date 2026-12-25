"""Fase 2 de docs/PROCESO-CARGA-LIBROS.md: la ficha entera de cada libro, guardada una vez, y la cola de los que faltan.

Almacén: `completas/<ASIN>.json.gz` junto al registro de la auditoría, en el PC y fuera de git (lleva opiniones y textos
ajenos: son material de trabajo y no se publican). Cada fichero guarda el bloque del extractor tal cual, así que un dato
que hoy no se usa se puede aprovechar mañana sin volver a pedir la página.

Cola: los libros del documento maestro (fondo.jsonl) que salen de hoy en adelante, o salieron en los últimos ATRAS días,
y no están en la web. `nuevos.json` apunta cómo quedó cada uno:
  leido       ficha completa guardada: lista para publicar
  espera      a la ficha le falta un dato sin el que no se publica; se relee cada día
  descartado  no entra en la web: otro idioma, autopublicado, no es de lectura, o la ficha es de otro libro
  error       no se pudo leer; se reintenta al día siguiente
«publicado» no se apunta: lo dice el catálogo, que es quien lo sabe.
"""
import gzip
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reading_amazon_market import edge_extract, isbn10, page_ficha, page_is_captcha  # noqa: E402
from reading_autopublicado import motivo as autopublicado  # noqa: E402
from reading_sinopsis_idioma import codigo_lengua  # noqa: E402
from reading_taxonomy import non_reading_reason  # noqa: E402

ISBN_ESPANOL = ('97884', '97913')  # editoriales de España; el resto son ediciones extranjeras y autopublicados
ATRAS = 7               # días hacia atrás que aún se dan de alta
RELEER_ESPERA = 1       # días entre lecturas de una ficha incompleta o con error
REGLAS_V = 1            # subirla al cambiar `veredicto`: lo ya leído se vuelve a juzgar sin abrir la página
RELEER_SIN_PORTADA = 3  # la cubierta de una preventa llega días después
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
    'idiomas_obra': 'la obra en otros idiomas, con su ASIN: pintarlo es diseño, con David',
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
                    self.guardar(asin, bloque, dia(), entera)
                except OSError as exc:
                    print(f'{asin}: ficha sin guardar: {exc}', flush=True)
            return documento
        return leer


def orden(fecha, hoy):
    """Hoy y lo próximo por cercanía; después lo recién salido, lo más reciente primero."""
    dias = (date.fromisoformat(fecha) - hoy).days
    return (0, dias) if dias >= 0 else (1, -dias)


def faltan(fondo, en_web, hoy, atras=ATRAS):
    """[(isbn, fila)] del maestro con fecha completa desde hace `atras` días y sin publicar, en su orden de lectura:
    primero las editoriales de España y después el resto. Entran todos; solo cambia quién va antes."""
    desde = (hoy - timedelta(days=atras)).isoformat()
    out = []
    for isbn in fondo:
        if isbn in en_web:
            continue
        fila = fondo[isbn]
        fecha = str(fila.get('fecha') or '')
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha) and fecha >= desde:
            out.append((isbn, fila))
    return sorted(out, key=lambda x: (not x[0].startswith(ISBN_ESPANOL), orden(x[1]['fecha'], hoy), x[0]))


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
    lengua = codigo_lengua(ficha.get('idioma'))
    if lengua and lengua != 'es':
        return 'descartado', f"idioma: {ficha['idioma']}"
    autores = [a['nombre'] for a in ficha.get('autores_amazon') or []]
    if why := sobra(isbn, bloque.get('titulo'), ficha.get('editorial') or '', autores, ficha.get('migas') or ()):
        return 'descartado', why
    sin = [nombre for nombre, hay in (('título', bloque.get('titulo')), ('autor', autores), ('editorial', ficha.get('editorial')),
                                      ('fecha', ficha.get('fecha_publicacion')), ('ISBN', ficha.get('isbn13')),
                                      ('portada', bloque.get('portada'))) if not hay]
    return ('espera', 'sin ' + ', '.join(sin)) if sin else ('leido', None)


class Nuevos:
    """Los libros que faltan en la web, uno por turno del lector con navegador."""

    def __init__(self, lector, carpeta, fondo):
        """`lector.fetch(url, entera=True)`; `fondo()` -> {isbn: fila} del documento maestro."""
        self.lector, self.fondo = lector, fondo
        self.almacen = Almacen(Path(carpeta) / 'completas')
        self.registro_ruta = Path(carpeta) / 'nuevos.json'
        try:
            self.registro = json.loads(self.registro_ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.registro = {}
        self.cola = []
        self._reglas_nuevas()

    def _reglas_nuevas(self):
        for isbn, r in self.registro.items():
            if r.get('v') != REGLAS_V and r.get('asin') and (guardada := self.almacen.leer(r['asin'])):
                r.pop('motivo', None)
                r['estado'], why = veredicto(isbn, guardada['bloque'])
                r.update(v=REGLAS_V, **({'motivo': why} if why else {}))

    def toca(self, isbn, hoy):
        r = self.registro.get(isbn)
        if not r:
            return True
        dias = (hoy - date.fromisoformat(r['fecha'])).days
        if r['estado'] not in ('espera', 'error'):
            return False
        return dias >= (RELEER_SIN_PORTADA if r.get('motivo') == 'sin portada' else RELEER_ESPERA)

    def poner_cola(self, en_web, hoy):
        hoy = date.fromisoformat(hoy)
        self.cola = [(isbn, fila) for isbn, fila in faltan(self.fondo(), en_web, hoy)
                     if self.toca(isbn, hoy) and not sobra(isbn, fila.get('titulo'))]
        return len(self.cola)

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
        self.almacen.guardar(asin, bloque, hoy, entera=True)
        estado, motivo = veredicto(isbn, bloque)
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
