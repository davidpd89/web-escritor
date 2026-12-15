"""Muestra real contra Amazon: ¿qué formatos digitales tiene un libro publicado que la web no enseña, y por qué se perdieron?

Uso: python scripts/muestra_formatos_amazon.py medir <n> [semilla] > muestra.json
     python scripts/muestra_formatos_amazon.py cifras muestra.json > cifras.json
     python scripts/muestra_formatos_amazon.py fixture muestra.json tests/fixtures/formatos-amazon-verificados.json

Elige n libros publicados sin ebook o sin audiolibro (al azar, semilla fija) y, para cada uno, compara tres cosas:
- la VERDAD: los formatos que la ficha de Amazon.es del libro enseña en su selector (tmm-grid-swatch);
- lo que deja el MÉTODO ANTERIOR: refresh_offers real sobre una copia del libro, con un proveedor sin getVariations
  (búsqueda por título y autor en KindleStore + audio);
- lo que deja el MÉTODO NUEVO: el mismo refresh_offers con getVariations del ASIN de la edición.
Las dos pasadas parten del libro forzado a «nunca buscado», así que lo que separa la verdad del método anterior es el método;
lo que separa el método anterior de la web real es además la cadencia (cuándo le toca buscar: discovery_reason).
Credenciales: entorno o .env.local.
"""
import json
import os
import random
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
from reading_ratings_refresh import isbn13  # noqa: E402
from sondeo_amazon_formatos import env_local  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIGITAL = ('ebook', 'audiolibro')
TAG = 'davidporto-21'


def items_of(payload):
    container = next((v for f in ('searchResult', 'itemsResult', 'itemResults') if isinstance(v := (payload or {}).get(f), dict)), {})
    return [i for i in container.get('items', []) if isinstance(i, dict)]


class SinVariaciones:
    """El proveedor de antes del 14/12: lo mismo sin getVariations, para medir el método anterior con el código real."""
    def __init__(self, real):
        self._real = real
        self.requests = 0

    def __call__(self, book):
        self.requests += 1
        return self._real(book)

    def discover(self, book):
        self.requests += 1
        return self._real.discover(book)

    def discover_audio(self, book):
        self.requests += 1
        return self._real.discover_audio(book)

    def items(self, asins):
        self.requests += 1
        return self._real.items(asins)


class ConVariaciones(SinVariaciones):
    def variations(self, asin):
        self.requests += 1
        return self._real.variations(asin)


def pasada(book, provider, now):
    """Formatos que deja refresh_offers sobre una copia forzada a «nunca buscado» y sin precios revisados."""
    copia = json.loads(json.dumps(book))
    copia['formatos_amazon_buscados'] = None
    copia.pop('precios_amazon_revision', None)
    _, stats = m.refresh_offers({'libros': [copia]}, {'offers': []}, provider, TAG, now, sweep_days=1)
    return {o['formato']: m.asin_from_url(o['url']) for o in copia.get('formatos_compra', [])}, stats


def motivo_de_noche(book, now, dia_metodo):
    """Por qué le tocaría buscar a este libro esta noche con un método que cambió el `dia_metodo` (None = no le toca)."""
    with patch.object(m, 'DISCOVERY_METHOD_DAY', dia_metodo):
        return m.discovery_reason(book, now)


def clase_del_fallo(book, fmt, antes, despues, verdad_asin, noche_antes):
    if fmt in antes and antes[fmt] == verdad_asin:
        return 'cadencia:no_le_tocaba_buscar' if not noche_antes else 'cadencia:le_toca_pero_aun_no_se_buscado'
    if fmt in despues:
        sucio = bool(re.search(r'[\(\[]', book.get('titulo') or '')) or ':' in (book.get('titulo') or '')
        return 'busqueda:titulo_con_parentesis_o_subtitulo' if sucio else 'busqueda:titulo_o_autor_no_casan'
    return 'ni_la_busqueda_ni_variaciones:sin_oferta_con_precio_o_fuera_de_la_familia'


def medir(n, seed):
    env_local()
    random.seed(seed)
    catalogue = store.load(ROOT / 'data/reading-catalogue.json')
    pool = []
    for b in catalogue['libros']:
        if b.get('estado') != 'publicado' or not isbn13(b.get('isbn13')):
            continue
        if not set(DIGITAL) <= {o['formato'] for o in b.get('formatos_compra', [])}:
            pool.append(b)
    sample = random.sample(pool, min(n, len(pool)))
    real = m.CreatorsPrices(os.environ['AMAZON_CREATORS_CLIENT_ID'], os.environ['AMAZON_CREATORS_CLIENT_SECRET'], TAG)
    now = datetime.now(timezone.utc)
    rows = []
    for book in sample:
        have = {o['formato'] for o in book.get('formatos_compra', [])}
        row = {'id': book['id'], 'isbn13': book['isbn13'], 'titulo': book['titulo'], 'editorial': book.get('editorial'),
               'fecha_publicacion': book.get('fecha_publicacion'), 'buscado': book.get('formatos_amazon_buscados'),
               'pagina_buscada': book.get('formatos_pagina_buscados'), 'titulo_de_busqueda': m.search_title(book),
               'formatos_web': sorted(have), 'pool_total': len(pool), 'asin_pagina': m.page_asin(book)}
        try:
            document = m.fetch_amazon_page(f'https://www.amazon.es/dp/{row["asin_pagina"]}') if row['asin_pagina'] else ''
        except (OSError, ValueError) as exc:
            document, row['error_pagina'] = '', str(exc)[:80]
        truth = m.swatch_formats(document, row['asin_pagina']) if 'tmm-grid-swatch' in document else {}
        row['pagina_legible'] = bool(truth)
        row['verdad'] = truth
        try:
            antes_p, despues_p = SinVariaciones(real), ConVariaciones(real)
            antes, _ = pasada(book, antes_p, now)
            despues, _ = pasada(book, despues_p, now)
        except RuntimeError as exc:
            row['error_api'] = str(exc)[:80]
            rows.append(row)
            continue
        row['antes'], row['despues'] = antes, despues
        row['peticiones'] = {'antes': antes_p.requests, 'despues': despues_p.requests}
        noche = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)  # la primera carga con el método nuevo
        row['noche'] = {'antes': motivo_de_noche(book, noche, date(2026, 12, 12)), 'despues': motivo_de_noche(book, noche, date(2026, 12, 15))}
        row['perdidos'] = {}
        for fmt in DIGITAL:
            if fmt in truth and fmt not in have:
                row['perdidos'][fmt] = {'asin': truth[fmt], 'clase': clase_del_fallo(book, fmt, antes, despues, truth[fmt], row['noche']['antes'])}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), file=sys.stderr, flush=True)
    print(json.dumps(rows, ensure_ascii=False, indent=1))


def cifras(rows):
    """Cifras de una muestra: cuántos formatos reales faltan en la web, cuántos deja cada método y por qué clase se perdieron."""
    ok = [r for r in rows if 'error_api' not in r]
    legibles = [r for r in ok if r['pagina_legible']]
    reales = [(r, f) for r in legibles for f in DIGITAL if f in r['verdad'] and f not in r['formatos_web']]
    por = lambda clave, ver: sum(1 for r, f in reales if r[clave].get(f) == r['verdad'][f]) if ver else None
    return {
        'muestra': len(rows), 'con_error_api': len(rows) - len(ok), 'con_ficha_legible': len(legibles),
        'formatos_digitales_reales_que_la_web_no_tiene': len(reales),
        'libros_afectados': len({r['id'] for r, _ in reales}),
        'de_ellos_kindle': sum(1 for _, f in reales if f == 'ebook'), 'de_ellos_audiolibro': sum(1 for _, f in reales if f == 'audiolibro'),
        'recuperados_por_el_metodo_anterior': por('antes', True), 'recuperados_por_el_metodo_nuevo': por('despues', True),
        'por_clase_del_fallo': dict(Counter(r['perdidos'][f]['clase'] for r, f in reales)),
        'le_tocaba_buscar_esta_noche_antes': sum(1 for r, _ in reales if r['noche']['antes']),
        'le_tocaba_buscar_esta_noche_despues': sum(1 for r, _ in reales if r['noche']['despues']),
        'peticiones_por_libro_antes': round(sum(r['peticiones']['antes'] for r in ok) / max(1, len(ok)), 2),
        'peticiones_por_libro_despues': round(sum(r['peticiones']['despues'] for r in ok) / max(1, len(ok)), 2),
        'formatos_del_metodo_nuevo_que_la_ficha_no_confirma': sum(1 for r in legibles for f, a in r['despues'].items() if f in DIGITAL and r['verdad'].get(f) != a),
        'nunca_leida_la_pagina': sum(1 for r in ok if not r['pagina_buscada']),
        'nunca_buscado_kindle': sum(1 for r in ok if not r['buscado']),
    }


CONSERVAR = {'itemInfo': ('title', 'byLineInfo', 'externalIds', 'classifications', 'contentInfo'),
             'offersV2': ('listings',)}


def recortar(item):
    """Lo mínimo de un resultado de Creators que lee select_offers: el fixture pesa kilobytes, no megas."""
    out = {'asin': item['asin']}
    for clave, hijos in CONSERVAR.items():
        if isinstance(item.get(clave), dict):
            out[clave] = {h: item[clave][h] for h in hijos if h in item[clave]}
    return out


def guardar_fixture(muestra, salida, control='isbn-9788417528973', negativos=12):
    """Guarda la muestra VERIFICADA contra la ficha de Amazon como fixture del contrato: por libro, su ficha mínima, los
    formatos digitales que la ficha confirma (ASIN) y la respuesta de getVariations de ese día. Incluye el caso de control
    y unos libros sin Kindle ni audio (la carga no debe inventarlos). tests/test_amazon_formatos_verificados.py la reproduce."""
    env_local()
    rows = json.loads(Path(muestra).read_text(encoding='utf-8'))
    catalogue = {b['id']: b for b in store.load(ROOT / 'data/reading-catalogue.json')['libros']}
    real = m.CreatorsPrices(os.environ['AMAZON_CREATORS_CLIENT_ID'], os.environ['AMAZON_CREATORS_CLIENT_SECRET'], TAG)
    elegidos = [r for r in rows if r.get('perdidos') and r['id'] in catalogue]
    elegidos += [r for r in rows if r.get('pagina_legible') and not any(f in r['verdad'] for f in DIGITAL)][:negativos]
    if control not in {r['id'] for r in elegidos}:
        elegidos.append({'id': control, 'asin_pagina': m.page_asin(catalogue[control]), 'verdad': None})
    libros = []
    for r in elegidos:
        b = catalogue[r['id']]
        verdad = r['verdad']
        if verdad is None:
            verdad = m.swatch_formats(m.fetch_amazon_page(f'https://www.amazon.es/dp/{r["asin_pagina"]}'), r['asin_pagina'])
        familia = real.variations(r['asin_pagina'])
        if r['id'] == control and not any(f in verdad for f in DIGITAL):
            # La ficha puede no pintar el selector al leerla sin navegador: para el caso de control vale el grupo que Amazon
            # da con getVariations (el mismo que su ficha).  Kindle B0HS6PV9TV, visto por el jefe el 14/12.
            verdad = {f: a for a, f in m.family_of(b, familia, r['asin_pagina']).items() if f in DIGITAL}
        libros.append({
            'libro': {k: b.get(k) for k in ('id', 'estado', 'isbn13', 'titulo', 'autores', 'editorial', 'formato_edicion',
                                           'fecha_publicacion', 'fecha_verificacion') if k in b}
                    | {'formatos_compra': [{k: o[k] for k in ('formato', 'url') if k in o} for o in b.get('formatos_compra', [])]},
            'asin_ficha': r['asin_pagina'],
            'formatos_verificados_en_la_ficha': {f: a for f, a in verdad.items() if f in DIGITAL},
            'getVariations': {'itemsResult': {'items': [recortar(i) for i in items_of(familia)]}}})
    texto = {'verificado_el': datetime.now(timezone.utc).date().isoformat(), 'control': control,
             'fuente': 'ficha amazon.es (tmm-grid-swatch) y Creators getVariations, scripts/muestra_formatos_amazon.py', 'libros': libros}
    Path(salida).write_text(json.dumps(texto, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(libros)} libros, {sum(len(l["formatos_verificados_en_la_ficha"]) for l in libros)} formatos digitales verificados')


if __name__ == '__main__':
    if sys.argv[1] == 'medir':
        medir(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    elif sys.argv[1] == 'fixture':
        guardar_fixture(sys.argv[2], sys.argv[3])
    else:
        print(json.dumps(cifras(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))), ensure_ascii=False, indent=1))
