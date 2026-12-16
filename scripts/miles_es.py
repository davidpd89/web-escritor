"""Cifras con punto de millar, como las escribe el resto del sitio («26.125 libros», «3.876 autores»).

Un solo sitio para el formato: el JS lo repite en `assets/reading-catalogue.js` (`fmt`) y en
`assets/v1-editorial-interior-v4.js`; `tests/test_formato_es_miles.py` comprueba que los recuentos del builder lo usan.
"""
from __future__ import annotations


def miles(n: int | str) -> str:
    """«26125» -> «26.125»; una cifra que no es un entero se devuelve tal cual (nunca «NaN» ni excepción)."""
    try:
        return f'{int(n):,}'.replace(',', '.')
    except (TypeError, ValueError):
        return str(n)
