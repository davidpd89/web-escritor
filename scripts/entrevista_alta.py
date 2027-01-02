#!/usr/bin/env python3
"""Prepara una entrevista nueva: imágenes a su medida y data/entrevistas/<slug>.json con las preguntas fijas por responder.

Uso: python scripts/entrevista_alta.py ana-perez --nombre "Ana Pérez" --oficio Escritura --profesion Escritora \\
         --libro "Su libro" --frase "Su frase." --foto foto.jpg [--portada portada.jpg] [--autor ana-perez] [--isbn 978…] \\
         [--respuestas correo.txt --persona persona.json]

Con --respuestas coloca lo que ha contestado (entrevista_cuestionario.py) y dice qué falta; las preguntas sin contestar no se publican.

Queda con `aprobada: false`: pasa a true solo con su permiso por escrito (docs/entrevistas-proceso.md).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

import entrevista_cuestionario as cuestionario
import entrevistas

ROOT = Path(__file__).resolve().parents[1]


def sin_circulo(foto: Image.Image) -> Image.Image:
    """Un avatar redondo guardado en cuadrado (Goodreads) deja las esquinas blancas: se recorta por dentro del círculo."""
    ancho, alto = foto.size
    blanco = lambda x, y: min(foto.getpixel((x, y))) > 245
    esquinas = all(blanco(x, y) for x in (3, ancho - 4) for y in (3, alto - 4))
    bordes = all(blanco(x, y) for x, y in ((ancho // 2, 3), (ancho // 2, alto - 4), (3, alto // 2), (ancho - 4, alto // 2)))
    if abs(ancho - alto) > ancho // 20 or not esquinas or bordes:      # fondo blanco de estudio: no es un círculo
        return foto
    lado, largo = int(ancho * .62), int(alto * .775)      # el mayor 4:5 que cabe dentro del círculo
    return foto.crop(((ancho - lado) // 2, (alto - largo) // 2, (ancho + lado) // 2, (alto + largo) // 2))


def imagen(origen: Path, destino: Path, medida: tuple[int, int] | None) -> None:
    """WebP nuevo: endereza la foto del móvil y no arrastra sus metadatos (ubicación incluida). Sin medida, solo limita el tamaño."""
    with Image.open(origen) as original:
        foto = ImageOps.exif_transpose(original).convert('RGB')
    if medida:
        foto = sin_circulo(foto)
        foto = ImageOps.fit(foto, medida, Image.Resampling.LANCZOS, centering=(.5, .35))
    else:
        foto.thumbnail((800, 1200), Image.Resampling.LANCZOS)
    foto.info.clear()
    foto.save(destino, 'WEBP', quality=84, method=6)


def fijas(oficio: str) -> list[dict]:
    """Las preguntas del correo que van a la entrevista, por responder."""
    van = {c['clave'] for c in cuestionario.BANCO if c.get('destino') == 'preguntas'}
    return [{'p': p, 'r': ''} for _, grupo in cuestionario.correo({'oficio': oficio}, cuestionario.NECESARIO) for _, clave, p, _ in grupo if clave in van]


def alta(root: Path, slug: str, datos: dict, foto: Path, portada: Path | None = None, contestado: dict | None = None) -> Path:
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
                 'preguntas': fijas(datos['oficio']), 'rapidas': [],
                 'lectores': '', 'se_parece': '', 'empezar': '', 'propias': [], 'estanteria': []})
    item.update({k: v for k, v in (contestado or {}).items() if v})
    ficha.write_text(json.dumps(item, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return ficha


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    for campo in ('nombre', 'profesion', 'libro'):
        p.add_argument('--' + campo, required=True)
    p.add_argument('--frase', required=True, help='la que aprobó en el segundo correo')
    p.add_argument('--respuestas', type=Path, help='texto de su correo')
    p.add_argument('--persona', type=Path, help='persona.json del correo, por sus preguntas')
    p.add_argument('--oficio', required=True, choices=entrevistas.OFICIOS)
    p.add_argument('--foto', required=True, type=Path)
    p.add_argument('--portada', type=Path)
    p.add_argument('--autor', help='slug de su ficha en /recomendaciones/autores/')
    p.add_argument('--ficha-oficio', help='dirección de su ficha si traduce, ilustra o narra: /recomendaciones/traductores/nombre/')
    p.add_argument('--isbn', action='append', default=[])
    a = p.parse_args()
    contestado, respuestas = {}, {}
    if a.respuestas:
        dato = cuestionario.persona(a.persona) if a.persona else {'oficio': a.oficio}
        if a.persona:
            dato['enviado'] = cuestionario.enviado(a.persona)
        respuestas, libres, sueltas = cuestionario.leer(a.respuestas.read_text(encoding='utf-8-sig'), dato)
        contestado = cuestionario.a_ficha(respuestas, libres, dato.get('web', ''))
        for linea in sueltas:
            print('Sin colocar:', linea)
        for clave in ('presentacion', 'firma', 'web', 'redes', 'extras', 'requisitos', 'colaborar', 'cable', 'cajon'):
            if respuestas.get(clave):
                print(f'Para leer ({clave}):', respuestas[clave])
        if dato.get('enlaces') and not cuestionario.direcciones(respuestas.get('redes', '')):
            print('Enlaces que le propusimos, por si los da por buenos:', *dato['enlaces'])
        print('Permiso:', respuestas.get('permiso', 'NO LO HA DADO: no se publica'))
    datos = {**{k: getattr(a, k) for k in ('nombre', 'oficio', 'profesion', 'libro', 'frase')}}
    datos.update({k: v for k, v in (('autor', a.autor), ('ficha_oficio', a.ficha_oficio), ('isbn', a.isbn)) if v})
    print(alta(ROOT, a.slug, datos, a.foto, a.portada, contestado))


if __name__ == '__main__':
    main()
