"""Lo que los listados de Amazon (scripts/amazon_listados.py: novedades y fondo de catálogo) dicen de los libros que
ya están en el catálogo, convertido en registros como los de la ficha /dp/ (scripts/reading-amazon-audit.py), para
que la publicación los aplique por el mismo camino: formatos con su ASIN, precio donde no hay, PVP, valoración con
su número de opiniones y portada real donde la nuestra es generada. Pasan los mismos filtros (otra edición, ASIN
ajenos) porque los aplica el mismo código.

La ficha manda sobre el listado: el listado solo rellena lo que la ficha no trae, y la valoración si la vio después.

Los departamentos donde el listado vio cada libro, con el árbol de nombres del barredor, llegan al libro como
`categorias_amazon` («Infantil > Fantasía»): son las etiquetas de la tienda, que los textos usan como evidencia
para clasificar sin deducir. Si la mayoría de esas ramas son infantiles, el libro queda con `publico_amazon`, como
hace el barrido de precios con las ramas de la API. Los libros a los que el listado no llega reciben su fila (solo la
ruta) de la búsqueda suelta por ISBN del lector (scripts/amazon_isbn_sueltos.py), por este mismo camino.
"""
import re
from datetime import date

import amazon_listados
from reparar_en_origen import fecha_publicacion_imposible
from reading_amazon_market import asin_from_url, EDGE_SKIP, FORMAT_COVER_FORMATS, FORMAT_ORDER, POCKET, edge_format, isbn10, key
from reading_taxonomy import CHILD_ID, CHILD_ROOTS, normalize_text

PORTADA = 'https://m.media-amazon.com/images/I/{}.jpg'
SEP = ' > '
MAX_RUTAS = 8  # un libro listado en más departamentos se queda con las rutas más finas


def rutas(nodos, arbol):
    """Nodos del listado -> rutas de nombres desde el departamento de primer nivel, sin «Libros». Una ruta que es
    el principio de otra se quita: cuenta la más fina."""
    hechas = set()
    for nodo in nodos or ():
        nombres, actual, vistos = [], nodo, set()
        while True:
            dato = arbol.get(actual)
            if not dato or not dato.get('padre'):
                break
            if actual in vistos:  # antepasado de sí mismo: el árbol está mal ahí y no hay ruta que dar
                nombres = []
                break
            vistos.add(actual)
            nombres.append(str(dato.get('nombre') or '').strip())
            actual = dato['padre']
        if nombres and all(nombres):
            hechas.add(SEP.join(reversed(nombres)))
    return unir_rutas(hechas)


def unir_rutas(*fuentes):
    """Rutas de varias fuentes (listado, ficha, API) en una lista: sin repetir, sin las que son el principio de otra y en
    orden fijo. Todas las fuentes suman con esta regla: si cada una pusiera las suyas, el libro cambiaría cada noche."""
    hechas = {r for fuente in fuentes for r in fuente or ()}
    finas = [r for r in hechas if not any(o != r and o.startswith(r + SEP) for o in hechas)]
    return sorted(finas, key=lambda r: (-r.count(SEP), r))[:MAX_RUTAS]


def rutas_de_nodos(item):
    """Rutas de un artículo de la API de Amazon (`browseNodeInfo.browseNodes` con sus antepasados), con los mismos nombres
    que las migas de la ficha: lo que cuelga de Libros > Categorías. Las demás ramas (tiendas de sellos, «Libros
    físicos») no son géneros. 25/12/2026: el barrido de precios ya pedía los nodos y los tiraba; 20.000 de 29.768 libros
    esperaban a que un navegador leyera su ficha para tener categorías."""
    hechas = set()
    info = item.get('browseNodeInfo') if isinstance(item, dict) else None
    nodos = info.get('browseNodes') if isinstance(info, dict) else None
    for nodo in nodos if isinstance(nodos, list) else ():
        nombres, actual = [], nodo
        for _ in range(64):
            if not isinstance(actual, dict):
                break
            nombre = ' '.join(str(actual.get('displayName') or '').split())
            if normalize_text(nombre) == 'categorias':
                if nombres and all(nombres):
                    hechas.add(SEP.join(reversed(nombres)))
                break
            nombres.append(nombre)
            actual = actual.get('ancestor')
    return unir_rutas(hechas)


def infantil(categorias):
    """Mayoría de ramas infantiles, con la regla de reading_taxonomy.node_audience (dos o más, o todas)."""
    raices = [normalize_text(r.split(SEP)[0]) for r in categorias]
    ninos = sum(r in CHILD_ROOTS for r in raices)
    otras = len(raices) - ninos
    return ninos > otras and (ninos >= 2 or not otras)


def formato(nombre):
    """Nombre del formato en la tarjeta -> el nuestro. El bolsillo es otra edición con otro precio: solo cuenta si el
    catálogo lo tiene como formato propio; nunca ocupa la tapa blanda."""
    k = key(nombre or '')
    if k in EDGE_SKIP:
        return None
    if k == POCKET:
        return 'bolsillo' if 'bolsillo' in FORMAT_ORDER else None
    return edge_format(nombre)


def puntuacion(texto):
    try:
        valor = float(str(texto).replace(',', '.'))
    except (TypeError, ValueError):
        return None
    return valor if 0 < valor <= 5 else None


def mas_vendido(fila):
    """La insignia «Más vendido» de la tarjeta es el nº 1 de Amazon en `insignia_en` (su departamento): misma forma que
    los puestos de la ficha (`mas_vendidos`), para que lleguen al libro por el mismo camino (apply_ficha_completa).
    «Oferta flash» y «Finaliza en» son ofertas del día, no del libro: no se guardan."""
    es = fila.get('insignia_tipo') == 'BEST_SELLER' or str(fila.get('insignia') or '').strip().casefold() == 'más vendido'
    categoria = str(fila.get('insignia_en') or '').strip()
    return {'puesto': 1, 'categoria': categoria} if es and categoria else None


def registro(fila, arbol=None):
    """Fila del listado -> registro con la forma del de la ficha (estado, asin, fecha, amazon, ficha, valoracion...).
    Con el árbol de departamentos, también sus `categorias_amazon`."""
    asin, visto = fila.get('asin'), fila.get('visto')
    if not asin or not visto:
        return None
    try:
        date.fromisoformat(visto)
    except ValueError:
        return None
    formatos = fila.get('formatos') or [{'asin': asin, 'nombre': fila.get('formato'),
                                         'precio_centimos': fila.get('precio_centimos'),
                                         'pvp_centimos': fila.get('pvp_centimos')}]
    amazon, precios, pvp, incluidos = {}, {}, None, {}
    for f in formatos:
        fmt = formato(f.get('nombre'))
        if not fmt or not f.get('asin') or fmt in amazon:
            continue
        amazon[fmt] = f['asin']
        if f.get('suscripcion') and fmt in ('ebook', 'audiolibro'):  # las filas anteriores al 25/12 no lo dicen: solo suma
            incluidos[fmt] = True
        # La tarjeta da de Audible el precio de socio (26/12: 322 de 1.094 audiolibros publicados enseñaban justo el 70 %
        # del público). El de compra solo está en la ficha del audiolibro (audible_public_price): el de aquí no se usa.
        if fmt != 'audiolibro' and isinstance(f.get('precio_centimos'), int):
            precios[fmt] = f['precio_centimos']
        if f['asin'] == asin and isinstance(f.get('pvp_centimos'), int):
            pvp = f['pvp_centimos']
    categorias = rutas(fila.get('nodos'), arbol) if arbol else []
    if not amazon and not categorias:  # la fila de una ficha buscada por ISBN puede traer solo su ruta
        return None
    nuevo = {'estado': 'ok', 'asin': asin, 'fecha': visto + 'T00:00:00', 'fuente': 'listado', 'amazon': amazon,
             'ficha': {'precios': precios, 'precios_fecha': {f: visto for f in precios},
                       **({'pvp_centimos': pvp} if pvp else {})}}
    if (nota := puntuacion(fila.get('valoracion'))) is not None:
        nuevo['valoracion'] = {'puntuacion': nota, 'numero_valoraciones': int(fila.get('opiniones') or 0)}
    if fila.get('imagen'):
        nuevo['portada_amazon'] = PORTADA.format(fila['imagen'])
        # La imagen de la tarjeta es la de su ASIN: si es el Kindle o el audiolibro, es la portada de ese formato.
        propias = {fmt: {'asin': asin, 'url': nuevo['portada_amazon']} for fmt in FORMAT_COVER_FORMATS if amazon.get(fmt) == asin}
        if propias:
            nuevo['portadas_formato'] = propias
    if incluidos:
        nuevo['ficha'].update(en_suscripcion=incluidos, en_suscripcion_fecha=visto)
    if (puesto := mas_vendido(fila)):
        nuevo['ficha']['mas_vendidos'] = [puesto]
        # El día en que se vio el distintivo (trozo de más vendidos), no el de la fila del orden por fecha.
        nuevo['ficha']['mas_vendidos_fecha'] = fila.get('insignia_visto') or visto
    if categorias:
        nuevo['categorias_amazon'] = categorias
    return nuevo


def con_fecha(registro_listado, fila, isbn):
    """La fecha de publicación de la tarjeta, para que un lanzamiento que Amazon mueve se actualice sin reabrir la ficha
    (apply_ficha_completa la filtra igual que la de la ficha). Solo si la tarjeta es la de este ISBN (`fecha_propia` y
    su ASIN es el ISBN-10): la de otro formato trae la fecha de otra edición. Una fecha de relleno no pisa nada."""
    fecha = str(fila.get('fecha') or '')
    if (fila.get('fecha_propia') and fila.get('asin') == isbn10(isbn) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha)
            and fecha != '1900-01-01' and not fecha_publicacion_imposible({'fecha_publicacion': fecha})):
        registro_listado['ficha'].update(isbn13=isbn, fecha_publicacion=fecha)


def unir(ficha, listado):
    """La ficha manda; el listado añade formatos, precios, PVP y portada que la ficha no trae, y la valoración si es
    más reciente (con su propia fecha, para que caduque cuando toca)."""
    if not ficha or ficha.get('estado') != 'ok':
        return listado
    junto = dict(ficha)
    junto['amazon'] = {**listado['amazon'], **(ficha.get('amazon') or {})}
    datos = dict(ficha.get('ficha') or {})
    # El precio más reciente de los dos, con su fecha y solo si es el mismo ASIN (el listado no da precio de audiolibro).
    # Cada precio conserva su propia fecha: se une más de una vez (fila del listado y repesca por ASIN).
    dia = str(ficha.get('fecha') or '')[:10]
    precios = dict(datos.get('precios') or {})
    fechas = {f: (datos.get('precios_fecha') or {}).get(f, dia) for f in precios}
    for fmt, centimos in listado['ficha']['precios'].items():
        visto = listado['ficha']['precios_fecha'][fmt]
        if fmt not in precios or (visto > fechas[fmt] and listado['amazon'].get(fmt) == junto['amazon'].get(fmt)):
            precios[fmt], fechas[fmt] = centimos, visto
    datos.update(precios=precios, precios_fecha=fechas)
    nueva = listado['ficha'].get('fecha_publicacion')
    if nueva and datos.get('isbn13') == listado['ficha']['isbn13'] and listado['fecha'][:10] > dia:
        datos['fecha_publicacion'] = nueva
    if not datos.get('pvp_centimos') and listado['ficha'].get('pvp_centimos'):
        datos['pvp_centimos'] = listado['ficha']['pvp_centimos']
    # La insignia del listado entra si la ficha no trae puestos o si el listado la vio después, con su propia fecha
    # (la del registro es la de la ficha y la insignia caduca a los BESTSELLER_DAYS).
    visto_insignia = str(listado['ficha'].get('mas_vendidos_fecha') or listado['fecha'])[:10]
    if listado['ficha'].get('mas_vendidos') and (not datos.get('mas_vendidos')
                                                 or visto_insignia > str(ficha.get('fecha'))[:10]):
        datos['mas_vendidos'] = listado['ficha']['mas_vendidos']
        datos['mas_vendidos_fecha'] = visto_insignia
    if (sus := listado['ficha'].get('en_suscripcion')) and (not datos.get('en_suscripcion') or listado['fecha'][:10] > str(ficha.get('fecha'))[:10]):
        datos.update(en_suscripcion={**(datos.get('en_suscripcion') or {}), **sus}, en_suscripcion_fecha=listado['ficha']['en_suscripcion_fecha'])
    junto['ficha'] = datos
    if listado.get('categorias_amazon'):
        junto['categorias_amazon'] = listado['categorias_amazon']
    if not junto.get('portada_amazon') and listado.get('portada_amazon'):
        junto['portada_amazon'] = listado['portada_amazon']
    if listado.get('portadas_formato'):  # la de la ficha manda
        junto['portadas_formato'] = {**listado['portadas_formato'], **(ficha.get('portadas_formato') or {})}
    if listado.get('valoracion') and (not ficha.get('valoracion') or listado['fecha'][:10] > str(ficha.get('fecha'))[:10]):
        junto['valoracion'] = listado['valoracion']
        junto['valoracion_fecha'] = listado['fecha']
    return junto


def filas_locales():
    """Novedades y fondo del barredor de este equipo, la fila vista más tarde de cada libro, con el distintivo «Más
    vendido» del trozo diario en el orden por defecto (amazon_listados.MAS_VENDIDOS): el orden por fecha no lo pinta,
    así que una fila más reciente sin él no lo borra; caduca a los MV_GUARDAR días sin verlo."""
    filas = amazon_listados.leer_fondo()
    for isbn, fila in amazon_listados._leer(amazon_listados.SALIDA, {}).items():
        if fila.get('visto', '') >= (filas.get(isbn) or {}).get('visto', ''):
            filas[isbn] = fila
    return con_mas_vendidos(filas, amazon_listados.leer_mas_vendidos())


INSIGNIA = ('insignia', 'insignia_tipo', 'insignia_en')


def con_mas_vendidos(filas, mas_vendidos):
    """Pone en cada fila el distintivo visto en el trozo de más vendidos, con el día en que se vio (`insignia_visto`);
    la fila del trozo manda si es la más reciente (el libro que no tenía fila la toma entera) y los departamentos se
    suman."""
    filas = filas.copy()  # sin pasar a dict: las del fondo (amazon_listados.Filas) van como texto por la memoria
    for isbn, mv in mas_vendidos.items():
        base = filas.get(isbn) or {}
        junto = {**base, **mv} if mv.get('visto', '') >= base.get('visto', '') else {
            **base, **{k: mv[k] for k in INSIGNIA if mv.get(k)}}
        nodos = sorted(set(base.get('nodos') or []) | set(mv.get('nodos') or []))
        filas[isbn] = {**junto, **({'nodos': nodos} if nodos else {}), 'insignia_visto': mv.get('visto')}
    return filas


def arbol_local():
    """Árbol de departamentos (nodo -> nombre y padre) que el barredor de este equipo fue apuntando."""
    return amazon_listados.arbol_completo()


def aplicar_categorias(book, record):
    """Pone las rutas de Amazon en el libro y, si dominan las infantiles, `publico_amazon`; devuelve qué cambió."""
    if not record.get('categorias_amazon'):
        return set()
    categorias = unir_rutas(book.get('categorias_amazon'), record['categorias_amazon'])
    puestos = set()
    if book.get('categorias_amazon') != categorias:
        book['categorias_amazon'] = list(categorias)
        puestos.add('categorias')
    if infantil(categorias) and book.get('publico_amazon') != CHILD_ID:
        book['publico_amazon'] = CHILD_ID
        puestos.add('publico')
    return puestos


def registro_de_precio(fmt, oferta):
    """Precio de una oferta preguntada por su ASIN (amazon_lotes) con la forma de un registro del listado."""
    asin, visto = oferta['asin'], oferta['visto']
    return {'estado': 'ok', 'asin': asin, 'fecha': visto + 'T00:00:00', 'fuente': 'listado', 'amazon': {fmt: asin},
            'ficha': {'precios': {fmt: oferta['precio_centimos']}, 'precios_fecha': {fmt: visto}}}


def combinar(fichas, filas, libros, arbol=None, precios=None):
    """Registros de la ficha por id de libro + los del listado de los libros del catálogo (por ISBN-13)."""
    por_isbn = {b['isbn13']: b['id'] for b in libros if b.get('isbn13') and b.get('id')}
    junto = dict(fichas)
    for isbn, fila in filas.items():
        if (bid := por_isbn.get(isbn)) and (nuevo := registro(fila, arbol)):
            con_fecha(nuevo, fila, isbn)
            junto[bid] = unir(junto.get(bid), nuevo)
    if precios is None:
        precios = amazon_listados._leer(amazon_listados.PRECIOS_ASIN, {})
    # Solo para el ASIN que la oferta del libro tiene hoy: si cambió desde que se preguntó, ese precio es de otra edición.
    actuales = {b.get('id'): {(o.get('formato'), asin_from_url(o.get('fuente_url') or o.get('url')))
                              for o in b.get('formatos_compra') or []} for b in libros}
    for isbn, ofertas in precios.items():
        if bid := por_isbn.get(isbn):
            for fmt, oferta in ofertas.items():
                if oferta.get('precio_centimos') and (fmt, oferta.get('asin')) in actuales[bid]:
                    junto[bid] = unir(junto.get(bid), registro_de_precio(fmt, oferta))
    return junto


def autores_amazon(filas, libros, autores):
    """Da `amazon_autor_id` a los autores del catálogo que aún no lo tienen, con el enlace /e/ID que la tarjeta del
    listado pone en cada autor de un libro del catálogo. Como enrich-amazon-author-ids.py con la ficha: solo si el
    nombre del enlace coincide (sin tildes ni mayúsculas) con un autor de ese libro y con una sola ficha de autor; si
    dos tarjetas dan IDs distintos al mismo autor (homónimos), no se pone ninguno. Devuelve cuántos lo ganaron.
    De ese ID cuelgan la foto y la biografía del lector de páginas de autor (amazon_autores.py)."""
    por_isbn = {b['isbn13']: b for b in libros if b.get('isbn13') and b.get('estado') == 'publicado'}
    sin_id = {}
    for autor in autores:
        if autor.get('nombre') and not autor.get('amazon_autor_id'):
            sin_id.setdefault(normalize_text(autor['nombre']), []).append(autor)
    vistos = {}
    for isbn, fila in filas.items():
        libro = por_isbn.get(isbn)
        if not libro:
            continue
        del_libro = {normalize_text(n) for n in libro.get('autores') or [] if n}
        for a in fila.get('autores') or []:
            nombre, ident = normalize_text(a.get('nombre') or ''), a.get('id')
            if ident and nombre in del_libro and len(sin_id.get(nombre, ())) == 1:
                vistos.setdefault(nombre, set()).add(ident)
    puestos = 0
    for nombre, ids in vistos.items():
        if len(ids) == 1:
            sin_id[nombre][0]['amazon_autor_id'] = next(iter(ids))
            puestos += 1
    return puestos
