"""recomendaciones/llms.txt es un índice breve que enlaza un fichero por género; entre todos cubren cada ficha publicada
una sola vez con sus datos, y los llms.txt raíz enlazan el índice."""
import importlib.util
import json
import sys
import re
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402
import reading_autopublicado  # noqa: E402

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
        self.index_text = INDEX.read_text(encoding='utf-8')
        part_links = re.findall(r'^- .+ \(\d+\): (' + re.escape(SITE) + r'/recomendaciones/llms/[a-z0-9-]+\.txt)$', self.index_text, re.M)
        self.parts = {link: (ROOT / link.removeprefix(SITE + '/')).read_text(encoding='utf-8') for link in part_links}
        self.text = self.index_text + ''.join(self.parts.values())
        self.data = data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        # Como la web: nombre presentado y «Autopublicado» en lugar del sello (#3625).
        self.books = reading_autopublicado.rotular(brc.presentar_nombres([b for b in data['libros'] if portada_provisional.en_la_web(b)]))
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
        self.assertIn(f'## Libros ({len(self.books)})', self.index_text)
        # Sin duplicados: cada ficha aparece en un único fichero de género.
        urls = re.findall(r'^- \[(?:\\.|[^\]\\])+\]\(([^)]+)\): ', self.text, re.M)
        self.assertEqual(len(urls), len(set(urls)))

    def test_index_stays_small_and_links_every_genre_file(self):
        # 09/12: el índice único pesaba 12,8 MB con 15 000 libros y crecía con el catálogo.
        self.assertLess(len(self.index_text.encode('utf-8')), 64 * 1024)
        self.assertTrue(self.parts)
        for link, text in self.parts.items():
            count = int(re.search(r'^## Libros \((\d+)\)$', text, re.M).group(1))
            self.assertIn(f'({count}): {link}', self.index_text)
            self.assertIn(SITE + '/recomendaciones/llms.txt', text)
            self.assertIn('no atribuirlas a David Porto Díaz', text)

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
        text = '\n'.join(brc.llms_book_lines(self.data, [huge]))
        line = next(line for line in text.splitlines() if 'x-extremo' in line)
        self.assertLess(len(line), 700)
        self.assertIn('Autora Número 0', line)
        self.assertRegex(line, r'Autora Número \d+ y \d+ más')

    def test_root_machine_surfaces_link_the_index_and_publication_allows_it(self):
        for name in ('llms.txt', 'llms-full.txt'):
            self.assertIn(SITE + '/recomendaciones/llms.txt', (ROOT / name).read_text(encoding='utf-8'), name)
        self.assertIn("'recomendaciones/llms.txt'", (ROOT / 'scripts/publish-reading-refresh.py').read_text(encoding='utf-8'))
        spec = importlib.util.spec_from_file_location('publish_reading_refresh', ROOT / 'scripts/publish-reading-refresh.py')
        publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publisher)
        self.assertTrue(publisher.allowed_path('recomendaciones/llms/fantasia.txt'))
        self.assertFalse(publisher.allowed_path('recomendaciones/llms/../x.txt'))

    def test_a_genre_left_without_books_leaves_a_notice_not_a_stale_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'recomendaciones/llms').mkdir(parents=True)
            (Path(tmp) / 'recomendaciones/llms/genero-viejo.txt').write_text('- [Libro viejo](x): datos\n', encoding='utf-8')
            outputs = brc.render_llms(self.data, self.books[:3], [], [], tmp)
        self.assertIn('ya no tiene libros', outputs['recomendaciones/llms/genero-viejo.txt'])
        self.assertIn(brc.LLMS_PATH, outputs)


if __name__ == '__main__':
    unittest.main()
