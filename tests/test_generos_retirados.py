"""Las páginas de género propias (/recomendaciones/generos/) se retiraron el 24/12/2026 y no pueden volver por descuido.

- Cada URL antigua (con y sin barra final, y su RSS) redirige con un 301 a una página que se publica; nunca a un 404 ni
  a otra redirección.
- Si una categoría se queda sin página, el destino sube a su tipo de libro y, si tampoco, al catálogo.
- Las reglas solo van en el Worker del núcleo, que es quien atiende /recomendaciones/generos/.
- Nada de lo que se genera o se escribe a mano enlaza ya a esas URL.
- Los libros de una página de categoría salen una sola vez en ella (antes lo vigilaba la de género)."""
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reparto_workers as rw  # noqa: E402

spec = importlib.util.spec_from_file_location('catalogue_builder_retirados', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

RETIRADOS = json.loads((ROOT / 'config/generos-retirados.json').read_text(encoding='utf-8'))['generos']
BASE = '/recomendaciones/generos/'


def tabla(reglas):
    return {origen: destino for origen, destino, codigo in (r.split() for r in reglas) if codigo == '301'}


class RedireccionesTest(unittest.TestCase):
    def todos(self, *categorias):
        return ['recomendaciones/index.html', 'recomendaciones/novedades.xml', 'recomendaciones/categorias/index.html',
                *(f'recomendaciones/categorias/{c}/index.html' for c in categorias)]

    def test_each_old_url_goes_to_its_category(self):
        reglas = rw.reglas_generos(self.todos(*{c for c in RETIRADOS.values() if c}))
        t = tabla(reglas)
        for slug, categoria in RETIRADOS.items():
            destino = f'/recomendaciones/categorias/{categoria}/' if categoria else '/recomendaciones/'
            self.assertEqual(t[BASE + slug + '/'], destino, slug)
            self.assertEqual(t[BASE + slug], destino, slug)
            self.assertEqual(t[BASE + slug + '/feed.xml'], '/recomendaciones/novedades.xml')
        self.assertEqual(t['/recomendaciones/generos'], '/recomendaciones/categorias/')
        self.assertEqual(reglas[-1], '/recomendaciones/generos/* /recomendaciones/categorias/ 301')  # el comodín, al final
        self.assertFalse([d for d in t.values() if d.startswith(BASE)], 'cadena de redirecciones')

    def test_destination_falls_back_to_a_published_page(self):
        def destino(*categorias):
            return tabla(rw.reglas_generos(self.todos(*categorias), {'terror': 'novela/terror'}))[BASE + 'terror/']
        self.assertEqual(destino('novela', 'novela/terror'), '/recomendaciones/categorias/novela/terror/')
        self.assertEqual(destino('novela'), '/recomendaciones/categorias/novela/')
        self.assertEqual(destino(), '/recomendaciones/')
        self.assertEqual(rw.reglas_generos(['index.html']), [])  # una web sin catálogo no lleva reglas

    def test_old_urls_and_destinations_live_in_the_core_worker(self):
        plan = rw.leer_plan()
        indice = rw.indice_prefijos(plan)
        for url in ['recomendaciones/generos/', 'recomendaciones/generos/fantasia/', 'recomendaciones/categorias/novela/fantasia/']:
            self.assertEqual(rw.worker_de_url(url, indice, plan['nucleo']), plan['nucleo'], url)


class CatalogoRealTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.pages = builder.category_pages(cls.data, cls.books)
        cls.tree = builder.amazon_categories(cls.data, cls.books)

    def test_every_destination_is_a_category_of_the_tree(self):
        """Un destino mal escrito no se nota (cae al tipo de libro): aquí se compara con el árbol real."""
        nodes = {n['key'] for t in self.tree for n in [t] + t['generos']}
        self.assertEqual({c for c in RETIRADOS.values() if c} - nodes, set())

    def test_categories_with_a_page_list_each_book_once(self):
        for c in [p for p in self.pages if p['key'] in set(RETIRADOS.values())]:
            html = builder.render_category(c, self.data, self.books, self.template)
            hrefs = re.findall(r'class="catalogue-related__cover" href="([^"]+)"', html)
            self.assertTrue(hrefs, c['key'])
            self.assertEqual(len(hrefs), len(set(hrefs)), c['key'] + ': libro repetido en las listas')
            self.assertNotIn(BASE, html)
            self.assertLessEqual(len(re.search(r'<title>(.*?)</title>', html)[1]), 75)

    def test_titles_of_the_pages_are_unique(self):
        titles = [c['title'] for c in self.pages]
        self.assertEqual(sorted({t for t in titles if titles.count(t) > 1}), [])


class SinEnlacesTest(unittest.TestCase):
    def test_nothing_links_to_the_retired_pages(self):
        """HTML versionado, menús, registro y generador. Quedan fuera los informes y quien trata la URL antigua como tal."""
        salida = subprocess.run(['git', 'grep', '-l', '-E', r'recomendaciones/generos|reading-(genre-|index-generos)', '--', '*.html', '*.json', '*.tmpl', '*.txt', 'assets/*.js',
                                 'qa/*.mjs', ':!.ci', ':!config/generos-retirados.json', ':!config/categorias-amazon-seo.json', ':!assets/404-redirect.js',
                                 ':!tests/*', ':!data/reading-*'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        self.assertIn(salida.returncode, (0, 1), salida.stderr)
        self.assertEqual(salida.stdout.split(), [])


class FechasTest(unittest.TestCase):
    def test_month_or_year_only_release_is_not_counted_as_published(self):
        self.assertFalse(builder.is_released({'fecha_publicacion_parcial': '2027-03'}, '2026-11-28'))
        self.assertFalse(builder.is_released({'anio_publicacion': 2027}, '2026-11-28'))
        self.assertTrue(builder.is_released({'fecha_publicacion_parcial': '2026-10'}, '2026-11-28'))
        self.assertTrue(builder.is_released({'fecha_publicacion': '2026-11-28'}, '2026-11-28'))
        self.assertFalse(builder.is_released({}, '2026-11-28'))

    def test_page_date_follows_release_and_end_of_novelty(self):
        books = [{'fecha_actualizacion': '2026-11-01', 'fecha_publicacion': '2026-11-20'},
                 {'fecha_actualizacion': '2026-11-01', 'fecha_publicacion': '2026-10-01'},
                 {'fecha_actualizacion': '2026-11-01', 'fecha_publicacion': '2027-01-10'}]
        self.assertEqual(builder.genre_modified(books, '2026-11-25'), '2026-11-20')  # salida del primero
        self.assertEqual(builder.genre_modified(books, '2026-12-25'), '2026-12-21')  # deja de ser novedad
        self.assertEqual(builder.genre_modified(books, '2026-10-15'), '2026-11-01')  # solo la ficha




class AutoresRetiradosTest(unittest.TestCase):
    """Las fichas de autor retiradas (#2983, #2989) daban 404: cada una redirige con un 301 a su ficha buena."""
    RETIRADAS = json.loads((ROOT / 'data/reading-author-retirements.json').read_text(encoding='utf-8'))['retiradas']

    def publicadas(self):
        herederas = {h for r in self.RETIRADAS for h in r['sustituidaPor']}
        return ['recomendaciones/autores/index.html', *(h.strip('/') + '/index.html' for h in herederas)]

    def test_each_retired_author_goes_to_a_published_page_in_one_hop(self):
        todos = self.publicadas()
        reglas = tabla(rw.reglas_autores(todos))
        for r in self.RETIRADAS:
            destino = reglas[r['url']]
            # Sin herederas (su libro también se retiró) la dirección vieja va al índice de autores.
            self.assertIn(destino, r['sustituidaPor'] or ['/recomendaciones/autores/'], r['url'])
            self.assertIn(destino.strip('/') + '/index.html', todos)
            self.assertNotIn(destino, reglas, 'sin cadenas: ' + r['url'])
            self.assertEqual(reglas[r['url'].rstrip('/')], destino)

    def test_split_signature_goes_to_the_closest_slug(self):
        reglas = tabla(rw.reglas_autores(self.publicadas()))
        self.assertEqual(reglas['/recomendaciones/autores/homer/'], '/recomendaciones/autores/homero/')
        self.assertEqual(reglas['/recomendaciones/autores/ana-oncina-tortosa/'], '/recomendaciones/autores/ana-oncina/')

    def test_unpublished_heirs_fall_back_to_the_author_index_and_live_pages_are_kept(self):
        retiradas = [{'url': '/recomendaciones/autores/a/', 'sustituidaPor': ['/recomendaciones/autores/b/']},
                     {'url': '/recomendaciones/autores/c/', 'sustituidaPor': ['/recomendaciones/autores/b/']}]
        todos = ['recomendaciones/autores/index.html', 'recomendaciones/autores/c/index.html']
        reglas = tabla(rw.reglas_autores(todos, retiradas))
        self.assertEqual(reglas['/recomendaciones/autores/a/'], '/recomendaciones/autores/')
        self.assertNotIn('/recomendaciones/autores/c/', reglas)
        self.assertEqual(rw.reglas_autores([], retiradas), [])

    def test_un_sello_unido_a_otro_redirige_a_la_ficha_que_queda(self):
        base = '/recomendaciones/editoriales/'
        retiradas = [{'url': base + 'docecalles-com/', 'sustituidaPor': [base + 'doce-calles/']},
                     {'url': base + 'sin-heredera/', 'sustituidaPor': [base + 'no-publicada/']},
                     {'url': base + 'viva/', 'sustituidaPor': [base + 'doce-calles/']}]
        todos = [base.strip('/') + x for x in ('/index.html', '/doce-calles/index.html', '/viva/index.html')]
        reglas = tabla(rw.reglas_sellos(todos, retiradas))
        self.assertEqual(reglas[base + 'docecalles-com/'], base + 'doce-calles/')
        self.assertEqual(reglas[base + 'sin-heredera'], base)
        self.assertNotIn(base + 'viva/', reglas)
        self.assertEqual(rw.reglas_sellos([], retiradas), [])

    def test_la_pagina_que_sobra_de_un_autor_va_a_su_ficha(self):
        """Juntar ediciones deja a un autor con menos páginas (02/01/2027): la última no puede acabar en 404."""
        b = 'recomendaciones/'
        todos = [f'{b}{r}index.html' for r in ('autores/', 'autores/ana/', 'autores/ana/pagina/2/', 'editoriales/', 'editoriales/sello/')]
        registro = [{'url': f'/{b}{r}'} for r in ('autores/ana/pagina/2/', 'autores/ana/pagina/3/', 'autores/sin-ficha/pagina/2/',
                                                  'autores/pagina/9/', 'editoriales/sello/pagina/2/')]
        self.assertEqual(tabla(rw.reglas_continuaciones(todos, registro)), {
            f'/{b}autores/ana/pagina/3/': f'/{b}autores/ana/', f'/{b}autores/ana/pagina/3': f'/{b}autores/ana/',
            f'/{b}editoriales/sello/pagina/2/': f'/{b}editoriales/sello/', f'/{b}editoriales/sello/pagina/2': f'/{b}editoriales/sello/'})

    def test_la_edicion_retirada_va_a_la_que_queda(self):
        """Al reunir dos ediciones de una obra, la retirada pasaba a 404 (121 fichas el 30/12)."""
        base = 'recomendaciones/libros/'

        def libro(slug, estado='publicado', titulo='Drácula', autor='Bram Stoker'):
            return {'slug': slug, 'estado': estado, 'titulo': titulo, 'autores': [autor]}
        libros = [libro('dracula-1'), libro('dracula-2', 'borrador', 'DRÁCULA', 'Bram Stocker'),
                  libro('cuaderno-3', 'borrador', 'Cuaderno'), libro('dracula-4', 'borrador')]
        todos = [base + 'dracula-1/index.html', base + 'dracula-4/index.html']  # la 4 aún existe en este despliegue
        reglas = tabla(rw.reglas_ediciones(todos, libros))
        self.assertEqual(reglas, {f'/{base}dracula-2/': f'/{base}dracula-1/', f'/{base}dracula-2': f'/{base}dracula-1/'})
        self.assertEqual(rw.reglas_ediciones([], libros), [])

    def test_la_firma_o_el_sello_con_otra_grafia_redirige_a_su_ficha(self):
        """«Fiódor Dostoyevski» daba 404 con 379 impresiones al mes; sin heredera única no se inventa destino."""
        b = 'recomendaciones/'
        todos = [f'{b}{r}index.html' for r in (
            'autores/', 'autores/fiodor-dostoievski/', 'autores/fiodor-dostoievski/pagina/2/', 'autores/ana-perez/',
            'editoriales/', 'editoriales/maeva/')]
        registro = [{'url': f'/{b}{r}'} for r in (
            'autores/', 'autores/fiodor-dostoyevski/', 'autores/fiodor-dostoyevsky/', 'autores/ana-perez/',
            'autores/ana-perea/', 'editoriales/maeva-ediciones/', 'editoriales/ediciones/')]
        reglas = tabla(rw.reglas_otra_grafia(todos, registro, {f'/{b}autores/fiodor-dostoyevsky/'}))
        self.assertEqual({o for o in reglas if o.endswith('/')},
                         {f'/{b}autores/fiodor-dostoyevski/', f'/{b}editoriales/maeva-ediciones/'})
        self.assertIn(f'/{b}autores/fiodor-dostoievski/', str(reglas[f'/{b}autores/fiodor-dostoyevski/']))

    def test_quien_traduce_va_a_la_pagina_de_su_nombre_completo(self):
        """La página del nombre corto se junta con la del completo y daría 404; sin heredera, va a la lista (30/12)."""
        base = 'recomendaciones/traductores/'
        todos = [base + 'index.html', base + 'kirsti-baggethun-kristensen/index.html', base + 'ana-ruiz/index.html']
        registro = [{'url': f'/{base}{s}/', 'status': e} for s, e in
                    # «alberto-ciria» sigue viva en el registro: main no la marca hasta después del despliegue que la retira.
                    (('kirsti-baggethun', 'deprecated'), ('alberto-ciria', 'live'), ('ana-ruiz', 'live'))]
        reglas = tabla(rw.reglas_oficios(todos, registro))
        self.assertEqual(reglas[f'/{base}kirsti-baggethun/'], f'/{base}kirsti-baggethun-kristensen/')
        self.assertEqual(reglas[f'/{base}alberto-ciria/'], f'/{base}')
        self.assertEqual(len(reglas), 4)

    def test_la_saga_que_cambia_de_nombre_lleva_a_la_que_tiene_sus_libros(self):
        """Unir «Doctora Kay Scarpetta» con «Kay Scarpetta» quita una página (01/01/2027); sin heredera, a la lista."""
        base = 'recomendaciones/sagas/'
        todos = [base + 'index.html', base + 'kay-scarpetta/index.html', base + 'otra/index.html']
        html = {todos[1]: ''.join(f'<a href="/recomendaciones/libros/l{n}/">' for n in range(1, 6)),
                todos[2]: '<a href="/recomendaciones/libros/l9/">'}
        libros = [{'slug': f'l{n}', 'estado': 'publicado', 'saga_amazon': {'nombre': nombre, 'numero': n}} for n, nombre in
                  ((1, 'Doctora Kay Scarpetta'), (2, 'Doctora Kay Scarpetta'), (3, 'Kay Scarpetta'), (8, 'Perdida'), (9, 'Perdida'))]
        registro = [{'url': f'/{base}{s}/'} for s in ('doctora-kay-scarpetta', 'kay-scarpetta', 'perdida', 'sin-libros')]
        reglas = tabla(rw.reglas_sagas(todos, html.__getitem__, registro, libros))
        self.assertEqual({o: d for o, d in reglas.items() if o.endswith('/')},
                         {f'/{base}doctora-kay-scarpetta/': f'/{base}kay-scarpetta/', f'/{base}perdida/': f'/{base}',
                          f'/{base}sin-libros/': f'/{base}'})


if __name__ == '__main__':
    unittest.main()
