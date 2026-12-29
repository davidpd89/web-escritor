"""Recursos oficiales de un libro: qué se admite, cómo se reconoce en la web de la editorial y cómo se valida.

Módulo puro (sin red ni almacén): lo comparten la carga (`reading_editorial_sources`, `reading_planeta_source`),
el recolector nocturno (`recursos_almacen`) y el constructor. Solo se ENLAZA a lo publicado por la editorial; aquí
no se descarga ni se copia ninguna muestra.

Un recurso es `{tipo, url, ambito, fuente_url, fecha_verificacion}`. El `ambito` lo fija el tipo: `edicion` (este
ISBN) u `obra` (la serie o el texto, sea cual sea la edición). Un recurso vale solo si la ficha editorial que declara
el ISBN lo enlaza: que la URL responda no prueba nada (Penguin devuelve 200 en `/fragmento` aunque no lo haya).
"""
from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from reading_intake_core import isbn13, normalize_text

PENGUIN, PLANETA, MILKYWAY = 'www.penguinlibros.com', 'www.planetadelibros.com', 'www.milkywayediciones.com'
MILKYWAY_AVANCES = 'preview.milkywayediciones.com'
PLANETA_ARCHIVOS = 'proassetspdlcom.cdnstatics2.com'
FICHAS = (PENGUIN, PLANETA, MILKYWAY)

# tipo -> (ámbito, dominios donde puede estar). Añadir una editorial = su lector, su dominio aquí y una prueba.
TIPOS = {
    'ficha_editorial': ('edicion', FICHAS),
    'fragmento': ('edicion', (PENGUIN, PLANETA, PLANETA_ARCHIVOS)),
    'avance_obra': ('obra', (MILKYWAY_AVANCES,)),
    'guia_lectura': ('obra', (PLANETA, PLANETA_ARCHIVOS)),
}
CAMPOS = {'tipo', 'url', 'ambito', 'fuente_url', 'fecha_verificacion'}

# Un enlace sin cerrar termina donde empieza el siguiente: con una página rota la lectura sigue siendo lineal.
ENLACE = re.compile(r'<a\b([^<>]*)>((?:(?!</?a\b).)*)</a>', re.S | re.I)
ATRIBUTO = re.compile(r'(?<![a-zA-Z-])([a-zA-Z-]+)\s*=\s*"([^"]*)"')
GUIA = re.compile(r'\bguia (?:de |para la )?(?:lectura|didactica|docente)\b|\bpropuesta didactica\b')


def _https(url):
    try:
        partes = urlsplit(url)
        limpia = partes.scheme == 'https' and partes.hostname and not partes.username and not re.search(r'\s', url)
    except (TypeError, ValueError, AttributeError):
        return None
    return partes if limpia else None


def errores(recursos):
    """Motivos por los que la lista no cumple el contrato ([] si lo cumple)."""
    if not isinstance(recursos, list) or not recursos:
        return ['ha de ser una lista con algún recurso']
    fallos, vistos = [], set()
    for r in recursos:
        if not isinstance(r, dict) or set(r) != CAMPOS:
            fallos.append('campos desconocidos o ausentes')
            continue
        tipo = r['tipo']
        if not isinstance(tipo, str) or tipo not in TIPOS:
            fallos.append(f'tipo desconocido: {tipo}')
            continue
        ambito, dominios = TIPOS[tipo]
        if tipo in vistos:
            fallos.append(f'{tipo} repetido')
        vistos.add(tipo)
        if r['ambito'] != ambito:
            fallos.append(f'{tipo} es de {ambito}')
        destino, fuente = _https(r['url']), _https(r['fuente_url'])
        if not destino or destino.hostname not in dominios:
            fallos.append(f'{tipo}: dirección no oficial')
        if not fuente or fuente.hostname not in FICHAS:
            fallos.append(f'{tipo}: sin ficha editorial de procedencia')
        try:
            date.fromisoformat(r['fecha_verificacion'])
        except (TypeError, ValueError):
            fallos.append(f'{tipo}: fecha de verificación no válida')
    return fallos


def iguales(unos, otros):
    """Mismos recursos sin mirar la fecha: comprobarlos otra vez no es un cambio de la ficha."""
    def clave(lista_):
        return sorted((r['tipo'], r['url'], r['fuente_url']) for r in lista_ or [])
    return clave(unos) == clave(otros)


def de_tipo(libro, *tipos):
    """El primer recurso del libro de esos tipos, por orden de preferencia; None si no tiene."""
    por_tipo = {r['tipo']: r for r in libro.get('recursos_oficiales') or []}
    return next((por_tipo[t] for t in tipos if t in por_tipo), None)


def lista(hallados, fecha):
    """La lista del contrato, en el orden de TIPOS, a partir de {tipo: url} con su `ficha_editorial`."""
    return [{'tipo': t, 'url': hallados[t], 'ambito': TIPOS[t][0], 'fuente_url': hallados['ficha_editorial'],
             'fecha_verificacion': fecha} for t in TIPOS if hallados.get(t)]


# --- Lectura de la ficha editorial ---------------------------------------------------------------------------------

def _texto(fragmento):
    return normalize_text(html.unescape(re.sub(r'<[^<>]+>', ' ', fragmento)))


def _atributos(crudo):
    return {k.lower(): html.unescape(v) for k, v in ATRIBUTO.findall(crudo)}


def _enlaces(pagina, base):
    """(clases, dirección absoluta, texto) de cada enlace vivo; el botón apagado por estilo no cuenta."""
    for m in ENLACE.finditer(pagina):
        a = _atributos(m.group(1))
        if a.get('href') and 'pointer-events:none' not in a.get('style', '').replace(' ', '') and a.get('aria-disabled') != 'true':
            try:
                url = urljoin(base, a['href'].strip()).replace(' ', '%20')  # Planeta nombra ficheros con espacios
            except ValueError:  # «https://[»: un enlace mal escrito no invalida los demás de la página
                continue
            if _https(url):
                yield a.get('class', ''), url, _texto(m.group(2))


def _canonica(pagina, dominio):
    urls = {a.get('href', '') for a in map(_atributos, re.findall(r'<link\b([^<>]*)>', pagina, re.I)) if a.get('rel') == 'canonical'}
    url = urls.pop() if len(urls) == 1 else ''
    partes = _https(url)
    return url if partes and partes.hostname == dominio else ''


def _de_penguin(pagina, isbn):
    ficha = _canonica(pagina, PENGUIN)
    if not re.search('-' + isbn + '/?$', ficha):
        return None
    hallados = {'ficha_editorial': ficha}
    fragmento = ficha.rstrip('/') + '/fragmento'
    if any(url == fragmento for _, url, _ in _enlaces(pagina, ficha)):
        hallados['fragmento'] = fragmento
    return hallados


def isbn_de_planeta(pagina):
    """El ISBN de la ficha técnica (no el de los libros recomendados de la misma página); '' si no lo declara."""
    # Leído aquí y no con reading_planeta_source: el constructor importa este módulo y arrastraría los lectores de la carga.
    tabla = pagina.partition('fichaTecnicaTablesWrapper')[2][:20000].split('</section>')[0]
    # Por trozos y no con una expresión regular: con una tabla mal cerrada, la expresión tardaba minutos.
    for celda in tabla.split('<th')[1:]:
        rotulo, _, resto = celda.partition('</th>')
        resto = resto.lstrip()
        if resto.startswith('<td') and _texto(rotulo.partition('>')[2]) == 'isbn':
            return isbn13(_texto(resto.partition('>')[2].partition('</td>')[0])) or ''
    return ''


def _de_planeta(pagina, isbn):
    ficha = _canonica(pagina, PLANETA)
    producto = re.fullmatch(r'/libro-[a-z0-9-]+/(\d{1,9})/?', urlsplit(ficha).path)
    if not producto or isbn_de_planeta(pagina) != isbn:
        return None
    hallados = {'ficha_editorial': ficha}
    capitulo = re.compile(r'/libros-primeros-capitulos/[a-z0-9-]+/' + producto.group(1) + '/?')
    fragmentos = set()
    for clases, url, texto in _enlaces(pagina, ficha):
        partes = urlsplit(url)
        # El botón «Leer fragmento» lleva al lector de la web o, en muchos libros, a un PDF de la propia editorial.
        if texto.startswith('leer fragmento') and (
                partes.hostname == PLANETA and capitulo.fullmatch(partes.path)
                or partes.hostname == PLANETA_ARCHIVOS and re.fullmatch(r'/usuaris/libros_contenido/.+\.pdf', partes.path, re.I)):
            fragmentos.add(url)
        elif 'descargas__link' in clases and partes.hostname in TIPOS['guia_lectura'][1] and GUIA.search(texto):
            hallados.setdefault('guia_lectura', url)
    if len(fragmentos) == 1:  # con dos distintos, alguno sería de otro libro
        hallados['fragmento'] = fragmentos.pop()
    return hallados


def _de_milkyway(pagina, isbn):
    ficha = _canonica(pagina, MILKYWAY)
    # El `meta.product` de Shopify describe solo el producto de la página; las recomendaciones van aparte.
    producto = re.search(r'"variants":(\[[^\]]*\]),"remote":\w+\},"page":\{"pageType":"product"', pagina)
    if not re.fullmatch(r'/products/[^/]+', urlsplit(ficha).path) or not producto \
            or set(re.findall(r'"sku":"([^"]*)"', producto.group(1))) != {isbn}:
        return None
    hallados = {'ficha_editorial': ficha}
    for _, url, texto in _enlaces(pagina, ficha):
        partes = urlsplit(url)
        if texto == 'leer avance' and partes.hostname == MILKYWAY_AVANCES and partes.path.startswith('/book/'):
            hallados.setdefault('avance_obra', url)
    return hallados


LECTORES = {PENGUIN: _de_penguin, PLANETA: _de_planeta, MILKYWAY: _de_milkyway}


def en_ficha(pagina, url, isbn):
    """{tipo: url} de la ficha editorial, o None si la página no es la de ese ISBN."""
    lector = LECTORES.get(urlsplit(url or '').hostname)
    return lector(pagina, isbn) if lector and pagina and isbn else None


# --- Entrevistas sobre un libro ------------------------------------------------------------------------------------

NO_ENTREVISTA = re.compile(r'(?:^|\.)(?:amazon|linkedin|facebook|instagram|x|twitter|tiktok|goodreads|casadellibro|fnac|'
                           r'todostuslibros|davidportodiaz)\.[a-z.]+$')


def entrevistas(libro, fuentes):
    """De las fuentes ya documentadas del autor, las que son una entrevista «sobre <este libro>».

    El título de la fuente tiene que nombrar el libro entero justo detrás de «sobre»: que la entrevista lo cite de
    paso, o que el libro se llame «Conversaciones con…», no basta. Detrás del título solo puede acabar la frase o venir
    un signo («El camino» no es «El camino de los reyes»); si es de una palabra, solo acabar."""
    titulo = re.sub(r'\([^)]*\)', ' ', libro.get('titulo') or '')
    completo, corto = normalize_text(titulo), normalize_text(titulo.split(':')[0])
    titulos = {t for t in (completo, corto if len(corto.split()) >= 3 else '') if t}
    halladas = {}  # por dirección: dos coautores suelen compartir la misma fuente
    for f in fuentes or []:
        partes = _https(f.get('url'))
        rotulo = f.get('titulo') or ''
        if not partes or NO_ENTREVISTA.search(partes.hostname) or not re.search(r'\bentrevistas?\b', normalize_text(rotulo)):
            continue
        trozos = re.split(r'\s[|–—·-]\s|[|(]', rotulo)
        frases = [normalize_text(x) for x in trozos]
        hasta_signo = frases + [normalize_text(x[:m.start()]) for x in trozos for m in re.finditer(r'[,.:;»”"?!]', x)]
        for t in titulos:
            patron = re.compile(r'\bsobre (?:(?:la|el|su)(?: \w+)? (?:novela|libro) )?' + re.escape(t) + '$')
            if any(patron.search(x) for x in (hasta_signo if len(t.split()) > 1 else frases)):
                halladas.setdefault(f['url'], {'titulo': rotulo, 'url': f['url']})
                break
    return list(halladas.values())
