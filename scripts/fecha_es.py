"""Fecha ISO escrita como la lee un lector español: «2026-10-03» -> «3 de octubre de 2026».

Las páginas guardan la fecha ISO en `<time datetime>` (para máquinas) y pintan esta forma (para personas).
Una cadena que no es una fecha ISO válida se devuelve tal cual: nunca se inventa ni se pierde el dato.
"""
import re

MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')
_ISO = re.compile(r'(\d{4})-(\d{2})-(\d{2})')


def fecha_larga(valor):
    m = _ISO.fullmatch(str(valor or '').strip())
    if not m or not 1 <= int(m[2]) <= 12 or not 1 <= int(m[3]) <= 31:
        return str(valor or '')
    return f'{int(m[3])} de {MESES[int(m[2]) - 1]} de {m[1]}'
