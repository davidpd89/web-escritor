#!/usr/bin/env python3
"""Fichas de editorial (sello del catálogo) con texto propio para SEO: ChatGPT web en High y con búsqueda en internet.

Gemelo de scripts/reading-author-texts.py, del que reutiliza el validador de estilo, la extracción del JSON, el
selector High y la conversación con correcciones. Cada respuesta válida se guarda en
`.local/reading-publisher-texts/out/<slug>.json`; `scripts/reading-texts.py publish` la revalida con los datos de
main, la copia a `data/reading-publisher-texts/` y el constructor la pinta en /recomendaciones/editoriales/<slug>/:
quién es el sello, historia, colecciones, preguntas frecuentes y fuentes.

Uso:
  python scripts/reading-publisher-texts.py pending
  python scripts/reading-publisher-texts.py prompt --slug aguilar
  python scripts/reading-publisher-texts.py run --port 9261 [--max 20] [--hours 12] [--publish-every 0]
  python scripts/reading-publisher-texts.py validate .local/reading-publisher-texts/out/*.json
"""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.local/reading-publisher-texts/out'
STATE = ROOT / '.local/reading-publisher-texts/state.json'
PROMPT = ROOT / 'scripts/templates/reading-publisher-texts-prompt.md'
PUBLISHED = 'data/reading-publisher-texts'
VERSION = 1
MAX_ATTEMPTS = 3
REFRESH_DAYS = 365  # la historia de un sello cambia poco; los libros salen del catálogo
MAX_BOOKS_IN_PROMPT = 30
MAX_AMAZON_TITLES = 8  # libros del sello que Amazon da como más vendidos o mejor valorados
MIN_AMAZON_OPINIONS = 20  # una nota con menos opiniones no dice nada del sello


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


au = load_module('reading_author_texts_for_publishers', 'scripts/reading-author-texts.py')
import editoriales_web  # noqa: E402 - scripts/ entra en sys.path con el módulo de autores
import reading_autopublicado  # noqa: E402
rt, catalogue = au.rt, au.catalogue
read_json, write_json, fold, clean_text = au.read_json, au.write_json, au.fold, au.clean_text
textos_ya_publicados = au.textos_ya_publicados


# ---------------------------------------------------------------- qué sellos y con qué datos

def context(root=ROOT, data=None):
    if data is None:
        data = rt.catalogue_store.load(root / 'data/reading-catalogue.json')  # JSON único o troceado
    else:
        data = dict(data)  # el catálogo es del carril de libros: el mercado se añade a una copia superficial
    catalogue.con_indice(data)
    books = [b for b in data['libros'] if b['estado'] == 'publicado']
    publishers = read_json(root / 'data/reading-publishers.json')['editoriales']
    # Los sellos del directorio de manuscritos (Alfaguara, Planeta, Grijalbo…) tienen la misma ficha desde el 09/12 y se
    # quedaban sin texto porque aquí solo se leían los del catálogo (27/12: 128 sellos y 9.300 libros).
    taken = {p['slug'] for p in publishers}
    publishers = publishers + [p for p in catalogue.directory_publisher_records(root) if p['slug'] not in taken]
    data['mercado_amazon'] = amazon_market(root)
    return data, books, publishers


def amazon_market(root=ROOT):
    """Puesto en ventas y valoraciones de Amazon por libro_id (assets/reading-market.json), si existe."""
    path = root / 'assets/reading-market.json'
    if not path.exists():
        return {'ranks': {}, 'ratings': {}}
    market = read_json(path)
    ranks = {r['libro_id']: r['posicion'] for r in market.get('sales_ranks') or []
             if r.get('libro_id') and isinstance(r.get('posicion'), int)}
    ratings = {r['libro_id']: (r['puntuacion'], r['numero_valoraciones']) for r in market.get('ratings') or []
               if r.get('libro_id') and r.get('puntuacion') and r.get('numero_valoraciones')}
    return {'ranks': ranks, 'ratings': ratings}


def _bare_title(b):
    return re.sub(r'\s*\([^)]*\)', '', b['titulo']).strip() or b['titulo']


def amazon_evidence(mine, market):
    """Lo que dice Amazon del sello: sus libros más vendidos, los mejor valorados y sus categorías de tienda."""
    ranks, ratings = (market or {}).get('ranks') or {}, (market or {}).get('ratings') or {}

    def unique(pairs, limit):
        seen, out = set(), []
        for _, b in sorted(pairs, key=lambda x: x[0]):
            k = catalogue.edition_key(b['titulo'])
            if k not in seen:
                seen.add(k)
                out.append(_bare_title(b))
        return out[:limit]

    sold = unique([(ranks[b['id']], b) for b in mine if b.get('id') in ranks], MAX_AMAZON_TITLES)
    rated = unique([((-ratings[b['id']][0], -ratings[b['id']][1]), b) for b in mine
                    if b.get('id') in ratings and ratings[b['id']][1] >= MIN_AMAZON_OPINIONS], MAX_AMAZON_TITLES)
    shelves = Counter(c for b in mine for c in b.get('categorias_amazon') or [] if c)
    out = {}
    if sold:
        out['mas_vendidos_amazon'] = sold
    if rated:
        out['mejor_valorados_amazon'] = rated
    if shelves:
        out['categorias_amazon_frecuentes'] = [c for c, _ in shelves.most_common(8)]
    return out


def publisher_books(p, books):
    return catalogue.publisher_books(p, books)  # con su índice: mirar los 35.000 libros por cada sello eran minutos


def payload(p, data, books):
    """Lo que sabe la web del sello: grupo, sus libros en el catálogo, autores y géneros más frecuentes."""
    mine = publisher_books(p, books)
    seen, rows = set(), []
    for b in mine:
        k = catalogue.edition_key(b['titulo'])
        if k in seen:
            continue
        seen.add(k)
        rows.append({k2: v for k2, v in (('titulo', _bare_title(b)),
                                          ('autores', ', '.join(b['autores'][:2])),
                                          ('edicion', (b.get('fecha_publicacion') or '')[:4] or None)) if v})
    authors = Counter(a for b in mine for a in b['autores'] if a not in catalogue.COLLECTIVE_AUTHORS)
    genres = Counter(c['nombre'] for b in mine for c in catalogue.categories(data, b) if c['tipo'] == 'genero')
    return {'slug': p['slug'], 'nombre': p['nombre'], 'grupo': p['grupo'],
            'libros_en_la_web': rows[:MAX_BOOKS_IN_PROMPT],
            'autores_frecuentes': [a for a, _ in authors.most_common(12)],
            'generos_frecuentes': [g for g, _ in genres.most_common(6)],
            **amazon_evidence(mine, data.get('mercado_amazon'))}


def con_web(p, out=OUT, traer=None):
    """El encargo con lo que el sello cuenta en su propia web y, si ya tiene ficha, con ella: se completa, no se empieza de cero
    (01/01, David). Solo al escribir: `copy_valid` valida sin pedir nada a la red."""
    if not p.get('nombre'):
        return p
    web = editoriales_web.logos.web_de(p['slug'], p['nombre'], _webs())
    leido = editoriales_web.de(p['slug'], p['nombre'], web, out.parent / 'webs', **({'traer': traer} if traer else {})) if web else None
    if not leido or not leido['paginas']:
        return p
    saved = read_json(out / (p['slug'] + '.json'))
    actual = {k: saved[k] for k in ('intro', 'fundacion', 'historia', 'colecciones', 'faq', 'fuentes') if saved.get(k)} if saved and saved.get('identificado') else None
    return {**p, 'web_oficial': {k: leido[k] for k in ('url', 'fecha', 'paginas')}, **({'ficha_actual': actual} if actual else {})}


_WEBS = {}


def _webs():
    if not _WEBS:
        _WEBS.update(editoriales_web.directorio())
    return _WEBS


def por_completar(p, saved, out):
    """¿Tiene una ficha escrita sin haber leído su web, y web que leer? La que no dijo nada útil no gasta otra consulta."""
    if saved.get('web_leida') or not editoriales_web.logos.web_de(p['slug'], p['nombre'], _webs()):
        return False
    leido = editoriales_web.guardada(p['slug'], out.parent / 'webs')
    return leido is None or bool(leido['paginas'])


def source_hash(p):
    """Solo la identidad del sello: los libros nuevos no obligan a reescribir."""
    stable = {k: p.get(k) for k in ('slug', 'nombre', 'grupo')}
    stable['version'] = VERSION
    return hashlib.sha256(json.dumps(stable, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def vigente(p, saved, today=None):
    """¿Su ficha está escrita para este mismo sello, con sus tildes y hace menos de REFRESH_DAYS?"""
    if not saved or saved.get('fuente_hash') != source_hash(p) or au.rt.tildes.algun_campo_sin_tildes(saved.get('intro'), saved.get('historia')):
        return False
    revised = saved.get('fecha_revision', '')[:10]
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    return bool(revised) and today - datetime.fromisoformat(revised).date() < timedelta(days=REFRESH_DAYS)


def pending(data, books, publishers, state=None, out=OUT, today=None):
    """Sellos sin texto vigente, primero los que más libros tienen en la web; detrás, los que lo tienen escrito sin haber
    leído la web de la editorial."""
    state = state or {}
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    rows = []
    for p in publishers:
        n = sum(au.portada_provisional.en_la_web(b) and not reading_autopublicado.sin_sello(b)
                for b in publisher_books(p, books))  # solo libros con página que enlazan al sello
        if not n:
            continue
        repaso = False
        h = source_hash(p)  # solo mira la identidad: montar el payload de cada sello eran 36 minutos del relevo (27/12)
        saved = read_json(out / (p['slug'] + '.json'))
        if vigente(p, saved, today):
            if not por_completar(p, saved, out):
                continue
            repaso = True
        entry = state.get(p['slug'], {})
        if entry.get('hash') == h and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            continue
        rows.append((repaso, -n, p['slug'], p))
    return [r[-1] for r in sorted(rows, key=lambda r: r[:3])]


def build_prompt(p):
    return PROMPT.read_text(encoding='utf-8').replace('{{EDITORIAL}}', json.dumps(p, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- validación

def validate(p, t, year=None):
    """(texto limpio, errores), con las mismas reglas de estilo que las fichas de autor."""
    if not isinstance(t, dict):
        return None, ['la respuesta no es un objeto JSON']
    if t.get('slug') != p['slug']:
        return None, [f'slug distinto: debe ser {p["slug"]}']
    if t.get('identificado') is False:
        leida = p.get('web_oficial') or t.get('web_leida') or {}
        out = {'slug': p['slug'], 'identificado': False,
               **({'web_leida': {'url': leida['url'], 'fecha': leida['fecha']}} if leida.get('url') and leida.get('fecha') else {})}
        return out, ['la editorial ya estaba identificada: completa su ficha_actual'] if p.get('ficha_actual') else []
    year = year or datetime.now(ZoneInfo('Europe/Madrid')).year
    errors, out = [], {'slug': p['slug'], 'identificado': True}
    for field, lo, hi in (('intro', 40, 110), ('historia', 100, 320)):
        text = au.sin_frases_prohibidas(au.texto_fuentes.sin_ausencias(clean_text(t.get(field))), lo)
        errors += au._text_errors(field, text, lo, hi)
        out[field] = text
    name = fold(p['nombre'])
    if name and not any(w in fold(out['intro']).split() for w in name.split() if len(w) > 2) and name not in fold(out['intro']):
        errors.append('intro: debe nombrar el sello')
    try:
        founded = int(t.get('fundacion'))
    except (TypeError, ValueError):
        founded = None
    if founded and 1450 <= founded <= year:
        out['fundacion'] = founded
    out['colecciones'] = [{'nombre': clean_text(x['nombre']), 'descripcion': clean_text(x['descripcion'])}
                          for x in t.get('colecciones') or [] if isinstance(x, dict) and clean_text(x.get('nombre'))
                          and clean_text(x.get('descripcion')) and not au._text_errors('', clean_text(x['descripcion']), 4, 60)][:6]
    faq = []
    for x in t.get('faq') or []:
        if not isinstance(x, dict):
            continue
        q, r = clean_text(x.get('pregunta')), clean_text(x.get('respuesta'))
        if q.endswith('?') and r and not au.SHOP_QUESTION.search(q) and not au._text_errors('', r, 4, 90):
            faq.append({'pregunta': q if q.startswith('¿') else '¿' + q, 'respuesta': r})
    out['faq'] = faq[:5]
    if len(out['faq']) < 2:
        errors.append('faq: de 3 a 5 preguntas concretas sobre este sello, respuesta de 1 a 3 frases sin valoraciones')
    leida = p.get('web_oficial') or t.get('web_leida') or {}
    casa = editoriales_web.logos.editoriales_wikidata.host(leida.get('url') or '')
    envio = t.get('manuscritos') if isinstance(t.get('manuscritos'), dict) else {}
    texto = clean_text(envio.get('texto'))
    donde = re.sub('^http://', 'https://', clean_text(envio.get('url')))  # la web no publica enlaces sin cifrar
    if texto and casa and re.fullmatch(r'https://[^\s<>"]+', donde) and editoriales_web.logos.editoriales_wikidata.host(donde) == casa \
            and not au._text_errors('', texto, 8, 90):
        out['manuscritos'] = {'texto': texto, 'url': donde}
    sede = clean_text(t.get('sede'))
    if casa and 2 < len(sede) <= 60 and not re.search(r'[\d@:<>]', sede):
        out['sede'] = sede
    if p.get('web_oficial'):
        todo = [out['intro'], out['historia'], texto, *(x['descripcion'] for x in out['colecciones']), *(x['respuesta'] for x in out['faq'])]
        if calco := next(filter(None, (editoriales_web.copiado(x, p['web_oficial']['paginas']) for x in todo)), ''):
            errors.append(f'texto copiado de la web de la editorial («{calco}»): cuenta lo mismo con otras palabras')
    if leida.get('url') and leida.get('fecha'):
        out['web_leida'] = {'url': leida['url'], 'fecha': leida['fecha']}
    sources, urls = [], set()
    for x in t.get('fuentes') or []:
        u = clean_text(x.get('url')) if isinstance(x, dict) else ''
        if re.fullmatch(r'https://[^\s<>"]+', u) and not au.BAD_SOURCE.search(u) and u not in urls and au.texto_fuentes.fuente_util(u, p['nombre']):
            urls.add(u)
            sources.append({'titulo': clean_text(x.get('titulo')) or re.sub(r'^https://(www\.)?', '', u).split('/')[0], 'url': u})
    out['fuentes'] = sources[:6]
    if len(out['fuentes']) < 2:
        errors.append('fuentes: al menos dos páginas consultadas con URL https completa')
    return out, errors


def publishable(p, record):
    if not record or not record.get('identificado'):
        return None
    text, errors = validate(p, record)
    return None if errors else text


# ---------------------------------------------------------------- consulta

def weak_parts(p, text):
    """Partes de una ficha de sello que pasan el validador pero salieron flojas (11/12: pasada de mejora en instant)."""
    if text is None:
        return []
    if text.get('identificado') is False:
        return ['identificado: dices que no identificas el sello ' + p['nombre'] + '. Búscalo en internet con el nombre y con sus libros en '
                'España; usa identificado=false solo si ni así aparece']
    weak = []
    faq = text.get('faq', [])
    if len(faq) < 3 or min(au.words(x['respuesta']) for x in faq) < au.MIN_ANSWER:
        weak.append('faq: de 3 a 5 preguntas concretas sobre este sello, cada respuesta de 15 a 50 palabras con datos')
    if not text.get('colecciones'):
        weak.append('colecciones: las colecciones o líneas editoriales principales, cada una con una descripción de 10 a 40 palabras')
    if au.words(text.get('historia')) < au.MIN_BIO:
        weak.append(f'historia: de {au.MIN_BIO} a 300 palabras con fundación, evolución, grupo editorial y líneas principales')
    if au.words(text.get('intro')) < au.MIN_INTRO:
        weak.append(f'intro: de {au.MIN_INTRO} a 90 palabras')
    return weak


def converse(p, port, wait_min, send=None):
    return au.converse_with(p, port, wait_min, send, validate, build_prompt(p), 'fichas-editorial', weak_parts)


def save(p, text, errors, state, out=OUT, origen=None):
    entry = state.get(p['slug'], {})
    h = source_hash(p)
    base = entry if entry.get('hash') == h else {'hash': h, 'intentos': 0}
    if text is not None and not errors:
        write_json(out / (p['slug'] + '.json'), {**text, 'fuente_hash': h, 'version': VERSION, 'origen': origen or 'chatgpt-web-' + au.gpt_modo('fichas-editorial'),
                                                  'fecha_revision': datetime.now(ZoneInfo('Europe/Madrid')).strftime('%Y-%m-%d')})
        state[p['slug']] = {'hash': h, 'intentos': 0}
        return True
    state[p['slug']] = {**base, 'intentos': base.get('intentos', 0) + 1, 'errores': errors[:8]}
    return False


_PENDING = {'at': 0.0, 'rows': []}


def escrita_desde(path, momento):
    """¿Otra IA guardó esta ficha después de `momento`? 25/12: Copilot repitió la de Ático de los Libros, que Gemini
    había entregado minutos antes, porque cada proceso sigue su propia lista de pendientes durante PENDING_TTL_S."""
    try:
        return path.stat().st_mtime >= momento
    except FileNotFoundError:
        return False


def una_ficha(send, port, wait_min, out=OUT, state_path=STATE, now=time.time, datos=None, solo_preparar=False,
              preparada=None):
    """Una ficha de editorial con el chat del carril de libros (gemela de la de autores): True/False según se guardó,
    None si no queda ninguna. `solo_preparar` y `preparada`, como en la de autores."""
    if preparada:
        try:
            return escribir_ficha(preparada, send, port, wait_min, out, state_path)
        finally:
            au.liberar(preparada['slug'], out)
    data, books, publishers = context(data=datos) if datos is not None else context()
    if now() - _PENDING['at'] > au.PENDING_TTL_S or not _PENDING['rows']:
        _PENDING.update(at=now(), rows=[p['slug'] for p in pending(data, books, publishers, read_json(state_path, {}), out)])
    by_slug = {p['slug']: p for p in publishers}
    while _PENDING['rows']:
        slug = _PENDING['rows'].pop(0)
        if slug not in by_slug or not au.reservar(slug, out):
            continue
        entregada = False
        try:
            if escrita_desde(out / (slug + '.json'), _PENDING['at']):  # ya reservada: nadie más la escribe ahora
                continue
            p = con_web(payload(by_slug[slug], data, books), out)
            if not toca(p, out):
                continue
            if solo_preparar:
                entregada = True
                return p
            return escribir_ficha(p, send, port, wait_min, out, state_path)
        finally:
            if not entregada:
                au.liberar(slug, out)
    return None


def toca(p, out):
    """Falta su ficha, caducó, o hay web de la editorial con que completarla. Si solo estaba en la lista por su web y esta no
    cuenta nada, no gasta una consulta."""
    return bool(p.get('web_oficial')) or not vigente(p, read_json(out / (p['slug'] + '.json')))


def candidatas(n, out=OUT, state_path=STATE, datos=None):
    """Payloads de las n primeras editoriales pendientes sin reserva viva, sin reservarlas (gemela de la de autores)."""
    data, books, publishers = context(data=datos) if datos is not None else context()
    by_slug = {p['slug']: p for p in publishers}
    elegidas = []
    for p in pending(data, books, publishers, read_json(state_path, {}), out):
        if len(elegidas) >= n:
            break
        if p['slug'] in by_slug and not au.reservada(p['slug'], out):
            lista = con_web(payload(by_slug[p['slug']], data, books), out)
            if toca(lista, out):
                elegidas.append(lista)
    return elegidas


def libre(p, out=OUT, momento=0.0):
    """¿Sigue sin reserva y sin guardar desde `momento` una candidata de un relevo anterior? Mira sin reservar."""
    return not au.reservada(p['slug'], out) and not escrita_desde(out / (p['slug'] + '.json'), momento)


def tomar_candidata(p, out=OUT, momento=0.0):
    """Reserva una editorial de `candidatas` si ninguna otra IA la guardó desde que se preparó (`momento`), como una_ficha."""
    if not au.reservar(p['slug'], out):
        return False
    if escrita_desde(out / (p['slug'] + '.json'), momento):
        au.liberar(p['slug'], out)
        return False
    return True


def escribir_ficha(p, send, port, wait_min, out, state_path):
    origen = getattr(send, 'origen', None)
    print(f'Editorial {p["slug"]} ({len(p["libros_en_la_web"])} obras) con {origen or "chatgpt-web"}', flush=True)
    text, errors = converse(p, port, wait_min, send)
    state = read_json(state_path, {})
    ok = save(p, text, errors, state, out, origen)
    write_json(state_path, state)
    print('  editorial guardada' if ok else '  editorial rechazada: ' + '; '.join(errors), flush=True)
    return ok


def loop(args):
    state = read_json(STATE, {})
    deadline, done = time.time() + args.hours * 3600, 0
    while time.time() < deadline and done < args.max:
        data, books, publishers = context()
        todo = [p for p in pending(data, books, publishers, state) if not args.slug or p['slug'] in args.slug][:1]
        if not todo:
            print('Sin pendientes', flush=True)
            break
        p = con_web(payload(todo[0], data, books))
        if not toca(p, OUT):
            continue
        print(f'{p["slug"]} ({len(p["libros_en_la_web"])} obras en la web)', flush=True)
        try:
            text, errors = converse(p, args.port, args.wait_min)
        except Exception as exc:  # noqa: BLE001 - un fallo del navegador no gasta intentos del sello
            if type(exc).__name__ == 'ChatGPTLoginRequired':
                print(f'  {exc}', flush=True)
                return 2
            wait = rt.idle_seconds(exc)
            print(f'  {type(exc).__name__}: {exc}; espera {wait // 60:.0f} min', flush=True)
            time.sleep(wait)
            continue
        ok = save(p, text, errors, state)
        write_json(STATE, state)
        done += 1
        print('  guardado' + (' (no identificado: no se publica)' if ok and not text.get('identificado') else '') if ok else '  rechazado: ' + '; '.join(errors), flush=True)
    return 0


# ---------------------------------------------------------------- publicación (la llama reading-texts.py publish)

def copy_valid(tree, out=OUT):
    """Copia a `tree/data/reading-publisher-texts` los textos que pasan el validador con los datos de `tree`."""
    if not out.exists():
        return 0
    data, books, publishers = context(tree)
    by_slug = {p['slug']: p for p in publishers if publisher_books(p, books)}
    target = tree / PUBLISHED
    copied = 0
    for path in textos_ya_publicados.por_revisar(out, target, out.parent / 'ya-publicados.json'):
        p = by_slug.get(path.stem)
        record = read_json(path)
        text = publishable(payload(p, data, books), record) if p else None
        if text:
            target.mkdir(parents=True, exist_ok=True)
            write_json(target / path.name, {**text, 'fecha_revision': record['fecha_revision'], 'origen': record.get('origen')})
            copied += 1
    return copied


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('pending')
    pr = sub.add_parser('prompt')
    pr.add_argument('--slug', required=True)
    va = sub.add_parser('validate')
    va.add_argument('files', nargs='+', type=Path)
    ru = sub.add_parser('run')
    ru.add_argument('--port', type=int, default=9240)
    ru.add_argument('--max', type=int, default=10 ** 6)
    ru.add_argument('--hours', type=float, default=24)
    ru.add_argument('--wait-min', type=int, default=25)
    ru.add_argument('--slug', nargs='*', help='solo estos sellos')
    args = parser.parse_args(argv)
    if args.cmd == 'run':
        return loop(args)
    data, books, publishers = context()
    by_slug = {p['slug']: p for p in publishers}
    if args.cmd == 'pending':
        rows = pending(data, books, publishers, read_json(STATE, {}))
        print(f'{len(rows)} pendientes')
        for p in rows[:20]:
            print(p['slug'], len(publisher_books(p, books)))
    elif args.cmd == 'prompt':
        print(build_prompt(con_web(payload(by_slug[args.slug], data, books))))
    elif args.cmd == 'validate':
        bad = 0
        for path in args.files:
            record = read_json(path)
            p = by_slug.get(record.get('slug'))
            _, errors = validate(payload(p, data, books), record) if p else (None, ['sello desconocido'])
            bad += bool(errors)
            print(path.stem, 'OK' if not errors else '; '.join(errors))
        return 1 if bad else 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
