"""Ficha de sello con la misma tarjeta de libro que el catálogo y sellos sin duplicados por grafía (23/12, «editoriales»).

Antes la ficha de sello pintaba su propia lista (list_book, ul.catalogue-author-books): el mismo libro se veía de una
forma en el catálogo y de otra en su editorial. Ahora las dos usan book_card. Y el contrato de
data/reading-publishers.json rechaza dos sellos que solo se distinguen por la grafía, con la misma clave que el alta.
"""
import importlib.util
import inspect
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_publisher_card', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

PUB = {'slug': 'sello-sur', 'nombre': 'Sello Sur', 'grupo': 'Grupo Faro', 'fuentes': []}


def libros(n, fecha='2020-01-01'):
    return [{'id': str(i), 'slug': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': ['Autora'], 'editorial': 'Sello Sur',
             'editorial_catalogo_slug': 'sello-sur', 'fecha_publicacion': fecha, 'fecha_actualizacion': '2026-12-01',
             'portada_local': f'/assets/portadas/libro-{i}.webp', 'portada_ancho': 320, 'portada_alto': 480,
             'descripcion_breve': f'Sinopsis del libro {i}.'} for i in range(n)]


class PublisherCardTest(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.PUBLISHER_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)

    def test_la_ficha_de_sello_pinta_la_tarjeta_del_catalogo(self):
        books = libros(4)
        page = builder.render_publisher(PUB, self.data, books, self.template)
        anchor = builder.data_anchor(books)
        for i, b in enumerate(builder.publisher_books(PUB, books)):
            self.assertIn(builder.book_card(b, builder.categories(self.data, b), anchor, i > 1), page)
        self.assertEqual(page.count('data-card="libro"'), 4)
        self.assertNotIn('catalogue-list-book', page)
        self.assertNotIn('<ul class="catalogue-author-books">', page)

    def test_la_rejilla_queda_fuera_de_los_extractos_de_busqueda(self):
        page = builder.render_publisher(PUB, self.data, libros(3), self.template)
        self.assertIn('<ul class="catalogue-grid" data-pagefind-ignore>', page)
        self.assertNotIn('data-reading-catalogue', page.split('<main', 1)[1].split('>', 1)[0])  # sin el JS de filtros

    def test_un_solo_componente_de_tarjeta(self):
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertEqual(source.count('data-card="libro"'), 1, 'la tarjeta de libro se escribe solo en book_card')
        self.assertIn('book_card(', inspect.getsource(builder.render_hub))
        self.assertNotIn('list_book(', inspect.getsource(builder.render_publisher))
        self.assertNotIn('_book_items(', inspect.getsource(builder.render_publisher))


class PublisherSpellingContractTest(unittest.TestCase):
    def registro(self, *nombres):
        payload = {'schema_version': 1, 'editoriales': [
            {'slug': builder.re.sub(r'[^a-z]+', '-', n.lower()).strip('-'), 'nombre': n, 'grupo': n,
             'fuentes': [{'titulo': 'Ficha', 'url': 'https://www.todostuslibros.com/libros/x'}], 'fecha_verificacion': '2026-12-01'}
            for n in nombres]}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'reading-publishers.json'
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        return path

    def test_dos_grafias_del_mismo_sello_no_pasan_el_contrato(self):
        for otro in ('Editorial Planeta', 'Planeta, S.A.', 'Ediciones Planeta'):
            with self.subTest(otro=otro), self.assertRaisesRegex(builder.ValidationError, "grafía"):
                builder.load_publisher_records(self.registro('Planeta', otro))

    def test_sellos_distintos_si_pasan(self):
        self.assertEqual(len(builder.load_publisher_records(self.registro('Planeta', 'Planeta Cómic', 'Anagrama'))), 3)


class PublisherSpellingDataTest(unittest.TestCase):
    def test_ningun_sello_del_catalogo_repite_uno_del_directorio(self):
        # Medido el 23/12: «Maeva Ediciones» (catálogo, 0 libros) era «Ediciones Maeva» (directorio). Directorio y
        # catálogo no deben compartir clave: el libro se enlaza al del directorio y no nace otra ficha.
        directory = json.loads((ROOT / 'data/editoriales.json').read_text(encoding='utf-8'))['publishers']
        keys = {builder.publisher_key(n): d['slug'] for d in directory for n in (d.get('name', ''), *d.get('aliases', [])) if builder.publisher_key(n)}
        clash = [(p['slug'], keys[k]) for p in builder.publisher_records(ROOT) if (k := builder.publisher_key(p['nombre'])) in keys]
        self.assertEqual(clash, [])


if __name__ == '__main__':
    unittest.main()
