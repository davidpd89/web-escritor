#!/usr/bin/env python3
"""Las imágenes de compartir de una entrevista, con el mismo aspecto que la sección: azul, su foto, su libro y su frase.

Uso: python scripts/tarjeta_entrevista.py <slug> [--carpeta destino]
Escribe el campo `compartir` (1200x630, la que sale al pegar el enlace). Con --carpeta deja además la de publicación (1080x1350)
y la de historia (1080x1920), para mandárselas y para las redes propias.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
AZUL, HONDO, CIELO, BLANCO = '#1d4f96', '#0f2f5f', '#E3F1F6', '#FFFFFF'
SECCION = 'La voz del libro'
AUTOR = 'David Porto Díaz'
FUENTES = {'serif': (str(ROOT / 'assets/fonts/is-normal-400-latin.woff2'), 'georgia.ttf'),
           'cursiva': (str(ROOT / 'assets/fonts/is-italic-400-latin.woff2'), 'georgiai.ttf'),
           'sans': ('segoeui.ttf', 'DejaVuSans.ttf'), 'negrita': ('segoeuib.ttf', 'DejaVuSans-Bold.ttf')}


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


def ajusta(d, texto, clase, cuerpo, ancho, maximo):
    """La letra más grande (hasta `cuerpo`) con la que el texto cabe en `maximo` líneas de `ancho`."""
    while cuerpo > 20:
        letra = fuente(clase, cuerpo)
        partes = lineas(d, texto, letra, ancho)
        if len(partes) <= maximo and all(d.textlength(x, font=letra) <= ancho for x in partes):
            return letra, partes
        cuerpo -= 2
    return letra, partes[:maximo]


def escribe(d, x, y, texto, clase, cuerpo, ancho, maximo=1, color=BLANCO, interlinea=1.14, centro=False):
    letra, partes = ajusta(d, texto, clase, cuerpo, ancho, maximo)
    for parte in partes:
        d.text((x, y), parte, font=letra, fill=color, anchor='ma' if centro else 'la')
        y += round(letra.size * interlinea)
    return y


def rotulo(d, x, y, cuerpo, centro=False):
    """«ENTREVISTAS» pequeño y «La voz del libro», como el rótulo de la sección."""
    pequeno = fuente('negrita', round(cuerpo * .24))
    d.text((x, y), ' '.join('ENTREVISTAS'), font=pequeno, fill=CIELO, anchor='ma' if centro else 'la')
    d.text((x, y + round(cuerpo * .36)), SECCION, font=fuente('serif', cuerpo), fill=BLANCO, anchor='ma' if centro else 'la')


def libro(lienzo, portada, x, y, alto):
    """La portada con su marco claro y sombra."""
    if portada is None:
        return
    imagen = portada.convert('RGB')
    imagen = imagen.resize((round(imagen.width * alto / imagen.height), alto), Image.Resampling.LANCZOS)
    sombra = Image.new('RGBA', (imagen.width + 60, imagen.height + 60), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rectangle((30, 38, imagen.width + 30, imagen.height + 38), fill=(0, 0, 0, 150))
    sombra = sombra.filter(ImageFilter.GaussianBlur(14))
    lienzo.paste(sombra, (x - 30, y - 30), sombra)
    lienzo.paste(ImageOps.expand(imagen, 6, CIELO), (x - 6, y - 6))


def centrado(cara: tuple[int, int] | None, ancho: int, alto: int, hueco_ancho: int, hueco_alto: int) -> float:
    """Dónde cortar en vertical (0 = arriba) para que la cara (arriba, abajo) quede entera en el hueco."""
    ventana = round(ancho * hueco_alto / hueco_ancho)
    if ventana >= alto:
        return .5      # no sobra altura: no se corta por arriba ni por abajo
    if cara is None:
        return .15     # sin cara detectada, en un retrato suele estar arriba
    arriba, abajo = cara
    margen = round((abajo - arriba) * .45)      # pelo y frente, que el detector deja fuera
    corte = min((arriba + abajo) // 2 - round(ventana * .42), arriba - margen)
    corte = max(corte, min(abajo + margen // 2 - ventana, arriba))      # y la barbilla con aire, sin perder la frente
    return max(0, min(corte, alto - ventana)) / (alto - ventana)


def busca_cara(foto: Image.Image) -> tuple[int, int] | None:
    """(arriba, abajo) de la cara mayor. Sin OpenCV instalado, None: se usa el corte de reserva."""
    try:
        import cv2
        import numpy
    except ImportError:
        return None
    gris = numpy.array(foto.convert('L'))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    caras = detector.detectMultiScale(gris, scaleFactor=1.1, minNeighbors=5, minSize=(foto.width // 10, foto.width // 10))
    if not len(caras):
        return None
    _, y, _, h = max(caras, key=lambda c: c[2] * c[3])
    return int(y), int(y + h)


def recorte(foto: Image.Image, hueco: tuple[int, int], fijado: float | None = None) -> Image.Image:
    alto = centrado(busca_cara(foto), foto.width, foto.height, *hueco) if fijado is None else fijado
    return ImageOps.fit(foto.convert('RGB'), hueco, centering=(.5, alto))


def tarjeta(item: dict, foto: Image.Image, portada: Image.Image | None = None, forma: str = 'enlace') -> Image.Image:
    ancho, alto = {'enlace': (1200, 630), 'publicacion': (1080, 1350), 'historia': (1080, 1920)}[forma]
    lienzo = Image.new('RGB', (ancho, alto), AZUL)
    d = ImageDraw.Draw(lienzo)
    nombre, frase, titulo = item['nombre'], f'«{item["frase"]}»', item['libro']
    encuadre = item.get('encuadre')  # solo si hay que mandar: 0 = conserva la parte de arriba de la foto
    if forma == 'enlace':
        lienzo.paste(recorte(foto, (470, 630), encuadre), (730, 0))
        d.rectangle((712, 0, 730, 630), fill=CIELO)
        rotulo(d, 56, 40, 78)
        d.line((56, 158, 660, 158), fill=CIELO, width=2)
        d.text((56, 184), f'{AUTOR} entrevista a', font=fuente('sans', 27), fill=CIELO)
        y = escribe(d, 56, 220, nombre, 'serif', 82, 610, 1)
        y = escribe(d, 56, y + 14, frase, 'cursiva', 36, 530 if portada else 610, 3, CIELO)
        escribe(d, 56, 520, titulo, 'negrita', 25, 500, 2)
        d.text((56, 584), 'davidportodiaz.com', font=fuente('sans', 24), fill=CIELO)
        libro(lienzo, portada, 598, 372, 230)
        return lienzo
    historia = forma == 'historia'
    medio, arriba = ancho // 2, 150 if historia else 44
    rotulo(d, medio, arriba, 110 if historia else 96, centro=True)
    y_foto, alto_foto = (arriba + 200, 850) if historia else (arriba + 160, 640)
    lienzo.paste(recorte(foto, (ancho - 120, alto_foto), encuadre), (60, y_foto))
    d.rectangle((60, y_foto + alto_foto, ancho - 60, y_foto + alto_foto + 10), fill=CIELO)
    libro(lienzo, portada, 780 if portada else 0, y_foto + alto_foto - 250, 330)
    y = y_foto + alto_foto + (70 if historia else 36)
    d.text((60, y), f'{AUTOR} entrevista a', font=fuente('sans', 34), fill=CIELO)
    y = escribe(d, 60, y + 46, nombre, 'serif', 92, 690, 1)
    y = escribe(d, 60, y + 20, frase, 'cursiva', 48, ancho - 120, 2, CIELO)
    escribe(d, 60, y + 20, titulo, 'negrita', 32, ancho - 120, 1)
    pie = alto - (150 if historia else 74)
    d.rectangle((0, pie - 18, ancho, alto), fill=HONDO)
    d.text((medio, pie), 'Léela en davidportodiaz.com', font=fuente('negrita', 34), fill=BLANCO, anchor='ma')
    return lienzo


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    p.add_argument('--carpeta', type=Path)
    a = p.parse_args()
    item = json.loads((ROOT / f'data/entrevistas/{a.slug}.json').read_text(encoding='utf-8'))
    foto = Image.open(ROOT / item['foto'][1:])
    portada = Image.open(ROOT / item['libro_portada'][1:]) if item.get('libro_portada') else None
    tarjeta(item, foto, portada).save(ROOT / item['compartir'][1:], quality=88, optimize=True)
    if a.carpeta:
        a.carpeta.mkdir(parents=True, exist_ok=True)
        for forma in ('enlace', 'publicacion', 'historia'):
            tarjeta(item, foto, portada, forma).save(a.carpeta / f'{a.slug}-{forma}.jpg', quality=90, optimize=True)


if __name__ == '__main__':
    main()
