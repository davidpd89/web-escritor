"""Páginas «Si te gustó X» (/recomendaciones/parecidos/<slug>/): contrato del umbral y de la URL.

Contrato:
- la URL es fija: /recomendaciones/parecidos/ + el slug guardado de la ficha; no cambia si se repara el título y la
  publicación la admite;
- un parecido fiable comparte con el libro un género de Amazon (tipo de libro, primer nivel y género) y, además, la
  franja de edad, el autor o la saga; otra edición de la misma obra no cuenta (la colección entre paréntesis no separa
  obras) ni un libro en otro idioma;
- solo tiene página (y enlace desde la ficha) la ficha con PARECIDOS_MIN parecidos fiables, del piloto
  (PARECIDOS_FASE fichas) y nunca del control de seo_grupos;
- umbral de calidad: la página entra en el sitemap y es indexable solo con PARECIDOS_INDEX_OTROS parecidos de otra
  autoría y PARECIDOS_INDEX_SINOPSIS con sinopsis; si no, noindex y fuera del sitemap y del registro de búsqueda;
- el ItemList del JSON-LD es la lista del HTML, en el mismo orden.
La regla se escribe aquí a mano (títulos esperados), no reutilizando la función probada.
Libros sintéticos: se copia la forma de una ficha publicada y se cambian título, ISBN, autoría, saga y rutas.
"""
import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import seo_grupos  # noqa: E402

spec = importlib.util.spec_from_file_location('catalogue_builder_parecidos', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location('build_sitemap_parecidos', ROOT / 'scripts/build-sitemap.py')
sitemap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sitemap)
spec = importlib.util.spec_from_file_location('publish_reading_refresh_parecidos', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)

# Rutas de Amazon con la forma de data/reading-amazon-rutas.json: «primer nivel|género|subgénero|tipo de libro».
RUTAS = ['fantasia|fantasia-epica||novela', 'fantasia|fantasia-urbana||novela', 'juvenil|fantasia||infantil-y-juvenil',
         'infantil|fantasia||infantil-y-juvenil', 'terror|gotica||novela']
EPICA, URBANA, JUVENIL, INFANTIL, GOTICA = range(len(RUTAS))


def isbn13(n):
    base = '978998' + f'{n:06d}'
    check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10) % 10
    return base + str(check)


class PaginasParecidosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        real = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.base = {k: v for k, v in real.items() if k != 'libros'}
        cls.base['libro_categorias'] = []
        cls.shape = next(b for b in real['libros'] if b['estado'] == 'publicado' and b.get('idioma') == 'es'
                         and b.get('fecha_publicacion', '9999') < '2026-01-01' and builder.portada_provisional.en_la_web(b))
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.tmp = tempfile.TemporaryDirectory()
        cls.saved = builder.AMAZON_ROUTES_PATH

    @classmethod
    def tearDownClass(cls):
        builder.AMAZON_ROUTES_PATH = cls.saved
        cls.tmp.cleanup()

    def setUp(self):
        self.counter = 0
        self.routes = {}

    def isbn(self, control=False):
        """ISBN sintético en el grupo pedido de seo_grupos (control o no), para fijar quién puede entrar al piloto."""
        while True:
            self.counter += 1
            isbn = isbn13(self.counter)
            if (seo_grupos.grupo('isbn-' + isbn) == 'control') == control:
                return isbn

    def book(self, title, ruta, authors=('Autora Uno',), sinopsis=True, idioma='es', edad=None, saga=None, control=False):
        isbn = self.isbn(control)
        b = copy.deepcopy(self.shape)
        for k in ('saga_amazon', 'edad_recomendada', 'sinopsis_breve', 'tambien_compraron', 'tambien_vieron'):
            b.pop(k, None)
        b.update({'id': 'isbn-' + isbn, 'isbn13': isbn, 'slug': builder.slugify(title) + '-' + isbn, 'titulo': title,
                  'autores': list(authors), 'idioma': idioma, 'fecha_publicacion': '2024-03-01', 'anio_publicacion': 2024})
        if sinopsis:
            b['sinopsis_breve'] = 'Sinopsis propia de ' + title + ' con datos suficientes para la ficha del catálogo.'
        if edad:
            b['edad_recomendada'] = edad
        if saga:
            b['saga_amazon'] = {'nombre': saga[0], 'numero': saga[1]}
        self.routes[b['id']] = [ruta]
        return b

    def data(self, books):
        path = Path(self.tmp.name) / f'rutas-{id(books)}.json'
        path.write_text(json.dumps({'schema_version': 1, 'rutas': RUTAS, 'libros': self.routes, 'grandes': [],
                                    'nombres': {'tipo': {'fantasia': 'Fantasía', 'terror': 'Terror', 'juvenil': 'Juvenil', 'infantil': 'Infantil'},
                                                'gen': {'fantasia-epica': 'Fantasía épica', 'fantasia-urbana': 'Fantasía urbana',
                                                        'fantasia': 'Fantasía', 'gotica': 'Gótica'}, 'sub': {}}}), encoding='utf-8')
        builder.AMAZON_ROUTES_PATH = path
        builder.set_route_ages(books)
        return {**self.base, 'libros': books}

    def catalogue(self, sinopsis=True, control=False):
        """Ancla «El reino» (fantasía épica, adulto) con 7 parecidos fiables y los casos que no lo son."""
        anchor = self.book('El reino', EPICA, saga=('El reino', 1), control=control)
        fiables = [self.book(f'Épica {n}', EPICA, authors=(f'Firma {n}',), sinopsis=sinopsis) for n in range(1, 7)]
        fiables.append(self.book('El reino 2', EPICA, saga=('El reino', 2)))  # misma autora y saga: entra
        otros = [
            self.book('El reino (Bolsillo)', EPICA),  # otra edición de la misma obra (colección): no entra
            self.book('El reino (Vintage)', EPICA),
            self.book('Urbana de la autora', URBANA),  # misma autora, otro género de Amazon: no entra
            self.book('Urbana ajena', URBANA, authors=('Otra Firma',)),
            self.book('Epic in English', EPICA, authors=('Firma Inglesa',), idioma='en'),  # otro idioma: no entra
        ]
        return anchor, fiables, otros

    # --- URL ---------------------------------------------------------------------------------------------------

    def test_url_fija_por_slug_y_publicable(self):
        anchor, _, _ = self.catalogue()
        u = builder.parecidos_url(anchor)
        self.assertEqual(u, '/recomendaciones/parecidos/' + anchor['slug'] + '/')
        self.assertRegex(u, r'^/recomendaciones/parecidos/[a-z0-9-]+/$')
        reparado = {**anchor, 'titulo': 'El reino: edición reparada'}
        self.assertEqual(builder.parecidos_url(reparado), u)  # el título no entra en la URL: no cambia al repararlo
        self.assertTrue(publisher.allowed_path(u.lstrip('/') + 'index.html'))
        self.assertFalse(publisher.allowed_path('recomendaciones/parecidos/Con_Mayusculas/index.html'))

    # --- Regla de parecido fiable --------------------------------------------------------------------------------

    def test_regla_de_parecido_fiable(self):
        anchor, fiables, otros = self.catalogue()
        data = self.data([anchor, *fiables, *otros])
        got = [x['titulo'] for x, _, _ in builder.parecidos_de(data, anchor)]
        self.assertEqual(sorted(got), sorted(['Épica 1', 'Épica 2', 'Épica 3', 'Épica 4', 'Épica 5', 'Épica 6', 'El reino 2']))
        kinds = {x['titulo']: kind for x, kind, _ in builder.parecidos_de(data, anchor)}
        self.assertEqual(kinds['El reino 2'], 'saga')
        self.assertEqual(kinds['Épica 1'], 'franja')

    def test_franja_distinta_solo_con_autor_o_saga(self):
        joven = self.book('Joven', JUVENIL, authors=('Firma J',), edad='De 12 a 16 años')
        mismo_autor = self.book('Pequeño del autor', INFANTIL, authors=('Firma J',), edad='De 6 a 8 años')
        ajeno = self.book('Pequeño ajeno', INFANTIL, authors=('Firma K',), edad='De 6 a 8 años')
        par = self.book('Joven ajeno', JUVENIL, authors=('Firma L',), edad='A partir de 12 años')
        data = self.data([joven, mismo_autor, ajeno, par])
        got = {x['titulo']: kind for x, kind, _ in builder.parecidos_de(data, joven)}
        self.assertEqual(got, {'Pequeño del autor': 'autor', 'Joven ajeno': 'franja'})

    # --- Umbral de página y piloto -------------------------------------------------------------------------------

    def test_con_menos_de_seis_no_hay_pagina_ni_enlace(self):
        anchor, fiables, otros = self.catalogue()
        corto = self.book('Gótica sola', GOTICA, authors=('Firma G',))
        vecinos = [self.book(f'Gótica {n}', GOTICA, authors=(f'Firma G{n}',)) for n in range(1, builder.PARECIDOS_MIN)]
        data = self.data([anchor, *fiables, *otros, corto, *vecinos])
        self.assertEqual(len(builder.parecidos_de(data, corto)), builder.PARECIDOS_MIN - 1)
        pilot = builder.parecidos_piloto(data)
        self.assertIn(anchor['id'], pilot)
        self.assertNotIn(corto['id'], pilot)
        self.assertEqual(builder.parecidos_link(data, corto), '')
        self.assertIn('href="' + builder.parecidos_url(anchor) + '"', builder.parecidos_link(data, anchor))
        self.assertTrue(all(len(p) >= builder.PARECIDOS_MIN for p in pilot.values()))

    def test_piloto_tras_la_fase_y_nunca_del_control(self):
        anchor, fiables, otros = self.catalogue(control=True)
        data = self.data([anchor, *fiables, *otros])
        self.assertGreaterEqual(len(builder.parecidos_de(data, anchor)), builder.PARECIDOS_MIN)
        pilot = builder.parecidos_piloto(data)
        self.assertNotIn(anchor['id'], pilot)  # del control: nunca, aunque tenga parecidos de sobra
        self.assertTrue(all(seo_grupos.grupo_libro(i, seo_grupos.ediciones_de_obra()) != 'control' for i in pilot))
        self.assertEqual(builder.parecidos_piloto(data, fase=0), {})
        self.assertLessEqual(len(builder.parecidos_piloto(data, fase=1)), 1)
        self.assertEqual(builder.PARECIDOS_FASE, 50)

    # --- Umbral de calidad: índice y sitemap ---------------------------------------------------------------------

    def render_all(self, data, root):
        pilot = builder.parecidos_piloto(data)
        by_id = {b['id']: b for b in data['libros']}
        for bid, picks in pilot.items():
            page = root / builder.parecidos_url(by_id[bid]).strip('/') / 'index.html'
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(builder.render_parecidos(by_id[bid], picks, data, self.template), encoding='utf-8')
        return pilot, by_id

    def test_umbral_de_calidad_decide_indice_y_sitemap(self):
        for sinopsis, indexable in ((True, True), (False, False)):
            with self.subTest(sinopsis=sinopsis), tempfile.TemporaryDirectory() as tmp:
                self.setUp()
                anchor, fiables, otros = self.catalogue(sinopsis=sinopsis)
                data = self.data([anchor, *fiables, *otros])
                picks = builder.parecidos_de(data, anchor)
                self.assertEqual(builder.parecidos_indexable(picks), indexable)
                pilot, by_id = self.render_all(data, Path(tmp))
                self.assertIn(anchor['id'], pilot)
                urls = [u for u in sitemap.collect_urls(Path(tmp)) if '/recomendaciones/parecidos/' in u]
                expected = builder.SITE + builder.parecidos_url(anchor)
                (self.assertIn if indexable else self.assertNotIn)(expected, urls)
                html = (Path(tmp) / builder.parecidos_url(anchor).strip('/') / 'index.html').read_text(encoding='utf-8')
                self.assertEqual('content="noindex,follow"' in html, not indexable)
                entry = next(e for e in builder.parecidos_registry_entries(pilot, by_id) if e['url'] == builder.parecidos_url(anchor))
                self.assertEqual(entry.get('sitemap', True), indexable)
                self.assertEqual(entry.get('searchIndex', True), indexable)

    def test_umbral_pide_parecidos_de_otra_autoria(self):
        anchor = self.book('Solo la autora', EPICA, authors=('Prolífica',))
        propios = [self.book(f'Prolífica {n}', EPICA, authors=('Prolífica',)) for n in range(1, 9)]
        ajenos = [self.book(f'Ajena {n}', EPICA, authors=(f'Ajena {n}',)) for n in range(1, 3)]
        data = self.data([anchor, *propios, *ajenos])
        picks = builder.parecidos_de(data, anchor)
        self.assertLessEqual(sum(kind != 'franja' for _, kind, _ in picks), builder.PARECIDOS_MISMA_FIRMA)
        self.assertEqual(len(picks), builder.PARECIDOS_MISMA_FIRMA + 2)
        self.assertTrue(len(picks) >= builder.PARECIDOS_MIN and not builder.parecidos_indexable(picks))  # solo 2 ajenas

    def test_item_list_igual_que_el_html(self):
        anchor, fiables, otros = self.catalogue()
        data = self.data([anchor, *fiables, *otros])
        picks = builder.parecidos_de(data, anchor)
        html = builder.render_parecidos(anchor, picks, data, self.template)
        listed = html.split('<ul class="catalogue-related__rejilla">', 1)[1].split('</ul>', 1)[0]
        in_html = list(dict.fromkeys(re.findall(r'<a [^>]*href="(/recomendaciones/libros/[^"#]+/)"', listed)))
        graphs = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
        item_list = next(n for g in graphs for n in g.get('@graph', [g]) if n.get('@type') == 'ItemList')
        self.assertEqual(in_html, [i['url'].removeprefix(builder.SITE) for i in item_list['itemListElement']])
        self.assertEqual(item_list['numberOfItems'], len(picks))
        self.assertIn('<link rel="canonical" href="' + builder.SITE + builder.parecidos_url(anchor) + '"', html)
        self.assertIn('Si te gustó «El reino»', html)


if __name__ == '__main__':
    unittest.main()
