#!/usr/bin/env python3
"""Pone su portada a cada libro de la estantería de una entrevista (y no deja ninguno solo con el nombre).

Uso: python scripts/entrevista_estante.py <slug> [--imagen "Título=dirección de la imagen" …]

La busca, por este orden: la que se pase con --imagen, la de su ficha en nuestro catálogo (si el enlace apunta a ella)
y la de Apple Books. Si algún libro se queda sin portada, sale con error y dice cuál: se pasa con --imagen (p. ej. la
de su ficha de Amazon). `tests/test_entrevistas_estante.py` impide publicar una estantería a medias.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SITIO = 'https://davidportodiaz.com'
FICHA_PROPIA = '/recomendaciones/libros/'


def llano(texto: str) -> str:
    sin = unicodedata.normalize('NFKD', texto.lower()).encode('ascii', 'ignore').decode()
    return ' '.join(re.findall(r'[a-z0-9]+', sin))


def elegir_apple(resultados: list[dict], titulo: str, autor: str) -> str:
    """Dirección de la portada del libro pedido, o ''. Nunca un fascículo («nº 03/04») ni el de otra persona."""
    apellido = llano(autor).split()[-1]
    buscado = llano(titulo)
    mejores = []
    for r in resultados:
        nombre = r.get('trackName', '')
        sin_coletilla = llano(re.split(r'\s*[(:]', nombre)[0])
        if apellido not in llano(r.get('artistName', '')) or re.search(r'n[ºo°.]\s*\d+\s*/\s*\d+', nombre):
            continue
        if sin_coletilla == buscado or llano(nombre) == buscado:
            mejores.append((len(nombre), r.get('artworkUrl100', '')))
    return min(mejores)[1].replace('100x100bb', '900x900bb') if mejores else ''


def portada_de_ficha(html: str) -> str:
    hallada = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    # Sin portada, la ficha comparte la imagen general de la web: esa no vale
    return hallada.group(1) if hallada and re.search(r'/(isbn|asin)-[^/]+\.(webp|jpe?g|png)$', hallada.group(1)) else ''


def tiene_portada(libro: dict) -> bool:
    """La del catálogo (vive en el almacén externo y el despliegue reescribe su dirección) o una imagen propia."""
    portada = libro.get('portada', '')
    return portada.startswith('/assets/reading-covers/') or (portada.startswith('/assets/entrevistas/') and (ROOT / portada[1:]).is_file())


def _bajar(url: str) -> bytes:
    return urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()


def direccion_portada(libro: dict, dadas: dict[str, str]) -> str:
    if libro['titulo'] in dadas:
        return dadas[libro['titulo']]
    ficha = libro.get('enlace', '').removeprefix(SITIO)
    if ficha.startswith(FICHA_PROPIA):
        propia = portada_de_ficha(_bajar(SITIO + ficha).decode('utf-8', 'replace'))
        if propia:
            return propia
    busqueda = quote(f'{libro["titulo"]} {libro["autor"]}')
    hallados = json.loads(_bajar(f'https://itunes.apple.com/search?term={busqueda}&country=es&media=ebook&limit=25'))
    return elegir_apple(hallados['results'], libro['titulo'], libro['autor'])


def main() -> None:
    from PIL import Image
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    p.add_argument('--imagen', action='append', default=[], metavar='TITULO=URL')
    a = p.parse_args()
    ficha = ROOT / f'data/entrevistas/{a.slug}.json'
    item = json.loads(ficha.read_text(encoding='utf-8'))
    dadas = dict(x.split('=', 1) for x in a.imagen)
    faltan = []
    for recomendado in item.get('estanteria', []):
        if tiene_portada(recomendado):
            continue
        url = direccion_portada(recomendado, dadas)
        if not url:
            faltan.append(recomendado['titulo'])
            continue
        imagen = Image.open(io.BytesIO(_bajar(url))).convert('RGB')
        imagen.thumbnail((400, 600), Image.LANCZOS)
        ruta = f'/assets/entrevistas/{a.slug}-{llano(recomendado["titulo"]).replace(" ", "-")[:40].strip("-")}.webp'
        imagen.save(ROOT / ruta[1:], 'WEBP', quality=86, method=6)
        recomendado['portada'] = ruta
        print(f'{recomendado["titulo"]}: {url}')
    ficha.write_text(json.dumps(item, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    if faltan:
        raise SystemExit(f'Sin portada (pásala con --imagen "Título=url"): {faltan}')


if __name__ == '__main__':
    main()
