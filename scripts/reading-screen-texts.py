#!/usr/bin/env python3
"""Texto propio de las películas, series y bandas sonoras de los libros: qué cambia respecto al libro, qué leer antes…

Gemelo de scripts/reading-publisher-texts.py; comparte con él y con el de autores el control de estilo, las reservas y la
conversación con correcciones. Una ficha por obra adaptada de data/reading-pantalla.json (scripts/libros_en_pantalla.py).
Cada respuesta válida se guarda en `.local/reading-screen-texts/out/<slug>.json`, y `reading-texts.py publish` la revalida
con los datos de main y la copia a `data/reading-screen-texts/`. El slug es el identificador de Wikidata en minúsculas.

Uso:
  python scripts/reading-screen-texts.py pending
  python scripts/reading-screen-texts.py prompt --slug q102046706
"""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.local/reading-screen-texts'
OUT, STATE = BASE / 'out', BASE / 'state.json'
PROMPT = ROOT / 'scripts/templates/reading-screen-texts-prompt.md'
PUBLISHED = 'data/reading-screen-texts'
DATOS = 'data/reading-pantalla.json'
VERSION = 1
MAX_ATTEMPTS = 3
REFRESH_DAYS = 180  # temporadas nuevas y estrenos
MAX_PIEZAS = 8  # las que enseña la ficha del libro
MAX_LIBROS = 12
CAMPOS = ('id', 'tipo', 'titulo', 'original', 'anio', 'pais', 'direccion', 'creacion', 'reparto', 'musica')


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


au = load_module('reading_author_texts_for_screen', 'scripts/reading-author-texts.py')
rt, catalogue = au.rt, au.catalogue
read_json, write_json, fold, clean_text = au.read_json, au.write_json, au.fold, au.clean_text


def _corto(titulo):
    """El título sin edición ni subtítulo: «El principito: Incluye las acuarelas del autor» → «El principito»."""
    return re.split(r'\s*[(\[:]|\s+-\s+|\s+n[º.]', titulo)[0].strip(' .,') or titulo


def obras_adaptadas(books, root=ROOT):
    """Payload de cada obra con alguna adaptación y algún libro en la web, primero las que salen en más libros. Wikidata separa
    a veces la misma obra (el libro, la saga y «lo que adapta la película»): con el mismo nombre y autor es una sola ficha."""
    datos = read_json(root / DATOS, {}) or {}
    por_id, de_obra = {b['id']: b for b in books if b['estado'] == 'publicado'}, {}
    for libro_id, v in (datos.get('libros') or {}).items():
        for orden, clave in enumerate(('libro', 'saga')):  # delante, los libros que son la propia obra
            for obra in v.get(clave) or ():
                if libro_id in por_id and (datos['obras'].get(obra) or {}).get('piezas'):
                    de_obra.setdefault(obra, {}).setdefault(libro_id, orden)
    grupos = {}
    # La de más libros da nombre y slug al grupo; las «de-…» (sin obra propia en Wikidata) van detrás.
    for obra, suyos in sorted(de_obra.items(), key=lambda x: (x[0].startswith('de-'), -len(x[1]), x[0])):
        propios = sorted((por_id[i] for i, orden in suyos.items() if orden == min(suyos.values())), key=lambda b: (len(b['titulo']), b['id']))
        sagas = Counter(n for b in propios if (n := (b.get('saga_amazon') or {}).get('nombre'))) if min(suyos.values()) else None
        nombre = _corto(datos['obras'][obra].get('nombre') or (sagas and sagas.most_common(1)[0][0]) or propios[0]['titulo'])
        autores = {fold(a) for i in suyos for a in por_id[i]['autores']}
        grupo = next((g for g in grupos.get(fold(nombre), ()) if g['autores'] & autores), None)
        if grupo is None:
            grupo = {'nombre': nombre, 'autores': set(), 'obras': [], 'libros': {}}
            grupos.setdefault(fold(nombre), []).append(grupo)
        grupo['obras'].append(obra)
        grupo['autores'] |= autores
        for i, orden in suyos.items():
            grupo['libros'][i] = min(orden, grupo['libros'].get(i, orden))
    grupos = sorted((g for gs in grupos.values() for g in gs), key=lambda g: (-len(g['libros']), g['obras'][0]))
    return [_payload(g, por_id, datos['obras']) for g in grupos]


def _payload(grupo, por_id, fichas):
    libros, piezas, musica = {}, {}, {}
    for i, _ in sorted(grupo['libros'].items(), key=lambda x: (x[1], x[0])):
        libros.setdefault(catalogue.edition_key(por_id[i]['titulo']), {'titulo': por_id[i]['titulo'], 'autores': por_id[i]['autores'][:2]})
    for obra in grupo['obras']:
        for x in fichas[obra]['piezas']:
            piezas.setdefault(x['id'], {k: x[k] for k in CAMPOS if x.get(k)})
        for m in fichas[obra].get('musica') or ():
            musica.setdefault(m['titulo'])
    p = {'slug': grupo['obras'][0].lower(), 'nombre': grupo['nombre'], 'libros_en_la_web': list(libros.values())[:MAX_LIBROS],
         'adaptaciones': list(piezas.values())[:MAX_PIEZAS]}
    return {**p, **({'bandas_sonoras': list(musica)[:4]} if musica else {}), 'obras': grupo['obras']}


def _obras(datos):
    if datos is None:
        datos = rt.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    return obras_adaptadas(datos['libros'])


def source_hash(p):
    """La obra y sus adaptaciones: una película nueva obliga a reescribir; un libro más en la web, no."""
    estable = {'slug': p['slug'], 'piezas': sorted(x['id'] for x in p['adaptaciones']), 'version': VERSION}
    return hashlib.sha256(json.dumps(estable, sort_keys=True).encode()).hexdigest()[:16]


def pendientes(obras, state=None, out=OUT, today=None):
    state, filas = state or {}, []
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    for p in obras:
        h, saved = source_hash(p), read_json(out / (p['slug'] + '.json'))
        if saved and saved.get('fuente_hash') == h and (today - datetime.fromisoformat(saved['fecha_revision']).date()).days < REFRESH_DAYS:
            continue
        entry = state.get(p['slug'], {})
        if entry.get('hash') == h and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            continue
        filas.append(p)
    return filas


def build_prompt(p):
    return PROMPT.read_text(encoding='utf-8').replace('{{OBRA}}', json.dumps({k: v for k, v in p.items() if k != 'obras'}, ensure_ascii=False, indent=1))


def _limpio(valor, minimo):
    return au.sin_frases_prohibidas(au.texto_fuentes.sin_ausencias(clean_text(valor)), minimo)


def _faq(filas):
    faq = []
    for x in filas or []:
        if isinstance(x, dict):
            q, r = clean_text(x.get('pregunta')), clean_text(x.get('respuesta'))
            if q.endswith('?') and r and not au.SHOP_QUESTION.search(q) and not au._text_errors('', r, 4, 90):
                faq.append({'pregunta': q if q.startswith('¿') else '¿' + q, 'respuesta': r})
    return faq[:5]


def _fuentes(filas, nombres):
    fuentes = {}
    for x in filas or []:
        u = clean_text(x.get('url')) if isinstance(x, dict) else ''
        if re.fullmatch(r'https://[^\s<>"]+', u) and not au.BAD_SOURCE.search(u) and any(au.texto_fuentes.fuente_util(u, n) for n in nombres):
            fuentes.setdefault(u, clean_text(x.get('titulo')) or re.sub(r'^https://(www\.)?', '', u).split('/')[0])
    return [{'titulo': n, 'url': u} for u, n in list(fuentes.items())[:6]]


def validate(p, t):
    """(texto limpio, errores), con las mismas reglas de estilo que las fichas de autor y de sello."""
    if not isinstance(t, dict):
        return None, ['la respuesta no es un objeto JSON']
    if t.get('slug') != p['slug']:
        return None, [f'slug distinto: debe ser {p["slug"]}']
    if t.get('identificado') is False:
        return {'slug': p['slug'], 'identificado': False}, []
    errors, out = [], {'slug': p['slug'], 'identificado': True}
    for campo, lo, hi in (('intro', 30, 110), ('diferencias', 70, 300), ('leer_o_ver', 20, 110)):
        out[campo] = _limpio(t.get(campo), lo)
        errors += au._text_errors(campo, out[campo], lo, hi)
    nombres = [n for n in (p['nombre'], *(x['titulo'] for x in p['adaptaciones']), *(b['titulo'] for b in p['libros_en_la_web'])) if n]
    if not any(fold(n) in fold(out['intro']) for n in nombres):
        errors.append(f'intro: debe nombrar la obra («{p["nombre"]}»)')
    ids, piezas = {x['id'] for x in p['adaptaciones']}, {}
    for x in t.get('piezas') or []:
        if isinstance(x, dict) and x.get('id') in ids:
            texto = _limpio(x.get('texto'), 20)
            if not au._text_errors('', texto, 20, 110):
                piezas.setdefault(x['id'], texto)
    out['piezas'] = [{'id': x['id'], 'texto': piezas[x['id']]} for x in p['adaptaciones'] if x['id'] in piezas]
    if not out['piezas']:
        errors.append('piezas: al menos una adaptación de la lista, con su id exacto y un texto de 35 a 90 palabras')
    musica = _limpio(t.get('musica') or '', 15)
    if musica and not au._text_errors('', musica, 15, 120):
        out['musica'] = musica
    out['faq'] = _faq(t.get('faq'))
    if len(out['faq']) < 2:
        errors.append('faq: de 3 a 5 preguntas concretas sobre esta obra y sus adaptaciones, respuesta de 1 a 3 frases sin valoraciones')
    out['fuentes'] = _fuentes(t.get('fuentes'), nombres)
    if len(out['fuentes']) < 2:
        errors.append('fuentes: al menos dos páginas consultadas con URL https completa')
    return out, errors


def weak_parts(p, t):
    """Partes que pasan el control pero salieron flojas: se piden otra vez en la pasada de mejora."""
    if t is None:
        return []
    if t.get('identificado') is False:
        return [f'identificado: dices que no identificas las adaptaciones de {p["nombre"]}. Búscalas por su título, su año y quien las '
                'dirigió; usa identificado=false solo si ni así aparecen']
    weak = []
    if au.words(t['diferencias']) < 120:
        weak.append('diferencias: de 120 a 260 palabras con cambios concretos entre el libro y la adaptación, sin desvelar el final')
    if faltan := len(p['adaptaciones']) - len(t['piezas']):
        weak.append(f'piezas: faltan {faltan} adaptaciones de la lista')
    if len(t['faq']) < 3:
        weak.append('faq: de 3 a 5 preguntas concretas, cada respuesta de 15 a 50 palabras con datos')
    if not t.get('musica') and (p.get('bandas_sonoras') or any(x.get('musica') for x in p['adaptaciones'])):
        weak.append('musica: de 30 a 100 palabras sobre la banda sonora de la lista')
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
    """Reserva la obra si ninguna otra IA la ha guardado desde `momento`."""
    if not au.reservar(p['slug'], out):
        return False
    if _escrita(p, out, momento):
        au.liberar(p['slug'], out)
        return False
    return True


def candidatas(n, out=OUT, state_path=STATE, datos=None):
    return [p for p in pendientes(_obras(datos), read_json(state_path, {}), out) if not au.reservada(p['slug'], out)][:n]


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
    print(f'Pantalla {p["slug"]} «{p["nombre"]}» ({len(p["adaptaciones"])} adaptaciones) con {origen}', flush=True)
    text, errors = au.converse_with(p, port, wait_min, send, validate, build_prompt(p), 'fichas-pantalla', weak_parts)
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
    print('  pantalla guardada' if ok else '  pantalla rechazada: ' + '; '.join(errors), flush=True)
    return ok


def copy_valid(tree, out=OUT):
    """Copia a `tree/data/reading-screen-texts` los textos que pasan el control con los datos de `tree`."""
    if not out.exists() or not (tree / DATOS).exists():
        return 0
    obras = {p['slug']: p for p in obras_adaptadas(rt.catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'], tree)}
    copiados = 0
    for ruta in sorted(out.glob('*.json')):
        p, record = obras.get(ruta.stem), read_json(ruta)
        text = publishable(p, record) if p else None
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
    obras = _obras(None)
    if args.cmd == 'prompt':
        print(build_prompt(next(p for p in obras if p['slug'] == args.slug)))
        return 0
    filas = pendientes(obras, read_json(STATE, {}))
    print(f'{len(filas)} pendientes de {len(obras)}')
    for p in filas[:20]:
        print(p['slug'], p['nombre'], len(p['adaptaciones']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
