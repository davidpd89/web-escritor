"""Correspondencia única entre ficheros del sitio y URLs públicas (06/12/2026).

Desde el paso a Cloudflare Workers (#1825, `html_handling: auto-trailing-slash`) `autor.html` se publica en `/autor`
y `/autor.html` responde 307 hacia ella. Las canónicas, og:url, JSON-LD y el sitemap apuntaban a la URL con `.html`,
es decir, a una redirección: Search Console las trata como «Página con redirección» y no las indexa.

Cada verificador resolvía la URL a fichero por su cuenta (`ROOT / ruta.lstrip('/')`), así que ninguno aceptaba
`/autor`. Todo el que pase de fichero a URL o de URL a fichero usa este módulo.
"""
from __future__ import annotations

from pathlib import Path

DOMINIO = 'https://davidportodiaz.com'

# Únicas páginas cuya URL pública conserva `.html` (no indexables): el service worker precarga /offline.html (un 30x
# rompe la PWA offline, #1855), el widget carga /asistente/embed.html en un iframe y /404.html es la página de error.
CON_EXTENSION = frozenset({'offline', 'asistente/embed', '404'})


def ruta_de_fichero(rel: str) -> str:
    """`index.html` → `/`; `a/index.html` → `/a/`; `autor.html` → `/autor`; el resto, tal cual."""
    rel = rel.replace('\\', '/').lstrip('/')
    if rel == 'index.html':
        return '/'
    if rel.endswith('/index.html'):
        return '/' + rel[:-len('index.html')]
    if rel.endswith('.html'):
        return '/' + rel[:-len('.html')]
    return '/' + rel


def fichero_de_ruta(root: Path, ruta: str) -> Path:
    """Fichero que sirve `ruta` (sin consulta ni fragmento), como lo resuelve Workers."""
    ruta = ruta.split('?', 1)[0].split('#', 1)[0]
    rel = ruta.lstrip('/')
    if not rel:
        return root / 'index.html'
    if ruta.endswith('/'):
        return root / rel / 'index.html'
    directo = root / rel
    if '.' in rel.rsplit('/', 1)[-1] or directo.exists():
        return directo
    return root / (rel + '.html')
