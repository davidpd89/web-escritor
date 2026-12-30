"""Qué textos guardados en este PC hace falta revalidar antes de publicar: los nuevos y los cambiados.

30/12: cada publicación revalidaba los 49.327 textos de libro (y 12.602 de autor) aunque el 98 % ya estuviera igual en
main. Tardaba más de cinco horas, con 2,5 GB ocupados y el disco saturado.

Un texto se salta si main ya lo tiene igual. Comprobarlo exige leer los dos ficheros, así que se apunta la fecha del
fichero local y la siguiente vez basta con listar la carpeta. Cada día se revalida además una trigésima parte, porque
el catálogo y las reglas del validador cambian aunque el texto no lo haga.
"""
import json
import os
import zlib
from datetime import date
from pathlib import Path

from meta_control import atomic_json

TURNOS = 30


def _leer(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _fechas(carpeta):
    """{nombre: fecha} de los JSON de la carpeta, sin abrir ninguno."""
    try:
        with os.scandir(carpeta) as entradas:
            return {e.name: e.stat().st_mtime_ns for e in entradas if e.name.endswith('.json')}
    except FileNotFoundError:
        return {}


def igual(guardado, publicado):
    """Lo publicado sale entero de lo guardado (al publicar solo se quitan campos internos como fuente_hash)."""
    return (isinstance(guardado, dict) and isinstance(publicado, dict) and bool(publicado)
            and all(k in guardado and guardado[k] == v for k, v in publicado.items()))


def por_revisar(local, publicados, estado, hoy=None):
    """Rutas de `local` que hay que validar y copiar a `publicados`; apunta en `estado` las que main ya tiene."""
    turno = (hoy or date.today()).toordinal() % TURNOS
    en_main = _fechas(publicados)
    previas = _leer(estado)
    previas = previas if isinstance(previas, dict) else {}
    vistas, rutas = {}, []
    for nombre, fecha in sorted(_fechas(local).items()):
        ruta = Path(local) / nombre
        if nombre in en_main and (previas.get(nombre) == fecha or igual(_leer(ruta), _leer(Path(publicados) / nombre))):
            vistas[nombre] = fecha
            if zlib.crc32(nombre.encode('utf-8')) % TURNOS != turno:
                continue
        rutas.append(ruta)
    atomic_json(Path(estado), vistas)
    return rutas
