"""Contrato de la tarjeta y la ficha (docs/contrato-tarjeta-libro.md), sobre casos límite y sobre el catálogo real."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from contrato_libros import incumplen  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_card_contract', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

CAT = lambda tipo, i: {'tipo': tipo, 'id': f'{tipo}-{i}', 'nombre': f'{tipo} {i}', 'orden': i}


def exige(condicion, motivo):
    if not condicion:
        raise ValueError(motivo)


class CardContractTest(unittest.TestCase):
    def test_badge_three_states_by_date(self):
        anchor = '2026-11-03'
        self.assertEqual(m.badge({'fecha_publicacion': '2026-11-04'}, anchor), 'proximamente')
        self.assertEqual(m.badge({'fecha_publicacion': '2026-11-03'}, anchor), 'novedad')
        self.assertEqual(m.badge({'fecha_publicacion': '2026-10-04'}, anchor), 'novedad')
        self.assertEqual(m.badge({'fecha_publicacion': '2026-10-03'}, anchor), '')
        self.assertEqual(m.badge({}, anchor), '')

    def test_tags_two_on_card_eight_on_detail(self):
        cats = [CAT(t, i) for t in ('genero', 'tematica', 'epoca', 'edad') for i in range(4)]
        count = lambda html: html.count('<li>')
        self.assertEqual(count(m.tags(cats, compact=True)), m.CARD_TAGS)
        self.assertEqual(count(m.tags(cats, limit=m.DETAIL_TAGS)), m.DETAIL_TAGS)
        # Autores y editoriales: sin tope, pero solo tipos de fuente fiable (sin temática ni época propias).
        self.assertEqual(count(m.tags(cats)), len(m.public(cats)))
        self.assertNotIn('tematica-0', m.tags(cats))
        self.assertNotIn('edad', m.tags(cats, compact=True))
        self.assertIn('genero-0', m.tags(cats, compact=True))

    def test_title_fits_two_lines_with_ellipsis(self):
        long = {'titulo': 'Una historia larguísima que no cabe de ninguna manera en dos líneas de tarjeta'}
        self.assertLessEqual(len(m.card_title(long)), m.CARD_TITLE_CHARS + 1)
        self.assertTrue(m.card_title(long).endswith('…'))
        self.assertEqual(m.card_title({'titulo': 'Coraline'}), 'Coraline')
        self.assertEqual(m.card_title({'titulo': 'Alas de sangre: edición coleccionista con cantos tintados y más'}), 'Alas de sangre')
        # Título comercial con varios «:» y paréntesis desparejados: la obra, no media frase de reclamo.
        reclamo = ('Último baile en Salzburgo: ¡No te pierdas este irresistible cozy mystery donde un antiguo robo '
                   'sacude a la alta sociedad! ... de Miss Ashford, Libro 4): 54 (Harper +)')
        self.assertEqual(m.card_title({'titulo': reclamo}), 'Último baile en Salzburgo')

    def test_title_parts_split_only_long_commercial_titles(self):
        largo = 'Último baile en Salzburgo: ¡No te pierdas este irresistible cozy mystery de la alta sociedad!'
        self.assertEqual(m.title_parts(largo), ('Último baile en Salzburgo', '¡No te pierdas este irresistible cozy mystery de la alta sociedad!'))
        self.assertEqual(m.title_parts('Dune: Mesías'), ('Dune: Mesías', ''))
        cifra = '2001: Una odisea del espacio y otras historias del futuro lejano de siempre'
        self.assertEqual(m.title_parts(cifra), (cifra, ''))
        h1 = m.heading(largo)
        self.assertTrue(h1.startswith('<h1>Último baile en Salzburgo<span class="sr-only">: </span><span class="catalogue-subtitle">'))
        self.assertEqual(m.heading('Coraline'), '<h1>Coraline</h1>')

    def test_synopsis_shorter_with_badge(self):
        book = {'descripcion_breve': 'palabra ' * 80, 'fecha_publicacion': '2026-11-20'}
        self.assertLessEqual(len(m.card_synopsis(book, anchor='2026-11-03')), m.CARD_SYNOPSIS_BADGE + 1)
        self.assertGreater(len(m.card_synopsis(dict(book, fecha_publicacion='2020-01-01'), anchor='2026-11-03')),
                           m.CARD_SYNOPSIS_BADGE + 1)

    def test_js_and_python_share_the_novelty_window(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn(f"isNew(label.dataset.releaseLabel, '{m.NOVELTY_DAYS}')", js)

    def test_published_cards_respect_the_contract(self):
        # D9 (10/12): tarjeta de librería. Portada y título llevan a la ficha; Amazon, enlace discreto aparte.
        pages = [ROOT / 'recomendaciones/index.html', *sorted(ROOT.glob('recomendaciones/pagina/*/index.html'))]
        html = '\n'.join(page.read_text(encoding='utf-8') for page in pages)
        cards = [c.split('</li>', 1)[0] for c in html.split('<li data-catalogue-book')[1:]]
        self.assertGreater(len(cards), 100)
        for card in cards:
            self.assertIn('class="rl-book"', card.split('>', 1)[0])
            title = re.search(r'<h3 class="rl-book__title"><a href="([^"]+)"[^>]*>(.*?)</a></h3>', card, re.S)
            self.assertTrue(title.group(1).startswith('/recomendaciones/libros/'), title.group(1))
            visible = re.sub(r'<span class="sr-only">.*?</span>', '', title.group(2), flags=re.S)
            text = re.sub(r'<[^>]+>', '', visible)
            self.assertLessEqual(len(m.html.unescape(text).strip()), m.CARD_TITLE_CHARS + 1, text)
            cover = re.search(r'<a class="rl-book__cover" href="([^"]+)"', card)
            self.assertEqual(cover.group(1), title.group(1))
            author = re.search(r'<p class="rl-book__author">(.*?)</p>', card, re.S).group(1)
            self.assertLessEqual(author.count('<a ') + author.count('rl-book__more'), 2, author)
            shop = re.search(r'<a class="rl-book__shop catalogue-buy-link" href="[^"]+"[^>]*rel="([^"]+)"', card)
            if shop:
                self.assertIn('sponsored', shop.group(1))
            for gone in ('catalogue-card__description', 'data-purchase-format=', 'catalogue-tags'):
                self.assertNotIn(gone, card)

    def test_published_detail_pages_respect_the_contract(self):
        # Antes lo hacía el navegador libro a libro (más de 15 min en CI); aquí cubre todas las fichas en segundos.
        books = [b for b in catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
                 if b['estado'] == 'publicado']
        self.assertGreater(len(books), 100)
        known_authors = {a['nombre'] for a in m.author_records()}
        fallos = {}
        for b in books:
            try:
                page = (ROOT / 'recomendaciones/libros' / b['slug'] / 'index.html').read_text(encoding='utf-8')
                buy = re.search(r'<a class="catalogue-buy-link" href="([^"]+)"[^>]*rel="([^"]+)"[^>]*>([^<]*)', page)
                exige(re.search(r'^Comprar en Amazon(\s|$)', buy.group(3)), 'enlace de compra')
                exige('sponsored' in buy.group(2), 'rel sponsored')
                href = m.html.unescape(buy.group(1))
                exige('tag=davidporto-21' in href, 'tag de afiliado')
                if '/dp/' not in href:
                    exige('k=' + b['isbn13'] in href, 'búsqueda por isbn')
                cover = re.search(r'class="catalogue-cover-panel"><a href="([^"]+)"', page)
                exige(cover.group(1) == buy.group(1), 'portada y botón comparten enlace')
                authors = re.search(r'<p class="catalogue-author">(.*?)</p>', page, re.S)
                # El catálogo no crea fichas de autor ni de sello: sin ficha, el nombre va en texto plano.
                exige(authors.group(1).count('<a ') == sum(n in known_authors for n in b['autores']), 'enlaces de autor')
                ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
                exige(next(x for x in ld['@graph'] if x['@type'] == 'Book')['isbn'] == b['isbn13'], 'isbn del JSON-LD')
                exige('aggregateRating' not in json.dumps(ld), 'sin aggregateRating')
                if b.get('editorial_slug') or b.get('editorial_catalogo_slug'):
                    publisher = '/recomendaciones/editoriales/' + (b.get('editorial_catalogo_slug') or b['editorial_slug']) + '/'
                    exige(f'href="{publisher}"' in page, 'enlace a la editorial')
                else:
                    exige(m.esc(b['editorial']) in page, 'editorial en texto')
            except (ValueError, AttributeError, KeyError, TypeError, OSError, ValueError, StopIteration) as error:
                fallos[b['id']] = f'{type(error).__name__}: {str(error)[:160]}'
        incumplen('ficha publicada conforme al contrato de la tarjeta', fallos)



class HumanDatesTest(unittest.TestCase):
    def test_iso_dates_in_the_description_read_as_spanish_long_dates(self):
        # 2240 libros guardaban «Publicación editorial: 2023-07-18» (03/12)
        self.assertEqual(m.human_dates('Publicación editorial: 2023-07-18.'), 'Publicación editorial: 18 de julio de 2023.')
        self.assertEqual(m.human_dates('ISBN 9788499-2023-99-99'), 'ISBN 9788499-2023-99-99')  # no es fecha


if __name__ == '__main__':
    unittest.main()
