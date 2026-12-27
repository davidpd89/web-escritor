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
def rutas_por_libro(datos, libros, libro_categorias):
    """{id: [claves de su categoría principal a la menos]}; cada clave es (tipo, género, subgénero) con los slugs de la
    web. Mismas reglas que build-reading-catalogue.amazon_routes; Infantil y juvenil se queda en dos: infantil y
    juvenil, según el tramo de edad del libro."""
    jer = generos_jerarquia.Jerarquia()
    generos = {}
    for r in libro_categorias:
        generos.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    datos = amazon_rutas_catalogo.aplicar_migas(
        datos, {b['id']: b['categorias_amazon'] for b in libros if b.get('categorias_amazon')})
    datos = amazon_rutas_catalogo.aplicar_equivalencias(datos, generos)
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
        salida[b['id']] = claves_de(amazon_rutas_catalogo.ordenar(propias))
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
    género propio que lo lleva a su canal (`nombres`: {id: nombre}): un manga en «Cómic» no puede decir «Arte y
    fotografía». Si no lo tiene, el de la primera ruta de la web que acoge ese canal."""
    casa = canal_de(libro, canales) if canales else None
    rutas = list(libro.get('rutas') or ())
    if casa:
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


# Cuánto pesa cada señal (David, 25/12/2026: «ve canal a canal, que cada libro encaje en su género»). La ruta de Amazon
# sola fallaba: 17 mangas de enero iban a «Arte», «La asistenta» a «Narrativa», un poemario a «Ensayo» y novela romántica
# adulta a «Juvenil». La clasificación propia, y sobre todo el veredicto revisado, acierta casi siempre.
COMIC = 'comic-y-novela-grafica'
# Dicen poco por sí solos: ceden ante un género concreto del mismo libro.
GENERICOS = ('ensayo', 'filosofia', 'narrativa', 'relatos', 'manuales-y-formacion', 'guias-y-referencia')
FICCION = {'misterio-y-thriller', 'misterio', 'romance', 'romantasy', 'fantasia', 'fantasia-oscura', 'terror', 'ciencia-ficcion',
           'novela-historica', 'aventuras', 'humor'}
# Con uno de estos, una temática suelta («tema-arte-y-diseno») no basta para respaldar la ruta: «Instalaciones de
# fontanería» no es Arte ni «Tu piel no está rota», Ocio.
CONCRETOS_FRENTE_A_TEMA = {'manuales-y-formacion', 'nutricion-y-bienestar'}
CUADERNO_PRIMARIA = re.compile(r'\b(?:[1-6]\.?\s?[ºo°]\.?\s*(?:de\s+)?|educaci[oó]n\s+)primaria\b', re.I)
SECUNDARIA = re.compile(r'\b(?:[1-4]\.?\s?[ºo°]\.?\s*(?:de\s+)?eso|bachillerato|selectividad|evau|ebau)\b', re.I)
# La colección que el sello escribe en el título: «(Novela negra)», «(DARK ROMANCE)», «(Manga Shonen)».
COLECCION = (
    (re.compile(r'\([^)]*\b(?:manga|manhwa|manhua|webtoon|sh[oôō]nen|sh[oôō]jo|seinen|josei)\b[^)]*\)', re.I), COMIC),
    (re.compile(r'\((?:[^)]*\b)?(?:thriller|novela negra|crimen y misterio|novela de intriga)\b[^)]*\)', re.I), 'misterio-y-thriller'),
    (re.compile(r'\([^)]*\b(?:romance|novela rom[aá]ntica)\b[^)]*\)', re.I), 'romance'),
    (re.compile(r'\((?:novela |n\. ?)hist[oó]rica\)', re.I), 'novela-historica'),
    (re.compile(r'\(teatro\)', re.I), 'teatro'),
)
# Dicen el formato del libro, no de qué trata: la «guía» de GTA VI salió en Estudio e idiomas el 27/12/2026.
MANUALES = {'manuales-y-formacion', 'guias-y-referencia'}
MATERIA_DE_LA_RUTA = ('ocio-y-viajes', 'salud-y-crecimiento', 'cocina', 'estudio-y-trabajo')
# Certificados de profesionalidad, unidades formativas y temarios: son de estudio aunque Amazon los ponga en Jardinería.
CURSO = re.compile(r'\b(?:[A-Z]{3}_[A-Z]_\w+|[A-Z]{3,4}\d{4}|[UM]F\d{4})\b|\b(?i:temarios?|oposici(?:ón|ones))\b')
# Guías prácticas que Amazon y las reglas echan a autoayuda o psicología por palabras sueltas del texto.
MATERIA_PRACTICA = (
    (re.compile(r'\b(?:bolsa|etfs?|invertir|inversi[oó]n(?:es)?|criptomonedas?)\b', re.I), 'economia-y-empresa'),
    (re.compile(r'\b(?:entrenamiento de|entrenar al?|ejercicios de) (?:f[uú]tbol|baloncesto|balonmano|voleibol|tenis|p[aá]del)\b', re.I),
     'ocio-y-aficiones'),
)


def generos_de(libro):
    """(géneros del libro del principal al menos, revisado). Con veredicto (`gen`, `pub`), los suyos y en su orden: el
    primero es el principal. Sin él, los del catálogo, los genéricos detrás de los concretos."""
    veredicto = libro.get('veredicto') or {}
    if veredicto.get('gen'):
        generos = [g for g in veredicto['gen'] if g != 'infantil']
        if veredicto.get('pub') == 'i':
            return ['infantil', *generos], True
        return sorted(generos, key=lambda g: g in MANUALES), True
    antiguas = list(libro.get('categories') or [])
    return sorted(antiguas, key=lambda c: (c.startswith('tema-'), c in GENERICOS)), False


def canal_de(libro, canales):
    """El canal temático (dict) de un libro, o None. `canales`: los temáticos de una plataforma.

    1. Infantil va a infantil y cómic o manga a cómic, diga lo que diga la ruta de Amazon.
    2. Con veredicto de clasificación manda su género principal (y juvenil, si es para ese público y Amazon lo confirma).
    3. Sin veredicto (los libros recién llegados), la primera ruta de Amazon vale si algún género propio del libro la
       respalda; si ninguno la respalda, decide el género propio. Una ruta de novela solo genérica («Contemporánea»)
       cede ante un género concreto.
    4. Sin géneros propios, la primera ruta que tenga canal.
    """
    por_ruta = {}
    for c in canales:
        for r in c.get('rutas') or ():
            por_ruta.setdefault(r, c)
    rutas = [r for r in libro.get('rutas') or () if r]
    titulo = libro.get('title') or ''
    propios, revisado = generos_de(libro)
    generos = {g for g in propios if not g.startswith('tema-')}

    def de_ruta(ruta):
        return next((por_ruta[k] for k in _claves(ruta) if k in por_ruta), None)

    def de_genero(*ids):
        return next((c for g in ids for c in canales if g in (c.get('categories') or ())), None)

    infantil, comic, estudio = (por_ruta.get(k) for k in (f'{INFANTIL}/infantil', 'comic-y-manga', 'estudio-y-trabajo'))
    primera = rutas[0] if rutas else None
    novela = bool(primera) and primera[0] == 'novela'
    if infantil and ('infantil' in propios or CUADERNO_PRIMARIA.search(titulo) and not novela):
        return infantil
    if estudio and not revisado and SECUNDARIA.search(titulo) and not novela and not generos & FICCION:
        return estudio
    coleccion = next((g for patron, g in COLECCION if patron.search(titulo)), '')
    es_comic = COMIC in generos or coleccion == COMIC or (primera and not revisado and (
        primera[0] == 'comic-y-manga' or primera[0] == INFANTIL and primera[2] == 'comic-y-novela-grafica'))
    if comic and es_comic:
        return comic
    juvenil = por_ruta.get(f'{INFANTIL}/juvenil')
    ruta_juvenil = any(r[0] == INFANTIL for r in rutas)  # Amazon lo tiene en Infantil y juvenil, sea cual sea el tramo
    if (primera and propios and set(propios) <= MANUALES and not CURSO.search(titulo)
            and (primera[0] in MATERIA_DE_LA_RUTA or 'guias-y-referencia' in propios and not novela) and (c := de_ruta(primera))):
        return c  # solo se sabe que es un manual o una guía: de qué trata lo dice la categoría de Amazon
    if revisado:
        if juvenil and libro['veredicto'].get('pub') == 'j' and (ruta_juvenil or generos & set(juvenil['categories'])):
            return juvenil
        if primera and primera[:2] == ('novela', 'accion-y-aventura') and 'aventuras' in generos:
            return de_ruta(primera)
        if c := de_genero(*propios):
            return c
    if 'teatro' in generos and (not primera or primera[0] in ('novela', 'poesia', 'teatro')) and (c := de_genero('teatro')):
        return c  # una comedia de Lope es teatro, aunque las reglas le vean también humor, historia o público juvenil
    if coleccion and (c := de_genero(coleccion)) and not (juvenil and 'juvenil' in generos and ruta_juvenil):
        return c
    if primera and primera[0] not in ('novela', INFANTIL, 'poesia', 'teatro'):
        materia = next((g for patron, g in MATERIA_PRACTICA if patron.search(titulo)), '')
        if materia and generos <= {'desarrollo-personal', 'psicologia', *GENERICOS} and (c := de_genero(materia)):
            return c
    por_primera = de_ruta(primera) if primera else None
    if not propios:
        return por_primera or next((c for r in rutas[1:] if (c := de_ruta(r))), None)
    if por_primera:
        respaldan = {g for g in propios if g in (por_primera.get('categories') or ())}
        if generos & CONCRETOS_FRENTE_A_TEMA:
            respaldan &= generos
        solo_generica = novela and primera[1] in ('', 'contemporanea-y-literaria') and respaldan <= {'narrativa', 'relatos'}
        estudio_generico = (primera[0] == 'estudio-y-trabajo' and primera[1] in ('universitarios', 'consulta')
                            and respaldan <= MANUALES and generos - set(GENERICOS))
        # Una novela con ruta de género («Histórica > Bélica») y solo «narrativa» propia se queda en su género.
        novela_concreta = novela and not solo_generica and generos <= {'narrativa', 'relatos'}
        if novela_concreta or respaldan and not estudio_generico and not (solo_generica and generos & FICCION):
            return por_primera
        if solo_generica and (c := de_genero(*(g for g in propios if g in FICCION))):
            return c
    return de_genero(*propios) or por_primera or next((c for r in rutas[1:] if (c := de_ruta(r))), None)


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
    """Avisos vigentes de data/communities.json (`anuncios`: id, desde, hasta, titulo, grupos). Cada canal lo publica una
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
        out.append({'asin': f'anuncio-{a["id"]}', 'digest': True, 'release_date': hoy.isoformat(), 'ids': set(a['grupos']),
                    'text': f'🆕 <b>{escape(a["titulo"])}</b>\n\n' + '\n\n'.join(lineas)})
    return out
