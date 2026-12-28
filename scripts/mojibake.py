"""Señales de texto con la codificación rota: una sola lista para la puerta pública, el contrato de los libros y su reparador.

Vivía en check-public-text-encoding.py, que al importarse lee el registro de páginas: el contrato de las tildes, que solo
mira datos, tenía que esperar a que la web entera estuviera construida (28/12, carga 52194225492).
"""
import re

MOJIBAKE = (
    chr(0xFFFD),   # carácter de sustitución de Unicode
    'â€',          # UTF-8 leído como Windows-1252/Latin-1 (comillas, guiones, euro)
    'ðŸ',
    'ï»¿',
)

# «Ã» y «Â» sueltas son letras legítimas (Âsanas, Mândûkyakârikâ, SÃO PAULO): solo son mojibake cuando les
# sigue lo que Windows-1252 pone en lugar de un byte de continuación UTF-8 («Â·», «Â », «Ã©», «Ã±»).
_CONTINUATION = ''.join(chr(c) for c in (*range(0x80, 0xC0), *range(0x2013, 0x203B), 0x152, 0x153, 0x160, 0x161, 0x178, 0x17D, 0x17E, 0x192, 0x2C6, 0x2DC, 0x20AC, 0x2122))
MOJIBAKE_LEAD = re.compile('[' + chr(0xC3) + chr(0xC2) + '][' + re.escape(_CONTINUATION) + ']')


def mojibake_hits(text: str):
    """(señal, posición) de cada resto de codificación rota en el texto."""
    for token in MOJIBAKE:
        at = text.find(token)
        if at >= 0:
            yield token, at
    found = MOJIBAKE_LEAD.search(text)
    if found:
        yield found.group(), found.start()


def textos(valor, clave=''):
    """(clave de primer nivel, texto) de cada cadena de una ficha, a cualquier profundidad: lo que mira el contrato."""
    if isinstance(valor, str):
        yield clave, valor
    elif isinstance(valor, dict):
        for k, v in valor.items():
            yield from textos(v, clave or k)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            yield from textos(v, clave)


def rehacer(valor, arreglo):
    """El mismo valor con `arreglo` aplicado a cada cadena rota; las sanas no se tocan."""
    if isinstance(valor, str):
        return arreglo(valor) if next(mojibake_hits(valor), None) else valor
    if isinstance(valor, dict):
        return {k: rehacer(v, arreglo) for k, v in valor.items()}
    if isinstance(valor, list):
        return [rehacer(v, arreglo) for v in valor]
    return valor
