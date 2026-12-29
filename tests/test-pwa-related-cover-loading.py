from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

RELATED = frozenset({'catalogue-related', 'related-books', 'catalogue-related-books'})
# Sin una de estas cadenas no hay sección relacionada que mirar («catalogue-related-books» contiene la primera).
# 29/12: aquí se buscaba con una regex sobre toda la página y se le daba al parser solo el trozo desde la primera
# sección. Ese trozo no está en la caché de eventos (clave = página entera, ya troceada por los demás contratos), así
# que cada una de las 71.000 fichas se tokenizaba en frío y se grababa en caché sin volver a leerse: 822 s de 900 en
# verde y «sin terminar en 900 s» en dos runs de «Contratos del catálogo» (52477742945, 52498750877). Ahora una
# ficha cuyas <img> cumplen pasa sin trocearse (imagenes_conformes); solo las dudosas van al parser, enteras.
MARCAS = ('catalogue-related', 'related-books')


class ImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.related_depth = 0
        self.stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set(a.get('class', '').split())
        related = bool(classes & RELATED)
        self.stack.append((tag, related))
        if related:
            self.related_depth += 1
        if tag == 'img' and self.related_depth:
            self.images.append(a)
        if tag in ('img', 'br', 'hr', 'meta', 'link', 'input', 'source'):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                removed = self.stack[index:]
                self.stack = self.stack[:index]
                self.related_depth -= sum(int(item[1]) for item in removed)
                return

class _PrimeraEtiqueta(HTMLParser):
    """La primera etiqueta de apertura de un texto, con los atributos que vería ImageParser."""

    def __init__(self):
        super().__init__()
        self.tag, self.attrs = None, None

    def handle_starttag(self, tag, attrs):
        if self.tag is None:
            self.tag, self.attrs = tag, dict(attrs)

    handle_startendtag = handle_starttag


IMG_ABRE = re.compile(r'<img\b', re.I)
IMG = re.compile(r'<img\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>', re.I)


def imagenes_conformes(html):
    """True si la página pasa seguro sin trocearla: no tiene sección relacionada, o toda <img> desde la primera marca
    lleva loading="lazy" y no fetchpriority="high". Una imagen de sección relacionada empieza después del class de
    esa sección, y ese class contiene una marca: ninguna queda antes de la primera. False = dudosa (algún <img> que
    la regex no recorta igual o que no cumple): la decide ImageParser con la página entera, como antes."""
    inicio = min((i for i in (html.find(marca) for marca in MARCAS) if i >= 0), default=-1)
    if inicio < 0:
        return True
    tramo = html[inicio:]
    etiquetas = IMG.findall(tramo)
    if len(etiquetas) != len(IMG_ABRE.findall(tramo)):
        return False
    for etiqueta in etiquetas:
        primera = _PrimeraEtiqueta()
        primera.feed(etiqueta)
        primera.close()
        a = primera.attrs
        if primera.tag != 'img' or a.get('loading') != 'lazy' or a.get('fetchpriority') == 'high':
            return False
    return True


class RelatedCoverLoading(unittest.TestCase):
    def test_secondary_covers_are_lazy(self):
        pages = sorted((ROOT / 'recomendaciones/libros').glob('*/index.html'))
        self.assertTrue(pages, 'No se encontraron fichas de libros')
        checked = 0
        for page in pages:
            html = page.read_text(encoding='utf-8')
            if imagenes_conformes(html):
                continue
            parser = ImageParser()
            parser.feed(html)  # la página entera: es la clave con la que la caché de eventos ya la tiene
            for img in parser.images:
                checked += 1
                self.assertEqual(img.get('loading'), 'lazy', f'{page}: portada secundaria {img.get("src")} sin carga diferida')
                self.assertNotEqual(img.get('fetchpriority'), 'high', f'{page}: portada secundaria {img.get("src")} compite con la imagen principal')
        # Las secciones relacionadas pueden contener únicamente enlaces textuales.
        # Si existen imágenes secundarias, se validan en el bucle anterior.

    def test_parser_detects_secondary_covers(self):
        parser = ImageParser()
        parser.feed('<section class="catalogue-related"><img src="/assets/reading-covers/test.webp" loading="lazy"></section>')
        self.assertEqual(len(parser.images), 1)
        self.assertEqual(parser.images[0].get('loading'), 'lazy')
        self.assertNotEqual(parser.images[0].get('fetchpriority'), 'high')

    def test_secondary_covers_reject_eager_loading(self):
        for attributes in ('loading="eager"', '', 'loading="lazy" fetchpriority="high"'):
            with self.subTest(attributes=attributes):
                parser = ImageParser()
                parser.feed('<section class="catalogue-related"><img src="/assets/reading-covers/test.webp" ' + attributes + '></section>')
                self.assertEqual(len(parser.images), 1)
                img = parser.images[0]
                self.assertFalse(img.get('loading') == 'lazy' and img.get('fetchpriority') != 'high')

    def test_atajo_solo_aprueba_lo_que_aprobaria_el_parser(self):
        principal = '<img src="/p.webp" fetchpriority="high" loading="eager">'
        casos = {
            True: (
                '<main>' + principal + '</main>',  # sin sección relacionada
                principal + '<section class="catalogue-related"><img src="/a.webp" loading="lazy"></section>',
                principal + '<section class="related-books"><a href="/x/">X</a></section>',
                principal + "<div class='catalogue-related-books'><IMG SRC=/b.webp LOADING=lazy /></div>",
            ),
            False: (
                '<section class="catalogue-related"><img src="/a.webp"></section>',
                '<section class="catalogue-related"><img src="/a.webp" loading="eager"></section>',
                '<section class="catalogue-related"><img loading="lazy" fetchpriority="high"></section>',
                '<section class="catalogue-related"><img loading="lazy" loading="eager"></section>',
                '<section class="related-books"><img alt="sin cerrar loading="lazy"></section>',  # recorte dudoso
            ),
        }
        for esperado, paginas in casos.items():
            for html in paginas:
                with self.subTest(html=html):
                    self.assertIs(imagenes_conformes(html), esperado)
                    if esperado:  # lo que el atajo aprueba, el parser también
                        parser = ImageParser()
                        parser.feed(html)
                        self.assertTrue(all(i.get('loading') == 'lazy' and i.get('fetchpriority') != 'high'
                                            for i in parser.images))


if __name__ == '__main__':
    unittest.main()
