#!/usr/bin/env python3
"""Lector único del sitemap del sitio (02/12/2026).

`sitemap.xml` es un índice (`<sitemapindex>`) que apunta a sitemaps hijos `sitemap-<grupo>.xml`, porque el protocolo
limita cada fichero a 50.000 URLs y 50 MB y el catálogo crece cada noche (18.656 URLs el 02/12/2026). Nadie debe
parsear `sitemap.xml` por su cuenta: lo que buscaba `<url>` en él dejaría de ver todas las URLs en cuanto pasó a
índice. Este módulo resuelve el índice y devuelve las URLs; acepta también un `<urlset>` plano (fixtures, copias
antiguas, sitemaps de terceros).

El contrato `tests/test_sitemap_lector_unico.py` impide parsear `sitemap.xml` fuera de aquí y de `qa/sitemap-urls.mjs`.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

NS = 'http://www.sitemaps.org/schemas/sitemap/0.9'  # NOSONAR: identificador de espacio de nombres XML, no se descarga
DOMAIN = 'https://davidportodiaz.com'
INDEX_NAME = 'sitemap.xml'
# Hijos del índice: sitemap-<grupo>.xml en la raíz del sitio. Lo usan también las listas de publicación.
CHILD_NAME = re.compile(r'^sitemap-[a-z0-9]+(?:-[a-z0-9]+)*\.xml$')
ROOT = Path(__file__).resolve().parents[1]


def is_sitemap_file(rel_path: str) -> bool:
    """`sitemap.xml` o uno de sus hijos, como ruta relativa a la raíz del sitio."""
    return rel_path == INDEX_NAME or bool(CHILD_NAME.fullmatch(rel_path))


def child_files(root: Path = ROOT) -> list[Path]:
    """Ficheros hijo presentes en `root` (aunque el índice ya no los nombre)."""
    return sorted(p for p in root.glob('sitemap-*.xml') if CHILD_NAME.fullmatch(p.name))


def _entries(text: str) -> tuple[str, list[tuple[str, str | None]]]:
    root = ET.fromstring(text)
    tag = root.tag.rsplit('}', 1)[-1]
    item = 'sitemap' if tag == 'sitemapindex' else 'url'
    out = []
    for node in root.iter():
        if node.tag.rsplit('}', 1)[-1] != item:
            continue
        loc = lastmod = None
        for child in node:
            name = child.tag.rsplit('}', 1)[-1]
            if name == 'loc' and child.text:
                loc = child.text.strip()
            elif name == 'lastmod' and child.text:
                lastmod = child.text.strip()
        if loc:
            out.append((loc, lastmod))
    return tag, out


def _sin_repetidas(entries, urls: dict, origen: str) -> None:
    """Añade a `urls` sin colapsar repetidas: una URL dos veces en el sitemap publicado es un fallo que los chequeos de
    unicidad deben ver (revisión de Codex en #1716), no algo que el dict esconda."""
    for loc, lastmod in entries:
        if loc in urls:
            raise ValueError(f'URL repetida en el sitemap ({origen}): {loc}')
        urls[loc] = lastmod


def parse(text: str, load_child: Callable[[str], str] | None = None) -> dict[str, str | None]:
    """URLs (con su lastmod) de un sitemap. Si es un índice, `load_child(loc)` devuelve el texto de cada hijo.
    Sin `load_child`, un índice es un error: devolver solo los hijos haría creer que el sitio tiene 10 URLs."""
    tag, entries = _entries(text)
    if tag == 'urlset':
        urls: dict[str, str | None] = {}
        _sin_repetidas(entries, urls, 'urlset')
        return urls
    if tag != 'sitemapindex':
        raise ValueError(f'sitemap con raíz <{tag}>: se esperaba <urlset> o <sitemapindex>')
    if load_child is None:
        raise ValueError('sitemap índice sin cargador de hijos')
    urls = {}
    for loc, _ in entries:
        child_tag, child = _entries(load_child(loc))
        if child_tag != 'urlset':
            raise ValueError(f'{loc}: un hijo del índice debe ser <urlset>, no <{child_tag}>')
        _sin_repetidas(child, urls, loc)
    return urls


def local_child_path(loc: str, root: Path = ROOT) -> Path:
    """Fichero local de un hijo del índice. Solo hijos de la raíz del propio sitio: nada de rutas arbitrarias."""
    name = urlsplit(loc).path.lstrip('/')
    if not CHILD_NAME.fullmatch(name):
        raise ValueError(f'hijo de sitemap no válido: {loc}')
    return root / name


def read(root: Path = ROOT, name: str = INDEX_NAME) -> dict[str, str | None]:
    """URLs del sitemap local de `root` (siguiendo el índice)."""
    text = (root / name).read_text(encoding='utf-8')
    return parse(text, lambda loc: local_child_path(loc, root).read_text(encoding='utf-8'))


def locs(root: Path = ROOT, name: str = INDEX_NAME) -> list[str]:
    """Lista de URLs en el orden del sitemap."""
    return list(read(root, name))


def paths(root: Path = ROOT, name: str = INDEX_NAME) -> list[str]:
    """Rutas (`/x/`) de las URLs del propio dominio."""
    return [urlsplit(loc).path or '/' for loc in read(root, name) if loc.startswith(DOMAIN)]


def fetch(url: str, get: Callable[[str], str]) -> dict[str, str | None]:
    """URLs de un sitemap remoto; `get(url)` devuelve el texto. Sigue el índice con el mismo `get`."""
    return parse(get(url), get)


def all_files(root: Path = ROOT) -> list[Path]:
    """El índice y los hijos que nombra, para quien publique o compare ficheros."""
    index = root / INDEX_NAME
    if not index.is_file():
        return []
    tag, entries = _entries(index.read_text(encoding='utf-8'))
    if tag != 'sitemapindex':
        return [index]
    return [index, *(local_child_path(loc, root) for loc, _ in entries)]
