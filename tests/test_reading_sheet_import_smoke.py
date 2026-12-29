"""La importación de la hoja reproduce el catálogo: lo mismo que content-index-check, antes de abrir la PR.

12/11 (#43184625068): `import-reading-sheet.py --check` solo corría en la CI de la PR y tumbó la carga por
«Libro automático sin registro de ingesta: isbn-9791399280128». Como contrato de datos (familia *_smoke) corre en
check-reading-data antes de la PR y nombra TODOS los libros afectados, no solo el primero: la carga los aparta.
"""
import importlib.util
import json
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
spec = importlib.util.spec_from_file_location('import_reading_sheet', ROOT / 'scripts/import-reading-sheet.py')
sheet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sheet)


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def unregistered(catalogue, state):
    """Libros automáticos (isbn-*) sin el registro que exige la importación (misma regla, sheet.has_intake_record)."""
    return [b['id'] for b in catalogue['libros'] if b['id'].startswith('isbn-') and not sheet.has_intake_record(b, state)]


class SheetImportReproducesCatalogue(unittest.TestCase):
    def test_every_automatic_book_has_its_intake_record(self):
        state_path = ROOT / 'data/reading-intake-state.json'
        state = read('data/reading-intake-state.json') if state_path.exists() else {'items': {}}
        missing = unregistered(catalogue_store.load(ROOT / 'data/reading-catalogue.json'), state)
        self.assertEqual(missing, [], 'Libros automáticos sin registro de ingesta: ' + ' '.join(missing))

    def test_sheet_import_reproduces_the_catalogue(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        try:
            data, _ = sheet.convert(read('data/reading-sheet-snapshot.json'), read('data/reading-import-review.json'),
                                    json.loads(json.dumps(catalogue)), ROOT)
        except ValueError as exc:
            self.fail(str(exc))
        sheet.como_en_la_web(catalogue)  # las de fichas ya publicadas las lleva la próxima carga
        if data != catalogue:
            self.fail('Importación desactualizada: ' + sheet.diferencia(catalogue, data))

    def test_un_nombre_que_la_web_ya_presenta_bien_no_es_un_fallo(self):
        """#2936: la regla de apellidos en mayúsculas llegó antes que los datos y el control se puso rojo."""
        guardado = {'categorias': [], 'libro_categorias': [], 'libros': [{'id': 'isbn-1', 'titulo': 'T', 'estado': 'publicado', 'autores': ['osvaldo cibils']}]}
        sheet.como_en_la_web(guardado)
        self.assertEqual(guardado['libros'][0]['autores'], ['Osvaldo Cibils'])

    def test_una_temporada_en_espera_no_es_un_fallo_y_lo_demas_si(self):
        catalogue = {'categorias': [], 'libros': [{'id': 'isbn-1', 'titulo': 'Cuentos de Halloween', 'estado': 'borrador'}], 'libro_categorias': []}
        self.assertEqual(sheet.como_en_la_web(catalogue), ['isbn-1'])
        self.assertEqual(sheet.como_en_la_web(catalogue), [])  # ya aplicada
        otro = json.loads(json.dumps(catalogue))
        otro['libros'][0]['titulo'] = 'Otro'
        otro['libro_categorias'].append({'libro_id': 'isbn-1', 'categoria_id': 'terror'})
        aviso = sheet.diferencia(catalogue, otro)
        self.assertIn('1 libros (isbn-1) en titulo', aviso)
        self.assertIn("faltan [('isbn-1', 'terror')]", aviso)

    def test_una_regla_nueva_de_veredictos_no_es_un_fallo_y_un_tema_con_materia_se_queda(self):
        """#3434: los temas de estante dejaron de valer en la ficción y main quedó en rojo hasta la próxima carga."""
        import reading_taxonomy as taxonomy
        categorias = [{'id': 'narrativa', 'tipo': 'genero'}, {'id': 'tema-ocio-y-tiempo-libre', 'tipo': 'tema'},
                      {'id': 'tema-religion', 'tipo': 'tema'}]
        guardado = {'categorias': categorias, 'libros': [{'id': 'isbn-1', 'titulo': 'T', 'estado': 'borrador'}],
                    'libro_categorias': [{'libro_id': 'isbn-1', 'categoria_id': c['id']} for c in categorias]}
        with mock.patch.object(taxonomy, 'load_verdicts', return_value={'isbn-1': {'gen': ['narrativa'], 'pub': 'a'}}):
            self.assertEqual(sheet.como_en_la_web(guardado), ['isbn-1'])
            self.assertEqual(sheet.como_en_la_web(guardado), [])  # ya aplicada
        self.assertEqual([r['categoria_id'] for r in guardado['libro_categorias']], ['narrativa', 'tema-religion'])


def sheet_book():
    """Catálogo real + un libro sintético de la hoja (la hoja real ya no tiene libros: se borró el piloto manual)."""
    catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    real = next(b for b in catalogue['libros'] if b['estado'] == 'publicado' and b.get('portada_local'))
    book = dict(json.loads(json.dumps(real)), id='lib-9999', slug='libro-de-la-hoja-de-prueba', estado='borrador')
    # Identidad propia (ISBN ficticio válido) para no chocar con el libro del que se copia.
    book.update(isbn13='9780000000002', amazon_busqueda_isbn='https://www.amazon.es/s?k=9780000000002&tag=davidporto-21')
    catalogue['libros'].insert(0, book)  # la importación pone primero los libros de la hoja
    snapshot = read('data/reading-sheet-snapshot.json')
    headers = snapshot['sheets']['01_LIBROS'][0]
    fields = {'id': 'LIB-9999', 'slug': book['slug'], 'titulo': book['titulo'], 'autor': ' | '.join(book['autores'])}
    snapshot['sheets']['01_LIBROS'] = [headers, [fields.get(h, '') for h in headers]]
    review = dict(read('data/reading-import-review.json'), reviews={})
    return catalogue, book, snapshot, review


class MarketFieldsSurviveTheSheet(unittest.TestCase):
    """26/11: el mercado marcó un libro de la hoja como `publico_amazon` infantil y la hoja lo borraba: contrato roto y cuarentena."""

    def test_market_annotation_on_a_sheet_book_is_reproduced(self):
        catalogue, book, snapshot, review = sheet_book()
        book['publico_amazon'] = 'infantil'
        data, _ = sheet.convert(snapshot, review, json.loads(json.dumps(catalogue)), ROOT)
        got = next(b for b in data['libros'] if b['id'] == book['id'])
        self.assertEqual(got.get('publico_amazon'), 'infantil')

    def test_cover_replaced_by_the_market_on_a_sheet_book_is_reproduced(self):
        catalogue, book, snapshot, review = sheet_book()
        book.update(portada_sustituida=True, portada_fuente_url='https://m.media-amazon.com/images/I/x.jpg',
                    autorizacion_o_base_uso='Portada de la ficha de Amazon', portada_fecha_revision='2026-11-26')
        data, _ = sheet.convert(snapshot, review, json.loads(json.dumps(catalogue)), ROOT)
        got = next(b for b in data['libros'] if b['id'] == book['id'])
        for key in sheet.COVER_REPLACEMENT_FIELDS:
            self.assertEqual(got.get(key), book.get(key), key)

    def test_every_key_the_market_writes_is_classified(self):
        import ast
        tree = ast.parse((ROOT / 'scripts/reading_amazon_market.py').read_text(encoding='utf-8'))
        written = set()
        for node in ast.walk(tree):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else []
            for t in targets:
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == 'book'                         and isinstance(t.slice, ast.Constant) and isinstance(t.slice.value, str):
                    written.add(t.slice.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)                     and node.func.value.id == 'book' and node.func.attr in ('pop', 'setdefault', 'update'):
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Constant) and isinstance(first.value, str) and node.func.attr != 'update':
                    written.add(first.value)
                if node.func.attr == 'update':
                    # book.update({'x': ...}) y book.update(x=...) también escriben (CodeRabbit #1597).
                    if isinstance(first, ast.Dict):
                        written |= {k.value for k in first.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
                    written |= {kw.arg for kw in node.keywords if kw.arg}
        known = set(sheet.AMAZON_FIELDS) | set(sheet.MARKET_FIELDS) | set(sheet.SHEET_FIELDS_TOUCHED_BY_MARKET) | set(sheet.COVER_REPLACEMENT_FIELDS)
        self.assertEqual(sorted(written - known), [], 'Clasifica en import-reading-sheet.py los campos nuevos del mercado')


class UnregisteredRule(unittest.TestCase):
    def test_names_every_automatic_book_without_record(self):
        catalogue = {'libros': [{'id': 'lib-0001'}, {'id': 'isbn-1', 'isbn13': '1'}, {'id': 'isbn-2', 'isbn13': '2'},
                                {'id': 'isbn-3', 'isbn13': '3'}]}
        state = {'items': {'isbn13:1': {'estado_ingesta': 'publicado', 'libro_id': 'isbn-1'},
                           'isbn13:2': {'estado_ingesta': 'pendiente', 'libro_id': 'isbn-2'}}}
        self.assertEqual(unregistered(catalogue, state), ['isbn-2', 'isbn-3'])



class OneBadBookDoesNotSinkTheBatch(unittest.TestCase):
    """#1370: un libro con `numero_paginas` ilegible tumbaba toda la importación sin nombrarlo."""

    def _convert(self, mutate):
        catalogue, _, snapshot, review = sheet_book()
        mutate(snapshot)
        return catalogue, sheet.convert(snapshot, review, json.loads(json.dumps(catalogue)), ROOT)

    def test_a_book_with_unreadable_pages_keeps_its_published_version_and_is_reported(self):
        target = {}

        def mutate(snapshot):
            row = sheet.rows(snapshot['sheets']['01_LIBROS'])[0]
            target['id'] = row['id']
            headers = snapshot['sheets']['01_LIBROS'][0]
            raw = next(r for r in snapshot['sheets']['01_LIBROS'][1:] if r and r[0] == row['id'])
            col = headers.index('numero_paginas')
            raw.extend([''] * (col + 1 - len(raw)))
            raw[col] = 'pendiente'
        catalogue, (data, report) = self._convert(mutate)
        entry = next(r for r in report if r['id'] == target['id'])
        self.assertTrue(entry.get('error'), 'el libro defectuoso debe quedar nombrado en el informe')
        self.assertEqual(len(data['libros']), len(catalogue['libros']))
        # Nunca assertEqual de dos catálogos enteros: si difieren, unittest redacta la diferencia de más de 100 MB y el
        # contrato agotaba sus 900 s sin decir qué fallaba (main-contratos 51629925280, 24/12/2026).
        sheet.como_en_la_web(catalogue)
        if data != catalogue:
            self.fail('Importación desactualizada: ' + sheet.diferencia(catalogue, data))

    def test_the_sheet_is_read_without_a_row_limit(self):
        source = (ROOT / 'scripts/import-reading-sheet.py').read_text(encoding='utf-8')
        self.assertNotIn('Z1000', source)


class CoverDimensions(unittest.TestCase):
    def test_a_cover_in_the_external_store_keeps_its_published_size(self):
        """#1588: las portadas viven en el almacén y no en el checkout; sin esto la importación dejaba el libro sin
        dimensiones y la validación tumbaba la carga («dimensiones de portada obligatorias»)."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            book = {'portada_local': '/assets/reading-covers/isbn-1.webp'}
            sheet.cover_dimensions(book, {'portada_local': '/assets/reading-covers/isbn-1.webp', 'portada_ancho': 300,
                                          'portada_alto': 450}, Path(tmp))
            self.assertEqual((book.get('portada_ancho'), book.get('portada_alto')), (300, 450))
            otra = {'portada_local': '/assets/reading-covers/isbn-2.webp'}
            sheet.cover_dimensions(otra, {'portada_local': '/assets/reading-covers/isbn-1.webp', 'portada_ancho': 300,
                                          'portada_alto': 450}, Path(tmp))
            self.assertNotIn('portada_ancho', otra)

if __name__ == '__main__':
    unittest.main()
