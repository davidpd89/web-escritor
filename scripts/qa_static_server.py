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
import datetime
import email.utils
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
import rutas_publicas  # noqa: E402

# La caché sobrevive entre runs con .github/actions/portadas-qa (QA_COVERS_CACHE): las portadas son de solo añadir y
# con nombre versionado, así que una copia vieja nunca es incorrecta y cada run solo baja las que faltan.
CACHE = Path(os.environ.get('QA_COVERS_CACHE') or Path(tempfile.gettempdir()) / 'qa-covers-store-cache')
_lock = threading.Lock()
_por_nombre: dict[str, threading.Lock] = {}
# 02/12/2026: GitHub Pages devolvía 429 a miles de portadas pedidas en paralelo por la QA de navegador; el servidor
# lo convertía en 404 y la QA fallaba por errores de consola y portadas sin decodificar. Ahora se espera lo que pide
# el servicio (Retry-After) o una espera creciente, sin tope propio de peticiones; solo un plazo total por portada
# (QA_COVERS_PLAZO segundos, 0 = sin plazo) para que un almacén caído no cuelgue el run.
REINTENTABLES = {429, 500, 502, 503, 504}
PLAZO = float(os.environ.get('QA_COVERS_PLAZO', '300'))
mimetypes.add_type('image/webp', '.webp')
# Solo nombres planos de imagen: nada de rutas, «..» ni otros tipos (el servidor nunca sirve HTML del almacén).
STORE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.(webp|jpg|jpeg|png|avif)')
mimetypes.add_type('image/avif', '.avif')


def _espera(error: Exception, intento: int) -> float:
    retry_after = getattr(error, 'headers', None) and error.headers.get('Retry-After')
    if retry_after and retry_after.strip().isdigit():
        return float(retry_after)
    if retry_after:  # también admite la forma de fecha HTTP (RFC 9110)
        try:
            fecha = email.utils.parsedate_to_datetime(retry_after)
            return max(0.0, (fecha - datetime.datetime.now(datetime.timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            pass
    return float(min(2 ** intento, 60))


def _get(url: str, *, abrir=urllib.request.urlopen, dormir=time.sleep, reloj=time.monotonic, plazo: float | None = None) -> bytes:
    plazo = PLAZO if plazo is None else plazo
    inicio, intento = reloj(), 0
    while True:
        try:
            # El plazo es total: cada intento solo puede bloquear lo que queda de él (sin plazo, 30 s por intento).
            restante = plazo - (reloj() - inicio) if plazo else 30
            if restante <= 0:
                raise TimeoutError(f'plazo de {plazo} s agotado para {url}')
            with abrir(url, timeout=min(30, restante)) as response:  # noqa: S310 (URL https del manifiesto)
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in REINTENTABLES:
                raise
            fallo = error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            fallo = error
        espera = _espera(fallo, intento)
        if plazo and reloj() - inicio + espera > plazo:
            raise fallo
        dormir(espera)
        intento += 1


def _clones() -> list[Path]:
    """Directorios con los almacenes clonados (QA_COVERS_DIRS, separados por os.pathsep); vacío si no hay."""
    return [Path(p) for p in os.environ.get('QA_COVERS_DIRS', '').split(os.pathsep) if p.strip()]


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
    for clon in _clones():  # copias de los almacenes (scripts/qa_portadas_clonar.py): sin red ni 429
        if (clon / name).is_file():
            return clon / name
    cached = CACHE / name
    if cached.is_file():
        return cached
    with _lock:
        candado = _por_nombre.setdefault(name, threading.Lock())
    with candado:  # una sola descarga por portada aunque la pidan varias páginas a la vez
        if not cached.is_file():
            content = cover_store.read_bytes(path, root, get=get)
            CACHE.mkdir(parents=True, exist_ok=True)
            tmp = cached.with_name(cached.name + f'.{threading.get_ident()}.part')
            tmp.write_bytes(content)
            os.replace(tmp, cached)  # nunca queda a medias en la caché que se guarda entre runs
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
        if found:
            return str(found)
        local = super().translate_path(path)
        encima = os.environ.get('QA_ENCIMA')  # copia minificada de los JS/CSS (scripts/minificar_assets.py --copia)
        if encima:
            tapa = Path(encima) / Path(local).relative_to(self.directory)
            if tapa.is_file():
                return str(tapa)
        if not Path(local).exists():
            # URL pública sin `.html` (`/autor` → `autor.html`), como la sirve Workers: mismo resolutor que los
            # verificadores, para que la QA local no dé 404 en rutas que en producción existen.
            limpio = rutas_publicas.fichero_de_ruta(Path(self.directory), unquote(urlsplit(path).path))
            if limpio.is_file():
                return str(limpio)
        return local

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
    # La cola de espera por defecto es de 5 conexiones: una página con muchos ficheros recibía «conexión rechazada» y la
    # prueba salía en rojo sin que la página tuviera nada malo (27/12).
    ThreadingHTTPServer.request_queue_size = 128
    with ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f'Serving HTTP on {args.bind} port {args.port} (con almacén de portadas)', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
