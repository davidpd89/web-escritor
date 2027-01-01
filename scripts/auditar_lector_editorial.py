#!/usr/bin/env python3
"""Auditoría «como lector» de las fichas de editorial (/recomendaciones/editoriales/<slug>/) y de su índice.

Hermano de `auditar_lector_autor.py` (#3050). Cuenta por clases, en TODOS los sellos, lo que ve una persona:
dos fichas del mismo sello por grafía distinta, un «sello» que es el propio autor o una plataforma/distribuidor, un
nombre genérico, la web oficial (rota o de otra empresa), la descripción (de otra editorial, en inglés o cortada),
libros de otro sello, sellos con muchos libros y sin ficha, el orden de los libros, enlaces rotos y datos
estructurados inválidos.

Dos pasos: `datos` lee data/ (segundos) y `--render DIR` pinta la página 1 de cada ficha y el índice con las mismas
funciones que build-reading-catalogue.py para revisar el HTML (`--html DIR` audita lo ya pintado).

    python scripts/auditar_lector_editorial.py                                  # solo datos
    python scripts/auditar_lector_editorial.py --render tmp/editoriales-html    # datos + HTML
    python scripts/auditar_lector_editorial.py --html tmp/editoriales-html --json salida.json
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from auditar_lector_autor import FIN_VALIDO, INGLES, RESTOS, fold, strip_tags  # noqa: E402
import reading_autopublicado  # noqa: E402
from reading_autopublicado import _EMPRESA  # noqa: E402
from reading_catalogue_publishers import KEY_TRADE_WORDS, publisher_key  # noqa: E402
from reading_intake_core import normalize_text  # noqa: E402

# Nombres que no identifican a ningún sello: palabras de oficio solas.
GENERICOS = {'editorial', 'editoriales', 'ediciones', 'edicions', 'editores', 'editora', 'editions', 'edition',
             'publishing', 'publishers', 'books', 'libros', 'press', 'varios', 'sin editorial', 'desconocida',
             'otros', 'independiente', 'n a', 'na', 's n', 'sin datos'}
# Distribuidores, mayoristas y tiendas: venden libros de muchos sellos, no los editan.
DISTRIBUIDORES = re.compile(r'\b(?:distribuci[oó]n(?:es)?|distribuidora|distribuidor|distributors?|distribution|'
                            r'udl libros|azeta|celesa|ingram|gaia distribuciones|logista|amazon|casa del libro|'
                            r'fnac|el corte ingles|todostuslibros|marcial pons librero)\b', re.I)
PLATAFORMAS = re.compile(r'\b(?:independently published|createspace|kindle direct|kdp|lulu|bubok|books on demand|'
                         r'draft2digital|autoedici[oó]n|autoeditado|autopublicad[oa]|self[- ]?publish\w*|'
                         r'c[ií]rculo rojo|letrame|caligrama|tregolam|universo de letras|punto rojo|exlibric)\b', re.I)
EDITA = re.compile(r'\b(?:editora|editorial|editores|ediciones)\b')
SIN_PAGINA_MIN = 5  # libros con el mismo nombre de sello y sin ficha a partir de los que se avisa


def es_generico(nombre):
    """True si el nombre del sello es solo palabras de oficio («Editorial», «Ediciones», «Libros»)."""
    f = fold(nombre)
    return not f or f in GENERICOS or all(w in GENERICOS or w in KEY_TRADE_WORDS for w in f.split())


def _host(url):
    return (urlsplit(url or '').hostname or '').removeprefix('www.')


def _propios(texto):
    return [w for w in fold(texto).split() if len(w) >= 3 and w not in GENERICOS and w not in KEY_TRADE_WORDS]


def web_de_otra_empresa(nombre, url, grupo=''):
    """True si la web «oficial» no es del sello ni de su grupo: ningún trozo propio del nombre en el dominio ni en la
    ruta, y el dominio tampoco es del grupo («planetadelibros.com/editorial/minotauro» es la ficha de Minotauro).

    Solo para webs que se presentan como del sello: las fichas de todostuslibros o Amazon son fuentes de un libro."""
    host = _host(url)
    if not host or host in ('todostuslibros.com', 'amazon.es', 'wikidata.org', 'es.wikipedia.org', 'en.wikipedia.org'):
        return False
    dom = re.sub(r'[^a-z0-9]', '', host.rsplit('.', 1)[0])
    toks = _propios(nombre)
    if not toks:
        return False
    sigla = ''.join(w[0] for w in fold(nombre).split() if w not in ('de', 'del', 'la', 'el', 'y'))
    ruta = re.sub(r'[^a-z0-9]', '', fold(urlsplit(url).path + ' ' + urlsplit(url).query))
    if any(t in dom or dom in t or t in ruta for t in toks) or (len(sigla) >= 2 and sigla in dom):
        return False
    return not any(t in dom for t in _propios(grupo) + ['penguin', 'planeta', 'anaya'] if grupo)


def texto_fallos(nombre, texto):
    """Fallos de la descripción propia de un sello (intro e historia)."""
    out = []
    intro = (texto or {}).get('intro') or ''
    historia = (texto or {}).get('historia') or ''
    todo = intro + ' ' + historia
    if not intro:
        return out
    for parte in [intro, *[x for x in historia.split('\n\n') if x.strip()]]:
        if not parte.rstrip().endswith(FIN_VALIDO):
            out.append('texto-cortado')
            break
    if len(INGLES.findall(todo)) >= 6 and len(INGLES.findall(todo)) * 12 > len(todo.split()):
        out.append('texto-en-ingles')
    if RESTOS.search(todo):
        out.append('texto-resto-de-plantilla')
    key = publisher_key(nombre)
    toks = [w for w in fold(nombre).split() if len(w) >= 3 and w not in KEY_TRADE_WORDS and w not in GENERICOS]
    if toks and not any(t in fold(intro) for t in toks) and (not key or key not in fold(intro).replace(' ', '')):
        out.append('texto-habla-de-otra-editorial')
    return out


def auditar_datos(publishers, books, authors_names, textos, wikidata=None):
    """Clases de fallo de los sellos a partir de los datos. `publishers`: registros con slug, nombre, grupo, fuentes y
    `origen` ('catalogo' o 'directorio'). Devuelve {clase: [slug o nombre, ...]}."""
    fallos = defaultdict(list)
    by_slug = defaultdict(list)
    for b in books:
        if reading_autopublicado.sin_sello(b):  # en la web pone «Autopublicado», sin enlace a la ficha del sello
            continue
        by_slug[b.get('editorial_catalogo_slug') or b.get('editorial_slug') or ''].append(b)
    activos = [p for p in publishers if by_slug.get(p['slug'])]
    # 1. Mismo sello con dos fichas: misma clave de casado (sin oficio, forma jurídica ni espacios).
    por_clave = defaultdict(list)
    for p in activos:
        if (k := publisher_key(p['nombre'])):
            por_clave[k].append(p['slug'])
    for k, slugs in por_clave.items():
        if len(slugs) > 1:
            fallos['grafia-duplicada'].append(' = '.join(sorted(slugs)))
    autores = {fold(n) for n in authors_names}
    for p in activos:
        slug, nombre = p['slug'], p['nombre']
        mine = by_slug[slug]
        if es_generico(nombre):
            fallos['sello-generico'].append(slug)
        if PLATAFORMAS.search(nombre):
            fallos['sello-plataforma-autoedicion'].append(slug)
        # «Editora y Distribuidora Hispano Americana» (Edhasa) edita: solo cuenta si no dice que edita.
        if DISTRIBUIDORES.search(nombre) and not EDITA.search(fold(nombre)):
            fallos['sello-distribuidor-o-tienda'].append(slug)
        firmas = {fold(a) for b in mine for a in b.get('autores', [])}
        if fold(nombre) in firmas:
            # Autor-editor: nombre de persona (sin palabra de empresa) y todos los libros suyos. DK, Salvat o Susaeta
            # firman como autor obras de la casa: es autoría corporativa, no autoedición.
            solo_suyos = all(fold(nombre) in {fold(a) for a in b.get('autores', [])} for b in mine)
            persona = len(nombre.split()) >= 2 and not _EMPRESA.search(normalize_text(nombre))
            fallos['sello-es-su-autor' if solo_suyos and persona else 'aviso-sello-firma-como-autor'].append(slug)
        elif fold(nombre) in autores:
            fallos['aviso-sello-con-nombre-de-autor'].append(slug)
        if mine and all(b.get('autopublicado') for b in mine):
            fallos['sello-solo-autopublicados'].append(slug)
        # Libros de otro sello: la editorial impresa del libro no casa con la ficha a la que enlaza.
        own_key = publisher_key(nombre)
        ajenos = [b for b in mine if b.get('editorial') and publisher_key(b['editorial']) != own_key
                  and fold(b['editorial']) != fold(nombre)]
        if ajenos:
            fallos['libros-de-otro-sello'].append(f"{slug} ({len(ajenos)}: {ajenos[0]['editorial']})")
        webs = [s['url'] for s in p.get('fuentes', []) if s['titulo'].startswith('Web de')]
        if any(web_de_otra_empresa(nombre, u, p.get('grupo', '')) for u in webs):
            fallos['web-oficial-de-otra-empresa'].append(f"{slug} ({webs[0]})")
        if any(not u.startswith('https://') for u in webs):
            fallos['web-oficial-no-https'].append(slug)
        for f in texto_fallos(nombre, textos.get(slug)):
            fallos[f].append(slug)
    # Sellos con muchos libros y sin ficha: los libros llevan editorial pero ningún slug.
    sin = Counter(fold(b['editorial']) for b in by_slug.get('', []) if b.get('editorial'))
    nombres = {}
    for b in by_slug.get('', []):
        if b.get('editorial'):
            nombres.setdefault(fold(b['editorial']), b['editorial'])
    for k, n in sin.most_common():
        if n < SIN_PAGINA_MIN:
            break
        fallos['sello-sin-ficha'].append(f'{nombres[k]} ({n})')
    return dict(fallos)


def index_data(page):
    """Tarjetas del índice: slug, nombre y enlace a la ficha."""
    cards = []
    for li in page.split('<li class="catalogue-card"')[1:]:  # la tarjeta lleva <li> de géneros dentro
        slug = (re.search(r'data-book-id="([^"]*)"', li) or [None, ''])[1]
        ficha = (re.search(r'href="(/recomendaciones/editoriales/[^"#]+/)"[^>]*>Ver ficha', li) or [None, ''])[1]
        cards.append({'slug': htmllib.unescape(slug), 'ficha': ficha})
    return cards


def audit_page(slug, nombre, page, ctx=None):
    """Clases de fallo de la página 1 de una ficha de sello. `ctx`: book_urls, publisher_urls (sets de rutas)."""
    ctx = ctx or {}
    fails = []
    h1 = strip_tags((re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S) or [None, ''])[1])
    if fold(h1) != fold(nombre):
        fails.append('h1-distinto-del-sello')
    cards = []
    for section in ('publisher-upcoming', 'publisher-recent', 'publisher-books'):
        m = re.search(r'<section[^>]*aria-labelledby="%s"[^>]*>(.*?)</section>' % section, page, re.S)
        for card in re.findall(r'<li class="catalogue-card"[^>]*>', m.group(1) if m else ''):
            attrs = {k: htmllib.unescape(v) for k, v in re.findall(r'data-([\w-]+)="([^"]*)"', card)}
            attrs['seccion'] = section
            cards.append(attrs)
    if not cards:
        fails.append('sin-libros-listados')
    own_key = publisher_key(nombre)
    if any(c.get('publisher') and fold(c['publisher']) != fold(nombre) and publisher_key(c['publisher']) != own_key for c in cards):
        fails.append('tarjeta-de-otro-sello')
    ids = Counter(c.get('book-id') for c in cards)
    if any(v > 1 for v in ids.values()):
        fails.append('libro-repetido')
    for section, reverse in (('publisher-books', True), ('publisher-recent', True), ('publisher-upcoming', False)):
        dates = [c['published'] for c in cards if c['seccion'] == section and c.get('published')]
        if dates != sorted(dates, reverse=reverse):
            fails.append('orden-libros-' + section.split('-')[1])
    links = re.findall(r'<a [^>]*href="([^"]*)"([^>]*)>', page)
    if any(not h or h == '#' for h, _ in links):
        fails.append('enlace-vacio')
    book_urls = ctx.get('book_urls')
    if book_urls is not None and any(h.startswith('/recomendaciones/libros/') and h.split('#')[0] not in book_urls for h, _ in links):
        fails.append('enlace-libro-roto')
    pub_urls = ctx.get('publisher_urls')
    if pub_urls is not None and any(re.fullmatch(r'/recomendaciones/editoriales/[^/]+/', h) and h not in pub_urls for h, _ in links):
        fails.append('enlace-sello-roto')
    if any('amazon.' in h and 'tag=' not in h for h, _ in links):
        fails.append('enlace-amazon-sin-tag')
    if any('target="_blank"' in e and 'noopener' not in e for _, e in links):
        fails.append('enlace-blank-sin-noopener')
    lds = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            lds.append(json.loads(raw))
        except ValueError:
            lds.append(None)
    if not lds or any(n is None for n in lds):
        fails.append('ld-invalido')
    else:
        graph = [n for node in lds for n in node.get('@graph', [node])]
        org = next((n for n in graph if n.get('@type') == 'Organization'), None)
        col = next((n for n in graph if n.get('@type') == 'CollectionPage'), None)
        if org is None:
            fails.append('ld-sin-organization')
        else:
            if fold(org.get('name')) not in (fold(h1), fold(h1) + ' editorial'):  # «DK (editorial)»
                fails.append('ld-nombre-distinto-del-h1')
            if any(not u.startswith('https://') for u in org.get('sameAs') or []):
                fails.append('ld-sameas-no-https')
            if org.get('foundingDate') and not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', str(org['foundingDate'])):
                fails.append('ld-fecha-invalida')
            parent = (org.get('parentOrganization') or {}).get('name')
            if parent and fold(parent) == fold(org.get('name')):
                fails.append('ld-grupo-igual-al-sello')
        if col is None:
            fails.append('ld-sin-collectionpage')
        elif len(col.get('hasPart', [])) != len({c.get('book-id') for c in cards}) and not re.search(r'catalogue-pagination|pagina/2/', page):
            fails.append('ld-libros-distinto-de-tarjetas')
    return list(dict.fromkeys(fails))


def cargar_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location('brc', ROOT / 'scripts/build-reading-catalogue.py')
    m = importlib.util.module_from_spec(spec)
    sys.modules['brc'] = m
    spec.loader.exec_module(m)
    return m


def render_all(out_dir):
    """Pinta la página 1 de cada ficha de sello con libros y el índice; guarda _meta.json con lo que hace falta."""
    m = cargar_builder()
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
    active_authors = [a for a in authors if a['nombre'] in names]
    template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    pubs = m.all_publisher_records(ROOT)
    con = {m.book_publisher_slug(b) for b in books}
    activos = [p for p in pubs if p['slug'] in con]
    meta = {}
    for p in activos:
        page = m.render_publisher(p, data, books, template, {a['nombre'] for a in authors}, active_authors, 1)
        target = out_dir / p['slug'] / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding='utf-8')
        meta[p['slug']] = {'nombre': p['nombre'], 'libros': len(m.publisher_books(p, books))}
    (out_dir / '_indice.html').write_text(m.render_publishers_index(pubs, books, template, data, 1), encoding='utf-8')
    origen = {p['slug']: 'catalogo' for p in m.publisher_records(ROOT)}
    datos = auditar_datos([{**p, 'origen': origen.get(p['slug'], 'directorio')} for p in pubs], books, names,
                          dict(m.PUBLISHER_TEXTS))
    (out_dir / '_meta.json').write_text(json.dumps({'sellos': meta, 'libros': sorted({m.url(b) for b in books}),
                                                    'datos': datos}, ensure_ascii=False), encoding='utf-8')


def audit_dir(out_dir):
    meta = json.loads((out_dir / '_meta.json').read_text(encoding='utf-8'))
    book_urls = set(meta['libros'])
    pub_urls = {'/recomendaciones/editoriales/' + s + '/' for s in meta['sellos']}
    result = {'revisadas': 0, 'fallos': defaultdict(list)}
    for k, v in meta.get('datos', {}).items():
        result['fallos'][k].extend(v)
    for slug, info in sorted(meta['sellos'].items()):
        page = (out_dir / slug / 'index.html').read_text(encoding='utf-8')
        result['revisadas'] += 1
        for f in audit_page(slug, info['nombre'], page, {'book_urls': book_urls, 'publisher_urls': pub_urls}):
            result['fallos'][f].append(slug)
    indice = out_dir / '_indice.html'
    if indice.is_file():
        cards = index_data(indice.read_text(encoding='utf-8'))
        for c in cards:
            if c['ficha'] not in pub_urls:
                result['fallos']['indice-enlace-a-ficha-rota'].append(c['slug'])
        if len(cards) != len(meta['sellos']):
            result['fallos']['indice-tarjetas-distinto-de-fichas'].append(f"{len(cards)} tarjetas / {len(meta['sellos'])} fichas")
    result['fallos'] = dict(result['fallos'])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--render', type=Path, help='pinta las fichas en este directorio y las audita')
    parser.add_argument('--html', type=Path, help='audita las fichas ya pintadas en este directorio')
    parser.add_argument('--json', type=Path)
    args = parser.parse_args(argv)
    if args.render:
        render_all(args.render)
    target = args.render or args.html
    if target:
        result = audit_dir(target)
    else:
        m = cargar_builder()
        data = m.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        books = data['libros']
        m.PUBLISHER_TEXTS.update(m.load_publisher_texts(ROOT))
        origen = {p['slug']: 'catalogo' for p in m.publisher_records(ROOT)}
        pubs = [{**p, 'origen': origen.get(p['slug'], 'directorio')} for p in m.all_publisher_records(ROOT)]
        result = {'revisadas': 0, 'fallos': auditar_datos(pubs, books, {n for b in books for n in b.get('autores', [])}, dict(m.PUBLISHER_TEXTS))}
    print(f"fichas revisadas: {result['revisadas']}")
    for fail, items in sorted(result['fallos'].items(), key=lambda kv: -len(kv[1])):
        print(f"{fail}: {len(items)} (p. ej. {'; '.join(list(dict.fromkeys(items))[:4])})")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return 1 if any(not k.startswith('aviso-') for k in result['fallos']) else 0


if __name__ == '__main__':
    raise SystemExit(main())
