#!/usr/bin/env python3
"""Lugares reales donde transcurre cada libro, para el atlas: los buscan las IA de los textos, de doce en doce libros.

27/12: con las frases de las sinopsis y Wikidata solo 579 libros de 30.000 tenían ciudad. Comparte con las fichas de autor,
sello y película el control de estilo, las reservas y la conversación con correcciones. Cada tanda se guarda en
`.local/reading-places/out/<slug>.json` (también los libros sin lugar, para no volver a preguntar) y
`reading-texts.py publish` junta lo comprobado en `data/atlas/libros-lugares.json`.

Uso:
  python scripts/reading-places.py pending
"""
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.local/reading-places'
OUT, STATE = BASE / 'out', BASE / 'state.json'
PROMPT = ROOT / 'scripts/templates/reading-places-prompt.md'
PUBLISHED = 'data/atlas/libros-lugares.json'
VERSION = 1
TANDA = 12  # libros por consulta
MAX_LUGARES = 6
MAX_ATTEMPTS = 2
SINOPSIS = 500  # caracteres: basta para saber de qué libro se habla
# Donde puede haber un lugar que visitar. Lo demás (técnica, oposiciones, cocina, idiomas…) gastaría consultas para nada.
CON_LUGAR = re.compile(r'Ficción|Literatura|Policíaca|Romántica|Fantasía|Historia|Biografías|Viajes|Cómics|Juvenil|Infantil')


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(Path(__file__).resolve().parent))
import demanda_google  # noqa: E402
import documentar_obras  # noqa: E402
import portada_provisional  # noqa: E402

st = load_module('reading_screen_texts_for_places', 'scripts/reading-screen-texts.py')
au, rt, catalogue = st.au, st.rt, st.catalogue
read_json, write_json, clean_text = au.read_json, au.write_json, au.clean_text


def hechos(out=OUT):
    """Ids de libro ya preguntados, tengan lugar o no."""
    return {b['id'] for ruta in Path(out).glob('*.json') for b in (read_json(ruta, {}) or {}).get('libros', [])}


def con_lugar(b):
    return portada_provisional.en_la_web(b) and any(CON_LUGAR.search(r) for r in b.get('categorias_amazon') or [] if isinstance(r, str))


def libros_pendientes(books, vistos, buscados=None):
    """Una edición por obra, sin las ya preguntadas; primero los que Google ya enseña, luego los más
    vendidos, los más valorados y los más nuevos."""
    ranks, opiniones, obras, filas = rt_ranks(), valoraciones(), set(), []
    candidatos = [b for b in books if con_lugar(b)]
    preguntadas = {_obra(b) for b in candidatos if b['id'] in vistos}
    for b in sorted(candidatos, key=lambda b: (-(buscados or {}).get(b.get('slug'), 0), ranks.get(b['id'], 10 ** 9), -opiniones.get(b['id'], 0), bool(b.get('autopublicado')), _al_reves(b.get('fecha_publicacion')), b['id'])):
        obra = _obra(b)
        if obra not in obras and obra not in preguntadas:
            obras.add(obra)
            filas.append(b)
    return filas


def _obra(b):
    return catalogue.edition_key(b['titulo']), au.fold((b.get('autores') or [''])[0])


def _al_reves(fecha):
    return -int(re.sub('[^0-9]', '', fecha or '') or 0)


def rt_ranks(root=ROOT):
    market = read_json(root / 'assets/reading-market.json', {}) or {}
    return {r['libro_id']: r['posicion'] for r in market.get('sales_ranks') or [] if r.get('libro_id') and isinstance(r.get('posicion'), int)}


def valoraciones(root=ROOT):
    """Cuántas opiniones tiene cada libro: de los conocidos hay lugares documentados, y son los que se buscan."""
    market = read_json(root / 'assets/reading-market.json', {}) or {}
    return {r['libro_id']: r['numero_valoraciones'] for r in market.get('ratings') or [] if r.get('libro_id') and isinstance(r.get('numero_valoraciones'), int)}


def tandas(books):
    """Payloads de TANDA libros. El slug sale de sus ids: la misma tanda en dos listas es la misma ficha."""
    for i in range(0, len(books), TANDA):
        grupo = books[i:i + TANDA]
        yield {'slug': 'l' + hashlib.sha256(' '.join(b['id'] for b in grupo).encode()).hexdigest()[:14], 'libros': [
            {'id': b['id'], 'titulo': b['titulo'], 'autores': b['autores'][:2],
             'sinopsis': catalogue.has_real_synopsis(b) and rt.source_text(b)[:SINOPSIS] or ''} for b in grupo]}


def build_prompt(p):
    return PROMPT.read_text(encoding='utf-8').replace('{{SLUG}}', p['slug']).replace('{{LIBROS}}', json.dumps(p['libros'], ensure_ascii=False, indent=1)) \
        + documentar_obras.apartado('lugares', {b['id']: b['titulo'] for b in p['libros']})


def _lugar(x):
    """El lugar limpio, o None si no está comprobado."""
    if not isinstance(x, dict) or clean_text(x.get('certeza')).lower() != 'alta':
        return None
    ciudad, pais, que, url = (clean_text(x.get(k)) for k in ('ciudad', 'pais', 'que', 'fuente'))
    if not ciudad or not pais or au.words(ciudad) > 6 or not re.fullmatch(r'https://[^\s<>"]+/[^\s<>"]+', url) or au.BAD_SOURCE.search(url) \
            or 'davidportodiaz.com' in url or au._text_errors('', que, 6, 45):
        return None
    sitio = clean_text(x.get('sitio'))
    return {'ciudad': ciudad, 'pais': pais, **({'sitio': sitio} if sitio and sitio.lower() not in ('null', 'ninguno') and sitio != ciudad else {}),
            'que': que, 'fuente': url}


def validate(p, t):
    if not isinstance(t, dict) or not isinstance(t.get('libros'), list):
        return None, ['la respuesta no es el objeto JSON pedido, con su lista «libros»']
    ids, libros = [b['id'] for b in p['libros']], {}
    for x in t['libros']:
        if isinstance(x, dict) and x.get('id') in ids and isinstance(x.get('lugares'), list):
            libros.setdefault(x['id'], [y for y in map(_lugar, x['lugares']) if y][:MAX_LUGARES])
    faltan = [i for i in ids if i not in libros]
    errores = [f'libros: faltan {len(faltan)} de la lista ({", ".join(faltan[:12])}); si no tienen lugar real, con "lugares": []'] if faltan else []
    return {'slug': p['slug'], 'identificado': True, 'libros': [{'id': i, 'lugares': libros[i]} for i in ids if i in libros]}, errores


# ---------------------------------------------------------------- lo que usa el carril de textos

libre, _tomar = st.libre, st.tomar_candidata


def tomar_candidata(p, out=OUT, momento=0.0):
    """Además de la reserva, que otra tanda no haya preguntado ya por la mitad de estos libros (listas de dos catálogos)."""
    if not _tomar(p, out, momento):
        return False
    vistos = hechos(out)
    if sum(b['id'] in vistos for b in p['libros']) * 2 >= len(p['libros']):
        au.liberar(p['slug'], out)
        return False
    return True


def candidatas(n, out=OUT, state_path=STATE, datos=None):
    if datos is None:
        datos = rt.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    state, elegidas = read_json(state_path, {}), []
    for p in tandas(libros_pendientes(datos['libros'], hechos(out), demanda_google.impresiones('libros'))):
        if len(elegidas) >= n:
            break
        if state.get(p['slug'], {}).get('intentos', 0) < MAX_ATTEMPTS and not au.reservada(p['slug'], out):
            elegidas.append(p)
    return elegidas


def una_ficha(send, port, wait_min, out=OUT, state_path=STATE, datos=None, solo_preparar=False, preparada=None):
    """Una tanda con el chat del carril: True/False según se guardó; None si no queda ninguna."""
    p = preparada or next((x for x in candidatas(5, out, state_path, datos) if tomar_candidata(x, out, datetime.now().timestamp())), None)
    if p is None or solo_preparar:
        return p
    try:
        origen = getattr(send, 'origen', None) or 'chatgpt-web'
        print(f'Lugares de {len(p["libros"])} libros con {origen}', flush=True)
        text, errors = au.converse_with(p, port, wait_min, send, validate, build_prompt(p), 'lugares-libros')
        # Una tanda casi entera vale: lo que falte vuelve a la lista solo.
        ok = text is not None and len(text['libros']) * 2 > len(p['libros'])
        if ok:
            write_json(out / (p['slug'] + '.json'), {**text, 'version': VERSION, 'origen': origen,
                                                     'fecha_revision': datetime.now(ZoneInfo('Europe/Madrid')).strftime('%Y-%m-%d')})
            print(f'  lugares guardados: {sum(bool(b["lugares"]) for b in text["libros"])} de {len(text["libros"])} libros tienen', flush=True)
        else:
            state = read_json(state_path, {})
            state[p['slug']] = {'intentos': state.get(p['slug'], {}).get('intentos', 0) + 1, 'errores': errors[:4]}
            write_json(state_path, state)
            print('  lugares rechazados: ' + '; '.join(errors)[:300], flush=True)
        return ok
    finally:
        au.liberar(p['slug'], out)


def copy_valid(tree, out=OUT):
    """Junta en data/atlas/libros-lugares.json lo comprobado de los libros publicados; lo que ya estaba se conserva."""
    destino, juntos = tree / PUBLISHED, {}
    if not Path(out).exists():
        return 0
    antes = (read_json(destino, {}) or {}).get('libros', {})
    for ruta in sorted(Path(out).glob('*.json')):
        t = read_json(ruta, {}) or {}
        for b in t.get('libros', []):
            # Se revalida: lo guardado con un control más permisivo no sale.
            lugares = [y for x in b.get('lugares', []) if (y := _lugar({**x, 'certeza': 'alta'}))]
            if lugares:
                juntos[b['id']] = {'lugares': lugares, 'visto': t.get('fecha_revision')}
    nuevos = {**antes, **juntos}
    if nuevos and nuevos != antes:
        destino.parent.mkdir(parents=True, exist_ok=True)
        write_json(destino, {'version': VERSION, 'libros': dict(sorted(nuevos.items()))})
    return len(juntos)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    datos = rt.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    filas = libros_pendientes(datos['libros'], hechos())
    print(f'{len(filas)} obras pendientes, {-(-len(filas) // TANDA)} tandas')
    for b in filas[:15]:
        print(b['id'], b['titulo'][:70])


if __name__ == '__main__':
    main()
