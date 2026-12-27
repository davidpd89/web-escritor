"""Servicios de Amazon que encajan con un libro concreto: su película o serie en Prime Video, la banda sonora en Amazon
Music, Prime Student en los universitarios y las listas de nacimiento y de boda en las guías de eso (David, 27/12/2026:
«que se asignen a donde haya»).

Solo sale lo comprobado: la película, por título y año (scripts/libros_en_pantalla.py → data/reading-pantalla.json); lo demás,
por la categoría de Amazon o el título del libro. Un libro sin nada propio no lleva bloque.

Lo que paga cada enlace (afiliados.amazon.es/help/operating/promotions, 27/12/2026): 3 € por alta en Prime, Prime Video,
Prime Student o Music Unlimited, 1,50 € por lista de nacimiento, 3,50 € por lista de boda y un 5 % de lo alquilado o
comprado en vídeo y música. El alta solo cuenta desde la página de cada promoción: por eso, además de la película, sale
la prueba de Prime.
"""
from __future__ import annotations

import functools
import json
import re
from datetime import date
from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = 'data/reading-pantalla.json'
AMAZON = 'https://www.amazon.es'
VIGENCIA_DIAS = 60  # «Incluida con Prime» caduca: sin volver a verla en este plazo solo se dice que está en Prime Video
MAX_VIDEOS = 2
EN_PANTALLA = 'en-prime-video'
CON_MUSICA = 'con-banda-sonora'

UNIVERSIDAD = 'Libros universitarios y de estudios superiores'
MUSICA = 'Arte y fotografía > Música'
BEBE = re.compile(r'\bembaraz|\blactancia|\breci[eé]n nacido|\bbebés?\b|\bmamayoga|\bdoula\b|\bcrianza\b', re.I)
BEBE_REGALO = re.compile(r'libros? para bebés|libro de tela|bebé feliz|libro de recuerdos de tu bebé|bienvenido, bebé|de alto contraste', re.I)
# Temas en los que ofrecer una lista de nacimiento haría daño, o que solo comparten la palabra.
BEBE_NO = re.compile(r'duelo|p[eé]rdida|perinatal|aborto|subrogad|\bno maternidad|quedarse embarazada|infertil|fertilidad|prematuro|diabetes'
                     r'|adolescen|separaci[oó]n|ensayos? contra|políticas|derecho|historia', re.I)
FAMILIA = ('Salud, familia y desarrollo personal', 'Libros universitarios y de estudios superiores > Ciencias sociales > Psicología > Psicología evolutiva',
           'Libros universitarios y de estudios superiores > Medicina y ciencias de la salud > Enfermería > Clínica > Maternidad')
BODA = re.compile(r'supervivencia nupcial|(?:organizar?|organizador|agenda|planifica\w*|preparar?|gu[ií]a)\b.{0,30}\bbodas?\b|nuestra boda', re.I)


@functools.lru_cache(maxsize=4)
def _datos(raiz):
    ruta = Path(raiz) / DATOS
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {'obras': {}, 'libros': {}}


def en_pantalla(libro, raiz=RAIZ):
    """{'video': [...], 'musica': [...]} de las obras de este libro, sin repetir título."""
    datos = _datos(str(raiz))
    salida = {'video': [], 'musica': []}
    for obra in datos['libros'].get(libro['id'], ()):
        for clase, vistos in salida.items():
            for pieza in datos['obras'][obra].get(clase, ()):
                if all(pieza['asin'] != v['asin'] for v in vistos):
                    vistos.append(pieza)
    salida['video'].sort(key=lambda v: not v['prime'])  # estable: conserva el orden de libros_en_pantalla.py
    return salida


def _con_prime(video, hoy):
    return video['prime'] and (date.fromisoformat(hoy) - date.fromisoformat(video['visto'])).days <= VIGENCIA_DIAS


def _rutas(libro):
    return [r for r in libro.get('categorias_amazon') or [] if isinstance(r, str)]


def lista_nacimiento(libro):
    titulo = libro['titulo']
    if BEBE_NO.search(titulo):
        return False
    return bool(BEBE_REGALO.search(titulo) or BEBE.search(titulo) and any(r.startswith(FAMILIA) for r in _rutas(libro)))


def lista_boda(libro):
    return bool(BODA.search(libro['titulo'])) and not any('ficción' in r for r in _rutas(libro))


def tokens(libro):
    """[(grupo, valor)] para el filtro del catálogo."""
    hay = en_pantalla(libro)
    return ([('pantalla', EN_PANTALLA)] if hay['video'] else []) + ([('pantalla', CON_MUSICA)] if hay['musica'] else [])


OPCIONES = [(EN_PANTALLA, 'Con película o serie en Prime Video'), (CON_MUSICA, 'Con banda sonora en Amazon Music')]


def _que_es(video):
    return 'Serie' if video['serie'] else 'Película'


def titulo_limpio(titulo):
    return re.sub(r'\s*[-–:,(]*\s*(?:temporada|season)\b.*$', '', titulo, flags=re.I)


def enlaces(libro, tag, hoy):
    """[(título del bloque, [(clase, medición, enlace, nombre, texto, se renueva de pago)])]"""
    if not tag:
        return []
    hay, bloques = en_pantalla(libro), []
    if hay['video']:
        # Dos botones como mucho: la incluida con Prime y su prueba o, si ninguna lo está, hasta dos títulos.
        gratis = _con_prime(hay['video'][0], hoy)
        elegidos, filas = hay['video'][:1 if gratis else MAX_VIDEOS], []
        for v in elegidos:
            nombre = titulo_limpio(v['titulo']) + (f' ({v["anio"]})' if v['anio'] else '')
            filas.append(('video', 'prime-video-obra-ficha', f'{AMAZON}/dp/{v["asin"]}?tag={tag}', nombre,
                          _que_es(v) + (' incluida con Prime' if _con_prime(v, hoy) else ' en Prime Video'), False))
        if gratis:
            filas.append(('prime', 'prime-prueba-obra-ficha', f'{AMAZON}/pruebaprime?tag={tag}', 'Prime', 'Míralo gratis con la prueba', True))
        clases = {_que_es(v) for v in elegidos}
        bloques.append(('La película y la serie del libro' if len(clases) == 2 else 'La serie del libro' if 'Serie' in clases else 'La película del libro', filas))
    if hay['musica']:
        bloques.append(('La banda sonora', [('music', 'amazon-music-obra-ficha', f'{AMAZON}/dp/{hay["musica"][0]["asin"]}?tag={tag}',
                                             'Amazon Music', 'Escucha la banda sonora', False)]))
    elif any(r.startswith(MUSICA) for r in _rutas(libro)):
        bloques.append(('Mientras lees', [('music', 'amazon-music-prueba-ficha', f'{AMAZON}/gp/dmusic/promotions/AmazonMusicUnlimited?tag={tag}',
                                           'Amazon Music Unlimited', 'Pon su música con la prueba gratis', True)]))
    if lista_nacimiento(libro):
        bloques.append(('¿Esperáis un bebé?', [('bebe', 'lista-nacimiento-ficha', f'{AMAZON}/baby-reg/homepage?tag={tag}',
                                               'Lista de nacimiento', 'Créala gratis en Amazon y añade este libro', False)]))
    elif lista_boda(libro):
        bloques.append(('¿Preparas tu boda?', [('boda', 'lista-boda-ficha', f'{AMAZON}/wedding/?tag={tag}',
                                               'Lista de boda', 'Créala gratis en Amazon', False)]))
    elif any(r.startswith(UNIVERSIDAD) for r in _rutas(libro)):
        bloques.append(('¿Estudias en la universidad?', [('student', 'prime-student-ficha', f'{AMAZON}/joinstudent?tag={tag}',
                                                         'Prime Student', 'Envíos rápidos con la prueba gratis', True)]))
    return bloques


def bloque(libro, tag, hoy):
    """HTML de los botones, con el mismo aspecto que los de Kindle Unlimited y Audible."""
    salida = ''
    for cabecera, filas in enlaces(libro, tag, hoy):
        salida += f'<div class="bk-pruebas"><p>{escape(cabecera)}</p>' + ''.join(
            f'<a class="bk-prueba bk-prueba--{clase}" href="{escape(url)}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="{gc}">'
            f'<span><strong>{escape(nombre)}</strong> {escape(texto)}<span class="sr-only"> ('
            + ('suscripción de Amazon que se renueva de pago; ' if renueva else 'en Amazon; ') + 'otra pestaña)</span></span></a>'
            for clase, gc, url, nombre, texto, renueva in filas) + '</div>'
    return salida


def pregunta(libro, titulo, hoy):
    """(pregunta, respuesta) sobre su película o serie, o None."""
    videos = en_pantalla(libro)['video']
    if not videos:
        return None
    clases = {_que_es(v).lower() for v in videos}
    que = 'película o serie' if len(clases) == 2 else clases.pop()
    una = videos[0]
    nombres = [f'«{titulo_limpio(v["titulo"])}» ({v["anio"]})' for v in videos]
    lista = nombres[0] if len(nombres) == 1 else ', '.join(nombres[:-1]) + ' y ' + nombres[-1]
    respuesta = f'Sí. En Prime Video {"está" if len(nombres) == 1 else "están"} {lista}.'
    if _con_prime(una, hoy):
        respuesta += (' Cuando lo comprobamos, ' + ('estaba incluida' if len(nombres) == 1 else f'{nombres[0]} estaba incluida')
                      + ' con la suscripción a Prime; conviene confirmarlo, porque el catálogo cambia.')
    return f'¿Hay {que} de {titulo}?', respuesta
