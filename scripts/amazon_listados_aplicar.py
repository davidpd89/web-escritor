"""Lo que los listados de Amazon (scripts/amazon_listados.py: novedades y fondo de catálogo) dicen de los libros que
ya están en el catálogo, convertido en registros como los de la ficha /dp/ (scripts/reading-amazon-audit.py), para
que la publicación los aplique por el mismo camino: formatos con su ASIN, precio donde no hay, PVP, valoración con
su número de opiniones y portada real donde la nuestra es generada. Pasan los mismos filtros (otra edición, ASIN
ajenos) porque los aplica el mismo código.

La ficha manda sobre el listado: el listado solo rellena lo que la ficha no trae, y la valoración si la vio después.
"""
from datetime import date

import amazon_listados
from reading_amazon_market import EDGE_SKIP, FORMAT_ORDER, POCKET, edge_format, key

PORTADA = 'https://m.media-amazon.com/images/I/{}.jpg'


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


def registro(fila):
    """Fila del listado -> registro con la forma del de la ficha (estado, asin, fecha, amazon, ficha, valoracion...)."""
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
    amazon, precios, pvp = {}, {}, None
    for f in formatos:
        fmt = formato(f.get('nombre'))
        if not fmt or not f.get('asin') or fmt in amazon:
            continue
        amazon[fmt] = f['asin']
        if isinstance(f.get('precio_centimos'), int):
            precios[fmt] = f['precio_centimos']
        if f['asin'] == asin and isinstance(f.get('pvp_centimos'), int):
            pvp = f['pvp_centimos']
    if not amazon:
        return None
    nuevo = {'estado': 'ok', 'asin': asin, 'fecha': visto + 'T00:00:00', 'fuente': 'listado', 'amazon': amazon,
             'ficha': {'precios': precios, **({'pvp_centimos': pvp} if pvp else {})}}
    if (nota := puntuacion(fila.get('valoracion'))) is not None:
        nuevo['valoracion'] = {'puntuacion': nota, 'numero_valoraciones': int(fila.get('opiniones') or 0)}
    if fila.get('imagen'):
        nuevo['portada_amazon'] = PORTADA.format(fila['imagen'])
    return nuevo


def unir(ficha, listado):
    """La ficha manda; el listado añade formatos, precios, PVP y portada que la ficha no trae, y la valoración si es
    más reciente (con su propia fecha, para que caduque cuando toca)."""
    if not ficha or ficha.get('estado') != 'ok':
        return listado
    junto = dict(ficha)
    junto['amazon'] = {**listado['amazon'], **(ficha.get('amazon') or {})}
    datos = dict(ficha.get('ficha') or {})
    datos['precios'] = {**listado['ficha']['precios'], **(datos.get('precios') or {})}
    if not datos.get('pvp_centimos') and listado['ficha'].get('pvp_centimos'):
        datos['pvp_centimos'] = listado['ficha']['pvp_centimos']
    junto['ficha'] = datos
    if not junto.get('portada_amazon') and listado.get('portada_amazon'):
        junto['portada_amazon'] = listado['portada_amazon']
    if listado.get('valoracion') and (not ficha.get('valoracion') or listado['fecha'][:10] > str(ficha.get('fecha'))[:10]):
        junto['valoracion'] = listado['valoracion']
        junto['valoracion_fecha'] = listado['fecha']
    return junto


def filas_locales():
    """Novedades y fondo del barredor de este equipo, la fila vista más tarde de cada libro."""
    filas = amazon_listados.leer_fondo()
    for isbn, fila in amazon_listados._leer(amazon_listados.SALIDA, {}).items():
        if fila.get('visto', '') >= (filas.get(isbn) or {}).get('visto', ''):
            filas[isbn] = fila
    return filas


def combinar(fichas, filas, libros):
    """Registros de la ficha por id de libro + los del listado de los libros del catálogo (por ISBN-13)."""
    por_isbn = {b['isbn13']: b['id'] for b in libros if b.get('isbn13') and b.get('id')}
    junto = dict(fichas)
    for isbn, fila in filas.items():
        if (bid := por_isbn.get(isbn)) and (nuevo := registro(fila)):
            junto[bid] = unir(junto.get(bid), nuevo)
    return junto
