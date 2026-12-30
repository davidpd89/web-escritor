"""Selección diaria de los canales «Ebooks gratis y ofertas» y «Audiolibros»: corre en el PC y lanza el publicador de GitHub.

Los canales de libros con más público en español viven de esto: 159.435 suscriptores el que solo da Kindle gratis, frente
a 3-15 en nuestros canales de novedades (t.me, 25/12/2026). Amazon da la lista de los más descargados gratis en una
petición normal; aquí se abre la ficha de cada candidato, se comprueba que sigue a 0,00 €, que está en español y que
tiene buena nota, y se añaden rebajas de Kindle del catálogo (/recomendaciones/ofertas.json) comprobadas igual.

Los audiolibros salen del catálogo, pero solo se publican si su ficha existe hoy, es de audio, está en español y ya se
puede escuchar (27/12/2026: salieron uno retirado y otro en francés). GitHub no puede mirarlo: Amazon no le responde.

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
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amazon_plano  # noqa: E402
import canales_comunidad  # noqa: E402
from miles_es import miles  # noqa: E402
from pruebas_amazon import KINDLE_UNLIMITED_TRIAL  # noqa: E402
from portada_provisional import en_la_web  # noqa: E402
from reading_amazon_market import asin_from_url, digital_title_matches, edge_extract, euros_cents, fetch_amazon_page  # noqa: E402
from reading_signos import reparar_signos  # noqa: E402
from reading_telegram import MONTHS  # noqa: E402

REPO = 'davidpd89/web-escritor'
WORKFLOW = 'reading-telegram-publish.yml'
GRATIS = 'https://www.amazon.es/gp/bestsellers/digital-text/?tf=1'
OFERTAS = 'https://davidportodiaz.com/recomendaciones/ofertas.json'
HISTORIAL = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'web-escritor' / 'telegram-kindle' / 'enviados.json'

NUM_GRATIS, NUM_OFERTAS = 3, 2
MAX_FICHAS = 14  # fichas abiertas al día: Amazon admite pocas lecturas seguidas (25/12, #3012)
MAX_FICHAS_AUDIO = 12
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
    sinopsis = reparar_signos(re.sub(r'\s+', ' ', x.get('descripcion') or '').strip())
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


# Amazon frena a ratos una petición normal. Un fallo suelto nunca deja sin envío el día (28/12: cinco pasadas seguidas
# perdidas, cada una por la primera ficha o lista que no llegó): se reintenta, se salta esa ficha y solo se deja de pedir
# cuando fallan FALLOS_SEGUIDOS a la vez, que ya es un freno y no un tropiezo.
ESPERAS = (20, 60)
FALLOS_SEGUIDOS = 3
SIN_LEER = 'no se pudo leer'


def con_paciencia(leer, *args, sirve=bool):
    """Lo que devuelve `leer`, reintentando; si no llega, el motivo como OSError."""
    for espera in (*ESPERAS, None):
        try:
            resultado = leer(*args)
            if sirve(resultado):
                return resultado
            motivo = OSError('respuesta vacía')
        except (OSError, ValueError) as exc:
            motivo = exc
        if espera is None:
            raise OSError(str(motivo)) from motivo
        time.sleep(espera)


def seleccionar(enviados, leer_pagina=fetch_amazon_page, leer_ficha=ficha, leer_ofertas=lambda: pedir_json(OFERTAS)):
    """(libros, descartes). Primero los gratuitos en el orden de la lista; después, las rebajas de mayor descuento."""
    libros, descartes, abiertas = [], [], 0
    try:  # sin la lista de gratuitos todavía quedan las rebajas
        gratis = [(a, 0) for a, _t in con_paciencia(lambda: lista_gratis(leer_pagina(GRATIS)))]
    except OSError as exc:
        gratis = []
        descartes.append(('lista-gratis', f'{SIN_LEER}: {exc}'))
    ofertas = [(asin_from_url(o['url']), o['precio_antes_centimos']) for o in leer_ofertas()['ofertas']
               if o['formato'] == 'ebook' and o['descuento_pct'] >= DESCUENTO_MINIMO]
    # Las rebajas tienen su propio hueco de fichas: si no, un mal día de gratuitos las dejaba sin mirar.
    for candidatos, cuantos, tope in ((gratis, NUM_GRATIS, MAX_FICHAS - 4), (ofertas, NUM_OFERTAS, MAX_FICHAS)):
        elegidos = seguidos = 0
        for asin, antes in candidatos:
            if elegidos >= cuantos or abiertas >= tope or seguidos >= FALLOS_SEGUIDOS:
                break
            if not asin or asin in enviados:
                continue
            abiertas += 1
            try:
                libro = con_paciencia(leer_ficha, asin)
                seguidos = 0
            except OSError as exc:
                libro, seguidos = f'{SIN_LEER}: {exc}', seguidos + 1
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


def ficha_audio(libro, hoy, leer=amazon_plano.fetch):
    """El candidato con los datos de su ficha de audio de hoy, o el motivo (texto) por el que no se publica."""
    try:
        x = edge_extract(leer(f'https://www.amazon.es/dp/{libro["asin"]}'))
    except HTTPError as exc:
        if exc.code in (404, 410):
            return 'ya no está en Amazon'
        raise
    if x.get('captcha') or not x.get('titulo'):
        raise OSError('Amazon no ha dado la ficha')
    detalles = x.get('detalles') or {}
    if not (detalles.get('Narrador') or detalles.get('Duración del título')):
        return 'no es un audiolibro'
    if detalles.get('Idioma') != 'Español':
        return 'no está en español'
    m = re.fullmatch(r'(\d{1,2}) (?:de )?([a-z]+)\.? (?:de )?(\d{4})', str(detalles.get('Fecha de publicación') or '').strip().lower())
    if m and m.group(2) in MONTHS and date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1))) > hoy:
        return 'aún no se puede escuchar'
    if not digital_title_matches(x['titulo'], libro['titulo']):
        return f'es otro título: {x["titulo"][:60]}'
    narradores = ', '.join(f['nombre'] for f in x.get('firma') or [] if 'Narrador' in str(f.get('rol')) and f.get('nombre'))
    return {**libro, 'titulo': x['titulo'].strip(), 'sinopsis': libro['sinopsis'][:400], 'narradores': (narradores or libro['narradores'])[:150],
            'portada': f'https://m.media-amazon.com/images/I/{x["portada"]}._SL800_.jpg' if x.get('portada') else ''}


def candidatos_audio(hoy):
    """Audiolibros recientes del catálogo de main, con las mismas reglas de la web."""
    from reading_telegram_worker import main_catalogue, main_json
    datos, rutas = main_catalogue(), main_json('reading-amazon-rutas.json')
    desde = (hoy - timedelta(days=canales_comunidad.AUDIO_DIAS)).isoformat()  # clasificar los 30.000 tardaba minutos
    libros = [b for b in datos['libros'] if str(b.get('fecha_publicacion') or '') >= desde and en_la_web(b)]
    veredictos = main_json('reading-classification-verdicts.json')
    web = canales_comunidad.rutas_por_libro(rutas, libros, datos['libro_categorias'], veredictos,
                                            main_json('reading-classification-gpt.json'))
    canales = [g for g in main_json('communities.json')['groups'] if g.get('rutas') and g.get('platform') == 'telegram']
    nombres = {c['id']: c['nombre'] for c in datos['categorias'] if c.get('tipo') == 'genero'}
    propias = {}
    for r in datos['libro_categorias']:
        propias.setdefault(r['libro_id'], []).append(r['categoria_id'])

    def genero(b):  # el mismo rótulo que llevaría en su canal temático, no la primera ruta de Amazon a secas
        ficha = {'title': b['titulo'], 'rutas': web.get(b['id']) or [], 'categories': propias.get(b['id'], []), 'veredicto': veredictos.get(b['id'])}
        return next(iter(canales_comunidad.con_genero_web(ficha, rutas, canales, nombres).get('genres') or ()), '')

    return canales_comunidad.audiolibros(libros, hoy, genero, asin_from_url, web)


def seleccionar_audio(enviados, candidatos, hoy, leer_ficha=ficha_audio):
    """(audiolibros, descartes): los más recientes que hoy se pueden escuchar en español."""
    libros, descartes, abiertas, seguidos = [], [], 0, 0
    for candidato in candidatos:
        if len(libros) >= canales_comunidad.AUDIO_AL_DIA or abiertas >= MAX_FICHAS_AUDIO or seguidos >= FALLOS_SEGUIDOS:
            break
        if f'audio-{candidato["asin"]}' in enviados:
            continue
        abiertas += 1
        try:
            libro = con_paciencia(leer_ficha, candidato, hoy)
            seguidos = 0
        except OSError as exc:
            libro, seguidos = f'{SIN_LEER}: {exc}', seguidos + 1
        if isinstance(libro, str):
            descartes.append((candidato['asin'], libro))
        else:
            libros.append(libro)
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
    audios = []
    try:  # un fallo aquí no puede dejar sin ebooks el día
        audios, fuera = seleccionar_audio(enviados, candidatos_audio(ahora.date()), ahora.date())
        descartes += fuera
    except Exception as exc:  # red, Amazon o catálogo: hoy no hay audiolibros y se dice
        print(f'ERROR en audiolibros: {type(exc).__name__}: {exc}')
    for asin, motivo in descartes:
        print(f'  fuera {asin}: {motivo}')
    for b in libros:
        print(f'  {b["asin"]} {b["precio_centimos"]} cts (antes {b["antes_centimos"]}) {b["titulo"][:70]} · {b["genero"]} · {b["nota"]}')
    for b in audios:
        print(f'  {b["asin"]} audiolibro: {b["titulo"][:70]} · {b["genero"]} · narra {b["narradores"]}')
    if args.ver:
        print('  prueba de Kindle+ hoy:', prueba_kindle() or 'sin duración')
        return 0
    if not libros and not audios and any(motivo.startswith(SIN_LEER) for _asin, motivo in descartes):
        print('ERROR: Amazon no ha dejado leer nada; lo reintenta la pasada siguiente')
        return 1
    if not libros and not audios:
        print('nada que publicar hoy')
        return 0
    seleccion = json.dumps({'fecha': ahora.date().isoformat(), 'prueba': prueba_kindle(), 'libros': libros, 'audiolibros': audios}, ensure_ascii=False)
    # El JSON va por la entrada estándar: en la línea de órdenes de Windows, comillas y longitud lo rompían.
    subprocess.run(['gh', 'workflow', 'run', WORKFLOW, '-R', REPO, '--ref', 'main', '--json'], input=json.dumps({'kindle': seleccion}),
                   text=True, encoding='utf-8', check=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    HISTORIAL.parent.mkdir(parents=True, exist_ok=True)
    HISTORIAL.write_text(json.dumps({**enviados, **{b['asin']: ahora.date().isoformat() for b in libros},
                                     **{f'audio-{b["asin"]}': ahora.date().isoformat() for b in audios}}, indent=1), encoding='utf-8')
    print(f'lanzado con {len(libros)} ebooks y {len(audios)} audiolibros')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
