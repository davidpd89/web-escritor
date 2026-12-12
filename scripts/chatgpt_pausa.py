"""Pausa compartida y persistente ante el bloqueo explícito de actividad inusual de ChatGPT."""
import math
import os
import re
from pathlib import Path

from meta_control import Control, control_dir

ESPERA_S = 3 * 3600
UNUSUAL = re.compile(r'unusual activity (?:has been detected|detected)|'
                     r'(?:we.have|we.ve) detected unusual activity|'
                     r'(?:se ha detectado|hemos detectado) actividad inusual', re.I)


class ChatGPTUnusualActivity(RuntimeError):
    def __init__(self, segundos):
        super().__init__('ChatGPT ha detectado actividad inusual; reanudación automática tras la pausa')
        self.segundos = max(1, math.ceil(segundos))


def control():
    root = Path(os.environ['CHATGPT_PAUSA_DIR']) if os.environ.get('CHATGPT_PAUSA_DIR') else control_dir().parent / 'chatgpt-pausa'
    return Control(0, root=root)


def comprobar_pausa():
    remaining = control().remaining()
    if remaining > 0:
        raise ChatGPTUnusualActivity(remaining)


def comprobar_texto(texto):
    if isinstance(texto, str) and UNUSUAL.search(texto):
        gate = control()
        gate.pause(ESPERA_S)
        raise ChatGPTUnusualActivity(gate.remaining())


def comprobar_pagina(page):
    # Mensaje visible del servicio: una mención genérica a «unusual activity» no basta.
    for node in page.get_by_text(UNUSUAL).all():
        if node.is_visible():
            comprobar_texto(node.inner_text())
