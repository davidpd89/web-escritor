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
INK, PAPER, COPPER = '#171412', '#F4EFE7', '#A8664A'
FUENTES = {'serif': ('georgia.ttf', 'DejaVuSerif.ttf'), 'cursiva': ('georgiai.ttf', 'DejaVuSerif-Italic.ttf'),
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
    lienzo = Image.new('RGB', (1200, 630), PAPER)
    lienzo.paste(ImageOps.fit(foto.convert('RGB'), (460, 630)), (740, 0))
    d = ImageDraw.Draw(lienzo)
    d.rectangle((724, 0, 740, 630), fill=COPPER)                      # la solapa
    d.text((60, 52), 'LA OTRA SOLAPA', font=fuente('sans', 34), fill=COPPER)
    y = 130
    for cuerpo in (58, 50, 42):                                       # la frase manda; se encoge si no cabe
        letra = fuente('cursiva', cuerpo)
        partes = lineas(d, f'«{item["frase"]}»', letra, 620)
        if len(partes) <= 4:
            break
    for parte in partes[:5]:
        d.text((60, y), parte, font=letra, fill=INK)
        y += int(cuerpo * 1.3)
    d.text((60, 470), item['nombre'], font=fuente('serif', 46), fill=INK)
    d.text((60, 530), item['profesion'] + ' · davidportodiaz.com', font=fuente('sans', 26), fill=INK)
    return lienzo


def main(slug: str) -> None:
    item = json.loads((ROOT / f'data/entrevistas/{slug}.json').read_text(encoding='utf-8'))
    with Image.open(ROOT / item['foto'][1:]) as foto:
        tarjeta(item, foto).save(ROOT / item['compartir'][1:], quality=86, optimize=True)


if __name__ == '__main__':
    main(sys.argv[1])
