#!/usr/bin/env python3
"""En qué lengua y con qué acento está grabado el audiolibro que enlaza cada ficha → `data/reading-audiolibros.json`.

Amazon agrupa las ediciones de una obra en todas las lenguas, así que una ficha en español puede acabar ofreciendo la
grabación inglesa: el 28/12 lo hacían 65 («La compañera», de Freida McFadden; «El desierto de los tártaros»). Amazon no
dice la lengua en la lista de formatos, pero sí quién lee, y el catálogo público de Audible dice en qué lengua lee esa
persona a ese autor. El generador quita de la ficha lo que no está en español (`sin_audiolibros_de_otra_lengua`).

    python scripts/audiolibros_idioma.py [--minutos 10] [--ensayo]

Corre cada día en «Autores pendientes» (refresh-reading-catalogue.py). Solo guarda lo que se puede demostrar: sin dato, el
código no se apunta y la ficha no dice nada del acento.
"""
import argparse
import json
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATOS = 'data/reading-audiolibros.json'
API = 'https://api.audible.es/1.0/catalog/products?'
ACENTOS = {'Castilian Spanish': 'castellano', 'Latin American Spanish': 'latino', 'Mexican Spanish': 'latino'}
LENGUAS = {'english': 'en', 'french': 'fr', 'german': 'de', 'italian': 'it', 'portuguese': 'pt', 'galician': 'gl',
           'catalan': 'ca', 'basque': 'eu', 'russian': 'ru', 'japanese': 'ja', 'dutch': 'nl', 'polish': 'pl'}
OTRA = 'otra'
MIN_VOZ = 10  # grabaciones de una voz, todas en otra lengua, para darla por voz de esa lengua
PAUSA = 1.2


class Frenado(RuntimeError):
    """Audible pide parar: se guarda lo hecho y se sigue otro día."""


def plano(texto):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode().lower()))


def titulo_corto(titulo):
    return re.split(r'[:(\[]', titulo or '')[0].strip()


def codigo(oferta):
    m = re.search(r'/dp/([A-Z0-9]{10})', oferta.get('url') or '')
    return m[1] if oferta.get('formato') == 'audiolibro' and m else None


def pedir(**consulta):
    """[(título, lengua, acento, voces)] del catálogo de Audible; [] si no contesta algo legible."""
    q = urllib.parse.urlencode({**consulta, 'num_results': 50,
                                'response_groups': 'product_desc,product_attrs,contributors'})
    pedido = urllib.request.Request(API + q, headers={'User-Agent': 'catalogo-libros/1.0'})
    try:
        with urllib.request.urlopen(pedido, timeout=40) as r:  # nosec B310 - dirección fija de Audible
            productos = json.load(r).get('products') or []
    except urllib.error.HTTPError as exc:
        if exc.code in (429, 503):
            raise Frenado(f'Audible respondió {exc.code}') from exc
        return []
    except (OSError, ValueError):
        return []
    return [(p['title'], p.get('language'), p.get('voice_description'), [v['name'] for v in p.get('narrators') or []])
            for p in productos if p.get('title')]


def con_voz(productos, voces):
    mias = {plano(v) for v in voces} - {''}
    return [p for p in productos if mias & {plano(v) for v in p[3]}]


def veredicto(productos):
    """«castellano», «latino», la lengua si nada está en español, o None si no hay una sola respuesta."""
    lenguas = {p[1] for p in productos if p[1]}
    if lenguas == {'spanish'}:
        acentos = {ACENTOS[p[2]] for p in productos if p[2] in ACENTOS}
        return acentos.pop() if len(acentos) == 1 else None
    if len(lenguas) == 1:
        return LENGUAS.get(lenguas.pop(), OTRA)
    return None


def decidir(titulo, voces, por_titulo, por_voz=(), solo_voz=()):
    """`por_titulo`: lo que Audible tiene con ese título y autor; `por_voz`: de ese autor con esa voz; `solo_voz`: todo lo
    de esa voz. Un libro en catalán con su título catalán no es un error: se deja como está."""
    mismos = [p for p in por_titulo if plano(titulo_corto(p[0])) == plano(titulo_corto(titulo))]
    if not voces:
        dicho = veredicto(mismos)
        return dicho if dicho in ACENTOS.values() else None
    leidos = con_voz(mismos, voces) or con_voz(por_voz, voces)
    if leidos:
        dicho = veredicto(leidos)
        propio = any(plano(titulo_corto(p[0])) == plano(titulo_corto(titulo)) for p in leidos)
        return None if propio and dicho not in ACENTOS.values() else dicho
    suyas = Counter(p[1] for p in con_voz(solo_voz, voces) if p[1])
    if len(suyas) == 1 and 'spanish' not in suyas and sum(suyas.values()) >= MIN_VOZ:
        return LENGUAS.get(next(iter(suyas)), OTRA)
    return None


def consultar(titulo, autor, voces):
    por_titulo = pedir(title=titulo_corto(titulo), author=autor)
    time.sleep(PAUSA)
    if (dicho := decidir(titulo, voces, por_titulo)) or not voces:
        return dicho
    por_voz = pedir(narrator=voces[0], author=autor)
    time.sleep(PAUSA)
    if con_voz(por_voz, voces):
        return decidir(titulo, voces, por_titulo, por_voz)
    solo_voz = pedir(narrator=voces[0])
    time.sleep(PAUSA)
    return decidir(titulo, voces, por_titulo, por_voz, solo_voz)


def pendientes(libros, sabidos):
    """{código: libro} de los audiolibros enlazados en fichas en español de los que no se sabe la lengua."""
    out = {}
    for b in libros:
        if b.get('idioma', 'es') != 'es' or not b.get('autores'):
            continue
        for oferta in b.get('formatos_compra') or []:
            if (c := codigo(oferta)) and c not in sabidos:
                out.setdefault(c, b)
    return out


def guardar(sabidos, ruta):
    ruta.write_bytes((json.dumps(dict(sorted(sabidos.items())), ensure_ascii=False, indent=0) + '\n').encode())


def repasar(libros, ruta, *, minutos=10, hoy=None, consultar=consultar, reloj=time.monotonic):
    """Pregunta por los que faltan hasta agotar `minutos` y guarda. Los que Audible no aclara vuelven a la lista: cada
    día sale otro orden, así que ninguno tapa a los nuevos."""
    sabidos = json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {}
    faltan = sorted(pendientes(libros, sabidos).items())
    random.Random((hoy or date.today()).isoformat()).shuffle(faltan)  # nosec B311 - reparto, no seguridad
    limite, vistos, nuevos = reloj() + minutos * 60, 0, Counter()
    for c, b in faltan:
        if reloj() >= limite:
            break
        try:
            dicho = consultar(b['titulo'], b['autores'][0], b.get('narradores') or [])
        except Frenado as exc:
            print(f'::warning::Idioma de audiolibros: {exc}; se sigue mañana', flush=True)
            break
        vistos += 1
        if dicho:
            sabidos[c] = dicho
            nuevos[dicho] += 1
    if nuevos:
        guardar(sabidos, ruta)
    print(f'Idioma de audiolibros: {vistos} de {len(faltan)} mirados, nuevos {dict(nuevos)}', flush=True)
    return nuevos


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--minutos', type=float, default=10)
    p.add_argument('--ensayo', action='store_true', help='cuenta los que faltan y no pregunta')
    args = p.parse_args()
    sys.path.insert(0, str(ROOT / 'scripts'))
    import reading_catalogue_store
    libros = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
    ruta = ROOT / DATOS
    if args.ensayo:
        print(len(pendientes(libros, json.loads(ruta.read_text(encoding='utf-8')))), 'por mirar')
        return
    repasar(libros, ruta, minutos=args.minutos)


if __name__ == '__main__':
    main()
