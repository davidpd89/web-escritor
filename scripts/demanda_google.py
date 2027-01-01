"""Cuántas veces enseña Google cada ficha: las IA escriben primero de lo que ya se busca.

El informe es el de cada lunes (gsc-sitemaps.yml). `renovar` lo baja como mucho una vez por semana, al preparar la lista
de las IA; `impresiones` solo lee lo guardado: sin fichero no hay demanda y el orden es el de siempre."""
from __future__ import annotations

import datetime as dt
import subprocess
from urllib.parse import urlsplit

import resenas_lectores

DIAS = 7
FICHERO = 'demanda-paginas.json'
SECCIONES = ('autores', 'libros', 'editoriales', 'en-pantalla', 'sagas')


def de_informe(informe):
    """{seccion: {slug: impresiones}} de /recomendaciones/<sección>/<slug>/; las anclas (#sagas) cuentan para su ficha."""
    suma = {s: {} for s in SECCIONES}
    for fila in informe.get('todas_las_paginas') or []:
        partes = urlsplit(fila['keys'][0]).path.strip('/').split('/')
        if len(partes) == 3 and partes[0] == 'recomendaciones' and partes[1] in suma:
            seccion = suma[partes[1]]
            seccion[partes[2]] = seccion.get(partes[2], 0) + int(fila.get('impressions') or 0)
    return suma


def renovar(base=None, bajar=None):
    ruta = (base or resenas_lectores.almacen()) / FICHERO
    guardado = resenas_lectores.leer(ruta, {}) or {}
    # Una sección recién añadida no espera al lunes siguiente.
    if set(SECCIONES) <= set(guardado.get('paginas') or {}) \
            and guardado.get('fecha', '') > (dt.date.today() - dt.timedelta(days=DIAS)).isoformat():
        return False
    try:
        paginas = de_informe((bajar or resenas_lectores.bajar_informe)())
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        print(f'  búsquedas de Google sin renovar: {type(exc).__name__}', flush=True)
        return False
    if not any(paginas.values()):
        return False
    resenas_lectores.escribir(ruta, {'fecha': dt.date.today().isoformat(), 'paginas': paginas})
    return True


def impresiones(seccion, base=None):
    guardado = resenas_lectores.leer((base or resenas_lectores.almacen()) / FICHERO, {}) or {}
    return (guardado.get('paginas') or {}).get(seccion) or {}
