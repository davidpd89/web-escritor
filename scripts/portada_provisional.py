"""Portada provisional propia: el único componente que la dibuja.

Un libro sin cubierta editorial lleva una portada que parece un libro: papel crema, doble filete dorado, título en
Instrument Serif y autor y sello en versalitas de Manrope (maqueta aprobada el 11/12/2026, variante A).
Dos salidas, un solo diseño:

- `html()`: marcado para la web; el aspecto lo pone `assets/reading-catalogue.css` (clases `pcover*`).
- `render()`: imagen WebP para donde hace falta un fichero (ingesta, Telegram, Open Graph).

La variante sale del ISBN (siempre la misma para un libro). Hoy solo hay una; añadir otra es añadir su clave a
VARIANTES, su bloque en el CSS y su rama en `render()`.
"""
from __future__ import annotations

import hashlib
import html as _html
import io
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import entrevistas

VARIANTES = ('a',)
FONTS = Path(__file__).resolve().parents[1] / 'assets' / 'fonts'
SERIF, SERIF_ITALIC, SANS = FONTS / 'is-normal-400-latin.woff2', FONTS / 'is-italic-400-latin.woff2', FONTS / 'mr-normal-400-700-latin.woff2'
# Los tokens de la web (assets/v1-tokens.css): --dp-paper, --dp-ink, --dp-brass, --dp-walnut.
PAPER, INK, BRASS, WALNUT = (244, 239, 231), (23, 20, 18), (185, 154, 99), (77, 55, 44)
ANCHO, ALTO = 800, 1200


def variante(isbn: str) -> str:
    """Variante de un libro: función del ISBN, estable entre cargas."""
    return VARIANTES[hashlib.sha256(str(isbn or '').encode()).digest()[0] % len(VARIANTES)]


# Lo que cabe en la portada sin recortar con CSS (un texto recortado por overflow se cuenta como contenido cortado).
MAX_TITULO, MAX_SUBTITULO, MAX_AUTORIA, MAX_SELLO = 70, 56, 48, 44


def recortar(texto: str, limite: int) -> str:
    """Corta por palabra y cierra con «…» si no cabe."""
    texto = ' '.join(str(texto or '').split())
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(' ', 1)[0].rstrip(' ,;:-—')
    return (corte or texto[:limite]) + '…'


def titulo_y_subtitulo(titulo: str) -> tuple[str, str]:
    """«Título: subtítulo (colección)» → («Título», «subtítulo»): la colección entre paréntesis no va en la portada."""
    principal, _, resto = str(titulo or '').partition(':')
    corto = principal.split('(')[0].strip() or str(titulo or '').strip()
    return recortar(corto, MAX_TITULO), recortar(resto.split('(')[0].strip(), MAX_SUBTITULO)


def autoria(autores: list[str]) -> str:
    autores = [a for a in (autores or []) if a]
    if len(autores) > 2:
        return recortar(f'{autores[0]} y otros', MAX_AUTORIA)
    return recortar(' y '.join(autores), MAX_AUTORIA)


COVER_HOSTS = ('www.todostuslibros.com',)
GENERATED_BASIS = 'Portada tipográfica propia'


def es_provisional(book: dict) -> bool:
    """Portada tipográfica nuestra aún sin sustituir: la de todostuslibros y la de la ingesta de Amazon, que no trae
    imagen y la guarda con la URL de la ficha (www.amazon.es/dp/…). Mirar solo el host dejaba fuera estas últimas:
    el 08/11 eran 1398 libros con portada predefinida que nunca se cambiaban por la real. La carga la importa como
    `generated_cover`; vive aquí porque el builder de la web la necesita sin traer el código de la carga."""
    if book.get('portada_sustituida'):
        return False
    return urlsplit(book.get('portada_fuente_url') or '').hostname in COVER_HOSTS or (book.get('autorizacion_o_base_uso') or '').startswith(GENERATED_BASIS)


# Título de trabajo que la editorial deja en Amazon hasta decidir el bueno («Untitledja4687», 25/12/2026).
TITULO_PROVISIONAL = re.compile(r'untitled ?[a-z]{0,6}\d{3,}', re.I)


def con_titulo_provisional(book: dict) -> bool:
    return bool(TITULO_PROVISIONAL.fullmatch((book.get('titulo') or '').strip()))


# Autopublicados con página, por ISBN (David, 01/01/2027: los que pueden traer tráfico). Elegidos con Search Console del
# 1 al 28/12/2026 entre los 3.378 con portada real: al menos 1 clic o 10 impresiones, o puesto de Amazon en Libros por
# debajo de 150.000; sin los sellos que fabrican en serie (Lucid Page Media, tiptop…). Recuperan todos los clics que
# tenían. La lee también qa/lib/reading-catalogue.mjs.
AUTOPUBLICADOS_CON_PAGINA = frozenset(json.loads(
    Path(__file__).with_name('autopublicados-con-pagina.json').read_text(encoding='utf-8')))


def en_la_web(book: dict) -> bool:
    """¿Tiene el libro página en la web? Publicado y con portada real (David, 22/12: «quitar de la web los libros sin
    portada»). Los de portada provisional siguen en el catálogo con sus datos y vuelven solos cuando llega la portada.
    Única regla para todo lo que enlaza a /recomendaciones/libros/<slug>/ (fichas, listados, sitemap, calendario,
    índice del bot, Telegram): así ningún enlace apunta a una ficha que no se generó.
    Tampoco los autopublicados (David, 23/12), salvo los que traen tráfico: `autopublicado: true` lo
    deriva cada carga con el detector único (reading_autopublicado); el dato se conserva, solo no se publica.
    Dos excepciones, por ISBN: el libro de alguien entrevistado en «La voz del libro» (David, 30/12) y los de
    AUTOPUBLICADOS_CON_PAGINA; la carga puede volver a marcarlos y siguen teniendo página.
    Ni los que aún llevan el título de trabajo de la editorial: entran solos cuando llega el bueno."""
    return (book.get('estado') == 'publicado' and not es_provisional(book)
            and (book.get('autopublicado') is not True or book.get('isbn13') in AUTOPUBLICADOS_CON_PAGINA
                 or book.get('isbn13') in entrevistas.isbn_entrevistados())
            and not con_titulo_provisional(book))


def html(book: dict, alt: str | None = None) -> str:
    """Portada provisional como marcado. `alt` vacío = decorativa (la rodea un enlace que ya dice el título)."""
    titulo, sub = titulo_y_subtitulo(book['titulo'])
    e = _html.escape
    if alt == '':
        nombre = ' aria-hidden="true"'
    else:
        nombre = f' role="img" aria-label="{e(alt or "Portada provisional de " + book["titulo"])}"'
    subtitulo = f'<span class="pcover__s">{e(sub)}</span>' if sub else ''
    return (f'<span class="pcover-box"><span class="pcover pcover--{variante(book.get("isbn13") or book.get("id"))}"{nombre}>'
            f'<span class="pcover__frame"></span><span class="pcover__a">{e(autoria(book.get("autores")))}</span>'
            f'<span class="pcover__mid"><span class="pcover__t">{e(titulo)}</span>{subtitulo}<span class="pcover__orn"></span></span>'
            f'<span class="pcover__e">{e(recortar(book.get("editorial"), MAX_SELLO))}</span></span></span>')


# ---------- imagen ----------

def _font(path: Path, size: float, weight: int | None = None):
    from PIL import ImageFont  # PIL solo para dibujar: quien lee fichas (Telegram, ingesta) no lo necesita
    font = ImageFont.truetype(str(path), round(size))
    if weight:
        font.set_variation_by_axes([weight])
    return font


def _ancho(draw, texto: str, font, tracking: float = 0) -> float:
    return draw.textlength(texto, font=font) + tracking * len(texto)


def _lineas(draw, texto: str, font, ancho: float, limite: int, tracking: float = 0) -> list[str]:
    """Ajusta por palabras al ancho; pasado el límite, la última línea acaba en «…» (como el line-clamp de la web)."""
    palabras, lineas, actual = texto.split(), [], ''
    for palabra in palabras:
        prueba = f'{actual} {palabra}'.strip()
        if actual and _ancho(draw, prueba, font, tracking) > ancho:
            lineas.append(actual)
            actual = palabra
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    if len(lineas) > limite:
        lineas = lineas[:limite]
        ultima = lineas[-1]
        while ultima and _ancho(draw, ultima + '…', font, tracking) > ancho:
            ultima = ultima[:-1].rstrip()
        lineas[-1] = ultima + '…'
    return lineas


def _centrado(draw, y: float, texto: str, font, color, tracking: float = 0, cx: float = 0) -> None:
    """Línea centrada en `cx`; con tracking se dibuja letra a letra (Pillow no lo trae)."""
    if not tracking:
        draw.text((cx, y), texto, font=font, fill=color, anchor='ma')
        return
    x = cx - (_ancho(draw, texto, font, tracking) - tracking) / 2
    for letra in texto:
        draw.text((x, y), letra, font=font, fill=color, anchor='la')
        x += draw.textlength(letra, font=font) + tracking


def render(record: dict) -> tuple[bytes, bytes, tuple[int, int]]:
    """Variante A en 800×1200: (imagen, miniatura de 320 px, medidas). Las medidas siguen la maqueta: 1 cqi = 8 px."""
    from PIL import Image, ImageDraw
    u = ANCHO / 100
    imagen = Image.new('RGB', (ANCHO, ALTO), PAPER)
    draw = ImageDraw.Draw(imagen)
    titulo, sub = titulo_y_subtitulo(record['titulo'])
    izq, der, arriba, abajo = 13 * u, ANCHO - 10 * u, 9 * u, ALTO - 8 * u
    cx, caja = (izq + der) / 2, der - izq
    # doble filete dorado: el de fuera entero y el de dentro a media intensidad
    marco = (8.5 * u, 5 * u, ANCHO - 5 * u, ALTO - 5 * u)
    tenue = tuple(round(p + (b - p) * .55) for p, b in zip(PAPER, BRASS))
    draw.rectangle(marco, outline=BRASS, width=3)
    draw.rectangle((marco[0] + 13, marco[1] + 13, marco[2] - 13, marco[3] - 13), outline=tenue, width=3)

    f_autor, f_titulo = _font(SANS, 5.2 * u, 600), _font(SERIF, 12 * u)
    f_sub, f_sello = _font(SERIF_ITALIC, 6.6 * u), _font(SANS, 3.6 * u, 500)
    t_autor, t_sello = .16 * 5.2 * u, .12 * 3.6 * u
    l_autor = _lineas(draw, autoria(record.get('autores')).upper(), f_autor, caja, 3, t_autor)
    l_titulo = _lineas(draw, titulo, f_titulo, caja, 6)
    l_sub = _lineas(draw, sub, f_sub, caja, 3) if sub else []
    l_sello = _lineas(draw, recortar(record.get('editorial'), MAX_SELLO).upper(), f_sello, caja - 12 * u, 2, t_sello)

    h_autor = 5 * u + len(l_autor) * 5.2 * u * 1.5
    h_mid = len(l_titulo) * 12 * u * 1.04 + (3 * u + len(l_sub) * 6.6 * u * 1.15 if l_sub else 0) + 10 * u + 1
    h_sello = len(l_sello) * 3.6 * u * 1.4 + 8 * u
    hueco = max(0, (abajo - arriba) - h_autor - h_mid - h_sello) / 2

    y = arriba + 5 * u
    for linea in l_autor:
        _centrado(draw, y, linea, f_autor, WALNUT, t_autor, cx)
        y += 5.2 * u * 1.5
    y = arriba + h_autor + hueco
    for linea in l_titulo:
        _centrado(draw, y, linea, f_titulo, INK, 0, cx)
        y += 12 * u * 1.04
    if l_sub:
        y += 3 * u
        for linea in l_sub:
            _centrado(draw, y, linea, f_sub, tuple(round(.85 * c + .15 * p) for c, p in zip(INK, PAPER)), 0, cx)
            y += 6.6 * u * 1.15
    y += 5 * u
    draw.line((cx - 11 * u, y, cx + 11 * u, y), fill=BRASS, width=3)
    d = 1.4 * u
    draw.polygon([(cx, y - d), (cx + d, y), (cx, y + d), (cx - d, y)], fill=PAPER, outline=BRASS)
    y = abajo - 8 * u - len(l_sello) * 3.6 * u * 1.4
    for linea in l_sello:
        _centrado(draw, y, linea, f_sello, WALNUT, t_sello, cx)
        y += 3.6 * u * 1.4

    # lomo: pliegue de la tapa a la izquierda (el 7 % del ancho)
    lomo = Image.new('RGBA', (round(7 * u), 1))
    ancho_lomo = lomo.width
    for x in range(ancho_lomo):
        t = x / (ancho_lomo - 1)
        if t < .55:
            alfa, base = .16 - (.16 - .04) * t / .55, 0
        elif t < .75:
            alfa, base = .18 * (t - .55) / .2, 255
        else:
            alfa, base = .18 - (.18 - .05) * (t - .75) / .25, 255
            if t > .9:
                alfa, base = .05, 0
        lomo.putpixel((x, 0), (base, base, base, round(alfa * 255)))
    imagen = imagen.convert('RGBA')
    imagen.alpha_composite(lomo.resize((ancho_lomo, ALTO)), (0, 0))
    imagen = imagen.convert('RGB')

    salida = io.BytesIO()
    imagen.save(salida, 'WEBP', quality=85, method=4)  # mismo peso que 6 (±0,1 %) y 40 % más rápido
    pequena = imagen.copy()
    pequena.thumbnail((320, 600))
    previa = io.BytesIO()
    pequena.save(previa, 'WEBP', quality=80, method=4)
    return salida.getvalue(), previa.getvalue(), (ANCHO, ALTO)
