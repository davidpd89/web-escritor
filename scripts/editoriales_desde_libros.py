"""Fichas de sello para los libros publicados sin enlace a su editorial (alta por lotes, aparte de la carga).

La carga no crea fichas (decisión 06/11): un sello desconocido sale en texto y se anota como pendiente. Medido el
15/12: 13.882 de 26.213 libros (53 %) sin enlace a su sello, repartidos en 3.179 nombres de Amazon. Este proceso:

1. Enlaza los libros cuyo sello YA tiene ficha con otra escritura («Capitan Swing S.l», «Ediciones la Cúpula, S.l.»)
   con la misma clave que la carga (`catalogo_amazon.publisher_key`): sin red y sin crear nada.
2. Para cada clave con al menos `--minimo` libros, crea la ficha solo si todostuslibros (CEGAL) confirma el sello con
   el ISBN de uno de sus libros: el nombre y el grupo salen de esa ficha y su dirección queda como fuente. Esa única
   regla deja fuera, sin listas a mano, las plataformas de autoedición (Lulu, Independently Published), los nombres
   de grupo que Amazon pone en lugar del sello («Penguin Random House Grupo Editorial») y la basura del campo.
3. Enlaza todos los libros de esa clave. Una vez existe la ficha, la carga diaria enlaza sola los libros nuevos.

25/12 (David: ninguna editorial sin su página). Medido: 8.550 de 30.137 publicados sin enlace en 3.117 nombres; el
mínimo de 3 libros dejaba fuera 2.700 nombres para siempre. Ahora:
- Mínimo 1. Una ficha pequeña y sin texto ya sale noindex (builder.publisher_is_thin) y se indexa sola al crecer.
- Si todostuslibros da OTRO sello para el ISBN («Penguin Random House Grupo Editorial», «Editorial», «Narrativa», el
  nombre del autor), manda el registro del ISBN: cada libro va a su sello real, y los que constan como autoedición
  quedan como «Autoedición», que es lo que lee reading_autopublicado.
- Sin ISBN español no hay registro que pedir: el sello entra con la ficha de Amazon como fuente si ha publicado aquí a
  dos autores distintos y no es plataforma, reimpresor bajo demanda ni nombre de grupo (`sellos_extranjeros`).

Lo que no se confirma se queda en texto, como hoy; el lote nunca cae por un sello.

Cola automática (16/12): la cola de sellos por crear no la consumía nadie (este lote se lanzaba a mano) y 6.8 mil libros
seguían sin ficha de sello. Ahora la carga nocturna llama a `procesar` (refresh-reading-catalogue.sellos_refresh), que
recorre las claves por nº de libros, recuerda en `.local/catalogo/intentos-sellos.json` lo que ya probó (sin confirmar:
no se vuelve a pedir hasta pasados REINTENTO_DIAS) y así cada noche avanza por la cola en vez de repetir los mismos
nombres de arriba (Lulu, Legare Street…) que nunca se confirman.

Uso: python scripts/editoriales_desde_libros.py [--raiz .] [--minimo 3] [--max-sellos N] [--sin-red] [--escribir]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from catalogo_amazon import publisher_key, publisher_key_index  # noqa: E402
from reading_autopublicado import motivo as autopublicado  # noqa: E402
from reading_catalogue_publishers import (GROUPS, SIN_SELLO, PublisherError, bare_name, catalogue_publisher, clean_group,  # noqa: E402
                                          display_name, nombre_de_sello)
from reading_catalogue_publishers import _HAY_DOMINIO as HAY_DOMINIO  # noqa: E402
from reading_intake_core import normalize_text  # noqa: E402
from reading_ttl_source import ttl_canonical, ttl_publisher  # noqa: E402

SPANISH_ISBN = ('97884', '97913')  # todostuslibros solo recoge el registro español
TRIES_PER_PUBLISHER = 3
REINTENTO_DIAS = 30  # un sello que la fuente no confirmó no se vuelve a pedir antes (el ISBN o la fuente pueden cambiar)
INTENTOS = '.local/catalogo/intentos-sellos.json'
AUTOEDICION = 'Autoedición'
# Reimpresores bajo demanda y distribuidores: escanean o reparten libros ajenos, no tienen catálogo propio que contar.
REIMPRESORES = {publisher_key(n) for n in (
    'Legare Street Press', 'Forgotten Books', 'Library of Alexandria', 'Culturea', 'Bibliomanager', 'PublishDrive',
    'Ebookit.com', 'Wentworth Press', 'Kessinger Publishing', 'Nabu Press', 'Hansebooks', 'Outlook Verlag')}
# Nombres de grupo o de colección que Amazon pone en el campo de la editorial.
NO_SON_SELLO = {publisher_key(n) for n in (*GROUPS.values(), 'Penguin Random House', 'PRH Grupo Editorial', 'Narrativa',
                                           'Novela Gráfica', 'Fuera de Colección', 'Editorial Independiente',
                                           'Psicología', 'Cómic', 'Infantil', 'Juvenil', 'Poesía', 'Ensayo', 'Teatro',
                                           'Historia', 'Arte', 'Cocina', 'Música', 'Filosofía', 'Clásicos', 'Trayectos')}
TTL_CORTE = 39  # todostuslibros corta el nombre a 40 caracteres («Geoforenseek Editorial Cientifica y Acad»)


def linked(book) -> bool:
    return bool(book.get('editorial_catalogo_slug') or book.get('editorial_slug'))


def link(book, slug, name, catalogue: bool):
    book.pop('editorial_slug', None)
    book.pop('editorial_catalogo_slug', None)
    book['editorial_catalogo_slug' if catalogue else 'editorial_slug'] = slug
    book['editorial'] = name


def group_for(publisher, maker, sellos=None):
    """Grupo a guardar: la empresa de «Datos del fabricante» limpia; el propio sello si esa empresa es el sello con
    otra escritura («Editorial UNED» de «Uned», «ElSeptimoCielo», «CAPITÁN SWING LIBROS»), que la ficha muestra
    como independiente; el sello también si no hay empresa, como `ttl_edition`. Mayúsculas → «Grupo Anaya».
    Sin forma jurídica («Ediciones Akal S.A.»). Una dirección web («www.sandamaso.es», «Olelibros.com», 27/12) es el
    propio sello si su nombre la contiene, o el sello de `sellos` (nombre compacto → nombre) que se llama así."""
    group = clean_group(maker)
    web = bool(group) and bool(HAY_DOMINIO.search(group))
    group = bare_name(group, parentesis=False)
    own, theirs = publisher_key(publisher), publisher_key(group)
    compact = lambda text: text.replace(' ', '')  # noqa: E731
    if web:
        name = compact(normalize_text(group))
        if name in compact(normalize_text(publisher)):
            return publisher
        group = (sellos or {}).get(name) or group[:1].upper() + group[1:]
    if not group or compact(own) == compact(theirs) or compact(normalize_text(publisher)) == compact(
            normalize_text(group)) or (
            theirs.startswith(own + ' ') and not normalize_text(group).startswith('grupo')):
        return publisher
    return display_name(group) if group.isupper() else group


def reparar_grupos(store):
    """Aplica `group_for` a las fichas ya creadas («CAPITÁN SWING LIBROS» → el sello, «GRUPO ANAYA» → «Grupo Anaya»).
    Devuelve cuántas cambian; idempotente."""
    sellos = {normalize_text(item['nombre']).replace(' ', ''): item['nombre'] for item in store['editoriales']}
    changed = 0
    for item in store['editoriales']:
        group = group_for(item['nombre'], item.get('grupo', ''), sellos)
        if group != item.get('grupo'):
            item['grupo'] = group
            changed += 1
    return changed


def _empresa(item):
    """Clave de la empresa de una ficha; la del propio sello si es independiente."""
    return publisher_key(bare_name(clean_group(item.get('grupo', '')))) or publisher_key(item['nombre'])


def url_sello(slug):
    return f'/recomendaciones/editoriales/{slug}/'


def apuntar_retiradas(store, merged):
    """Apunta en `retiradas` las fichas unidas a otra: reparto_workers.reglas_sellos redirige su dirección a la
    heredera (sin esto, 404). Si la heredera de una retirada antigua se une ahora a otra, la sigue."""
    herederas = {url_sello(slug): url_sello(target['slug']) for slug, target in merged.items()}
    antiguas = {r['url']: [herederas.get(h, h) for h in r['sustituidaPor']] for r in store.get('retiradas', [])}
    todas = {**antiguas, **{url: [heredera] for url, heredera in herederas.items()}}
    store['retiradas'] = [{'url': url, 'sustituidaPor': todas[url]} for url in sorted(todas)]


def reparar_nombres(store, books, directory_names=frozenset()):
    """Aplica `nombre_de_sello` a las fichas ya creadas («Fandogamia Editorial, C.b.», «Docecalles.com», «Ediciones
    Camelot0», 27/12) y lleva el nombre nuevo a sus libros. El slug se conserva: las direcciones publicadas no cambian.

    Si el nombre limpio es el de otra ficha (por nombre o por clave) de la misma empresa, son el mismo sello dado de
    alta dos veces («Docecalles.com» y «Doce Calles»): sus libros y fuentes pasan a esa ficha y la sobrante se quita.
    Con otra empresa («Edita.es» de CEP i Nansa frente a «Editorial Edita») o un nombre del directorio, se deja como
    está. Devuelve cuántas fichas cambian (renombradas + fusionadas); idempotente."""
    items = store['editoriales']
    by_name = {normalize_text(item['nombre']): item for item in items}
    by_key = collections.defaultdict(list)
    for item in items:
        by_key[publisher_key(item['nombre'])].append(item)
    renamed, merged = {}, {}
    for item in items:
        new = nombre_de_sello(item['nombre'], item.get('grupo', ''), mayusculas=False)
        key = publisher_key(new)
        if new == item['nombre'] or not key or len(new) < 2 or normalize_text(new) in directory_names:
            continue
        others = [o for o in (by_name.get(normalize_text(new)), *by_key[key]) if o is not None and o is not item
                  and o['slug'] not in merged]
        if not others:
            item['nombre'] = new
            renamed[item['slug']] = item
            continue
        target = others[0]
        if any(o is not target for o in others) or _empresa(target) != _empresa(item):
            continue
        for source in item['fuentes']:
            if source['url'] not in {s['url'] for s in target['fuentes']} and len(target['fuentes']) < 5:
                target['fuentes'].append(source)
        merged[item['slug']] = target
    if merged:
        store['editoriales'] = [item for item in items if item['slug'] not in merged]
        apuntar_retiradas(store, merged)
    for book in books:
        slug = book.get('editorial_catalogo_slug')
        target = merged.get(slug) or renamed.get(slug)
        if target:
            book['editorial_catalogo_slug'] = target['slug']
            book['editorial'] = target['nombre']
    return len(renamed) + len(merged)


def lector(consulta):
    """isbn -> (sello, empresa, url) según todostuslibros, o None. Cada ISBN se pide una vez por pasada."""
    leidos = {}

    def leer(isbn):
        if isbn not in leidos:
            document = consulta(isbn)
            page = ttl_canonical(document) if document else ''
            publisher, maker = ttl_publisher(document) if document else ('', '')
            # Edición bilingüe del mismo sello: «Vegueta Ediciones S. L. / Vegueta Edicions».
            # Algunos traen un cero pegado al final («Salto al Vacío0», «Lefebvre-El Derecho, S.A.0»).
            name = re.sub(r'(?:(?<=[^\W\d_])|(?<=\.))0$', '', publisher.split(' / ')[0].strip())
            leidos[isbn] = (name, maker, page) if page and name else None
        return leidos[isbn]
    return leer


def mismo_sello(key, publisher):
    """¿El registro nombra al mismo sello, quizá con su razón social? «Edebé»/«Grupo EDEBÉ», «LID Editorial»/«LID
    Editorial Empresarial», «Editorial Sylone»/«Editorial Sylone 4 Iberia»."""
    other = publisher_key(publisher)
    other = other.removeprefix('grupo') or other
    cut = len(publisher) >= TTL_CORTE and key.startswith(other)
    return bool(key) and (other == key or len(key) >= 3 and other.startswith(key) or bool(other) and cut)


def primeros_autores(books):
    return {normalize_text(a) for b in books for a in b.get('autores', [])[:1]}


def marca_de(key, books, leer):
    """(sello, empresa, url) cuando el registro da la empresa titular de una marca que sí publica con su nombre: «Icaria»
    de «Ediciones de Intervención Cultural», «Mascarón de Proa» de «Almuzara». Lo es si firman aquí al menos dos autores y
    todos los ISBN probados coinciden en la misma empresa; si varían, el nombre es un grupo o un campo mal puesto."""
    isbns = isbns_registrados(books)[:TRIES_PER_PUBLISHER]
    if key in NO_SON_SELLO or len(isbns) < 2 or len(primeros_autores(books)) < 2:
        return None
    found = [leer(isbn) for isbn in isbns]
    if not all(found) or len({publisher_key(f[0]) for f in found}) != 1 or normalize_text(found[0][0]) in SIN_SELLO:
        return None
    owner = found[0][0]
    return books[0]['editorial'], display_name(owner) if owner.isupper() else owner, found[0][2]


def isbns_registrados(books):
    return list(dict.fromkeys(b['isbn13'] for b in books if str(b.get('isbn13', '')).startswith(SPANISH_ISBN)))


def confirm(key, books, leer):
    """(sello, grupo, url) de la primera ficha de todostuslibros cuyo sello tiene la misma clave, o None. Con la razón
    social en el registro, el nombre es el de los libros."""
    for isbn in isbns_registrados(books)[:TRIES_PER_PUBLISHER] if key not in NO_SON_SELLO else ():
        found = leer(isbn)
        if found and mismo_sello(key, found[0]):
            name = found[0] if publisher_key(found[0]) == key else books[0]['editorial']
            return name, group_for(name, found[1]), found[2]
    return None


def pendiente_de_probar(intentos, key, today):
    """False si la clave se probó hace menos de REINTENTO_DIAS sin confirmarse."""
    last = (intentos or {}).get(key, {}).get('fecha')
    return not last or (date.fromisoformat(today) - date.fromisoformat(last)).days >= REINTENTO_DIAS


def asignar(books, store, directory, directory_names, directory_slugs, consulta, minimo, today, max_sellos=None,
            intentos=None, stop=None):
    """Enlaza y crea sobre `books` y `store` en memoria. `directory`: sellos del directorio {nombre, slug, alias}.
    `consulta`: isbn -> HTML de todostuslibros ('' si no existe, None si falla), o None para no usar la red.
    `intentos` (dict clave -> {fecha, resultado}, se rellena aquí): salta las claves ya probadas sin éxito y anota las
    de esta pasada, de modo que `max_sellos` avanza por la cola. `stop()`: True para cortar (plazo del job)."""
    names = {p['slug']: p['nombre'] for p in directory}
    stats = collections.Counter()
    index = publisher_key_index(directory, store['editoriales'])
    catalogue_names = {p['slug']: p['nombre'] for p in store['editoriales']}
    pending = collections.defaultdict(list)
    for book in books:
        # Sello del catálogo creado antes de que el directorio tuviera el mismo sello («Maeva Ediciones» frente a
        # «Ediciones Maeva», 18/12): sus libros pasan al del directorio, que es el que gana en el índice.
        old_slug = book.get('editorial_catalogo_slug')
        if old_slug in catalogue_names:
            slug, kind = index.get(publisher_key(catalogue_names[old_slug]), (None, None))
            if kind == 'directorio':
                link(book, slug, names[slug], catalogue=False)
                stats['reenlazados_al_directorio'] += 1
            continue
        if linked(book) or not book.get('editorial'):
            continue
        key = publisher_key(book['editorial'])
        slug, kind = index.get(key, (None, None))
        if kind == 'directorio':
            link(book, slug, names[slug], catalogue=False)
            stats['enlazados_ficha_existente'] += 1
        elif kind == 'catalogo':
            link(book, slug, catalogue_names[slug], catalogue=True)
            stats['enlazados_ficha_existente'] += 1
        elif key or isbns_registrados([book]):
            # Sin clave el nombre es solo oficio («Editorial», «Ediciones»: 69 libros de Lefebvre-El Derecho el
            # 27/12): no hay sello que confirmar por nombre, pero el registro de su ISBN sí lo dice (`por_isbn`).
            pending[key].append(book)
    candidates = sorted((k for k, v in pending.items() if len(v) >= minimo), key=lambda k: (-len(pending[k]), k))
    stats['claves_candidatas'] = len(candidates)
    if consulta is None:
        return stats
    if intentos is not None:
        waiting = [k for k in candidates if pendiente_de_probar(intentos, k, today)]
        stats['claves_ya_probadas'] = len(candidates) - len(waiting)
        candidates = waiting
    created = []
    leer = lector(consulta)

    def ficha(publisher, group, page):
        """(slug, nombre, es del catálogo) del sello: el que ya existe con esa clave o uno nuevo."""
        slug, kind = index.get(publisher_key(publisher), (None, None))
        if kind == 'directorio':
            return slug, names[slug], False
        before = {p['slug'] for p in store['editoriales']}
        item = catalogue_publisher(publisher, store, page, today, directory_names=directory_names,
                                   directory_slugs=directory_slugs, group=group)
        if item['slug'] not in before:
            created.append(item['slug'])
        return item['slug'], item['nombre'], True

    def por_isbn(books):
        """El nombre de Amazon no es el sello: cada libro va al que consta en el registro de su ISBN."""
        done = 0
        by_isbn = collections.defaultdict(list)
        for book in books:
            by_isbn[book.get('isbn13')].append(book)
        for isbn in isbns_registrados(books):
            if intentos is not None and not pendiente_de_probar(intentos, 'isbn:' + isbn, today):
                continue
            if stop and stop():
                break
            found = leer(isbn)
            try:
                if found and normalize_text(found[0]) in SIN_SELLO:
                    for book in by_isbn[isbn]:
                        book['editorial'] = AUTOEDICION
                    stats['autoedicion'] += len(by_isbn[isbn])
                    done += 1
                    continue
                target = ficha(found[0], group_for(found[0], found[1]), found[2]) if found else None
            except PublisherError:
                target = None
            if target is None:
                if intentos is not None:
                    intentos['isbn:' + isbn] = {'fecha': today, 'resultado': 'sin_sello', 'libros': 1}
                continue
            for book in by_isbn[isbn]:
                link(book, target[0], target[1], catalogue=target[2])
            stats['enlazados_por_isbn'] += len(by_isbn[isbn])
            done += 1
        return done

    for key in candidates[:max_sellos]:
        if stop and stop():
            stats['cortado_por_plazo'] += 1
            break
        try:
            if not key:  # nombre solo de oficio: cada libro a su sello por el ISBN; la memoria va por ISBN
                por_isbn(pending[key])
                continue
            found = confirm(key, pending[key], leer) or marca_de(key, pending[key], leer)
            if not found and por_isbn(pending[key]):
                continue
        except HTTPError as exc:  # 403/429: la cuota o el acceso son de la fuente entera; se guarda lo hecho
            stats[f'fuente_cortada_{exc.code}'] += 1
            break
        if not found:
            stats['sin_confirmar'] += 1
            if intentos is not None:
                intentos[key] = {'fecha': today, 'resultado': 'sin_confirmar', 'libros': len(pending[key])}
            continue
        try:
            slug, name, catalogue = ficha(*found)
        except PublisherError as exc:
            stats['rechazado: ' + str(exc)] += 1
            if intentos is not None:
                intentos[key] = {'fecha': today, 'resultado': 'rechazado', 'libros': len(pending[key])}
            continue
        for book in pending[key]:
            link(book, slug, name, catalogue=catalogue)
        stats['enlazados_ficha_nueva'] += len(pending[key])
    stats['enlazados_extranjeros'] = sellos_extranjeros(pending, ficha)
    stats['sellos_creados'] = len(created)
    return stats


def sellos_extranjeros(pending, ficha):
    """Sellos sin ISBN español, con la ficha de Amazon de uno de sus libros como fuente. Dos autores distintos separan
    un sello de un autor que firma como editor («Cepeda Juárez, Fernando», «Rubin Editorial»). Devuelve los enlazados."""
    done = 0
    for key, books in pending.items():
        books = [b for b in books if not linked(b)]
        if key in REIMPRESORES or key in NO_SON_SELLO or not books or isbns_registrados(books) \
                or any(autopublicado(b) for b in books):
            continue
        source = next((u for b in books for u in (b.get('fuente_publicacion_url'), b.get('fuente_bibliografica_url'))
                       if str(u or '').startswith('https://www.amazon.es/')), None)
        # «Sánchez Molina, Yesmin Daniela»: apellidos y nombre, una persona que edita a otra.
        persona = re.fullmatch(r'[^\W\d_]+(?: [^\W\d_]+)?, [^\W\d_]+(?: [^\W\d_]+)?', bare_name(books[0]['editorial']))
        if not source or persona or len(primeros_autores(books)) < 2:
            continue
        try:
            slug, name, catalogue = ficha(books[0]['editorial'], display_name(books[0]['editorial']), source)
        except PublisherError:
            continue
        for book in books:
            link(book, slug, name, catalogue=catalogue)
        done += len(books)
    return done


def directory_entries(root):
    registry = json.loads((root / 'data/editoriales.json').read_text(encoding='utf-8'))
    config = root / 'data/reading-intake-config.json'
    aliases = json.loads(config.read_text(encoding='utf-8')).get('publisher_aliases', []) if config.exists() else []
    from reading_intake_publishers import resolve_publishers
    allowed = resolve_publishers(registry, aliases)
    entries = [{'nombre': p['name'], 'slug': p['slug'], 'alias': p.get('aliases', [])} for p in allowed]
    names = {normalize_text(n) for p in registry.get('publishers', []) for n in (
        p.get('name', ''), re.sub(r'^(?:Editorial|Ediciones)\s+', '', p.get('name', ''), flags=re.I))}
    names |= {normalize_text(a) for o in aliases for a in o.get('aliases', [])}
    slugs = {p.get('slug') for p in registry.get('publishers', [])}
    return entries, names, slugs


def procesar(root, *, minimo=1, max_sellos=None, consulta=None, today=None, escribir=False, stop=None):
    """Una pasada completa sobre los datos de `root`: enlaza, crea los sellos confirmados y, si `escribir`, guarda
    catálogo, fichas de sello y memoria de intentos (validando antes; si el catálogo no valida, deshace las fichas).
    `consulta=None` solo enlaza con fichas existentes. Devuelve (stats, cambió_algo)."""
    root = Path(root).resolve()
    import reading_catalogue_store as catalogue_store
    catalogue_path = root / 'data/reading-catalogue.json'
    publishers_path = root / 'data/reading-publishers.json'
    attempts_path = root / INTENTOS
    catalogue = catalogue_store.load(catalogue_path)
    original_store = publishers_path.read_text(encoding='utf-8')
    store = json.loads(original_store)
    directory, names, slugs = directory_entries(root)
    attempts = json.loads(attempts_path.read_text(encoding='utf-8')) if attempts_path.exists() else {}
    today = today or date.today().isoformat()
    stats = asignar(catalogue['libros'], store, directory, names, slugs, consulta, minimo, today, max_sellos,
                    intentos=attempts if consulta is not None else None, stop=stop)
    stats['nombres_reparados'] = reparar_nombres(store, catalogue['libros'], names)
    stats['grupos_reparados'] = reparar_grupos(store)
    stats['libros_sin_enlace_despues'] = sum(1 for b in catalogue['libros'] if not linked(b))
    stats['intentos_anotados'] = len(attempts)
    changed = bool(stats['enlazados_ficha_existente'] or stats['enlazados_ficha_nueva'] or stats['grupos_reparados']
                   or stats['nombres_reparados']
                   or stats['enlazados_por_isbn'] or stats['autoedicion'] or stats['enlazados_extranjeros']
                   or stats['reenlazados_al_directorio'])
    if escribir:
        new_store = json.dumps(store, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
        if changed:
            publishers_path.write_text(new_store, encoding='utf-8', newline='\n')
            from reading_intake_pipeline import builder
            try:
                builder.validate(catalogue, root)
            except Exception:
                publishers_path.write_text(original_store, encoding='utf-8', newline='\n')
                raise
            catalogue_store.save(catalogue_path, catalogue)
        attempts_path.parent.mkdir(parents=True, exist_ok=True)
        attempts_path.write_text(json.dumps(attempts, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                                 encoding='utf-8', newline='\n')
    return stats, changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--raiz', type=Path, default=ROOT)
    parser.add_argument('--minimo', type=int, default=1, help='libros mínimos de un sello para crear su ficha')
    parser.add_argument('--max-sellos', type=int, default=None)
    parser.add_argument('--sin-red', action='store_true', help='solo enlaza con fichas existentes')
    parser.add_argument('--escribir', action='store_true')
    args = parser.parse_args(argv)
    consulta = None
    if not args.sin_red:
        from reading_ttl_source import consulta_ttl
        consulta = consulta_ttl()
    stats, _ = procesar(args.raiz, minimo=args.minimo, max_sellos=args.max_sellos, consulta=consulta,
                        escribir=args.escribir)
    print(json.dumps(dict(stats), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
