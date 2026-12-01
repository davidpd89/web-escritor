#!/usr/bin/env python3
"""Servidor estático de QA: `python -m http.server` más las portadas del almacén.

Las portadas viven en el repo de portadas (data/reading-covers-store.json), no en el árbol. Un
servidor estático plano devuelve 404 para ellas y la QA de navegador mide páginas sin imágenes
(texto alternativo desbordado, CLS, etc.). Este servidor sirve el árbol igual que http.server y,
si una ruta /assets/reading-covers/<x> no está en disco pero sí en el almacén, entrega sus bytes
con el mismo origen (la CSP `img-src 'self'` de las páginas no se toca). Las descargas se guardan
en una caché temporal para no repetirlas.

Uso (mismos argumentos que http.server): qa_static_server.py [PUERTO] [--bind H] [--directory D]
"""
from __future__ import annotations

import argparse
import functools
import mimetypes
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_cover_store as cover_store  # noqa: E402

CACHE = Path(tempfile.gettempdir()) / 'qa-covers-store-cache'
_lock = threading.Lock()
_locks: dict[str, threading.Lock] = {}
mimetypes.add_type('image/webp', '.webp')
# Solo nombres planos de imagen: nada de rutas, «..» ni otros tipos (el servidor nunca sirve HTML del almacén).
STORE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.(webp|jpg|jpeg|png|avif)')
mimetypes.add_type('image/avif', '.avif')


# GitHub Pages responde 429/5xx cuando la QA pide cientos de portadas a la vez: eso no es una portada que falte.
REINTENTABLES = {429, 500, 502, 503, 504}
# Tope opcional de intentos por portada (QA_COVERS_MAX_INTENTOS); 0 = sin tope, manda el servicio.
MAX_INTENTOS = int(os.environ.get('QA_COVERS_MAX_INTENTOS', '0') or 0)


def _espera(error: Exception, intento: int) -> float:
    """Retry-After del servicio si lo da; si no, espera exponencial (1, 2, 4… hasta 60 s)."""
    headers = getattr(error, 'headers', None)
    valor = headers.get('Retry-After') if headers else None
    if valor:
        try:
            return max(0.0, float(valor))
        except ValueError:
            pass
    return float(min(60, 2 ** intento))


def _get(url: str, *, opener=urllib.request.urlopen, sleep=time.sleep) -> bytes:
    intento = 0
    while True:
        try:
            with opener(url, timeout=30) as response:  # noqa: S310 (URL https del manifiesto)
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in REINTENTABLES:
                raise
            fallo = error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            fallo = error
        intento += 1
        if MAX_INTENTOS and intento >= MAX_INTENTOS:
            raise fallo
        sleep(_espera(fallo, intento - 1))


def store_file(path: str, served: Path, root: Path = cover_store.ROOT, *, get=_get) -> Path | None:
    """Copia en caché de una portada del almacén que no está en `served`; None si no es del almacén.

    El manifiesto se lee del repo (`root`), no del directorio servido: un dist no lo lleva."""
    if not path.startswith(cover_store.LOGICAL_PREFIX):
        return None
    name = path[len(cover_store.LOGICAL_PREFIX):]
    if not STORE_NAME.fullmatch(name) or not cover_store.is_stored(path, root):
        return None
    if (served / 'assets/reading-covers' / name).is_file():
        return None
    cached = CACHE / name
    with _lock:
        name_lock = _locks.setdefault(name, threading.Lock())
    with name_lock:  # varios hilos con la misma portada: una sola descarga
        if not cached.is_file():
            content = cover_store.read_bytes(path, root, get=get)
            CACHE.mkdir(parents=True, exist_ok=True)
            tmp = cached.with_name(cached.name + f'.{threading.get_ident()}.part')
            tmp.write_bytes(content)
            tmp.replace(cached)
    return cached


def store_bytes(path: str, served: Path, root: Path = cover_store.ROOT, *, get=_get) -> bytes | None:
    found = store_file(path, served, root, get=get)
    return found.read_bytes() if found else None


class Handler(SimpleHTTPRequestHandler):
    """Sirve el directorio y, para las portadas del almacén, su copia en caché como un fichero más: la respuesta la
    escribe siempre SimpleHTTPRequestHandler (tipo por extensión de imagen, nunca contenido escrito a mano)."""

    def translate_path(self, path):
        try:
            found = store_file(unquote(urlsplit(path).path), Path(self.directory))
        except Exception as error:  # una portada que no baja es un 404, como antes
            self.log_message('almacén: %s (%s)', path, error)
            found = None
        return str(found) if found else super().translate_path(path)

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('port', nargs='?', type=int, default=8000)
    parser.add_argument('--bind', '-b', default='127.0.0.1')
    parser.add_argument('--directory', '-d', default='.')
    args = parser.parse_args(argv)
    handler = functools.partial(Handler, directory=str(Path(args.directory).resolve()))
    with ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f'Serving HTTP on {args.bind} port {args.port} (con almacén de portadas)', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
