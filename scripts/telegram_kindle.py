"""Selección diaria del canal «Libros Kindle gratis y ofertas»: corre en el PC y lanza el publicador de GitHub.

Los canales de libros con más público en español viven de esto: 159.435 suscriptores el que solo da Kindle gratis, frente
a 3-15 en nuestros canales de novedades (t.me, 25/12/2026). Amazon da la lista de los más descargados gratis en una
petición normal; aquí se abre la ficha de cada candidato, se comprueba que sigue a 0,00 €, que está en español y que
tiene buena nota, y se añaden rebajas de Kindle del catálogo (/recomendaciones/ofertas.json) comprobadas igual.

La selección viaja como parámetro `kindle` del workflow del publicador: sin commits, y los precios se comprueban minutos
antes de publicar. No necesita el token del bot. Si Amazon frena o cambia la página, no se publica nada y sale con 1.

  python scripts/telegram_kindle.py            # selecciona y lanza el envío
  python scripts/telegram_kindle.py --ver      # solo enseña la selección
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amazon_plano  # noqa: E402
from miles_es import miles  # noqa: E402
from pruebas_amazon import KINDLE_UNLIMITED_TRIAL  # noqa: E402
from reading_amazon_market import asin_from_url, edge_extract, euros_cents, fetch_amazon_page  # noqa: E402

REPO = 'davidpd89/web-escritor'
WORKFLOW = 'reading-telegram-publish.yml'
GRATIS = 'https://www.amazon.es/gp/bestsellers/digital-text/?tf=1'
OFERTAS = 'https://davidportodiaz.com/recomendaciones/ofertas.json'
HISTORIAL = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'web-escritor' / 'telegram-kindle' / 'enviados.json'

NUM_GRATIS, NUM_OFERTAS = 3, 2
MAX_FICHAS = 14  # fichas abiertas al día: Amazon admite pocas lecturas seguidas (25/12, #3012)
NOTA_MINIMA, VOTOS_MINIMOS = 3.8, 20
DESCUENTO_MINIMO = 40
# Lo que no va en un canal abierto a cualquiera, por la categoría de Amazon, el título o la sinopsis.
ADULTOS = re.compile(r'er[oó]tic|sexo explícito|contenido (?:sexual )?expl[ií]cito|\+ ?18|solo (?:para )?adultos', re.I)

# El precio que se paga, tal como lo lee un lector de pantalla: no lo confunde con los de otros libros de la página.
PRECIO = re.compile(r'apex-pricetopay-accessibility-label"[^>]*>\s*([\d.,]+)\s*€')


def lista_gratis(documento):
    """[(asin, título)] de la lista «Top 100 gratis», en su orden, solo los que marcan 0,00 €."""
    out = []
    for bloque in documento.split('id="gridItemRoot"')[1:]:
        asin = re.search(r'data-asin="([A-Z0-9]{10})"', bloque)
        titulo = re.search(r'<img alt="([^"]+)"', bloque)
        if asin and titulo and re.search(r'>0,00\s*€<', html.unescape(bloque)):
            out.append((asin.group(1), html.unescape(titulo.group(1))))
    return out


def ficha(asin, leer=amazon_plano.fetch):
    """Datos comprobados del Kindle en su ficha, o el motivo (texto) por el que no se publica."""
    documento = leer(f'https://www.amazon.es/dp/{asin}')
    x = edge_extract(documento)
    precio = PRECIO.search(html.unescape(documento))
    if x.get('captcha') or not x.get('titulo'):
        raise OSError('Amazon no ha dado la ficha')
    if not precio:
        return 'sin precio de compra'
    if (x.get('migas') or [''])[0] != 'Tienda Kindle':
        return 'no es un Kindle'
    if (x.get('detalles') or {}).get('Idioma') != 'Español':
        return 'no está en español'
    sinopsis = re.sub(r'\s+', ' ', x.get('descripcion') or '').strip()
    if ADULTOS.search(' '.join([*x['migas'], x['titulo'], sinopsis])):
        return 'solo para adultos'
    nota = re.match(r'(\d)[,.](\d)', x.get('valoracion') or '')
    votos = int(re.sub(r'\D', '', x.get('valoraciones') or '') or 0)
    if not nota or votos < VOTOS_MINIMOS or float('.'.join(nota.groups())) < NOTA_MINIMA:
        return 'sin buena nota suficiente'
    return {
        'asin': asin, 'titulo': x['titulo'].strip(),
        'autor': ', '.join(f['nombre'] for f in x.get('firma') or [] if f.get('rol') == 'Autor')[:150],
        'precio_centimos': euros_cents(precio.group(1) + ' €'), 'sinopsis': sinopsis[:400],
        'genero': next((m for m in x['migas'][2:3]), ''), 'nota': f'{",".join(nota.groups())} ({miles(votos)} valoraciones)',
        'portada': f'https://m.media-amazon.com/images/I/{x["portada"]}._SL800_.jpg' if x.get('portada') else '',
    }


def pedir_json(url):
    with urlopen(Request(url, headers={'User-Agent': 'telegram-kindle'}), timeout=60) as r:
        return json.load(r)


def prueba_kindle(leer=fetch_amazon_page):
    """Duración de la prueba que ofrece hoy Amazon («2 meses»), o '' si no la dice: entonces el mensaje no la nombra."""
    try:
        texto = ' '.join(re.sub('<[^>]*>', ' ', html.unescape(leer(KINDLE_UNLIMITED_TRIAL))).split())
    except OSError:
        return ''
    m = re.search(r'\b([1-9]\d? (?:días|mes|meses)) (?:por 0,00 ?€|gratis)', texto)
    return m.group(1) if m else ''


def seleccionar(enviados, leer_pagina=fetch_amazon_page, leer_ficha=ficha, leer_ofertas=lambda: pedir_json(OFERTAS)):
    """(libros, descartes). Primero los gratuitos en el orden de la lista; después, las rebajas de mayor descuento."""
    libros, descartes, abiertas = [], [], 0
    gratis = [(a, 0) for a, _t in lista_gratis(leer_pagina(GRATIS))]
    if not gratis:
        raise OSError('La lista de Kindle gratis ha llegado vacía')
    ofertas = [(asin_from_url(o['url']), o['precio_antes_centimos']) for o in leer_ofertas()['ofertas']
               if o['formato'] == 'ebook' and o['descuento_pct'] >= DESCUENTO_MINIMO]
    # Las rebajas tienen su propio hueco de fichas: si no, un mal día de gratuitos las dejaba sin mirar.
    for candidatos, cuantos, tope in ((gratis, NUM_GRATIS, MAX_FICHAS - 4), (ofertas, NUM_OFERTAS, MAX_FICHAS)):
        elegidos = 0
        for asin, antes in candidatos:
            if elegidos >= cuantos or abiertas >= tope:
                break
            if not asin or asin in enviados:
                continue
            abiertas += 1
            libro = leer_ficha(asin)
            if isinstance(libro, str):
                descartes.append((asin, libro))
            elif not antes and libro['precio_centimos'] != 0:
                descartes.append((asin, 'ya no es gratis'))
            elif antes and libro['precio_centimos'] * 100 > antes * (100 - DESCUENTO_MINIMO):
                descartes.append((asin, 'ya no está rebajado'))
            else:
                libros.append({**libro, 'antes_centimos': antes})
                elegidos += 1
    return libros, descartes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--ver', action='store_true', help='enseña la selección sin lanzar el envío')
    args = parser.parse_args(argv)
    ahora = datetime.now(ZoneInfo('Europe/Madrid'))
    print(f'[{ahora:%Y-%m-%d %H:%M}] inicio', flush=True)
    enviados = json.loads(HISTORIAL.read_text(encoding='utf-8')) if HISTORIAL.is_file() else {}
    if ahora.date().isoformat() in enviados.values() and not args.ver:
        print('ya se lanzó hoy')
        return 0
    try:
        libros, descartes = seleccionar(enviados)
    except OSError as exc:
        print(f'ERROR: {exc}')
        return 1
    for asin, motivo in descartes:
        print(f'  fuera {asin}: {motivo}')
    for b in libros:
        print(f'  {b["asin"]} {b["precio_centimos"]} cts (antes {b["antes_centimos"]}) {b["titulo"][:70]} · {b["genero"]} · {b["nota"]}')
    if args.ver:
        print('  prueba de Kindle+ hoy:', prueba_kindle() or 'sin duración')
        return 0
    if not libros:
        print('nada que publicar hoy')
        return 0
    seleccion = json.dumps({'fecha': ahora.date().isoformat(), 'hora': f'{datetime.now(ZoneInfo("Europe/Madrid")):%H:%M}',
                            'prueba': prueba_kindle(), 'libros': libros}, ensure_ascii=False)
    # El JSON va por la entrada estándar: en la línea de órdenes de Windows, comillas y longitud lo rompían.
    subprocess.run(['gh', 'workflow', 'run', WORKFLOW, '-R', REPO, '--ref', 'main', '--json'], input=json.dumps({'kindle': seleccion}),
                   text=True, encoding='utf-8', check=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    HISTORIAL.parent.mkdir(parents=True, exist_ok=True)
    HISTORIAL.write_text(json.dumps({**enviados, **{b['asin']: ahora.date().isoformat() for b in libros}}, indent=1), encoding='utf-8')
    print(f'lanzado con {len(libros)} libros')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
