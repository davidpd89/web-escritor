"""Cuarentena por libro (docs/contrato-tarjeta-libro.md): un dato malo aparta su libro, no frena el lote.

La validación del catálogo se detiene en el primer error. Si el error nombra un libro, este módulo lo aparta y
vuelve a validar: un libro ya publicado recupera su última versión buena (la de HEAD) y uno nuevo sale del lote.
Lo apartado queda en data/reading-quarantine.json (ISBN, fuente, datos originales, motivo, causa agrupable e
intentos) y se reintenta en cada carga. Un error que no nombra un libro sigue parando la carga: eso es una regla
rota, no un dato, y se notifica como fallo del workflow.

Dos topes, porque altas y publicados fallan por motivos distintos (P0-6, .ci/fable-direccion-2026-11-15.md):
- altas (ids que no están en HEAD): más de la mitad apartada = regla rota. Por debajo se publica lo válido: las
  novedades del día no se pierden por unos cuantos datos malos. Con más del 5 % (y al menos 2) salta la alerta.
- publicados (ids en HEAD): más del 1 % del catálogo revertido = regresión global, la carga para. Antes el tope
  salía de los libros «cambiados», y una noche de precios cambia casi todos: el tope real era ~2.500.

Aprender de cada caso: cuando una causa se corrige en la regla general, se añade una reparación en REPAIRS (o se
arregla el script que la produce) con su test de regresión, y la siguiente carga recupera todos los afectados.

    python scripts/reading_quarantine.py           aplica la cuarentena al árbol de trabajo
    python scripts/reading_quarantine.py --report  agrupa por causa lo apartado y lo pendiente de la ingesta
"""
import hashlib
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from git_estado import en_commit, quitar_del_indice
from reading_intake_core import clave_obra as obra
from reading_intake_fetch import write_if_changed
from reading_ratings_refresh import write_changed
sys.path.insert(0, str(Path(__file__).resolve().parent))
import portada_provisional
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = 'data/reading-catalogue.json'
QUARANTINE = 'data/reading-quarantine.json'
PUBLISHERS = 'data/reading-publishers.json'
INTAKE_STATE = 'data/reading-intake-state.json'
MAX_BOOKS = 10             # siempre se toleran al menos estos libros apartados (por tope)
MAX_NEW_SHARE = 0.5        # más de la mitad de las altas apartada = regla rota, no datos
MAX_PUBLISHED_SHARE = 0.01 # más del 1 % de lo publicado revertido = regresión global
ALERT_NEW_SHARE = 0.05     # más del 5 % de las altas apartadas (y al menos 2): se publica, pero con alerta
ALERT_MIN_BOOKS = 2
RECUPERADORES = None      # None: la fuente por ISBN real (todostuslibros); los tests ponen () o uno falso
REINTENTO_DIAS = 7         # un apartado por contrato se reprueba a la semana aunque nada suyo haya cambiado
_spec = importlib.util.spec_from_file_location('reading_catalogue_build', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


def owner(exc, data):
    """Id del libro dueño del fallo (`ValidationError.libro`), si es un libro de este catálogo. Nunca se lee el texto:
    un título con el id de otro libro o un mensaje reescrito no cambian a quién se aparta (R4-2)."""
    libro = getattr(exc, 'libro', None)
    return libro if libro and any(b['id'] == libro for b in data['libros']) else None


def cause(message):
    """Motivo sin el libro concreto ni cifras: la clave para agrupar incidencias de la misma regla."""
    text = re.sub(r'^[a-z0-9-]+(?=[.:])\.?', '', str(message)).lstrip(': ').strip()
    text = re.sub(r'\b(?:97[89])?\d{9}[\dXx]\b', '<isbn>', text)
    text = re.sub(r'https?://\S+', '<url>', text)
    return re.sub(r'\d+', 'N', text)[:160] or 'sin motivo'


GIT = shutil.which('git') or 'git'  # ruta completa del ejecutable (no depende del PATH al lanzar)


def committed(root):
    """Catálogo publicado (HEAD). None solo si HEAD no tiene catálogo: no hay nada publicado que proteger.

    Cualquier otro fallo (no hay repo, git roto, JSON ilegible) aborta (F4, R4-3): sin la versión publicada todo
    libro contaría como nuevo, el tope crecería al catálogo entero y los publicados se apartarían de la web en vez
    de volver a su versión buena."""
    try:
        if not en_commit(root, 'HEAD', [CATALOGUE]) and not en_commit(root, 'HEAD', [catalogue_store.SHARDS + '/' + catalogue_store.META]):
            return None
        return catalogue_store.from_git(root, 'HEAD')
    except (subprocess.CalledProcessError, ValueError, OSError) as exc:
        raise RuntimeError(f'Cuarentena: no se puede leer el catálogo publicado (HEAD:{CATALOGUE}): {exc}') from exc


def limit(data, previous):
    """Topes de este lote: (altas apartables, publicados revertibles).

    Las altas son los ids que no están en lo publicado; los publicados, los que sí, cambien o no esta noche."""
    good = {b['id'] for b in (previous or {}).get('libros', [])}
    new = sum(1 for b in data['libros'] if b['id'] not in good)
    published = sum(1 for b in data['libros'] if b['id'] in good)
    return (max(MAX_BOOKS, math.ceil(new * MAX_NEW_SHARE)),
            max(MAX_BOOKS, math.ceil(published * MAX_PUBLISHED_SHARE)))


def rate_alert(out, data, previous):
    """Altas apartadas por encima del 5 % (y al menos 2): se publica lo válido, pero no es una carga «limpia».

    `data` es el catálogo de entrada a la cuarentena (con las altas todavía dentro)."""
    good = {b['id'] for b in (previous or {}).get('libros', [])}
    held_new = sum(1 for h in out if h['libro']['id'] not in good)
    new = sum(1 for b in data['libros'] if b['id'] not in good)
    return held_new >= ALERT_MIN_BOOKS and held_new > new * ALERT_NEW_SHARE


def restore_cover(root, book):
    """Al volver a la versión publicada de un libro vuelve también su portada: la carga pudo sobrescribir el fichero
    (misma ruta) y revertir solo el JSON dejaba la imagen nueva con las medidas viejas o duplicada."""
    for rel in (book.get('portada_local', ''), book.get('portada_local', '').replace('.webp', '-320.webp')):
        if not rel.startswith('/assets/reading-covers/'):
            continue
        try:
            old = subprocess.run(['git', 'show', 'HEAD:' + rel.lstrip('/')], cwd=root, capture_output=True, check=True).stdout
        except (subprocess.CalledProcessError, OSError):
            continue
        path = Path(root) / rel.lstrip('/')
        if not path.is_file() or path.read_bytes() != old:
            path.write_bytes(old)


def codigo(root):
    """Huella del código que juzga los libros (scripts y tests de HEAD); '' si no se puede saber."""
    try:
        return subprocess.run([GIT, 'rev-parse', 'HEAD:scripts', 'HEAD:tests'], cwd=root, capture_output=True,
                              check=True, text=True).stdout
    except (subprocess.CalledProcessError, OSError):
        return ''


def huella(book, categorias, version):
    texto = json.dumps([book, sorted(categorias), version], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def sigue_apartado(h, version, today):
    """Un alta que apartó un contrato, con el mismo dato, el mismo código y hace poco, volvería a fallar tras construir
    y pasar todos los contratos (una vuelta de ~80 min el 29/11): se queda apartada sin volver a probarla."""
    try:
        reciente = date.fromisoformat(today) - date.fromisoformat(h['ultimo_intento']) < timedelta(days=REINTENTO_DIAS)
    except (KeyError, TypeError, ValueError):
        return False
    return bool(version and reciente and h.get('huella') == huella(h['libro'], h['categorias'], version))


def validar_sin_presentar(data, root):
    """build.validate() sin quedarse con los nombres que pinta la web. El validador deja autor y sello «presentados»
    en los mismos libros; guardarlos hacía pasar por cambiados libros intactos y chocaba con la grafía de la ficha de
    autor («Anna MILBOURNE»): 32 libros señalados y la pasada entera perdida (25/12/2026, 51734572705)."""
    origen = [(b, {c: b[c] for c in ('autores', 'editorial') if c in b}) for b in data['libros'] if isinstance(b, dict)]
    try:
        return build.validate(data, root)
    finally:
        for libro, campos in origen:
            libro.update(campos)


def isolate(data, root, previous=None, held=(), today=None, flagged=None, por_libro=None):
    """Valida `data` apartando libros hasta que pasa. Devuelve (data, apartados) o lanza ValidationError.

    `flagged` ({id: motivo}) son libros que un contrato de datos (check-reading-data) señaló tras construir: cuentan
    como un error de validación de ese libro, con la misma regla (nuevo sale, publicado vuelve a su versión buena,
    publicado sin cambios o demasiados = regla rota).

    `por_libro` ({id: motivo}) son libros que una regla de reparar_en_origen señala uno a uno antes de construir
    (preflagged): no son un contrato de recuento, así que cuentan aunque estén publicados e intactos."""
    today = today or date.today().isoformat()
    before = {h['libro']['id']: h for h in held}
    data = json.loads(json.dumps(data))
    present = {b['id'] for b in data['libros']}
    # Lo apartado antes vuelve a probarse, salvo que la carga haya traído ya una versión nueva de ese libro.
    version = codigo(root) if held or flagged else ''
    quietos = []
    for h in held:
        if h['libro']['id'] not in present:
            # Los señalados en esta misma carga sí entran: cuentan para los topes del lote.
            if h['libro']['id'] not in (flagged or {}) and sigue_apartado(h, version, today):
                quietos.append(h)
                continue
            data['libros'].append(h['libro'])
            data['libro_categorias'] += [{'libro_id': h['libro']['id'], 'categoria_id': c} for c in h['categorias']]
    new_cap, published_cap = limit(data, previous)
    good = {b['id']: b for b in (previous or {}).get('libros', [])}
    good_rel = {}
    for r in (previous or {}).get('libro_categorias', []):
        good_rel.setdefault(r['libro_id'], []).append(r)
    # Un contrato de recuento (p. ej. «como mucho 2 títulos anónimos») cita también libros ya publicados que no han
    # cambiado: si entre los señalados hay alguno cambiado, los culpables son esos y los intactos se quedan (si el
    # contrato sigue fallando sin ellos, la carga lo ve al repetirlo). Solo intactos: es la regla y se para.
    by_id = {b['id']: b for b in data['libros']}
    blame = {i: why for i, why in (flagged or {}).items() if i in by_id and good.get(i) != by_id[i]} or dict(flagged or {})
    blame.update({i: why for i, why in (por_libro or {}).items() if i in by_id})
    flagged = {**(por_libro or {}), **(flagged or {})}
    out, reverted = [], set()
    while True:
        try:
            for book_id, why in blame.items():
                if book_id not in reverted and any(b['id'] == book_id for b in data['libros']):
                    raise build.ValidationError(f'{book_id}: {why}', libro=book_id, regla=why)
            validar_sin_presentar(data, root)
            return data, out + quietos
        except build.ValidationError as exc:
            book_id = owner(exc, data)
            rel, pos = getattr(exc, 'relacion', None), getattr(exc, 'posicion', None)
            if not book_id and isinstance(rel, int) and 0 <= rel < len(data['libro_categorias']):
                # Relación de un libro que no existe: no hay libro que apartar, sobra la relación (R5-10).
                print(f'Cuarentena: se quita la relación {data["libro_categorias"][rel]} ({getattr(exc, "regla", None)})', flush=True)
                del data['libro_categorias'][rel]
                continue
            if not book_id and isinstance(pos, int) and 0 <= pos < len(data['libros']):
                # Ficha sin id utilizable (inválido o repetido): sale del lote por su posición, como un libro nuevo.
                fresh = [h for h in out if h['libro']['id'] not in good]
                if len(fresh) >= new_cap:
                    raise build.ValidationError(f'Error global: más de {new_cap} libros nuevos apartados en un lote') from exc
                book = data['libros'].pop(pos)
                key = book.get('id') if isinstance(book, dict) and isinstance(book.get('id'), str) else None
                if key and not any(b.get('id') == key for b in data['libros'] if isinstance(b, dict)):
                    data['libro_categorias'] = [r for r in data['libro_categorias'] if r.get('libro_id') != key]
                if key:
                    out.append({'libro': book, 'categorias': [], 'motivo': str(exc), 'causa': cause(getattr(exc, 'regla', None) or exc),
                                'isbn': book.get('isbn13', ''), 'fuente': book.get('fuente_publicacion_url') or book.get('fuente_bibliografica_url', ''),
                                'desde': before.get(key, {}).get('desde', today), 'intentos': int(before.get(key, {}).get('intentos', 0)) + 1,
                                'ultimo_intento': today})
                else:
                    print(f'Cuarentena: se descarta una ficha sin id en la posición {pos} ({getattr(exc, "regla", None)})', flush=True)
                continue
            twin = getattr(exc, 'otro', None)
            twin = twin if twin and any(b['id'] == twin for b in data['libros']) else None

            def changed(i):
                return i not in reverted and good.get(i) != next(b for b in data['libros'] if b['id'] == i)
            if book_id and twin and twin != book_id:
                if not changed(book_id) and changed(twin):
                    # De dos fichas que chocan (portada, ISBN, slug, obra…), la culpable es la que ha cambiado, no
                    # la que ya estaba publicada así.
                    book_id = twin
                elif changed(book_id) and changed(twin):
                    # Cambiaron las dos: ninguna es de fiar; la otra se aparta en la siguiente vuelta.
                    blame.setdefault(twin, getattr(exc, 'regla', None) or 'choca con otra ficha cambiada')
            current = book_id and next((b for b in data['libros'] if b['id'] == book_id), None)
            stuck = current is not None and good.get(book_id) == current  # revertir sería un no-op: ya es esa versión
            # Sin libro, o ya se reintentó: es la regla, no el dato. Publicado, sin cambios y aun así inválido por el
            # esquema (build.validate, sin pasar por `flagged`) tampoco se despublica en silencio: es la regla.
            # Un contrato de datos por libro (QA de la PR, `flagged`) que sigue señalando la misma versión ya
            # publicada sí se aparta: revertir no cambia nada y parar el lote cada noche no corrige el dato (origen:
            # isbn-9791388205675 con un solo módulo, 16/11 — #1387 quiso apartarlo y la carga seguía parando entera).
            if not book_id or book_id in reverted or (stuck and book_id not in blame):
                raise
            published = book_id in good
            same = [h for h in out if (h['libro']['id'] in good) == published]
            cap = published_cap if published else new_cap
            if len(same) >= cap:
                kind = 'publicados revertidos' if published else 'altas apartadas'
                raise build.ValidationError(
                    f'Error global: más de {cap} {kind} en un lote; causas: '
                    + '; '.join(sorted({h['causa'] for h in same}))[:400]) from exc
            at = next(i for i, b in enumerate(data['libros']) if b['id'] == book_id)
            book = data['libros'][at]
            prior = before.get(book_id, {})
            out.append({'libro': book, 'categorias': sorted(r['categoria_id'] for r in data['libro_categorias'] if r['libro_id'] == book_id),
                        'motivo': str(exc), 'causa': cause(getattr(exc, 'regla', None) or exc), 'isbn': book.get('isbn13', ''),
                        'fuente': book.get('fuente_publicacion_url') or book.get('fuente_bibliografica_url', ''),
                        'desde': prior.get('desde', today), 'intentos': int(prior.get('intentos', 0)) + 1, 'ultimo_intento': today})
            if version and not published and book_id in (flagged or {}):
                out[-1]['huella'] = huella(book, out[-1]['categorias'], version)
            mine = [r for r in data['libro_categorias'] if r['libro_id'] == book_id]
            if stuck:
                # Ya es su versión publicada: no hay a qué revertir, así que sale de publicación hasta que se corrija el dato.
                # `out[-1]['libro']` guarda el original (datos originales de la cuarentena): formatos_compra se
                # copia antes de despreciar el precio para no mutar también ese registro.
                retired = {**book, 'estado': 'borrador', 'fecha_actualizacion': today,
                           'formatos_compra': [dict(o) for o in book.get('formatos_compra', [])]}
                unprice(retired)
                data['libros'][at] = retired
                reverted.add(book_id)
            elif book_id in good:
                # Ya publicado con otra versión buena: vuelve a ella; si esa también falla, la regla está rota.
                data['libros'][at] = good[book_id]
                restore_cover(root, good[book_id])
                if mine != good_rel.get(book_id, []):
                    data['libro_categorias'] = [r for r in data['libro_categorias'] if r['libro_id'] != book_id] + good_rel.get(book_id, [])
                reverted.add(book_id)
            else:
                del data['libros'][at]
                data['libro_categorias'] = [r for r in data['libro_categorias'] if r['libro_id'] != book_id]


def flagged_books(failures, data):
    """{id: motivo} si TODOS los fallos nombran algún libro; si alguno no, None (ver split_flagged)."""
    named, unattributed = split_flagged(failures, data)
    return None if unattributed else named


def split_flagged(failures, data):
    """({id: motivo}, [fallos sin libro]). Los fallos que nombran libros se apartan aunque otros no nombren ninguno: un
    contrato sin atribuir no anula las atribuciones buenas de los demás (R2-03 GPT, 26/11). Lo que quede sin atribuir
    cuando no hay nada que apartar es una regla rota (o código) y la carga para.

    De los fallos de los contratos de datos, {id: motivo} si TODOS nombran algún libro del catálogo; si alguno no
    nombra ninguno es una regla rota (o código), no un dato, y se devuelve None para que la carga pare.

    Un contrato migrado declara sus libros (`libros`: {id: motivo}, tests/contrato_libros.py) y manda eso: nada de
    buscar ids en su texto, que puede citar a otro libro. Un id declarado que no está en el catálogo es una regla
    rota. Los contratos sin migrar siguen por su texto (ids o ISBN-13) hasta pasar al canal estructurado."""
    ids = {b['id'] for b in data['libros']}
    # Hay contratos que citan el libro por su ISBN-13 («Título · 9788412345678») en vez de por su id.
    by_isbn = {b['isbn13']: b['id'] for b in data['libros'] if b.get('isbn13')}
    # Y otros por la ruta de su ficha: el slug no siempre coincide con el id.
    by_slug = {b['slug']: b['id'] for b in data['libros'] if b.get('slug') and b['slug'] not in ids}
    out = {}
    unattributed = []
    for failure in failures:
        rule = failure.get('regla') or failure['test'].split('.')[-1]
        if 'libros' in failure:
            # R3-08 GPT (26/11): un id obsoleto en la lista no anula los libros vigentes que el contrato también declara.
            declared = {k: v for k, v in (failure['libros'] or {}).items() if k in ids}
            if not declared:
                unattributed.append(failure)
                continue
            for book_id, why in declared.items():
                out.setdefault(book_id, f'contrato de datos {rule}: {str(why)[:240]}')
            continue
        found = [t for t in re.findall(r'[a-z0-9]+(?:-[a-z0-9]+)+', failure['texto']) if t in ids]
        found += [by_isbn[t] for t in re.findall(r'(?<!\d)97[89]\d{10}(?!\d)', failure['texto']) if t in by_isbn]
        found += [by_slug[t] for t in re.findall(r'[a-z0-9]+(?:-[a-z0-9]+)+', failure['texto']) if t in by_slug]
        named = list(dict.fromkeys(found))
        if not named:
            unattributed.append(failure)
            continue
        lines = [line.strip() for line in failure['texto'].strip().splitlines() if line.strip()] or ['']
        isbn_of = {v: k for k, v in by_isbn.items()}
        for book_id in named:
            # Un contrato que nombra varios libros da a cada uno su propia línea; si ninguna lo nombra, la última.
            own = [line for line in lines if book_id in line or (isbn_of.get(book_id) or book_id) in line]
            motivo = (own or lines)[-1 if not own else 0]
            out.setdefault(book_id, f"contrato de datos {rule}: {motivo[:240]}")
    return out, unattributed


# --- Reparaciones de reglas generales -------------------------------------------------------------------------
# Cada reparación corrige una causa para TODOS los libros afectados (apartados o no) y tiene su test de regresión.

def repair_catalogue_publishers(books, root, today):
    """«sello del catálogo inexistente»: el sello se registra de nuevo desde la ficha oficial del propio libro.

    Origen (sync 41821191166 / #1152): el carry de una PR obsoleta no trasladaba data/reading-publishers.json y los
    libros de sellos nuevos (Neko Books, Yoyo…) quedaban sin su sello."""
    from reading_catalogue_publishers import PublisherError, catalogue_publisher
    from reading_intake_core import normalize_text
    path = root / PUBLISHERS
    store = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'schema_version': 1, 'editoriales': []}
    known = {p['slug'] for p in store['editoriales']}
    registry = json.loads((root / 'data/editoriales.json').read_text(encoding='utf-8'))
    config_path = root / 'data/reading-intake-config.json'
    aliases = json.loads(config_path.read_text(encoding='utf-8')).get('publisher_aliases', []) if config_path.exists() else []
    names = {normalize_text(n) for p in registry.get('publishers', []) for n in (
        p.get('name', ''), re.sub(r'^(?:Editorial|Ediciones)\s+', '', p.get('name', ''), flags=re.I))}
    names |= {normalize_text(a) for o in aliases for a in o.get('aliases', [])}
    slugs = {p.get('slug') for p in registry.get('publishers', [])}
    missing = [b for b in books if b.get('editorial_catalogo_slug') and b['editorial_catalogo_slug'] not in known]
    fixed = 0
    for book in missing:
        slug = book['editorial_catalogo_slug']
        source = book.get('fuente_publicacion_url') or book.get('fuente_bibliografica_url')
        if slug not in known and book.get('editorial') and source:
            try:
                item = catalogue_publisher(book['editorial'], store, source, book.get('fecha_verificacion') or today,
                                           directory_names=names, directory_slugs=slugs, group=book.get('grupo_editorial', ''))
                if item['slug'] == slug:
                    known.add(slug)
            except PublisherError:
                pass  # sigue apartado con su motivo; la regla no puede resolverlo sola
        fixed += slug in known
    if fixed:
        write_if_changed(path, store)
    return fixed  # libros cuyo sello vuelve a existir


_tildes_spec = importlib.util.spec_from_file_location('check_copy_tildes', ROOT / 'scripts/check-copy-tildes.py')
tildes = importlib.util.module_from_spec(_tildes_spec)
_tildes_spec.loader.exec_module(tildes)
PROSE_FIELDS = ('titulo', 'descripcion_breve', 'sinopsis_breve', 'sinopsis_completa', 'edad_recomendada')


def restore_accents_as_published(text):
    """`restore_accents` sobre el texto tal como lo verá la página, no como lo trae la fuente.

    La página publica el texto sin gritos (strip_shouting) y entonces «historica» sale en minúscula y sin nombre propio
    al lado; en el dato, «(NOVELA HISTORICA Y AVENTURAS)» sigue en mayúsculas y `restore_accents` lo tomaba por un nombre
    («HISTORICA Y» = apellido seguido de mayúscula) y no lo reparaba. Origen: isbn-9791399183504 (21/11) quedó en
    cuarentena por «historica». Toda palabra que la página señalaría se repara también en el dato.

    Sin la excepción de «las dos grafías en la misma línea» de `is_technical_use`: la tarjeta recorta la descripción y
    publica un trozo en el que la otra grafía ya no está. Origen (09/12, #1994): «(NOVELA HISTORICA Y AVENTURAS) …
    novela histórica» no se reparaba y la página 131 publicó «novela historica» recortado."""
    from reading_intake_core import strip_shouting
    page = strip_shouting(text)
    shown = {m.group().lower() for m in tildes.WORD_RE.finditer(page)
             if not tildes.technical_occurrence(page, m) and not tildes.surname_occurrence(page, m)}

    def fix(m):
        low = m.group().lower()
        if low in shown or not tildes.technical_occurrence(text, m):
            return tildes._cased(m.group(), tildes.ACCENTED_FORM[low])
        return m.group()

    return tildes.WORD_RE.sub(fix, text)


# 19/12 (run 50297179798): el sello «Historia Ficcion» y su edición «Tapa blanda · Historia Ficcion» también se
# publican en la ficha y tumbaban check-copy-tildes; van aparte para no cambiar PROSE_FIELDS[1:] (mojibake).
PUBLISHER_FIELDS = ('editorial', 'edicion')


def repair_title_accents(books, root, today):
    """«"edicion" debería ser "edición"»: el texto de la fuente recupera las tildes que exige check-copy-tildes.

    Origen (sync 42444782344 / #1228): títulos de Norma, Sillón Orejero y HarperCollins sin tildes («Nueva edicion
    integral», «nueva edicion») tumbaron content-index-check con 38 avisos en fichas, relacionados y mapa."""
    fixed = 0
    for book in books:
        for field in PROSE_FIELDS + PUBLISHER_FIELDS:
            value = book.get(field)
            if isinstance(value, str) and value != (repaired := restore_accents_as_published(value)):
                book[field] = repaired
                fixed += 1
    return fixed


def repair_titles(books, root, today):
    """Título y textos que la fuente trajo mal (gritado, con la inicial caída, con punto delante o en mojibake) y
    que ya estaban guardados así, también en los apartados: la alta nueva ya pasa por tidy_title, pero un libro
    guardado antes volvía a la carga con su título viejo y la descripción que lo repetía.

    Origen (19/11): isbn-9788478857500 seguía en cuarentena tras #1472 y isbn-9791399079395 (mojibake) tumbó
    test-reading-card-title-integrity en la PR de la carga."""
    from reading_titles import fix_mojibake, tidy_title
    fixed = 0
    for book in books:
        old = book.get('titulo')
        if not isinstance(old, str):
            continue
        for field in PROSE_FIELDS[1:]:
            if isinstance(book.get(field), str) and book[field] != (new := fix_mojibake(book[field])):
                book[field] = new
        new = tidy_title(old)
        if new == old:
            continue
        book['titulo'] = new
        brief = book.get('descripcion_breve')
        if isinstance(brief, str):
            for prefix in (old, fix_mojibake(old)):
                if brief.startswith(prefix):
                    book['descripcion_breve'] = new + brief[len(prefix):]
                    break
        fixed += 1
    return fixed


def repair_retire_non_reading(books, root, today):
    """Retira (borrador) lo que no es un libro de lectura: cuadernos, agendas, pegatinas, métodos de idiomas.

    Origen (carga del 2026-11-13): Amazon los vende como libros y la carga los publicaba («Watashi no nihongo N4»
    como ensayo, «Sorry! But I Am With Hurry»). La alta ya los rechaza con la misma prueba (non_reading_reason);
    aquí salen los publicados antes; drop_retired_pages quita después sus fichas."""
    from reading_taxonomy import non_reading_reason
    retired = 0
    for book in books:
        # El título lo dice, o lo dijeron sus nodos de Amazon en el barrido de precios (no_lectura).
        # `no_lectura` es una marca transitoria del barrido: se consume aquí y se retira del libro para que
        # no llegue al catálogo (no es un campo válido y «campos desconocidos» tumbaría el lote entero).
        flagged = book.pop('no_lectura', None)
        if book.get('estado') != 'borrador' and (non_reading_reason(book.get('titulo') or '') or flagged):
            book['estado'] = 'borrador'
            book['fecha_actualizacion'] = today
            retired += 1
        if book.get('estado') == 'borrador':
            unprice(book)
    return retired


VETADOS = 'data/reading-vetados.json'


def _clave(texto):
    import unicodedata
    # Un campo que no es texto (editorial: 123) no veta: lo rechaza build.validate() y la cuarentena aparta ese libro;
    # un TypeError aquí, que corre antes de isolate(), tumbaría el lote entero (Codex, #1719).
    plano = unicodedata.normalize('NFKD', texto if isinstance(texto, str) else '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+', plano))


def vetado(book, vetos):
    """Motivo si el libro está en data/reading-vetados.json (ISBN, título completo o sello exacto), o None."""
    if str(book.get('isbn13') or '') in vetos['isbn13']:
        return 'isbn'
    if _clave(book.get('titulo')) in vetos['titulos']:
        return 'titulo'
    if _clave(book.get('editorial')) in vetos['editoriales']:
        return 'editorial'
    return None


def cargar_vetos(root):
    path = Path(root) / VETADOS
    if not path.exists():
        return {'isbn13': set(), 'titulos': set(), 'editoriales': set()}
    datos = json.loads(path.read_text(encoding='utf-8'))
    return {'isbn13': {str(i) for i in datos.get('isbn13', [])},
            'titulos': {_clave(t) for t in datos.get('titulos', [])},
            'editoriales': {_clave(e) for e in datos.get('editoriales', [])}}


def repair_retire_vetados(books, root, today):
    """Retira (borrador) lo que David pidió quitar de la web (02/12/2026: «El camino correcto de la vida» y todo
    Ediciones Gerbe). Corre en cada carga, así que una nueva alta o edición del mismo libro o sello vuelve a borrador
    antes de publicarse, sin parar la carga; drop_retired_pages quita después las fichas que se quedan sin libro."""
    vetos = cargar_vetos(root)
    retired = 0
    for book in books:
        if book.get('estado') != 'borrador' and vetado(book, vetos):
            book['estado'] = 'borrador'
            book['fecha_actualizacion'] = today
            unprice(book)
            retired += 1
    return retired


def repair_retire_otra_lengua(books, root, today):
    """Retira (borrador) las ediciones en otra lengua que la fuente dio por castellanas: «Doraemon (català)»,
    «Diari d'una apàtrida» con sinopsis catalana (18/12/2026). La alta ya rechaza lo que Amazon o todostuslibros
    marcan en otra lengua; esto recoge lo que marcaron mal. Corre antes de repair_normalizar, que borra la sinopsis
    ajena que sirve de prueba; drop_retired_pages quita después sus fichas."""
    from reading_sinopsis_idioma import lengua_de_la_edicion, marca_lengua
    retired = 0
    for book in books:
        if book.get('estado') != 'borrador' and lengua_de_la_edicion(book):
            marca_lengua(book)
            book['estado'] = 'borrador'
            book['fecha_actualizacion'] = today
            unprice(book)
            retired += 1
    return retired


def repair_autopublicado(books, root, today):
    """Campo derivado `autopublicado` (KDP, Lulu, autor-editor) en todo el catálogo, con el detector único
    (reading_autopublicado). No retira nada: quién tiene página lo decide portada_provisional.en_la_web. Corre tras
    repair_normalizar, con la editorial y los autores ya limpios. No toca `fecha_actualizacion`: es un dato derivado."""
    from reading_autopublicado import marca
    return sum(marca(book) for book in books)


def unprice(book):
    """Un borrador no lleva precio: el barrido diario solo revisa publicados y el precio quedaría congelado."""
    for option in book.get('formatos_compra', []):
        option.pop('precio_centimos', None)
        option.pop('precio_referencia_centimos', None)


def repair_normalizar(books, root, today):
    """Reescribe lo que la fuente trajo sucio (autor en mayúsculas, mojibake, HTML, ISBN con guiones, fecha d/m/a, URL
    http, sinopsis gritada o desmesurada) en vez de parar la carga o apartar el libro. Ver reading_normalizar.py."""
    import reparar_en_origen  # el módulo único de reparación: reading_normalizar + reglas del contrato
    # Sin ficha previa (un alta con título «A»), la otra fuente por ISBN (todostuslibros): hasta el 16/12 nadie la pasaba
    # a reparar() y isbn-9781329655430 volvía a cuarentena cada noche. Solo se consulta si el título sigue ilegible.
    recuperadores = RECUPERADORES if RECUPERADORES is not None else (reparar_en_origen.recuperador_ttl(),)
    return sum(reparar_en_origen.reparar(books, previos=LAST.get('previos'), recuperadores=recuperadores).values())


def _mejor_edicion(book):
    """Orden de preferencia de la edición que se queda: española, con más formatos con precio, con portada propia."""
    formatos = [f for f in book.get('formatos_compra') or [] if isinstance(f, dict)]
    return (not str(book.get('isbn13') or '').startswith('97884'),
            -sum(1 for f in formatos if f.get('precio_centimos')),
            -len(formatos),
            not book.get('portada_local'),
            str(book.get('id') or ''))


def repair_reunir_ediciones(books, root, today):
    """«obra duplicada; reunir las ediciones en una ficha»: de dos ediciones de la misma obra queda una y la otra pasa
    a borrador (el contrato solo exige una ficha publicada por obra; drop_retired_pages quita después su página).

    Origen (20/12/2026, cargas 50456338905 y 50558766153): al limpiar títulos («(Spanish Edition)», «Edición en
    español», tildes) dos ediciones publicadas acababan con el mismo título; la nueva versión de ambas se apartaba
    noche tras noche (17 libros, «cuarentena estancada») y en la web seguía el título sucio. Corre la última: decide
    con los títulos ya reparados y sin contar lo que otra reparación acaba de retirar. La alta ya no repite la obra
    (reading_intake_pipeline compara con todo el catálogo), así que la retirada no vuelve."""
    vistos, grupos = set(), {}
    for book in books:
        if not isinstance(book, dict) or book.get('id') in vistos or book.get('estado') == 'borrador':
            continue  # un id dos veces (catálogo + su copia apartada): manda la del catálogo, que va primero
        vistos.add(book.get('id'))
        grupos.setdefault(obra(book), []).append(book)
    retired = 0
    for ediciones in grupos.values():
        for book in sorted(ediciones, key=_mejor_edicion)[1:]:
            book['estado'] = 'borrador'
            book['fecha_actualizacion'] = today
            unprice(book)
            retired += 1
            print(f"Reunir ediciones: {book.get('id')} a borrador (misma obra que «{book.get('titulo')}»)", flush=True)
    return retired


def repair_familia_formatos(books, root, today):
    """Las ediciones que Amazon reúne en una ficha enseñan los mismos formatos con precio."""
    from reading_amazon_market import completar_familia
    n = completar_familia([b for b in books if isinstance(b, dict) and b.get('id')])
    if n:
        print(f'Familia de Amazon: {n} formatos completados entre ediciones del mismo libro', flush=True)
    return n


REPAIRS = (repair_catalogue_publishers, repair_retire_otra_lengua, repair_normalizar, repair_titles, repair_title_accents, repair_retire_non_reading,
           repair_retire_vetados, repair_autopublicado, repair_familia_formatos, repair_reunir_ediciones)


def retired_pages(data, root):
    """Páginas generadas de lo que sigue en los datos pero ya no tiene libro publicado.

    La build no borra fichas (una URL cambiada no debe perder su página en silencio) y para si encuentra una sin
    dato. Retirar un libro es distinto: su ficha, la de un autor o sello que se queda sin libros y la última página
    del listado sobran. Solo se quitan rutas de entidades que siguen en los datos; una URL desconocida sigue parando."""
    # La misma regla que la build: un autopublicado o sin portada sigue 'publicado' en los datos y no tiene página (27/12:
    # 347 fichas de sellos de autopublicación pararon dos cargas).
    published = [b for b in data['libros'] if portada_provisional.en_la_web(b)]
    live_books = {b['slug'] for b in published}
    pages = [f"recomendaciones/libros/{b['slug']}/index.html" for b in data['libros']
             if b.get('slug') and b['slug'] not in live_books]
    names = {n for b in published for n in b.get('autores') or []}
    pages += [build.author_url(a).lstrip('/') + 'index.html' for a in build.author_records(root) if a['nombre'] not in names]
    sellos = {build.book_publisher_slug(b) for b in published}
    pages += [build.publisher_url(p).lstrip('/') + 'index.html' for p in build.all_publisher_records(root) if p['slug'] not in sellos]
    last = max(1, -(-len(published) // build.CATALOGUE_PAGE_SIZE))
    pages += [p.relative_to(root).as_posix() for p in (root / 'recomendaciones/pagina').glob('*/index.html')
              if p.parent.name.isdigit() and int(p.parent.name) > last]
    shown = [a for a in build.author_records(root) if a['nombre'] in names and a['nombre'] not in build.COLLECTIVE_AUTHORS]
    last_authors = max(1, -(-len(shown) // build.CATALOGUE_PAGE_SIZE))
    pages += [p.relative_to(root).as_posix() for p in (root / 'recomendaciones/autores/pagina').glob('*/index.html')
              if p.parent.name.isdigit() and int(p.parent.name) > last_authors]
    last_publishers = max(1, -(-len(sellos) // build.CATALOGUE_PAGE_SIZE))
    pages += [p.relative_to(root).as_posix() for p in (root / 'recomendaciones/editoriales/pagina').glob('*/index.html')
              if p.parent.name.isdigit() and int(p.parent.name) > last_publishers]
    last_sagas = max(1, -(-len(build.amazon_sagas(data)) // build.CATALOGUE_PAGE_SIZE))
    pages += [p.relative_to(root).as_posix() for p in (root / 'recomendaciones/sagas/pagina').glob('*/index.html')
              if p.parent.name.isdigit() and int(p.parent.name) > last_sagas]
    for oficio, gente in {**build.oficios(data), **build.gente_pantalla(data)}.items():
        pages += [p.relative_to(root).as_posix() for p in (root / build.persona_hub_spec(oficio)['base'].strip('/') / 'pagina').glob('*/index.html')
                  if p.parent.name.isdigit() and int(p.parent.name) > build.personas_page_count(gente)]
    # Continuaciones de sello (issue #1828): sobran las que pasan del último número con los libros publicados.
    for p in (root / 'recomendaciones/editoriales').glob('*/pagina/*/index.html'):
        n = sum(build.book_publisher_slug(b) == p.parents[2].name for b in published)
        if p.parent.name.isdigit() and int(p.parent.name) > max(1, -(-n // build.CATALOGUE_PAGE_SIZE)):
            pages.append(p.relative_to(root).as_posix())
    # Continuaciones de autor (igual que las de sello): sobran las que pasan del último número con los libros publicados.
    author_pages = sorted((root / 'recomendaciones/autores').glob('*/pagina/*/index.html'))
    by_slug = {a['slug']: a['nombre'] for a in build.author_records(root)} if author_pages else {}
    anchor = build.data_anchor(published) if author_pages else None
    if author_pages:
        build.learn_collections(published)  # las mismas obras que agrupa el builder
        build.OTRAS_EDICIONES.clear()
        build.OTRAS_EDICIONES.update(build.otras_ediciones(published))
    for p in author_pages:
        name = by_slug.get(p.parents[2].name)
        suyos = [b for b in published if name in (b.get('autores') or [])] if name else []
        if p.parent.name.isdigit() and int(p.parent.name) > build.author_pages_total(suyos, anchor):
            pages.append(p.relative_to(root).as_posix())
    return [p for p in pages if (root / p).exists()]


def drop_retired_pages(data, root):
    """Quita del árbol y del índice de git las páginas de retired_pages. Devuelve las rutas quitadas."""
    base = Path(root).resolve()
    # Sonar S6350: las rutas salen del catálogo; solo pasan a git las relativas que quedan dentro del árbol.
    pages = [p for p in retired_pages(data, root)
             if not p.startswith(('-', '/')) and (base / p).resolve().is_relative_to(base)]
    if pages:
        quitar_del_indice(root, pages)   # por stdin: miles de fichas retiradas no rozan el límite de argv
        for page in pages:
            (root / page).unlink(missing_ok=True)
    return pages


LAST = {'alert': False}   # alerta de tasa de la última apply(); la lee refresh-reading-catalogue para el informe


def preflagged(books, published, solo_graves=True):
    """Libros que, ya reparados, siguen incumpliendo una regla de reparar_en_origen (mismo detector que el contrato).

    19/12 (run 50427799769): isbn-9781329655430 (título vacío, sin ficha previa ni fuente que lo recupere) tumbaba
    cada noche una vuelta entera de contratos (~30 min) antes de apartarse, y con dos vueltas de más la carga ya no
    llegaba a montar. Se señalan aquí, antes de construir.

    También los publicados intactos (21/12, run 50700247959): el mismo libro, ya publicado tal cual, seguía llegando
    al contrato, que lo retira igual (isolate: intacto señalado sale a borrador); esperarlo costó otra vuelta de
    render y contratos (~47 min) y la carga agotó las 4 h. Solo cuentan los publicados: un borrador no llega a la web."""
    import gravedad_contratos
    import reparar_en_origen
    out = {}
    for book in books:
        if not isinstance(book, dict) or book.get('estado') != 'publicado':
            continue
        # En la carga solo lo grave aparta; lo demás sale y queda marcado (scripts/gravedad_contratos.py, 28/12). La PR de
        # la auditoría pide todas las reglas: ahí apartar es dejar el texto que main ya tenía, sin perder libro ni vuelta.
        if pendientes := [p for p in reparar_en_origen.sin_reparar(book) if not solo_graves or p[0] in gravedad_contratos.REGLAS_GRAVES]:
            regla, detalle = pendientes[0]
            out[book['id']] = f'reparar_en_origen {regla}: {detalle}'
    return out


def repair_restored(clean, out, published, root, today, flagged=()):
    """Lo que isolate() devuelve a su versión publicada vuelve sin pasar por REPAIRS: «Cherry Baby (Spanish Edition)»
    (isbn-9786073872300) seguía así noche tras noche porque la versión nueva se apartaba y la vieja no se reparaba
    (19/12). Se reparan también los restaurados; si el resultado no valida, se quedan como estaban (nunca tumba el lote).
    Los señalados por un contrato (`flagged`) vuelven tal cual se publicaron: repararlos otra vez devolvía el mismo fallo en
    cada vuelta y se perdía la carga entera por cinco libros que ya estaban bien en la web (25/12, run 51759032633)."""
    good = {b.get('id'): b for b in (published or {}).get('libros', []) if isinstance(b, dict)}
    apartados = {h['libro']['id'] for h in out if isinstance(h.get('libro'), dict)}
    sitios = [i for i, b in enumerate(clean['libros'])
              if b.get('id') in apartados and b.get('id') not in (flagged or ()) and good.get(b.get('id')) == b and b.get('estado') == 'publicado']
    if not sitios:
        return []
    candidato = json.loads(json.dumps(clean))
    libros = [candidato['libros'][i] for i in sitios]
    for repair in REPAIRS:
        repair(libros, root, today)
    # Ya limpio, el restaurado puede repetir una obra publicada que no está entre los restaurados: «Cherry Baby» sin
    # «(Spanish Edition)» es la misma obra que isbn-9788491299837 y validate lo rechazaba («obra duplicada»), así que
    # seguía sucio noche tras noche (20/12, carga 50558766153). Reunir ediciones necesita ver todo el catálogo.
    if repair_reunir_ediciones in REPAIRS:
        repair_reunir_ediciones(candidato['libros'], root, today)
    if candidato['libros'] == clean['libros']:
        return []
    try:
        validar_sin_presentar(candidato, root)
    except build.ValidationError as exc:
        print(f'Cuarentena: los restaurados se quedan sin reparar ({exc})', flush=True)
        return []
    cambiados = [nuevo['id'] for nuevo, antes in zip(candidato['libros'], clean['libros']) if nuevo != antes]
    clean['libros'][:] = candidato['libros']
    for book_id in cambiados:
        print(f'Cuarentena: {book_id} restaurado y reparado', flush=True)
    return cambiados


def apply(root=ROOT, today=None, flagged=None):
    """Aplica la cuarentena a los datos del árbol de trabajo. Devuelve la lista de libros apartados."""
    today = today or date.today().isoformat()
    path, held_path = root / CATALOGUE, root / QUARANTINE
    published = committed(root)  # antes que nada: sin la versión publicada no se toca el árbol (F4)
    data = catalogue_store.load(path)
    original = json.loads(json.dumps(data))
    held = json.loads(held_path.read_text(encoding='utf-8'))['libros'] if held_path.exists() else []
    # Ficha previa por ISBN: de ahí se recupera un título que la fuente trajo vacío (reparar_en_origen).
    LAST['previos'] = {b['isbn13']: b for b in (published or {}).get('libros', []) if b.get('isbn13')}
    for repair in REPAIRS:
        repair(data['libros'] + [h['libro'] for h in held], root, today)
    # Después de las reparaciones: el género de respaldo por sello cuenta solo lo que sigue publicado.
    from reading_taxonomy import repair_classification
    repair_classification(data, today=today)
    # También los apartados de otras noches: isolate() vuelve a probarlos y, sin señalar, entraban al lote y costaban
    # otra vuelta entera de contratos (24/12, run 51485895680: isbn-9781329655430 «A», y la carga ya no llegó a montar).
    por_libro = preflagged(data['libros'] + [h['libro'] for h in held], published)
    # Ids que entran a la cuarentena (catálogo + apartados de noches anteriores), antes de que isolate saque altas.
    entering = {'libros': [{'id': i} for i in {b['id'] for b in data['libros']} | {h['libro']['id'] for h in held}]}
    clean, out = isolate(data, root, published, held, today=today, flagged=flagged, por_libro=por_libro)
    # isolate() puede devolver la versión publicada anterior de un libro vetado (vuelve sin pasar por las
    # reparaciones): el veto se aplica también a lo restaurado para que no siga en la web (Codex, #1719).
    repair_retire_vetados(clean['libros'], root, today)
    repair_restored(clean, out, published, root, today, flagged)
    LAST['alert'] = rate_alert(out, entering, published)
    if clean != original:  # mismo formato que el último escritor del catálogo (precios), sin reordenar claves
        catalogue_store.save(path, clean)
    if out or held_path.exists():
        write_if_changed(held_path, {'schema_version': 1, 'libros': out})
    drop_retired_pages(clean, root)
    for h in out:
        print(f"Cuarentena: {h['libro']['id']} — {h['motivo']}", flush=True)
    # Aprendizaje: lo apartado que ninguna regla de reparar_en_origen explica queda registrado como regla nueva.
    import reparar_en_origen
    reparar_en_origen.registrar_reglas_nuevas(root, out, today)
    return out


def report(root=ROOT):
    """Incidencias agrupadas por causa: cuarentena del catálogo + libros pendientes de datos en la ingesta."""
    groups = {}
    held_path = root / QUARANTINE
    for h in (json.loads(held_path.read_text(encoding='utf-8'))['libros'] if held_path.exists() else []):
        key = ('cuarentena', h.get('causa') or cause(h['motivo']))
        groups.setdefault(key, []).append(f"{h['libro'].get('isbn13', '')} {h['libro'].get('titulo', '')} (desde {h['desde']}, {h.get('intentos', 1)} intentos)")
    state_path = root / INTAKE_STATE
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'items': {}}
    for item in state.get('items', {}).values():
        if item.get('estado_ingesta') == 'pendiente_datos':
            key = ('ingesta', cause(item.get('motivo', '')))
            groups.setdefault(key, []).append(f"{item.get('isbn13') or item.get('fuente', '?')} (desde {item.get('primera_deteccion', '?')}, {item.get('intentos', 1)} intentos)")
    lines = []
    for (where, why), books in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        lines.append(f"[{where}] {len(books)} × {why}")
        lines += [f"    {b}" for b in books[:5]] + ([f"    … y {len(books) - 5} más"] if len(books) > 5 else [])
    import reparar_en_origen
    if nuevas := reparar_en_origen.informe_reglas_nuevas(root):
        lines.append(nuevas)
    return '\n'.join(lines) or 'Sin incidencias.'


if __name__ == '__main__':
    if '--report' in sys.argv[1:]:
        print(report())
    else:
        apply()
