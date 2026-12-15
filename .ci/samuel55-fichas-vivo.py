#!/usr/bin/env python3
"""QA en vivo de fichas de libro de davidportodiaz.com (samuel55, 15/12/2026).

Uso: python .ci/samuel55-fichas-vivo.py [--n 300] [--seed 55] [--out .ci/samuel55-fichas-vivo.json]
Solo stdlib. Pausas y respeto de 429/Retry-After. No consulta Amazon.
Muestra estratificada con los datos locales (data/reading-catalogue/libros): tres tramos de fecha
(futuras / este año / anteriores) x sello, y comprueba la ficha en vivo.
"""
import argparse, glob, json, random, re, sys, time, threading
import urllib.request, urllib.error, urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

BASE = 'https://davidportodiaz.com'
TAG = 'davidporto-21'  # AUTHOR_TAG en scripts/build-reading-catalogue.py
TODAY = date(2026, 12, 15)
UA = {'User-Agent': 'fichas-qa/1.0'}
ASIN_RE = re.compile(r'^(?:B[0-9A-Z]{9}|[0-9]{9}[0-9X])$')
_lock = threading.Lock()


def http(url, method='GET', follow=True, tries=5):
    """Devuelve (status, headers, body_bytes, location). Respeta 429/Retry-After."""
    class NoRedir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedir)
    for i in range(tries):
        req = urllib.request.Request(url, headers=UA, method=method)
        try:
            with opener.open(req, timeout=30) as r:
                body = r.read() if method == 'GET' else b''
                return r.status, r.headers, body, None
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):
                wait = e.headers.get('Retry-After', '')
                time.sleep(min(int(wait) if wait.isdigit() else 5 * (i + 1), 120))
                continue
            return e.code, e.headers, b'', e.headers.get('Location')
        except Exception as e:  # red
            if i == tries - 1:
                return 0, {}, b'', str(e)
            time.sleep(2 * (i + 1))
    return 429, {}, b'', None


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []          # (href, class, in_related, text)
        self.cover = None
        self.syn = []
        self.in_syn = 0
        self.depth_rel = None
        self.depth = 0
        self.cur = None
        self.date = None
        self.h1 = ''
        self.in_h1 = False
        self.author = ''
        self.in_author = False
        self.prices = []
        self.in_strong = False
        self.rel_items = []      # [{href,title,author}]
        self.in_main = False
        self.stack_syn = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.depth += 1
        c = a.get('class', '') or ''
        if tag == 'main' or a.get('id') == 'contenido':
            self.in_main = True
        if tag == 'section':
            if self.depth_rel is not None:
                self.depth_rel += 1
            elif 'catalogue-related' in c.split():
                self.depth_rel = 1
        if tag == 'div':
            if self.in_syn:
                self.in_syn += 1
            elif 'data-catalogue-description' in a:
                self.in_syn = 1
        if tag == 'img' and 'catalogue-book-cover' in c.split():
            self.cover = a
        if tag == 'time' and 'catalogue-date' in c.split():
            self.date = a.get('datetime')
        if tag == 'h1':
            self.in_h1 = True
        if tag == 'p' and 'catalogue-author' in c.split():
            self.in_author = True
        if tag == 'strong':
            self.in_strong = True
        if tag == 'a' and a.get('href'):
            self.cur = {'href': a['href'], 'cls': c, 'rel': self.depth_rel is not None, 'text': '',
                        'attrs': a}
            self.links.append(self.cur)
        if tag == 'li' and self.depth_rel is not None:
            self.rel_items.append({'href': None, 'title': '', 'author': ''})

    def handle_endtag(self, tag):
        if tag == 'a':
            self.cur = None
        if tag == 'h1':
            self.in_h1 = False
        if tag == 'p':
            self.in_author = False
        if tag == 'strong':
            self.in_strong = False
        if tag == 'div' and self.in_syn:
            self.in_syn -= 1
        if tag == 'section' and self.depth_rel is not None:
            self.depth_rel -= 1
            if self.depth_rel == 0:
                self.depth_rel = None
        self.depth -= 1

    def handle_data(self, d):
        if self.in_h1:
            self.h1 += d
        if self.in_author:
            self.author += d
        if self.in_syn:
            self.syn.append(d)
        if self.cur is not None:
            self.cur['text'] += d
        if self.in_strong:
            self.prices.append(d)
        if self.depth_rel is not None and self.rel_items:
            it = self.rel_items[-1]
            if self.cur is not None and 'catalogue-related__cover' not in self.cur['cls'] and not it['title']:
                it['href'] = self.cur['href']
                it['title'] += d
            elif self.cur is None and d.strip() and it['title'] and not it['author'] \
                    and not d.strip().startswith(('Comparte', 'Mismo', 'Misma', 'Del', 'De ')):
                it['author'] = d.strip()


def norm(s):
    return re.sub(r'\s+', ' ', unescape(s or '')).strip()


def key_title(t):
    import unicodedata
    t = unicodedata.normalize('NFKD', norm(t).lower())
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in t if not unicodedata.combining(c))).strip()


def load_candidates():
    rows = []
    for f in sorted(glob.glob('data/reading-catalogue/libros/*.json')):
        for b in json.load(open(f, encoding='utf8')):
            if b.get('estado') != 'publicado' and b.get('estado') is not None:
                pass
            rows.append(b)
    return rows


def stratum(b):
    fd = str(b.get('fecha_publicacion') or '')
    if not re.match(r'\d{4}', fd):
        return 'sin-fecha'
    y = int(fd[:4])
    if fd[:10] > TODAY.isoformat():
        return 'futura'
    return 'este-ano' if y == TODAY.year else 'anterior'


def pick(rows, urls_by_isbn, n, rng):
    groups = defaultdict(lambda: defaultdict(list))
    for b in rows:
        isbn = str(b.get('isbn13') or b.get('isbn') or '')
        if isbn not in urls_by_isbn:
            continue
        groups[stratum(b)][b.get('editorial') or '(sin sello)'].append(b)
    strata = [s for s in ('futura', 'este-ano', 'anterior') if groups.get(s)]
    quota = n // len(strata)
    out = []
    for s in strata:
        pubs = {p: rng.sample(v, len(v)) for p, v in groups[s].items()}
        names = list(pubs); rng.shuffle(names)
        got = []
        while len(got) < quota and any(pubs.values()):
            for p in names:
                if pubs[p] and len(got) < quota:
                    got.append(pubs[p].pop())
        out += [(s, b) for b in got]
    return out


def fetch_sitemaps():
    st, _, body, _ = http(BASE + '/sitemap.xml')
    urls = {}
    for sm in re.findall(r'<loc>([^<]*sitemap-libros[^<]*)</loc>', body.decode()):
        time.sleep(0.2)
        _, _, b, _ = http(sm)
        for u in re.findall(r'<loc>([^<]+)</loc>', b.decode()):
            m = re.search(r'-(\d{9}[\dX]|\d{13})/?$', u)
            if m:
                urls[m.group(1)] = u
    return urls


def check_ficha(stratum_name, book, url, cache):
    r = {'url': url, 'estrato': stratum_name, 'editorial': book.get('editorial'), 'fallos': []}
    F = lambda cls, det='': r['fallos'].append((cls, det))
    st, _, body, _ = http(url)
    if st != 200:
        F('ficha-no-200', str(st)); return r
    p = Page(); p.feed(body.decode('utf8', 'replace'))
    # 1 Amazon
    for l in p.links:
        h = unescape(l['href'])
        u = urllib.parse.urlparse(h)
        if not re.search(r'(^|\.)amazon\.[a-z.]+$', u.netloc):
            continue
        r['n_amz'] = r.get('n_amz', 0) + 1
        q = urllib.parse.parse_qs(u.query)
        if q.get('tag', [''])[0] != TAG:
            F('amazon-sin-tag', h[:120])
        m = re.match(r'^/(?:[^/]+/)?dp/([^/?]+)', u.path)
        if m and not ASIN_RE.match(m.group(1)):
            F('amazon-asin-invalido', m.group(1))
    # 2 portada
    c = p.cover
    if not c:
        if 'pcover' in body.decode('utf8', 'replace'):
            F('portada-provisional-tipografica')
        else:
            F('portada-ausente')
    else:
        src = urllib.parse.urljoin(url, c.get('src', ''))
        blob = ' '.join([src, c.get('alt', ''), c.get('class', '')]).lower()
        if re.search(r'provisional|tipogr|placeholder|sin-portada', blob):
            F('portada-provisional', src)
        with _lock:
            known = cache['img'].get(src)
        if known is None:
            s2, h2, _, _ = http(src, 'GET')
            body2 = _
            known = (s2, h2.get('Content-Type', '') if h2 else '', len(body2 or b''), h2.get('Content-Length') if h2 else None)
            with _lock:
                cache['img'][src] = known
            time.sleep(0.05)
        s2, ct, ln, cl = known
        if s2 != 200:
            F('portada-no-200', f'{s2} {src}')
        elif not ct.startswith('image/'):
            F('portada-no-imagen', f'{ct} {src}')
        elif ln == 0 and cl in (None, '0'):
            F('portada-0-bytes', src)
    # 3 precio y fecha
    for t in p.prices:
        m = re.match(r'^\s*([\d.]+),(\d\d)\s*€', t)
        if m and float(m.group(1).replace('.', '') + '.' + m.group(2)) <= 0:
            F('precio-no-positivo', t)
    d = p.date
    try:
        y, mo, dd = (int(x) for x in (d or '').split('-')[:3]) if d and d.count('-') == 2 else (int(d[:4]), 1, 1)
        date(y, mo, dd)
        if y >= 2028:
            F('fecha-ge-2028', d)
        if y < 1450:
            F('fecha-absurda', d)
    except Exception:
        F('fecha-invalida', str(d))
    # 4 sinopsis
    syn = norm(''.join(p.syn))
    r['syn'] = syn
    if not syn:
        F('sinopsis-vacia')
    elif not re.search(r'[.!?…»”"\)]$', syn):
        F('sinopsis-truncada', syn[-60:])
    r['title'] = norm(p.h1); r['author'] = norm(p.author)
    # 5 enlaces internos
    own = urllib.parse.urlparse(url).path
    todo = set()
    for l in p.links:
        h = unescape(l['href'])
        if h.startswith('/') and not h.startswith('//') and not re.match(r'^/(assets|favicon|manifest)', h):
            todo.add(h.split('#')[0] or '/')
        elif h.startswith(BASE):
            todo.add(urllib.parse.urlparse(h).path)
    for path in todo:
        with _lock:
            res = cache['lnk'].get(path)
        if res is None:
            s3, h3, _, loc = http(BASE + path, 'GET', follow=False)
            res = (s3, loc)
            with _lock:
                cache['lnk'][path] = res
            time.sleep(0.05)
        if res[0] != 200:
            F('enlace-interno-' + ('redireccion' if res[0] in (301, 302, 307, 308) else 'no-200'),
              f'{res[0]} {path} -> {res[1]}')
    # 6 relacionados
    mine = key_title(p.h1)
    for it in p.rel_items:
        h = it['href']
        if not h:
            continue
        if urllib.parse.urlparse(h).path.rstrip('/') == own.rstrip('/'):
            F('relacionado-es-la-propia')
        elif key_title(it['title']) == mine and mine and norm(it['author']).lower() == norm(p.author).lower():
            F('relacionado-misma-obra', f"{it['title']} | {h}")
    r['n_enl'] = len(todo)
    r['n_rel'] = len([i for i in p.rel_items if i['href']])
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=300)
    ap.add_argument('--seed', type=int, default=55)
    ap.add_argument('--out', default='.ci/samuel55-fichas-vivo.json')
    a = ap.parse_args()
    rng = random.Random(a.seed)
    urls = fetch_sitemaps()
    print('urls sitemap:', len(urls), file=sys.stderr)
    sample = pick(load_candidates(), urls, a.n, rng)
    print('muestra:', Counter(s for s, _ in sample), file=sys.stderr)
    cache = {'img': {}, 'lnk': {}}

    def job(sb):
        s, b = sb
        isbn = str(b.get('isbn13') or b.get('isbn'))
        time.sleep(rng.random() * 0.2)
        try:
            return check_ficha(s, b, urls[isbn], cache)
        except Exception as e:
            return {'url': urls[isbn], 'estrato': s, 'editorial': b.get('editorial'),
                    'fallos': [('error-script', repr(e))]}
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(job, sample))
    # sinopsis repetidas entre fichas
    by = defaultdict(list)
    for r in res:
        if r.get('syn'):
            k = norm(r['syn']).lower()
            if r.get('title'):
                k = k.replace(r['title'].lower(), '{T}')
            if r.get('author'):
                k = k.replace(r['author'].lower(), '{A}')
            by[k].append(r)
    for k, rs in by.items():
        if len(rs) > 1:
            for r in rs:
                r['fallos'].append(('sinopsis-repetida', f'{len(rs)} fichas'))
    cnt = Counter(); fichas = defaultdict(list)
    for r in res:
        for cls, det in r['fallos']:
            cnt[cls] += 1
            fichas[cls].append((r['url'], det))
    tot = {'enlaces_amazon': sum(r.get('n_amz', 0) for r in res), 'portadas_distintas': len(cache['img']),
           'rutas_internas_distintas': len(cache['lnk']), 'relacionados': sum(r.get('n_rel', 0) for r in res)}
    summary = {'totales': tot, 'n': len(res), 'estratos': Counter(r['estrato'] for r in res),
               'fichas_con_fallo': sum(1 for r in res if r['fallos']),
               'clases': {k: {'casos': v, 'fichas': len({u for u, _ in fichas[k]}),
                              'ejemplos': fichas[k][:5]} for k, v in cnt.most_common()}}
    Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=dict), encoding='utf8')
    print(json.dumps({k: (v['casos'], v['fichas']) for k, v in summary['clases'].items()}, ensure_ascii=False))
    print('fichas con fallo:', summary['fichas_con_fallo'], 'de', len(res))


if __name__ == '__main__':
    main()
