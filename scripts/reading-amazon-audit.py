#!/usr/bin/env python3
"""Auditoría continua de Amazon, libro a libro, desde este equipo.

  run       bucle: audita la ficha de Amazon de cada libro publicado (el más antiguo primero), guarda el registro
            en .local y publica a las horas de --publish-at en segundo plano
  publish   aplica el registro a un árbol limpio de origin/main: formatos que faltan, portadas reales y
            data/reading-amazon-audit.json; pruebas locales y PR con el flujo protegido del barrido

Sin cupo de libros: el ritmo lo marca la pausa entre fichas y, si Amazon pide captcha, una espera creciente.
"""
import argparse
import importlib.util
import json
import random
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import git_estado  # noqa: E402
import gh_listas  # noqa: E402
import push_rama  # noqa: E402
import amazon_listados_aplicar  # noqa: E402
from reading_amazon_market import PRECIOS_V, SINOPSIS_V, audit_book, apply_audit, cover_kind, fetch_amazon_image, fetch_amazon_page, replace_cover  # noqa: E402
from sinopsis_google_books import cercania, sinopsis_de  # noqa: E402
from reading_sinopsis_idioma import idioma_de  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

LOCAL = ROOT / '.local/reading-amazon-audit'
RECORD = LOCAL / 'audit.json'
PUBLISHED = 'data/reading-amazon-audit.json'
AUDIT_AFTER = timedelta(days=7)  # un libro auditado bien se repasa cada semana
RETRY_AFTER = timedelta(days=1)  # sin ASIN todavía (la API lo busca cada noche), sin ficha o error: al día siguiente
# Segundos entre páginas, además de la navegación humana del lector Edge (carga, mirar, ratón). Eran 15 fijos: con unas
# 800 páginas sin un solo captcha (21-22/12) la pausa era el 40 % del tiempo por ficha. Si Amazon pide captcha, la
# espera creciente del bucle sigue frenando.
PAUSE = (4, 9)


def pausa():
    return random.uniform(*PAUSE)
MADRID = ZoneInfo('Europe/Madrid')
# Portadas reales por publicación (~65 kB cada una con su miniatura): unas 50 MB por PR; el resto, en la siguiente.
COVERS_PER_PUBLISH = 800


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def git(*args, cwd=ROOT, capture=False):
    if capture:
        return subprocess.check_output(['git', *args], cwd=cwd, text=True, encoding='utf-8')
    subprocess.run(['git', *args], cwd=cwd, check=True)


def sin_sinopsis(book):
    return not book.get('sinopsis_breve') and not book.get('sinopsis_completa') and book.get('sinopsis_tipo') != 'resumen_propio'


def sin_precio(book):
    return not any(o.get('precio_centimos') for o in book.get('formatos_compra') or [])


def releer(book, record):
    """Ficha leída con un extractor viejo de algo que el libro sigue sin tener: sinopsis o precio."""
    if record.get('estado') != 'ok':
        return False
    return ((sin_sinopsis(book) and record.get('sinopsis_v') != SINOPSIS_V)
            or (sin_precio(book) and record.get('precios_v') != PRECIOS_V))


def due(data, records, now):
    """Libros publicados por auditar, los que llevan más tiempo sin mirar primero.
    Antes que nada, los que no tienen sinopsis o precio y cuya ficha aún no se leyó con el extractor que los saca (los
    más cercanos a hoy primero): la API de Amazon no da la descripción y a menudo tampoco el precio; la ficha sí."""
    def last(b):
        r = records.get(b['id'])
        if not r or releer(b, r):
            return ''
        wait = AUDIT_AFTER if r.get('estado') in ('ok', 'otra_obra') else RETRY_AFTER
        return None if r['fecha'] > (now - wait).date().isoformat() else r['fecha']  # auditado hace poco: aún no
    books = [(last(b), b) for b in data['libros'] if b.get('estado') == 'publicado']
    today = now.date()
    return [b for when, b in sorted(((w, b) for w, b in books if w is not None),
                                    key=lambda x: (x[0], (not sin_sinopsis(x[1]), cercania(x[1], today)) if x[0] == '' else (0, (0, 0))))]


def apply_synopsis(book, record):
    """Sinopsis de la ficha de Amazon para el libro que sigue sin ninguna; 1 si la pone."""
    if record.get('estado') != 'ok' or not sin_sinopsis(book) or not record.get('asin') or record.get('sinopsis_v') != SINOPSIS_V:
        return 0
    textos = sinopsis_de(record.get('sinopsis_amazon') or '')
    if not textos or any(idioma_de(t) for t in textos):
        return 0  # Ficha de Amazon con la sinopsis en otro idioma: el mismo detector que el contrato del catálogo.
    book['sinopsis_breve'], book['sinopsis_completa'] = textos
    book['sinopsis_tipo'] = 'extracto_editorial'
    book['sinopsis_fuente_url'] = f"https://www.amazon.es/dp/{record['asin']}"
    return 1


def listing_turn(barredor, today):
    """Un turno del barredor de listados (scripts/amazon_listados.py): 'captcha', None si no tocaba, u otro estado."""
    if barredor is None or not barredor.pendiente(today):
        return None
    try:
        result = barredor.turno(today)
    except OSError as exc:  # pestaña perdida o red: el siguiente turno abre otra
        print(f'Listado sin leer: {exc}', flush=True)
        return 'error'
    try:
        barredor.publicar(forzar=not barredor.pendiente(today))
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:  # la rama se reintenta en la próxima hora
        print(f'Listados sin publicar: {exc}', flush=True)
    return result


def author_turn(autores, today):
    """Un turno del lector de páginas de autor (scripts/amazon_autores.py): como `listing_turn`."""
    if autores is None or not autores.pendiente(today):
        return None
    try:
        result = autores.turno(today)
    except OSError as exc:
        print(f'Autor sin leer: {exc}', flush=True)
        return 'error'
    try:
        autores.publicar()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'Autores sin publicar: {exc}', flush=True)
    return result


def loop(args, fetch=fetch_amazon_page, barredor=None, autores=None):
    """Fichas por auditar, intercaladas con una página de listado y una página de autor mientras quede trabajo de
    cada uno: listado, ficha, autor, ficha, listado... Lo que no tiene trabajo cede su turno al otro (o a la ficha)."""
    records = read_json(RECORD, {})
    listing, author_first = False, False
    deadline = time.time() + args.hours * 3600
    backoff, publishing, last, data, loaded, vistos = 0, None, '', None, 0, {}
    while time.time() < deadline:
        now = datetime.now(MADRID)
        if publishing is not None and publishing.poll() is not None:
            print(f'Publicación terminada ({publishing.returncode})', flush=True)
            publishing = None
        if publishing is None and now.hour in args.publish_at and now.strftime('%Y-%m-%d %H') != last and records:
            publishing, last = start_publish(), now.strftime('%Y-%m-%d %H')
            print('Publicación lanzada en segundo plano', flush=True)
        if data is None or time.time() - loaded > 1800:  # libros nuevos de la ingesta
            try:
                git('fetch', '-q', 'origin', 'main')
                data, loaded = catalogue_store.from_git(ROOT, 'origin/main'), time.time()
                vistos = publicados_en_main()
                if barredor is not None:  # las filas del fondo de libros del catálogo se publican (precios, opiniones)
                    barredor.conocidos = {b.get('isbn13') for b in data.get('libros') or [] if b.get('isbn13')}
                if autores is not None:  # autores con página de Amazon conocida
                    import amazon_autores
                    autores.ids = amazon_autores.ids_de_autores(
                        git('show', f'origin/main:{amazon_autores.AUTORES}', capture=True))
            except (subprocess.CalledProcessError, ValueError) as exc:
                print(f'Catálogo sin refrescar: {exc}', flush=True)
                if data is None:
                    time.sleep(300)
                    continue
        # Lo publicado en main cuenta como ya mirado: sin el registro local (worktree rehecho, limpieza del 22/12) el
        # lector volvía a abrir desde cero miles de fichas leídas esa misma semana. El local, más reciente, manda.
        books = due(data, {**vistos, **records}, now) if getattr(args, 'fichas', True) else []  # --sin-fichas: las lee otro Edge
        listing = not listing or not books
        today = now.date().isoformat()
        result = None
        if listing:  # el hueco entre fichas se turna entre listado y autor; el que no tiene trabajo lo cede
            turnos = [(listing_turn, barredor), (author_turn, autores)]
            if author_first:
                turnos.reverse()
            author_first = not author_first
            for turno, lector in turnos:
                result = turno(lector, today)
                if result is not None:
                    break
        if result is not None and result != 'captcha':
            backoff = 0
            time.sleep(pausa())
            continue
        if not books and result is None:
            # Sin fichas en este proceso y sin listados ni autores por leer: todo barrido, se cierra (David, 22/12)
            # en vez de dormir hasta el plazo de 23,5 h. Con fichas sigue esperando a los libros nuevos de la ingesta.
            if not getattr(args, 'fichas', True) and not any(x is not None and x.pendiente(today) for x in (barredor, autores)):
                print('Barrido completo: listados y autores al día, el motor se cierra', flush=True)
                break
            time.sleep(600)
            continue
        book = books[0] if books else None
        record = None if result == 'captcha' or book is None else audit_book(book, fetch, now.date().isoformat())
        if record is None:
            backoff = min(max(backoff * 2, 300), 3600)
            print(f'Amazon pide captcha: espera {backoff // 60} min', flush=True)
            time.sleep(backoff)
            continue
        backoff = 0
        records[book['id']] = record
        write_json(RECORD, records)
        print(f"{book['id']}: {record['estado']} amazon={','.join(record['amazon']) or '-'} faltan={','.join(record['faltan']) or '-'}", flush=True)
        time.sleep(pausa())
    if barredor is not None:
        try:
            barredor.publicar(forzar=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f'Listados sin publicar: {exc}', flush=True)
    if autores is not None:
        try:
            autores.publicar(forzar=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f'Autores sin publicar: {exc}', flush=True)
    if publishing is not None:
        publishing.wait()


def publicados_en_main():
    """Registro publicado en origin/main ({id: registro}); vacío si aún no existe o no se lee."""
    try:
        return json.loads(git('show', f'origin/main:{PUBLISHED}', capture=True)).get('libros') or {}
    except (subprocess.CalledProcessError, ValueError, AttributeError):
        return {}


def start_publish():
    LOCAL.mkdir(parents=True, exist_ok=True)
    log = open(LOCAL / 'publish.log', 'a', encoding='utf-8')
    log.write(f'--- {datetime.now(MADRID):%Y-%m-%d %H:%M} publicación\n')
    log.flush()
    return subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()), 'publish'], cwd=ROOT, stdout=log, stderr=log,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def days_from(book, today):
    """Distancia en días entre la fecha de publicación (completa, solo mes o solo año) y hoy; sin fecha, al final."""
    value = str(book.get('fecha_publicacion') or '')[:10]
    if len(value) in (4, 7):
        value += '-01-01'[len(value) - 4:]
    try:
        return abs((date.fromisoformat(value) - today).days)
    except ValueError:
        return 10 ** 6


RATING_DAYS = 30  # como las de Goodreads: el bucle vuelve a auditar cada libro antes de que caduque


def stamp(moment):
    return moment.isoformat(timespec='seconds').replace('+00:00', 'Z')


def apply_ratings(tree, published, tag):
    """Estrellas de la ficha de Amazon que la auditoría ya descargó: una valoración «amazon» por libro, fechada el
    día de la auditoría. Las de otras fuentes no se tocan. Devuelve cuántos libros tienen nota de Amazon."""
    found = {}
    for book, record in published:
        rating, asin = record.get('valoracion'), record.get('asin')
        if record.get('estado') != 'ok' or not isinstance(rating, dict) or not asin:
            continue
        start = datetime.fromisoformat(record.get('valoracion_fecha') or record['fecha']).replace(tzinfo=timezone.utc)
        found[book['id']] = {'libro_id': book['id'], 'puntuacion': rating['puntuacion'],
                             'numero_valoraciones': rating['numero_valoraciones'], 'fuente': 'amazon',
                             'url': f'https://www.amazon.es/dp/{asin}?tag={tag}#customerReviews',
                             'actualizado_en': stamp(start), 'caduca_en': stamp(start + timedelta(days=RATING_DAYS))}
    if not found:
        return 0
    from reading_ratings_refresh import write_changed
    path = tree / 'assets/reading-market.json'
    market = read_json(path, {'schema_version': 1, 'offers': [], 'ratings': []})
    kept = [r for r in market.get('ratings', []) if not (r.get('fuente') == 'amazon' and r.get('libro_id') in found)]
    market['ratings'] = kept + [found[k] for k in sorted(found)]
    write_changed(path, market)
    return len(found)


def public_record(book, record):
    """Lo que se publica de la auditoría de un libro: la ficha de Amazon frente a lo que muestra la web (sin el
    texto de la sinopsis, que ya va en la ficha del libro)."""
    shown = [o['formato'] for o in book.get('formatos_compra', [])]
    return {**{k: v for k, v in record.items() if k not in ('sinopsis_amazon', 'sinopsis_v')}, 'mostrados': shown,
            'faltan': [f for f in record['amazon'] if f not in shown], 'portada': cover_kind(book)}


def age_text(age):
    """{'min': 16, 'max': None} -> 'A partir de 16 años'; {'min': 3, 'max': 5} -> 'De 3 a 5 años'; None si no hay edad."""
    low, high = (age or {}).get('min'), (age or {}).get('max')
    if not isinstance(low, int):
        return None
    if isinstance(high, int) and high > low:
        return f'De {low} a {high} años'
    return 'A partir de 1 año' if low == 1 else f'A partir de {low} años'


def apply_ficha(book, record):
    """Edad, PVP, páginas y saga que la ficha de Amazon del libro dice y el catálogo no tiene (ADR 0011). Nunca pisa un dato que ya
    está: la edad de la editorial o el PVP del barrido mandan. Devuelve los campos puestos."""
    if record.get('estado') != 'ok' or not record.get('asin'):
        return []
    ficha, puestos = record.get('ficha') or {}, []
    if not book.get('edad_recomendada') and (texto := age_text(ficha.get('edad'))):
        book['edad_recomendada'] = texto
        book['fuente_edad_url'] = f"https://www.amazon.es/dp/{record['asin']}"
        puestos.append('edad')
    pvp = ficha.get('pvp_centimos')
    if not book.get('pvp_centimos') and type(pvp) is int and 100 <= pvp <= 20000:
        book.update(pvp_centimos=pvp, pvp_fecha_verificacion=record['fecha'])
        puestos.append('pvp')
    paginas = ficha.get('paginas')
    if not book.get('numero_paginas') and type(paginas) is int and 8 <= paginas <= 5000:
        book['numero_paginas'] = paginas
        puestos.append('paginas')
    saga = saga_ficha(ficha.get('saga'))
    if saga and book.get('saga_amazon') != saga:
        book['saga_amazon'] = saga
        puestos.append('saga')
    if not book.get('categorias_amazon') and not record.get('categorias_amazon') and (ruta := ruta_migas(ficha.get('migas'))):
        record['categorias_amazon'] = [ruta]  # aplicar_categorias la lleva al libro (y al público infantil)
    return puestos


def saga_ficha(saga):
    '''Saga que la ficha de Amazon declara («Libro 1 de 7: Harry Potter»), limpia, o None.'''
    if not isinstance(saga, dict) or not isinstance(saga.get('nombre'), str) or not saga['nombre'].strip():
        return None
    numero, total = saga.get('numero'), saga.get('total')
    if type(numero) is not int or numero < 1 or (total is not None and (type(total) is not int or total < numero)):
        return None
    return {'nombre': saga['nombre'].strip(), 'numero': numero, **({'total': total} if total else {})}


def ruta_migas(migas):
    '''Las migas de la ficha («Libros > Infantil > Fantasía») como ruta de departamento, sin la raíz «Libros».'''
    if not isinstance(migas, list):
        return None
    partes = [m.strip() for m in migas if isinstance(m, str) and m.strip()]
    if partes and partes[0].casefold() == 'libros':
        partes = partes[1:]
    return ' > '.join(partes) or None


def apply_records(tree, records, tag, fetch_bytes=fetch_amazon_image, convert=None, today=None, covers=COVERS_PER_PUBLISH,
                  filas=None, arbol=None):
    """Lleva el registro al catálogo del árbol: formatos que faltan y portada real donde la nuestra es generada.
    La portada se decide por el libro tal como está en main, no por lo que decía el registro al auditarlo: antes
    de reconocer las tipográficas de la ingesta de Amazon, 1449 quedaron registradas como «editorial».
    Con más portadas que el tope, primero las de los libros que salen o salieron más cerca de hoy.
    `filas`: lo que los listados de Amazon vieron de cada ISBN (amazon_listados_aplicar); rellena lo que la ficha no
    trae y cubre los libros que el lector aún no abrió; con `arbol` (departamentos del barredor) también sus
    `categorias_amazon`."""
    if convert is None:
        from reading_intake_pipeline import amazon_cover_bytes as convert
    today = today or datetime.now(MADRID).date()
    data = catalogue_store.load(tree / 'data/reading-catalogue.json')
    if filas:
        records = amazon_listados_aplicar.combinar(records, filas, data['libros'], arbol)
    stats = {'formats_added': 0, 'covers_replaced': 0, 'synopses_added': 0, 'ages_added': 0, 'pvps_added': 0,
             'categories_added': 0, 'pages_added': 0, 'sagas_added': 0}
    # Las filas de los listados fechan con hora (para comparar valoraciones); los campos del libro solo guardan el
    # día (check-reading-data: «fecha ISO obligatoria»). Se normaliza aquí, en la única entrada al catálogo (#2651).
    published = [(book, {**records[book['id']], 'fecha': str(records[book['id']].get('fecha') or '')[:10] or today.isoformat()})
                 for book in data['libros'] if book.get('estado') == 'publicado' and records.get(book['id'])]
    for book, record in published:
        stats['formats_added'] += apply_audit(book, record, tag)
        stats['synopses_added'] += apply_synopsis(book, record)
        puestos = apply_ficha(book, record)
        stats['ages_added'] += 'edad' in puestos
        stats['pvps_added'] += 'pvp' in puestos
        stats['pages_added'] += 'paginas' in puestos
        stats['sagas_added'] += 'saga' in puestos
        stats['categories_added'] += 'categorias' in amazon_listados_aplicar.aplicar_categorias(book, record)
    pending = [(book, record) for book, record in published
               if cover_kind(book) == 'generada' and record.get('portada_amazon') and book.get('portada_local')]
    for book, record in sorted(pending, key=lambda pair: days_from(pair[0], today)):
        if stats['covers_replaced'] >= covers:
            break
        try:
            image, small, size = convert(fetch_bytes(record['portada_amazon']))
        except Exception:  # marcador, imagen pequeña o proporción rara: se queda la tipográfica
            continue
        if replace_cover(book, tree, image, small, size, record['portada_amazon'], record['fecha']):
            stats['covers_replaced'] += 1
    stats['ratings'] = apply_ratings(tree, published, tag)
    stats['author_ids_added'] = 0
    authors_path = tree / 'data/reading-authors.json'
    if filas and authors_path.exists():  # el /e/ID de cada autor en las tarjetas del listado
        authors = read_json(authors_path, {})
        lista = authors if isinstance(authors, list) else authors.get('autores') or []
        stats['author_ids_added'] = amazon_listados_aplicar.autores_amazon(filas, data['libros'], lista)
        if stats['author_ids_added']:  # mismo formato que enrich-amazon-author-ids.py
            authors_path.write_text(json.dumps(authors, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                                    encoding='utf-8', newline='\n')
    # Se suma a lo ya publicado: el registro local solo guarda lo leído desde que existe (se pierde al rehacer el
    # worktree) y reescribir con él borraba lo de días anteriores (#2689: 422 libros frente a 4.945 en main). Sale
    # solo lo de libros que ya no están publicados.
    vivos = {book['id'] for book in data['libros'] if book.get('estado') == 'publicado'}
    public = {k: v for k, v in (read_json(tree / PUBLISHED, {}) or {}).get('libros', {}).items() if k in vivos}
    for book, record in published:
        if record.get('fuente') != 'listado':  # el registro publicado es el de las fichas abiertas
            public[book['id']] = public_record(book, record)
    catalogue_store.save(tree / 'data/reading-catalogue.json', data)
    write_json(tree / PUBLISHED, {'nota': 'Registro por libro de la ficha de Amazon frente a lo que muestra la web; '
                                          'lo escribe scripts/reading-amazon-audit.py.',
                                  'libros': dict(sorted(public.items()))})
    return stats


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def publish():
    records, filas = read_json(RECORD, {}), amazon_listados_aplicar.filas_locales()
    if not records and not filas:
        print('Sin registro que publicar')
        return False
    publisher = load_module('publish_reading_refresh', 'scripts/publish-reading-refresh.py')
    tree = publisher.clean_main_tree(ROOT, LOCAL / 'main')
    config = read_json(tree / 'data/reading-intake-config.json')
    stats = apply_records(tree, records, config['amazon_partner_tag'], filas=filas,
                          arbol=amazon_listados_aplicar.arbol_local())
    print('Auditoría aplicada: ' + json.dumps(stats), flush=True)
    # Solo datos, como la publicación de textos: las páginas las regenera regenerar-pr.yml en Actions tras abrir la
    # PR. Aquí se construían y comprobaban las cuatro páginas en este PC: 21/12 la publicación de las 18:12 seguía
    # sin PR a las 00:30. Los contratos de datos corren en la CI de la PR, tras regenerar.
    paths = git_estado.rutas(tree)
    if not paths:
        print('La auditoría ya está en main')
        return False
    outside = [p for p in paths if not publisher.allowed_path(p)]
    if outside:
        raise ValueError('Cambios fuera de los artefactos permitidos: ' + str(outside))
    branch = 'automation/reading-catalogue-amazon-' + datetime.now(MADRID).strftime('%Y-%m-%d-%H%M%S')
    title = (f"Amazon: {stats['formats_added']} formatos, {stats['covers_replaced']} portadas y "
             f"{stats['synopses_added']} sinopsis, {stats['ages_added']} edades y {stats['pvps_added']} PVP; "
             f"registro de {len(records)} fichas y {len(filas)} libros de listados")
    git('switch', '-q', '-c', branch, cwd=tree)
    git_estado.preparar(tree, paths)  # sin fallar por un borrado ya en el índice (#1318)
    git('commit', '-q', '-m', title, cwd=tree)
    push_rama.empujar(branch, cwd=tree)  # aguanta que main cambie un workflow tras el checkout
    body = LOCAL / 'pr-body.md'
    body.write_text('Auditoría continua de la ficha de Amazon de cada libro publicado (scripts/reading-amazon-audit.py): '
                    'añade los formatos que Amazon vende y la web no mostraba, cambia las portadas generadas por la real '
                    f'y actualiza {PUBLISHED}. Los listados de Amazon (novedades y fondo, scripts/amazon_listados_aplicar.py) '
                    'rellenan formatos, precios que faltan, PVP, valoraciones y portadas de los libros del catálogo. '
                    'Los precios los pone el barrido nocturno de la API.\n', encoding='utf-8')
    for old in gh_listas.lista(publisher.publication.gh, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName'):
        if old['headRefName'].startswith('automation/reading-catalogue-amazon-'):
            publisher.publication.gh('pr', 'close', str(old['number']), '--comment', 'Sustituida por una auditoría más reciente.')
    url = publisher.publication.gh('pr', 'create', '--base', 'main', '--head', branch, '--title', title, '--body-file', str(body))
    git('switch', '-q', '--detach', cwd=tree)
    textos = load_module('reading_texts', 'scripts/reading-texts.py')
    textos.regenerar_en_actions(publisher.publication.gh, textos.numero_pr(url))
    publisher.run(branch)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    ru = sub.add_parser('run')
    ru.add_argument('--hours', type=float, default=23.5)
    ru.add_argument('--publish-at', type=int, nargs='*', default=[18], help='horas de Madrid a las que publicar')
    ru.add_argument('--sin-listados', dest='listados', action='store_false',
                    help='solo fichas, sin el barredor de listados (scripts/amazon_listados.py)')
    ru.add_argument('--sin-autores', dest='autores', action='store_false',
                    help='sin el lector de páginas de autor (scripts/amazon_autores.py)')
    ru.add_argument('--sin-fichas', dest='fichas', action='store_false',
                    help='sin auditar fichas: un segundo Edge (AMAZON_EDGE_PUERTO y AMAZON_EDGE_PERFIL propios, '
                         'worktree propio) barre listados mientras el primero lee fichas y autores')
    ru.add_argument('--sin-fondo', dest='fondo', action='store_false',
                    help='listados solo de novedades, sin seguir con el fondo de catálogo')
    sub.add_parser('publish')
    args = parser.parse_args(argv)
    if args.cmd == 'run':
        # Las fichas se leen con un Edge de verdad (scripts/amazon_edge.py): el selector de formatos, Audible y
        # los detalles ya no llegan en el HTML que devuelve urllib.
        import amazon_edge
        import amazon_autores
        import amazon_listados
        try:
            loop(args, amazon_edge.fetch, amazon_listados.Barredor(amazon_edge.lector(), fondo=args.fondo) if args.listados else None,
                 amazon_autores.Lector(amazon_edge.lector()) if args.autores else None)
        finally:
            amazon_edge.cerrar()
    else:
        # La autorreparación vigila esta publicación como un workflow más (scripts/estado_local.py).
        import estado_local
        with estado_local.vigilado('publicacion-amazon', LOCAL / 'publish.log',
                                   [sys.executable, '-u', str(Path(__file__).resolve()), 'publish'], ROOT):
            publish()


if __name__ == '__main__':
    main()
