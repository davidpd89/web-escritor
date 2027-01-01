#!/usr/bin/env python3
"""Prepara una imagen que manda quien se entrevista para `assets/entrevistas/`.

Uso: python scripts/entrevista_imagen.py <origen> <slug>-<nombre>
Si trae fondo transparente (un ejemplar en 3D, un recorte) va centrada sobre el azul de la sección, en formato 4:5:
convertida sin más, la transparencia sale negra (01/01, la imagen 04 de la primera entrevista).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageOps

from tarjeta_entrevista import AZUL, ROOT

ANCHO, ALTO = 900, 1125     # 4:5, la proporción de las figuras de la conversación


def prepara(origen: Path) -> Image.Image:
    imagen = ImageOps.exif_transpose(Image.open(origen))
    if imagen.mode in ('RGBA', 'LA', 'PA') or 'transparency' in imagen.info:
        imagen = imagen.convert('RGBA')
        caja = imagen.getchannel('A').point(lambda a: 255 if a > 16 else 0).getbbox()
        if caja and imagen.getchannel('A').getextrema()[0] < 250:
            recorte = imagen.crop(caja)
            recorte.thumbnail((round(ANCHO * .86), round(ALTO * .9)), Image.LANCZOS)
            lienzo = Image.new('RGB', (ANCHO, ALTO), AZUL)
            lienzo.paste(recorte, ((ANCHO - recorte.width) // 2, (ALTO - recorte.height) // 2), recorte)
            return lienzo
    imagen = imagen.convert('RGB')
    imagen.thumbnail((ANCHO, 1600), Image.LANCZOS)
    return imagen


def main(origen: str, nombre: str) -> None:
    destino = ROOT / f'assets/entrevistas/{nombre}.webp'
    prepara(Path(origen)).save(destino, 'WEBP', quality=82, method=6)
    print(destino)


if __name__ == '__main__':
    main(*sys.argv[1:3])
