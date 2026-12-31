#!/usr/bin/env python3
"""Cada página comparte la imagen de su sección (scripts/tarjetas_compartir.py).

Vigila tres cosas: que las tarjetas existan y midan lo que se declara, que
ninguna página vuelva a las imágenes retiradas y que la que lleve tarjeta lleve
la suya, igual en Open Graph que en Twitter.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import tarjetas_compartir as tarjetas  # noqa: E402

CARPETA = f"{tarjetas.SITE}/{tarjetas.CARPETA}/"
errors: list[str] = []


def medidas_jpg(datos: bytes) -> tuple[int, int]:
    i = 2
    while i < len(datos):
        marca, largo = datos[i + 1], int.from_bytes(datos[i + 2:i + 4], "big")
        if 0xC0 <= marca <= 0xC2:
            return int.from_bytes(datos[i + 7:i + 9], "big"), int.from_bytes(datos[i + 5:i + 7], "big")
        i += 2 + largo
    return 0, 0


for nombre in tarjetas.TARJETAS:
    fichero = ROOT / tarjetas.CARPETA / f"{nombre}.jpg"
    if not fichero.is_file():
        errors.append(f"falta {fichero.relative_to(ROOT)}: python scripts/tarjetas_compartir.py")
    elif medidas_jpg(fichero.read_bytes()) != (tarjetas.ANCHO, tarjetas.ALTO):
        errors.append(f"{nombre}.jpg no mide {tarjetas.ANCHO}x{tarjetas.ALTO}")

for destino in [*(n for _, n in tarjetas.RUTAS), *tarjetas.INDICES.values()]:
    if destino not in tarjetas.TARJETAS:
        errors.append(f"ruta sin tarjeta: {destino}")

# Una página con la imagen vieja sale con la de su sección, y repetirlo no la cambia.
vieja = (f'<head><meta property="og:image" content="{tarjetas.SITE}{tarjetas.RETIRADAS[0]}">'
         '<meta property="og:image:width" content="1731"><meta name="twitter:image" content="x"></head><body></body>')
nueva = tarjetas.aplicar(vieja, "atlas-literario/oxford/index.html")
if nueva.count(f"{CARPETA}atlas.jpg") != 2 or 'width" content="1200"' not in nueva:
    errors.append(f"aplicar() no pone la tarjeta: {nueva}")
if tarjetas.aplicar(nueva, "atlas-literario/oxford/index.html") != nueva:
    errors.append("aplicar() no es estable")
libro = vieja.replace(tarjetas.RETIRADAS[0], "/assets/reading-covers/isbn-1.webp")
if tarjetas.aplicar(libro, "recomendaciones/libros/uno/index.html") != libro:
    errors.append("aplicar() pisa la portada de una ficha de libro")
if f"{CARPETA}sagas.jpg" not in tarjetas.aplicar(libro, "recomendaciones/sagas/index.html"):
    errors.append("el índice de sagas no lleva su tarjeta")

paginas = arbol_publicado.run(["git", "ls-files", "-z", "--", "*.html"], cwd=ROOT, check=True,
                              capture_output=True).stdout.decode("utf-8").split("\0")
con_tarjeta = 0
for rel in filter(None, paginas):
    ruta = ROOT / rel
    if not ruta.is_file():
        continue
    texto = ruta.read_text(encoding="utf-8", errors="replace")
    errors += [f"{rel}: usa la imagen retirada {r}" for r in tarjetas.RETIRADAS if tarjetas.SITE + r in texto]
    usadas = set(re.findall(r'(?:og|twitter):image"\s+content="' + re.escape(CARPETA) + r'([\w-]+)\.jpg"', texto))
    if usadas:
        con_tarjeta += 1
        if usadas != {tarjetas.de_ruta(rel)}:
            errors.append(f"{rel}: comparte {sorted(usadas)} y le toca {tarjetas.de_ruta(rel)}")

if not con_tarjeta:
    errors.append("ninguna página lleva tarjeta: el shell ha dejado de ponerlas")
if errors:
    print("test-social-card-article-specific: FAIL")
    print("\n".join(f"- {error}" for error in errors))
    raise SystemExit(1)
print(f"test-social-card-article-specific: OK ({con_tarjeta} pages checked)")
