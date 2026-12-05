"""El índice recomendaciones/llms.txt cubre todas las fichas publicadas con sus datos y lo enlazan los llms.txt raíz."""
import importlib.util
import json
import sys
import re
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'recomendaciones/llms.txt'
SITE = 'https://davidportodiaz.com'
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from contrato_libros import incumplen  # noqa: E402
spec = importlib.util.spec_from_file_location('reading_llms_builder', ROOT / 'scripts/build-reading-catalogue.py')
brc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brc)


class ReadingLlmsIndexTest(unittest.TestCase):
    def setUp(self):
        self.text = INDEX.read_text(encoding='utf-8')
        self.data = data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.books = [b for b in data['libros'] if b['estado'] == 'publicado']
        self.entries = dict(re.findall(r'^- \[(?:\\.|[^\]\\])+\]\((' + re.escape(SITE) + r'/recomendaciones/libros/[^)]+/)\): (.+)$', self.text, re.M))

    def test_every_published_book_has_one_entry_with_its_edition_data(self):
        fallos = {}
        for b in self.books:
            entry = self.entries.get(f"{SITE}/recomendaciones/libros/{b['slug']}/")
            if entry is None:
                fallos[b['id']] = 'sin entrada en recomendaciones/llms.txt'
                continue
            label = 'Sinopsis de la editorial: ' if b.get('sinopsis_breve') else 'Descripción: '
            falta = [v for v in (b['autores'][0], b['editorial'], 'ISBN ' + b['isbn13'], label) if v not in entry]
            # Todos los autores, o los que quepan seguidos de «y N más» (antologías).
            if ', '.join(b['autores']) not in entry and not re.search(r' y \d+ más\. ', entry):
                falta.append('autores completos o «y N más»')
            if not (ROOT / 'recomendaciones/libros' / b['slug'] / 'index.html').is_file():
                falta.append('ficha publicada')
            if falta:
                fallos[b['id']] = 'falta en la entrada: ' + ', '.join(falta)
        incumplen('entrada del índice llms con los datos de la edición', fallos)
        # Después de nombrar los libros sin entrada: aquí solo quedan las entradas de más y el total del encabezado.
        self.assertEqual(len(self.entries), len(self.books))
        self.assertIn(f'## Libros ({len(self.books)})', self.text)

    def test_index_is_plain_attributed_text_without_tracking_links(self):
        self.assertTrue(self.text.startswith('# '))
        self.assertIn('no atribuirlas a David Porto Díaz', self.text)
        self.assertNotIn('amazon.', self.text)
        largas, angulos = {}, {}
        for line in self.text.splitlines():
            if len(line) >= 700 or '<' in line:
                # Atribuido a su libro, como las líneas largas: el 05/12 un «<» global se cargó al primero de la
                # cuarentena y revirtió el lote entero (carga 47474621678).
                dueno = next((b['id'] for b in self.books if f"/libros/{b['slug']}/" in line), None)
                if len(line) >= 700:
                    largas[dueno or line[:60]] = f'línea de {len(line)} caracteres'
                if '<' in line:
                    angulos[dueno or line[:60]] = 'lleva «<»: ' + line[max(0, line.index('<') - 30):line.index('<') + 30]
        incumplen('línea del índice llms de menos de 700 caracteres', largas)
        incumplen('línea del índice llms sin «<» (texto plano)', angulos)

    def test_extreme_record_still_fits_one_line(self):
        # Lote 42436110753: una ficha desbordó la línea (1224 caracteres) y se revirtió toda la ingesta.
        base = dict(self.books[0])
        huge = dict(base, id='x-extremo', slug='x-extremo', titulo='Título ' * 60, autores=['Autora Número ' + str(i) for i in range(40)],
                    editorial='Editorial ' * 20, edad_recomendada='De 8 a 12 años ' * 10)
        text = brc.render_llms_index(self.data, [huge], [], [])
        line = next(line for line in text.splitlines() if 'x-extremo' in line)
        self.assertLess(len(line), 700)
        self.assertIn('Autora Número 0', line)
        self.assertRegex(line, r'Autora Número \d+ y \d+ más')

    def test_root_machine_surfaces_link_the_index_and_publication_allows_it(self):
        for name in ('llms.txt', 'llms-full.txt'):
            self.assertIn(SITE + '/recomendaciones/llms.txt', (ROOT / name).read_text(encoding='utf-8'), name)
        self.assertIn("'recomendaciones/llms.txt'", (ROOT / 'scripts/publish-reading-refresh.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
