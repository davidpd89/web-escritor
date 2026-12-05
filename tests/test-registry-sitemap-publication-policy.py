#!/usr/bin/env python3
"""Integración entre el registro editorial y el sitemap publicado."""
import json
import sys
import os as _he_os, sys as _he_sys
_he_sys.path.insert(0, _he_os.path.join(_he_os.path.dirname(_he_os.path.abspath(__file__)), '..', 'scripts'))
from html_eventos import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://davidportodiaz.com'

class Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.canonical = None
        self.noindex = False
        self.head = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'head':
            self.head = True
        elif tag == 'body':
            self.head = False
        if not self.head:
            return
        if tag == 'link' and 'canonical' in a.get('rel', '').lower().split():
            self.canonical = a.get('href')
        if tag == 'meta' and a.get('name', '').lower() == 'robots':
            self.noindex |= 'noindex' in [x.strip().lower() for x in a.get('content', '').split(',')]

registry = json.loads((ROOT / 'data/content-registry.json').read_text(encoding='utf-8'))
defaults = registry.get('defaults', {})
urls = set(sitemap_urls.locs(ROOT))
errors = []
checked = 0
for entry in registry['entries']:
    # Los fragmentos editoriales no son páginas HTML independientes.
    # Su exclusión no determina la publicación del documento contenedor.
    if '#' in entry.get('url', ''):
        continue
    source = entry.get('sourceFile', '')
    if not source.endswith('.html'):
        continue
    path = ROOT / source
    if not path.is_file():
        continue
    head = Head()
    head.feed(path.read_text(encoding='utf-8'))
    if not head.canonical or not head.canonical.startswith(ORIGIN + '/'):
        continue
    status = entry.get('status', defaults.get('status', 'public'))
    enabled = entry.get('sitemap', defaults.get('sitemap', True))
    if status != 'public':
        continue
    checked += 1
    actual = head.canonical in urls
    expected = bool(enabled) and not head.noindex
    if actual != expected:
        errors.append(f"{source}: registro sitemap={enabled!r}, noindex={head.noindex}, canonical={head.canonical!r}, presente={actual}")
assert checked > 0, 'No se comprobaron páginas HTML públicas del registro'
if errors:
    sys.exit('POLÍTICA REGISTRO/SITEMAP:\n' + '\n'.join(errors))
print(f'OK: {checked} páginas públicas contrastadas con sitemap.xml')
