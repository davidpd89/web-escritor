"""Catálogo de lecturas troceado: un solo punto para leerlo y escribirlo.

`data/reading-catalogue.json` era un único JSON que crecía ~3 MB por lote de 900 libros (48,6 MB el 1/12/2026).
GitHub rechaza un fichero de 100 MB, así que una noche cualquiera el push de la carga habría fallado sin arreglo
posible desde la propia carga. Ahora el catálogo vive en `data/reading-catalogue/`:

- `meta.json`: todo lo que no es libro (categorías, versión) más `troceado`: orden de los libros y de las claves.
- `libro-categorias.json`: la tabla de relaciones (crece ~0,15 MB por lote: años de margen).
- `libros/NN.json`: los libros repartidos en 64 trozos por un hash estable de su id. Un libro siempre cae en el
  mismo trozo, así que un cambio toca un fichero pequeño y dos ramas que tocan libros distintos no chocan.

Nadie lee el formato a mano: `load`, `save`, `from_git` y `exists` aceptan la ruta lógica de siempre
(`<raíz>/data/reading-catalogue.json`) y funcionan con las dos formas. Si existe el fichero único se lee y se escribe
ese (fixtures de tests, puntos de control anteriores al troceo); si no, la carpeta. Si conviven, el fichero único
es la escritura más reciente (lo dejó código o una rama anteriores al troceo): se lee él y `save` lo convierte.
"""
import contextlib
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

LEGACY = 'data/reading-catalogue.json'
SHARDS = 'data/reading-catalogue'
# Para `git diff/add/log -- …`: cubre las dos formas (una ruta que no existe en git diff no es error).
PATHSPECS = (LEGACY, SHARDS)
META = 'meta.json'
RELATIONS = 'libro-categorias.json'
BOOKS = 'libros'
SHARD_COUNT = 64
FORMAT = 'troceado-v1'
# 22/12: cuatro carriles de textos rearrancaron a la vez y cargaron el catálogo a la vez (~1 GB de pico cada uno): la
# RAM se agotó, el equipo paginó y los dos lectores de Amazon pararon más de media hora. Las cargas de todos los
# procesos del equipo pasan de una en una por este candado; el pico de una carga es breve y no se suma a otro.
CANDADO = Path(tempfile.gettempdir()) / 'web-escritor-carga-catalogo.lock'
CANDADO_ESPERA_S = 900  # quien espere más carga igual: un candado huérfano nunca bloquea un bucle


@contextlib.contextmanager
def candado(espera=CANDADO_ESPERA_S):
    """Una sola carga de catálogo a la vez en el equipo (Windows, donde conviven los bucles locales)."""
    try:
        import msvcrt
    except ImportError:  # Linux (CI): un proceso por runner, nada que repartir
        yield
        return
    fd = os.open(str(CANDADO), os.O_RDWR | os.O_CREAT)
    tomado, limite = False, time.monotonic() + espera
    try:
        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                tomado = True
                break
            except OSError:
                if time.monotonic() >= limite:
                    break
                time.sleep(1)
        yield
    finally:
        if tomado:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)


def shard_dir(path):
    """Carpeta de trozos que corresponde a la ruta lógica del catálogo (o a la propia carpeta)."""
    path = Path(path)
    return path.with_suffix('') if path.suffix == '.json' else path


def logical(root):
    return Path(root) / LEGACY


def shard_name(book_id):
    digest = hashlib.sha1(str(book_id).encode('utf-8'), usedforsecurity=False).hexdigest()  # reparto, no seguridad
    return f'{int(digest[:8], 16) % SHARD_COUNT:02d}.json'


def dumps(value):
    # Forma canonica unica: claves siempre ordenadas, escriba quien escriba (diffs de datos minimos).
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def is_sharded(path):
    return (shard_dir(path) / META).is_file()


def exists(path):
    return Path(path).is_file() or is_sharded(path)


def split(data):
    """{ruta relativa a la carpeta: texto} con el catálogo troceado."""
    if not isinstance(data, dict) or not isinstance(data.get('libros'), list):
        raise ValueError('El catálogo no tiene lista de libros')
    order, shards = [], {}
    for book in data['libros']:
        book_id = book.get('id') if isinstance(book, dict) else None
        if not isinstance(book_id, str) or not book_id:
            raise ValueError('Libro sin id: el catálogo troceado no sabría dónde guardarlo')
        order.append(book_id)
        shards.setdefault(shard_name(book_id), []).append(book)
    if len(set(order)) != len(order):
        dup = sorted({i for i in order if order.count(i) > 1})[:5]
        raise ValueError('Ids de libro repetidos en el catálogo: ' + ', '.join(dup))
    meta = {k: v for k, v in data.items() if k not in ('libros', 'libro_categorias')}
    if 'troceado' in meta:
        raise ValueError('«troceado» es una clave reservada del catálogo')
    meta['troceado'] = {'formato': FORMAT, 'claves': list(data), 'orden': order}
    files = {META: dumps(meta)}
    if 'libro_categorias' in data:
        files[RELATIONS] = dumps(data['libro_categorias'])
    for name, books in shards.items():
        files[f'{BOOKS}/{name}'] = dumps(books)
    return files


def join(read, names, quitar=(), campos=None):
    """Rearma el catálogo. `read(rel)` devuelve el texto de un fichero; `names`, los trozos de `libros/`.
    `quitar`: campos de libro que el llamador no usa; se sueltan trozo a trozo y no llegan a sumar al pico.
    `campos`: lo contrario, los únicos campos de libro que se quedan, y sin `libro_categorias`; para un proceso que solo
    hace colas con unos pocos (el lector de Amazon, 26/12/2026: 19 de 66 campos, menos de la mitad de memoria)."""
    campos = None if campos is None else frozenset(campos) | {'id'}
    meta = json.loads(read(META))
    info = meta.pop('troceado', None)
    if not isinstance(info, dict) or info.get('formato') != FORMAT:
        raise ValueError('meta.json del catálogo sin formato troceado conocido')
    books = {}
    for name in sorted(names):
        for book in json.loads(read(f'{BOOKS}/{name}')):
            for k in quitar:
                book.pop(k, None)
            if campos is not None:
                book = {k: v for k, v in book.items() if k in campos}
            if book['id'] in books:
                raise ValueError(f'Libro {book["id"]} repetido entre trozos del catálogo')
            if shard_name(book['id']) != name:
                raise ValueError(f'Libro {book["id"]} en un trozo que no es el suyo ({name})')
            books[book['id']] = book
    order = info['orden']
    missing = [i for i in order if i not in books]
    extra = sorted(set(books) - set(order))
    if missing or extra or len(set(order)) != len(order):
        # Típico de una fusión a medias: nunca se devuelve un catálogo al que le faltan o sobran libros.
        raise ValueError('Catálogo troceado incoherente: faltan ' + ', '.join(missing[:5]) + ' / sobran ' + ', '.join(extra[:5]))
    data = {}
    for key in info['claves']:
        if key == 'libros':
            data[key] = [books[i] for i in order]
        elif key == 'libro_categorias':
            if campos is None:
                data[key] = json.loads(read(RELATIONS))
        else:
            data[key] = meta[key]
    return data


def allowed_roots():
    """Dónde puede estar un catálogo: el repo y las carpetas temporales (tests, base de la PR en RUNNER_TEMP)."""
    # GITHUB_WORKSPACE: regenerar-pr ejecuta una copia de este módulo desde RUNNER_TEMP sobre el checkout de la rama.
    roots = [Path(__file__).resolve().parents[1], tempfile.gettempdir(), os.environ.get('RUNNER_TEMP', ''),
             os.environ.get('GITHUB_WORKSPACE', '')]
    return [os.path.realpath(r) for r in roots if r]


def load(path, quitar=()):
    with candado():
        return _load(path, quitar)


def _soltar(data, quitar):
    for book in data.get('libros') or () if quitar else ():
        for k in quitar:
            book.pop(k, None)
    return data


def _load(path, quitar):
    real = os.path.realpath(path)  # Sonar S8707: la ruta llega desde la línea de órdenes
    if not any(real == root or real.startswith(root.rstrip(os.sep) + os.sep) for root in allowed_roots()):
        raise ValueError(f'Catálogo fuera del repo y de las carpetas temporales: {path}')
    if os.path.isfile(real):
        # Con las dos formas gana el fichero único a propósito: solo lo escribe código anterior al troceado (un bucle
        # local en un commit viejo), así que es lo más reciente; el siguiente save() lo pasa a trozos y lo borra.
        with open(real, encoding='utf-8') as fh:
            return _soltar(json.load(fh), quitar)
    folder = shard_dir(Path(real))
    if not (folder / META).is_file():
        raise FileNotFoundError(str(path))
    names = [p.name for p in (folder / BOOKS).glob('*.json')] if (folder / BOOKS).is_dir() else []
    return join(lambda rel: (folder / rel).read_text(encoding='utf-8'), names, quitar)


def _solo_fuera_de_contratos(target):
    """Los contratos corren con CONTRATO_ACTUAL: si uno escribe en el catálogo del repo, falla él y con su nombre. Antes
    solo se veía al final del trozo («Un test escribió en los datos») y había que buscarlo entre 770 (24/12/2026)."""
    contrato = os.environ.get('CONTRATO_ACTUAL')
    if contrato and Path(target).resolve().is_relative_to(Path(__file__).resolve().parents[1] / 'data'):
        raise RuntimeError(f'{contrato} escribe en los datos del repositorio ({Path(target).name}): usa un directorio temporal')


def _write(target, text):
    _solo_fuera_de_contratos(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f'{target.name}.{os.getpid()}.tmp')  # único por proceso: dos escritores no se pisan
    tmp.write_text(text, encoding='utf-8', newline='\n')
    os.replace(tmp, target)


def save(path, data):
    """Escribe el catálogo en la forma que tenga el árbol. Devuelve True si cambió algún fichero.

    Las claves salen siempre ordenadas (ver `dumps`): no hay parametro para elegirlo."""
    path = Path(path)
    folder = shard_dir(path)
    if not (folder / META).is_file():
        text = dumps(data)
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            return False
        _write(path, text)
        return True
    files = split(data)
    changed = False
    # meta.json (orden y claves) al final: si el proceso muere antes, el manifiesto viejo sigue describiendo los trozos.
    for rel, text in sorted(files.items(), key=lambda item: item[0] == META):
        target = folder / rel
        if not target.is_file() or target.read_text(encoding='utf-8') != text:
            _write(target, text)
            changed = True
    stale = [p for p in (folder / BOOKS).glob('*.json') if f'{BOOKS}/{p.name}' not in files]
    if RELATIONS not in files and (folder / RELATIONS).is_file():
        stale.append(folder / RELATIONS)
    for target in stale:
        target.unlink()
        changed = True
    if path.is_file():
        path.unlink()
        changed = True
    return changed


def snapshot(path):
    """Bytes de cada fichero del catálogo (único o troceado), para devolverlo después exactamente como estaba."""
    path = Path(path)
    files = [path] if path.is_file() else []
    folder = shard_dir(path)
    if folder.is_dir():
        files += [p for p in folder.rglob('*') if p.is_file()]
    return {f: f.read_bytes() for f in files}


def restore(path, snap):
    """Devuelve el catálogo a una foto de snapshot(): reescribe sus ficheros y borra los que no estaban."""
    path = Path(path)
    actuales = set(snapshot(path))
    for target in actuales - set(snap):
        target.unlink()
    for target, data in snap.items():
        if not target.is_file() or target.read_bytes() != data:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def convert(path):
    """Pasa un catálogo de fichero único a carpeta (una sola vez por repositorio)."""
    path = Path(path)
    data = json.loads(path.read_text(encoding='utf-8'))
    folder = shard_dir(path)
    folder.mkdir(parents=True, exist_ok=True)
    _write(folder / META, dumps({'troceado': {'formato': FORMAT, 'claves': [], 'orden': []}}))
    save(path, data)
    if load(path) != data:
        raise RuntimeError('La conversión no conserva el catálogo')
    return data


def from_git(root, ref, quitar=(), campos=None):
    """Catálogo de una revisión en cualquiera de las dos formas, o None si esa revisión no lo tiene. `quitar` y
    `campos`, como en `join`."""
    with candado():
        return _from_git(Path(root), ref, quitar, campos)


def _solo_campos(data, campos):
    if campos is None:
        return data
    campos = frozenset(campos) | {'id'}
    data.pop('libro_categorias', None)
    data['libros'] = [{k: v for k, v in b.items() if k in campos} for b in data.get('libros') or []]
    return data


def _from_git(root, ref, quitar, campos=None):
    shown = subprocess.run(['git', 'show', f'{ref}:{LEGACY}'], cwd=root, capture_output=True)
    if shown.returncode == 0:
        return _solo_campos(_soltar(json.loads(shown.stdout), quitar), campos)
    listed = subprocess.run(['git', 'ls-tree', '-r', '-z', '--name-only', ref, '--', SHARDS + '/'],
                            cwd=root, capture_output=True)
    rels = [n.decode('utf-8')[len(SHARDS) + 1:] for n in listed.stdout.split(b'\0') if n] if listed.returncode == 0 else []
    if META not in rels:
        return None
    request = ''.join(f'{ref}:{SHARDS}/{rel}\n' for rel in rels).encode('utf-8')
    out = subprocess.run(['git', 'cat-file', '--batch'], cwd=root, input=request, capture_output=True, check=True).stdout
    blobs, pos = {}, 0
    for rel in rels:
        end = out.index(b'\n', pos)
        header = out[pos:end].split()
        if len(header) != 3 or header[1] != b'blob':
            raise ValueError(f'Trozo del catálogo ilegible en {ref}: {rel}')
        size = int(header[2])
        blobs[rel] = (end + 1, size)  # se decodifica al leerlo: nunca están todos los trozos en texto a la vez
        pos = end + 1 + size + 1
    names = [rel[len(BOOKS) + 1:] for rel in rels if rel.startswith(BOOKS + '/')]

    def read(rel):
        start, size = blobs[rel]
        return out[start:start + size].decode('utf-8')
    return join(read, names, quitar, campos)


def tracked_files(root):
    """Ficheros del catálogo presentes en el árbol (rutas relativas a la raíz), para listas de publicación."""
    root = Path(root)
    if (root / LEGACY).is_file():
        return [LEGACY]
    folder = root / SHARDS
    return sorted(p.relative_to(root).as_posix() for p in folder.rglob('*.json')) if folder.is_dir() else []


def add_pathspecs(root):
    """Rutas que `git add -A` acepta sin error: las existentes y el fichero único si git aún lo sigue (borrado)."""
    root = Path(root)
    specs = [s for s in PATHSPECS if (root / s).exists()]
    if LEGACY not in specs:
        tracked = subprocess.run(['git', 'ls-files', '--error-unmatch', LEGACY], cwd=root, capture_output=True)
        if tracked.returncode == 0:
            specs.append(LEGACY)
    return specs


def largest_file_bytes(path):
    """Tamaño del mayor fichero del catálogo: lo que GitHub limita (100 MB por fichero), no el total."""
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    folder = shard_dir(path)
    return max((p.stat().st_size for p in folder.rglob('*.json')), default=0) if folder.is_dir() else 0


def ids(data):
    return {book['id'] for book in data['libros']}
