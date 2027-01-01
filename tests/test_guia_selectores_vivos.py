"""Clase del fallo de #2317: un selector de assets/guia-web.js que ya no existe en el HTML que emite el generador.

La guía salta sin avisar el paso cuyo bloque no existe y, con menos de dos pasos, ni pone el botón «?»: lo único que
lo notaba era qa/guia-web-browser.mjs, tarde y sin decir qué selector. Aquí, sin red ni navegador, se genera una
muestra del catálogo con el builder real (tests/reading_muestra.py), se leen las páginas estáticas del repo y se
exige que CADA selector de CADA zona de guia-web.js case con algo en alguna página de su zona.

Los selectores que dependen de los datos o del ancho (no tienen que estar en todas las páginas) se listan en
OPCIONALES con el motivo: lo que no esté ahí y no exista, falla con la zona y el selector.
Se usa un comprobador mínimo propio (clase, id, atributo, :not, :has de un compuesto, descendiente): sin dependencias que CI no tiene.
Un selector con sintaxis que no entiende falla en alto; no se da por bueno.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
sys.path.insert(0, str(RAIZ / 'tests'))
from html_eventos import HTMLParser  # noqa: E402  (scripts/ ya está en sys.path)
GUIA = RAIZ / 'assets' / 'guia-web.js'

# (zona, selector) → motivo por el que puede no estar en la muestra de páginas.
OPCIONALES = {
    ('catalogo', '#section-menu-0'): 'lo monta v1-editorial-interior-v4.js con menu.json',
    ('catalogo', '#section-menu-1'): 'lo monta v1-editorial-interior-v4.js con menu.json',
    ('autor', '#sagas'): 'solo los autores con series',
    ('autor', '#empezar'): 'solo los autores con libros destacados',
    ('autor', '#parecidos'): 'solo los autores con parecidos',
    ('ficha', '#related-books'): 'solo los libros con parecidos',
    ('ficha', '.catalogue-buy-link'): 'solo los libros con enlace de compra',
    ('convocatorias', '.catalogue-views'): 'solo si hay convocatorias cerradas',
    ('novedades-semana', 'section[aria-labelledby^="week-20"]'): 'un día por cada salida de la semana',
    # Con el día fijado por la puerta, la muestra puede no tener salidas esta semana ni anuncios próximos (#2710).
    ('novedades-semana', 'section[aria-labelledby="week-genres"]'): 'solo si hay novedades esta semana',
    ('novedades-semana', 'section[aria-labelledby="week-ahead"]'): 'solo si hay anuncios para las próximas semanas',
}


def zonas_de_la_guia():
    """[(id, regex de ruta, [(selector, título)])] leído del propio guia-web.js."""
    js = GUIA.read_text(encoding='utf-8')
    js = js[js.index('const ZONAS = ['):]
    zonas = []
    for bloque in re.split(r"\n    \{\n      id: '", js)[1:]:
        ident = bloque[:bloque.index("'")]
        ruta = re.search(r"ruta: /(.+)/,\n", bloque).group(1)
        pasos = re.findall(r"^\s*\['([^']+)', '([^']+)',", bloque, flags=re.M)
        zonas.append((ident, re.compile(ruta), pasos))
    return zonas


# ---- comprobador mínimo de selectores sobre HTML --------------------------------------------------------------
VACIOS = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


class Nodo:
    def __init__(self, etiqueta, attrs, padre):
        self.etiqueta, self.attrs, self.padre = etiqueta, dict(attrs), padre
        self.hijos = []
        if padre is not None:
            padre.hijos.append(self)


class Arbol(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.nodos, self.pila = [], []
        self.feed(html)

    def handle_starttag(self, etiqueta, attrs):
        nodo = Nodo(etiqueta, [(k, v or '') for k, v in attrs], self.pila[-1] if self.pila else None)
        self.nodos.append(nodo)
        if etiqueta not in VACIOS:
            self.pila.append(nodo)

    def handle_startendtag(self, etiqueta, attrs):
        self.nodos.append(Nodo(etiqueta, [(k, v or '') for k, v in attrs], self.pila[-1] if self.pila else None))

    def handle_endtag(self, etiqueta):
        for i in range(len(self.pila) - 1, -1, -1):
            if self.pila[i].etiqueta == etiqueta:
                del self.pila[i:]
                return


COMPUESTO = re.compile(r'''
    (?P<tag>^[a-z][a-z0-9-]*)
  | \#(?P<id>[\w-]+)
  | \.(?P<clase>[\w-]+)
  | \[(?P<attr>[\w-]+)(?:(?P<op>\^=|=)"(?P<val>[^"]*)")?\]
  | :not\((?P<no>[^()]*)\)
  | :has\((?P<tiene>[^()\s]*)\)
''', re.X)


def _algun_descendiente(nodo, condiciones):
    pila = list(nodo.hijos)
    while pila:
        d = pila.pop()
        if all(c(d) for c in condiciones):
            return True
        pila.extend(d.hijos)
    return False


def analizar_compuesto(texto):
    condiciones, pos = [], 0
    while pos < len(texto):
        m = COMPUESTO.match(texto, pos)
        if not m or m.end() == pos:
            raise ValueError(f'selector con sintaxis no soportada por el test: {texto!r} (en la posición {pos})')
        pos = m.end()
        if m['tag']:
            condiciones.append(lambda n, t=m['tag']: n.etiqueta == t)
        elif m['id']:
            condiciones.append(lambda n, i=m['id']: n.attrs.get('id') == i)
        elif m['clase']:
            condiciones.append(lambda n, c=m['clase']: c in n.attrs.get('class', '').split())
        elif m['attr']:
            a, op, v = m['attr'], m['op'], m['val']
            if op is None:
                condiciones.append(lambda n, a=a: a in n.attrs)
            elif op == '=':
                condiciones.append(lambda n, a=a, v=v: n.attrs.get(a) == v)
            else:
                condiciones.append(lambda n, a=a, v=v: a in n.attrs and n.attrs[a].startswith(v))
        elif m['tiene']:
            dentro = analizar_compuesto(m['tiene'])
            condiciones.append(lambda n, d=dentro: _algun_descendiente(n, d))
        else:
            dentro = analizar_compuesto(m['no'])
            condiciones.append(lambda n, d=dentro: not all(c(n) for c in d))
    if not condiciones:
        raise ValueError(f'selector vacío: {texto!r}')
    return condiciones


def existe(arbol, selector):
    """True si algún nodo casa con `selector` (compuestos separados por espacios = descendiente)."""
    partes = [analizar_compuesto(p) for p in selector.split()]

    def casa(nodo, k):
        if not all(c(nodo) for c in partes[k]):
            return False
        if k == 0:
            return True
        anc = nodo.padre
        while anc is not None:
            if casa(anc, k - 1):
                return True
            anc = anc.padre
        return False

    return any(casa(n, len(partes) - 1) for n in arbol.nodos)


# ---- páginas --------------------------------------------------------------------------------------------------
def paginas_generadas():
    """{ruta: html} de una muestra del catálogo, con el builder real y sin red."""
    import reading_catalogue_store
    from reading_muestra import rutas_del_builder
    spec = importlib.util.spec_from_file_location('builder_guia_selectores', RAIZ / 'scripts/build-reading-catalogue.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    salidas = rutas_del_builder(builder, RAIZ, reading_catalogue_store.load(RAIZ / 'data/reading-catalogue.json'))
    paginas = {'/' + k[:-len('index.html')]: v for k, v in salidas.items() if k.endswith('/index.html')}
    # /editoriales/ lo escribe build-editoriales.py a partir de data/editoriales.json.
    spec = importlib.util.spec_from_file_location('builder_guia_editoriales', RAIZ / 'scripts/build-editoriales.py')
    editoriales = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = editoriales
    spec.loader.exec_module(editoriales)
    bruto, registros, _ = editoriales.load_and_validate(RAIZ / 'data/editoriales.json', editoriales.site_today())
    paginas['/editoriales/'] = editoriales.render_index(bruto['site'].rstrip('/'), registros, editoriales.site_today())
    return paginas


def paginas_estaticas(zonas):
    """Páginas escritas a mano en el repo que caen en alguna zona (inicio, herramientas, comunidad…)."""
    paginas = {}
    for ruta in ('/', '/libros/', '/comunidad/', '/lectores-beta/', '/herramientas/', '/editoriales/',
                 '/convocatorias-escritores/', '/atlas-literario/'):
        fichero = RAIZ / ruta.strip('/') / 'index.html'
        if fichero.exists():
            paginas[ruta] = fichero.read_text(encoding='utf-8')
    herramientas = sorted((RAIZ / 'herramientas').glob('*/index.html'))
    if herramientas:
        paginas['/herramientas/' + herramientas[0].parent.name + '/'] = herramientas[0].read_text(encoding='utf-8')
    return paginas


# La portada se monta en el navegador (assets/v1-home-editorial-v3.js): lo que no esté en index.html se acepta si el
# script crea un elemento con TODAS las clases del selector.
FUENTES_JS = {'inicio': RAIZ / 'assets' / 'v1-home-editorial-v3.js'}


def lo_crea_el_script(zona, selector):
    fuente = FUENTES_JS.get(zona)
    if not fuente or ' ' in selector or ':' in selector or '[' in selector:
        return False
    clases = re.findall(r'\.([\w-]+)', selector)
    texto = fuente.read_text(encoding='utf-8')
    return bool(clases) and all(re.search(r"['\" ]" + re.escape(c) + r"['\" ]", texto) for c in clases)


def zona_de(ruta, zonas):
    for ident, patron, _ in zonas:
        if ident != 'general' and patron.search(ruta):
            return ident
    return None


def selectores_muertos(zonas, paginas):
    """[(zona, selector, título)] de los pasos cuyo selector no casa en ninguna página de su zona."""
    arboles = {}
    for ruta, html in paginas.items():
        z = zona_de(ruta, zonas)
        if z:
            arboles.setdefault(z, []).append(Arbol(html))
    todos = [a for lista in arboles.values() for a in lista]
    muertos = []
    for ident, _, pasos in zonas:
        paginas_zona = todos if ident == 'general' else arboles.get(ident, [])
        for selector, titulo in pasos:
            if (ident, selector) in OPCIONALES:
                continue
            if not any(existe(a, selector) for a in paginas_zona) and not lo_crea_el_script(ident, selector):
                muertos.append((ident, selector, titulo, len(paginas_zona)))
    return muertos


class MiniSelectoresTest(unittest.TestCase):
    def test_el_comprobador_distingue_lo_que_existe_de_lo_inventado(self):
        a = Arbol('<main><h1>t</h1><section class="tool-panel x"></section><section class="tool-panel tool-caveat">'
                  '</section><ul class="atlas-grid"><li></li></ul><div data-filter="q" aria-labelledby="week-2026"></div>'
                  '<img src="a.png"><nav class="section-context" id="n"></nav></main>')
        for vivo in ('main h1', 'ul.atlas-grid', '[data-filter="q"]', 'section.tool-panel:not(.tool-caveat)',
                     'section.tool-caveat', '[aria-labelledby^="week-20"]', 'nav#n.section-context', 'nav.section-context',
                     'ul:has(li)', 'main:has(nav#n)'):
            self.assertTrue(existe(a, vivo), vivo)
        for muerto in ('main h2', 'ul.atlas-list', '[data-filter="estado"]', 'section.tool-panel.otra',
                       'header.catalogue-hero', '#sagas', '[aria-labelledby^="semana"]', 'li section',
                       'section:has(li)', 'nav:has(main)'):
            self.assertFalse(existe(a, muerto), muerto)
        with self.assertRaises(ValueError):
            existe(a, 'a > b')


def titulos_obligatorios():
    """{zona: títulos} que exige qa/guia-web-browser.mjs (OBLIGATORIOS), de escritorio y de móvil."""
    js = (RAIZ / 'qa' / 'guia-web-browser.mjs').read_text(encoding='utf-8')
    js = js[js.index('const OBLIGATORIOS = {'):]
    js = re.sub(r'^\s*//.*$', '', js[:js.index('\n};')], flags=re.M)
    zonas = {}
    for bloque in re.split(r"\n  (?='?[\w-]+'?: \{)", js)[1:]:
        zona = bloque[:bloque.index(':')].strip("'")
        listas = re.findall(r"(?:escritorio|movil): \[([^\]]*)\]", bloque)
        zonas[zona] = [t for lista in listas for t in re.findall(r"'([^']+)'", lista)]
    return zonas


class TitulosDeLaQA(unittest.TestCase):
    """29/12: se cambiaron títulos en guia-web.js (autores, atlas, convocatorias) y la QA de navegador siguió pidiendo
    los viejos: main en rojo durante días sin que ninguna PR lo dijera."""

    def test_cada_titulo_que_pide_la_qa_existe_en_la_guia(self):
        guia = {ident: {t for _, t in pasos} for ident, _, pasos in zonas_de_la_guia()}
        pedidos = titulos_obligatorios()
        self.assertGreaterEqual(len(pedidos), 15)
        self.assertTrue(all(pedidos.values()), pedidos)
        viejos = [(z, t) for z, titulos in pedidos.items() for t in titulos if t not in guia.get(z, set())]
        self.assertEqual(viejos, [], 'qa/guia-web-browser.mjs pide títulos que assets/guia-web.js ya no tiene')


class GuiaSelectoresVivos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zonas = zonas_de_la_guia()
        cls.paginas = {**paginas_estaticas(cls.zonas), **paginas_generadas()}

    def test_se_leen_todas_las_zonas_con_sus_pasos(self):
        ids = [z[0] for z in self.zonas]
        for esperada in ('inicio', 'catalogo', 'ficha', 'autor', 'autores', 'sellos', 'sello', 'general'):
            self.assertIn(esperada, ids)
        self.assertEqual(len(ids), len(set(ids)))
        for ident, _, pasos in self.zonas:
            self.assertGreaterEqual(len(pasos), 2, f'zona {ident}: se leyeron menos de dos pasos')

    def test_cada_zona_tiene_paginas_de_muestra(self):
        sin = [z[0] for z in self.zonas if z[0] != 'general'
               and not any(zona_de(r, self.zonas) == z[0] for r in self.paginas)]
        self.assertEqual(sin, [], 'zonas de la guía sin ninguna página generada ni estática para comprobarlas: añadir la página a paginas_estaticas')

    def test_ningun_selector_de_la_guia_esta_muerto(self):
        muertos = selectores_muertos(self.zonas, self.paginas)
        self.assertEqual(muertos, [], '\n'.join(
            f'zona «{z}»: el selector {s!r} (paso «{t}») no existe en ninguna de las {n} páginas de muestra; '
            f'la guía saltaría el paso sin avisar. Corregir guia-web.js o, si depende de los datos, añadirlo a OPCIONALES'
            for z, s, t, n in muertos))

    def test_un_selector_inventado_si_se_detecta(self):
        zonas = [(i, p, list(pasos)) for i, p, pasos in self.zonas]
        for k, (ident, patron, pasos) in enumerate(zonas):
            if ident == 'sellos':
                zonas[k] = (ident, patron, pasos + [('header.selector-inventado', 'Inventado')])
        muertos = selectores_muertos(zonas, self.paginas)
        self.assertEqual([m[:3] for m in muertos if m[1] == 'header.selector-inventado'],
                         [('sellos', 'header.selector-inventado', 'Inventado')])


if __name__ == '__main__':
    unittest.main()
