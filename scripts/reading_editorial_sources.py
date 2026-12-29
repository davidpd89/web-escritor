"""Bounded, cached access to reviewed public publisher catalogues; no Amazon/LLM.

The first live connector uses the edition metadata exposed by Penguin Libros
in its own product element. It never substitutes creation dates for publication
dates and never imports prices, commercial descriptions or customer reviews.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

from decimal import Decimal, InvalidOperation

from reading_intake_core import clean_title, edition_date, isbn13, normalize_text, strip_shouting, decode_text_entities, tidy_prose
from reading_taxonomy import keyword_list
from reading_sinopsis_idioma import TRANSLATION_INLINE
import recursos_oficiales

AGENT = 'DavidPortoReadingCatalogue/1.0 (+https://davidportodiaz.com)'
PRODUCT_PATH = re.compile(r'^/es/[^/?]+/\d+-libro-[^/?]+-(97[89]\d{10})/?$')


class SourceError(ValueError):
    pass


class PlainParagraphs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs, self.parts, self.ignored = [], [], 0

    def flush(self):
        # Las etiquetas en línea (<em>, <b>) no separan palabras: «<em>Título</em>, de» queda «Título, de».
        text = ' '.join(''.join(self.parts).split())
        if text:
            self.paragraphs.append(text)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.ignored += 1
        if tag in ('p', 'div', 'br', 'li'):
            self.flush()

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.ignored = max(0, self.ignored - 1)
        if tag in ('p', 'div', 'li'):
            self.flush()

    def handle_data(self, text):
        if not self.ignored:
            # La sinopsis de la ficha de Amazon llega en texto plano: la línea en blanco separa párrafos como un <p>.
            for i, piece in enumerate(re.split(r'\n[ \t\r]*\n', text)):
                if i:
                    self.flush()
                self.parts.append(decode_text_entities(piece))


SYNOPSIS_STOP = ('resenas', 'la critica', 'criticas', 'sobre el autor', 'sobre la autora')
# Cabecera de la traducción que Amazon pone tras la sinopsis española («ENGLISH DESCRIPTION», «La Madre», 21/12): lo
# que sigue es el mismo texto en inglés y la sinopsis termina ahí aunque la cabecera tenga menos de tres palabras.
TRANSLATION_STOP = re.compile(r'(english (description|version|synopsis|summary)|in english|(descripcion|sinopsis|version) en ingles)\W*')
SYNOPSIS_MAX = 4000
PARAGRAPH_BREAK = '\n\n'


def _synopsis_paragraphs(value):
    parser = PlainParagraphs()
    parser.feed(str(value or ''))
    parser.flush()
    paragraphs = parser.paragraphs
    # Tras la cabecera de la traducción va el mismo texto en inglés: ni la sinopsis ni el extracto lo usan.
    cut = next((i for i, p in enumerate(paragraphs) if i and TRANSLATION_STOP.fullmatch(normalize_text(p))), None)
    paragraphs = paragraphs[:cut]
    # La misma cabecera en línea, tras el punto final del texto español («…aporta. ENGLISH DESCRIPTION Why do…»,
    # 10 libros 22/12): el párrafo termina en ella y no sigue nada.
    for i, p in enumerate(paragraphs):
        inline = TRANSLATION_INLINE.search(p)
        if inline:
            head = p[:inline.start()].rstrip()
            return paragraphs[:i] + ([head] if head else [])
    return paragraphs


CIERRE_CITA = {'«': '»', '“': '”', '"': '"'}


def _tras_cita(text):
    """El párrafo sin la cita del principio si lo que sigue es una frase de 10 palabras o más; si no, entero."""
    fin = text.find(CIERRE_CITA.get(text[:1], ''), 1) if text[:1] in CIERRE_CITA else -1
    resto = text[fin + 1:].lstrip(' .,;:—–-') if fin > 0 else ''
    return resto if resto[:1].isupper() and len(resto.split()) >= 10 else text


EXCERPT_ENOUGH = 15  # palabras; el extracto enseña 24


def editorial_excerpt(value, limit=24):
    """A short attributed excerpt for cards and meta descriptions."""
    paragraphs = [p for p in _synopsis_paragraphs(value) if len(p.split()) >= 10
                  and not normalize_text(p).startswith(SYNOPSIS_STOP)]
    candidates = [p for p in paragraphs if not p.startswith(('«', '“', '"'))]
    if not candidates:
        # Todos empiezan con comillas: es la sinopsis misma («Una vez leí que…». A Jordi…), no una cita de prensa
        # junto a ella (t20: 41 fichas de Amazon se quedaban sin sinopsis). Va lo que sigue a la cita si arranca
        # frase; si no («Memorias de un somier» de Joaquín Belda…), el párrafo entero.
        candidates = [_tras_cita(p) for p in paragraphs]
    if not candidates:
        return ''
    def score(text):
        folded = normalize_text(text)
        letters = [ch for ch in text if ch.isalpha()]
        uppercase = sum(ch.isupper() for ch in letters) / max(1, len(letters))
        # Con EXCERPT_ENOUGH palabras ya vale, y a igual nota gana el primero: puntuar por longitud hasta 80 sacaba un
        # párrafo del medio en un tercio de las fichas («Pero Los hijos malditos…», «Una de ellas…»; 25/12/2026).
        value = min(len(text.split()), EXCERPT_ENOUGH) / EXCERPT_ENOUGH * 4
        if uppercase > .6:
            value -= 10
        if any(word in folded for word in ('bestseller', 'premio', 'exito internacional', 'vuelve el autor', 'llega a las librerias', 'nuevo libro', 'fenomeno editorial')):
            value -= 4
        if text.count('?') or text.count('¿'):
            value -= 3
        return value
    text = max(enumerate(candidates), key=lambda pair: (score(pair[1]), -pair[0]))[1]
    words = text.split()
    return tidy_prose(' '.join(words[:limit])).rstrip(' ,;:') + ('…' if len(words) > limit else '')


def editorial_synopsis(value):
    """La sinopsis completa de la ficha: párrafos en orden hasta las reseñas o la nota de autor.

    Se descartan titulares en mayúsculas, citas de prensa y párrafos de una sola palabra; el
    resultado se corta por la última frase completa si supera SYNOPSIS_MAX caracteres.
    """
    kept = []
    for text in _synopsis_paragraphs(value):
        folded = normalize_text(text)
        if folded.startswith(SYNOPSIS_STOP) and kept:
            break
        letters = [ch for ch in text if ch.isalpha()]
        if (len(text.split()) < 3 or text.startswith(('«', '“', '"')) and kept
                or sum(ch.isupper() for ch in letters) / max(1, len(letters)) > .6):
            continue
        if folded.startswith(SYNOPSIS_STOP):
            continue
        kept.append(strip_shouting(text))
    # El espacio tipográfico ante un signo («título <i>X</i> .» de Amazon, «vida .» de Penguin) se quita aquí,
    # en el único punto por el que pasa toda sinopsis extraída, no en cada escritor que la publica.
    full = tidy_prose(PARAGRAPH_BREAK.join(dict.fromkeys(kept)))
    # Una página con bytes UTF-8 rotos (Penguin corta «está» en un byte) no deja una sinopsis con U+FFFD.
    if len(full.split()) < 10 or '\ufffd' in full:
        return ''
    if len(full) > SYNOPSIS_MAX:
        cut = full[:SYNOPSIS_MAX]
        end = max(cut.rfind('. '), cut.rfind('.' + PARAGRAPH_BREAK[0]), cut.rfind('? '), cut.rfind('! '))
        full = cut[:end + 1] if end > SYNOPSIS_MAX // 2 else cut.rsplit(' ', 1)[0] + '…'
    return full


def allowed_url(raw, hosts):
    p = urlsplit(raw)
    if p.scheme != 'https' or p.hostname not in hosts or p.username or p.password or p.port not in (None, 443) or p.fragment:
        raise SourceError('URL fuera de las fuentes editoriales autorizadas')
    return raw


class _Redirects(HTTPRedirectHandler):
    def __init__(self, hosts, before_request):
        self.hosts = hosts
        self.before_request = before_request

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed_url(newurl, self.hosts)
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            self.before_request()
        return redirected


STALE_MAX_SEGUNDOS = 30 * 86400  # una copia más vieja que esto ya no sustituye a una fuente caída


def _es_caida(exc):
    """Fallo de la fuente o de la red (no una decisión nuestra: robots, host no permitido, presupuesto, tamaño)."""
    if isinstance(exc, HTTPError):
        return exc.code == 429 or exc.code >= 500
    if isinstance(exc, SourceError):
        return str(exc) == 'Respuesta editorial incompleta'
    return True  # URLError, timeout, conexión cortada


class CachedHTTP:
    """Every physical request counts; one attempt, then next-run backoff.

    Fuente caída (5xx, 429, red, corte): con una copia conocida de menos de 30 días se sirve esa copia caducada
    (`self.stale` la cuenta) en vez de fallar; sin copia, el error sigue siendo el de siempre.

    Fixed reviewed hosts also constrain redirects. Cache holds public responses
    in local/Actions cache only, never in the published dataset or artifacts.
    """
    def __init__(self, cache: Path, hosts, *, budget=80, delay=1.5, now=None):
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)
        self.hosts = tuple(hosts)
        self.budget = budget
        self.delay = delay
        self.now = now or time.time
        self.requests = self.hits = self.stale = 0
        self.last_request = 0.0
        self.robots = {}
        self.opener = build_opener(_Redirects(self.hosts, self._before_request))

    def _before_request(self):
        if self.requests >= self.budget:
            raise SourceError('Presupuesto diario de solicitudes agotado')
        pause = self.delay - (time.monotonic() - self.last_request)
        if pause > 0:
            time.sleep(pause)
        self.requests += 1
        self.last_request = time.monotonic()

    def _descargar(self, req, limit):
        with self.opener.open(req, timeout=25) as response:
            allowed_url(response.url, self.hosts)
            content = response.read(limit + 1)
            if len(content) > limit:
                raise SourceError('Respuesta editorial demasiado grande')
            expected = response.headers.get('Content-Length', '')
            # A connection cut mid-body must not be cached as the page for 30 days.
            if expected.isdigit() and len(content) < int(expected):
                raise SourceError('Respuesta editorial incompleta')
        return content

    def get(self, url, *, ttl=86400, limit=5_000_000, robots=True):
        allowed_url(url, self.hosts)
        if robots:
            origin = 'https://' + urlsplit(url).netloc
            if origin not in self.robots:
                try:
                    content = self.get(origin + '/robots.txt', ttl=86400, limit=150_000, robots=False)
                    parser = RobotFileParser()
                    parser.parse(content.decode('utf-8').splitlines())
                except HTTPError as exc:
                    if exc.code != 404:
                        raise SourceError('No se ha podido verificar robots.txt') from exc
                    parser = RobotFileParser()
                    parser.parse([])
                self.robots[origin] = parser
            if not self.robots[origin].can_fetch(AGENT.split('/')[0], url):
                raise SourceError('La fuente no permite esta ruta en robots.txt')
        key = hashlib.sha256(url.encode()).hexdigest()
        body, stamp = self.cache / (key + '.body'), self.cache / (key + '.json')
        age = None
        if body.is_file() and stamp.is_file():
            # Una entrada dañada (runner muerto a mitad, caché restaurada rota) es un fallo de caché, no de la
            # fuente: se vuelve a pedir (R3-06 de GPT, 25/11). Antes fallaba en cada carga aunque la web respondiera.
            try:
                age = self.now() - float(json.loads(stamp.read_text(encoding='utf-8'))['retrieved_at'])
                if 0 <= age < ttl and body.stat().st_size <= limit:
                    content = body.read_bytes()
                    self.hits += 1
                    return content
            except (ValueError, KeyError, TypeError, OSError):
                age = None
        self._before_request()
        req = Request(url, headers={'User-Agent': AGENT, 'Accept': 'text/html, image/*;q=0.9, */*;q=0.5'})
        try:
            content = self._descargar(req, limit)
        except (HTTPError, URLError, TimeoutError, ConnectionError, SourceError) as exc:
            # Fuente caída (5xx, 429, red, corte a mitad) con una copia caducada pero conocida: se sirve esa copia
            # (hasta STALE_MAX_SEGUNDOS) en vez de perder el libro esta noche. Sin petición extra: el reintento real
            # sigue siendo el de la carga siguiente, cuando la copia caducada vuelva a intentar la fuente.
            if _es_caida(exc) and age is not None and 0 <= age < STALE_MAX_SEGUNDOS and body.stat().st_size <= limit:
                self.stale += 1
                return body.read_bytes()
            raise
        tmp = body.with_suffix('.tmp')
        tmp.write_bytes(content)
        tmp.replace(body)
        tmp = stamp.with_suffix('.json.tmp')
        tmp.write_text(json.dumps({'url': url, 'retrieved_at': self.now()}), encoding='utf-8')
        tmp.replace(stamp)
        return content


class ProductHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.products = []
        self.links = []
        self.canonical = None
        self._anchor = None
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == 'meta' and d.get('content'):
            self.meta[d.get('name') or d.get('property')] = d['content']
        if tag == 'link' and d.get('rel') == 'canonical':
            self.canonical = d.get('href')
        if d.get('data-product'):
            try:
                item = json.loads(d['data-product'])
                if isinstance(item, dict):
                    self.products.append(item)
            except ValueError:
                pass
        if tag == 'a' and d.get('href'):
            self._anchor = {'url': d['href'], 'text': ''}
            self.links.append(self._anchor)

    def handle_data(self, text):
        if self._anchor is not None:
            self._anchor['text'] += text

    def handle_endtag(self, tag):
        if tag == 'a':
            self._anchor = None


def product_links(document, source):
    parser = ProductHTML()
    parser.feed(document)
    links = []
    for a in parser.links:
        url = urljoin(source, html.unescape(a['url']))
        p = urlsplit(url)
        if p.hostname == urlsplit(source).hostname and not p.query and PRODUCT_PATH.fullmatch(p.path) and isbn13(PRODUCT_PATH.fullmatch(p.path).group(1)):
            if url not in links:
                links.append(url)
    return links


BIO_LIMIT = 650


def publisher_author_bio(document, source, name):
    parser = ProductHTML()
    parser.feed(document)
    if parser.canonical and parser.canonical.rstrip('/') != source.rstrip('/'):
        raise SourceError('La biografía no conserva su URL canónica')
    title = normalize_text(parser.meta.get('og:title', ''))
    expected = normalize_text(name)
    if not title.startswith(expected):
        raise SourceError('La ficha de autor no coincide con el nombre de la edición')
    raw = decode_text_entities(parser.meta.get('description') or parser.meta.get('og:description') or '')
    if '\ufffd' in raw or len(raw.split()) < 12:
        raise SourceError('Biografía editorial ausente o dañada')
    text = ' '.join(raw.split())
    if len(text) <= BIO_LIMIT:
        return text
    # Frases completas hasta el límite; solo se recorta a palabras si la primera ya no cabe.
    kept = ''
    for sentence in re.split(r'(?<=[.!?…])\s+', text):
        if len(kept) + len(sentence) + 1 > BIO_LIMIT:
            break
        kept = (kept + ' ' + sentence).strip()
    return kept if len(kept) >= 60 else text[:BIO_LIMIT - 1].rsplit(' ', 1)[0].rstrip(' ,;:') + '…'


def _pvp_centimos(product):
    """PVP fijado por la editorial (precio sin el descuento de tienda), en céntimos.

    Los libros tienen precio fijo en España: `price_without_reduction` es ese PVP y no el
    precio de ningún minorista. Sin importe claro y plausible no se publica nada.
    """
    for key, with_discount in (('price_without_reduction', True), ('price_amount', False)):
        raw = product.get(key)
        if raw in (None, '') or (with_discount and str(product.get('has_discount')) != 'True'):
            continue
        try:
            cents = int((Decimal(str(raw)) * 100).quantize(Decimal('1')))
        except (InvalidOperation, ValueError):
            continue
        if 100 <= cents <= 20000:
            return cents
    return None


def penguin_edition(document, source):
    """Strict selected edition, not recommendations included lower on the page."""
    parser = ProductHTML()
    parser.feed(document)
    path = PRODUCT_PATH.fullmatch(urlsplit(source).path)
    expected = isbn13(path.group(1)) if path else None
    if not expected or (parser.canonical and parser.canonical.rstrip('/') != source.rstrip('/')):
        raise SourceError('La ficha no conserva la edición canónica esperada')
    items = [p for p in parser.products if str(p.get('reference')) == expected and p.get('features')]
    if len(items) != 1:
        raise SourceError('Metadatos de edición ausentes o ambiguos')
    p = items[0]
    features = {normalize_text(f.get('name', '')): str(f.get('value', '')).strip() for f in p['features'] if isinstance(f, dict)}
    title = clean_title(html.unescape(str(p.get('name', ''))))
    authors = list(dict.fromkeys(html.unescape(a).strip()
        for feature in p['features'] if isinstance(feature, dict) and normalize_text(feature.get('name', '')) == 'autor'
        for a in re.split(r'\s*[;|]\s*', str(feature.get('value', ''))) if a.strip()))
    publisher = features.get('editorial', '')
    language = features.get('idioma', '').casefold()
    if not title or not authors or not publisher or language not in ('es', 'espanol', 'castellano') or features.get('region') != 'ES':
        raise SourceError('Faltan autoría, sello o edición española comprobable')
    if features.get('cod tipo material') not in ('ZLIB', 'ZEDIG', 'ZAUDIO'):
        raise SourceError('Tipo de producto no bibliográfico o no admitido')
    published, precision = edition_date(features.get('fecha de publicacion', ''))
    if not published:
        raise SourceError('Fecha editorial ausente o inválida')
    binding = features.get('tipo de encuadernacion', '')
    physical = normalize_text(binding)
    format_id = 'tapa-dura' if physical.startswith('tapa dura') else 'bolsillo' if 'bolsillo' in physical else 'tapa-blanda' if any(x in physical for x in ('rustica', 'tapa blanda')) else 'ebook' if features.get('cod tipo material') == 'ZEDIG' else 'audiolibro' if features.get('cod tipo material') == 'ZAUDIO' else None
    if not format_id:
        raise SourceError('Encuadernación desconocida')
    cover = (p.get('cover') or {}).get('large') or {}
    image = cover.get('url')
    if not image or urlsplit(image).hostname != 'www.penguinlibros.com':
        raise SourceError('Portada editorial ausente')
    count = features.get('paginas', '')
    pvp = _pvp_centimos(p)
    author_sources = {name: next((urljoin(source, a['url']) for a in parser.links
        if normalize_text(a['text']) == normalize_text(name)
        and urlsplit(urljoin(source, a['url'])).hostname == 'www.penguinlibros.com'
        and re.fullmatch(r'/es/\d+-[a-z0-9-]+', urlsplit(urljoin(source, a['url'])).path)), source) for name in authors}
    return {'isbn13': expected, 'titulo': title, 'autores': authors, 'editorial': publisher,
            'fecha_publicacion_edicion': published, 'precision_fecha': precision,
            'idioma': 'es', 'formato_edicion': format_id, 'encuadernacion': binding,
            'numero_paginas': int(count) if count.isdigit() else None,
            'materias': [html.unescape(str(p.get('category_name', '')))],
            'edad_recomendada': features.get('target de edad', ''),
            'recursos_oficiales': recursos_oficiales.en_ficha(document, source, expected),
            'portada_fuente_url': image, 'fuente_bibliografica_url': source,
            'fuentes_autores': author_sources, 'coleccion': features.get('coleccion', ''),
            'sinopsis_breve': editorial_excerpt(p.get('description')) or editorial_excerpt(p.get('description_short')),
            'sinopsis_completa': editorial_synopsis(p.get('description')) or editorial_synopsis(p.get('description_short')),
            'palabras_clave': keyword_list(html.unescape(str(p.get('meta_keywords', '')))),
            'pvp_centimos': pvp}
