"""Servicios de Amazon que encajan con un libro concreto: su película o serie en Prime Video, la banda sonora en Amazon
Music, Prime Student en los universitarios y las listas de nacimiento y de boda en las guías de eso (David, 27/12/2026:
«que se asignen a donde haya»). Aquí se decide a quién le toca y se pintan los botones de la ficha, el apartado «En la
pantalla», las casillas del catálogo y el aviso que sale al marcarlas, como el de Kindle.

Solo sale lo comprobado: las adaptaciones, de data/reading-pantalla.json (scripts/libros_en_pantalla.py); lo demás, por la
categoría de Amazon, la edad, el título o la sinopsis. Un libro sin nada propio no lleva bloque.

Lo que paga cada enlace (afiliados.amazon.es/help/operating/promotions, 27/12/2026): 3 € por alta en Prime, Prime Student o
Music Unlimited, 1,50 € por lista de nacimiento, 3,50 € por lista de boda y un 5 % de lo alquilado o comprado en vídeo y
música. El alta solo cuenta desde la página de cada promoción: por eso, además de la película, sale la prueba de Prime.
"""
from __future__ import annotations

import functools
import json
import re
from datetime import date
from html import escape
from pathlib import Path

import obras_pantalla
import orden_sagas

RAIZ = Path(__file__).resolve().parents[1]
AMAZON = 'https://www.amazon.es'
PRIME = AMAZON + '/pruebaprime'
STUDENT = AMAZON + '/joinstudent'
MUSICA_PRUEBA = AMAZON + '/gp/dmusic/promotions/AmazonMusicUnlimited'
LISTA_BEBE = AMAZON + '/baby-reg/homepage'
LISTA_BODA = AMAZON + '/wedding/'
VIGENCIA_DIAS = 60  # «Incluida con Prime» caduca: sin volver a verla en este plazo solo se dice que está en Prime Video
MAX_VIDEOS = 2
A_LA_VISTA = 3  # adaptaciones antes del desplegable
MAX_MUSICA = 3  # bandas sonoras con botón en la página de la obra
EN_PANTALLA, CON_MUSICA, BEBES = 'con-adaptacion', 'con-banda-sonora', 'embarazo-y-bebes'
SERIES = {'Serie', 'Miniserie', 'Serie de animación', 'Anime'}
MASCULINO = {'Telefilme', 'Documental', 'Cortometraje', 'Anime'}

UNIVERSIDAD = 'Libros universitarios y de estudios superiores'
MUSICA = 'Arte y fotografía > Música'
FAMILIA = ('Salud, familia y desarrollo personal', UNIVERSIDAD + ' > Ciencias sociales > Psicología',
           UNIVERSIDAD + ' > Medicina y ciencias de la salud', UNIVERSIDAD + ' > Educación', 'Ciencias, tecnología y medicina')
BEBE = re.compile(r'\bembaraz|\blactancia|\breci[eé]n nacid|\bbebés?\b|\bposparto|\bmatrona|\bdoula\b|\bcrianza\b|\bparto\b', re.I)
BEBE_REGALO = re.compile(r'libros? para bebés|libro de tela|bebé feliz|libro de recuerdos de tu bebé|bienvenido, bebé|de alto contraste', re.I)
BEBE_EDAD = re.compile(r'(?:de )?[01] a [123] años', re.I)
BEBE_MENCIONES = 5  # en la sinopsis, para una guía que no lo dice en el título
# Temas en los que ofrecer una lista de nacimiento haría daño, o que solo comparten la palabra.
BEBE_NO = re.compile(r'duelo|p[eé]rdida|aborto|subrogad|\bno maternidad|quedarse embarazada|infertil|fertilidad|prematuro|depresi'
                     r'|adolescen|separaci[oó]n|ensayos? contra|políticas|derecho|historia|protocolos|antología|aterrador', re.I)
BODA = re.compile(r'supervivencia nupcial|(?:organizar?|organizador|agenda|planifica\w*|preparar?|gu[ií]a)\b.{0,30}\bbodas?\b|nuestra boda', re.I)
FICCION = re.compile('ficción|Romántica|Erótica|Cómics|Infantil|Juvenil|Policíaca|Poesía')


@functools.lru_cache(maxsize=4)
def _datos(raiz):
    return obras_pantalla.leer(raiz)


def en_pantalla(libro, raiz=RAIZ):
    """{'piezas': [...], 'musica': [...], 'saga': nombre o ''}, sin repetir y con lo que se puede ver en Prime Video delante.
    Si el propio libro no se ha adaptado pero su saga sí, salen las de la saga y 'saga' lleva su nombre."""
    datos = _datos(str(raiz))
    suyas = datos['libros'].get(libro['id']) or {}
    piezas, musica = {}, {}
    obras = suyas.get('libro') or suyas.get('saga') or ()
    for obra in obras:
        for p in datos['obras'][obra].get('piezas', ()):
            piezas.setdefault(p['id'], p)
        for m in datos['obras'][obra].get('musica', ()):
            musica.setdefault(m['asin'], m)
    # sorted es estable: dentro de cada grupo queda el orden de libros_en_pantalla.py.
    return {'piezas': sorted(piezas.values(), key=lambda p: (not p.get('asin'), not p.get('prime')))[:8], 'musica': list(musica.values()),
            'saga': '' if suyas.get('libro') or not obras else _nombre_saga(libro) or datos['obras'][obras[0]].get('nombre', '')}


def _nombre_saga(libro):
    nombre = (libro.get('saga_amazon') or {}).get('nombre') or ''
    return nombre and (orden_sagas.nombre_saga(nombre, orden_sagas.textos_de(libro)) or nombre)


def _con_prime(pieza, hoy):
    return bool(pieza.get('prime')) and (date.fromisoformat(hoy) - date.fromisoformat(pieza['visto'])).days <= VIGENCIA_DIAS


def _rutas(libro):
    return [r for r in libro.get('categorias_amazon') or [] if isinstance(r, str)]


def lista_nacimiento(libro):
    """Guías de embarazo, lactancia y crianza (por el título o porque la sinopsis no habla de otra cosa) y libros de 0 a 3 años."""
    titulo, rutas = libro.get('titulo') or '', _rutas(libro)
    if BEBE_NO.search(titulo):
        return False
    if BEBE_REGALO.search(titulo) or any(r.startswith('Infantil') for r in rutas) and BEBE_EDAD.match(libro.get('edad_recomendada') or ''):
        return True
    if not any(r.startswith(FAMILIA) for r in rutas) or any(FICCION.search(r) for r in rutas):
        return False
    sinopsis = libro.get('sinopsis_completa') or ''
    return bool(BEBE.search(titulo)) or len(BEBE.findall(sinopsis)) >= BEBE_MENCIONES and not BEBE_NO.search(sinopsis)


def lista_boda(libro):
    return bool(BODA.search(libro['titulo'])) and not any(FICCION.search(r) for r in _rutas(libro))


def es_universitario(libro):
    return any(r.startswith(UNIVERSIDAD) for r in _rutas(libro))


def tokens(libro):
    """[(grupo, valor)] para los filtros del catálogo."""
    hay = en_pantalla(libro)
    return ([('pantalla', v) for v, si in ((EN_PANTALLA, hay['piezas']),
                                           (CON_MUSICA, hay['musica'])) if si]
            + ([('tema', BEBES)] if lista_nacimiento(libro) else []))


GRUPOS = [('pantalla', 'Película, serie o música', [(EN_PANTALLA, 'Con película o serie'),
                                                   (CON_MUSICA, 'Con banda sonora en Amazon Music')]),
          ('tema', 'Embarazo y bebés', [(BEBES, 'Embarazo, crianza y primeros libros')])]


# (faceta=valor, icono, título, texto, botón, página, medición, servicio, se renueva de pago)
AVISOS = [
    (f'pantalla={EN_PANTALLA}', 'video', '¿Aún no tienes Prime?', 'Muchas están en Prime Video: unas van incluidas con Prime y otras se alquilan o se compran.',
     'Pruébalo gratis', PRIME, 'prime-prueba-vista', 'Amazon Prime', True),
    (f'pantalla={CON_MUSICA}', 'music', '¿Lees con música?', 'Cada uno de estos libros tiene la banda sonora de su película o su serie.',
     'Prueba Amazon Music gratis', MUSICA_PRUEBA, 'amazon-music-prueba-vista', 'Amazon Music Unlimited', True),
    (f'tema={BEBES}', 'bebe', '¿Esperáis un bebé?', 'Haced una lista con lo que os falta, libros incluidos, y compartidla con la familia.',
     'Crea tu lista de nacimiento', LISTA_BEBE, 'lista-nacimiento-vista', 'Amazon, gratis', False),
    ('tipo=universitarios', 'student', '¿Estudias en la universidad?', 'Envíos rápidos y Prime Video a precio de estudiante.',
     'Prueba Prime Student gratis', STUDENT, 'prime-student-vista', 'Prime Student', True),
]


def aviso(atributo, icono, titulo, texto, boton, url, gc, servicio, renueva=False, extra='', visible=False):
    """El aviso que sale encima de los resultados, igual para todos los filtros y para Kindle y Audiolibros: icono, qué es y un
    botón. Que se renueva de pago lo dice el nombre accesible del botón; la afiliación, la línea al pie del listado (David, 27/12: sin
    la línea «Publicidad · Enlace de afiliado…»)."""
    return (f'<div class="catalogue-aviso catalogue-aviso--{icono}" {atributo}{"" if visible else " hidden"}><div><strong>{escape(titulo)}</strong><p>{escape(texto)}</p>{extra}</div>'
            f'<a class="catalogue-aviso__boton" href="{escape(url)}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="{gc}">{escape(boton)}'
            f'<span class="sr-only"> ({escape(servicio)}{", suscripción que se renueva de pago" if renueva else ""}; otra pestaña)</span></a></div>')


def avisos_filtro(tag):
    """Avisos ocultos que reading-catalogue.js enseña al marcar su casilla."""
    return ''.join(aviso(f'data-filter-intro="{filtro}"', icono, titulo, texto, boton, f'{pagina}?tag={tag}', gc, servicio, renueva)
                   for filtro, icono, titulo, texto, boton, pagina, gc, servicio, renueva in AVISOS)


def aviso_vista(vista, tag, visible):
    """El aviso de la vista Películas o Música (clave «faceta:valor»): el mismo texto que da su casilla."""
    _, icono, titulo, texto, boton, pagina, gc, servicio, renueva = next(a for a in AVISOS if a[0] == vista.replace(':', '=', 1))
    return aviso(f'data-format-intro="{vista}"', icono, titulo, texto, boton, f'{pagina}?tag={tag}', gc, servicio, renueva, visible=visible)


def _celda(vista, nombre, texto, url, gc, titulo, mas, tag, ver='', oculta=False):
    """Una fila de pantalla. En su vista el JS lleva la portada, el título y el botón a data-ver-href, y data-obra dice qué se
    va a ver u oír: la portada es la del libro."""
    return (f'<li{" hidden" if oculta else ""} data-cell-format="pantalla" data-cell-view="{vista}"><a class="catalogue-format is-trial" data-gc="{gc}" href="{url}?tag={tag}"'
            f' data-ver-href="{ver or url}?tag={tag}" data-obra="{escape(titulo)}" target="_blank" rel="sponsored nofollow noopener noreferrer">'
            f'<span>{nombre}</span> <strong>{texto}</strong><span class="sr-only"> ({escape(titulo)}, {mas}; otra pestaña)</span></a></li>')


def fila_tarjeta(libro, tag, hoy, ficha=''):
    """Una fila de la tarjeta del catálogo: su película o serie en Prime Video o, si no la hay, su banda sonora. Con las dos,
    la banda sonora va oculta y solo sale en la vista Música. Si su película no está en Prime Video, la fila va oculta, solo
    sale en la vista Películas y lleva a la sección de su ficha (`ficha`): no hay nada que vender."""
    if not tag:
        return ''
    hay, filas = en_pantalla(libro), ''
    video = next((p for p in hay['piezas'] if p.get('asin')), None)
    if video:
        nombre, ver = ('Serie' if video['tipo'] in SERIES else 'Película') + (' de la saga' if hay['saga'] else ''), f'{AMAZON}/dp/{video["asin"]}'
        texto, url, gc, mas = (('Gratis con Prime', PRIME, 'prime-prueba-tarjeta', 'prueba de Amazon Prime que se renueva de pago') if _con_prime(video, hoy)
                               else ('Prime Video', ver, 'prime-video-tarjeta', 'para alquilar o comprar'))
        filas = _celda(f'pantalla:{EN_PANTALLA}', nombre, texto, url, gc, titulo_y_anio(video), mas, tag, ver)
    elif hay['piezas'] and ficha:
        pieza = hay['piezas'][0]
        obra, nombre = escape(titulo_y_anio(pieza)), ('Serie' if pieza['tipo'] in SERIES else 'Película') + (' de la saga' if hay['saga'] else '')
        filas = (f'<li hidden data-cell-format="pantalla" data-cell-view="pantalla:{EN_PANTALLA}"><a class="catalogue-format" href="{ficha}#en-la-pantalla" data-obra="{obra}">'
                 f'<span>{nombre}</span> <strong>Reparto y datos</strong><span class="sr-only"> ({obra})</span></a></li>')
    if hay['musica']:
        disco = hay['musica'][0]
        filas += _celda(f'pantalla:{CON_MUSICA}', 'Banda sonora', 'Amazon Music', f'{AMAZON}/dp/{disco["asin"]}', 'amazon-music-tarjeta',
                        disco['titulo'], 'en Amazon', tag, oculta=bool(video))
    return filas


def titulo_y_anio(pieza):
    return f'{pieza["titulo"]} ({pieza["anio"]})'


def _donde(pieza, hoy):
    if not _con_prime(pieza, hoy):
        return f'{pieza["tipo"]} en Prime Video'
    return pieza['tipo'] + (' incluido' if pieza['tipo'] in MASCULINO else ' incluida') + ' con Prime'


def enlaces(libro, tag, hoy):
    """[(título del bloque, [(clase, medición, enlace, nombre, texto, se renueva de pago)])]"""
    if not tag:
        return []
    hay, bloques = en_pantalla(libro), []
    videos = [p for p in hay['piezas'] if p.get('asin')]
    if videos:
        # Dos botones como mucho: la incluida con Prime y su prueba o, si ninguna lo está, hasta dos títulos.
        gratis = _con_prime(videos[0], hoy)
        elegidos = videos[:1 if gratis else MAX_VIDEOS]
        filas = [('video', 'prime-video-obra-ficha', f'{AMAZON}/dp/{v["asin"]}?tag={tag}', titulo_y_anio(v), _donde(v, hoy), False) for v in elegidos]
        if gratis:
            # Primero el alta, que es lo que necesita quien no tiene Prime, y debajo la película (David, 01/01/2027).
            filas.insert(0, ('prime', 'prime-prueba-obra-ficha', f'{PRIME}?tag={tag}', '¿Aún no tienes Prime?', 'Empieza la prueba gratis', True))
        clases = {v['tipo'] in SERIES for v in elegidos}
        de = ' de la saga' if hay['saga'] else ' del libro'
        cual = 'La película y la serie' if len(clases) == 2 else ('Las series' if clases == {True} else 'Las películas') if len(elegidos) > 1 else 'La serie' if clases == {True} else 'La película'
        bloques.append((cual + de, filas))
    if hay['musica']:
        bloques.append(('La banda sonora', [('music', 'amazon-music-obra-ficha', f'{AMAZON}/dp/{hay["musica"][0]["asin"]}?tag={tag}',
                                             'Amazon Music', 'Escucha la banda sonora', False)]))
    elif any(r.startswith(MUSICA) for r in _rutas(libro)):
        bloques.append(('Mientras lees', [('music', 'amazon-music-prueba-ficha', f'{MUSICA_PRUEBA}?tag={tag}',
                                           'Amazon Music Unlimited', 'Pon su música con la prueba gratis', True)]))
    if lista_nacimiento(libro):
        bloques.append(('¿Esperáis un bebé?', [('bebe', 'lista-nacimiento-ficha', f'{LISTA_BEBE}?tag={tag}',
                                               'Lista de nacimiento', 'Créala gratis en Amazon y añade este libro', False)]))
    elif lista_boda(libro):
        bloques.append(('¿Preparas tu boda?', [('boda', 'lista-boda-ficha', f'{LISTA_BODA}?tag={tag}',
                                               'Lista de boda', 'Créala gratis en Amazon', False)]))
    elif es_universitario(libro):
        bloques.append(('¿Estudias en la universidad?', [('student', 'prime-student-ficha', f'{STUDENT}?tag={tag}',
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


def _lista(nombres):
    return nombres[0] if len(nombres) == 1 else ', '.join(nombres[:-1]) + (' e ' if re.match(r'(?:<[^>]+>)?h?i(?!e)', nombres[-1], re.I) else ' y ') + nombres[-1]


def _duracion(minutos):
    horas, resto = divmod(minutos, 60)
    return (f'{horas} h' if horas else '') + (' ' if horas and resto else '') + (f'{resto} min' if resto else '')


def que_son(piezas):
    """«película», «series», «películas y series»… según lo que haya; '' si no hay nada."""
    series = sum(p['tipo'] in SERIES for p in piezas)
    cine = len(piezas) - series
    if series and cine:
        return 'películas y series'
    return ('serie' if series == 1 else 'series') if series else 'película' if cine == 1 else 'películas' if cine else ''


def titulo_seccion(libro):
    """«Película», «Serie» o «Películas y series»: el nombre de la pestaña; '' si no hay ninguna."""
    return que_son(en_pantalla(libro)['piezas']).capitalize()


def _caratula(pieza, enlace, medicion):
    """La carátula de Prime Video, que lleva a la película; sin ella, un recuadro con la claqueta o la pantalla. Es un segundo
    enlace al mismo sitio que el botón: queda fuera del teclado y de los lectores de pantalla."""
    if not pieza.get('imagen'):
        serie = ' is-serie' if pieza['tipo'] in SERIES else ''
        return f'<span class="bk-pantalla__cartel is-sin-cartel{serie}" aria-hidden="true"></span>'
    imagen = f'<img src="{escape(pieza["imagen"])}" alt="" width="480" height="360" loading="lazy" decoding="async" referrerpolicy="no-referrer">'
    if not enlace:
        return f'<span class="bk-pantalla__cartel" aria-hidden="true">{imagen}</span>'
    return (f'<a class="bk-pantalla__cartel" href="{enlace}" target="_blank" rel="sponsored nofollow noopener noreferrer" '
            f'tabindex="-1" aria-hidden="true" data-gc="{medicion}">{imagen}</a>')


def lista_piezas(piezas, tag, hoy, textos=None, medicion='prime-video-seccion-ficha', a_la_vista=None, gente=None):
    """Una tarjeta por adaptación: qué es, de cuándo, quién la hizo, su texto propio ({id: texto}) y dónde verla. `gente`:
    {(campo, nombre): página} de quienes tienen la suya."""
    fichas, gente = [], gente or {}
    # Si ninguna tiene carátula, los recuadros vacíos solo alargan la página.
    con_cartel = any(p.get('imagen') for p in piezas)

    def nombre(campo, n, papel=''):
        url = gente.get((campo, n))
        return (f'<a href="{url}">{escape(n)}</a>' if url else escape(n)) + (f' ({escape(papel)})' if papel else '')
    for p in piezas:
        papeles = p.get('papeles') or {}
        datos = [(k, _lista([nombre(c, n, papeles.get(n, '') if c == 'reparto' else '') for n in p[c]]))
                 for k, c in (('Dirección', 'direccion'), ('Creación', 'creacion'), ('Reparto', 'reparto'), ('Música', 'musica')) if p.get(c)]
        meta = [*([', '.join(p['pais'])] if p.get('pais') else []), *([_duracion(p['minutos'])] if p.get('minutos') and p['tipo'] not in SERIES else [])]
        boton, enlace = '', f'{AMAZON}/dp/{p["asin"]}?tag={tag}' if p.get('asin') and tag else ''
        if enlace:
            boton = (f'<a class="bk-pantalla__ver" href="{enlace}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="{medicion}">'
                     + f'Ver en Prime Video<span class="sr-only">: {escape(titulo_y_anio(p))} (otra pestaña)</span></a>')
        texto = (textos or {}).get(p['id'])
        gratis = f'<span class="bk-pantalla__prime">Inclui{"do" if p["tipo"] in MASCULINO else "da"} con Prime</span>' if enlace and _con_prime(p, hoy) else ''
        fichas.append(f'<li>{_caratula(p, enlace, medicion) if con_cartel else ""}<p class="bk-pantalla__clase"><span class="bk-pantalla__tipo">{escape(p["tipo"])}</span>{gratis}</p>'
                   f'<h3>{escape(titulo_y_anio(p))}</h3>' + (f'<p class="bk-pantalla__meta">{escape(" · ".join(meta))}</p>' if meta else '')
                   + (f'<p class="bk-pantalla__original">Título original: {escape(p["original"])}</p>' if p.get('original') else '')
                   + (f'<p>{escape(texto)}</p>' if texto else '')
                   + ('<dl>' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in datos) + '</dl>' if datos else '') + boton + '</li>')
    # Nunca un desplegable para una sola.
    vista = a_la_vista if a_la_vista and len(fichas) > a_la_vista + 1 else len(fichas)
    return (f'<ul>{"".join(fichas[:vista])}</ul>'
            + (f'<details><summary>Ver otras {len(fichas) - vista} adaptaciones</summary><ul>{"".join(fichas[vista:])}</ul></details>' if fichas[vista:] else '')
            + (f'<p class="bk-pantalla__alta">¿Aún no tienes Prime? <a href="{PRIME}?tag={tag}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="prime-prueba-seccion">'
               'Prueba Prime gratis<span class="sr-only"> (suscripción de Amazon, de pago al acabar la prueba; otra pestaña)</span></a></p>'
               if tag and any(p.get('asin') and _con_prime(p, hoy) for p in piezas) else ''))


def lista_musica(musica, tag):
    """Botones de las bandas sonoras en Amazon Music, con la etiqueta de afiliado."""
    if not musica or not tag:
        return ''
    return '<div class="bk-pruebas">' + ''.join(
        f'<a class="bk-prueba bk-prueba--music" href="{AMAZON}/dp/{m["asin"]}?tag={tag}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="amazon-music-obra-pagina">'
        f'<span><strong>{escape(m["titulo"])}</strong> Escúchala en Amazon Music<span class="sr-only"> (otra pestaña)</span></span></a>' for m in musica[:MAX_MUSICA]) + '</div>'


def seccion(libro, titulo, tag, hoy, pagina=None, gente=None):
    """Apartado de la ficha con cada adaptación; con `pagina`, el enlace a la de la obra."""
    hay = en_pantalla(libro)
    if not hay['piezas']:
        return ''
    mas = f'<p class="bk-pantalla__mas"><a class="text-action" href="{pagina}">Qué cambia entre el libro y la pantalla</a></p>' if pagina else ''
    return (f'<section class="bk-caja bk-pantalla" aria-labelledby="en-la-pantalla"><h2 id="en-la-pantalla">{escape(hay["saga"] or titulo)} en la pantalla</h2>'
            + lista_piezas(hay['piezas'], tag, hoy, a_la_vista=A_LA_VISTA, gente=gente) + mas + '</section>')


def pregunta(libro, titulo, hoy):
    """(pregunta, respuesta) sobre su película o serie, o None."""
    hay = en_pantalla(libro)
    piezas = hay['piezas']
    if not piezas:
        return None
    clases = {p['tipo'] in SERIES for p in piezas}
    que = 'película o serie' if len(clases) == 2 else 'serie' if clases == {True} else 'película'
    nombres = [f'«{p["titulo"]}» ({p["tipo"].lower()}, {p["anio"]})' for p in piezas[:4]]
    respuesta = f'Sí: {_lista(nombres)}.' + (f' En la ficha hay {len(piezas)} adaptaciones.' if len(piezas) > 4 else '')
    if videos := [p for p in piezas if p.get('asin')]:
        en = [f'«{p["titulo"]}» ({p["anio"]})' for p in videos[:3]]
        respuesta += f' En Prime Video {"está" if len(en) == 1 else "están"} {_lista(en)}.'
        if _con_prime(videos[0], hoy):
            respuesta += f' {en[0]} estaba incluida con Prime cuando lo comprobamos; conviene confirmarlo, porque el catálogo cambia.'
    if hay['saga'] and hay['saga'].casefold() != titulo.casefold():
        return f'¿Hay {que} de la saga «{hay["saga"]}»?', respuesta
    return f'¿Hay {que} de {titulo}?', respuesta
