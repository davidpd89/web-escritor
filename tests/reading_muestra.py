"""Muestra del catálogo con todos los tipos de página del builder, para contratos que solo necesitan las rutas.

Renderizar los 22.000 libros para saber qué rutas escribe el builder costaba 514 s en la puerta (10/12) y crecía con
el catálogo. Los tipos de página no dependen del tamaño: basta con libros de cada clase y con autores y sellos que
paginan (más de CATALOGUE_PAGE_SIZE libros).
"""
from __future__ import annotations

from collections import Counter

PRIMEROS = 400


def rutas_del_builder(builder, raiz, catalogo: dict) -> dict:
    """render_outputs sobre la muestra. Las fichas que la muestra deja fuera siguen en disco: su aviso de
    «fichas fuera de los datos» no aplica aquí (solo se piden las rutas), el resto de validaciones sí."""
    original = builder.require

    def require(cond, message, **kw):
        if message.startswith('Hay fichas existentes fuera de los datos'):
            return None
        return original(cond, message, **kw)

    builder.require = require
    try:
        return builder.render_outputs(raiz, muestra_catalogo(catalogo, builder.CATALOGUE_PAGE_SIZE))[1]
    finally:
        builder.require = original


def muestra_catalogo(catalogo: dict, tam_pagina: int = 96) -> dict:
    libros = catalogo['libros']
    ids = {x['id'] for x in libros[:PRIMEROS]}
    # Todas las categorías con al menos un libro, para que ninguna página de categoría quede fuera.
    vistas = set()
    for rel in catalogo.get('libro_categorias', []):
        if rel['categoria_id'] not in vistas:
            vistas.add(rel['categoria_id'])
            ids.add(rel['libro_id'])
    # Un autor y un sello que paginan (los más pequeños que pasan de una página: muestra corta).
    autores = Counter(a for x in libros for a in (x.get('autores') or []))
    sellos = Counter(x.get('editorial_slug') for x in libros if x.get('editorial_slug'))
    for cuenta, clave in ((autores, 'autores'), (sellos, 'editorial_slug')):
        paginan = sorted((n, k) for k, n in cuenta.items() if n > tam_pagina)
        for n, k in paginan[:2]:
            ids.update(x['id'] for x in libros
                       if (k in (x.get(clave) or []) if clave == 'autores' else x.get(clave) == k))
    # Un libro de cada estado, formato e idioma, por si alguno cambia la ruta o el destino.
    for campo in ('estado', 'formato_edicion', 'idioma', 'edad_recomendada'):
        vistos = set()
        for x in libros:
            v = str(x.get(campo))
            if v not in vistos:
                vistos.add(v)
                ids.add(x['id'])
    salida = dict(catalogo)
    salida['libros'] = [x for x in libros if x['id'] in ids]
    salida['libro_categorias'] = [r for r in catalogo.get('libro_categorias', []) if r['libro_id'] in ids]
    return salida
