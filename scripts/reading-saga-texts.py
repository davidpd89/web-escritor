#!/usr/bin/env python3
"""Texto propio de las páginas de saga: de qué trata, en qué orden leerla, qué aporta cada entrega…

Gemelo de scripts/reading-screen-texts.py; comparte con él, con el de sellos y con el de autores el control de estilo, las
reservas y la conversación con correcciones. Una ficha por página de /recomendaciones/sagas/, primero las más valoradas.
Cada respuesta válida se guarda en `.local/reading-saga-texts/out/<slug>.json`, y `reading-texts.py publish` la revalida
con los datos de main y la copia a `data/reading-saga-texts/`.

Uso:
  python scripts/reading-saga-texts.py pending
  python scripts/reading-saga-texts.py prompt --slug whiskey-creek
"""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.local/reading-saga-texts'
OUT, STATE = BASE / 'out', BASE / 'state.json'
PROMPT = ROOT / 'scripts/templates/reading-saga-texts-prompt.md'
PUBLISHED = 'data/reading-saga-texts'
VERSION = 1
MAX_ATTEMPTS = 3
REFRESH_DAYS = 180  # entregas nuevas
LISTA_HORAS = 24  # sacar las sagas recorre todos los libros (minutos): la lista se rehace una vez al día
MAX_ENTREGAS = 24  # en un manga de 100 tomos no hay nada que contar de cada uno
SINOPSIS = 45  # palabras de cada sinopsis: para identificar el libro, no para copiarla
# Lo contesta ya la página con sus datos: aquí sería la misma pregunta dos veces.
YA_RESPONDIDA = re.compile(r'por (?:qué|cuál) libro|cu[aá]ndo (?:sale|se publica)|kindle|audible|estuche|cu[aá]nto cuesta', re.I)


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


au = load_module('reading_author_texts_for_saga', 'scripts/reading-author-texts.py')
rt, catalogue = au.rt, au.catalogue
read_json, write_json, fold, clean_text = au.read_json, au.write_json, au.fold, au.clean_text


def _payload(saga):
    entregas = []
    for clave, x in list(zip(catalogue.saga_claves(saga), saga['entregas']))[:MAX_ENTREGAS]:
        b = x['libro']
        sinopsis = clean_text(b.get('sinopsis') or '').split()
        entregas.append({'id': clave, **({'numero': x['numero']} if x['numero'] else {}), 'titulo': b['titulo'],
                         **({'fecha': b['fecha_publicacion']} if b.get('fecha_publicacion') else {}),
                         **({'sinopsis': ' '.join(sinopsis[:SINOPSIS]) + ('…' if len(sinopsis) > SINOPSIS else '')} if sinopsis else {})})
    return {'slug': saga['slug'], 'nombre': saga['nombre'], 'autores': saga['autores'][:3], 'libros': entregas}


def _sagas_de_autor(root):
    """Las sagas que declara cada ficha de autor, sin repasar su prosa: `load_author_texts` corrige 16.000 textos (minutos)."""
    fichas = {}
    for ruta in sorted((root / catalogue.AUTHOR_TEXTS_DIR).glob('*.json')):
        t = read_json(ruta, {})
        if t.get('slug') == ruta.stem and t.get('identificado') is True and t.get('sagas'):
            fichas[t['slug']] = {'slug': t['slug'], 'sagas': t['sagas']}
    return fichas


def _sagas(datos, root=ROOT):
    """Payload de cada saga con página: primero las que Google ya enseña y, entre las demás, las que más opiniones suman."""
    datos = datos or rt.catalogue_store.load(root / 'data/reading-catalogue.json')
    catalogue.con_indice(datos)  # sin el índice nada se guarda en caché y cada autor vuelve a recorrer el catálogo
    catalogue.AUTHOR_TEXTS.clear()  # las sagas salen también de las fichas de autor
    catalogue.AUTHOR_TEXTS.update(_sagas_de_autor(root))
    notas = catalogue.audit_ratings(root)
    peso = lambda s: sum(max((notas.get(e['id']) or (0, 0))[1] for e in x['ediciones']) for x in s['entregas'])  # noqa: E731
    buscadas = au.demanda_google.impresiones('sagas')
    return [_payload(s) for s in sorted(catalogue.amazon_sagas(datos),
                                        key=lambda s: (-buscadas.get(s['slug'], 0), -peso(s), s['slug']))]


def sagas_guardadas(out=OUT, datos=None):
    """La lista de sagas del día, compartida por las cuatro IA y por la publicación."""
    ruta = out.parent / 'sagas.json'
    guardada = read_json(ruta, {})
    if guardada.get('version') == VERSION and datetime.now().timestamp() - guardada.get('momento', 0) < LISTA_HORAS * 3600:
        return guardada['sagas']
    sagas = _sagas(datos)
    write_json(ruta, {'version': VERSION, 'momento': datetime.now().timestamp(), 'sagas': sagas})
    return sagas


def source_hash(p):
    """La saga y su autor. Una entrega nueva no obliga a rehacer el texto: se revisa a los REFRESH_DAYS."""
    estable = {'slug': p['slug'], 'autores': sorted(p['autores']), 'version': VERSION}
    return hashlib.sha256(json.dumps(estable, sort_keys=True).encode()).hexdigest()[:16]


_CONTROLADAS = {}


def _pasa_el_control(p, saved, h):
    clave = p['slug'], h, json.dumps(saved, sort_keys=True, ensure_ascii=False)
    if clave not in _CONTROLADAS:
        _CONTROLADAS[clave] = not validate(p, saved)[1]
    return _CONTROLADAS[clave]


def pendientes(sagas, state=None, out=OUT, today=None):
    state, filas = state or {}, []
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    for p in sagas:
        h, saved = source_hash(p), read_json(out / (p['slug'] + '.json'))
        if saved and saved.get('fuente_hash') == h and (today - datetime.fromisoformat(saved['fecha_revision']).date()).days < REFRESH_DAYS \
                and _pasa_el_control(p, saved, h):
            continue
        entry = state.get(p['slug'], {})
        if entry.get('hash') == h and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            continue
        filas.append(p)
    return filas


def build_prompt(p):
    return PROMPT.read_text(encoding='utf-8').replace('{{SAGA}}', json.dumps(p, ensure_ascii=False, indent=1))


def _limpio(valor, minimo):
    return au.sin_frases_prohibidas(au.texto_fuentes.sin_ausencias(clean_text(valor)), minimo)


def _faq(filas):
    faq = []
    for x in filas or []:
        if len(faq) == 5:
            break
        if isinstance(x, dict):
            q, r = clean_text(x.get('pregunta')), clean_text(x.get('respuesta'))
            if q.endswith('?') and r and not au.SHOP_QUESTION.search(q) and not YA_RESPONDIDA.search(q) and not au._text_errors('', r, 4, 90):
                faq.append({'pregunta': q if q.startswith('¿') else '¿' + q, 'respuesta': r})
    return faq


def _fuentes(filas, nombres):
    fuentes = {}
    for x in filas or []:
        u = clean_text(x.get('url')) if isinstance(x, dict) else ''
        if re.fullmatch(r'https://[^\s<>"]+', u) and not au.BAD_SOURCE.search(u) and any(au.texto_fuentes.fuente_util(u, n) for n in nombres):
            fuentes.setdefault(u, clean_text(x.get('titulo')) or (urlsplit(u).hostname or u).removeprefix('www.'))
    return [{'titulo': n, 'url': u} for u, n in list(fuentes.items())[:6]]


def validate(p, t):
    """(texto limpio, errores), con las mismas reglas de estilo que las demás fichas."""
    if not isinstance(t, dict):
        return None, ['la respuesta no es un objeto JSON']
    if t.get('slug') != p['slug']:
        return None, [f'slug distinto: debe ser {p["slug"]}']
    if t.get('identificado') is False:
        return {'slug': p['slug'], 'identificado': False}, []
    errors, out = [], {'slug': p['slug'], 'identificado': True}
    for campo, lo, hi in (('intro', 30, 110), ('argumento', 70, 260), ('orden_lectura', 25, 130), ('para_quien', 20, 90)):
        out[campo] = _limpio(t.get(campo), lo)
        errors += au._text_errors(campo, out[campo], lo, hi)
    if fold(p['nombre']) not in fold(out['intro']):
        errors.append(f'intro: debe nombrar la saga («{p["nombre"]}»)')
    ids, textos = {x['id'] for x in p['libros']}, {}
    for x in t.get('entregas') or []:
        if isinstance(x, dict) and x.get('id') in ids:
            texto = _limpio(x.get('texto'), 12)
            if not au._text_errors('', texto, 12, 60) and texto not in textos.values():
                textos.setdefault(x['id'], texto)
    out['entregas'] = [{'id': x['id'], 'texto': textos[x['id']]} for x in p['libros'] if x['id'] in textos]
    out['faq'] = _faq(t.get('faq'))
    if len(out['faq']) < 2:
        errors.append('faq: de 3 a 5 preguntas concretas sobre esta saga, sin las que ya responde la página, respuesta de 1 a 3 frases sin valoraciones')
    out['fuentes'] = _fuentes(t.get('fuentes'), [p['nombre'], *p['autores'], *(x['titulo'] for x in p['libros'])])
    if len(out['fuentes']) < 2:
        errors.append('fuentes: al menos dos páginas consultadas con URL https completa')
    return out, errors


def weak_parts(p, t):
    """Partes que pasan el control pero salieron flojas: se piden otra vez en la pasada de mejora."""
    if t is None:
        return []
    if t.get('identificado') is False:
        return [f'identificado: dices que no identificas la saga {p["nombre"]}. Búscala por el título de sus libros y su autor; '
                'usa identificado=false solo si ni así aparece']
    weak = []
    if au.words(t['argumento']) < 100:
        weak.append('argumento: de 100 a 220 palabras con nombres y hechos concretos, sin destripar nada')
    if (faltan := len(p['libros']) - len(t['entregas'])) > len(p['libros']) // 4:
        weak.append(f'entregas: faltan {faltan} libros de la lista, cada uno con su id exacto y de 20 a 45 palabras')
    if len(t['faq']) < 3:
        weak.append('faq: de 3 a 5 preguntas concretas, cada respuesta de 15 a 50 palabras con datos')
    return weak


def publishable(p, record):
    if not record or not record.get('identificado'):
        return None
    text, errors = validate(p, record)
    return None if errors else text


# ---------------------------------------------------------------- lo que usa el carril de textos

def _escrita(p, out, momento):
    ruta = out / (p['slug'] + '.json')
    return ruta.exists() and ruta.stat().st_mtime >= momento


def libre(p, out=OUT, momento=0.0):
    return not au.reservada(p['slug'], out) and not _escrita(p, out, momento)


def tomar_candidata(p, out=OUT, momento=0.0):
    """Reserva la saga si ninguna otra IA la ha guardado desde `momento`."""
    if not au.reservar(p['slug'], out):
        return False
    if _escrita(p, out, momento):
        au.liberar(p['slug'], out)
        return False
    return True


def candidatas(n, out=OUT, state_path=STATE, datos=None):
    return [p for p in pendientes(sagas_guardadas(out, datos), read_json(state_path, {}), out) if not au.reservada(p['slug'], out)][:n]


def una_ficha(send, port, wait_min, out=OUT, state_path=STATE, datos=None, solo_preparar=False, preparada=None):
    """Una ficha con el chat del carril: True/False según se guardó; None si no queda ninguna."""
    momento = datetime.now().timestamp()
    p = preparada or next((x for x in candidatas(20, out, state_path, datos) if tomar_candidata(x, out, momento)), None)
    if p is None or solo_preparar:
        return p
    try:
        return escribir_ficha(p, send, port, wait_min, out, state_path)
    finally:
        au.liberar(p['slug'], out)


def escribir_ficha(p, send, port, wait_min, out, state_path):
    origen = getattr(send, 'origen', None) or 'chatgpt-web'
    print(f'Saga {p["slug"]} «{p["nombre"]}» ({len(p["libros"])} libros) con {origen}', flush=True)
    text, errors = au.converse_with(p, port, wait_min, send, validate, build_prompt(p), 'fichas-saga', weak_parts)
    h, state = source_hash(p), read_json(state_path, {})
    entry = state.get(p['slug'], {})
    ok = text is not None and not errors
    if ok:
        write_json(out / (p['slug'] + '.json'), {**text, 'fuente_hash': h, 'version': VERSION, 'origen': origen,
                                                 'fecha_revision': datetime.now(ZoneInfo('Europe/Madrid')).strftime('%Y-%m-%d')})
        state[p['slug']] = {'hash': h, 'intentos': 0}
    else:
        state[p['slug']] = {'hash': h, 'intentos': (entry.get('intentos', 0) if entry.get('hash') == h else 0) + 1, 'errores': errors[:8]}
    write_json(state_path, state)
    print('  saga guardada' if ok else '  saga rechazada: ' + '; '.join(errors), flush=True)
    return ok


def copy_valid(tree, out=OUT):
    """Copia a `tree/data/reading-saga-texts` los textos que pasan el control de hoy. Si una saga deja de tener página, su
    texto se queda sin usar: por eso basta la lista del día y no se rehace con los datos de `tree`."""
    if not any(out.glob('*.json')):
        return 0
    sagas = {p['slug']: p for p in sagas_guardadas(out)}
    copiados = 0
    for ruta in sorted(out.glob('*.json')):
        p, record = sagas.get(ruta.stem), read_json(ruta)
        text = publishable(p, record) if p and (record or {}).get('fuente_hash') == source_hash(p) else None
        if text:
            (tree / PUBLISHED).mkdir(parents=True, exist_ok=True)
            write_json(tree / PUBLISHED / ruta.name, {**text, 'fecha_revision': record['fecha_revision'], 'origen': record.get('origen')})
            copiados += 1
    return copiados


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('pending')
    sub.add_parser('prompt').add_argument('--slug', required=True)
    args = parser.parse_args(argv)
    sagas = sagas_guardadas()
    if args.cmd == 'prompt':
        print(build_prompt(next(p for p in sagas if p['slug'] == args.slug)))
        return
    filas = pendientes(sagas, read_json(STATE, {}))
    print(f'{len(filas)} pendientes de {len(sagas)}')
    for p in filas[:20]:
        print(p['slug'], p['nombre'], len(p['libros']))


if __name__ == '__main__':
    main()
