"""Memoria de un carril de textos (reading-texts.py run) fase a fase, sin IA (26/12/2026).

    python scripts/medir_memoria_textos.py [--refrescos 2] [--salida RUTA.json]

Reproduce lo que hace un carril con el catálogo: catalogo_inicial de main, la cola (pending), un lote con afines,
la ficha intercalada de autor y de editorial (solo preparar) y refrescos del catálogo como si main lo hubiera cambiado.
Tras cada fase: memoria privada y tamaño de las cachés globales (getsizeof recursivo, cada objeto una vez).
La salida va a una carpeta temporal: no toca las colas ni las reservas de los carriles en marcha.
Carga el catálogo: un proceso a la vez y con más de 1 GB libre.
"""
import argparse
import gc
import importlib.util
import json
import sys
import tempfile
import time
import types
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def mb(x):
    return round(x / 2 ** 20)


def privado():
    m = psutil.Process().memory_info()
    return mb(getattr(m, 'private', m.rss)), mb(getattr(m, 'peak_pagefile', 0))


def profundo(o, vistos):
    """Bytes de `o` y de todo lo que cuelga de él que no esté ya en `vistos` (módulos, clases y funciones no se siguen)."""
    pila, total = [o], 0
    while pila:
        x = pila.pop()
        if id(x) in vistos or isinstance(x, (types.ModuleType, type, types.FunctionType, types.BuiltinFunctionType)):
            continue
        vistos.add(id(x))
        total += sys.getsizeof(x)
        if isinstance(x, dict):
            pila.extend(x.keys())
            pila.extend(x.values())
        elif isinstance(x, (list, tuple, set, frozenset)):
            pila.extend(x)
    return total


def cargar(nombre, rel):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


def globales(texts, data, vistos_base):
    """MB de cada global de los módulos que no comparte con el catálogo vivo (`vistos_base` = lo de `data`)."""
    out = {}
    mods = [('textos', texts), ('catalogo', texts.catalogue), *((n, m) for n, m in texts._AUTORES.items())]
    for nombre_mod, mod in mods:
        for k, v in list(vars(mod).items()):
            if k.startswith('__') or isinstance(v, (types.ModuleType, type, types.FunctionType)):
                continue
            n = profundo(v, set(vistos_base))
            if n >= 1 << 20:
                out[f'{nombre_mod}.{k}'] = mb(n)
    return out


def solo_trozos(store, n):
    """`from_git` con solo los n primeros trozos de libros (y todas las categorías): la misma cuenta a escala, para medir
    con poca memoria libre. Los libros siguen el orden del catálogo."""
    def from_git(root, ref, quitar=(), campos=None):
        def leer(rel):
            return store.subprocess.run(['git', 'show', f'{ref}:{store.SHARDS}/{rel}'], cwd=root, capture_output=True,
                                        check=True).stdout.decode('utf-8')
        meta = json.loads(leer(store.META))
        info = meta.pop('troceado')
        listado = store.subprocess.run(['git', 'ls-tree', '-z', '--name-only', f'{ref}:{store.SHARDS}/{store.BOOKS}'],
                                       cwd=root, capture_output=True, check=True).stdout
        nombres = sorted(x.decode('utf-8') for x in listado.split(b'\0') if x)[:n]
        libros = {}
        for nombre in nombres:
            for b in json.loads(leer(f'{store.BOOKS}/{nombre}')):
                for k in quitar:
                    b.pop(k, None)
                libros[b['id']] = b
        data = {}
        for k in info['claves']:
            if k == 'libros':
                data[k] = [libros[i] for i in info['orden'] if i in libros]
            elif k == 'libro_categorias':
                data[k] = json.loads(leer(store.RELATIONS))
            else:
                data[k] = meta[k]
        return data
    store.from_git = from_git


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--refrescos', type=int, default=2)
    p.add_argument('--trozos', type=int, help='solo los N primeros de los 64 trozos de libros (con poca memoria libre)')
    p.add_argument('--salida')
    a = p.parse_args(argv)
    if psutil.virtual_memory().available < (1 << 30 if a.trozos is None else 400 << 20):
        sys.exit('Poca memoria libre: no se mide ahora')
    texts = cargar('reading_texts', 'scripts/reading-texts.py')
    if a.trozos:
        solo_trozos(texts.catalogue_store, a.trozos)
    fases = []

    def fase(nombre, data, t0):
        gc.collect()
        priv, pico = privado()
        vistos = set()
        catalogo = profundo(data, vistos)
        fila = {'fase': nombre, 'segundos': round(time.time() - t0, 1), 'privado_mb': priv, 'pico_mb': pico,
                'catalogo_vivo_mb': mb(catalogo), 'globales_mb': globales(texts, data, vistos),
                'libre_mb': mb(psutil.virtual_memory().available)}
        fases.append(fila)
        print(json.dumps(fila, ensure_ascii=False), flush=True)
        if fila['libre_mb'] < 500:
            sys.exit('Menos de 500 MB libres: se para la medida (el lector y los carriles van primero)')

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'reading-texts' / 'out'
        out.mkdir(parents=True)
        t0 = time.time()
        fase('importado', {}, t0)
        data, seen = texts.catalogo_inicial(True)
        fase('catalogo_inicial', data, t0)
        state = {}
        for vuelta in range(a.refrescos + 1):
            t0 = time.time()
            cola = texts.pending(data, out=out, state=state)
            fase(f'pending_{vuelta}', data, t0)
            t0 = time.time()
            lote = cola[:12]
            vivos = {b['id'] for b in texts.pending(data, out=out, state=state, only={b['id'] for b in lote})}
            payloads = [texts.payload(data, b) for b in lote if b['id'] in vivos]
            texts.worn_section(renovar=True)
            fase(f'lote_{vuelta}', data, t0)
            fases[-1]['payloads'] = len(payloads)
            t0 = time.time()
            for turno in (1, 2):
                texts._INTERCALADAS['n'] = turno - 1
                texts.preparar_intercalada(out, data)
            fase(f'intercaladas_{vuelta}', data, t0)
            texts._PREPARADAS.clear()
            if vuelta < a.refrescos:
                t0 = time.time()
                del cola, lote, payloads  # como el carril: el lote ya se guardó
                # Como si la carga hubiera cambiado main: el id visto es otro, el catálogo se vuelve a leer.
                data, seen = texts.refreshed_catalogue(data, f'otro-{vuelta}')
                fase(f'refresco_{vuelta + 1}', data, t0)
    if a.salida:
        Path(a.salida).write_text(json.dumps(fases, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
