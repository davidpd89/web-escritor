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
from reading_catalogue_publishers import PublisherError, catalogue_publisher, clean_group, display_name  # noqa: E402
from reading_intake_core import normalize_text  # noqa: E402
from reading_ttl_source import ttl_canonical, ttl_publisher  # noqa: E402

SPANISH_ISBN = ('97884', '97913')  # todostuslibros solo recoge el registro español
TRIES_PER_PUBLISHER = 3
REINTENTO_DIAS = 30  # un sello que la fuente no confirmó no se vuelve a pedir antes (el ISBN o la fuente pueden cambiar)
INTENTOS = '.local/catalogo/intentos-sellos.json'


def linked(book) -> bool:
    return bool(book.get('editorial_catalogo_slug') or book.get('editorial_slug'))


def link(book, slug, name, catalogue: bool):
    book.pop('editorial_slug', None)
    book.pop('editorial_catalogo_slug', None)
    book['editorial_catalogo_slug' if catalogue else 'editorial_slug'] = slug
    book['editorial'] = name


def group_for(publisher, maker):
    """Grupo a guardar: la empresa de «Datos del fabricante» limpia; el propio sello si esa empresa es el sello con
    otra escritura («Editorial UNED» de «Uned», «ElSeptimoCielo», «CAPITÁN SWING LIBROS»), que la ficha muestra
    como independiente; el sello también si no hay empresa, como `ttl_edition`. Mayúsculas → «Grupo Anaya»."""
    group = clean_group(maker)
    own, theirs = publisher_key(publisher), publisher_key(group)
    compact = lambda text: text.replace(' ', '')  # noqa: E731
    if not group or compact(own) == compact(theirs) or compact(normalize_text(publisher)) == compact(
            normalize_text(group)) or (
            theirs.startswith(own + ' ') and not normalize_text(group).startswith('grupo')):
        return publisher
    return display_name(group) if group.isupper() else group


def reparar_grupos(store):
    """Aplica `group_for` a las fichas ya creadas («CAPITÁN SWING LIBROS» → el sello, «GRUPO ANAYA» → «Grupo Anaya»).
    Devuelve cuántas cambian; idempotente."""
    changed = 0
    for item in store['editoriales']:
        group = group_for(item['nombre'], item.get('grupo', ''))
        if group != item.get('grupo'):
            item['grupo'] = group
            changed += 1
    return changed


def confirm(key, books, consulta):
    """(sello, grupo, url) de la primera ficha de todostuslibros cuyo sello tiene la misma clave, o None."""
    isbns = [b['isbn13'] for b in books if str(b.get('isbn13', '')).startswith(SPANISH_ISBN)]
    for isbn in list(dict.fromkeys(isbns))[:TRIES_PER_PUBLISHER]:
        document = consulta(isbn)
        if not document:
            continue
        page = ttl_canonical(document)
        publisher, maker = ttl_publisher(document)
        if page and publisher and publisher_key(publisher) == key:
            return publisher, group_for(publisher, maker), page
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
        elif key:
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
    for key in candidates[:max_sellos]:
        if stop and stop():
            stats['cortado_por_plazo'] += 1
            break
        try:
            found = confirm(key, pending[key], consulta)
        except HTTPError as exc:  # 403/429: la cuota o el acceso son de la fuente entera; se guarda lo hecho
            stats[f'fuente_cortada_{exc.code}'] += 1
            break
        if not found:
            stats['sin_confirmar'] += 1
            if intentos is not None:
                intentos[key] = {'fecha': today, 'resultado': 'sin_confirmar', 'libros': len(pending[key])}
            continue
        publisher, group, page = found
        before = {p['slug'] for p in store['editoriales']}
        try:
            item = catalogue_publisher(publisher, store, page, today, directory_names=directory_names,
                                       directory_slugs=directory_slugs, group=group)
        except PublisherError as exc:
            stats['rechazado: ' + str(exc)] += 1
            if intentos is not None:
                intentos[key] = {'fecha': today, 'resultado': 'rechazado', 'libros': len(pending[key])}
            continue
        if item['slug'] not in before:
            created.append(item['slug'])
        for book in pending[key]:
            link(book, item['slug'], item['nombre'], catalogue=True)
        stats['enlazados_ficha_nueva'] += len(pending[key])
    stats['sellos_creados'] = len(created)
    return stats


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


def procesar(root, *, minimo=3, max_sellos=None, consulta=None, today=None, escribir=False, stop=None):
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
    stats['grupos_reparados'] = reparar_grupos(store)
    stats['libros_sin_enlace_despues'] = sum(1 for b in catalogue['libros'] if not linked(b))
    stats['intentos_anotados'] = len(attempts)
    changed = bool(stats['enlazados_ficha_existente'] or stats['enlazados_ficha_nueva'] or stats['grupos_reparados']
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
    parser.add_argument('--minimo', type=int, default=3, help='libros mínimos de un sello para crear su ficha')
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
