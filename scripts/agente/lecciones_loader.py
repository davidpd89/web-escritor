#!/usr/bin/env python3
"""Lector único del registro de lecciones (docs/decisiones/0001-metodo-de-trabajo.md).

Formato: config/lecciones/<id>.json (una lección por fichero, para que dos PR que añaden lecciones distintas no
choquen) y config/lecciones/_meta.json con `_doc` y `prohibido_en_instrucciones`. Por compatibilidad de lectura,
si todavía existe el antiguo config/lecciones.json se lee también y sus lecciones se suman a las del directorio.

    from lecciones_loader import cargar
    datos = cargar(raiz)   # {'_doc': str, 'lecciones': [...ordenadas por id...], 'prohibido_en_instrucciones': [...]}

Un id repetido (entre ficheros o entre directorio y json viejo) o un fichero cuyo nombre no es su id es un error.
"""
import json
from pathlib import Path

META = '_meta.json'


def _leer(ruta):
    return json.loads(Path(ruta).read_text(encoding='utf-8'))


def cargar(raiz):
    config = Path(raiz) / 'config'
    carpeta, viejo = config / 'lecciones', config / 'lecciones.json'
    doc, prohibido, lecciones, origen = '', [], {}, {}

    def sumar(leccion, de):
        if leccion['id'] in lecciones:
            raise ValueError(f"id de lección repetido: {leccion['id']} ({origen[leccion['id']]} y {de})")
        lecciones[leccion['id']], origen[leccion['id']] = leccion, de

    if viejo.is_file():
        datos = _leer(viejo)
        doc, prohibido = datos.get('_doc', ''), list(datos.get('prohibido_en_instrucciones', []))
        for leccion in datos.get('lecciones', []):
            sumar(leccion, 'config/lecciones.json')
    if carpeta.is_dir():
        meta = carpeta / META
        if meta.is_file():
            datos = _leer(meta)
            doc = datos.get('_doc', doc)
            prohibido += datos.get('prohibido_en_instrucciones', [])
        for fichero in sorted(carpeta.glob('*.json')):
            if fichero.name == META:
                continue
            leccion = _leer(fichero)
            if leccion.get('id') != fichero.stem:
                raise ValueError(f"{fichero.name}: el nombre del fichero debe ser el id de la lección ({leccion.get('id')})")
            sumar(leccion, f'config/lecciones/{fichero.name}')
    if not lecciones and not viejo.is_file() and not carpeta.is_dir():
        raise FileNotFoundError('no hay config/lecciones/ ni config/lecciones.json')
    return {'_doc': doc, 'lecciones': [lecciones[i] for i in sorted(lecciones)], 'prohibido_en_instrucciones': prohibido}
