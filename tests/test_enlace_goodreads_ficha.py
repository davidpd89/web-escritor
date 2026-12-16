"""El enlace «Goodreads · ver opiniones» de la ficha no puede apuntar a /book/isbn/<isbn>.

Esa ruta devuelve 404 cuando Goodreads no tiene la edición (4 de 49 fichas en la ronda del 15/12/2026,
samuel79). La búsqueda por ISBN siempre responde y es la misma URL que los datos guardan en `resenas`.
"""
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')


def test_ficha_enlaza_busqueda_goodreads_no_ruta_isbn():
    assert 'goodreads.com/book/isbn/' not in JS
    assert "'https://www.goodreads.com/search?q=' + isbn" in JS
