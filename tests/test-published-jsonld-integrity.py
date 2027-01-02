import json
import os
import unicodedata
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)
from urllib.parse import urlsplit
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from campos_ficha_amazon import PERSONAS_CON_FUENTE, personas_con_fuente  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
import jsonld_reglas  # noqa: E402  (reglas compartidas con scripts/auditar_jsonld_produccion.py)

ROOT = Path(__file__).resolve().parents[1]

class Scripts(HTMLParser):
    SOLO = ('script',)

    def __init__(self):
        super().__init__()
        self.active = False
        self.blocks = []
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type', '').lower() == 'application/ld+json':
            self.active = True
            self.blocks.append('')
    def handle_data(self, data):
        if self.active:
            self.blocks[-1] += data
    def handle_endtag(self, tag):
        if tag == 'script':
            self.active = False

def nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from nodes(item)
    elif isinstance(value, dict):
        yield value
        if '@graph' in value:
            yield from nodes(value['@graph'])

def _clave(nombre):
    """Sin mayúsculas ni tildes: Amazon firma «DANIEL CASADO RODRIGUEZ» y la ficha escribe «Daniel Casado Rodríguez»."""
    letras = unicodedata.normalize('NFKD', str(nombre or '').casefold())
    return ' '.join(''.join(c for c in letras if not unicodedata.combining(c)).split())


def personas_incumplen(node, libro):
    """Fallos de `translator`/`illustrator` de un Book (D4 tarea 8): cada uno es un Person con nombre, no vacío, que
    no es un autor del Book y que el catálogo guarda con su fuente (`<campo>_fuente`). `libro` es el del catálogo (o
    None si no se encuentra: entonces ninguna persona tiene fuente)."""
    out = []
    autores = {_clave(a.get('name')) for a in node.get('author') or [] if isinstance(a, dict)}
    for campo, prop in PERSONAS_CON_FUENTE.items():
        if prop not in node:
            continue
        valor = node[prop]
        personas = valor if isinstance(valor, list) else [valor]
        if not personas:
            out.append(f'{prop} vacío')
        con_fuente = {_clave(n) for n in personas_con_fuente(libro or {}, campo)}
        for x in personas:
            nombre = x.get('name') if isinstance(x, dict) else None
            if not (isinstance(x, dict) and x.get('@type') == 'Person' and isinstance(nombre, str) and nombre.strip()):
                out.append(f'{prop} sin Person con nombre: {x!r}')
            elif _clave(nombre) in autores:
                out.append(f'{prop} con el nombre del autor: {nombre}')
            elif _clave(nombre) not in con_fuente:
                out.append(f'{prop} sin fuente guardada: {nombre}')
    return out


_LIBROS = None


def libro_de(path):
    """Libro del catálogo con esa ficha (/recomendaciones/libros/<slug>/), cargado solo si hace falta y con los nombres
    como los pinta la web (`presentar_nombres`): desde #3619 la ficha dice «Javier Calvo Perales» aunque el dato guarde
    «JAVIER; CALVO PERALES», y comparar con el dato crudo daba 117 «sin fuente guardada» falsos (01/01/2027)."""
    global _LIBROS
    if _LIBROS is None:
        import importlib.util  # noqa: PLC0415
        import portada_provisional  # noqa: PLC0415
        import reading_catalogue_store  # noqa: PLC0415
        spec = importlib.util.spec_from_file_location('jsonld_integrity_builder', ROOT / 'scripts/build-reading-catalogue.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        data = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        libros = builder.presentar_nombres([b for b in data.get('libros') or [] if portada_provisional.en_la_web(b)])  # como la web
        _LIBROS = {f"/recomendaciones/libros/{b['slug']}/": b for b in libros if b.get('slug')}
    return _LIBROS.get(path)


class PersonasConFuente(unittest.TestCase):
    FUENTE = {'origen': 'amazon_ficha_firma', 'url': 'https://www.amazon.es/dp/B000000000', 'fecha': '2026-12-23'}

    def libro(self, **extra):
        return {'id': 'x', 'autores': ['Autora Uno'], **extra}

    def book(self, **extra):
        return {'@type': 'Book', 'author': [{'@type': 'Person', 'name': 'Autora Uno'}], **extra}

    def test_con_fuente_pasa(self):
        libro = self.libro(traductores=['Tra Duce'], traductores_fuente=self.FUENTE,
                           ilustradores=['Ilu Stra'], ilustradores_fuente=self.FUENTE)
        node = self.book(translator=[{'@type': 'Person', 'name': 'Tra Duce'}], illustrator=[{'@type': 'Person', 'name': 'Ilu Stra'}])
        self.assertEqual(personas_incumplen(node, libro), [])

    def test_sin_fuente_falla(self):
        node = self.book(translator=[{'@type': 'Person', 'name': 'Tra Duce'}])
        self.assertEqual(personas_incumplen(node, self.libro(traductores=['Tra Duce'])), ['translator sin fuente guardada: Tra Duce'])
        self.assertEqual(personas_incumplen(node, None), ['translator sin fuente guardada: Tra Duce'])
        # 01/01/2027 (run 53101384760): la ficha pone las tildes que la firma de Amazon no lleva.
        con_tilde = {'@type': 'Book', 'translator': {'@type': 'Person', 'name': 'Daniel Casado Rodríguez'}}
        self.assertEqual(personas_incumplen(con_tilde, self.libro(traductores=['DANIEL CASADO RODRIGUEZ'], traductores_fuente=self.FUENTE)), [])

    def test_vacio_o_autor_falla(self):
        libro = self.libro(ilustradores=['Autora Uno'], ilustradores_fuente=self.FUENTE)
        self.assertEqual(personas_incumplen(self.book(illustrator=[]), libro), ['illustrator vacío'])
        self.assertEqual(personas_incumplen(self.book(illustrator=[{'@type': 'Person', 'name': ' '}]), libro)[0][:28], 'illustrator sin Person con n')
        self.assertEqual(personas_incumplen(self.book(illustrator=[{'@type': 'Person', 'name': 'autora  uno'}]), libro),
                         ['illustrator con el nombre del autor: autora  uno'])

    def test_sin_personas_no_hay_nada_que_comprobar(self):
        self.assertEqual(personas_incumplen(self.book(), None), [])


class Reglas(unittest.TestCase):
    """Cada clase de error de `jsonld_reglas` (auditoría de producción 23/12/2026) se detecta y lo válido pasa."""

    def errores(self, *nodos):
        return {c for c, _ in jsonld_reglas.errores_pagina([json.dumps({'@context': 'https://schema.org', '@graph': list(nodos)})])}

    def test_vocabulario(self):
        self.assertEqual(self.errores({'@type': 'Libro', 'name': 'x'}), {'tipo-desconocido'})
        self.assertIn('propiedad-desconocida', self.errores({'@type': 'Book', 'name': 'x', 'author': 'A', 'colour': 'r'}))
        self.assertEqual(self.errores({'@type': 'WebPage', 'isbn': '1'}), {'propiedad-fuera-de-tipo'})
        self.assertEqual(self.errores({'@type': 'Book', 'name': 'x', 'author': 'A', 'bookFormat': 'https://schema.org/Tapa'}),
                         {'enumeracion-desconocida'})
        self.assertEqual(self.errores({'@type': 'WebSite', 'name': 'x', 'potentialAction': {
            '@type': 'SearchAction', 'target': 'https://x/?q={q}', 'query-input': 'required name=q'}}), set())
        # 28/12: el papel de un actor va en un PerformanceRole que repite «actor»; fuera de ahí sigue siendo un error.
        papel = {'@type': 'PerformanceRole', 'actor': {'@type': 'Person', 'name': 'Ana'}, 'characterName': 'Katniss'}
        for reparto in (papel, [papel]):
            self.assertEqual(self.errores({'@type': 'Movie', 'name': 'x', 'actor': reparto}), set())
        self.assertEqual(self.errores({'@type': 'Movie', 'name': 'x', 'director': papel}), {'propiedad-fuera-de-tipo'})

    def test_book_y_listas(self):
        self.assertEqual(self.errores({'@type': 'Book', '@id': 'https://x/#b', 'name': 'x', 'url': 'https://x/', 'image': 'i'}),
                         {'book-sin-author'})
        # Autor por referencia, antología con contributor, mención y edición en workExample: válidos.
        self.assertEqual(self.errores(
            {'@type': 'Book', 'name': 'x', 'author': {'@id': 'https://x/#p'},
             'workExample': [{'@type': 'Book', '@id': 'https://x/e/#book', 'isbn': '9788400000000'}]},
            {'@type': 'Book', 'name': 'Antología', 'image': 'i', 'contributor': {'@id': 'https://x/#p'}},
            {'@type': 'Book', 'name': 'Tema', 'url': 'https://x/t/'}), set())
        self.assertEqual(self.errores({'@type': 'ItemList', 'itemListElement': [{'@type': 'ListItem', 'position': 1, 'name': 'z'}]}),
                         {'itemlist-sin-url-ni-item'})
        self.assertEqual(self.errores({'@type': 'ItemList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'z', 'item': {'@type': 'Book', 'name': 'z'}},
            {'@type': 'ListItem', 'position': 2, 'name': 'P', 'item': {'@type': 'Place', 'name': 'P'}}]}), set())

    def test_google(self):
        self.assertEqual(self.errores({'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 2, 'name': 'a'}, {'@type': 'ListItem', 'position': 2, 'name': 'b'}]}),
            {'breadcrumb-posicion', 'breadcrumb-sin-item'})
        self.assertEqual(self.errores({'@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': 'q'}]}), {'faq-sin-respuesta'})
        self.assertEqual(self.errores({'@type': 'Offer', 'price': 'gratis', 'priceCurrency': 'EUR'}), {'offer-precio-no-numerico'})
        self.assertEqual(self.errores({'@type': 'Organization', 'url': 'https://x/'}), {'persona-u-organizacion-sin-name'})
        self.assertEqual(self.errores({'@type': 'AggregateRating', 'ratingValue': 4}), {'valoracion-en-jsonld'})

    def test_duplicados_y_json(self):
        self.assertEqual(self.errores({'@type': 'Person', '@id': '#p', 'name': 'A'}, {'@type': 'Person', '@id': '#p', 'name': 'B'}),
                         {'id-contradictorio'})
        b = json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Inicio', 'item': 'https://x/'}]})
        self.assertEqual({c for c, _ in jsonld_reglas.errores_pagina([b, b])}, {'breadcrumb-duplicada', 'bloque-duplicado'})
        self.assertEqual({c for c, _ in jsonld_reglas.errores_pagina(['{"@context":'])}, {'json-invalido'})

    def test_paridad_con_html_visible(self):
        book = {'@type': 'Book', 'name': 'El faro', 'url': 'https://x/l/', 'author': [{'@type': 'Person', 'name': 'Ana Ruiz'}],
                'isbn': '9788400000001', 'datePublished': '2024-05-01',
                'offers': {'@type': 'Offer', 'price': '18.90', 'priceCurrency': 'EUR'}}
        html = ('<script type="application/ld+json">' + json.dumps(book) + '</script>'
                '<h1>El faro</h1><p>Ana Ruiz · ISBN 978-84-0000000-1 · 2024 · 18,90 €</p>')
        textos = jsonld_reglas.bloques(html)
        self.assertEqual(jsonld_reglas.paridad(html, jsonld_reglas.libros(textos, 'https://x/l/')), [])
        self.assertEqual(jsonld_reglas.libros(textos, 'https://x/otra/'), [])
        mal = html.replace('<h1>El faro</h1>', '<h1>Otro libro</h1>').replace('18,90', '20,00')
        self.assertEqual({c for c, _ in jsonld_reglas.paridad(mal, jsonld_reglas.libros(textos, 'https://x/l/'))},
                         {'paridad-titulo', 'paridad-precio'})


def _problema_bloque(url, number, block):
    """(problema o None, Book con traductor/ilustrador) de un bloque JSON-LD."""
    try:
        value = json.loads(block)
    except ValueError as exc:
        return f'{url}: bloque {number} con JSON inválido: {exc}', []
    if not isinstance(value, (dict, list)):
        return f'{url}: JSON-LD raíz inválida', []
    objects = list(nodes(value))
    if not objects:
        return f'{url}: JSON-LD vacío', []
    contexts = [x.get('@context') for x in objects if '@context' in x]
    if not any(isinstance(c, str) and c.rstrip('/') in ('https://schema.org', 'http://schema.org') for c in contexts):
        return f'{url}: bloque {number} sin contexto Schema.org', []
    return None, [node for node in objects
                  if node.get('@type') in ('Book', ['Book', 'Product']) and any(p in node for p in PERSONAS_CON_FUENTE.values())]


def analizar_pagina(url):
    """(url, ruta, fallos de jsonld_reglas, [(nº de bloque, problema, Book con personas)]) o None si no hay página.

    Sin catálogo: los Book con traductor o ilustrador vuelven al proceso principal, que es el único que lo carga."""
    path = urlsplit(url).path
    file = ROOT / (path.lstrip('/') + 'index.html' if path.endswith('/') else path.lstrip('/'))
    if not file.is_file():
        return None
    html = file.read_text(encoding='utf-8')
    parser = Scripts()
    parser.feed(html)
    # Vocabulario schema.org, mínimos de Google, duplicados y paridad del Book con el HTML visible.
    de_pagina = (jsonld_reglas.errores_pagina(parser.blocks)
                 + jsonld_reglas.paridad(html, jsonld_reglas.libros(parser.blocks, url)))
    return url, path, de_pagina, [(n, *_problema_bloque(url, n, b)) for n, b in enumerate(parser.blocks, 1)]


def repartir(funcion, urls):
    """`funcion` sobre cada url, en orden, sin las None. 31/12: en serie, las ~71.000 páginas tardaban 470 s en un
    runner normal y no acabaron en 900 s en uno lento (runs 52918780983 y 52919836930): en Actions, un proceso por núcleo."""
    procesos = (os.cpu_count() or 1) if os.environ.get('GITHUB_ACTIONS') == 'true' else 1
    if procesos == 1:
        return [r for r in map(funcion, urls) if r]
    with ProcessPoolExecutor(max_workers=procesos) as pool:
        return [r for r in pool.map(funcion, urls, chunksize=64) if r]


class TestJsonLd(unittest.TestCase):
    def test_jsonld_on_published_pages(self):
        urls = sitemap_urls.locs(ROOT)
        checked = 0
        fallos: dict[str, list[str]] = {}
        de_libros: dict[str, str] = {}  # 27/12: sin nombrar libros, un dato mal puesto tumbó la carga entera (5.256 altas)
        for url, path, de_pagina, bloques in repartir(analizar_pagina, urls):
            for codigo, detalle in de_pagina:
                fallos.setdefault(codigo, []).append(f'{path} {detalle}')
                if path.startswith('/recomendaciones/libros/') and (libro := libro_de(path)):
                    de_libros.setdefault(libro['id'], f'JSON-LD {codigo}: {detalle}')
            for number, problema, con_personas in bloques:
                with self.subTest(url=url, block=number):
                    if problema:
                        self.fail(problema)
                    for node in con_personas:
                        self.assertEqual(personas_incumplen(node, libro_de(path)), [], f'{url}: translator/illustrator')
                    checked += 1
        self.assertGreater(checked, 0, 'Ningún JSON-LD publicado fue analizado')
        resumen = '\n'.join(f'{c}: {len(v)} (p. ej. {"; ".join(v[:3])})' for c, v in sorted(fallos.items(), key=lambda kv: -len(kv[1])))
        if de_libros:
            print(resumen)
        incumplen('JSON-LD publicado válido', de_libros)
        self.assertEqual(fallos, {}, 'JSON-LD publicado con errores (ver scripts/jsonld_reglas.py):\n' + resumen)

if __name__ == '__main__':
    unittest.main()