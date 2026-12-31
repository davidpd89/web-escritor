#!/usr/bin/env python3
"""Prepara una entrevista nueva: imágenes a su medida y data/entrevistas/<slug>.json con las preguntas fijas por responder.

Uso: python scripts/entrevista_alta.py ana-perez --nombre "Ana Pérez" --oficio Escritura --profesion Escritora \
         --libro "Su libro" --frase "Su frase." --foto foto.jpg [--portada portada.jpg] [--autor ana-perez] [--isbn 978…]

Queda con `aprobada: false`: pasa a true solo con su permiso por escrito (docs/entrevistas-proceso.md).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

import entrevistas

ROOT = Path(__file__).resolve().parents[1]
PREGUNTAS = ('¿Cómo acabaste haciendo esto?', '¿Qué libro te hizo lector o lectora?', '¿Tienes alguna manía al trabajar?',
             '¿Qué fue lo más difícil de este libro?', '¿Cómo es tu mesa mientras trabajas?', '¿Qué te ha dicho un lector que no se te olvida?')
RAPIDAS = ('Papel o pantalla', 'Mañana o noche', 'Música o silencio', 'Final cerrado o abierto', 'Una palabra que te guste',
           'Un sitio para leer', 'Con qué personaje cenarías', 'Qué libro regalas')


def imagen(origen: Path, destino: Path, medida: tuple[int, int] | None) -> None:
    """WebP nuevo: endereza la foto del móvil y no arrastra sus metadatos (ubicación incluida). Sin medida, solo limita el tamaño."""
    with Image.open(origen) as original:
        foto = ImageOps.exif_transpose(original).convert('RGB')
    if medida:
        foto = ImageOps.fit(foto, medida, Image.Resampling.LANCZOS, centering=(.5, .35))
    else:
        foto.thumbnail((800, 1200), Image.Resampling.LANCZOS)
    foto.info.clear()
    foto.save(destino, 'WEBP', quality=84, method=6)


def alta(root: Path, slug: str, datos: dict, foto: Path, portada: Path | None = None) -> Path:
    ficha = root / f'data/entrevistas/{slug}.json'
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', slug):
        raise SystemExit('El slug va en minúsculas, sin acentos y con guiones')
    if ficha.exists():
        raise SystemExit(f'Ya existe {ficha.name}: no se pisa')
    imagenes = root / 'assets/entrevistas'
    imagen(foto, imagenes / f'{slug}-foto.webp', (800, 1000))
    item = {'slug': slug, 'aprobada': False, 'fecha': date.today().isoformat(), **datos, 'foto': f'/assets/entrevistas/{slug}-foto.webp',
            'compartir': f'/assets/entrevistas/{slug}-compartir.jpg'}
    if portada:
        imagen(portada, imagenes / f'{slug}-portada.webp', None)
        item['libro_portada'] = f'/assets/entrevistas/{slug}-portada.webp'
    item.update({'redes': [], 'sobre_el_libro': '', 'entradilla': '', 'chispa': '', 'trozo': {'cita': '', 'texto': ''},
                 'preguntas': [{'p': p, 'r': ''} for p in PREGUNTAS], 'rapidas': [{'p': p, 'r': ''} for p in RAPIDAS],
                 'lectores': '', 'se_parece': '', 'empezar': '', 'propias': [], 'estanteria': []})
    ficha.write_text(json.dumps(item, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return ficha


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    for campo in ('nombre', 'profesion', 'libro', 'frase'):
        p.add_argument('--' + campo, required=True)
    p.add_argument('--oficio', required=True, choices=entrevistas.OFICIOS)
    p.add_argument('--foto', required=True, type=Path)
    p.add_argument('--portada', type=Path)
    p.add_argument('--autor', help='slug de su ficha en /recomendaciones/autores/')
    p.add_argument('--isbn', action='append', default=[])
    a = p.parse_args()
    datos = {k: getattr(a, k) for k in ('nombre', 'oficio', 'profesion', 'libro', 'frase')}
    datos.update({k: v for k, v in (('autor', a.autor), ('isbn', a.isbn)) if v})
    print(alta(ROOT, a.slug, datos, a.foto, a.portada))


if __name__ == '__main__':
    main()
