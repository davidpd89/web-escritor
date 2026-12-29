"""Recuperación semántica de altas conservadas cuando main avanzó en los mismos JSON.

Añade los libros nuevos respecto a la base común y traslada los cambios de libros existentes que main no
tocó (fusión a tres bandas por libro). Nunca rebobina libros, precios ni registros ya publicados en main:
si main también cambió un libro, gana main. Tampoco recupera libros retirados o ya en cuarentena.
"""
import io
import json
import subprocess
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci import proceso  # noqa: E402  (git de red con plazo y árbol entero)
import reading_catalogue_store as catalogue_store  # noqa: E402


def git(root, *args, data=None):
    return subprocess.check_output(['git', *args], cwd=root, input=data)


def document(root, ref, path, default):
    if path == catalogue_store.LEGACY:  # troceado o fichero único, según la revisión
        found = catalogue_store.from_git(root, ref)
        return default if found is None else found
    result = subprocess.run(['git', 'show', ref + ':' + path], cwd=root, capture_output=True)
    return json.loads(result.stdout) if result.returncode == 0 else default


def merge3(base, ours, theirs):
    """Fusión a tres bandas de un dict por claves: lo que el origen (`ours`) cambió respecto a la base y main
    (`theirs`) no tocó pasa a main; si ambos lo cambiaron, gana main. Devuelve el dict fusionado o None si no cambia."""
    if not isinstance(ours, dict) or not isinstance(theirs, dict):
        return None
    base = base if isinstance(base, dict) else {}
    merged, missing = dict(theirs), object()
    for key in set(ours) | set(base):
        mine, was = ours.get(key, missing), base.get(key, missing)
        if mine == was or theirs.get(key, missing) != was:
            continue
        if mine is missing:
            merged.pop(key, None)
        else:
            merged[key] = mine
    return merged if merged != theirs else None



# Campos que solo tienen sentido juntos: la sinopsis con su fuente, la portada con sus medidas, el precio con su revisión.
JUNTOS = (('sinopsis_', 'descripcion_breve'), ('portada_', 'portadas_', 'autorizacion_'), ('formatos_', 'precios_', 'edicion'), ('editorial',),
          ('traductores',), ('ilustradores',), ('autores', 'isbn', 'id', 'slug', 'titulo'))
DE_MAIN = ('categorias_amazon', 'estado')  # van con las relaciones del libro o las decide main


def merge_book(base, ours, theirs):
    """Un libro que cambiaron el origen y main: cada grupo de campos que main dejó como en la base se toma del origen; si
    los dos lo tocaron, gana main. Devuelve (libro, grupos tomados) o (None, []) si no aporta nada.

    25/12, carga 51810439755: #3114 entró en main mientras la carga comprobaba; al chocar, de los 1.459 libros que tocaban
    las dos se quedaba entero el de main y la carga perdía en silencio unas 760 sinopsis y 484 precios."""
    def grupo(campo):
        return next((i for i, prefijos in enumerate(JUNTOS) if campo.startswith(prefijos)), campo)
    campos = {}
    for campo in {*base, *ours, *theirs}:
        if campo not in DE_MAIN:
            campos.setdefault(grupo(campo), []).append(campo)
    merged, tomados, nada = dict(theirs), [], object()
    for g, nombres in campos.items():
        def foto(libro, nombres=nombres):
            return [libro.get(c, nada) for c in nombres]
        if foto(ours) == foto(base) or foto(theirs) != foto(base):
            continue
        for c in nombres:
            if c in ours:
                merged[c] = ours[c]
            else:
                merged.pop(c, None)
        tomados.append(JUNTOS[g][0] if isinstance(g, int) else g)
    return (merged, tomados) if tomados else (None, [])


def _texts(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def book_is_sound(book):
    """Forma mínima de un libro que la recuperación lee (id, ISBN, autores, editorial). Un libro del origen sin ella
    se aparta y no tumba el resto del lote (Codex #1969: `autores: null` rompía el cálculo de dependencias)."""
    return (isinstance(book, dict) and isinstance(book.get('id'), str) and bool(book['id'])
            and isinstance(book.get('isbn13', ''), str) and _texts(book.get('autores', []))
            and isinstance(book.get('editorial_catalogo_slug'), (str, type(None))))


def held_is_sound(entry):
    """La cuarentena guarda el libro tal cual llegó: un apartado sin la forma que usan la recuperación y la
    reincorporación no viaja, y no tumba el resto del lote (CodeRabbit #1663)."""
    book = entry.get('libro') if isinstance(entry, dict) else None
    return (book_is_sound(book) and _texts(entry.get('categorias'))
            and isinstance(entry.get('motivo'), str) and isinstance(entry.get('desde'), str))


def recover(root, source, base, latest, skipped=None):
    """`skipped` recoge los ids de altas sin procedencia publicada o defectuosas: se apartan y el resto se recupera."""
    root = Path(root)
    path = 'data/reading-catalogue.json'
    current = document(root, latest, path, None)
    previous = document(root, source, path, None)
    original = document(root, base, path, None)
    if not all(isinstance(d, dict) and isinstance(d.get('libros'), list) for d in (current, previous, original)):
        raise ValueError('No se puede recuperar un catálogo sin sus tres versiones fuente')
    # Libros del origen sin la forma mínima: se apartan (su alta no viaja y su versión no sustituye a la de main).
    unsound = [b['id'] if isinstance(b, dict) and isinstance(b.get('id'), str) and b['id'] else 'libro-sin-id'
               for b in previous['libros'] if not book_is_sound(b)]
    previous['libros'] = [b for b in previous['libros'] if book_is_sound(b)]
    held = document(root, latest, 'data/reading-quarantine.json', {'libros': []})
    known = {b['id'] for b in current['libros']} | {b['id'] for b in original['libros']}
    known |= {h['libro']['id'] for h in held.get('libros', [])}
    additions = [b for b in previous['libros'] if b['id'] not in known]
    # Altas que el origen apartó y que no existen en ninguna otra parte (el punto de guardado se reescribe con ellas
    # ya en cuarentena): viajan apartadas, con todo lo que necesitan para volver. Lo que main decidió no se toca: un
    # libro publicado, apartado o retirado allí, o un apartado de la base que ya no está, no vuelve (CodeRabbit #1663).
    held_file = 'data/reading-quarantine.json'
    settled = known | {b['id'] for b in previous['libros']}
    settled |= {h['libro']['id'] for h in document(root, base, held_file, {'libros': []}).get('libros', [])}
    moved_held = []
    for entry in document(root, source, held_file, {'libros': []}).get('libros', []):
        book = entry.get('libro') if isinstance(entry, dict) else None
        book_id = book.get('id') if isinstance(book, dict) else None
        if not isinstance(book_id, str) or not book_id:
            unsound.append('apartado-sin-id')
        elif book_id not in settled:
            if held_is_sound(entry):
                moved_held.append(entry)
            else:
                unsound.append(book_id)
    # El importador exige procedencia publicada para cada alta ISBN. Un libro sin ella se aparta (y lo conserva
    # quien llama, en `reading-atascado-*`); nunca tumba el resto del lote (CodeRabbit #1397).
    state_path = 'data/reading-intake-state.json'
    old_state = document(root, source, state_path, {'items': {}})

    def provenance(book):
        evidence = old_state.get('items', {}).get('isbn13:' + book.get('isbn13', ''), {})
        return evidence.get('estado_ingesta') == 'publicado' and evidence.get('libro_id') == book['id']
    # Un nombre del almacén sin huella en el manifiesto de origen no prueba que sus bytes llegaran al almacén
    # (20/11, #1500: la carga 44767256039 dio de alta 500 nombres y su runner murió antes de subirlos). Esos
    # nombres no viajan y sus libros se apartan como los que no tienen procedencia: la consulta siguiente los rehace.
    store_file = 'data/reading-covers-store.json'
    store_old = document(root, source, store_file, {'archivos': [], 'sha256': {}})
    store_now = document(root, latest, store_file, {'base_url': '', 'archivos': [], 'sha256': {}})
    old_digests = store_old.get('sha256') or {}
    # Un nombre que main ya registró con su huella sí está probado (el almacén es de solo añadir; Codex #1501).
    proven_in_main = store_now.get('sha256') or {}
    unproven = {n for n in store_old.get('archivos', []) if n not in old_digests and n not in proven_in_main}

    def cover_unproven(book):
        cover = book.get('portada_local')
        if not unproven or not isinstance(cover, str) or not cover:
            return False
        name = cover.rsplit('/', 1)[-1]
        return name in unproven or name.replace('.webp', '-320.webp') in unproven
    orphans = [b['id'] for b in additions + [h['libro'] for h in moved_held]
               if b['id'].startswith('isbn-') and not provenance(b)]
    stranded = [b['id'] for b in previous['libros'] + [h['libro'] for h in moved_held]
                if b['id'] not in orphans and cover_unproven(b)]
    if orphans or stranded or unsound:
        if skipped is None:
            raise ValueError('La recuperación no tiene procedencia publicada: ' + ', '.join(orphans + stranded + unsound))
        skipped.extend(orphans + stranded + unsound)
        known |= set(orphans) | set(stranded)
        additions = [b for b in additions if b['id'] not in known]
        moved_held = [h for h in moved_held if h['libro']['id'] not in known]
    held_books = [h['libro'] for h in moved_held]
    ids = {b['id'] for b in additions + held_books}
    changed = {}
    # Libros que ya existían: antes solo se trasladaban altas, y un punto de guardado con solo cambios de
    # libros existentes devolvía None y se borraba sin publicarlos (#1312, CodeRabbit).
    base_books = {b['id']: b for b in original['libros']}
    position = {b['id']: i for i, b in enumerate(current['libros'])}
    updated, con_portada = [], set()
    # Libros que main no tocó (ni su ficha cambió desde la base): de ellos el origen manda en ficha, relaciones,
    # autores, editorial y recursos (CodeRabbit #1320: una portada nueva sin cambio de ficha se perdía).
    untouched = set(ids)
    for book in previous['libros']:
        old, i = base_books.get(book['id']), position.get(book['id'])
        if book['id'] in stranded:
            continue
        if old is not None and i is not None and current['libros'][i] == old:
            untouched.add(book['id'])
            if book != old:
                current['libros'][i] = book
                updated.append(book['id'])
        elif old is not None and i is not None and book != old:
            merged, tomados = merge_book(old, book, current['libros'][i])
            if merged is not None:
                current['libros'][i] = merged
                updated.append(book['id'])
                if 'portada_' in tomados:
                    con_portada.add(book['id'])
    current['libros'].extend(additions)
    carried = additions + held_books + [b for b in previous['libros'] if b['id'] in set(updated)]

    def row(r):
        return json.dumps(r, sort_keys=True)
    seen = {row(r) for r in original.get('libro_categorias', []) + current.get('libro_categorias', [])}

    def by_book(doc):
        out = {}
        for r in doc.get('libro_categorias', []):
            out.setdefault(r.get('libro_id'), {})[row(r)] = r
        return out
    # Relaciones de un libro existente que main no tocó: fusión a tres bandas. Si main las dejó como en la base, las
    # del origen sustituyen a las suyas, también las bajas (Codex #1969: una baja de categoría se perdía y un punto
    # de guardado con solo esa baja devolvía None). Si main también las cambió, solo se añaden las altas del origen.
    base_rel, source_rel, main_rel = by_book(original), by_book(previous), by_book(current)
    replaced = {}
    for book_id in untouched & set(base_books):
        was, mine = base_rel.get(book_id, {}), source_rel.get(book_id, {})
        if mine.keys() != was.keys() and main_rel.get(book_id, {}).keys() == was.keys():
            replaced[book_id] = mine
    if replaced:
        current['libro_categorias'] = [r for r in current.get('libro_categorias', []) if r.get('libro_id') not in replaced]
        current['libro_categorias'] += [r for rows in replaced.values() for r in rows.values()]
        seen = {row(r) for r in original.get('libro_categorias', []) + current['libro_categorias']}
    relations = [r for r in previous.get('libro_categorias', []) if r.get('libro_id') in untouched
                 and r.get('libro_id') not in replaced and row(r) not in seen]
    required_rows = relations + [r for b, rows in replaced.items() for k, r in rows.items() if k not in base_rel.get(b, {})]
    required = {r['categoria_id'] for r in required_rows} | {c for h in moved_held for c in h.get('categorias', [])}
    new_categories = False
    if required:
        existing = {c['id'] for c in current.get('categorias', [])}
        new_categories = not required <= existing
        current.setdefault('categorias', []).extend(c for c in previous.get('categorias', []) if c['id'] in required and c['id'] not in existing)
        if not {r['categoria_id'] for r in required_rows} <= {c['id'] for c in current['categorias']}:
            raise ValueError('La recuperación carece de categorías fuente')
    if relations:
        current.setdefault('libro_categorias', []).extend(relations)
    if additions or updated or relations or replaced or new_categories:
        changed[path] = current
    if moved_held:
        held['libros'] = held.get('libros', []) + moved_held
        changed[held_file] = held
    # Se traslada el registro de procedencia original de cada alta ISBN (ya comprobado arriba).
    state = document(root, latest, state_path, {'schema_version': 1, 'items': {}})
    for book in additions + held_books:
        if book['id'].startswith('isbn-'):
            key = 'isbn13:' + book.get('isbn13', '')
            state.setdefault('items', {})[key] = old_state['items'][key]
    base_state = document(root, base, state_path, {'items': {}})
    # También conservamos candidatos nuevos pendientes; no resucitamos los retirados por main.
    pending_added = False
    for key, item in old_state.get('items', {}).items():
        if item.get('estado_ingesta') == 'publicado':
            continue  # altas ya trasladadas arriba; no reactivar libros retirados/cuarentenados
        if key not in state.get('items', {}) and key not in base_state.get('items', {}):
            state.setdefault('items', {})[key] = item
            pending_added = True
    if 'pending' in old_state:
        for item in old_state['pending']:
            if item not in state.get('pending', []) and item not in base_state.get('pending', []):
                state.setdefault('pending', []).append(item)
                pending_added = True
    if pending_added or any(b['id'].startswith('isbn-') for b in additions + held_books):
        changed[state_path] = state
    for file, key, field, needed in (
        ('data/reading-authors.json', 'autores', 'nombre', {a for b in carried for a in b.get('autores', [])}),
        ('data/reading-publishers.json', 'editoriales', 'slug', {b.get('editorial_catalogo_slug') for b in carried}),
    ):
        now = document(root, latest, file, {'schema_version': 1, key: []})
        old = document(root, source, file, {key: []})
        existing = {x['slug'] for x in now[key]}
        extra = [x for x in old[key] if x.get(field) in needed and x['slug'] not in existing]
        if extra:
            now[key].extend(extra)
            changed[file] = now
    # Enriquecimiento de autores ya publicados (foto, ids, biografía) y sus informes: fusión a tres bandas por campo
    # o por clave. Antes solo viajaban los autores nuevos y un punto de guardado solo de autores se perdía (Codex #1753).
    authors_file = 'data/reading-authors.json'
    now = changed.get(authors_file) or document(root, latest, authors_file, None)
    old_doc, base_doc = document(root, source, authors_file, None), document(root, base, authors_file, {'autores': []})
    if isinstance(now, dict) and isinstance(old_doc, dict):
        base_by = {a['slug']: a for a in base_doc.get('autores', [])}
        old_by = {a['slug']: a for a in old_doc.get('autores', [])}
        touched = False
        for i, author in enumerate(now.get('autores', [])):
            merged = merge3(base_by.get(author['slug']), old_by.get(author['slug']), author)
            if merged is not None:
                now['autores'][i], touched = merged, True
        if touched:
            changed[authors_file] = now
    # `dentro`: la clave que guarda el mapa por autor. Sin entrar en ella, dos lados que tocan a autores distintos chocan
    # enteros y se pierden los premios del origen, aunque su informe diga que ya están leídos.
    for file, dentro in (('data/reading-authors-wikidata.json', None), ('data/reading-premios.json', 'autores'),
                         ('data/reading-author-links.json', None)):
        antes, mio, suyo = document(root, base, file, {}), document(root, source, file, None), document(root, latest, file, {})
        if dentro:
            antes, mio, resto, suyo = antes.get(dentro), (mio or {}).get(dentro), suyo, suyo.get(dentro, {})
        merged = merge3(antes, mio, suyo)
        if merged is not None:
            changed[file] = {**resto, dentro: merged} if dentro else merged
    market_file = 'assets/reading-market.json'
    market = document(root, latest, market_file, {'schema_version': 1, 'offers': [], 'ratings': []})
    old_market = document(root, source, market_file, {})
    for key in ('offers', 'ratings', 'sales_ranks'):
        extra = [row for row in old_market.get(key, []) if row.get('libro_id') in ids]
        if extra:
            market.setdefault(key, []).extend(extra)
            changed[market_file] = market
    # Portadas del almacén externo: el manifiesto viaja como unión (main gana en sus nombres). Es seguro porque el
    # almacén es de solo añadir y el punto de guardado solo se escribe con sus bytes ya subidos (CodeRabbit #1495).
    present = set(store_now.get('archivos', []))
    extra_names = [n for n in store_old.get('archivos', []) if n not in present and n not in unproven]
    if extra_names:
        store_now['base_url'] = store_now.get('base_url') or store_old.get('base_url', '')
        store_now['archivos'] = sorted(present | set(extra_names))
        store_now['sha256'] = {**{n: old_digests[n] for n in extra_names}, **store_now.get('sha256', {})}
        # Con varios almacenes cada nombre viaja con el suyo: sin él se serviría desde el primero (404).
        old_extra, old_where = store_old.get('almacenes') or [], store_old.get('almacen') or {}
        extra_now, where_now = list(store_now.get('almacenes') or []), dict(store_now.get('almacen') or {})
        for n in extra_names:
            if old_where.get(n):
                url = old_extra[old_where[n] - 1]
                if url not in extra_now:
                    extra_now.append(url)
                where_now[n] = extra_now.index(url) + 1
        if extra_now:
            store_now['almacenes'], store_now['almacen'] = extra_now, where_now
        changed[store_file] = store_now
    # Portadas/audio de las altas y de los libros que main no tocó, con una lectura conjunta de blobs.
    moved = [b for b in previous['libros'] if b['id'] in untouched | con_portada] + held_books

    def owned(books):
        prefixes = tuple('assets/reading-covers/' + b['id'] for b in books)
        # `portada_local: null` es un libro sin portada, no un fallo del lote (CodeRabbit #1501).
        explicit = {b['portada_local'].lstrip('/') for b in books if isinstance(b.get('portada_local'), str)} - {''}
        for book in books:
            for field in ('audio_descripcion', 'audio_fragmento'):
                value = book.get(field)
                if isinstance(value, str) and value.startswith('/assets/reading-audio/'):
                    explicit.add(value.lstrip('/'))
        return lambda name: name.startswith(prefixes) or name in explicit
    of_addition, of_untouched = owned(additions + held_books), owned(moved)
    entries = []
    def tree(ref):
        rows = git(root, 'ls-tree', '-r', '-z', ref, '--', 'assets/reading-covers', 'assets/reading-audio').split(b'\0')
        return {r.split(b'\t', 1)[1].decode('utf-8'): r.split(b'\t', 1)[0].split()[2].decode() for r in rows if r}
    # Un fichero que main dejó como estaba en la base (portada rehecha del libro) se sustituye; uno que main
    # cambió por su cuenta se respeta.
    in_base, in_main = (tree(ref) if moved else {} for ref in (base, latest))
    for row in (git(root, 'ls-tree', '-r', '-z', source, '--', 'assets/reading-covers', 'assets/reading-audio').split(b'\0') if moved else []):
        if not row:
            continue
        meta, raw_path = row.split(b'\t', 1)
        name = raw_path.decode('utf-8')
        sha = meta.split()[2].decode()
        # Un alta trae lo que main no tenga; un libro existente, solo lo que el origen cambió y main no (un fichero
        # que main borró o rehízo por su cuenta se respeta).
        if of_addition(name):
            wanted = not (root / name).exists() or (in_main.get(name) != sha and in_main.get(name) == in_base.get(name))
        else:
            wanted = sha != in_base.get(name) and in_main.get(name) == in_base.get(name) and of_untouched(name)
        if wanted:
            target = (root / name).resolve()
            if not any(target.is_relative_to((root / allowed).resolve()) for allowed in ('assets/reading-covers', 'assets/reading-audio')):
                raise ValueError('Asset fuera del catálogo')
            entries.append((target, sha))
    blobs = {}
    if entries:
        hashes = sorted({sha for _, sha in entries})
        request = ('\n'.join(hashes) + '\n').encode()
        proceso.red(['git', 'fetch', '--quiet', '--no-write-fetch-head', 'origin', '--stdin'], cwd=root, input=request, check=True, capture_output=True)
        data = io.BytesIO(git(root, 'cat-file', '--batch', data=request))
        for expected in hashes:
            sha, kind, size = data.readline().split()
            if sha.decode() != expected or kind != b'blob':
                raise ValueError('Blob fuente no disponible')
            blobs[expected] = data.read(int(size))
            if data.read(1) != b'\n':
                raise ValueError('Blob fuente incompleto')
    # Hasta aquí solo lectura/descarga: ningún JSON se cambia si falta la procedencia o un blob.
    for name, value in changed.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name == catalogue_store.LEGACY:
            catalogue_store.save(target, value)
            continue
        target.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    for target, sha in entries:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blobs[sha])
    return sorted(b['id'] for b in additions) if changed or entries else None  # los apartados no son altas
