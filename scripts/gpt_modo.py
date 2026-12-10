"""Modo de ChatGPT web (instant o high) de cada proceso, leído de config/gpt-modos.json.

`GPT_MODO` en el entorno manda sobre el fichero. Un proceso que no está en el fichero usa `por_defecto`.
gpt-consulta.mjs hace la misma búsqueda con `GPT_PROCESO`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / 'config' / 'gpt-modos.json'
MODOS = ('instant', 'high')


def modo(proceso: str, config: Path = CONFIG) -> str:
    elegido = os.environ.get('GPT_MODO', '').strip().lower()
    if not elegido:
        datos = json.loads(config.read_text(encoding='utf-8'))
        elegido = datos.get('procesos', {}).get(proceso) or datos.get('por_defecto', 'high')
    if elegido not in MODOS:
        raise ValueError(f'modo de GPT desconocido para {proceso}: {elegido!r} (válidos: {", ".join(MODOS)})')
    return elegido
