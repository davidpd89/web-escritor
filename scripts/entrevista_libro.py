#!/usr/bin/env python3
"""Da de alta a quien se ha autopublicado: su libro (desde su ficha de Amazon) y su ficha de autor, sin tocar la carga.

Uso: python scripts/entrevista_libro.py <asin> --autor "Nombre" --biografia "texto nuestro" --fuente "Título=url" …
         --categoria adultos --categoria narrativa [--puerto 9297]

Lee la ficha en un Edge abierto con puerto de depuración. La portada va al almacén (exportar READING_COVERS_STORE_DIR y
READING_COVERS_STORE_URL). Con editorial de verdad no hace falta: ese libro entra por el catálogo como los demás.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from datetime import date, datetime
from pathlib import Path

import reading_autopublicado
import reading_catalogue_store as almacen
import reading_cover_store as portadas
from reading_intake_core import normalize_text
from reading_intake_pipeline import amazon_cover_bytes

ROOT = Path(__file__).resolve().parents[1]
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')
IDIOMAS = {'Español': 'es', 'Catalán': 'ca', 'Inglés': 'en', 'Gallego': 'gl', 'Euskera': 'eu'}
LEER = r"""() => {
  const uno = s => document.querySelector(s)?.innerText.trim() ?? '';
  return {titulo: uno('#productTitle'), formato: uno('#productSubtitle') || uno('#bylineInfo'),
    sinopsis: uno('#bookDescription_feature_div').replace(/\n?Leer (más|menos)\s*$/, ''),
    detalles: [...document.querySelectorAll('#detailBulletsWrapper_feature_div li')].map(e => e.innerText),
    portada: document.querySelector('#landingImage, #imgBlkFront')?.getAttribute('data-old-hires') ?? '',
    precio: uno('#corePriceDisplay_desktop_feature_div .a-offscreen') || uno('.priceToPay') || uno('#tmm-grid-swatch-PAPERBACK .slot-price')};
}"""


def slug_de(texto: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', normalize_text(texto)).strip('-')


def ficha_amazon(asin: str, puerto: int) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as juego:
        contexto = juego.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}').contexts[0]
        pagina = contexto.new_page()
        pagina.goto(f'https://www.amazon.es/dp/{asin}', wait_until='domcontentloaded')
        pagina.wait_for_timeout(5000)
        leido = pagina.evaluate(LEER)
        pagina.close()
    pares = (re.split(r'\s*[‏‎]*\s*:\s*[‏‎]*\s*', x.replace('‏', '').replace('‎', ''), maxsplit=1) for x in leido['detalles'])
    leido['detalles'] = {p[0].strip(): p[1].strip() for p in pares if len(p) == 2}
    return leido


def libro_de(asin: str, autor: str, leido: dict, hoy: str) -> dict:
    d = leido['detalles']
    isbn = re.sub(r'\D', '', d.get('ISBN-13', ''))
    if len(isbn) != 13 or not leido['titulo'] or not leido['portada']:
        raise SystemExit(f'La ficha de Amazon no trae ISBN, título o portada: {leido["titulo"]!r} {d}')
    dia, mes, anio = d['Fecha de publicación'].split()
    publicado = date(int(anio), MESES.index(mes) + 1, int(dia)).isoformat()
    idioma = IDIOMAS[d['Idioma']]
    paginas = int(re.sub(r'\D', '', d.get('Longitud de impresión', '0')) or 0)
    formato = 'tapa-dura' if 'dura' in leido['formato'].lower() else 'tapa-blanda'
    url = f'https://www.amazon.es/dp/{asin}'
    libro = {
        'id': f'isbn-{isbn}', 'slug': f'{slug_de(leido["titulo"])}-{slug_de(autor)}-{isbn}', 'titulo': leido['titulo'], 'autores': [autor],
        'isbn13': isbn, 'estado': 'publicado', 'autopublicado': True, 'editorial': 'Independently published', 'idioma': idioma,
        'formato_edicion': formato, 'edicion': 'Tapa dura' if formato == 'tapa-dura' else 'Tapa blanda',
        'fecha_publicacion': publicado, 'anio_publicacion': int(anio), 'numero_paginas': paginas,
        'descripcion_breve': (f'{leido["titulo"]}, de {autor}. Edición autopublicada en {d["Idioma"].lower()}, en {formato.replace("-", " ")}, '
                              f'de {paginas} páginas. Publicación: {publicado}.'),
        'descripcion_original_confirmada': True, 'sinopsis_completa': ' '.join(leido['sinopsis'].split()),
        'sinopsis_fuente_url': url, 'sinopsis_tipo': 'extracto_editorial', 'fuente_bibliografica_url': url, 'fuente_publicacion_url': url,
        'fecha_verificacion': hoy, 'fecha_actualizacion': hoy,
        'autorizacion_o_base_uso': 'Cubierta de la edición tomada de su ficha de Amazon.es para su identificación bibliográfica',
    }
    frase = re.split(r'(?<=[.!?])\s', libro['sinopsis_completa'])
    libro['sinopsis_breve'] = ' '.join(frase[:2])[:220].rsplit(' ', 1)[0] + '…'
    precio = re.search(r'(\d+),(\d\d)', leido['precio'] or '')
    if precio:
        libro['formatos_compra'] = [{'fecha_verificacion': hoy, 'formato': formato, 'fuente_url': url, 'url': f'{url}?tag=davidporto-21',
                                     'precio_centimos': int(precio[1]) * 100 + int(precio[2])}]
    libro['url_amazon_afiliada'] = f'{url}?tag=davidporto-21'
    if reading_autopublicado.motivo(libro) is None:
        raise SystemExit('No parece autopublicado: ese libro no se da de alta a mano')
    return libro


def portada(libro: dict, fuente: str, hoy: str, root: Path) -> None:
    with urllib.request.urlopen(fuente, timeout=30) as respuesta:
        grande, pequena, (ancho, alto) = amazon_cover_bytes(respuesta.read())
    ruta = f'/assets/reading-covers/{libro["id"]}.webp'
    portadas.put(root, ruta, grande)
    portadas.put(root, ruta.replace('.webp', '-320.webp'), pequena)
    libro.update(portada_local=ruta, portada_fuente_url=fuente, portada_ancho=ancho, portada_alto=alto, portada_fecha_revision=hoy,
                 portada_edicion_verificada=True)


def registrar_ingesta(libro: dict, hoy: str, root: Path = ROOT) -> None:
    """Un libro isbn-* solo se conserva con su registro «publicado» en el estado de ingesta (import-reading-sheet.py,
    has_intake_record): sin él, Check content indexes falla con «Libro automático sin registro de ingesta» (01/01, alex-blau)."""
    ruta = root / 'data/reading-intake-state.json'
    estado = json.loads(ruta.read_text(encoding='utf-8')) if ruta.exists() else {'schema_version': 1, 'items': {}}
    estado['items']['isbn13:' + libro['isbn13']] = {'estado_ingesta': 'publicado', 'fuente': 'entrevista', 'isbn13': libro['isbn13'],
                                                    'libro_id': libro['id'], 'primera_deteccion': hoy, 'publicado_en': hoy}
    ruta.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('asin')
    p.add_argument('--autor', required=True)
    p.add_argument('--biografia', required=True)
    p.add_argument('--fuente', action='append', required=True, help='Título=url de donde sale la biografía')
    p.add_argument('--categoria', action='append', required=True)
    p.add_argument('--puerto', type=int, default=9297)
    a = p.parse_args()
    hoy = datetime.now().date().isoformat()
    leido = ficha_amazon(a.asin, a.puerto)
    libro = libro_de(a.asin, a.autor, leido, hoy)
    catalogo = ROOT / 'data/reading-catalogue.json'
    datos = almacen.load(catalogo)
    if any(x.get('isbn13') == libro['isbn13'] for x in datos['libros']):
        raise SystemExit(f'El ISBN {libro["isbn13"]} ya está en el catálogo')
    ids = {c['id'] for c in datos['categorias']}
    if not set(a.categoria) <= ids:
        raise SystemExit(f'Categorías que no existen: {set(a.categoria) - ids}')
    portada(libro, leido['portada'], hoy, ROOT)
    datos['libros'].append(libro)
    datos['libro_categorias'] += [{'categoria_id': c, 'libro_id': libro['id']} for c in a.categoria]
    almacen.save(catalogo, datos)
    registrar_ingesta(libro, hoy)
    autores = ROOT / 'data/reading-authors.json'
    registro = json.loads(autores.read_text(encoding='utf-8'))
    if not any(x['nombre'] == a.autor for x in registro['autores']):
        registro['autores'].append({'nombre': a.autor, 'slug': slug_de(a.autor), 'tipo': 'bibliografico', 'descripcion': a.biografia,
                                    'fecha_verificacion': hoy, 'fuentes': [dict(zip(('titulo', 'url'), f.split('=', 1))) for f in a.fuente]})
        autores.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(libro['id'], libro['slug'], 'subidas al almacén:', portadas.flush(f'Portada de {libro["titulo"]} (entrevista)', ROOT))


if __name__ == '__main__':
    main()
