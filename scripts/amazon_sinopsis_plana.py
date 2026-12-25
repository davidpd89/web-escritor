"""Sinopsis de Amazon sin navegador: la descripción de la ficha /dp/ viene en el HTML que devuelve una petición normal.

El lector con Edge (reading-amazon-audit.py) lee la ficha entera, pero a unas 60 por hora; el 25/12/2026 tenía 27.700
libros en cola y 22.800 fichas publicadas sin sinopsis. Formatos, precios y Audible los pinta el navegador y siguen
siendo suyos; la sinopsis no (14 de 15 fichas de muestra la traían, 1,6 s cada una).

Lo leído se guarda en %LOCALAPPDATA%\\web-escritor\\amazon-sinopsis.json (AMAZON_SINOPSIS_REGISTRO lo cambia), común a
todos los worktrees, y lo publica `reading-amazon-audit.py publish` con sus mismas reglas (apply_synopsis). No entra en
el registro de fichas auditadas: el libro sigue pendiente de la lectura completa.

Una petición cada ~3 s, sin sesión. Un captcha o un 429/503 para la lectura ESPERA_BLOQUEO; al tercero seguido, termina.

Uso: python scripts/amazon_sinopsis_plana.py [--horas 8] [--max N]
"""
import argparse
import json
import os
import re
import sys
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_amazon_market import SINOPSIS_V, audit_asin, fetch_amazon_page, page_is_captcha, page_synopsis, page_title, title_matches, verified_formats  # noqa: E402
from sinopsis_google_books import cercania  # noqa: E402

MADRID = ZoneInfo('Europe/Madrid')
REPASO = timedelta(days=30)       # una ficha leída sin sinopsis, de otra obra o que no existe: al mes
REPASO_NOVEDAD = timedelta(days=7)  # una novedad suele estrenar ficha sin descripción (25/12: la mitad) y la recibe luego
ESPERA_BLOQUEO = 30 * 60
BLOQUEOS_MAX = 3
GUARDAR_CADA = 25


def ruta_registro():
    base = os.environ.get('AMAZON_SINOPSIS_REGISTRO')
    return Path(base) if base else Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'web-escritor' / 'amazon-sinopsis.json'


def cargar(ruta=None):
    ruta = ruta or ruta_registro()
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.exists() else {}


def guardar(registro, ruta=None):
    ruta = ruta or ruta_registro()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + '.tmp')
    tmp.write_text(json.dumps(registro, ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
    tmp.replace(ruta)


def ocupado(ruta=None):
    """True si otra lectura guardó hace menos de 5 min: dos a la vez se pisarían el registro y doblarían el ritmo."""
    latido = (ruta or ruta_registro()).with_suffix('.leyendo')
    return latido.exists() and time.time() - latido.stat().st_mtime < 300


def latir(ruta=None):
    latido = (ruta or ruta_registro()).with_suffix('.leyendo')
    latido.parent.mkdir(parents=True, exist_ok=True)
    latido.write_text(str(os.getpid()), encoding='utf-8')


def pendientes(libros, registro, hoy):
    """Publicados sin sinopsis, con ficha de Amazon a la que ir y sin leer hace poco: fechas cercanas primero."""
    limite, limite_novedad, reciente = ((hoy - d).isoformat() for d in (REPASO, REPASO_NOVEDAD, REPASO))
    fuera = [b for b in libros if b.get('estado') == 'publicado' and not b.get('sinopsis_breve') and not b.get('sinopsis_completa')
             and b.get('sinopsis_tipo') != 'resumen_propio' and audit_asin(b)
             and not (b['id'] in registro and registro[b['id']].get('fecha', '')
                  > (limite_novedad if (b.get('fecha_publicacion') or '') >= reciente else limite))]
    return sorted(fuera, key=lambda b: cercania(b, hoy))


def leer_ficha(libro, fetch, dia):
    """Registro de una ficha, o None si Amazon frena (captcha, 429 o 503): eso no dice nada del libro."""
    asin = audit_asin(libro)
    base = {'fecha': dia, 'asin': asin}
    try:
        documento = fetch(f'https://www.amazon.es/dp/{asin}')
    except HTTPError as exc:
        return None if exc.code in (429, 503) else {**base, 'estado': 'sin_ficha' if exc.code == 404 else f'http_{exc.code}'}
    if page_is_captcha(documento):
        return None
    titulo = page_title(documento)
    # La misma regla que audit_book: el ISBN-10 no siempre lleva a la misma obra; un ASIN ya verificado, sí.
    if not verified_formats(libro) and not title_matches(re.sub(r'\s*[\(\[].*?[\)\]]', '', titulo), libro.get('titulo', '')):
        return {**base, 'estado': 'otra_obra', 'titulo_amazon': titulo}
    return {**base, 'estado': 'ok', 'sinopsis_amazon': page_synopsis(documento), 'sinopsis_v': SINOPSIS_V}


def leer(libros, horas=8.0, maximo=None, fetch=fetch_amazon_page, parar=None, ruta=None, espera=ESPERA_BLOQUEO):
    """Lee las pendientes hasta el plazo. Devuelve el recuento por estado."""
    parar = parar or threading.Event()
    if ocupado(ruta):
        print('Sinopsis sin navegador: ya hay otra lectura en marcha', flush=True)
        return Counter()
    registro, cuenta = cargar(ruta), Counter()
    fin, bloqueos, sucio = time.monotonic() + horas * 3600, 0, 0
    cola = pendientes(libros, registro, datetime.now(MADRID).date())[:maximo]
    print(f'Sinopsis sin navegador: {len(cola)} fichas por leer', flush=True)
    i = 0
    while i < len(cola) and time.monotonic() < fin and not parar.is_set():
        libro = cola[i]
        latir(ruta)
        try:
            ficha = leer_ficha(libro, fetch, datetime.now(MADRID).date().isoformat())
        except (OSError, ValueError) as exc:  # red de ese libro: se queda pendiente para otra pasada
            cuenta['error'] += 1
            print(f'  {libro["id"]}: {type(exc).__name__}', flush=True)
            i += 1
            continue
        if ficha is None:
            bloqueos += 1
            cuenta['bloqueo'] += 1
            if bloqueos >= BLOQUEOS_MAX:
                print('Amazon sigue frenando: termino; la siguiente pasada sigue por aquí', flush=True)
                break
            print(f'Amazon frena: espera de {espera // 60} min', flush=True)
            hasta = time.monotonic() + espera
            while time.monotonic() < hasta and not parar.wait(min(60, espera)):
                latir(ruta)
            continue
        bloqueos, i = 0, i + 1
        registro[libro['id']] = ficha
        cuenta['con sinopsis' if ficha.get('sinopsis_amazon') else ficha['estado']] += 1
        sucio += 1
        if sucio >= GUARDAR_CADA:
            guardar(registro, ruta)
            sucio = 0
            if i % 200 < GUARDAR_CADA:
                print(f'  {i}/{len(cola)} {dict(cuenta)}', flush=True)
    if sucio:
        guardar(registro, ruta)
    (ruta or ruta_registro()).with_suffix('.leyendo').unlink(missing_ok=True)
    print(f'Sinopsis sin navegador: {dict(cuenta)}', flush=True)
    return cuenta


CAMPOS = ('id', 'estado', 'titulo', 'isbn13', 'fecha_publicacion', 'fecha_publicacion_parcial', 'sinopsis_breve',
          'sinopsis_completa', 'sinopsis_tipo', 'formatos_compra', 'url_amazon_afiliada', 'formato_edicion')


def libros_del_catalogo():
    """Solo lo que hace falta de cada libro: el catálogo entero son cientos de MB durante horas."""
    return [{k: b[k] for k in CAMPOS if k in b} for b in catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--horas', type=float, default=8.0)
    parser.add_argument('--max', type=int, default=None)
    args = parser.parse_args(argv)
    leer(libros_del_catalogo(), args.horas, args.max)


if __name__ == '__main__':
    main()
