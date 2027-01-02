#!/usr/bin/env python3
"""Auditoría de las fichas de autor (/recomendaciones/autores/<slug>/): datos, páginas generadas y producción.

Mide por clase de fallo (no ficha a ficha) y saca cifras:

- Datos (siempre): autores con libros y sin ficha, fichas sin libros, grafías de una misma persona repartidas
  (clave plegada igual: tildes, mayúsculas, signos), firmas sin normalizar, fichas con la misma clave, bio propia,
  foto con licencia, ediciones repetidas de una obra dentro de un autor, sagas fuera de orden.
- Páginas generadas (si existen en `recomendaciones/autores/`) o remotas (`--base https://…`, con UA de navegador:
  Cloudflare da 403 al de por defecto): title único, description, canonical, un solo h1, JSON-LD Person con
  sameAs https, libros del autor enlazados y ajenos colados, relacionados que existen y no son él mismo,
  enlaces internos rotos, orden de libros (más reciente primero).

Uso:
    python scripts/auditar_fichas_autor.py [--base URL] [--muestra N] [--json salida.json]
Sale con 1 si queda algún fallo estructural (los de «avisos» no cuentan).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_intake_core import _fold, canonical_authors, split_authors  # noqa: E402
from reading_intake_pipeline import COLLECTIVE_AUTHORS, MIN_BOOKS_NEW_AUTHOR, NOT_A_PERSON  # noqa: E402

AUTHORS_PREFIX = '/recomendaciones/autores/'
SITE = 'https://davidportodiaz.com'  # el de build-reading-catalogue.py (SITE)
NOT_AUTHOR_PAGES = {'pagina', 'creditos-fotos', ''}  # el índice, su paginación y los créditos de fotos
BROWSER_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
              'Chrome/126.0 Safari/537.36')


# ---------------------------------------------------------------- datos

def audit_data(catalogue, authors):
    """Cifras y listas de fallos de los datos que alimentan las fichas."""
    books = [b for b in catalogue['libros'] if b['estado'] == 'publicado']
    names = {a['nombre']: a for a in authors}
    by_author: dict[str, list] = defaultdict(list)
    for b in books:
        for n in dict.fromkeys(b['autores']):
            by_author[n].append(b)
    out: dict = {'libros_publicados': len(books), 'fichas': len(authors), 'autores_con_libros': len(by_author)}
    person = lambda n: n not in COLLECTIVE_AUTHORS and not NOT_A_PERSON.search(n)  # noqa: E731
    out['sin_ficha_elegibles'] = sorted(n for n, bs in by_author.items()
                                        if n not in names and len(bs) >= MIN_BOOKS_NEW_AUTHOR and person(n))
    out['fichas_sin_libros'] = sorted(n for n in names if n not in by_author)
    folded: dict[str, set] = defaultdict(set)
    for n in by_author:
        folded[_fold(n)].add(n)
    out['grafias_repartidas'] = sorted(sorted(v) for v in folded.values() if len(v) > 1)
    ficha_keys: dict[str, set] = defaultdict(set)
    for n in names:
        ficha_keys[_fold(n)].add(n)
    out['fichas_duplicadas'] = sorted(sorted(v) for v in ficha_keys.values() if len(v) > 1)
    out['firmas_sin_normalizar'] = [b['id'] for b in books if canonical_authors(split_authors(b['autores'])) != b['autores']]
    out['firmas_con_coma_apellido_nombre'] = sorted(n for n in by_author
                                                     if re.fullmatch(r"[^,()]+, [^,()]+", n) and len(n.split()) <= 4)
    out['tomos_con_autor_ajeno'] = tomos_con_autor_ajeno(books)
    out['fichas_con_bio'] = sum(1 for a in authors if a.get('biografia_breve') or a.get('tipo') != 'bibliografico')
    out['fichas_con_foto'] = sum(1 for a in authors if a.get('foto'))
    out['fichas_foto_sin_licencia'] = sorted(a['nombre'] for a in authors
                                             if a.get('foto') and not (a['foto'].get('licencia') and a['foto'].get('autor')))
    out['autores_con_ediciones_repetidas'] = sum(1 for n, bs in by_author.items() if _repeated_titles(bs))
    out['fichas_con_libros_2plus'] = sum(1 for a in authors if len(by_author.get(a['nombre'], [])) >= 2)
    return out


NUMERO_DE_TOMO = re.compile(r'\b(\d{1,3})(?:/\d{1,3})?$')


def tomos_con_autor_ajeno(books):
    """Tomos numerados cuyo autor no comparte ni un apellido con los demás de su serie, que sí lo comparten entre ellos.

    Aviso para mirar la portada, no una corrección: una serie puede cambiar de autor de verdad. Lo confirmado va a
    `HOMONIMOS` (02/01/2027: «Yawara! nº 12/20» de Rumiko Takahashi y «Mafalda 3» de Davis)."""
    series = defaultdict(list)
    for b in books:
        titulo = b['titulo'].split(' (')[0].strip()
        if b.get('editorial') and (tomo := NUMERO_DE_TOMO.search(titulo)):
            series[_fold(titulo[:tomo.start()]), _fold(b['editorial'])].append(
                (b['id'], {_fold(p) for a in b['autores'] for p in a.split() if len(p) > 2}))
    ajenos = []
    for tomos in series.values():
        for ident, firma in tomos:
            resto = [f for i, f in tomos if i != ident]
            if len(resto) > 1 and set.intersection(*resto) and not firma & set.union(*resto):
                ajenos.append(ident)
    return sorted(ajenos)


def _repeated_titles(books):
    """Títulos (plegados) que aparecen en más de un libro del autor: ediciones sueltas de una misma obra."""
    count = Counter(_fold(b['titulo']) for b in books)
    return [t for t, c in count.items() if c > 1 and t]


# ---------------------------------------------------------------- páginas

# 23/12: la ficha de autor pinta la rejilla del catálogo (ul.catalogue-grid, «Ver ficha» en a.catalogue-card__ficha);
# la lista anterior (ul.catalogue-author-books, a.catalogue-list-ficha) se sigue leyendo en páginas ya publicadas.
BOOK_LISTS = {'catalogue-grid', 'catalogue-author-books'}
BOOK_LINKS = {'catalogue-card__ficha', 'catalogue-list-ficha'}


class PageFacts(HTMLParser):
    """Lo que interesa de una ficha: title, description, canonical, h1, JSON-LD, enlaces y orden de los libros."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ''
        self.description = ''
        self.canonical = ''
        self.h1 = 0
        self.jsonld: list[str] = []
        self.links: list[str] = []
        self.book_links: list[str] = []  # enlaces «Ver ficha» o de lista, en orden de aparición
        self.dates: list[str] = []  # de la lista de libros ya publicados (de la más reciente a la más antigua)
        self.upcoming_dates: list[str] = []  # de «Próximas ediciones» (de la más cercana a la más lejana)
        self._section = ''
        self.related: list[str] = []
        self._in = None
        self._buf = ''
        self._ld = False
        self._ul_books = 0
        self._ul_depth = 0
        self._related_p = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'title':
            self._in = 'title'
        elif tag == 'meta' and a.get('name') == 'description':
            self.description = a.get('content') or ''
        elif tag == 'link' and a.get('rel') == 'canonical':
            self.canonical = a.get('href') or ''
        elif tag == 'h1':
            self.h1 += 1
        elif tag == 'script' and a.get('type') == 'application/ld+json':
            self._ld, self._buf = True, ''
        elif tag == 'section':
            self._section = a.get('aria-labelledby') or ''
        elif tag == 'ul':
            if self._ul_books:
                self._ul_depth += 1
            elif BOOK_LISTS & set((a.get('class') or '').split()):
                self._ul_books, self._ul_depth = 1, 1
        elif tag == 'time' and self._ul_books and a.get('datetime'):
            (self.upcoming_dates if self._section == 'author-upcoming' else self.dates).append(a['datetime'])
        elif tag == 'p':
            self._related_p = False
        if tag == 'a' and a.get('href'):
            href = a['href']
            self.links.append(href)
            if self._ul_books and href.startswith('/recomendaciones/libros/') and BOOK_LINKS & set((a.get('class') or '').split()):
                self.book_links.append(href)
            if self._related_p and href.startswith(AUTHORS_PREFIX):
                self.related.append(href)

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in = None
        elif tag == 'script' and self._ld:
            self._ld = False
            self.jsonld.append(self._buf)
        elif tag == 'ul' and self._ul_books:
            self._ul_depth -= 1
            if not self._ul_depth:
                self._ul_books = 0

    def handle_data(self, data):
        if self._in == 'title':
            self.title += data
        elif self._ld:
            self._buf += data
        elif data.strip().startswith('Autores de géneros parecidos'):
            self._related_p = True


def page_facts(html: str) -> PageFacts:
    facts = PageFacts()
    facts.feed(html)
    return facts


def person_node(facts: PageFacts):
    for raw in facts.jsonld:
        try:
            doc = json.loads(raw)
        except ValueError:
            return 'json-invalido'
        for node in doc.get('@graph', [doc]) if isinstance(doc, dict) else []:
            if node.get('@type') in ('Person', 'Organization'):
                return node
    return None


def audit_page(slug, facts: PageFacts, ctx):
    """Fallos de una ficha. `ctx`: site, slugs de autores, slugs de libros del autor y ajenos, todos los títulos vistos."""
    fails = []
    expected = f"{ctx['site']}{AUTHORS_PREFIX}{slug}/"
    if not facts.title.strip():
        fails.append('title-vacio')
    if len(facts.description.strip()) < 50:
        fails.append('description-ausente-o-corta')
    if facts.canonical != expected:
        fails.append('canonical')
    if facts.h1 != 1:
        fails.append(f'h1-{facts.h1}')
    node = person_node(facts)
    if node is None:
        fails.append('jsonld-sin-person')
    elif node == 'json-invalido':
        fails.append('jsonld-invalido')
    else:
        same = node.get('sameAs', [])
        if not isinstance(same, list) or not all(isinstance(u, str) and u.startswith('https://') for u in same):
            fails.append('sameAs-no-https')
    own_books = {f"/recomendaciones/libros/{s}/" for s in ctx['own_book_slugs']}
    linked = {h.split('#')[0] for h in facts.links if h.startswith('/recomendaciones/libros/')}
    missing = own_books - linked
    if missing:
        fails.append('libros-del-autor-sin-enlace')
    if ctx['foreign_book_slugs'] and any(f"/recomendaciones/libros/{s}/" in linked for s in ctx['foreign_book_slugs']):
        fails.append('libro-ajeno-colado')
    for href in facts.related:
        target = href[len(AUTHORS_PREFIX):].strip('/').split('/')[0].split('#')[0]
        if target == slug:
            fails.append('relacionado-consigo-mismo')
        elif target not in ctx['author_slugs']:
            fails.append('relacionado-inexistente')
    broken = []
    for h in facts.links:
        if h.startswith(AUTHORS_PREFIX):
            first = h[len(AUTHORS_PREFIX):].split('#')[0].split('?')[0].strip('/').split('/')[0]
            if first not in ctx['author_slugs'] and first not in NOT_AUTHOR_PAGES and not first.isdigit():
                broken.append(h)
    if broken:
        fails.append('enlace-autor-roto')
    if facts.dates != sorted(facts.dates, reverse=True) or facts.upcoming_dates != sorted(facts.upcoming_dates):
        fails.append('orden-no-reciente-primero')
    return list(dict.fromkeys(fails))


def read_local_page(slug):
    path = ROOT / 'recomendaciones' / 'autores' / slug / 'index.html'
    return path.read_text(encoding='utf-8') if path.is_file() else None


def read_remote_page(base, slug):
    req = urllib.request.Request(f'{base.rstrip("/")}{AUTHORS_PREFIX}{slug}/', headers={'User-Agent': BROWSER_UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as exc:
        return None if exc.code == 404 else ''
    except (urllib.error.URLError, TimeoutError):
        return ''


def audit_pages(catalogue, authors, base=None, sample=0, site=SITE):
    books = [b for b in catalogue['libros'] if b['estado'] == 'publicado']
    by_name: dict[str, list] = defaultdict(list)
    for b in books:
        for n in dict.fromkeys(b['autores']):
            by_name[n].append(b)
    author_slugs = {a['slug'] for a in authors}
    all_slugs = {b['slug'] for b in books}
    chosen = authors if not sample or sample >= len(authors) else authors[:: max(1, len(authors) // sample)][:sample]
    result = {'revisadas': 0, 'sin_pagina': [], 'fallos': defaultdict(list), 'titles_repetidos': []}
    titles: dict[str, list] = defaultdict(list)
    for a in chosen:
        html = read_remote_page(base, a['slug']) if base else read_local_page(a['slug'])
        if html is None:
            result['sin_pagina'].append(a['slug'])
            continue
        if html == '':
            result['fallos']['descarga-fallida'].append(a['slug'])
            continue
        own = [b['slug'] for b in by_name.get(a['nombre'], [])]
        ctx = {'site': site, 'author_slugs': author_slugs, 'own_book_slugs': own,
               'foreign_book_slugs': set()}
        facts = page_facts(html)
        result['revisadas'] += 1
        for fail in audit_page(a['slug'], facts, ctx):
            result['fallos'][fail].append(a['slug'])
        titles[facts.title.strip()].append(a['slug'])
    result['titles_repetidos'] = sorted(v for v in titles.values() if len(v) > 1)
    result['fallos'] = {k: v for k, v in result['fallos'].items()}
    result['all_book_slugs'] = len(all_slugs)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', help='URL de producción (UA de navegador); sin ella, las páginas generadas en el repo')
    parser.add_argument('--muestra', type=int, default=0, help='comprobar solo N fichas repartidas por el índice')
    parser.add_argument('--json', type=Path, help='guardar las cifras completas')
    args = parser.parse_args(argv)
    catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    authors = json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
    data = audit_data(catalogue, authors)
    structural = ['fichas_duplicadas', 'firmas_sin_normalizar', 'fichas_foto_sin_licencia']
    print('== Datos ==')
    for key, value in data.items():
        print(f'{key}: {len(value) if isinstance(value, list) else value}')
    pages = None
    if args.base or (ROOT / 'recomendaciones' / 'autores').is_dir():
        pages = audit_pages(catalogue, authors, args.base, args.muestra)
        print('== Páginas ==')
        print(f"revisadas: {pages['revisadas']}; sin página: {len(pages['sin_pagina'])}; title repetido: {len(pages['titles_repetidos'])}")
        for fail, slugs in sorted(pages['fallos'].items()):
            print(f'{fail}: {len(slugs)} (p. ej. {", ".join(slugs[:3])})')
    if args.json:
        args.json.write_text(json.dumps({'datos': data, 'paginas': pages}, ensure_ascii=False, indent=1), encoding='utf-8')
    failing = any(data[k] for k in structural) or bool(pages and (pages['fallos'] or pages['titles_repetidos']))
    return 1 if failing else 0


if __name__ == '__main__':
    raise SystemExit(main())
