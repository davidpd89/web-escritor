#!/usr/bin/env python3
"""Datos de las entrevistas (data/entrevistas/<slug>.json) para /recomendaciones/entrevistas/.

Formato: data/entrevistas/README.md. La página la pinta build-reading-catalogue.py con la plantilla del catálogo.
"""
from __future__ import annotations

import functools
import json
import re
from html import escape
from urllib.parse import quote, urljoin
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = '/recomendaciones/entrevistas/'
SECCION = 'La voz del libro'  # nombre de la sección (30/12, propuesta de ChatGPT: se entiende a la primera)
LEMA = 'Conversaciones con quienes escriben, traducen, ilustran y narran'
CSS = '<link rel="stylesheet" href="/assets/entrevista.css?v=3">'
MAX_FRASE = 15
NUEVA_PESTANA = '<span class="sr-only"> (otra pestaña)</span>'  # el mismo aviso que el resto del catálogo (WCAG G201)
OFICIOS = ('Escritura', 'Traducción', 'Ilustración', 'Narración')
REQUIRED = ('slug', 'nombre', 'oficio', 'profesion', 'libro', 'frase', 'foto', 'fecha')


class InterviewError(ValueError):
    pass


def _isbn13(texto):
    return (isinstance(texto, str) and re.fullmatch(r'97[89][0-9]{10}', texto) is not None
            and sum(int(d) * (3 if n % 2 else 1) for n, d in enumerate(texto)) % 10 == 0)


def _valida_vinculos(path, item):
    """Lo que une la entrevista con el resto de la web y con la web y las redes de la persona. Todo opcional."""
    if item.get('autor') and not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', item['autor']):
        raise InterviewError(f'{path.name}: autor es el slug de su ficha en /recomendaciones/autores/')
    if item.get('ficha_oficio') and not re.fullmatch(r'/recomendaciones/(traductores|ilustradores|narradores)/[a-z0-9]+(-[a-z0-9]+)*/', item['ficha_oficio']):
        raise InterviewError(f'{path.name}: ficha_oficio es la dirección de su ficha: /recomendaciones/traductores/nombre/ (o ilustradores, narradores)')
    isbn = item.get('isbn', [])
    if not isinstance(isbn, list) or not all(map(_isbn13, isbn)):
        raise InterviewError(f'{path.name}: isbn es una lista de ISBN de 13 cifras válidos')
    for red in item.get('redes', []):
        if not str(red.get('nombre') or '').strip() or not re.match(r'https://[^/ ]+[.][^/ ]+', str(red.get('url') or '')):
            raise InterviewError(f'{path.name}: cada red lleva nombre y url con https://')
        if re.search(r'amazon[.]|amzn[.]', red['url']):
            raise InterviewError(f'{path.name}: los enlaces de Amazon van en libro_enlace, no en redes')
    if item.get('actualizada') and not (re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', item['actualizada']) and item['actualizada'] >= item['fecha']):
        raise InterviewError(f'{path.name}: actualizada AAAA-MM-DD, no anterior a fecha')


@functools.lru_cache(maxsize=2)
def publicadas(root: Path = ROOT) -> tuple[dict, ...]:
    """Las que se enseñan de verdad: aprobadas y sin la de ejemplo."""
    return tuple(e for e in load(root) if not e.get('ejemplo'))


def de_autor(slug):
    """Su entrevista más reciente, para enlazarla desde su ficha; None si no hay."""
    return next((e for e in publicadas() if slug and e.get('autor') == slug), None)


def de_oficio(ficha):
    """La entrevista más reciente de quien traduce, ilustra o narra, por la dirección de su ficha; None si no hay."""
    return next((e for e in publicadas() if ficha and e.get('ficha_oficio') == ficha), None)


def de_libro(isbn):
    """Entrevistas que hablan de esta edición, para enlazarlas desde su ficha."""
    return [e for e in publicadas() if isbn and isbn in e.get('isbn', [])]


@functools.lru_cache(maxsize=2)
def isbn_entrevistados(root: Path = ROOT) -> frozenset[str]:
    """Libros con entrevista publicada: tienen página aunque sean autopublicados (portada_provisional.en_la_web).

    Lo consulta también la carga: un fichero mal escrito aquí se salta (lo rechaza load() en la PR), nunca la para."""
    out = set()
    for path in (root / 'data' / 'entrevistas').glob('*.json'):
        try:
            item = json.loads(path.read_text(encoding='utf-8'))
            if item.get('aprobada') is True and not item.get('ejemplo'):
                out.update(x for x in item.get('isbn') or [] if _isbn13(x))
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return frozenset(out)


def url(item):
    return f"{BASE}{item['slug']}/"


def enlace_desde_ficha(item, texto):
    """La línea que lleva de la ficha del autor o del libro a la entrevista."""
    return f'<p><a class="text-action" href="{url(item)}">{escape(texto)}</a></p><div class="mt-28"></div>'


def en_la_ficha_del_libro(item):
    """Lo que pide ver en la página de su libro (la lista de canciones): las `redes` marcadas con `en_libro`."""
    return ''.join(f'<p><a class="text-action" href="{escape(r["url"])}" target="_blank" rel="noopener noreferrer">{escape(r["nombre"])}{NUEVA_PESTANA}</a></p>'
                   '<div class="mt-28"></div>' for r in item.get('redes', []) if r.get('en_libro'))


def load(root: Path) -> list[dict]:
    """Entrevistas aprobadas, de la más reciente a la más antigua. Una mal formada para la generación."""
    out = []
    for path in sorted((root / 'data' / 'entrevistas').glob('*.json')):
        item = json.loads(path.read_text(encoding='utf-8'))
        missing = [k for k in REQUIRED if not str(item.get(k) or '').strip()]
        if missing:
            raise InterviewError(f'{path.name}: faltan {", ".join(missing)}')
        if item['slug'] != path.stem or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', item['slug']):
            raise InterviewError(f'{path.name}: el slug debe ser el nombre del fichero, en minúsculas y con guiones')
        if item['slug'] == 'guia':
            raise InterviewError(f'{path.name}: esa dirección ya es una página de la sección (entrevista_paginas.py)')
        if item['oficio'] not in OFICIOS:
            raise InterviewError(f'{path.name}: oficio debe ser uno de {", ".join(OFICIOS)}')
        if len(item['frase'].split()) > MAX_FRASE:
            raise InterviewError(f'{path.name}: la frase pasa de {MAX_FRASE} palabras')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', item['fecha']):
            raise InterviewError(f'{path.name}: fecha AAAA-MM-DD')
        if not item['foto'].startswith('/assets/entrevistas/') or not (root / item['foto'][1:]).is_file():
            raise InterviewError(f'{path.name}: la foto debe existir en assets/entrevistas/')
        for enlace in [item.get('libro_enlace', '')] + [x.get('enlace', '') for x in item.get('estanteria', [])]:
            if re.search(r'amazon\.|amzn\.', enlace) and 'tag=davidporto-21' not in enlace:
                raise InterviewError(f'{path.name}: enlace de Amazon sin la etiqueta de afiliado')
        tarjeta = item.get('compartir') if item.get('aprobada') is True else None      # se crea justo antes de aprobar
        for img in [item['foto'], item.get('libro_portada'), tarjeta] + [q.get('imagen') for q in item.get('preguntas', [])]:
            if img and not (img.startswith('/assets/entrevistas/') and (root / img[1:]).is_file()):
                raise InterviewError(f'{path.name}: no existe la imagen {img}')
        if len(item.get('propias', [])) > 5:
            raise InterviewError(f'{path.name}: como mucho 5 preguntas propias')
        _valida_vinculos(path, item)
        for bloque in ('preguntas', 'rapidas', 'propias'):      # lo que se salta no se publica
            item[bloque] = [q for q in item.get(bloque, []) if str(q.get('r') or '').strip()]
        if item.get('aprobada') is True:          # sin su permiso por escrito no se enseña
            out.append(item)
    return sorted(out, key=lambda x: (x['fecha'], x['slug']), reverse=True)


def _parrafos(texto):
    return ''.join(f'<p>{escape(t.strip())}</p>' for t in str(texto).split('\n\n') if t.strip())


# Símbolos de assets/iconos.svg (los mismos que el pie de la web).
ICONOS = {'WhatsApp': 'iba28e3', 'Telegram': 'ibac027', 'X': 'i4c77a7', 'Facebook': 'i534ff7', 'LinkedIn': 'i1ef5fe', 'Discord': 'i128b39',
          'Threads': 'i5800af', 'Bluesky': 'if06356', 'Pinterest': 'i055dbc'}


def _icono(nombre):
    return f'<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><use href="/assets/iconos.svg#{ICONOS[nombre]}"></use></svg>'


def _enlace(href, text, cls='solapa-enlace'):
    externo = href.startswith('http')
    rel = ' target="_blank" rel="sponsored nofollow noopener noreferrer"' if externo else ''
    return f'<a class="{cls}" href="{escape(href)}"{rel}>{escape(text)} <span aria-hidden="true">{"↗" if externo else "→"}</span>{NUEVA_PESTANA if externo else ""}</a>'


def _qa(preguntas, clase=''):
    out = []
    for n, q in enumerate(preguntas, 1):
        figura = ''
        if q.get('imagen'):
            pie = f'<figcaption>{escape(q["pie"])}</figcaption>' if q.get('pie') else ''
            figura = (f'<figure class="solapa-figura"><img src="{escape(q["imagen"])}" alt="{escape(q.get("alt", ""))}" '
                      f'width="600" height="750" loading="lazy" decoding="async">{pie}</figure>')
        out.append(f'<div class="solapa-qa{clase}{" solapa-qa--foto" if figura else ""}"><span class="solapa-num" aria-hidden="true">{n:02d}</span>'
                   f'<div class="solapa-qa__texto"><h3>{escape(q["p"])}</h3>{_parrafos(q["r"])}</div>{figura}</div>')
    return ''.join(out)


def compartir(url, nombre, imagen=''):
    """Enlaces de compartir sin JS de terceros, con todas las redes que admiten un enlace por dirección. Instagram y TikTok no
    la admiten: salen en «Más opciones» (el menú del móvil). Los dos últimos botones usan reading-catalogue.js."""
    texto = quote(f'{SECCION}: entrevista a {nombre}')
    u = quote(url, safe='')
    redes = (('WhatsApp', f'https://wa.me/?text={texto}%20{u}'), ('Telegram', f'https://t.me/share/url?url={u}&text={texto}'),
             ('X', f'https://x.com/intent/post?text={texto}&url={u}'), ('Facebook', f'https://www.facebook.com/sharer/sharer.php?u={u}'),
             ('LinkedIn', f'https://www.linkedin.com/sharing/share-offsite/?url={u}'),
             ('Threads', f'https://www.threads.net/intent/post?text={texto}%20{u}'), ('Bluesky', f'https://bsky.app/intent/compose?text={texto}%20{u}'),
             ('Pinterest', f'https://www.pinterest.com/pin/create/button/?url={u}&media={quote(imagen, safe="")}&description={texto}'),
             ('Correo', f'mailto:?subject={texto}&body={texto}%20{u}'))
    trazo = ('<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path fill="none" stroke="currentColor" '
             'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="{}"/></svg>')
    sobre = trazo.format('M3 6h18v12H3zM3 7l9 6 9-6')
    enlaces = ''.join(f'<a href="{escape(h)}" target="_blank" rel="nofollow noopener noreferrer" aria-label="Compartir en {t} (otra pestaña)" title="{t}">{_icono(t) if t in ICONOS else sobre}</a>'
                      for t, h in redes)
    botones = ''.join(f'<button type="button" class="catalogue-share"{extra} data-share-url="{escape(url)}" data-share-title="{escape(nombre)}" '
                      f'aria-label="{t}" title="{t}">{trazo.format(d)}</button>'
                      for t, extra, d in (('Copiar enlace', ' data-copiar', 'M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1'),
                                          ('Más opciones para compartir', '', 'M12 15V3M8 7l4-4 4 4M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7')))
    return ('<div class="solapa-compartir"><span>Comparte esta conversación</span><div>' + enlaces + botones + '</div></div>')


def cabecera_seccion(etiqueta):
    """El rótulo. En el listado es el h1 («Entrevistas: La voz del libro»); en cada entrevista enlaza al listado."""
    nombre = f'<span class="solapa-rotulo__titulo">{SECCION}</span>' if etiqueta == 'h1' else f'<a class="solapa-rotulo__titulo" href="{BASE}">{SECCION}</a>'
    return (f'<div class="solapa-rotulo"><{etiqueta} class="solapa-rotulo__nombre"><span class="solapa-rotulo__sobre">Entrevistas<span class="sr-only">: </span></span>'
            f'{nombre}</{etiqueta}><p class="solapa-rotulo__lema">{LEMA}</p></div>')


# Fotos CC0 del listado: procedencia en data/entrevistas/README.md.
FOTOS_OFICIO = (
    ('Escritura', 'escritura', 'Plumín de una estilográfica sobre una hoja escrita a mano', 'De dónde sale una historia y qué se queda por el camino.'),
    ('Traducción', 'traduccion', 'Página de un diccionario de francés', 'Buscar la palabra que haga sonar igual el libro en otro idioma.'),
    ('Ilustración', 'ilustracion', 'Pinceles en una vasija de barro', 'Lo que un dibujo cuenta antes de la primera línea.'),
    ('Narración', 'narracion', 'Micrófonos antiguos de estudio', 'Ponerle voz a un libro que escribió otra persona.'),
)
BLOQUES = (  # los de docs/entrevistas-proceso.md
    ('La chispa', 'De dónde salió el libro, contado de corrido.'),
    ('Mi trozo favorito', 'Una frase, una escena o un detalle, y por qué ese.'),
    ('La conversación', 'Cómo llegaste a esto, tus manías, lo más difícil y cómo es tu mesa.'),
    ('En una línea', 'Papel o pantalla, mañana o noche, música o silencio.'),
    ('Para quién es', 'Qué lector lo va a disfrutar más y por dónde se empieza a leerte.'),
    ('De cosecha propia', 'Preguntas pensadas solo para ti.'),
    ('Tu estantería', 'Tres libros de otras personas que recomiendas.'),
)


def _titulo(texto):
    return f'<h2 class="solapa-titulo"><span>{texto}</span></h2>'


def _invitacion(vacio):
    carga = 'fetchpriority="high"' if vacio else 'loading="lazy"'
    return ('<section class="solapa-pliego solapa-pliego--invita"><div class="solapa-pliego__foto">'
            '<img src="/assets/entrevistas/listado-invitacion.webp" srcset="/assets/entrevistas/listado-invitacion-800.webp 800w, /assets/entrevistas/listado-invitacion.webp 1400w" '
            f'sizes="(max-width:48rem) 100vw, 48rem" width="1400" height="933" alt="Una estilográfica abierta sobre una hoja de papel" {carga} decoding="async"></div>'
            f'<div class="solapa-pliego__texto"><p class="solapa-etiqueta">{"La primera puede ser la tuya" if vacio else "La próxima puede ser la tuya"}</p>'
            '<h2>¿Escribes, traduces, ilustras o narras libros?</h2>'
            '<p>Me gustaría conocer tu historia y plasmarla aquí con una pequeña entrevista por email, '
            'para que más personas puedan encontrarte y conocer tu trabajo.</p>'
            '<a class="solapa-boton" href="/prensa#contacto" data-email-reveal data-email-subject="Entrevista">Escríbeme por email</a>'
            '<p class="solapa-nota">Con el asunto «Entrevista»: tu nombre, tu profesión y tus libros o trabajos. Después te mando las preguntas. '
            f'<a href="{BASE}guia/">Qué hago con tu libro</a>.</p></div></section>')


def _destacada(i):
    ficha = BASE + i['slug'] + '/'
    return ('<section class="solapa-pliego solapa-pliego--persona"><div class="solapa-pliego__foto">'
            f'<img src="{escape(i["foto"])}" width="800" height="1000" alt="Retrato de {escape(i["nombre"])}" fetchpriority="high" decoding="async"></div>'
            f'<div class="solapa-pliego__texto"><p class="solapa-etiqueta">Última entrevista · {escape(i["profesion"])}</p>'
            f'<h2><a href="{ficha}">{escape(i["nombre"])}</a></h2><p class="solapa-pliego__frase">«{escape(i["frase"])}»</p>'
            f'<p>Hablamos de <cite>{escape(i["libro"])}</cite>.</p><a class="solapa-boton" href="{ficha}">Leer la entrevista<span class="sr-only"> a {escape(i["nombre"])}</span></a></div></section>')


def _ficha(i):
    ficha = BASE + i['slug'] + '/'
    return (f'<li><img src="{escape(i["foto"])}" width="800" height="1000" alt="" loading="lazy" decoding="async">'
            f'<p class="solapa-etiqueta">{escape(i["profesion"])}</p><h3><a href="{ficha}">{escape(i["nombre"])}</a></h3>'
            f'<p class="solapa-fichas__frase">«{escape(i["frase"])}»</p><p class="solapa-fichas__libro">{escape(i["libro"])}</p></li>')


def listado(items, pestanas, pie):
    """El contenido del listado: primero las entrevistas (la última, en grande) y después la invitación, los oficios y el índice."""
    oficios = ''.join(f'<li><img src="/assets/entrevistas/listado-{clave}.webp" width="640" height="800" alt="{alt}" loading="lazy" decoding="async">'
                      f'<h3>{nombre}</h3><p>{texto}</p></li>' for nombre, clave, alt, texto in FOTOS_OFICIO)
    bloques = ''.join(f'<div><dt>{nombre}</dt><dd>{texto}</dd></div>' for nombre, texto in BLOQUES)
    publicadas = _destacada(items[0]) if items else ''
    if items[1:]:
        publicadas += _titulo('Más conversaciones') + f'<ul class="solapa-fichas">{"".join(map(_ficha, items[1:]))}</ul>'
    return (cabecera_seccion('h1') + f'<div class="solapa-tabs">{pestanas}</div>' + publicadas + _invitacion(not items)
            + _titulo('Cuatro maneras de hacer un libro') + f'<ul class="solapa-oficios">{oficios}</ul>'
            + _titulo('Así es la entrevista') + '<section class="solapa-indice"><div class="solapa-indice__foto">'
            '<img src="/assets/entrevistas/listado-indice.webp" width="900" height="1125" alt="Libro abierto con las páginas en abanico" loading="lazy" decoding="async"></div>'
            f'<div><dl>{bloques}</dl><p class="solapa-nota">Puedes saltarte lo que no encaje contigo. Tus respuestas se publican tal como las escribas.</p>'
            f'<a class="solapa-enlace" href="{BASE}ejemplo/">Ver una entrevista de ejemplo <span aria-hidden="true">→</span></a></div></section>'
            f'<div class="solapa-pie">{pie}</div>')


def _donde_seguir(item, ficha_autor, libros):
    """Su web y sus redes (enlace normal, sin nofollow: es su sitio y lo ha dado ella) y sus páginas en esta web."""
    propias = [(f'{escape(x["nombre"])}{NUEVA_PESTANA}', f'{escape(x["url"])}" target="_blank" rel="noopener noreferrer') for x in item.get('redes', [])]
    propias += [('Su ficha y sus libros', escape(ficha_autor))] if ficha_autor else []
    propias += [(escape(titulo), escape(href)) for titulo, href in libros]
    if not propias:
        return ''
    return (f'<div class="solapa-lado__sigue"><p class="solapa-etiqueta">Dónde seguir a {escape(item["nombre"])}</p><ul>'
            + ''.join(f'<li><a href="{href}">{texto}</a></li>' for texto, href in propias) + '</ul></div>')


def cuerpo(item, url, canales, ficha_autor='', libros=()):
    """El <main> de una entrevista. Bloques fijos; el que no tenga respuesta no se pinta.

    `ficha_autor` y `libros` (título, dirección) son sus páginas en el catálogo, si las tiene."""
    nombre = item['nombre']
    botonera = compartir(url, nombre, urljoin(url, item.get('compartir') or item['foto']))
    aviso = ('<p class="solapa-aviso"><strong>Ejemplo de formato.</strong> La persona, su libro y las respuestas son inventados y las fotos son '
             'de archivo (Pexels); sirve para ver cómo quedará tu entrevista.</p>') if item.get('ejemplo') else ''
    portada = (f'<img src="{escape(item["libro_portada"])}" alt="Portada de {escape(item["libro"])}" width="400" height="600" decoding="async">'
               if item.get('libro_portada') else '')
    destino = item.get('libro_enlace') or (libros[0][1] if libros else '')
    comprar = _enlace(destino, item.get('libro_boton', 'Ver el libro'), 'solapa-boton') if destino else ''
    cabecera = (f'<header class="solapa-portada">{cabecera_seccion("p")}<div class="solapa-cabecera"><div class="solapa-cabecera__texto">'
                f'<p class="solapa-etiqueta">Entrevista · {escape(item["profesion"])}</p><h1><span class="solapa-nombre">{escape(nombre)}</span></h1>'
                f'<p class="solapa-frase">«{escape(item["frase"])}»</p>{botonera}</div>'
                f'<figure class="solapa-retrato"><img src="{escape(item["foto"])}" alt="{escape(nombre)}" width="800" height="1000" decoding="async" '
                'fetchpriority="high"></figure></div></header>')
    libro = (f'<div class="solapa-libro">{portada}<div><p class="solapa-etiqueta">De qué hablamos</p><p class="solapa-libro__titulo">{escape(item["libro"])}</p>'
             f'{_parrafos(item.get("sobre_el_libro", ""))}{comprar}</div></div>')
    entradilla = f'<div class="solapa-entradilla">{_parrafos(item["entradilla"])}</div>' if item.get('entradilla') else ''
    trozo = item.get('trozo') or {}
    cita = f'<blockquote>{escape(trozo["cita"])}</blockquote>' if trozo.get('cita') else ''
    favorito = cita + _parrafos(trozo.get('texto', ''))
    rapidas = ''.join(f'<div><dt>{escape(q["p"])}</dt><dd>{escape(q["r"])}</dd></div>' for q in item.get('rapidas', []))
    lectores = ''.join(f'<div><h3>{t}</h3>{_parrafos(item[k])}</div>' for k, t in (('lectores', 'Lo disfrutará…'), ('se_parece', 'Si te gustó…'),
                       ('empezar', 'Por dónde empezar')) if item.get(k))
    estante = ''.join(
        '<li>' + (f'<img src="{escape(x["portada"])}" alt="{escape(x.get("alt") or "Portada de " + x["titulo"])}" width="300" height="450" loading="lazy" decoding="async">'
                  if x.get('portada') else '')
        + f'<h3>{escape(x["titulo"])}</h3><p class="solapa-estante__autor">{escape(x["autor"])}</p>' + (f'<p>{escape(x["motivo"])}</p>' if x.get('motivo') else '')
        + (_enlace(x['enlace'], x.get('boton', 'Ver el libro')) if x.get('enlace') else '') + '</li>' for x in item.get('estanteria', []))
    bloques = (('la-chispa', 'El origen', 'La chispa', _parrafos(item.get('chispa', ''))),
               ('trozo-favorito', 'Página marcada', 'Mi trozo favorito', favorito),
               ('conversacion', 'Cara a cara', 'La conversación', _qa(item.get('preguntas', []))),
               ('en-una-linea', 'Sin pensarlo', 'En una línea', f'<dl class="solapa-rapidas">{rapidas}</dl>' if rapidas else ''),
               ('para-quien', 'Para lectores', 'Para quién es', f'<div class="solapa-lectores">{lectores}</div>' if lectores else ''),
               ('cosecha-propia', 'Solo para ti', 'De cosecha propia', _qa(item.get('propias', []), ' solapa-qa--propia')),
               ('estanteria', escape(item.get('estanteria_sobre', 'Lee y recomienda')), escape(item.get('estanteria_titulo', 'Su estantería')),
                f'<ul class="solapa-estante">{estante}</ul>' if estante else ''))
    secciones = ''.join(
        f'<section class="solapa-bloque" id="{ident}"><header><p class="solapa-etiqueta">{n:02d} · {sobre}</p><h2>{titulo}</h2></header>{dentro}</section>'
        for n, (ident, sobre, titulo, dentro) in enumerate((x for x in bloques if x[3]), 1))
    red = lambda nombre_red, href, que: (f'<li><a href="{escape(href)}" target="_blank" rel="noopener noreferrer"><span class="solapa-red">{_icono(nombre_red)}</span>'
                                         f'<span><strong>{nombre_red}</strong><small>{que}</small></span>{NUEVA_PESTANA}</a></li>')
    lado = ('<aside class="solapa-lado" aria-label="Más en la web">' + _donde_seguir(item, ficha_autor, libros) +
            '<div class="solapa-lado__participa"><p class="solapa-etiqueta">Participa</p><h2>¿Nos sentamos a conversar?</h2>'
            '<p>Si escribes, traduces, ilustras o narras libros, quiero conocer tu historia.</p>'
            '<a class="solapa-boton" href="/prensa#contacto" data-email-reveal data-email-subject="Entrevista">Quiero salir aquí</a></div>'
            '<div class="solapa-lado__comunidad"><p class="solapa-etiqueta">Comunidad lectora</p><ul>'
            + red('WhatsApp', canales['whatsapp'], 'Ofertas y novedades') + red('Telegram', canales['telegram'], 'Libros nuevos cada día')
            + red('Discord', canales['discord'], 'Charlas entre lectores') + '</ul></div>'
            '<div class="solapa-lado__sigue"><p class="solapa-etiqueta">Sigue leyendo</p><ul>'
            f'<li><a href="/recomendaciones/">Catálogo de libros</a></li><li><a href="/recomendaciones/autores/">Autores</a></li>'
            f'<li><a href="{BASE}">Más entrevistas</a></li><li><a href="/comunidad/">Comunidad</a></li></ul></div></aside>')
    return (f'<main id="contenido" tabindex="-1" class="v1-main reading-catalogue solapa" data-family="recomendaciones">{aviso}{cabecera}'
            f'<div class="solapa-columnas"><article>{libro}{entradilla}{secciones}{botonera}</article>{lado}</div></main>')
