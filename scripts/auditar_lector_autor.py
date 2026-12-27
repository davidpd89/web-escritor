#!/usr/bin/env python3
"""Auditoría «como lector» de las fichas de autor: foto, biografía, libros listados, orden y datos estructurados.

Complementa a `auditar_fichas_autor.py` (estructura: title, canonical, relacionados, enlaces) con lo que ve una
persona: que la foto exista, no esté deformada y lleve crédito; que la biografía hable de ese autor, esté entera y no
lleve restos de plantilla; que los libros sean suyos y no repitan el mismo tomo; que el orden y los datos
estructurados coincidan con lo pintado. Cuenta cada clase de fallo en TODAS las fichas, no en una muestra.

Las fichas no se versionan: `--render DIR` las pinta con las mismas funciones que build-reading-catalogue.py
(solo autores, sin libros ni hubs; unos 5 min) y `--html DIR` audita las ya pintadas.

    python scripts/auditar_lector_autor.py --render tmp/autores-html            # pinta y audita
    python scripts/auditar_lector_autor.py --html tmp/autores-html --json salida.json
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import struct
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

# Restos de plantilla o de texto sin tratar que no deben llegar a un lector.
RESTOS = re.compile(r'\{\{|\}\}|\{[a-z_]+\}|%s|%\(|\bNone\b|\bnull\b|\bundefined\b|\bTODO\b|lorem ipsum|\[\[|\]\]|&amp;amp;|&#x27;&#x27;|\bnan\b|<[a-z/]+>')
NACIO = re.compile(r'\b(?:naci\u00f3|nacida|nacido)(?: en [A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1][^,.;()]{1,40}?,?)?(?: el \d{1,2} de [a-z\u00e1\u00e9\u00ed\u00f3\u00fa]+)? (?:de|en) (1[0-9]{3}|20[0-2][0-9])\b')
FIN_VALIDO = ('.', '!', '?', '»', '”', '"', ')', '…', "'")
INGLES = re.compile(r'\b(?:the|and|of|is|was|his|her|who|with|has|author|bestselling)\b', re.I)
PARTICULAS = {'de', 'del', 'la', 'las', 'los', 'van', 'von', 'der', 'den', 'da', 'di', 'le', 'el', 'al', 'bin', 'ibn', 'dos', 'das', 'jr', 'sr'}


def fold(text):
    text = unicodedata.normalize('NFKD', htmllib.unescape(text or '')).lower()
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in text if not unicodedata.combining(c))).strip()


def strip_tags(fragment):
    return re.sub(r'\s+', ' ', htmllib.unescape(re.sub(r'<[^>]+>', ' ', fragment))).strip()


def image_size(data):
    """(ancho, alto) de los bytes de un .webp/.png/.jpg leyendo solo la cabecera; None si no se reconoce."""
    data = data[:65536]
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        kind = data[12:16]
        if kind == b'VP8 ':
            return struct.unpack('<HH', data[26:30])[0] & 0x3FFF, struct.unpack('<HH', data[26:30])[1] & 0x3FFF
        if kind == b'VP8L':
            bits = struct.unpack('<I', data[21:25])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if kind == b'VP8X':
            return int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', data[16:24])
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack('>HH', data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return None


def page_data(page):
    """Lo que un lector ve de una ficha de autor, sacado del HTML."""
    out = {}
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
    out['h1'] = strip_tags(h1.group(1)) if h1 else ''
    # Desde el 27/12 la cabecera es la rejilla de la ficha de libro (article.catalogue-book-layout).
    hero = re.search(r'<header class="catalogue-author-hero.*?</header>|<article class="catalogue-book-layout">.*?</article>', page, re.S)
    hero = hero.group(0) if hero else ''
    img = re.search(r'<img class="catalogue-author-photo"([^>]*)>', hero)
    if img:
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', img.group(1)))
        out['foto'] = {'src': attrs.get('src', ''), 'w': attrs.get('width'), 'h': attrs.get('height'), 'alt': htmllib.unescape(attrs.get('alt', ''))}
    out['bio_hero'] = [strip_tags(p) for p in re.findall(r'<p>(.*?)</p>', hero, re.S)]
    bio = re.search(r'<section class="catalogue-author-text" aria-labelledby="biografia">(.*?)</section>|<h2 id="biografia">[^<]*</h2></summary>(.*?)</details>', page, re.S)
    out['bio_seccion'] = [strip_tags(p) for p in re.findall(r'<p>(.*?)</p>', bio.group(1) or bio.group(2), re.S)] if bio else []
    faq = re.search(r'id="author-faq".*?</section>', page, re.S)
    out['faq'] = strip_tags(faq.group(0)) if faq else ''
    out['cards'] = []
    for section in ('author-books', 'author-upcoming'):
        m = re.search(r'<section[^>]*aria-labelledby="%s"[^>]*>(.*?)</section>' % section, page, re.S)
        for card in re.findall(r'<li class="catalogue-card"[^>]*>', m.group(1) if m else ''):
            attrs = {k: htmllib.unescape(v) for k, v in re.findall(r'data-([\w-]+)="([^"]*)"', card)}
            attrs['seccion'] = section
            out['cards'].append(attrs)
    works = re.search(r'<ol class="catalogue-author-works">(.*?)</ol>', page, re.S)
    out['obras'] = []
    for li in re.findall(r'<li>(.*?)</li>', works.group(1) if works else '', re.S):
        year = re.search(r'catalogue-author-works__year">(\d{4})', li)
        a = re.search(r'<a [^>]*>(.*?)</a>', li, re.S)
        out['obras'].append({'anio': int(year.group(1)) if year else None, 'titulo': strip_tags(a.group(1)).rstrip('↗ ').strip() if a else strip_tags(li)})
    out['count_text'] = (re.search(r'catalogue-author-count"><a[^>]*>(\d+) libros? en el cat', page) or [None, None])[1]
    out['ld'] = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            out['ld'].append(json.loads(raw))
        except ValueError:
            out['ld'].append(None)
    out['links'] = re.findall(r'<a [^>]*href="([^"]*)"([^>]*)>', page)
    return out


def _tokens(name):
    tokens = [t for t in fold(name).split() if len(t) >= 3 and t not in PARTICULAS]
    return tokens or fold(name).split()


def audit_page(slug, name, page, ctx=None):
    """Clases de fallo de una ficha. `ctx`: book_urls (set de rutas de libro), foto_dir (Path raíz del repo)."""
    ctx = ctx or {}
    d = page_data(page)
    fails = []
    bio_hero = [p for p in d['bio_hero'] if not p.startswith(('Nació', 'Más sobre', 'Falleció')) and not re.match(r'\d+ (?:libros?|ediciones?)', p)]
    bio_hero = [p for p in bio_hero if not p.startswith('Sus libros en')]
    bio = ' '.join(bio_hero + d['bio_seccion'])
    colas = ('Aquí están sus ediciones con fecha y sello', 'libro disponible en este catálogo', 'libros disponibles en este catálogo')
    solo_plantilla = bool(bio_hero) and not d['bio_seccion'] and any(c in bio_hero[0] for c in colas)
    is_template = solo_plantilla
    if not d['bio_hero'] or not bio_hero:
        fails.append('bio-ausente')
    else:
        first = bio_hero[0]
        if is_template:
            # con descriptor de Wikidata («X es economista indio») hay algo de información; sin él, solo la frase de géneros
            fails.append('bio-solo-entradilla-wikidata' if re.match(r'.{2,80}? (?:es|fue) (?:un|una)? ?\w', bio_hero[0]) and ' escribe sobre todo ' not in bio_hero[0][:120] and ' escribió sobre todo ' not in bio_hero[0][:120] else 'bio-solo-plantilla')
        if len(first) < 60:
            fails.append('bio-muy-corta')
        for text in bio_hero + d['bio_seccion']:
            if not text.rstrip().endswith(FIN_VALIDO):
                fails.append('bio-frase-cortada')
                break
        if RESTOS.search(bio):
            fails.append('bio-resto-de-plantilla')
        if len(INGLES.findall(bio)) >= 6 and len(INGLES.findall(bio)) * 12 > len(bio.split()):
            fails.append('bio-en-ingles')
        if '  ' in bio or re.search(r' [,.](?!\d)', bio) or '..' in bio.replace('...', ''):
            fails.append('bio-espaciado-o-puntuacion')
        toks = _tokens(name)
        if toks and not is_template and not any(t in fold(bio) for t in toks):
            fails.append('bio-sin-el-nombre-del-autor')
        birth = None
        for node in d['ld']:
            for n in (node or {}).get('@graph', []):
                if n.get('@type') == 'Person' and n.get('birthDate'):
                    birth = n['birthDate'][:4]
        if birth and birth.isdigit():
            years = [int(y) for y in NACIO.findall(bio)]
            if years and int(birth) not in years:
                fails.append('bio-fecha-nacimiento-distinta')
    foto = d.get('foto')
    ld_person = next((n for node in d['ld'] if node for n in node.get('@graph', []) if n.get('@type') in ('Person', 'Organization')), None)
    if foto:
        src = foto['src']
        if not foto['w'] or not foto['h']:
            fails.append('foto-sin-dimensiones')
        try:
            real = image_size(ctx['leer_foto'](src)) if ctx.get('leer_foto') else None
        except Exception:  # noqa: BLE001 - cualquier fallo de lectura es «fichero ausente»
            real = None
            fails.append('foto-fichero-ausente')
        if real and foto['w'] and foto['h'] and abs((real[0] / real[1]) / (int(foto['w']) / int(foto['h'])) - 1) > 0.03:
            fails.append('foto-deformada')
        if real and real[0] < 120:
            fails.append('foto-diminuta')
        if not foto['alt'] or not any(t in fold(foto['alt']) for t in _tokens(name)):
            fails.append('foto-alt-sin-nombre')
        image = (ld_person or {}).get('image')
        if not isinstance(image, dict) or not image.get('creditText'):
            fails.append('foto-sin-credito')
        elif re.search(r'unknown author|anonymous|^(.{3,}?)\s?\1$', image['creditText'], re.I):
            fails.append('foto-credito-roto')  # «Unknown authorUnknown author»: dos campos de Commons pegados
        elif 'amazon' in image['creditText'].lower():
            fails.append('foto-de-pagina-de-autor-de-amazon')  # crédito sin licencia libre: lo decide David
    elif ld_person and ld_person.get('image'):
        fails.append('ld-imagen-sin-foto-visible')
    cards = d['cards']
    own = [c for c in cards if c['seccion'] == 'author-books']
    seen_isbn, seen_key = Counter(), Counter()
    for c in cards:
        seen_isbn[c.get('isbn') or c.get('book-id')] += 1
        seen_key[(fold(c.get('title')), fold(c.get('publisher')), c.get('formats'))] += 1
    if any(v > 1 for v in seen_isbn.values()):
        fails.append('libro-repetido-mismo-isbn')
    if any(v > 1 for v in seen_key.values()):
        fails.append('libro-repetido-misma-edicion')
    titulos = Counter(fold(c.get('title')) for c in cards)
    if any(v > 1 for v in titulos.values()):
        fails.append('aviso-mismo-titulo-varias-ediciones')
    if not cards:
        fails.append('sin-libros-listados')
    toks = _tokens(name)
    for c in cards:
        if toks and not all(t in fold(c.get('author')) for t in toks[:1]):
            fails.append('libro-sin-el-autor-en-la-tarjeta')
            break
    dates = [c.get('published') for c in own if c.get('published')]
    if dates != sorted(dates, reverse=True):
        fails.append('orden-libros-no-reciente-primero')
    up = [c.get('published') for c in cards if c['seccion'] == 'author-upcoming' and c.get('published')]
    if up != sorted(up):
        fails.append('orden-proximos-no-cercano-primero')
    years = [o['anio'] for o in d['obras'] if o['anio']]
    if years != sorted(years):
        fails.append('orden-obras-no-cronologico')
    pairs = Counter((fold(o['titulo']), o['anio']) for o in d['obras'])
    if any(v > 1 for v in pairs.values()):
        fails.append('obras-repetidas')
    if d['count_text'] and not re.search(r'catalogue-pagination|pagina/', page) and int(d['count_text']) != len(cards):
        fails.append('conteo-distinto-de-tarjetas')
    book_urls = ctx.get('book_urls')
    for href, extra in d['links']:
        if not href or href == '#':
            fails.append('enlace-vacio')
            break
    if book_urls is not None:
        if any(h.startswith('/recomendaciones/libros/') and h.split('#')[0] not in book_urls for h, _ in d['links']):
            fails.append('enlace-libro-roto')
    if any('amazon.' in h and 'tag=' not in h and 'stores/author' not in h for h, _ in d['links']):
        fails.append('enlace-amazon-sin-tag')
    if any('target="_blank"' in e and 'noopener' not in e for _, e in d['links']):
        fails.append('enlace-blank-sin-noopener')
    if not d['ld'] or any(n is None for n in d['ld']):
        fails.append('ld-invalido')
    else:
        if ld_person is None:
            fails.append('ld-sin-person')
        else:
            if fold(ld_person.get('name')) != fold(d['h1']):
                fails.append('ld-nombre-distinto-del-h1')
            same = ld_person.get('sameAs') or []
            if len(set(same)) != len(same):
                fails.append('ld-sameas-repetido')
            if any(not u.startswith('https://') for u in same):
                fails.append('ld-sameas-no-https')
            if ld_person.get('birthDate') and not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', ld_person['birthDate']):
                fails.append('ld-fecha-invalida')
            if ld_person.get('description') and fold(ld_person['description'])[:60] not in fold(' '.join(d['bio_hero'])):
                fails.append('ld-descripcion-distinta-de-la-pagina')
        part = [n for node in d['ld'] for n in node.get('@graph', []) if n.get('@type') == 'CollectionPage']
        if part and len(part[0].get('hasPart', [])) != len([c for c in cards]):
            fails.append('ld-libros-distinto-de-tarjetas')
    return list(dict.fromkeys(fails)), d


def render_all(out_dir):
    """Pinta solo las fichas de autor (página 1) con las funciones del builder; devuelve {slug: (nombre, nº libros, país, libros)}."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('brc', ROOT / 'scripts/build-reading-catalogue.py')
    m = importlib.util.module_from_spec(spec)
    sys.modules['brc'] = m
    spec.loader.exec_module(m)
    data = m.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    books = m.validate(data, ROOT)
    m.load_texts(ROOT, data)
    m.WORK_EDITIONS.clear()
    m.WORK_OF.clear()
    editions, work_of = m.load_works(ROOT, books)
    m.WORK_EDITIONS.update(editions)
    m.WORK_OF.update(work_of)
    m.index_categories(data)
    authors = m.author_records(ROOT)
    names = {n for b in books for n in b['autores']}
    active = [a for a in authors if a['nombre'] in names]
    template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    anchor = m.data_anchor(books)
    meta = {}
    for a in active:
        page = m.render_author(a, data, books, template, active, anchor, 1)
        target = out_dir / a['slug'] / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding='utf-8')
        mine = [b for b in books if a['nombre'] in b['autores']]
        meta[a['slug']] = {'nombre': a['nombre'], 'libros': len(mine), 'pais': a.get('pais') or '',
                           'proximos': sum(1 for b in mine if str(b.get('fecha_publicacion') or b.get('fecha') or '') > str(getattr(m, 'HOY', ''))),
                           'book_urls': [m.url(b) for b in books if b['id'] in {x['id'] for x in mine}]}
    all_urls = sorted({m.url(b) for b in books})
    (out_dir / '_meta.json').write_text(json.dumps({'autores': meta, 'libros': all_urls}, ensure_ascii=False), encoding='utf-8')
    return meta, set(all_urls)


def leer_foto_de(cache_dir, root=ROOT):
    """Bytes de una foto de autor: del disco, del almacén público (static host, una descarga por foto) o de la caché."""
    import reading_cover_store as store
    cache_dir.mkdir(parents=True, exist_ok=True)

    def leer(src):
        cached = cache_dir / src.rsplit('/', 1)[-1]
        if cached.is_file():
            return cached.read_bytes()
        data = store.read_bytes(src, root)
        cached.write_bytes(data)
        return data
    return leer


def audit_dir(out_dir, root=ROOT, cache_dir=None):
    meta_file = out_dir / '_meta.json'
    meta = json.loads(meta_file.read_text(encoding='utf-8')) if meta_file.is_file() else {'autores': {}, 'libros': None}
    book_urls = set(meta['libros']) if meta['libros'] else None
    leer = leer_foto_de(cache_dir or out_dir.parent / 'fotos-cache', root)
    result = {'revisadas': 0, 'fallos': defaultdict(list)}
    bios = defaultdict(list)
    fotos = defaultdict(list)
    for folder in sorted(p for p in out_dir.iterdir() if p.is_dir()):
        slug = folder.name
        page = (folder / 'index.html').read_text(encoding='utf-8')
        name = (meta['autores'].get(slug) or {}).get('nombre') or strip_tags((re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S) or [0, slug])[1])
        fails, d = audit_page(slug, name, page, {'book_urls': book_urls, 'root': root, 'leer_foto': leer})
        result['revisadas'] += 1
        for f in fails:
            result['fallos'][f].append(slug)
        long_bio = next((p for p in d['bio_hero'] if len(p) > 120 and not p.startswith('Más sobre')), '')
        if long_bio:
            bios[fold(long_bio)].append(slug)
        if d.get('foto'):
            fotos[d['foto']['src']].append(slug)
    for k, v in bios.items():
        if len(v) > 1:
            for s in v:
                result['fallos']['bio-igual-que-otro-autor'].append(s)
    for k, v in fotos.items():
        if len(v) > 1:
            for s in v:
                result['fallos']['foto-igual-que-otro-autor'].append(s)
    result['fallos'] = dict(result['fallos'])
    return result, meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--render', type=Path, help='pinta las fichas en este directorio y las audita')
    parser.add_argument('--html', type=Path, help='audita las fichas ya pintadas en este directorio')
    parser.add_argument('--json', type=Path)
    args = parser.parse_args(argv)
    target = args.render or args.html
    if not target:
        parser.error('hace falta --render o --html')
    if args.render:
        render_all(args.render)
    result, _ = audit_dir(target)
    print(f"fichas revisadas: {result['revisadas']}")
    for fail, slugs in sorted(result['fallos'].items(), key=lambda kv: -len(kv[1])):
        print(f"{fail}: {len(set(slugs))} (p. ej. {', '.join(list(dict.fromkeys(slugs))[:3])})")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return 1 if any(not k.startswith('aviso-') for k in result['fallos']) else 0


if __name__ == '__main__':
    raise SystemExit(main())
