"""De la ficha guardada (fase 2) al libro que publica la carga (fase 3 de docs/PROCESO-CARGA-LIBROS.md).

La carga (scripts/catalogo_amazon.py) ya sabe convertir un resultado de la API de Amazon en un libro de la web, con todas
sus reglas: idioma, autopublicados, materias, obras repetidas, portada y precios. Aquí la ficha leída se escribe con esa
misma forma, así que pasa por las mismas reglas sin buscar nada fuera.

`listo(isbn, asin, bloque, fila)` -> {'item', 'extra', 'ficha'}: `item` con la forma de la API; `extra` lo que la API no da
(sinopsis, edad, PVP); `ficha` lo que aplica después reading-amazon-audit.apply_ficha (saga, medidas, más vendidos…).
Nada de aquí lleva opiniones ni biografías: el fichero viaja por una rama pública.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from amazon_fichas_completas import ficha_de, portada_real  # noqa: E402
from amazon_listados_aplicar import SEP, rutas as rutas_del_listado, unir_rutas  # noqa: E402
from reading_amazon_market import euros_cents, ficha_disponibilidad, edge_format, key  # noqa: E402
from reading_sinopsis_idioma import idioma_de  # noqa: E402
from sinopsis_google_books import sinopsis_de  # noqa: E402

FICHERO = 'amazon-fichas.json'  # en la rama catalogo-estado
# Datos de page_ficha que apply_ficha lleva al libro. Fuera: autores_amazon (biografías) y los carruseles, que se
# traducen a libros del catálogo cuando el lector publica.
FICHA_VIAJA = ('edad', 'paginas', 'fecha_publicacion', 'saga', 'serie', 'mas_vendidos', 'migas', 'pvp_centimos', 'idioma', 'isbn13',
               'dimensiones_cm', 'peso_g', 'traductores', 'otros_papeles', 'ilustradores', 'disponibilidad_formatos', 'otros_idiomas', 'en_suscripcion')


def nodo(ruta):
    """['Infantil', 'Fantasía'] -> el nodo «Fantasía» con sus ancestros hasta «Categorías», como la API."""
    actual = {'displayName': 'Categorías', 'ancestor': {'displayName': 'Libros'}}
    for nombre in ruta:
        actual = {'displayName': nombre, 'contextFreeName': nombre, 'ancestor': actual}
    return actual


def formato_propio(bloque, fila):
    """Encuadernación de la ficha abierta: la opción marcada, la etiqueta de páginas («Tapa blanda: 256 páginas») o la
    del listado."""
    marcada = next((f.get('nombre') for f in bloque.get('formatos') or [] if f.get('seleccionado') and edge_format(f.get('nombre'))), None)
    etiqueta = next((k for k in bloque.get('detalles') or {} if edge_format(k)), None)
    return marcada or etiqueta or (fila or {}).get('formato') or ''


def oferta(cents, estado, pvp=None):
    precio = {'money': {'amount': cents / 100, 'currency': 'EUR'}}
    if pvp and pvp > cents:
        precio['savingBasis'] = {'money': {'amount': pvp / 100, 'currency': 'EUR'}}
    return {'listings': [{'condition': {'value': 'New'}, 'price': precio,
                          'availability': {'type': 'PREORDER' if estado == 'preventa' else 'IN_STOCK'}}]}


def listo(isbn, asin, bloque, fila=None, arbol=None):
    ficha = ficha_de(bloque)
    fila = fila or {}
    propio = formato_propio(bloque, fila)
    autores = {a['nombre'] for a in ficha.get('autores_amazon') or []}  # «Autor Ilustrador» también lo es: lo decide page_ficha
    contribuyentes = [{'name': c['nombre'], 'role': 'Autor' if c['nombre'].strip() in autores else c.get('rol') or 'Autor'}
                      for c in bloque.get('firma') or [] if c.get('nombre')]
    comun = {'title': {'displayValue': bloque.get('titulo') or ''},
             'byLineInfo': {'contributors': contribuyentes, 'manufacturer': {'displayValue': ficha.get('editorial') or ''}}}
    idiomas = [{'displayValue': i.strip(), 'type': 'Publicado'} for i in (ficha.get('idioma') or '').split(',') if i.strip()]
    contenido = {'languages': {'displayValues': idiomas}, 'publicationDate': {'displayValue': ficha.get('fecha_publicacion') or ''}}
    if ficha.get('paginas'):
        contenido['pagesCount'] = {'displayValue': ficha['paginas']}
    # Géneros: las migas de la ficha y las categorías en que lo vio el listado. Los puestos en más vendidos nombran
    # géneros más concretos.
    migas = SEP.join(m for m in ficha.get('migas') or [] if key(m) != 'libros')
    categorias = unir_rutas([migas] if migas else [], rutas_del_listado(fila.get('nodos'), arbol or {}))
    rutas = [c.split(SEP) for c in categorias]
    rutas += [[m['categoria']] for m in ficha.get('mas_vendidos') or [] if key(m['categoria']) not in ('libros', 'tienda kindle')]
    pares = [(f, i) for i in bloque.get('formatos') or [] if isinstance(i, dict) and i.get('asin') and (f := edge_format(i.get('nombre')))]
    estados = {e['asin']: e['estado'] for e in ficha_disponibilidad(pares, bloque.get('disponibilidad'))}
    preventa = 'preventa' if ficha.get('preventa') else 'amazon'
    item = {'asin': asin, 'itemInfo': {**comun, 'contentInfo': contenido, 'classifications': {'binding': {'displayValue': propio}},
                                       'externalIds': {'eans': {'displayValues': [isbn]}}},
            'browseNodeInfo': {'browseNodes': [nodo(r) for r in rutas]}}
    portada = portada_real(bloque.get('portada')) or portada_real(fila.get('imagen'))
    if portada:
        item['images'] = {'primary': {'large': {'url': f'https://m.media-amazon.com/images/I/{portada}.jpg'}}}
    marcado = next((i for _, i in pares if i.get('seleccionado')), {})
    cents = euros_cents(marcado.get('precio')) or euros_cents(bloque.get('precio'))
    if cents and estados.get(asin, preventa) in ('amazon', 'preventa'):
        item['offersV2'] = oferta(cents, preventa, ficha.get('pvp_centimos'))
    otras = []
    for fmt, i in pares:
        precio = euros_cents(i.get('precio'))
        if fmt == 'ebook' and i['asin'] != asin and precio and not i.get('socio') and estados.get(i['asin']) in ('amazon', 'preventa'):
            otras.append({'asin': i['asin'], 'offersV2': oferta(precio, estados[i['asin']]),
                          'itemInfo': {**comun, 'classifications': {'binding': {'displayValue': i['nombre']}},
                                       'contentInfo': {'languages': contenido['languages']}}})
    extra = {}
    textos = sinopsis_de(bloque.get('sinopsis') or bloque.get('descripcion') or '')
    if textos and not any(idioma_de(t) for t in textos):
        extra['sinopsis_breve'], extra['sinopsis_completa'] = textos
    return {'item': item, 'otras': otras, 'extra': extra, 'categorias': categorias, 'ficha': {k: ficha[k] for k in FICHA_VIAJA if k in ficha}}
