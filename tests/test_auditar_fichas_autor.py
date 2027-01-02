import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from auditar_fichas_autor import audit_data, audit_page, page_facts  # noqa: E402

SITE = 'https://www.davidporto.es'


def book(ident, title, authors, state='publicado'):
    return {'id': ident, 'slug': ident, 'titulo': title, 'autores': authors, 'estado': state}


def ficha(name, slug, **extra):
    return {'slug': slug, 'nombre': name, 'tipo': 'bibliografico', **extra}


PAGE = ('<html><head><title>Libros de Ana Pérez</title><meta name="description" content="{desc}">'
        '<link rel="canonical" href="{canon}"><script type="application/ld+json">{ld}</script></head><body><main>'
        '<h1>Ana Pérez</h1>{extra}<ul class="catalogue-author-books">{items}</ul>{related}</main></body></html>')
LD = '{"@graph":[{"@type":"Person","name":"Ana Pérez","sameAs":["https://es.wikipedia.org/wiki/Ana"]}]}'
DESC = 'Libros de Ana Pérez: sinopsis, novedades y dónde comprarlos en este catálogo.'


def page(**over):
    values = {'desc': DESC, 'canon': SITE + '/recomendaciones/autores/ana-perez/', 'ld': LD, 'extra': '',
              'items': '<li><a class="catalogue-list-ficha" href="/recomendaciones/libros/uno/">Ver ficha</a></li>',
              'related': ''}
    values.update(over)
    return PAGE.format(**values)


def check(html, **ctx):
    base = {'site': SITE, 'author_slugs': {'ana-perez', 'luis-gil'}, 'own_book_slugs': ['uno'], 'foreign_book_slugs': set()}
    base.update(ctx)
    return audit_page('ana-perez', page_facts(html), base)


class AuditDataTest(unittest.TestCase):
    def test_counts_each_class_of_failure(self):
        books = [book('a', 'Uno', ['Andres Guinaldo']), book('b', 'Dos', ['Andrés Guinaldo']),
                 book('c', 'Tres', ['Eva Sol']), book('d', 'Cuatro', ['Eva Sol']),
                 book('e', 'Cinco', ['Eva Sol']), book('f', 'Oculto', ['Zoe Mar'], state='borrador')]
        data = audit_data({'libros': books}, [ficha('Fantasma', 'fantasma'), ficha('Ana Sin Foto', 'ana', foto={'url': 'x'})])
        self.assertEqual(data['sin_ficha_elegibles'], ['Andres Guinaldo', 'Andrés Guinaldo', 'Eva Sol'])
        self.assertEqual(data['fichas_sin_libros'], ['Ana Sin Foto', 'Fantasma'])
        self.assertEqual(data['grafias_repartidas'], [['Andres Guinaldo', 'Andrés Guinaldo']])
        self.assertEqual(data['fichas_foto_sin_licencia'], ['Ana Sin Foto'])

    def test_duplicate_records_and_unnormalized_signatures(self):
        data = audit_data({'libros': [book('a', 'Uno', ['Ana Lopez / Luis Gil'])]},
                          [ficha('Hyuganatsu', 'h1'), ficha('Hyūga Natsu', 'h2')])
        self.assertEqual(data['fichas_duplicadas'], [['Hyuganatsu', 'Hyūga Natsu']])
        self.assertEqual(data['firmas_sin_normalizar'], ['a'])


    def test_tomo_firmado_por_otro(self):
        """02/01/2027: «Yawara! nº 12/20» salía de Rumiko Takahashi en una serie de Naoki Urasawa."""
        tomo = lambda n, autores: {**book(f'y{n}', f'Yawara! nº {n}/20 (Manga Seinen)', autores), 'editorial': 'Planeta'}  # noqa: E731
        serie = [tomo('10', ['Naoki Urasawa']), tomo('11', ['N. Urasawa']), tomo('12', ['Rumiko Takahashi'])]
        self.assertEqual(audit_data({'libros': serie}, [])['tomos_con_autor_ajeno'], ['y12'])
        # Una antología (cada tomo de uno) o dos tomos sueltos no dicen de quién es la serie.
        antologia = [tomo('1', ['Ana Sol']), tomo('2', ['Eva Mar']), tomo('3', ['Luis Gil'])]
        self.assertEqual(audit_data({'libros': antologia}, [])['tomos_con_autor_ajeno'], [])
        self.assertEqual(audit_data({'libros': serie[1:]}, [])['tomos_con_autor_ajeno'], [])


class AuditPageTest(unittest.TestCase):
    def test_clean_page_has_no_failures(self):
        self.assertEqual(check(page()), [])

    def test_seo_failures(self):
        self.assertIn('description-ausente-o-corta', check(page(desc='corta')))
        self.assertIn('canonical', check(page(canon=SITE + '/otra/')))
        self.assertIn('h1-2', check(page(extra='<h1>Otro</h1>')))
        self.assertIn('jsonld-sin-person', check(page(ld='{"@graph":[{"@type":"WebPage"}]}')))
        self.assertIn('jsonld-invalido', check(page(ld='{roto')))
        self.assertIn('sameAs-no-https', check(page(ld=LD.replace('https://es', 'http://es'))))

    def test_books_and_related(self):
        self.assertIn('libros-del-autor-sin-enlace', check(page(items=''))) 
        self.assertIn('libro-ajeno-colado', check(page(extra='<a href="/recomendaciones/libros/otro/">x</a>'), foreign_book_slugs={'otro'}))
        related = '<p>Autores de géneros parecidos: <a href="/recomendaciones/autores/{}/">x</a>.</p>'
        self.assertIn('relacionado-consigo-mismo', check(page(related=related.format('ana-perez'))))
        self.assertIn('relacionado-inexistente', check(page(related=related.format('nadie'))))
        self.assertEqual(check(page(related=related.format('luis-gil'))), [])

    def test_broken_internal_author_link_and_order(self):
        self.assertIn('enlace-autor-roto', check(page(extra='<a href="/recomendaciones/autores/nadie/">x</a>')))
        items = ('<li><time datetime="2020-01-01"></time><a class="catalogue-list-ficha" href="/recomendaciones/libros/uno/">v</a></li>'
                 '<li><time datetime="2022-01-01"></time></li>')
        self.assertIn('orden-no-reciente-primero', check(page(items=items)))


if __name__ == '__main__':
    unittest.main()
