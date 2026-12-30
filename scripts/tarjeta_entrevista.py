#!/usr/bin/env python3
"""Tarjeta de compartir (1200x630) de una entrevista: la imagen que sale al pegar el enlace en redes.

Uso: python scripts/tarjeta_entrevista.py <slug>   (lee data/entrevistas/<slug>.json y escribe su campo `compartir`)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
AZUL, CIELO, BLANCO = '#1d4f96', '#E3F1F6', '#FFFFFF'
SECCION = 'La voz del libro'
FUENTES = {'serif': (str(ROOT / 'assets/fonts/is-normal-400-latin.woff2'), 'georgia.ttf'),
           'cursiva': (str(ROOT / 'assets/fonts/is-italic-400-latin.woff2'), 'georgiai.ttf'),
           'sans': ('segoeui.ttf', 'DejaVuSans.ttf')}


def fuente(clase: str, cuerpo: int) -> ImageFont.FreeTypeFont:
    for nombre in FUENTES[clase]:
        try:
            return ImageFont.truetype(nombre, cuerpo)
        except OSError:
            continue
    raise OSError(f'sin fuente {clase}')


def lineas(dibujo: ImageDraw.ImageDraw, texto: str, letra: ImageFont.FreeTypeFont, ancho: int) -> list[str]:
    out = ['']
    for palabra in texto.split():
        prueba = (out[-1] + ' ' + palabra).strip()
        if dibujo.textlength(prueba, font=letra) <= ancho or not out[-1]:
            out[-1] = prueba
        else:
            out.append(palabra)
    return out


def tarjeta(item: dict, foto: Image.Image) -> Image.Image:
    lienzo = Image.new('RGB', (1200, 630), AZUL)
    lienzo.paste(ImageOps.fit(foto.convert('RGB'), (480, 630), centering=(.5, .35)), (720, 0))
    d = ImageDraw.Draw(lienzo)
    d.rectangle((700, 0, 720, 630), fill=CIELO)
    seccion = fuente('serif', 92)
    d.text((60, 46), SECCION, font=seccion, fill=BLANCO)
    d.line((60, 180, 640, 180), fill=CIELO, width=2)
    d.ellipse((634, 174, 646, 186), fill=CIELO)
    d.text((60, 210), ' '.join('ENTREVISTA'), font=fuente('sans', 24), fill=CIELO)
    cuerpo = 108
    while cuerpo > 52 and d.textlength(item['nombre'], font=fuente('serif', cuerpo)) > 600:
        cuerpo -= 4
    d.text((60, 256), item['nombre'], font=fuente('serif', cuerpo), fill=BLANCO)
    letra = fuente('cursiva', 40)
    y = 410
    for parte in lineas(d, f'«{item["frase"]}»', letra, 590)[:3]:
        d.text((60, y), parte, font=letra, fill=CIELO)
        y += 48
    d.text((60, 570), 'davidportodiaz.com', font=fuente('sans', 24), fill=BLANCO)
    return lienzo


def main(slug: str) -> None:
    item = json.loads((ROOT / f'data/entrevistas/{slug}.json').read_text(encoding='utf-8'))
    with Image.open(ROOT / item['foto'][1:]) as foto:
        tarjeta(item, foto).save(ROOT / item['compartir'][1:], quality=86, optimize=True)


if __name__ == '__main__':
    main(sys.argv[1])
