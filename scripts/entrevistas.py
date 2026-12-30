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
SECCION = 'La otra solapa'  # nombre de la sección (30/12): la solapa cuenta lo oficial; aquí, lo que no cabe en ella
CSS = '<link rel="stylesheet" href="/assets/entrevista.css?v=1">'
MAX_FRASE = 15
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


def _enlace(href, text, cls='text-action'):
    externo = href.startswith('http')
    rel = ' target="_blank" rel="sponsored nofollow noopener noreferrer"' if externo else ''
    return f'<a class="{cls}" href="{escape(href)}"{rel}>{escape(text)}{" ↗" if externo else ""}</a>'


def _qa(preguntas, numerar=False):
    out = []
    for n, q in enumerate(preguntas, 1):
        figura = ''
        if q.get('imagen'):
            pie = f'<figcaption>{escape(q["pie"])}</figcaption>' if q.get('pie') else ''
            figura = (f'<figure class="solapa-figura"><img src="{escape(q["imagen"])}" alt="{escape(q.get("alt", ""))}" '
                      f'width="600" height="800" loading="lazy" decoding="async">{pie}</figure>')
        numero = f'<span class="solapa-num">{n}.</span> ' if numerar else ''
        out.append(f'<div class="solapa-qa">{figura}<h3>{numero}{escape(q["p"])}</h3>{_parrafos(q["r"])}</div>')
    return ''.join(out)


def _bloque(ident, titulo, cuerpo_bloque):
    return f'<section class="solapa-bloque" id="{ident}"><h2>{escape(titulo)}</h2>{cuerpo_bloque}</section>' if cuerpo_bloque else ''


def compartir(url, nombre):
    """Enlaces de compartir sin JS de terceros; el último botón usa reading-catalogue.js (compartir o copiar)."""
    texto = quote(f'{SECCION}: entrevista a {nombre}')
    u = quote(url, safe='')
    redes = (('WhatsApp', f'https://wa.me/?text={texto}%20{u}'), ('Telegram', f'https://t.me/share/url?url={u}&text={texto}'),
             ('X', f'https://x.com/intent/post?text={texto}&url={u}'), ('Facebook', f'https://www.facebook.com/sharer/sharer.php?u={u}'),
             ('LinkedIn', f'https://www.linkedin.com/sharing/share-offsite/?url={u}'))
    enlaces = ''.join(f'<a href="{escape(h)}" target="_blank" rel="nofollow noopener noreferrer">{t}</a>' for t, h in redes)
    return ('<div class="solapa-compartir"><span>Compartir</span>' + enlaces
            + f'<button type="button" class="catalogue-share" data-share-url="{escape(url)}" data-share-title="{escape(nombre)}">Copiar enlace</button></div>')


def cuerpo(item, url, canales):
    """El <main> de una entrevista. Bloques fijos; el que no tenga respuesta no se pinta."""
    nombre = item['nombre']
    aviso = ('<p class="solapa-aviso"><strong>Ejemplo de formato.</strong> La persona, su libro y las respuestas son inventados; '
             'sirve para ver cómo quedará tu entrevista.</p>') if item.get('ejemplo') else ''
    portada = (f'<img src="{escape(item["libro_portada"])}" alt="Portada de {escape(item["libro"])}" width="400" height="600" decoding="async">'
               if item.get('libro_portada') else '')
    comprar = _enlace(item['libro_enlace'], item.get('libro_boton', 'Ver el libro'), 'catalogue-buy-link') if item.get('libro_enlace') else ''
    cabecera = (f'<header class="solapa-cabecera"><img class="solapa-foto" src="{escape(item["foto"])}" alt="{escape(nombre)}" width="600" height="600" decoding="async">'
                f'<div><p class="eyebrow"><a href="{BASE}">{SECCION}</a> · {escape(item["profesion"])}</p><h1>{escape(nombre)}</h1>'
                f'<p class="solapa-frase">«{escape(item["frase"])}»</p>{compartir(url, nombre)}</div></header>')
    libro = (f'<div class="solapa-libro">{portada}<div><p class="eyebrow">De qué hablamos</p><p class="solapa-libro__titulo">{escape(item["libro"])}</p>'
             f'{_parrafos(item.get("sobre_el_libro", ""))}{comprar}</div></div>')
    trozo = item.get('trozo') or {}
    cita = f'<blockquote>{escape(trozo["cita"])}</blockquote>' if trozo.get('cita') else ''
    favorito = cita + _parrafos(trozo['texto']) if trozo.get('texto') else ''
    rapidas = ''.join(f'<div><dt>{escape(q["p"])}</dt><dd>{escape(q["r"])}</dd></div>' for q in item.get('rapidas', []))
    lectores = ''.join(f'<div><h3>{t}</h3>{_parrafos(item[k])}</div>' for k, t in (('lectores', 'Se lo daría a…'), ('se_parece', 'Si te gustó…'),
                       ('empezar', 'Por dónde empezar')) if item.get(k))
    estante = ''.join(f'<li><h3>{escape(x["titulo"])}</h3><p class="catalogue-author">{escape(x["autor"])}</p><p>{escape(x["motivo"])}</p>'
                      + (_enlace(x['enlace'], 'Ver el libro') if x.get('enlace') else '') + '</li>' for x in item.get('estanteria', []))
    articulo = (libro + _parrafos(item.get('entradilla', ''))
                + _bloque('la-chispa', 'La chispa', _parrafos(item.get('chispa', '')))
                + _bloque('trozo-favorito', 'Mi trozo favorito', favorito)
                + _bloque('conversacion', 'La conversación', _qa(item.get('preguntas', []), numerar=True))
                + _bloque('en-una-linea', 'En una línea', f'<dl class="solapa-rapidas">{rapidas}</dl>' if rapidas else '')
                + _bloque('para-quien', 'Para quién es', f'<div class="solapa-lectores">{lectores}</div>' if lectores else '')
                + _bloque('cosecha-propia', 'De cosecha propia', _qa(item.get('propias', [])))
                + _bloque('estanteria', 'Su estantería', f'<ul class="solapa-estante">{estante}</ul>' if estante else ''))
    lado = ('<aside class="solapa-lado" aria-label="Más en la web">'
            '<div><h2>¿Escribes, traduces, ilustras o narras?</h2><p>Cuéntame tu historia.</p>'
            '<a class="catalogue-buy-link" href="/prensa#contacto" data-email-reveal data-email-subject="Entrevista">Quiero salir aquí</a></div>'
            '<div><h2>Ofertas y novedades</h2><ul>'
            f'<li><a href="{escape(canales["whatsapp"])}" target="_blank" rel="noopener">Canal de WhatsApp</a></li>'
            f'<li><a href="{escape(canales["telegram"])}" target="_blank" rel="noopener">Telegram</a></li>'
            f'<li><a href="{escape(canales["discord"])}" target="_blank" rel="noopener">Discord</a></li></ul></div>'
            '<div><h2>Sigue leyendo</h2><ul><li><a href="/recomendaciones/">Catálogo de libros</a></li><li><a href="/recomendaciones/autores/">Autores</a></li>'
            f'<li><a href="{BASE}">Más entrevistas</a></li><li><a href="/comunidad/">Comunidad</a></li></ul></div></aside>')
    return (f'<main id="contenido" tabindex="-1" class="v1-main reading-catalogue solapa" data-family="recomendaciones">{aviso}{cabecera}'
            f'<div class="solapa-columnas"><article>{articulo}{compartir(url, nombre)}</article>{lado}</div></main>')
