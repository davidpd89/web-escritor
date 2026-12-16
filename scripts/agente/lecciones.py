#!/usr/bin/env python3
"""Registro de lecciones: un fichero por lección en config/lecciones/<id>.json (16/12/2026).

Antes era un único config/lecciones.json y cada PR que añadía una lección chocaba con todas las demás abiertas
(cuatro conflictos la misma noche, #2323/#2324/#2328/#2329). Con un fichero por lección dos PR solo chocan si
tocan la misma lección. `_registro.json` guarda lo común (_doc y prohibido_en_instrucciones).

    from scripts.agente.lecciones import cargar   # o importlib desde la ruta
    datos = cargar()   # {'_doc': ..., 'lecciones': [...], 'prohibido_en_instrucciones': [...]}
"""
from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CARPETA = RAIZ / 'config' / 'lecciones'
REGISTRO = '_registro.json'


def cargar(carpeta: Path = CARPETA) -> dict:
    """Mismo formato que el antiguo config/lecciones.json; lecciones ordenadas por nombre de fichero."""
    comun = json.loads((carpeta / REGISTRO).read_text(encoding='utf-8'))
    lecciones = []
    for p in sorted(carpeta.glob('*.json')):
        if p.name == REGISTRO:
            continue
        leccion = json.loads(p.read_text(encoding='utf-8'))
        leccion['_fichero'] = p.name
        lecciones.append(leccion)
    return {'_doc': comun.get('_doc', ''), 'lecciones': lecciones,
            'prohibido_en_instrucciones': comun.get('prohibido_en_instrucciones', [])}


def escribir(leccion: dict, carpeta: Path = CARPETA) -> Path:
    """Guarda una lección en <id>.json (indent 2, LF, UTF-8 sin escapar)."""
    datos = {k: v for k, v in leccion.items() if not k.startswith('_')}
    p = carpeta / f"{datos['id']}.json"
    p.write_bytes((json.dumps(datos, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return p
