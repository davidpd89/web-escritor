#!/usr/bin/env python3
"""Precarga de las letras de la web en el dist: una sola regla para todas las páginas.

`assets/v1-fonts.css` declara Manrope e Instrument Serif con `font-display: optional`: si no llegan con la página, la
primera visita se queda entera en Arial/Georgia. El navegador las descubre tarde (tras bajar los estilos), así que toda
página que enlace esa hoja las pide desde la cabecera. Las que ya lo hacen (catálogo, atlas) no se tocan.
"""
from __future__ import annotations

import re
from pathlib import Path

LETRAS = ("is-normal-400-latin", "mr-normal-400-700-latin")
HOJA = re.compile(r'<link\b[^>]*\bhref="[^"]*/v1-fonts\.css', re.I)
PRECARGA = re.compile(r'<link\b(?=[^>]*\brel="?preload)(?=[^>]*\bas="?font)[^>]*>', re.I)
OCULTO = re.compile(r"<!--.*?-->|<(script|style|noscript)\b.*?</\1>", re.I | re.S)


def con_precarga(html: str) -> str:
    """El mismo HTML con las letras que falten precargadas justo antes de su hoja de estilos."""
    # Lo comentado o metido en un script no cuenta: se tapa con espacios para conservar las posiciones.
    cabecera = OCULTO.sub(lambda m: " " * len(m[0]), html.partition("</head>")[0])
    hoja = HOJA.search(cabecera)
    if not hoja:
        return html
    puestas = " ".join(PRECARGA.findall(cabecera))
    nuevas = "".join(f'<link rel="preload" href="/assets/fonts/{letra}.woff2" as="font" type="font/woff2" crossorigin>'
                     for letra in LETRAS if f"/{letra}.woff2" not in puestas)
    return html[:hoja.start()] + nuevas + html[hoja.start():]


def aplicar(dist: Path) -> int:
    """Reescribe las páginas del dist que las necesitan y devuelve cuántas."""
    cambiadas = 0
    for pagina in dist.rglob("*.html"):
        html = pagina.read_bytes().decode("utf-8", "surrogateescape")
        nuevo = con_precarga(html)
        if nuevo != html:
            pagina.write_bytes(nuevo.encode("utf-8", "surrogateescape"))
            cambiadas += 1
    return cambiadas
