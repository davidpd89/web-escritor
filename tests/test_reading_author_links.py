"""Enlaces de terceros de las fichas de autor: solo se enlaza lo que respondió (check-links de la PR #1546)."""
import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_author_links as links  # noqa: E402


class AuthorLinksTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        (self.root / 'data/reading-author-texts').mkdir(parents=True)
        (self.root / 'data/reading-authors.json').write_text(json.dumps({'autores': [
            {'nombre': 'A', 'identificadores': {'web': 'https://viva.example/'}},
            {'nombre': 'B', 'identificadores': {'web': 'https://caducada.example/'}}]}), encoding='utf-8')
        (self.root / 'data/reading-author-texts/a.json').write_text(json.dumps({'fuentes': [
            {'titulo': 'Bloquea', 'url': 'https://bloquea.example/x'}]}), encoding='utf-8')
        links._cache.clear()
        self.addCleanup(links._cache.clear)

    def fetch(self, url):
        return {'https://viva.example/': 200, 'https://caducada.example/': 'error: SSLError', 'https://bloquea.example/x': 403}[url]

    def test_only_what_answered_is_linked_and_unchecked_never_is(self):
        self.assertFalse(links.alive('https://viva.example/', self.root))  # sin comprobar: no se enlaza
        links.check(self.root, today=date(2026, 11, 23), fetch=self.fetch)
        self.assertTrue(links.alive('https://viva.example/', self.root))
        self.assertFalse(links.alive('https://caducada.example/', self.root))
        self.assertFalse(links.alive('https://bloquea.example/x', self.root))

    def test_publisher_text_sources_are_checked_too(self):
        # Sin esto las fuentes propias de un sello nunca entraban en la caché y salían siempre como texto (#1721).
        (self.root / 'data/reading-publisher-texts').mkdir(parents=True)
        (self.root / 'data/reading-publisher-texts/sello.json').write_text(json.dumps({'fuentes': [
            {'titulo': 'Sello', 'url': 'https://sello.example/'}]}), encoding='utf-8')
        self.assertIn('https://sello.example/', links.urls(self.root))
        links.check(self.root, today=date(2026, 11, 23), fetch=lambda u: 200)
        self.assertTrue(links.alive('https://sello.example/', self.root))

    def test_biography_source_is_checked_and_unlinked_only_when_known_dead(self):
        # 22/12: la nota biográfica de la editorial se pintaba aunque su comprobación diera Timeout (PR #2635).
        authors = json.loads((self.root / 'data/reading-authors.json').read_text(encoding='utf-8'))
        authors['autores'].append({'nombre': 'C', 'biografia_fuente_url': 'https://editorial.example/c'})
        (self.root / 'data/reading-authors.json').write_text(json.dumps(authors), encoding='utf-8')
        self.assertIn('https://editorial.example/c', links.urls(self.root))
        self.assertFalse(links.dead('https://editorial.example/c', self.root))  # sin comprobar: se sigue enlazando
        links.check(self.root, today=date(2026, 11, 23), fetch=lambda u: 'error: TimeoutError')
        self.assertTrue(links.dead('https://editorial.example/c', self.root))

    def test_recent_results_are_reused_and_old_ones_rechecked(self):
        links.check(self.root, today=date(2026, 11, 23), fetch=self.fetch)
        calls = []
        links.check(self.root, today=date(2026, 12, 1), fetch=lambda u: calls.append(u) or 200)
        self.assertEqual(calls, [])
        links.check(self.root, today=date(2027, 1, 1), fetch=lambda u: calls.append(u) or 200)
        self.assertEqual(len(calls), 3)

    def test_the_link_check_and_this_module_agree_on_the_client(self):
        workflow = (ROOT / '.github/workflows/broken-links.yml').read_text(encoding='utf-8')
        self.assertIn(links.USER_AGENT, workflow)
        self.assertIn("--accept '200..=299,429'", workflow)

    def test_our_own_pages_are_not_third_party_links(self):
        (self.root / 'data/reading-publisher-texts').mkdir(parents=True, exist_ok=True)
        (self.root / 'data/reading-publisher-texts/propio.json').write_text(json.dumps({'fuentes': [
            {'titulo': 'Ficha', 'url': links.OWN_SITE + 'recomendaciones/autores/nueva/'}]}), encoding='utf-8')
        self.assertNotIn(links.OWN_SITE + 'recomendaciones/autores/nueva/', links.urls(self.root))
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/autores/nueva/', self.root))
        links._cache.clear()
        (self.root / 'data/reading-authors.json').write_text(json.dumps({'autores': [
            {'nombre': 'Nueva', 'slug': 'nueva'}, {'nombre': 'Sin Portada', 'slug': 'sin-portada'}]}), encoding='utf-8')
        # Ficha de autor solo si firma un libro en la web (portada_provisional.en_la_web): la de quien solo tiene
        # libros con portada provisional no se genera (#2703: 46 enlaces rotos entre coautores).
        (self.root / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [
            {'id': 'a', 'slug': 'a-9780000000001', 'estado': 'publicado', 'autores': ['Nueva']},
            {'id': 'b', 'slug': 'b-9780000000002', 'estado': 'publicado', 'autores': ['Sin Portada'],
             'portada_fuente_url': 'https://www.todostuslibros.com/x.jpg'}]}), encoding='utf-8')
        self.assertTrue(links.alive(links.OWN_SITE + 'recomendaciones/autores/nueva/', self.root))
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/autores/sin-portada/', self.root))
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/libros/b-9780000000002/', self.root))
        # El HTML de la compilación anterior sigue en disco hasta la limpieza: no cuenta (CI de #2703, 23/12).
        viejo = self.root / 'recomendaciones/autores/sin-portada'
        viejo.mkdir(parents=True)
        (viejo / 'index.html').write_text('<html></html>', encoding='utf-8')
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/autores/sin-portada/', self.root))

    def test_own_book_url_not_published_is_not_linked(self):
        # 22/12 (fornax, #2641): una fuente GPT con una URL de ficha propia inventada daba 404 en content-indexes.
        (self.root / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [
            {'id': 'x', 'slug': 'libro-real-9780000000000', 'estado': 'publicado'},
            {'id': 'y', 'slug': 'libro-apartado', 'estado': 'apartado'}]}), encoding='utf-8')
        self.assertTrue(links.alive(links.OWN_SITE + 'recomendaciones/libros/libro-real-9780000000000/', self.root))
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/libros/libro-real-inventado/', self.root))
        self.assertFalse(links.alive(links.OWN_SITE + 'recomendaciones/libros/libro-apartado/', self.root))

    def test_catalogue_pages_do_not_depend_on_disk(self):
        # 22/12 (run 51129597785): una fuente con /recomendaciones/pagina/203/ cambiaba de texto a enlace entre el
        # build y --check porque la página se escribía en medio: la decisión no puede leer el disco.
        pagina = links.OWN_SITE + 'recomendaciones/pagina/203/'
        self.assertFalse(links.alive(pagina, self.root))
        (self.root / 'recomendaciones/pagina/203').mkdir(parents=True)
        (self.root / 'recomendaciones/pagina/203/index.html').write_text('x', encoding='utf-8')
        self.assertFalse(links.alive(pagina, self.root))
        # Lo estático fuera del catálogo sí se mira en disco: no lo genera esta compilación.
        (self.root / 'soy-escritor').mkdir()
        (self.root / 'soy-escritor/index.html').write_text('x', encoding='utf-8')
        self.assertTrue(links.alive(links.OWN_SITE + 'soy-escritor/', self.root))

    def test_every_rendered_author_link_was_checked(self):
        # Las fichas versionadas solo enlazan webs y fuentes de autor que respondieron.
        # Con las mismas reglas que el constructor: la nota biográfica y la Wikipedia del autor se enlazan salvo que
        # se sepan caídas; webs y fuentes de textos, solo si respondieron. Exigir «respondió» a la nota biográfica
        # tumbaba cada PR de textos con un autor nuevo (22/12, #2635: Wikipedia de Abdulrazak Gurnah sin comprobar).
        state = json.loads((ROOT / links.STATE).read_text(encoding='utf-8'))
        autores = json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8')).get('autores', [])
        sin_comprobar_vale = {a.get('biografia_fuente_url') for a in autores} | {
            a.get('identificadores', {}).get('wikipedia') for a in autores}
        # Cada página se lee una vez y sus href van a un índice (682 s en CI al releer todas las fichas por URL caída).
        enlazadas: dict[str, str] = {}
        for page in (ROOT / 'recomendaciones/autores').glob('*/index.html'):
            for href in re.findall(r'href="([^"]*)"', page.read_text(encoding='utf-8')):
                enlazadas.setdefault(href, str(page))
        for url in links.urls(ROOT):
            caida = links.dead(url) if url in sin_comprobar_vale else not links.ok(state.get(url, {}).get('estado'))
            if caida:
                href = url.replace('&', '&amp;')
                self.assertNotIn(href, enlazadas, (url, enlazadas.get(href)))


class OwnBookSourcesTest(unittest.TestCase):
    def test_own_book_source_is_linked_only_if_its_page_is_built(self):
        # fornax (#2641, 22/12): la fuente citaba la URL de antes de reparar el título; viva en producción, rota en la construcción.
        import importlib.util
        spec = importlib.util.spec_from_file_location('build_fuente_interna', ROOT / 'scripts/build-reading-catalogue.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        old, new = builder.SITE + '/recomendaciones/libros/viejo/', builder.SITE + '/recomendaciones/libros/nuevo/'
        links._cache.clear()
        self.addCleanup(links._cache.clear)
        links._cache[links.ROOT / links.STATE] = {old: {'estado': 200}, new: {'estado': 200}}
        builder.PUBLISHED_URLS = {'/recomendaciones/libros/nuevo/'}
        self.assertFalse(builder.source_linkable(old))
        self.assertTrue(builder.source_linkable(new))
        self.assertFalse(builder.source_linkable(builder.SITE + '/recomendaciones/autores/x/'))  # sin comprobar
        builder.PUBLISHED_URLS = None
        # Fuera de una construcción decide reading_author_links.alive: las fichas propias, por own_pages (no por red).
        self.assertEqual(builder.source_linkable(old), links.alive(old))


if __name__ == '__main__':
    unittest.main()
