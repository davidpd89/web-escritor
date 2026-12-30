"""Mensajes del publicador (HTML de Telegram) al formato de un canal de WhatsApp.

WhatsApp no tiene enlaces con texto ni hashtags que se puedan pulsar: la URL va a la vista, debajo de su rótulo, y las
etiquetas sobran; el aviso de afiliado es «#publi», seguido de una línea. Los enlaces de Amazon llevan el ID de WhatsApp.
"""
from __future__ import annotations

import re
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TAG = 'davidportowa-21'
TODOS = 'https://davidportodiaz.com/recomendaciones/?utm_source=whatsapp&utm_medium=canal'
ENLACE = re.compile(r'<a href="([^"]+)">(.*?)</a>', re.S)
ETIQUETA = re.compile(r'(?<!\S)#[^\W\d]\w*[ \t]*')  # «#1» de un título no es una etiqueta


def con_tag(url: str, tag: str = TAG) -> str:
    """El mismo enlace de Amazon.es con el ID de WhatsApp; cualquier otro queda igual."""
    partes = urlsplit(url)
    if partes.hostname not in ('www.amazon.es', 'amazon.es'):
        return url
    query = [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if k != 'tag']
    return urlunsplit(partes._replace(query=urlencode(query + [('tag', tag)], safe='|:')))


# Con solo 8 huecos, primero lo que sigue un lector; lo profesional, al final (30/12/2026: abría con memorandos).
LECTURA = re.compile(r'novela|rom[aá]ntic|negra|polic|thriller|suspense|fantas|ficci[oó]n|juvenil|infantil|terror|c[oó]mic', re.I)
PROFESIONAL = re.compile(r'derecho|medicin|inform[aá]tic|texto|empresa|econom|ingenier|oposic|t[eé]cnic', re.I)


def _prioridad(grupo) -> int:
    nombre = re.sub(r'<[^>]+>', '', grupo[0])
    return 2 if PROFESIONAL.search(nombre) else 0 if LECTURA.search(nombre) else 1


def resumen_corto(html: str, maximo: int = 8) -> str:
    """El resumen del día con URLs a la vista no puede llevar 40: como mucho `maximo` libros, uno por género y por
    rondas, y el enlace a la web con todos. Un mensaje que no es un resumen queda igual."""
    grupos, cabecera = [], []
    for linea in html.split('\n'):
        if linea.startswith('• '):
            if grupos:
                grupos[-1][1].append(linea)
        elif re.match(r'\S+ <b>[^<]+</b> · \d+$', linea):
            grupos.append((linea, []))
        elif not grupos:
            cabecera.append(linea)
    total = sum(len(libros) for _g, libros in grupos)
    if not total:
        return html
    grupos.sort(key=_prioridad)  # estable: dentro de cada bloque, el orden original
    elegidos = [0] * len(grupos)
    while sum(elegidos) < min(maximo, total):
        for i, (_g, libros) in enumerate(grupos):
            if elegidos[i] < len(libros) and sum(elegidos) < maximo:
                elegidos[i] += 1
    salida = list(cabecera)
    for (genero, libros), n in zip(grupos, elegidos):
        if n:
            salida += ['', genero.rsplit(' · ', 1)[0], *libros[:n]]
    if total > maximo:
        salida += ['', f'📚 <a href="{TODOS}">Y {total - maximo} más en la web</a>']
    return '\n'.join(salida)


def _negrita(texto: str) -> str:
    # WhatsApp no aplica los asteriscos que envuelven un salto de línea: cada línea lleva los suyos.
    return '\n'.join(f'*{linea.strip()}*' if linea.strip() else linea for linea in texto.split('\n'))


def sin_relleno(html: str) -> str:
    """En WhatsApp, lo justo (David, 30/12/2026): sin aclaraciones entre paréntesis y con los rótulos cortos."""
    for viejo, nuevo in (
            (r' \(antes Kindle Unlimited\)| \(no necesitas suscripción\)', ''),
            (r' \([\d.]+ valoraci(?:ón|ones)\)', ''),
            (r'\((antes [\d.,]+ €)\)', r'· \1'),
            (r'¿Aún no tienes Kindle\+\? (<a href="[^"]+">)Activa aquí la prueba gratis', r'\1Prueba Kindle+ gratis'),
            (r'¿Aún no tienes Audible\? (<a href="[^"]+">)Activa aquí la prueba gratis', r'\1Prueba Audible gratis'),
            (r'¿Ya lo tienes\? (<a href="[^"]+">)Escucha este audiolibro', r'\1Escúchalo en Audible')):
        html = re.sub(viejo, nuevo, html)
    return html


def a_whatsapp(html: str, tag: str = TAG) -> str:
    publi = '#publicidad' in html
    html = sin_relleno(ETIQUETA.sub('', html))
    # Primero la negrita: así los asteriscos nunca caen dentro de una URL.
    texto = re.sub(r'<b>(.*?)</b>', lambda m: _negrita(m.group(1)), html, flags=re.S)
    # En el resumen, «• Título — Autor» y debajo su enlace.
    texto = re.sub(r'^• <a href="([^"]+)">(.*?)</a>(.*)$', r'• \2\3\n<a href="\1"></a>', texto, flags=re.M)
    texto = ENLACE.sub(lambda m: (f'{m.group(2)}:\n' if m.group(2) else '') + con_tag(unescape(m.group(1)), tag), texto)
    texto = unescape(re.sub(r'</?[a-z][^>]*>', '', texto))
    texto = '\n'.join(linea.rstrip() for linea in texto.split('\n'))
    texto = titulo_primero(re.sub(r'\n{3,}', '\n\n', texto).strip())
    return con_publi(texto) if publi else texto


def con_publi(texto: str) -> str:
    """«#publi» seguido, sin línea propia (David, 30/12/2026): tras el precio o el narrador; si no, tras el título."""
    lineas = texto.split('\n')
    i = next((n for n, linea in enumerate(lineas) if re.search(r'en Kindle|🎙️ Narra', linea)), 0)
    lineas[i] += ' #publi'
    return '\n'.join(lineas)


def titulo_primero(texto: str) -> str:
    """La notificación enseña el principio del mensaje: el emoji de la cabecera pasa a la línea del título."""
    cabecera = re.match(r'([^\w\n*]+?) *\n+(?=\*)', texto)
    if not cabecera:
        return texto
    resto = texto[cabecera.end():]
    icono = '🎁 GRATIS ·' if '*GRATIS*' in resto else cabecera.group(1).strip()
    return f'{icono} {resto}'
