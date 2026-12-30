"""Qué libro va a qué canal de Telegram y Discord, y los canales de formato (Kindle y audiolibros).

Los canales temáticos siguen la categoría que enseña la web (David, 25/12/2026): cada grupo de data/communities.json
declara en `rutas` los tipos de libro y géneros de config/generos-jerarquia.json que acoge («novela/terror», «cocina») y
el libro sale en el canal de su categoría principal, la misma de su ficha (`amazon_rutas_catalogo.ordenar`). Antes se
usaban las categorías antiguas: en 60 días, 411 de 7.640 libros no salían en ningún canal temático y 24 de los 54 de
cocina iban a «Arte, cine y ocio».

Aquí no hay red ni secretos: solo reglas y textos. Lo usan `reading_telegram.py` (ciclo diario) y `telegram_kindle.py`
(selección local de los Kindle gratuitos, que viaja como parámetro del workflow).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from html import escape
from urllib.parse import quote_plus, urlsplit

import amazon_rutas_catalogo
import coherencia_clasificacion
import generos_jerarquia
from portada_provisional import TITULO_PROVISIONAL  # noqa: F401 (la usa Telegram)
from pruebas_amazon import KINDLE_UNLIMITED_TRIAL, audible_trial_url

INFANTIL = 'infantil-y-juvenil'
ASIN = re.compile(r'[A-Z0-9]{10}')
FORMATOS = ('kindle', 'audiolibros')

# Audiolibros: el de un libro reciente suele aparecer en Amazon días o semanas después del papel.
AUDIO_DIAS = 45
AUDIO_FRESCO = 6  # días desde la última comprobación del formato en Amazon
# Los canales de ofertas con más público en español (159.000, 22.900 y 15.100 suscriptores el 25/12/2026) publican uno o
# pocos libros al día: lo que no cabe hoy sale mañana, no se pierde.
AUDIO_AL_DIA = 5
KINDLE_MAXIMO = 6  # por envío; el selector local manda menos


# Categoría de la web → canal ---------------------------------------------------------------------------------------
def rutas_por_libro(datos, libros, libro_categorias, veredictos=None, opiniones=None):
    """{id: [claves de su categoría principal a la menos]}; cada clave es (tipo, género, subgénero) con los slugs de la
    web. Mismas reglas que build-reading-catalogue.amazon_routes, también la coherencia (ADR 0013); Infantil y juvenil se queda en dos: infantil y
    juvenil, según el tramo de edad del libro."""
    jer = generos_jerarquia.Jerarquia()
    datos = coherencia_clasificacion.datos_del_catalogo(libros, libro_categorias, veredictos, opiniones, datos)
    nombres = datos['nombres']['tipo']
    valores = []
    for texto in datos['rutas']:
        tipo, gen, _sub, grande = ([x for x in p.split(',') if x] for p in texto.split('|'))
        valores.append({'grande': grande, 'tipo': tipo, 'gen': gen})
    salida = {}
    for b in libros:
        propias = [valores[i] for i in datos['libros'].get(b['id'], ()) if valores[i]['grande']]
        if any(v['grande'][0] == INFANTIL for v in propias):
            # El tramo de edad va antes de ordenar, como en la web: «edad sin indicar» es un cajón y queda detrás.
            edad = b.get('edad_recomendada') or jer.edad_de_texto(b) or jer.edad_de_coleccion(b)
            propias = [{**v, 'tipo': [jer.banda_edad(edad, nombres.get((v['tipo'] or [''])[0], ''))]}
                       if v['grande'][0] == INFANTIL else v for v in propias]
        salida[b['id']] = claves_de(amazon_rutas_catalogo.ordenar(propias, datos['principal'].get(b['id'], '')))
    return salida


def claves_de(ordenadas):
    """Rutas ya ordenadas ({grande, tipo, gen}, también las del builder) → claves (tipo, género, subgénero)."""
    claves = []
    for v in ordenadas:
        grande, tipo, gen = (v[k][0] if v[k] else '' for k in ('grande', 'tipo', 'gen'))
        if grande == INFANTIL:
            tipo = 'juvenil' if tipo == 'edad-juvenil' else 'infantil'
        if (grande, tipo, gen) not in claves:
            claves.append((grande, tipo, gen))
    return claves


TITULOS = json.loads((amazon_rutas_catalogo.ROOT / 'config' / 'categorias-amazon-seo.json').read_text(encoding='utf-8'))['titulos']
SOLO_TIPO = ('comic-y-manga', 'infantil-y-juvenil', 'poesia', 'teatro', 'cocina')
EMOJI = {
    'novela/misterio-y-thriller': '🕵️', 'novela/romantica-y-erotica': '💘', 'novela/fantasia': '🐉', 'novela/ciencia-ficcion': '🚀',
    'novela/historica': '🏰', 'novela/terror': '👻', 'novela/accion-y-aventura': '🧭', 'novela/humor': '😂', 'novela/lgbtq': '🏳️‍🌈',
    'novela': '📖', 'poesia': '🪶', 'teatro': '🎭', 'comic-y-manga': '🦸', 'infantil-y-juvenil': '🧸', 'infantil-y-juvenil/juvenil': '🎒',
    'historia-y-ensayo': '🧠', 'historia-y-ensayo/historia': '🏛️', 'historia-y-ensayo/arte-y-fotografia': '🎨',
    'historia-y-ensayo/biografias-y-memorias': '🪪', 'historia-y-ensayo/ciencia-y-tecnologia': '🔬', 'historia-y-ensayo/politica': '🗳️',
    'historia-y-ensayo/religion': '🕊️', 'salud-y-crecimiento': '🌱', 'salud-y-crecimiento/bienestar-y-vida-sana': '🥗',
    'salud-y-crecimiento/familia-y-relaciones': '👨‍👩‍👧', 'cocina': '🍳', 'ocio-y-viajes': '🎲', 'ocio-y-viajes/deportes': '⚽',
    'ocio-y-viajes/viajes': '✈️', 'estudio-y-trabajo': '📘', 'estudio-y-trabajo/economia-y-empresa': '💼',
    'estudio-y-trabajo/derecho': '⚖️', 'estudio-y-trabajo/informatica': '💻', 'ocio-y-viajes/videojuegos': '🎮',
}
# Amazon las guarda en Informática; para quien lee son videojuegos, y salen en el canal de ocio.
VIDEOJUEGOS = 'guias-de-videojuegos-y-juegos-para-pc'


def clave_genero(ruta):
    """«novela/terror» o, en los tipos que ya son un género para quien lee, «cocina»."""
    if not ruta:
        return ''
    if ruta[0] == INFANTIL and ruta[1] == 'juvenil':
        return f'{INFANTIL}/juvenil'
    if ruta[2] == VIDEOJUEGOS:
        return 'ocio-y-viajes/videojuegos'
    return ruta[0] if ruta[0] in SOLO_TIPO or not ruta[1] else f'{ruta[0]}/{ruta[1]}'


def nombre_genero(ruta, datos):
    """Nombre de la categoría como lo escribe la web en sus páginas («Novela histórica», «Cocina»)."""
    clave = clave_genero(ruta)
    if not clave:
        return ''
    if clave == f'{INFANTIL}/juvenil':
        return 'Juvenil'
    if clave == INFANTIL:
        return 'Infantil'
    if clave == 'ocio-y-viajes/videojuegos':
        return 'Videojuegos'
    tipo, _, genero = clave.partition('/')
    return TITULOS.get(clave) or (datos['nombres']['tipo'].get(genero) if genero else dict(map(tuple, datos['grandes'])).get(tipo)) or ''


def con_genero_web(libro, datos, canales=(), nombres=None):
    """El libro del publicador con su género: encabezados del resumen, carteles y ficha. Con `canales` (los temáticos), el
    rótulo es el de la web, salvo que el bot haya corregido el canal: entonces, el género propio que lo lleva a él
    (`nombres`: {id: nombre}), porque un manga en «Cómic» no puede decir «Arte y fotografía»."""
    casa = canal_de(libro, canales) if canales else None
    rutas = list(libro.get('rutas') or ())
    if casa and casa is not canal_de_amazon(libro, canales):
        propio = next((g for g in generos_de(libro)[0]
                       if not g.startswith('tema-') and g in (casa.get('categories') or ()) and g in (nombres or {})), None)
        if propio:
            return {**libro, 'genre_id': propio, 'genres': [nombres[propio]]}
        if f'{INFANTIL}/juvenil' in (casa.get('rutas') or ()):  # Amazon lo tiene en el tramo infantil y el veredicto, no
            return {**libro, 'genre_id': f'{INFANTIL}/juvenil', 'genres': ['Juvenil']}
        rutas = [r for r in rutas if next((c for k in _claves(r) for c in canales if k in (c.get('rutas') or ())), None) is casa] or rutas
    ruta = (rutas or [None])[0]
    if nombre := nombre_genero(ruta, datos):
        return {**libro, 'genre_id': clave_genero(ruta), 'genres': [nombre]}
    return libro


def emoji(clave):
    return EMOJI.get(clave) or EMOJI.get(clave.partition('/')[0])


def _claves(ruta):
    """De la más concreta a la menos: tipo/género/subgénero, tipo/género, tipo."""
    partes = [p for p in ruta if p] if ruta[1] else [ruta[0]]
    return ['/'.join(partes[:n]) for n in range(len(partes), 0, -1)]


# Manda la categoría de Amazon, la misma que enseña la web (David, 27/12/2026: «si está así en Amazon, no pasa nada»). El
# bot solo la corrige cuando salta a la vista, con los géneros que el libro ya trae: ni consultas a una IA ni revisión del
# catálogo. Cada corrección queda anotada en el resumen del envío (`nota_de`).
COMIC = 'comic-y-novela-grafica'
MANUALES = {'manuales-y-formacion', 'guias-y-referencia'}
FICCION = {'misterio-y-thriller', 'misterio', 'romance', 'romantasy', 'fantasia', 'fantasia-oscura', 'terror', 'ciencia-ficcion',
           'novela-historica', 'aventuras', 'humor'}
NOVELESCOS = FICCION | {'narrativa', 'relatos', 'clasicos'}
# Cajones de Amazon: no dicen de qué va el libro, así que el género propio los concreta sin contradecirlos.
CAJONES = {('novela', ''), ('novela', 'contemporanea-y-literaria'), ('estudio-y-trabajo', 'universitarios'), ('estudio-y-trabajo', 'consulta')}
CUADERNO_PRIMARIA = re.compile(r'\b(?:[1-6]\.?\s?[ºo°]\.?\s*(?:de\s+)?|educaci[oó]n\s+)primaria\b', re.I)
# Secundaria, certificados de profesionalidad, unidades formativas y temarios son de estudio.
CURSO = re.compile(r'\b(?i:[1-4]\.?\s?[ºo°]\.?\s*(?:de\s+)?eso|bachillerato|selectividad|evau|ebau|temarios?|oposiciones)\b'
                   r'|\b(?:[A-Z]{3}_[A-Z]_\w+|[A-Z]{4}\d{4}|[UM]F\d{4})\b')
VIDEOJUEGO = re.compile(r'\bvideojuegos?\b', re.I)
# La colección que el sello escribe en el título: «(Novela negra)», «(DARK ROMANCE)», «(Manga Shonen)».
COLECCION = (
    (coherencia_clasificacion.COLECCION_COMIC, COMIC),
    (re.compile(r'\((?:[^)]*\b)?(?:thriller|novela negra|crimen y misterio|novela de intriga)\b[^)]*\)', re.I), 'misterio-y-thriller'),
    (re.compile(r'\([^)]*\b(?:romance|novela rom[aá]ntica)\b[^)]*\)', re.I), 'romance'),
    (re.compile(r'\((?:novela |n\. ?)hist[oó]rica\)', re.I), 'novela-historica'),
    (re.compile(r'\(teatro\)', re.I), 'teatro'),
)


def generos_de(libro):
    """(géneros propios del libro, revisado). Con veredicto (`gen`, `pub`), los suyos y en su orden: el primero es el
    principal. Sin él, los del catálogo, los genéricos detrás de los concretos."""
    veredicto = libro.get('veredicto') or {}
    if veredicto.get('gen'):
        generos = [g for g in veredicto['gen'] if g != 'infantil']
        if veredicto.get('pub') == 'i':
            return ['infantil', *generos], True
        return sorted(generos, key=lambda g: g in MANUALES), True
    genericos = {'ensayo', 'filosofia', 'narrativa', 'relatos', *MANUALES}
    return sorted(libro.get('categories') or (), key=lambda c: (c.startswith('tema-'), c in genericos)), False


def canal_de_amazon(libro, canales):
    """El canal de la categoría principal de la web; si no tiene canal, el de la siguiente."""
    por_ruta = {}
    for c in canales:
        for r in c.get('rutas') or ():
            por_ruta.setdefault(r, c)
    return next((por_ruta[k] for r in libro.get('rutas') or () if r for k in _claves(r) if k in por_ruta), None)


def _correccion(libro):
    """Géneros propios que sustituyen a la categoría de Amazon, o () si no hay nada evidente que corregir."""
    ruta = next(iter(libro.get('rutas') or ()), None)
    titulo = libro.get('title') or ''
    propios, revisado = generos_de(libro)
    generos = [g for g in propios if not g.startswith('tema-')]
    if not ruta:
        return propios
    novela, menores = ruta[0] == 'novela', ruta[0] == INFANTIL
    coleccion = next((g for patron, g in COLECCION if patron.search(titulo)), '')
    # Público y formato: no admiten matices.
    if 'infantil' in propios or CUADERNO_PRIMARIA.search(titulo) and not novela:
        return ('infantil',)
    if COMIC in (*generos, coleccion) or not revisado and ruta[2] == COMIC:
        return (COMIC,)
    if CURSO.search(titulo) and not (novela or menores or set(generos) & FICCION):
        return ('manuales-y-formacion',)
    if VIDEOJUEGO.search(titulo) and not (novela or menores):
        return ('ocio-y-aficiones',)
    if coleccion == 'teatro' or 'teatro' in generos and (novela or generos[0] == 'teatro'):
        return ('teatro',)
    if generos[:1] == ['poesia'] and (revisado or novela):
        return ('poesia',)
    if menores and revisado:
        publico = libro['veredicto'].get('pub')
        return ('juvenil',) if publico == 'j' else generos if publico == 'a' else ()
    # Un cajón de Amazon se concreta con el género propio.
    if ruta[:2] in CAJONES:
        if novela:
            concretos = [g for g in (coleccion, *generos) if g in FICCION]
        else:
            concretos = [] if not revisado and MANUALES & set(generos) and set(generos) <= MANUALES | {'ensayo'} else \
                [g for g in generos if g not in MANUALES]
        if concretos:
            return concretos
    # Una novela en una categoría de no ficción, o al revés: solo si está revisado.
    if revisado and generos and not menores and ruta[0] not in ('comic-y-manga', 'poesia', 'teatro') and not set(generos) <= MANUALES:
        if novela != (generos[0] in NOVELESCOS):
            return generos
    return ()


def canal_de(libro, canales):
    """El canal temático (dict) de un libro, o None. `canales`: los temáticos de una plataforma."""
    libro = {**libro, 'rutas': [tuple(r) for r in libro.get('rutas') or () if r]}
    corregido = next((c for g in _correccion(libro) for c in canales if g in (c.get('categories') or ())), None)
    return corregido or canal_de_amazon(libro, canales) or next(
        (c for g in generos_de(libro)[0] for c in canales if g in (c.get('categories') or ())), None)


def nota_de(libro, canales):
    """«Amazon lo tiene en X; publicado en Y» si el bot ha corregido la categoría; '' si la ha respetado."""
    amazon, casa = canal_de_amazon(libro, canales), canal_de(libro, canales)
    if not amazon or not casa or amazon is casa:
        return ''
    return f'{libro.get("title")}: Amazon lo tiene en «{amazon.get("name")}»; publicado en «{casa.get("name")}»'


# Audiolibros -------------------------------------------------------------------------------------------------------
def audiolibros(libros, hoy, genero, asin_de, rutas=None):
    """Candidatos a audiolibro del día: libros de los últimos AUDIO_DIAS días, del más reciente al más antiguo. El dato
    del catálogo no basta (27/12/2026: de cinco publicados, uno ya no existía y otro era la edición francesa): el selector
    local abre la ficha de cada uno. `genero` es función del libro y `asin_de`, de un enlace: así los builders, que
    también importan este módulo, no arrastran reading_amazon_market."""
    desde = (hoy - timedelta(days=AUDIO_DIAS)).isoformat()
    fresco = (hoy - timedelta(days=AUDIO_FRESCO)).isoformat()
    vistos, out = set(), []
    for b in sorted(libros, key=lambda b: str(b.get('fecha_publicacion') or ''), reverse=True):
        publicado = str(b.get('fecha_publicacion') or '')
        if len(publicado) != 10 or not desde <= publicado <= hoy.isoformat() or not b.get('titulo') or not b.get('autores'):
            continue
        if any('erotica' in r for r in (rutas or {}).get(b.get('id')) or ()):
            continue  # canal público y sin filtro de edad
        if any(r[0] == 'comic-y-manga' for r in ((rutas or {}).get(b.get('id')) or ())[:1]):
            continue  # un cómic no se narra: el audio es de la obra original (Adam Smith salió como cómic, 29/12)
        for o in b.get('formatos_compra') or []:
            asin = asin_de(o.get('url') or '')
            if (o.get('formato') != 'audiolibro' or not asin or asin in vistos
                    or str(o.get('fecha_verificacion') or '') < fresco):
                continue
            vistos.add(asin)
            out.append({
                'asin': asin, 'titulo': b['titulo'], 'autor': ', '.join(b['autores']),
                'narradores': ', '.join(b.get('narradores') or []), 'genero': genero(b), 'sinopsis': b.get('sinopsis_breve') or '',
            })
            break
    return out


def leer_audiolibros(texto, hoy, tag):
    """Los audiolibros de la selección de `telegram_kindle.py`, comprobados en su ficha de Amazon minutos antes."""
    datos = json.loads(texto)
    if datos.get('fecha') != hoy.isoformat():
        raise ValueError('La selección de audiolibros no es de hoy')
    out = []
    for b in (datos.get('audiolibros') or [])[:AUDIO_AL_DIA]:
        asin, portada = b['asin'], b.get('portada') or ''
        if not ASIN.fullmatch(asin) or not str(b['titulo']).strip() or not str(b['autor']).strip():
            raise ValueError('Audiolibro mal formado')
        if portada and (urlsplit(portada).scheme, urlsplit(portada).hostname) != ('https', 'm.media-amazon.com'):
            raise ValueError('Portada de audiolibro fuera de Amazon')
        ficha = f'https://www.amazon.es/dp/{asin}'
        out.append({
            'asin': f'audio-{asin}', 'product': asin, 'title': str(b['titulo']), 'author': str(b['autor']),
            'narrators': str(b.get('narradores') or ''), 'genre': str(b.get('genero') or ''), 'synopsis': str(b.get('sinopsis') or ''),
            'cover_url': portada or None, 'url': f'{ficha}?tag={quote_plus(tag)}', 'trial_url': audible_trial_url({'url': ficha}, tag),
            'release_date': hoy.isoformat(),
        })
    return out


# En cada mensaje, primero el alta en la prueba y después el libro (David, 25/12): son dos enlaces de afiliado distintos
# y pagan por separado, el alta de quien aún no tiene el servicio y la compra de quien ya lo tiene.
def texto_audiolibro(b, _euros, acortar):
    """Sin precio: el del catálogo puede tener días (25/12: 17,61 € nuestro, 13,32 € en Amazon) y aquí manda la prueba."""
    datos = [x for x in (escape(b['genre']) if b.get('genre') else '',
                         f'🎙️ Narra {escape(acortar(b["narrators"], 100))}' if b.get('narrators') else '') if x]
    return ('🎧 #Audiolibros #publicidad\n\n'
            f'<b>{escape(acortar(b["title"], 200))}</b>\n✍️ {escape(acortar(b["author"], 150))}\n'
            + (' · '.join(datos) + '\n' if datos else '')
            + (f'\n{escape(acortar(b["synopsis"], 300))}\n' if b.get('synopsis') else '')
            + f'\n🎁 ¿Aún no tienes Audible? <a href="{escape(b["trial_url"], quote=True)}">Activa aquí la prueba gratis</a>'
            + f'\n🎧 ¿Ya lo tienes? <a href="{escape(b["url"], quote=True)}">Escucha este audiolibro</a>')


# Kindle ------------------------------------------------------------------------------------------------------------
def leer_kindle(texto, hoy, tag):
    """Valida la selección que manda `telegram_kindle.py` como parámetro del workflow y la convierte en envíos.
    Una selección mal formada o de otro día no se publica: un precio de ayer ya no vale."""
    datos = json.loads(texto)
    if datos.get('fecha') != hoy.isoformat():
        raise ValueError('La selección de Kindle no es de hoy')
    prueba = str(datos.get('prueba') or '')
    if prueba and not re.fullmatch(r'[1-9]\d? (?:días|mes|meses)', prueba):
        raise ValueError('Duración de la prueba mal formada')
    out = []
    for b in datos['libros'][:KINDLE_MAXIMO]:
        asin, portada = b['asin'], b.get('portada') or ''
        if not ASIN.fullmatch(asin) or not str(b['titulo']).strip() or not isinstance(b['precio_centimos'], int):
            raise ValueError('Libro de Kindle mal formado')
        if portada and (urlsplit(portada).scheme, urlsplit(portada).hostname) != ('https', 'm.media-amazon.com'):
            raise ValueError('Portada de Kindle fuera de Amazon')
        out.append({
            'asin': f'kindle-{asin}', 'product': asin, 'title': str(b['titulo']), 'author': str(b.get('autor') or ''),
            'synopsis': str(b.get('sinopsis') or ''), 'price_cents': b['precio_centimos'],
            'before_cents': int(b.get('antes_centimos') or 0), 'genre': str(b.get('genero') or ''),
            'rating': str(b.get('nota') or ''), 'cover_url': portada or None, 'release_date': hoy.isoformat(),
            'url': f'https://www.amazon.es/dp/{asin}?tag={quote_plus(tag)}',
            'trial_url': f'{KINDLE_UNLIMITED_TRIAL}?tag={quote_plus(tag)}', 'prueba': prueba,
        })
    return out


def texto_kindle(b, euros, acortar):
    """Sin coletilla de precio comprobado ni de renovación (David, 27/12/2026): acaba en los dos enlaces."""
    gratis = b['price_cents'] == 0
    precio = ('🎁 <b>GRATIS</b> en Kindle' if gratis else f'💶 <b>{euros(b["price_cents"])}</b> en Kindle')
    if b['before_cents'] > b['price_cents']:
        precio += f' (antes {euros(b["before_cents"])})'
    datos = [x for x in (escape(b['genre']), f'⭐ {escape(b["rating"])}' if b['rating'] else '') if x]
    return (('📱 #KindleGratis' if gratis else '📱 #OfertasKindle') + ' #publicidad\n\n'
            f'<b>{escape(acortar(b["title"], 200))}</b>\n✍️ {escape(acortar(b["author"], 150))}\n{precio}\n'
            + (' · '.join(datos) + '\n' if datos else '')
            + (f'\n{escape(acortar(b["synopsis"], 300))}\n' if b.get('synopsis') else '')
            + f'\n🎁 ¿Aún no tienes Kindle+ (antes Kindle Unlimited)? <a href="{escape(b["trial_url"], quote=True)}">Activa aquí la prueba gratis{" de " + b["prueba"] if b["prueba"] else ""}</a>'
            + f'\n👉 <a href="{escape(b["url"], quote=True)}">{"Descarga este libro gratis" if gratis else "Compra este libro rebajado"}</a> (no necesitas suscripción)')


# Avisos de una sola vez --------------------------------------------------------------------------------------------
def anuncios(comunidades, hoy):
    """Avisos vigentes de data/communities.json (`anuncios`: id, desde, hasta, titulo, grupos y, si lo leen otros canales, destinos). Cada canal lo publica una
    vez, con los enlaces de los grupos que ya tienen invitación; sin ninguno, no hay aviso."""
    grupos = {g['id']: g for g in comunidades.get('groups', []) if isinstance(g, dict)}
    out = []
    for a in comunidades.get('anuncios') or ():
        if not date.fromisoformat(a['desde']) <= hoy <= date.fromisoformat(a['hasta']):
            continue
        con_enlace = [g for i in a['grupos'] if (g := grupos.get(i)) and g.get('invite')]
        if not con_enlace:
            continue
        lineas = [f'{escape(g.get("emoji", "👉"))} <a href="{escape(g["invite"], quote=True)}">{escape(g["name"])}</a>: '
                  f'{escape(g["description"])}' for g in con_enlace]
        out.append({'asin': f'anuncio-{a["id"]}', 'digest': True, 'release_date': hoy.isoformat(), 'ids': set(a.get('destinos') or a['grupos']),
                    'text': f'🆕 <b>{escape(a["titulo"])}</b>\n\n' + '\n\n'.join(lineas)})
    return out
