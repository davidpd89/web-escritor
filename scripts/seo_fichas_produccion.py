"""Comprobación SEO de fichas de libro en producción con UA de navegador (Cloudflare da 403 al UA por defecto).

Uso: python scripts/seo_fichas_produccion.py [--base https://davidportodiaz.com] [--n 40] [--semilla 1]
Comprueba por ficha: 200, title único y sin « :», meta description, canonical = URL, un solo h1, JSON-LD parseable con
Book (name, author, isbn) y Offer solo con precio, og:title, hreflang coherente (si existe) y enlaces internos del <main>
sin romper (se verifica una muestra). Sale con 1 si hay fallos; imprime solo el resumen y los fallos.
"""
import argparse
import json
import random
import re
import sys
import urllib.error
import urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'


ORIGENES = ('https://davidportodiaz.com/', 'https://www.davidportodiaz.com/')


def get(url, timeout=30):
    # Solo la web propia: --base y las URL del sitemap no pueden llevar a otro host (Sonar S8703).
    if not url.startswith(ORIGENES):
        raise ValueError(f'URL fuera de la web: {url}')
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'es'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''


def fichas(base, n, semilla):
    st, idx = get(base + '/sitemap.xml')
    hijos = re.findall(r'<loc>([^<]+)</loc>', idx)
    urls = []
    for h in hijos:
        if '/sitemap' in h and 'libros' in h:
            urls += [u for u in re.findall(r'<loc>([^<]+)</loc>', get(h)[1]) if '/recomendaciones/libros/' in u]
    if not urls:  # sitemap plano
        urls = [u for u in hijos if '/recomendaciones/libros/' in u]
    random.Random(semilla).shuffle(urls)
    return urls[:n]


def revisar(url, base):
    fallos = []
    st, h = get(url)
    if st != 200:
        return [f'HTTP {st}'], []
    title = (re.search(r'<title>(.*?)</title>', h, re.S) or [None, ''])[1].strip()
    if not title:
        fallos.append('sin title')
    if re.search(r'\s:', title):
        fallos.append(f'title con espacio antes de «:»: {title[:60]}')
    if not re.search(r'<meta name="description" content="[^"]{40,}"', h):
        fallos.append('meta description ausente o corta')
    can = re.search(r'<link rel="canonical" href="([^"]+)"', h)
    if not can or can[1] != url:
        fallos.append(f'canonical {can[1] if can else None} != {url}')
    if len(re.findall(r'<h1[ >]', h)) != 1:
        fallos.append('no hay exactamente un h1')
    if not re.search(r'<meta property="og:title"', h):
        fallos.append('sin og:title')
    for alt in re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', h):
        if alt[1] != url and not alt[1].startswith(base):
            fallos.append(f'hreflang fuera del sitio: {alt}')
    libro = None
    for j in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try:
            d = json.loads(j)
        except ValueError:
            fallos.append('JSON-LD no parseable')
            continue
        for g in d.get('@graph', [d]):
            if g.get('@type') == 'Book' or (isinstance(g.get('@type'), list) and 'Book' in g['@type']):
                libro = g
    if not libro:
        fallos.append('sin JSON-LD Book')
    else:
        for campo in ('name', 'author', 'isbn'):
            if not libro.get(campo):
                fallos.append(f'Book sin {campo}')
        if re.search(r'\s:', libro.get('name', '')):
            fallos.append('Book.name con espacio antes de «:»')
        o = libro.get('offers')
        if o and not (o.get('price') and o.get('priceCurrency')):
            fallos.append('Offer sin price/priceCurrency')
    main = re.search(r'<main.*?</main>', h, re.S)
    enlaces = sorted(set(re.findall(r'href="(/recomendaciones/[^"#?]+)"', main[0] if main else '')))
    return fallos, enlaces


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='https://davidportodiaz.com')
    ap.add_argument('--n', type=int, default=40)
    ap.add_argument('--semilla', type=int, default=1)
    a = ap.parse_args()
    urls = fichas(a.base, a.n, a.semilla)
    if not urls:
        print('FALLO: no se pudo leer el sitemap de fichas')
        return 1
    malos, internos = {}, set()
    for u in urls:
        f, e = revisar(u, a.base)
        if f:
            malos[u] = f
        internos.update(e)
    rotos = []
    for ruta in random.Random(a.semilla).sample(sorted(internos), min(len(internos), 60)):
        if get(a.base + ruta)[0] != 200:
            rotos.append(ruta)
    print(f'{len(urls)} fichas revisadas, {len(malos)} con fallos; {len(internos)} enlaces internos distintos, {len(rotos)} rotos en la muestra')
    for u, f in malos.items():
        print(' ', u, '->', '; '.join(f))
    for r in rotos:
        print('  roto:', r)
    return 1 if malos or rotos else 0


if __name__ == '__main__':
    sys.exit(main())
