"""Reparar en origen: un fallo de datos visto una vez no vuelve a pasar (14/12/2026).

El contrato de datos (scripts/check-reading-data.py → DATA_CONTRACTS) detecta y la cuarentena aparta. Eso es la red
de seguridad, no el método: el método es que lo REPARABLE se arregle al entrar el dato, antes de escribir data/ y
antes de la puerta. Este módulo es el único sitio donde se declara qué reglas del contrato se reparan y cómo.

Una regla = una función `detecta` + una función `repara`, y el contrato importa la MISMA función de detección
(reading_titles.grita_al_inicio, titulo_legible…): lo que el contrato rechaza es exactamente lo que se repara. Si la
regla no se puede reparar sola, `reparable=False` y consta el porqué: el libro sigue a cuarentena y el lote publica.

Cómo se enchufa:
- altas: catalogo_amazon y reading_intake_pipeline pasan por tidy_title y titulo_legible (mismos detectores).
- cada carga: reading_quarantine.REPAIRS → repair_normalizar → `reparar(...)` (esto), antes de aislar.
- control de clase: tests/test_reparar_en_origen.py recorre DATA_CONTRACTS y falla si un contrato nuevo no está
  clasificado aquí, o si una regla reparable no tiene reparador ni caso real que lo pruebe.

Aprender de cada cuarentena (paso 4): `registrar_reglas_nuevas` deja en data/reading-reglas-por-reparar.json una
entrada por regla (id, ejemplo, desde, veces) cuando el libro apartado NO lo cubre ninguna regla reparable de
aquí; el informe de la carga (`reading_quarantine.py --report`) la lista como «regla nueva por reparar». La PR
siguiente convierte el caso en una `Regla` de REGLAS con su caso real en tests/test_reparar_en_origen.py y borra
la entrada (la borra sola cuando el contrato deja de apartarlo).
"""
from __future__ import annotations

import copy
import functools
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amazon_rutas_catalogo  # noqa: E402
import mojibake  # noqa: E402
import orden_sagas  # noqa: E402
import reading_normalizar  # noqa: E402
import reading_titulos_tildes  # noqa: E402
from reading_amazon_market import drop_price_outliers, precio_de_socio_audible, precio_minimo, price_outliers, subir_revision  # noqa: E402
from reading_formato_idioma import detecta_formato_en_otra_lengua, repara_formato_en_otra_lengua  # noqa: E402
import reading_sinopsis_corte  # noqa: E402
import reading_sinopsis_idioma  # noqa: E402
import reading_sinopsis_indice  # noqa: E402
import reading_sinopsis_librero  # noqa: E402
from reading_signos import signos_por_letra  # noqa: E402
from reading_intake_core import _glue_colons  # noqa: E402
from reading_titles import (articulo_delante, basura_de_fuente, editorial_al_final, fix_mojibake, grita_al_inicio, is_shouting, mayuscula_tras_punto,  # noqa: E402
                            sin_basura_de_fuente, etiqueta_de_tienda, sin_etiqueta_de_tienda,
                            sin_editorial_en_titulo, sin_etiqueta_de_edicion, etiqueta_de_edicion, tidy_title,
                            sin_traduccion_inglesa, traduccion_inglesa, campana_en_titulo, sin_campana_en_titulo,
                            sin_coleccion_cozy,
                            titulo_legible)

REGISTRO = 'data/reading-reglas-por-reparar.json'


@dataclass
class Contexto:
    """Lo que el reparador puede consultar además del libro: la ficha previa por ISBN y recuperadores de otra
    fuente (callables libro → {'titulo':…, 'autores':…} o None; p. ej. todostuslibros por ISBN)."""
    previos: dict = field(default_factory=dict)
    recuperadores: tuple = ()


@dataclass
class Regla:
    id: str
    detecta: Callable[[dict], Optional[str]]  # motivo si el libro incumple, None si cumple
    repara: Optional[Callable[[dict, Contexto], int]]  # None = no reparable sola (va a cuarentena)
    motivo_sin_reparar: str = ''


def _titulo(book):
    return book.get('titulo') if isinstance(book.get('titulo'), str) else ''


def cambiar_titulo(book, nuevo):
    """Cambia el título y la descripción breve que lo repite al inicio («Título, de Autor. Edición de…»)."""
    viejo = _titulo(book)
    if nuevo == viejo:
        return 0
    book['titulo'] = nuevo
    breve = book.get('descripcion_breve')
    if isinstance(breve, str) and viejo and breve.startswith(viejo):
        book['descripcion_breve'] = nuevo + breve[len(viejo):]
    return 1


# --- gritos --------------------------------------------------------------------------------------------------------
def detecta_gritos(book):
    titulo = _titulo(book)
    if grita_al_inicio(titulo) or is_shouting(titulo):
        return f'título gritado: {titulo[:60]}'
    breve = book.get('descripcion_breve')
    if isinstance(breve, str) and grita_al_inicio(breve):
        return f'descripción que abre gritando: {breve[:60]}'
    return None


def repara_gritos(book, ctx):
    return cambiar_titulo(book, tidy_title(_titulo(book))) + reading_normalizar.normalizar_sinopsis(book)


# --- subtítulo «null» y «1 páginas» ----------------------------------------------------------------------------------
def detecta_texto_nulo(book):
    from reading_titles import SUBTITULO_NULO
    if SUBTITULO_NULO.search(_titulo(book)):
        return f'subtítulo nulo en el título: {_titulo(book)[:60]}'
    if reading_normalizar.UNA_PAGINAS.search(book.get('descripcion_breve') or ''):
        return 'descripción con «1 páginas»'
    return None


def repara_texto_nulo(book, ctx):
    return cambiar_titulo(book, tidy_title(_titulo(book))) + reading_normalizar.normalizar_sinopsis(book)


# --- editorial o colección pegada al título ----------------------------------------------------------------------------
def detecta_editorial_en_titulo(book):
    grupo = editorial_al_final(_titulo(book), book.get('editorial'))
    return f'la editorial va en el título: «{grupo}»' if grupo else None


def repara_editorial_en_titulo(book, ctx):
    return cambiar_titulo(book, sin_editorial_en_titulo(_titulo(book), book.get('editorial')))


# --- etiqueta de idioma o formato pegada al título («(Spanish Edition)», «(Tapa dura)»), 19/12/2026 ---------------
def detecta_etiqueta_edicion(book):
    etiqueta = etiqueta_de_edicion(_titulo(book))
    return f'etiqueta de idioma o formato en el título: «{etiqueta}»' if etiqueta else None


def repara_etiqueta_edicion(book, ctx):
    return cambiar_titulo(book, sin_etiqueta_de_edicion(_titulo(book)))


# --- traducción inglesa del título tras barra («El Erotismo / Erotism»), 24/12/2026 ---------------------------------
def detecta_traduccion_inglesa(book):
    traduccion = traduccion_inglesa(_titulo(book))
    return f'traducción inglesa en el título: «{traduccion}»' if traduccion else None


def repara_traduccion_inglesa(book, ctx):
    return cambiar_titulo(book, sin_traduccion_inglesa(_titulo(book)))


# --- campaña en el título («Edición limitada a precio especial») y «contiene: contiene», 24/12/2026 ----------------
def detecta_campana_en_titulo(book):
    campana = campana_en_titulo(_titulo(book))
    return f'campaña o palabra repetida en el título: «{campana}»' if campana else None


def repara_campana_en_titulo(book, ctx):
    return cambiar_titulo(book, sin_campana_en_titulo(_titulo(book)))


# --- colección «Cozy Mystery» entre el título y la serie, 02/01/2027 ------------------------------------------------
def _sin_cozy(book):
    return sin_coleccion_cozy(_titulo(book), (book.get('saga_amazon') or {}).get('numero'))


def detecta_coleccion_cozy(book):
    return f'colección de la editorial en el título: {_titulo(book)[:80]}' if _sin_cozy(book) != _titulo(book) else None


def repara_coleccion_cozy(book, ctx):
    return cambiar_titulo(book, _sin_cozy(book))


# --- minúscula tras el punto que cierra frase en el título («Dc premiere. amanecer de dc»), 19/12/2026 -------------
def detecta_mayuscula_tras_punto(book):
    titulo = _titulo(book)
    return f'minúscula tras punto en el título: {titulo[:60]}' if mayuscula_tras_punto(titulo) != titulo else None


def repara_mayuscula_tras_punto(book, ctx):
    return cambiar_titulo(book, mayuscula_tras_punto(_titulo(book)))


# --- artículo pospuesto de catálogo («Hobbit, el. Edición especial»), 24/12/2026 --------------------------------------
def detecta_articulo_pospuesto(book):
    titulo = _titulo(book)
    return f'artículo detrás del título: {titulo[:60]}' if articulo_delante(titulo) != titulo else None


def repara_articulo_pospuesto(book, ctx):
    return cambiar_titulo(book, articulo_delante(_titulo(book)))


# --- basura de la fuente en título o autor («: null», «#¡REF!», «Bach NULL») -----------------------------------------
def detecta_basura_fuente(book):
    titulo = basura_de_fuente(_titulo(book))
    if titulo:
        return f'basura de la fuente en el título: «{titulo}»'
    for autor in book.get('autores') or []:
        if basura_de_fuente(autor, autor=True):
            return f'basura de la fuente en el autor: «{autor}»'
    return None


def repara_basura_fuente(book, ctx):
    """Quita el valor vacío del título y del autor, y lo mismo de la descripción que los repite. No inventa nada: si
    quitar la basura dejara el campo en blanco, no se toca (queda a cuarentena por título/autor vacío)."""
    cambios = cambiar_titulo(book, sin_basura_de_fuente(_titulo(book)))
    autores = [a for a in book.get('autores') or [] if isinstance(a, str)]
    nuevos = [sin_basura_de_fuente(a, autor=True) for a in autores]
    for viejo, nuevo in zip(autores, nuevos):
        if nuevo != viejo and isinstance(book.get('descripcion_breve'), str):
            book['descripcion_breve'] = book['descripcion_breve'].replace(f', de {viejo}', f', de {nuevo}')
    if nuevos != autores:
        book['autores'] = nuevos
        cambios += 1
    return cambios


# --- etiqueta de editorial o tienda en el título («(Nuevo pvp)», « - 9788490660690») -------------------------------------
def detecta_etiqueta_de_tienda(book):
    if etiqueta := etiqueta_de_tienda(_titulo(book)):
        return f'etiqueta de tienda en el título: «{etiqueta}»'
    return None


def repara_etiqueta_de_tienda(book, ctx):
    return cambiar_titulo(book, sin_etiqueta_de_tienda(_titulo(book)))


# --- título/autor vacío o ilegible ---------------------------------------------------------------------------------
def detecta_titulo_vacio(book):
    if not titulo_legible(book.get('titulo')):
        return f'título vacío o ilegible: {book.get("titulo")!r}'
    return None


def _recuperar(book, ctx):
    """Primero la ficha previa (ya validada); después las fuentes por ISBN. Devuelve {'titulo','autores'} o None."""
    previo = ctx.previos.get(book.get('isbn13')) or {}
    if titulo_legible(previo.get('titulo')):
        return previo
    for recuperador in ctx.recuperadores:
        try:
            hallado = recuperador(book)
        except Exception:  # noqa: BLE001 — una fuente caída no tumba la carga: el libro sigue a cuarentena
            continue
        if hallado and titulo_legible(hallado.get('titulo')):
            return hallado
    return None


def repara_titulo_vacio(book, ctx):
    fuente = _recuperar(book, ctx)
    if not fuente:
        return 0
    cambios = cambiar_titulo(book, fuente['titulo'])
    autores = book.get('autores')
    if isinstance(fuente.get('autores'), list) and fuente['autores'] and (
            not isinstance(autores, list) or any(sum(c.isalpha() for c in str(a)) < 2 for a in autores)):
        viejos = ', '.join(str(a) for a in autores or [])
        book['autores'] = list(fuente['autores'])
        breve = book.get('descripcion_breve')
        if isinstance(breve, str) and viejos and f', de {viejos}.' in breve:
            book['descripcion_breve'] = breve.replace(f', de {viejos}.', f', de {", ".join(book["autores"])}.', 1)
        cambios += 1
    return cambios


def recuperador_ttl(consulta=None):
    """Recuperador de otra fuente: la ficha de todostuslibros por ISBN (título y autoría). `consulta` es
    reading_ttl_source.consulta_ttl() (una petición por segundo); sin red propia en los tests."""
    def recuperar(book):
        import reading_ttl_source as ttl
        nonlocal consulta
        consulta = consulta or ttl.consulta_ttl()
        isbn = book.get('isbn13')
        documento = consulta(isbn) if isbn else None
        if not documento:
            return None
        edicion = ttl.ttl_edition(documento, ttl.ttl_url(isbn))
        return {'titulo': edicion['titulo'], 'autores': edicion['autores']}
    return recuperar


# --- el resto de lo que ya arregla reading_normalizar ---------------------------------------------------------------
def _detecta_con(funcion):
    """Detecta «lo que normalizar cambiaría» sobre una copia: cero reglas duplicadas, la prueba es la reparación."""
    def detecta(book):
        copia = json.loads(json.dumps(book))
        return f'{funcion.__name__} cambiaría {funcion(copia)} campo(s)' if funcion(copia) else None
    return detecta


def _repara_con(funcion):
    return lambda book, ctx: funcion(book)


PERSONAS_DEL_LIBRO = ('traductores', 'ilustradores', 'narradores')


def detecta_mojibake(book):
    """La primera clave con un texto roto, con el mismo detector y sobre los mismos textos que su contrato
    (tests/test_reading_text_encoding.py). 26/12 y 28/12: una sinopsis y un traductor rotos apartaron sus libros porque
    aquí se miraba una lista de campos y allí todos."""
    return next((f'mojibake en {clave}' for clave, texto in mojibake.textos(book) if next(mojibake.mojibake_hits(texto), None)), None)


def repara_mojibake(book, ctx):
    hechos = reading_normalizar.normalizar_titulo(book) + reading_normalizar.normalizar_sinopsis(book)
    for clave, valor in list(book.items()):
        bien = mojibake.rehacer(valor, fix_mojibake)
        if clave in PERSONAS_DEL_LIBRO and isinstance(bien, list):
            # Con una letra perdida («Le�n») no se sabe el nombre: mejor sin esa persona que sin el libro.
            bien = [n for n in bien if not (isinstance(n, str) and next(mojibake.mojibake_hits(n), None))]
        if bien != valor:
            book[clave] = bien
            hechos += 1
    return hechos


def _con_letras(valor):
    """El mismo valor con cada letra que la fuente cambió por un signo; las direcciones no se tocan."""
    if isinstance(valor, str):
        return valor if '://' in valor else signos_por_letra(valor)
    if isinstance(valor, dict):
        return {k: _con_letras(v) for k, v in valor.items()}
    return [_con_letras(v) for v in valor] if isinstance(valor, list) else valor


def detecta_letra_cambiada(book):
    return next((f'letra cambiada por un signo en {clave}' for clave, texto in mojibake.textos(book) if _con_letras(texto) != texto), None)


def repara_letra_cambiada(book):
    cambios = {clave: bien for clave, valor in book.items() if (bien := _con_letras(valor)) != valor}
    book.update(cambios)
    return len(cambios)


def detecta_dos_puntos(book):
    """Espacio antes de «:» en el título («tema :sub»). Mismo criterio que clean_title (_glue_colons): lo usa el
    contrato tests/test_titulo_dos_puntos.py, así que reparar y vetar nunca discrepan."""
    titulo = _titulo(book)
    return 'espacio antes de «:» en el título' if titulo and _glue_colons(titulo) != titulo else None


def repara_dos_puntos(book, ctx):
    return cambiar_titulo(book, _glue_colons(_titulo(book)))


# --- precios y fechas de oferta (test_market_published_offer_chronology.test_price_dates) ---------------------------
# Por encima es una oferta de un vendedor externo, no el precio del libro (15/12/2026, lector real: «Culpa la tienes tú»
# de Quico Espino a 531,00 € y «Magritte» en tapa blanda a 1000,00 €). Medido en los 32.190 precios del catálogo: la
# tapa blanda, el ebook y el audiolibro reales llegan a 495 € (diccionario jurídico) y la tapa dura a 700 € (fotolibro).
PRECIO_MAXIMO_CENTIMOS = {'tapa-blanda': 50000, 'bolsillo': 50000, 'ebook': 50000, 'audiolibro': 50000, 'tapa-dura': 100000}


def precio_fuera_de_rango(precio, formato):
    return precio < precio_minimo(formato) or precio > PRECIO_MAXIMO_CENTIMOS.get(formato, 100000)


def _fecha(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def precio_incumple(book, option, hoy=None):
    """Motivo si la oferta con precio incumple la cronología/valor del contrato, None si cumple. La MISMA función la
    usa el contrato (tests/test_market_published_offer_chronology.py) y el reparador de entrada."""
    hoy = hoy or date.today()
    comprobada, revision = _fecha(option.get('fecha_verificacion')), _fecha(book.get('precios_amazon_revision'))
    if comprobada and revision and comprobada > revision:
        return 'precio posterior a la última revisión'
    if revision and revision > hoy:
        return 'revisión en el futuro'
    precio = option.get('precio_centimos')
    if not isinstance(precio, int) or isinstance(precio, bool):
        return 'precio no entero'
    if precio_fuera_de_rango(precio, option.get('formato')):
        return 'precio sospechoso'
    if precio_de_socio_audible(option.get('formato'), precio, option.get('precio_referencia_centimos')):
        return 'precio de socio de Audible'
    return None


def _ofertas_con_precio(book):
    return [o for o in book.get('formatos_compra') or () if isinstance(o, dict) and 'precio_centimos' in o]


def detecta_precios(book, hoy=None):
    for opcion in _ofertas_con_precio(book):
        if motivo := precio_incumple(book, opcion, hoy):
            return f'{book.get("id")}/{opcion.get("formato")}: {motivo}'
    for raro in price_outliers(book):
        return f'{book.get("id")}/{raro["formato"]}: precio de revendedor'
    return None


def detecta_precio_en_borrador(book):
    """Un libro que no está publicado no lleva precio (contrato test_market_catalogue_offer_references): el barrido solo
    revisa publicados y el precio quedaría congelado. 02/01/2027: #3745 y #3751 retiraron a borrador
    isbn-9788497429009 e isbn-9788415821168 fuera de la cuarentena (que sí lo quita: reading_quarantine.unprice) y
    Contratos del catálogo quedó en rojo en main."""
    if book.get('estado') in (None, 'publicado'):  # sin estado: una ficha a medias o de prueba, no una retirada
        return None
    formatos = [o.get('formato') for o in book.get('formatos_compra') or () if isinstance(o, dict) and 'precio_centimos' in o]
    return f'{book.get("id")}: precio en {", ".join(map(str, formatos))} sin estar publicado' if formatos else None


def repara_precio_en_borrador(book, ctx):
    for opcion in book.get('formatos_compra') or ():
        if isinstance(opcion, dict):
            opcion.pop('precio_centimos', None)
            opcion.pop('precio_referencia_centimos', None)  # una referencia sin precio no se puede mostrar
    return 1


def repara_precios(book, ctx, hoy=None):
    """Un precio que no es de fiar se retira (la oferta sigue, sin precio, hasta que el barrido traiga otro) y las
    fechas se acotan: verificación ≤ revisión ≤ hoy, subiendo la revisión (el precio se comprobó ese día: bajar su fecha
    perdía un dato cierto). Nunca se inventa un precio."""
    hoy = hoy or date.today()
    cambios = 0
    revision = _fecha(book.get('precios_amazon_revision'))
    if revision and revision > hoy:
        book['precios_amazon_revision'], revision = hoy.isoformat(), hoy
        cambios += 1
    for opcion in _ofertas_con_precio(book):
        comprobada = _fecha(opcion.get('fecha_verificacion'))
        if comprobada and comprobada > hoy:
            opcion['fecha_verificacion'] = hoy.isoformat()
            cambios += 1
        precio = opcion['precio_centimos']
        if precio_de_socio_audible(opcion.get('formato'), precio, opcion.get('precio_referencia_centimos')):
            # El precio público (sin suscripción) es la referencia que da Amazon: se publica ese, sin «descuento».
            opcion['precio_centimos'] = opcion.pop('precio_referencia_centimos')
            cambios += 1
            continue
        if not isinstance(precio, int) or isinstance(precio, bool) or precio_fuera_de_rango(precio, opcion.get('formato')):
            opcion.pop('precio_centimos')
            opcion.pop('precio_referencia_centimos', None)  # una referencia sin precio no se puede mostrar
            cambios += 1
    cambios += len(drop_price_outliers(book))  # precio de revendedor: la oferta sigue, sin precio
    return cambios + subir_revision(book)


# --- fecha de publicación imposible (15/12/2026) ------------------------------------------------------------------
# Medido en data/reading-catalogue: 15 libros con fecha ≥ 2028 (2105-07-17, 2107-12-15, 2030-01-01 y siete «2028-01-01»
# de relleno de la editorial) y NINGUNO entre 2027-11-16 y 2028-01-01. Las preventas reales de Amazon.es llegan a ~12
# meses (las 19 fechas de 2027 del catálogo, todas ≤ 11 meses): más de un año por delante de hoy no es un lanzamiento
# anunciado sino un dato mal volcado. todostuslibros por ISBN trae la MISMA fecha (probado con los 15), así que no hay
# otra fuente: se retira la fecha, nunca se inventa. Sin fecha el libro sigue publicado (hay 9 así) y no aparece como
# «próximo lanzamiento» ni en el calendario .ics.
HORIZONTE_PUBLICACION_DIAS = 365
PUBLICACION_EN_TEXTO = re.compile(r'\s*Publicación editorial: (?:\d{4}-\d{2}-\d{2}|\d{1,2} de [a-záéíóú]+ de \d{4})\.?', re.I)


def fecha_publicacion_imposible(book, hoy=None):
    """Motivo si la fecha de publicación (exacta, mes o año) está más de HORIZONTE_PUBLICACION_DIAS por delante de
    hoy. La MISMA función la usa el contrato (tests/test_fecha_publicacion_smoke.py) y el reparador de entrada."""
    limite = (hoy or date.today()) + timedelta(days=HORIZONTE_PUBLICACION_DIAS)
    exacta = _fecha(book.get('fecha_publicacion'))
    if exacta and exacta > limite:
        return f'fecha de publicación imposible: {exacta.isoformat()}'
    parcial = book.get('fecha_publicacion_parcial')
    if isinstance(parcial, str) and (mes := _fecha(parcial + '-01')) and mes > limite:
        return f'mes de publicación imposible: {parcial}'
    anio = book.get('anio_publicacion')
    if isinstance(anio, int) and not isinstance(anio, bool) and anio > limite.year:
        return f'año de publicación imposible: {anio}'
    return None


def detecta_fecha_imposible(book):
    return fecha_publicacion_imposible(book)


def repara_fecha_imposible(book, ctx):
    """Ficha previa con fecha posible → se restaura; si no, se retira fecha, mes y año y la frase «Publicación
    editorial: …» de la descripción (la repite). No se inventa ninguna fecha."""
    previo = ctx.previos.get(book.get('isbn13')) or {}
    if previo.get('fecha_publicacion') and not fecha_publicacion_imposible(previo) and previo.get('fecha_publicacion') != book.get('fecha_publicacion'):
        book['fecha_publicacion'] = previo['fecha_publicacion']
        book.pop('fecha_publicacion_parcial', None)
        if previo.get('anio_publicacion'):
            book['anio_publicacion'] = previo['anio_publicacion']
        else:
            book.pop('anio_publicacion', None)
    else:
        for clave in ('fecha_publicacion', 'fecha_publicacion_parcial', 'anio_publicacion'):
            book.pop(clave, None)
    for clave in ('descripcion_breve', 'sinopsis_breve'):
        if isinstance(book.get(clave), str):
            book[clave] = PUBLICACION_EN_TEXTO.sub('', book[clave])
    return 1


# --- título único (tests/test_reading_intake_pipeline.py: «título único») -----------------------------------------
def titulos_de(libros, titulo_de):
    """{id: <title>} de las fichas publicadas. `titulo_de(libro, hermanos)` es builder.book_title; se agrupa por primer
    firmante una vez (la cola «Autor y otros» es común a firmas distintas; por libro sería cuadrático)."""
    publicados = [b for b in libros if b.get('estado') == 'publicado']
    # Clave: la forma corta del primer firmante (builder.author_stub), como title_siblings: firmas distintas que se
    # abrevian igual comparten la cola «Departamento de…» (20/12, carga 50567045622).
    corta = getattr(titulo_de, '__globals__', {}).get('author_stub') or (lambda nombre: nombre)
    firmas = {}
    for b in publicados:
        firmas.setdefault(corta(b['autores'][0]), []).append(b)
    return {b['id']: titulo_de(b, firmas[corta(b['autores'][0])]) for b in publicados}


def titulos_repetidos(titulos):
    """{id: motivo} de las fichas cuyo <title> coincide con el de otra. Mismo detector que el contrato."""
    veces = {}
    for t in titulos.values():
        veces[t] = veces.get(t, 0) + 1
    return {i: f'título repetido: {t}' for i, t in titulos.items() if veces[t] > 1}


# --- sinopsis larga repetida en libros de autores distintos (16/12/2026) -------------------------------------------
# La fuente (todostuslibros) sirvió el texto de OTRA obra bajo el ISBN de un libro: «La nobleza de las flores 21»
# (isbn-9791388495380) con la sinopsis de «Hirayasumi 10», «Old knight, new post 1» (isbn-9791387593391) con la de
# «Persona 5 vol. 2». Ediciones y series del mismo autor repiten sinopsis con razón; autores distintos, no.
SINOPSIS_REPETIDA_MINIMO = 200   # caracteres: una sinopsis larga; un rótulo genérico corto no prueba nada
CAMPOS_DE_SINOPSIS = ('sinopsis_completa', 'sinopsis_breve', 'sinopsis_fuente_url', 'sinopsis_tipo')
_SIN_VALOR = frozenset('del los las con por para una que the and von van der den vol volumen tomo'.split())


def _palabras(texto):
    """Palabras de 3+ letras o cifras, sin tildes ni mayúsculas, sin partículas (apellidos y títulos comparables)."""
    plano = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode().lower()
    return {p for p in re.findall(r'[a-z0-9]+', plano) if len(p) >= 3 and not p.isdigit() and p not in _SIN_VALOR}


def _fuente_coherente(book):
    """True si la URL de la sinopsis nombra la obra del libro (≥ la mitad de las palabras de su título): quien la
    firma es su dueño. «hirayasumi-vol-10» bajo «La nobleza de las flores» no lo es."""
    titulo = _palabras(book.get('titulo'))
    ruta = urlsplit(book.get('sinopsis_fuente_url') or '').path
    return bool(titulo) and len(titulo & _palabras(ruta)) * 2 >= len(titulo)


def _por_autoria(libros):
    """Agrupa libros en obras de un mismo autor: dos libros son del mismo autor si comparten una palabra de firma."""
    padres = list(range(len(libros)))

    def raiz(i):
        while padres[i] != i:
            padres[i] = padres[padres[i]]
            i = padres[i]
        return i
    dueno = {}
    for i, libro in enumerate(libros):
        for palabra in set().union(*(_palabras(a) for a in libro.get('autores') or [''])):
            padres[raiz(i)] = raiz(dueno.setdefault(palabra, i))
    grupos = {}
    for i, libro in enumerate(libros):
        grupos.setdefault(raiz(i), []).append(libro)
    return list(grupos.values())


def sinopsis_repetida_entre_autores(libros):
    """{id: motivo} de los libros publicados cuya sinopsis larga es la de otra obra de otro autor y no es suya.
    Si una sola autoría firma la sinopsis (su URL nombra su título) conserva el texto y se acusa a las demás; si
    ninguna lo prueba (o varias) no hay dueño demostrable y se acusa a todas. Mismo detector que el contrato."""
    por_texto = {}
    for libro in libros:
        texto = ' '.join(str(libro.get('sinopsis_completa') or '').split()).casefold()
        if libro.get('estado') == 'publicado' and len(texto) >= SINOPSIS_REPETIDA_MINIMO and _palabras(' '.join(libro.get('autores') or [])):
            por_texto.setdefault(texto, []).append(libro)
    acusados = {}
    for grupo in por_texto.values():
        obras = _por_autoria(grupo) if len(grupo) > 1 else []
        if len(obras) < 2:
            continue
        duenas = [o for o in obras if any(_fuente_coherente(b) for b in o)]
        for obra in obras:
            if len(duenas) == 1 and obra is duenas[0]:
                continue
            for libro in obra:
                otros = sorted(b['id'] for b in grupo if all(b is not x for x in obra))
                acusados[libro['id']] = f'sinopsis repetida en otra obra de otro autor ({", ".join(otros)})'
    return acusados


def repara_sinopsis_repetida(libros, ctx=None):
    """Retira del libro acusado la sinopsis que no es suya (los cuatro campos van juntos: procedencia incluida) y lo
    publica sin ella; la auditoría de Amazon vuelve a pedirla. Devuelve los libros reparados."""
    acusados = sinopsis_repetida_entre_autores(libros)
    reparados = 0
    for libro in libros:
        if libro.get('id') in acusados and libro.get('estado') == 'publicado':
            quitados = [libro.pop(campo, None) for campo in CAMPOS_DE_SINOPSIS]
            reparados += any(q is not None for q in quitados)
    return reparados


# --- un sello, una grafía (QA 23/12/2026) ----------------------------------------------------------------------------
# La tienda escribe el mismo sello de varias formas y la tarjeta y la ficha enseñaban la que trajo cada libro:
# «Editorial Academica Espanola» (43 libros) junto a «Editorial Académica Española» (19), «Almuzarauniversidad» (12)
# junto a «Almuzara Universidad», «Lulu Press, Inc.» junto a «Lulu Press». La página del sello ya los junta
# (reading_catalogue_publishers.publisher_key, #2735); el nombre visible no. Solo se unifican grafías que difieren en
# tildes, mayúsculas, espacios, puntuación o forma jurídica final: palabras distintas («Arco Libros» / «Editorial
# Arco», «Independiente» / «Editorial Independiente») pueden ser sellos distintos y no se tocan.
def clave_de_grafia(nombre):
    """Nombre del sello sin tildes, mayúsculas, espacios, puntuación ni forma jurídica final ('' si no queda nada)."""
    from reading_catalogue_publishers import LEGAL_FORM
    texto = ' '.join(str(nombre or '').split())
    for _ in range(2):
        texto = LEGAL_FORM.sub('', texto).strip(' ,.')
    plano = unicodedata.normalize('NFKD', texto.casefold())
    return re.sub(r'[^a-z0-9]', '', ''.join(c for c in plano if not unicodedata.combining(c)))


def _preferencia_de_grafia(nombre, veces):
    """Orden de la grafía que se queda: con tildes o eñes, sin forma jurídica, con las palabras separadas, la más
    usada; a igualdad, la primera en orden alfabético (determinista). Una letra suelta no cuenta como palabra:
    «Teresa I Sabel Molinas» no gana a «Teresa Isabel Molinas» por partir el nombre."""
    from reading_catalogue_publishers import LEGAL_FORM
    acentos = sum(1 for c in nombre if c.isalpha() and not c.isascii())
    palabras = sum(1 for w in nombre.split() if len(w.strip('.,')) > 1)
    return (-acentos, bool(LEGAL_FORM.search(nombre)), -palabras, -veces, nombre)


def grafias_de_editorial(libros):
    """{grafía distinta: grafía que se queda} de los sellos escritos de varias formas en las fichas publicadas.
    El detector del contrato tests/test_editorial_grafia_unica.py."""
    veces = {}
    for libro in libros:
        nombre = libro.get('editorial')
        if libro.get('estado') == 'publicado' and isinstance(nombre, str) and nombre.strip():
            veces[nombre] = veces.get(nombre, 0) + 1
    grupos = {}
    for nombre in veces:
        if clave := clave_de_grafia(nombre):
            grupos.setdefault(clave, []).append(nombre)
    cambios = {}
    for nombres in grupos.values():
        if len(nombres) > 1:
            queda = min(nombres, key=lambda n: _preferencia_de_grafia(n, veces[n]))
            cambios.update({n: queda for n in nombres if n != queda})
    return cambios


def repara_grafia_de_editorial(libros, ctx=None):
    """Pone la grafía elegida en todas las fichas (también borradores, para que no vuelva al publicarse).
    Devuelve los libros cambiados."""
    elegida = {clave_de_grafia(queda): queda for queda in grafias_de_editorial(libros).values()}
    reparados = 0
    for libro in libros:
        nombre = libro.get('editorial')
        if isinstance(nombre, str) and (queda := elegida.get(clave_de_grafia(nombre))) and nombre != queda:
            libro['editorial'] = queda
            reparados += 1
    return reparados


# --- PVP que no puede ser el de esa encuadernación (test_reading_pvp_coherence) -------------------------------------
PVP_LIMITE = 1.5


def detecta_pvp_incoherente(book):
    """Con el precio fijo, Amazon vende un libro nuevo a su PVP o hasta un 5 % menos. Si la misma encuadernación cuesta
    más de 1,5 veces el PVP, el PVP es de otra cosa (el ebook de la tienda del sello, un listado antiguo)."""
    pvp, edicion = book.get('pvp_centimos'), book.get('formato_edicion')
    for oferta in book.get('formatos_compra') or []:
        precio = oferta.get('precio_centimos') if isinstance(oferta, dict) else None
        if pvp and precio and oferta.get('formato') == edicion and precio > pvp * PVP_LIMITE:
            return f'{edicion} a {precio} céntimos con PVP {pvp}'
    return None


def repara_pvp_incoherente(book, ctx):
    """Se quita el PVP, que es lo que no cuadra; el precio de compra es el que ve quien abre Amazon."""
    book.pop('pvp_centimos', None)
    book.pop('pvp_fecha_verificacion', None)
    return 1


# --- rutas de Amazon en bucle (amazon_listados.arbol_completo, 24/12/2026) -------------------------------------------
@functools.lru_cache(maxsize=1)
def _finales_de_rutas():
    try:
        migas = json.loads(amazon_rutas_catalogo.SALIDA.read_text(encoding='utf-8')).get('migas') or {}
    except (OSError, ValueError):
        migas = {}
    return amazon_rutas_catalogo.finales_de(migas)


def detecta_ruta_en_bucle(book):
    malas = sum(isinstance(m, str) and amazon_rutas_catalogo.en_bucle(m) for m in book.get('categorias_amazon') or ())
    return f'{malas} rutas de Amazon en bucle' if malas else None


def repara_ruta_en_bucle(book, ctx):
    rutas = amazon_rutas_catalogo.sin_bucles(book['categorias_amazon'], _finales_de_rutas())
    if rutas:
        book['categorias_amazon'] = rutas
    else:
        book.pop('categorias_amazon')
    return 1


REGLAS = {
    'pvp_incoherente': Regla('pvp_incoherente', detecta_pvp_incoherente, repara_pvp_incoherente),
    'ruta_en_bucle': Regla('ruta_en_bucle', detecta_ruta_en_bucle, repara_ruta_en_bucle),
    'dos_puntos': Regla('dos_puntos', detecta_dos_puntos, repara_dos_puntos),
    'precios': Regla('precios', detecta_precios, repara_precios),
    'precio_en_borrador': Regla('precio_en_borrador', detecta_precio_en_borrador, repara_precio_en_borrador),
    'fecha_imposible': Regla('fecha_imposible', detecta_fecha_imposible, repara_fecha_imposible),
    'gritos': Regla('gritos', detecta_gritos, repara_gritos),
    'basura_fuente': Regla('basura_fuente', detecta_basura_fuente, repara_basura_fuente),
    'etiqueta_de_tienda': Regla('etiqueta_de_tienda', detecta_etiqueta_de_tienda, repara_etiqueta_de_tienda),
    'texto_nulo': Regla('texto_nulo', detecta_texto_nulo, repara_texto_nulo),
    'etiqueta_edicion': Regla('etiqueta_edicion', detecta_etiqueta_edicion, repara_etiqueta_edicion),
    'traduccion_inglesa': Regla('traduccion_inglesa', detecta_traduccion_inglesa, repara_traduccion_inglesa),
    'campana_en_titulo': Regla('campana_en_titulo', detecta_campana_en_titulo, repara_campana_en_titulo),
    'coleccion_cozy': Regla('coleccion_cozy', detecta_coleccion_cozy, repara_coleccion_cozy),
    'articulo_pospuesto': Regla('articulo_pospuesto', detecta_articulo_pospuesto, repara_articulo_pospuesto),
    'mayuscula_tras_punto': Regla('mayuscula_tras_punto', detecta_mayuscula_tras_punto, repara_mayuscula_tras_punto),
    'editorial_en_titulo': Regla('editorial_en_titulo', detecta_editorial_en_titulo, repara_editorial_en_titulo),
    'titulo_vacio': Regla('titulo_vacio', detecta_titulo_vacio, repara_titulo_vacio,
                          'sin ficha previa ni otra fuente por ISBN no hay título que inventar'),
    'mojibake': Regla('mojibake', detecta_mojibake, repara_mojibake),
    'letra_cambiada': Regla('letra_cambiada', detecta_letra_cambiada, lambda b, ctx: repara_letra_cambiada(b)),
    'titulo_largo': Regla('titulo_largo', _detecta_con(reading_normalizar.normalizar_titulo),
                          _repara_con(reading_normalizar.normalizar_titulo)),
    'autores': Regla('autores', _detecta_con(reading_normalizar.normalizar_autores),
                     _repara_con(reading_normalizar.normalizar_autores)),
    'sinopsis_en_renglones': Regla('sinopsis_en_renglones', reading_sinopsis_corte.detecta_sinopsis_en_renglones,
                                   reading_sinopsis_corte.repara_sinopsis_en_renglones),  # antes que la cortada
    'sinopsis_sin_final': Regla('sinopsis_sin_final', reading_sinopsis_corte.detecta_sinopsis_sin_final,
                                reading_sinopsis_corte.repara_sinopsis_sin_final),
    'sinopsis_cortada': Regla('sinopsis_cortada', reading_sinopsis_corte.detecta_sinopsis_cortada,
                              reading_sinopsis_corte.repara_sinopsis_cortada),
    'sinopsis_idioma': Regla('sinopsis_idioma', reading_sinopsis_idioma.detecta_sinopsis_idioma,
                             reading_sinopsis_idioma.repara_sinopsis_idioma),
    'sinopsis_de_librero': Regla('sinopsis_de_librero', reading_sinopsis_librero.detecta_sinopsis_de_librero,
                                 reading_sinopsis_librero.repara_sinopsis_de_librero),
    'sinopsis_indice': Regla('sinopsis_indice', reading_sinopsis_indice.detecta_sinopsis_indice,
                             reading_sinopsis_indice.repara_sinopsis_indice),
    'isbn': Regla('isbn', _detecta_con(reading_normalizar.normalizar_isbn),
                  _repara_con(reading_normalizar.normalizar_isbn)),
    'formato_en_otra_lengua': Regla('formato_en_otra_lengua', detecta_formato_en_otra_lengua,
                                    lambda b, ctx: repara_formato_en_otra_lengua(b)),
    'paginas_de_estuche': Regla('paginas_de_estuche', _detecta_con(reading_normalizar.normalizar_paginas),
                                _repara_con(reading_normalizar.normalizar_paginas)),
    'fechas_urls': Regla('fechas_urls', _detecta_con(lambda b: reading_normalizar.normalizar_fechas(b) + reading_normalizar.normalizar_urls(b)),
                         lambda b, ctx: reading_normalizar.normalizar_fechas(b) + reading_normalizar.normalizar_urls(b)),
}

# Reglas que miran el LOTE (un título repetido lo es respecto a otra ficha): la reparación no está en el dato sino en
# la función que genera el valor comparado, y es la misma que usa el contrato (builder.book_title). Una causa de
# cuarentena «título único» vista una vez se corrige ahí y deja de apartar; el contrato la sigue vigilando.
REGLAS_DE_LOTE = {
    'titulo_unico': 'scripts/build-reading-catalogue.py: book_title/title_siblings (cola «Autor y otros» común a firmas '
                    'distintas con el mismo primer autor); detector: titulos_repetidos',
    'sinopsis_repetida': 'scripts/reparar_en_origen.py: sinopsis_repetida_entre_autores (detector, el mismo del contrato '
                         'tests/test_sinopsis_repetida_smoke.py) y repara_sinopsis_repetida (retira la sinopsis que no es suya)',
    'editorial_grafia_unica': 'scripts/reparar_en_origen.py: grafias_de_editorial (detector, el mismo del contrato '
                              'tests/test_editorial_grafia_unica.py) y repara_grafia_de_editorial (una grafía por sello)',
    'titulo_sin_tilde': 'scripts/reading_titulos_tildes.py: titulos_sin_tilde (detector) y repara_titulos_sin_tilde (la '
                        'tilde que la sinopsis de la misma ficha sí escribe); control: tests/test_reading_titulos_tildes.py',
    'saga_sin_tilde': 'scripts/reading_titulos_tildes.py: repara_sagas_sin_tilde (el nombre de la colección, con las '
                      'palabras que el catálogo escribe siempre con tilde); control: tests/test_reading_titulos_tildes.py',
}
# Contratos sueltos de una familia que sí tienen reparador (el resto de la familia sigue en FAMILIAS).
FAMILIAS_ESPECIFICAS = {'test_market_published_offer_chronology': 'precios',
                        'test_market_catalogue_offer_references': 'precio_en_borrador',
                        'test_precio_en_borrador_smoke': 'precio_en_borrador',
                        'test_fecha_publicacion_smoke': 'fecha_imposible',
                        'test_basura_fuente_smoke': 'basura_fuente',
                        'test_formato_en_otra_lengua_smoke': 'formato_en_otra_lengua',
                        'test_sinopsis_repetida_smoke': 'sinopsis_repetida'}

# Clasificación de CADA contrato de DATA_CONTRACTS (scripts/check-reading-data.py): regla que lo repara al entrar,
# o None con el porqué. tests/test_reparar_en_origen.py falla si aparece un contrato sin decidir.
CONTRATOS = {
    'test_reading_editorial_shouting': 'gritos',
    'test_ficha_lector_exploratorio.CatalogoRealTest': 'texto_nulo',
    'test_reading_title_editorial.EditorialEnElTitulo.test_tras_reparar_ningun_libro_del_catalogo_conserva_su_editorial_en_el_titulo': 'editorial_en_titulo',
    'test_reading_title_edition_label.EtiquetaDeEdicion.test_tras_reparar_ningun_titulo_publicado_lleva_etiqueta_de_idioma_o_formato': 'etiqueta_edicion',
    'test_reading_title_traduccion_inglesa.TraduccionInglesa.test_tras_reparar_ningun_titulo_publicado_lleva_su_traduccion_inglesa': 'traduccion_inglesa',
    'test_reading_title_campana.CampanaEnTitulo.test_tras_reparar_ningun_titulo_publicado_lleva_campana_ni_contiene_repetido': 'campana_en_titulo',
    'test_reading_title_coleccion_cozy.ColeccionCozy.test_ningun_titulo_publicado_lleva_la_coleccion': 'coleccion_cozy',
    'test_reading_title_articulo_pospuesto.ArticuloPospuesto.test_tras_reparar_ningun_titulo_publicado_lo_lleva_detras': 'articulo_pospuesto',
    'test_reading_title_sentence_case.MayusculaTrasPunto.test_tras_reparar_ningun_titulo_publicado_sigue_en_minuscula_tras_punto': 'mayuscula_tras_punto',
    'test_titulo_dos_puntos.DosPuntos.test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos': 'dos_puntos',
    'test_reading_text_encoding': 'mojibake',
    'test_reading_sinopsis_cortada': 'sinopsis_cortada',
    'test_reading_sinopsis_idioma': 'sinopsis_idioma',
    'test_reading_author_split': 'autores',
    'test_published_book_author_parity': 'autores',
    'test_published_isbn_schema_parity': 'isbn',
    'test_reading_collection_lastmod': 'fechas_urls',
    'test_book_modified_date_parity.ModifiedDateParity.test_dates_match_published_pages': 'fechas_urls',
    'test_reading_display_title.DisplayTitleTest.test_siempre_prefijo_y_nunca_vacio_en_el_catalogo': 'titulo_vacio',
    'test_reading_intake_pipeline.ContractTests.test_catalogue_titles_are_bounded_distinct_and_name_the_author': 'titulo_largo',
    'test_editorial_grafia_unica.GrafiaUnica.test_tras_reparar_ningun_sello_publicado_conserva_dos_grafias': 'editorial_grafia_unica',
    # Sin reparación de entrada: comparan páginas, índices o relaciones DERIVADAS del catálogo (se regeneran), o
    # exigen una decisión editorial/comercial que ningún script puede tomar.
    'test_reading_affiliate_card_ux': None, 'test_reading_card_contract': None, 'test_reading_catalogue_geo': None,
    'test_reading_catalogue_navigation_ux': None, 'test_reading_formats': None, 'test_reading_format_pages': None,
    'test_reading_title_only_fiction.PublishedCatalogueTests': None, 'test_reading_full_synopsis_taxonomy': None,
    'test_reading_itemlist_detail_title_parity': None, 'test_reading_llms_index': None,
    'test_reading_multibook_ics_page_parity': None, 'test_reading_open_graph_book': None,
    'test_author_names.DatosReales': None,   # una persona con una grafía: lo unifica normalize-reading-authors
    'test_titulo_dos_puntos.DosPuntos.test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos': None,
    'test_rutas_amazon_sin_bucles.RutasYaGuardadas.test_la_carga_repara_todo_el_catalogo': 'ruta_en_bucle',
    'test_reading_pvp_coherence': 'pvp_incoherente', 'test_reading_related_books': None, 'test_reading_taxonomy_derived': None,
    'test_published_book_jsonld_identity_parity': None, 'test_book_title_schema_consistency': None,
    'test_reading_category_invariants': None, 'test_book_heading_unique': None,
    'test_reading_texts.ReadingTextsTest.test_every_published_book_gets_its_own_reader_module': None,
    'test_reading_texts.ReadingTextsTest.test_families_and_modules_follow_the_evidence': None,
    'test_reading_texts.ReadingTextsTest.test_affines_share_audience_and_are_described_by_content_not_labels': None,
    'test_reading_texts.ReadingTextsTest.test_affines_survive_catalogue_growth': None,
    'test_atlas_integration_real_catalogue.RealCatalogueBridge.test_every_published_book_resolves_to_an_existing_page': None,
    'test_reading_taxonomy_children.ChildrenGenreTests.test_published_catalogue_has_no_adult_genre_on_children_or_seasons': None,
    'test_catalogue_index.CatalogueIndexTest.test_header_matches_the_pages': None,
    'test_catalogue_index.CatalogueIndexTest.test_every_row_has_the_attributes_of_its_static_card_at_the_same_position': None,
    'test_catalogue_index.CatalogueIndexTest.test_no_cover_flag_and_optional_columns_are_present': None,
}
# Familias (DATA_FAMILIES): humo y mercado por libro. Cada una dice qué regla repara lo que detecta.
FAMILIAS = {
    'test_amazon_published_copy_smoke': 'titulo_vacio',
    'test_market_*.py': None,   # precios y mercado: los reescribe el refresco, no la entrada
    'test_*_smoke.py': None,    # resto de humo: derivados o datos que solo un humano decide
}


def _sin_tumbar(regla, libro, hacer):
    """Una ficha con un tipo inesperado (un ASIN que es una lista, un ISBN con letras) no para el lote: esa regla se salta,
    la ficha se queda como estaba y el contrato de datos la aparta (02/01/2027: dos casos en la misma regla nueva)."""
    try:
        return hacer()
    except (TypeError, ValueError, AttributeError, KeyError, IndexError) as exc:
        print(f'::warning::La regla {regla.id} no puede leer {libro.get("id", "?")}: {type(exc).__name__}: {exc}', flush=True)
        return None


def motivo_de(regla, libro):
    return _sin_tumbar(regla, libro, lambda: regla.detecta(libro))


def _repara(regla, libro, contexto):
    if not regla.repara or not motivo_de(regla, libro):
        return 0
    antes = copy.deepcopy(libro)
    hechos = _sin_tumbar(regla, libro, lambda: regla.repara(libro, contexto))
    if hechos is None and libro != antes:  # a medias: vuelve a como estaba
        libro.clear()
        libro.update(antes)
    return hechos or 0


def reparar_uno_a_uno(libros, contexto=None):
    """Las reglas que miran un solo libro, sin las de lote: lo usa quien escribe unas pocas fichas fuera de la
    carga (publicación de Amazon). Devuelve {regla: libros reparados}."""
    contexto = contexto or Contexto(previos={}, recuperadores=())
    cuenta = {}
    for libro in libros:
        for regla in REGLAS.values():
            if _repara(regla, libro, contexto):
                cuenta[regla.id] = cuenta.get(regla.id, 0) + 1
    return cuenta


def reparar_de_lote(libros):
    """Las reglas que comparan cada libro con el resto: `libros` es el catálogo entero. Las pasan la carga (`reparar`) y
    la publicación de Amazon, que el 24/12 dejó la sinopsis de «Hirayasumi 10» en «La nobleza de las flores 21» y paró
    la carga siguiente. Una regla de lote nueva va aquí, no en quien llama. Devuelve {regla: libros reparados}."""
    cuenta = {'sinopsis_repetida': repara_sinopsis_repetida(libros),       # la sinopsis frente a las de todo el catálogo
              'editorial_grafia_unica': repara_grafia_de_editorial(libros),  # un sello, una grafía
              'titulo_sin_tilde': reading_titulos_tildes.repara_titulos_sin_tilde(libros),  # «Guia» → «Guía»
              'saga_sin_tilde': reading_titulos_tildes.repara_sagas_sin_tilde(libros),  # «CLASICA» → «CLÁSICA»
              'saga_numero_del_titulo': orden_sagas.corrige_numeros(libros)}  # el número impreso manda sobre el de Amazon
    return {regla: n for regla, n in cuenta.items() if n}


def reparar(libros, previos=None, recuperadores=()):
    """Repara en su sitio todo lo reparable de cada libro. Devuelve {regla: libros reparados}.
    Idempotente: un libro limpio sale idéntico. Corre antes de escribir data/ y antes de la puerta."""
    contexto = Contexto(previos=previos or {}, recuperadores=tuple(recuperadores))
    libros = [b for b in libros if isinstance(b, dict)]
    reading_normalizar.normalizar(libros)  # lo genérico (HTML, sinopsis, sustitución «�»…) ya probado por ensayo_carga
    return {**reparar_uno_a_uno(libros, contexto), **reparar_de_lote(libros)}


def sin_reparar(libro):
    """Reglas que el libro sigue incumpliendo tras reparar: lo que de verdad va a cuarentena."""
    return [(r.id, motivo) for r in REGLAS.values() if (motivo := motivo_de(r, libro))]


# --- aprendizaje ---------------------------------------------------------------------------------------------------
def regla_de(causa):
    """Identificador estable de la regla que apartó un libro (la causa agrupable de reading_quarantine.cause)."""
    m = re.search(r'contrato de datos ([^:(]+)', causa or '')
    return m.group(1).strip() if m else re.sub(r'\W+', '-', (causa or 'sin-causa').lower())[:60].strip('-')


def reglas_nuevas(apartados):
    """De lo apartado en esta carga, lo que NINGUNA regla reparable explica: el libro sigue incumpliendo algo
    que aquí no se sabe reparar (o el contrato rechaza algo que `detecta` no ve: regla nueva por reparar)."""
    nuevas = {}
    for h in apartados:
        libro = h.get('libro') or {}
        if sin_reparar(libro):
            continue  # lo explica una regla de REGLAS (irreparable: sin fuente): ya está registrada la regla
        regla = regla_de(h.get('causa') or h.get('motivo'))
        entrada = nuevas.setdefault(regla, {'regla': regla, 'ejemplo': f'{libro.get("id", "?")}: {str(h.get("motivo"))[:200]}', 'veces': 0})
        entrada['veces'] += 1
    return nuevas


def registrar_reglas_nuevas(root, apartados, hoy):
    """Deja en data/reading-reglas-por-reparar.json una entrada por regla nueva (la vigente, no un histórico: lo
    que ya no se aparta desaparece). Devuelve el contenido para el informe."""
    ruta = Path(root) / REGISTRO
    previo = {}
    if ruta.exists():
        previo = {e['regla']: e for e in json.loads(ruta.read_text(encoding='utf-8')).get('reglas', [])}
    actual = reglas_nuevas(apartados)
    for regla, entrada in actual.items():
        entrada['desde'] = previo.get(regla, {}).get('desde', hoy)
    salida = sorted(actual.values(), key=lambda e: e['regla'])
    if salida or ruta.exists():
        texto = json.dumps({'schema_version': 1, 'reglas': salida}, ensure_ascii=False, indent=2) + '\n'
        if not ruta.exists() or ruta.read_text(encoding='utf-8') != texto:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(texto, encoding='utf-8')
    return salida


def informe_reglas_nuevas(root):
    ruta = Path(root) / REGISTRO
    if not ruta.exists():
        return ''
    reglas = json.loads(ruta.read_text(encoding='utf-8')).get('reglas', [])
    return '\n'.join(f"[regla nueva por reparar] {e['regla']} × {e['veces']} (desde {e['desde']}): {e['ejemplo']}" for e in reglas)
