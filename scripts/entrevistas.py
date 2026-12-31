#!/usr/bin/env python3
"""Datos de las entrevistas (data/entrevistas/<slug>.json) para /recomendaciones/entrevistas/.

Formato: data/entrevistas/README.md. La página la pinta build-reading-catalogue.py con la plantilla del catálogo.
"""
from __future__ import annotations

import json
import re
from html import escape
from urllib.parse import quote
from pathlib import Path

BASE = '/recomendaciones/entrevistas/'
SECCION = 'La voz del libro'  # nombre de la sección (30/12, propuesta de ChatGPT: se entiende a la primera)
LEMA = 'Conversaciones con quienes escriben, traducen, ilustran y narran'
CSS = '<link rel="stylesheet" href="/assets/entrevista.css?v=2">'
MAX_FRASE = 15
NUEVA_PESTANA = '<span class="sr-only"> (otra pestaña)</span>'  # el mismo aviso que el resto del catálogo (WCAG G201)
OFICIOS = ('Escritura', 'Traducción', 'Ilustración', 'Narración')
REQUIRED = ('slug', 'nombre', 'oficio', 'profesion', 'libro', 'frase', 'foto', 'fecha')


class InterviewError(ValueError):
    pass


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
        for img in [item['foto'], item.get('libro_portada'), item.get('compartir')] + [q.get('imagen') for q in item.get('preguntas', [])]:
            if img and not (img.startswith('/assets/entrevistas/') and (root / img[1:]).is_file()):
                raise InterviewError(f'{path.name}: no existe la imagen {img}')
        if len(item.get('propias', [])) > 5:
            raise InterviewError(f'{path.name}: como mucho 5 preguntas propias')
        if item.get('aprobada') is True:          # sin su permiso por escrito no se enseña
            out.append(item)
    return sorted(out, key=lambda x: (x['fecha'], x['slug']), reverse=True)


def _parrafos(texto):
    return ''.join(f'<p>{escape(t.strip())}</p>' for t in str(texto).split('\n\n') if t.strip())


# Símbolos de assets/iconos.svg (los mismos que el pie de la web).
ICONOS = {'WhatsApp': 'i030bc7', 'Telegram': 'ibac027', 'X': 'i4c77a7', 'Facebook': 'i534ff7', 'LinkedIn': 'i1ef5fe', 'Discord': 'i128b39'}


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


def compartir(url, nombre):
    """Enlaces de compartir sin JS de terceros; el último botón usa reading-catalogue.js (compartir o copiar)."""
    texto = quote(f'{SECCION}: entrevista a {nombre}')
    u = quote(url, safe='')
    redes = (('WhatsApp', f'https://wa.me/?text={texto}%20{u}'), ('Telegram', f'https://t.me/share/url?url={u}&text={texto}'),
             ('X', f'https://x.com/intent/post?text={texto}&url={u}'), ('Facebook', f'https://www.facebook.com/sharer/sharer.php?u={u}'),
             ('LinkedIn', f'https://www.linkedin.com/sharing/share-offsite/?url={u}'))
    enlaces = ''.join(f'<a href="{escape(h)}" target="_blank" rel="nofollow noopener noreferrer" aria-label="Compartir en {t} (otra pestaña)" title="{t}">{_icono(t)}</a>'
                      for t, h in redes)
    cadena = ('<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path fill="none" stroke="currentColor" stroke-width="2" '
              'stroke-linecap="round" d="M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1"/></svg>')
    return ('<div class="solapa-compartir"><span>Comparte esta conversación</span><div>' + enlaces
            + f'<button type="button" class="catalogue-share" data-share-url="{escape(url)}" data-share-title="{escape(nombre)}" '
            f'aria-label="Copiar enlace" title="Copiar enlace">{cadena}</button></div></div>')


def cabecera_seccion(etiqueta='h2'):
    """El rótulo de la sección: lo que se reconoce en todas sus páginas."""
    return (f'<div class="solapa-rotulo"><p class="solapa-rotulo__sobre">Entrevistas</p><{etiqueta} class="solapa-rotulo__nombre">'
            f'<a href="{BASE}">{SECCION}</a></{etiqueta}><p class="solapa-rotulo__lema">{LEMA}</p></div>')


def cuerpo(item, url, canales):
    """El <main> de una entrevista. Bloques fijos; el que no tenga respuesta no se pinta."""
    nombre = item['nombre']
    aviso = ('<p class="solapa-aviso"><strong>Ejemplo de formato.</strong> La persona, su libro y las respuestas son inventados y las fotos son '
             'de archivo (Pexels); sirve para ver cómo quedará tu entrevista.</p>') if item.get('ejemplo') else ''
    portada = (f'<img src="{escape(item["libro_portada"])}" alt="Portada de {escape(item["libro"])}" width="400" height="600" decoding="async">'
               if item.get('libro_portada') else '')
    comprar = _enlace(item['libro_enlace'], item.get('libro_boton', 'Ver el libro'), 'solapa-boton') if item.get('libro_enlace') else ''
    cabecera = (f'<header class="solapa-portada">{cabecera_seccion("p")}<div class="solapa-cabecera"><div class="solapa-cabecera__texto">'
                f'<p class="solapa-etiqueta">Entrevista · {escape(item["profesion"])}</p><h1><span class="solapa-nombre">{escape(nombre)}</span></h1>'
                f'<p class="solapa-frase">«{escape(item["frase"])}»</p>{compartir(url, nombre)}</div>'
                f'<figure class="solapa-retrato"><img src="{escape(item["foto"])}" alt="{escape(nombre)}" width="800" height="1000" decoding="async" '
                'fetchpriority="high"></figure></div></header>')
    libro = (f'<div class="solapa-libro">{portada}<div><p class="solapa-etiqueta">De qué hablamos</p><p class="solapa-libro__titulo">{escape(item["libro"])}</p>'
             f'{_parrafos(item.get("sobre_el_libro", ""))}{comprar}</div></div>')
    entradilla = f'<div class="solapa-entradilla">{_parrafos(item["entradilla"])}</div>' if item.get('entradilla') else ''
    trozo = item.get('trozo') or {}
    cita = f'<blockquote>{escape(trozo["cita"])}</blockquote>' if trozo.get('cita') else ''
    favorito = cita + _parrafos(trozo.get('texto', ''))
    rapidas = ''.join(f'<div><dt>{escape(q["p"])}</dt><dd>{escape(q["r"])}</dd></div>' for q in item.get('rapidas', []))
    lectores = ''.join(f'<div><h3>{t}</h3>{_parrafos(item[k])}</div>' for k, t in (('lectores', 'Se lo daría a…'), ('se_parece', 'Si te gustó…'),
                       ('empezar', 'Por dónde empezar')) if item.get(k))
    estante = ''.join(
        '<li>' + (f'<img src="{escape(x["portada"])}" alt="Portada de {escape(x["titulo"])}" width="300" height="450" loading="lazy" decoding="async">'
                  if x.get('portada') else '')
        + f'<h3>{escape(x["titulo"])}</h3><p class="solapa-estante__autor">{escape(x["autor"])}</p><p>{escape(x["motivo"])}</p>'
        + (_enlace(x['enlace'], 'Ver el libro') if x.get('enlace') else '') + '</li>' for x in item.get('estanteria', []))
    bloques = (('la-chispa', 'El origen', 'La chispa', _parrafos(item.get('chispa', ''))),
               ('trozo-favorito', 'Página marcada', 'Mi trozo favorito', favorito),
               ('conversacion', 'Cara a cara', 'La conversación', _qa(item.get('preguntas', []))),
               ('en-una-linea', 'Sin pensarlo', 'En una línea', f'<dl class="solapa-rapidas">{rapidas}</dl>' if rapidas else ''),
               ('para-quien', 'Para lectores', 'Para quién es', f'<div class="solapa-lectores">{lectores}</div>' if lectores else ''),
               ('cosecha-propia', 'Solo para ti', 'De cosecha propia', _qa(item.get('propias', []), ' solapa-qa--propia')),
               ('estanteria', 'Lee y recomienda', 'Su estantería', f'<ul class="solapa-estante">{estante}</ul>' if estante else ''))
    secciones = ''.join(
        f'<section class="solapa-bloque" id="{ident}"><header><p class="solapa-etiqueta">{n:02d} · {sobre}</p><h2>{titulo}</h2></header>{dentro}</section>'
        for n, (ident, sobre, titulo, dentro) in enumerate((x for x in bloques if x[3]), 1))
    red = lambda nombre_red, href, que: (f'<li><a href="{escape(href)}" target="_blank" rel="noopener"><span class="solapa-red">{_icono(nombre_red)}</span>'
                                         f'<span><strong>{nombre_red}</strong><small>{que}</small></span>{NUEVA_PESTANA}</a></li>')
    lado = ('<aside class="solapa-lado" aria-label="Más en la web">'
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
            f'<div class="solapa-columnas"><article>{libro}{entradilla}{secciones}{compartir(url, nombre)}</article>{lado}</div></main>')
