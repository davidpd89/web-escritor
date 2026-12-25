"""La auditoría «como lector» de las fichas de autor detecta cada clase de fallo y no se queja de una ficha sana."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import auditar_lector_autor as audit  # noqa: E402

BIO = ('Ana Pérez es una escritora española nacida en Madrid en 1980, especializada en novela histórica y ensayo, '
       'autora de varias obras sobre la Edad Media peninsular.')
LD = ('{"@context":"https://schema.org","@graph":[{"@type":"Person","name":"Ana Pérez","birthDate":"1980-02-03",'
      '"description":"%s","sameAs":["https://es.wikipedia.org/wiki/Ana"],"image":{"@type":"ImageObject","creditText":"%s"}},'
      '{"@type":"CollectionPage","hasPart":[{"@id":"a"},{"@id":"b"}]}]}')
CARD = ('<li class="catalogue-card" data-book-id="isbn-{i}" data-title="{t}" data-publisher="Sello" data-formats="tapa-blanda" '
        'data-isbn="{i}" data-published="{d}" data-author="Ana Pérez"></li>')


def page(bio=BIO, credit='Kyle Cassidy · CC BY 2.0', alt='Retrato de Ana Pérez', cards=None, birth_in_bio=True, extra=''):
    cards = cards or [('1', 'Uno', '2026-05-01'), ('2', 'Dos', '2025-05-01')]
    items = ''.join(CARD.format(i=i, t=t, d=d) for i, t, d in cards)
    return ('<h1>Ana Pérez</h1><header class="catalogue-author-hero catalogue-author-hero--photo"><figure><img class="catalogue-author-photo" '
            f'src="/assets/reading-covers/autor-ana.webp" width="320" height="400" alt="{alt}"></figure><div><p>{bio}</p></div></header>'
            f'<section class="catalogue-author-text" aria-labelledby="biografia"><h2 id="biografia">Biografía</h2><p>{bio}</p></section>'
            f'<section aria-labelledby="author-books"><ul class="catalogue-grid">{items}</ul></section>{extra}'
            '<script type="application/ld+json">' + LD % (bio, credit) + '</script>')


def fails(html, **ctx):
    return audit.audit_page('ana-perez', 'Ana Pérez', html, ctx)[0]


class AuditarLectorAutor(unittest.TestCase):
    def test_ficha_sana(self):
        self.assertEqual(fails(page()), [])

    def test_biografia(self):
        self.assertIn('bio-frase-cortada', fails(page(bio=BIO.rstrip('.'))))
        self.assertIn('bio-resto-de-plantilla', fails(page(bio=BIO + ' None.')))
        self.assertIn('bio-sin-el-nombre-del-autor', fails(page(bio='Es un escritor chileno de novela negra y de misterio que ganó premios.')))
        self.assertIn('bio-fecha-nacimiento-distinta', fails(page(bio=BIO.replace('1980', '1988'))))
        plantilla = page(bio='Ana Pérez escribe sobre todo historia. Aquí están sus ediciones con fecha y sello, y los próximos lanzamientos.')
        sin_seccion = plantilla.replace('<p>Ana Pérez escribe sobre todo historia. Aquí están sus ediciones con fecha y sello, y los próximos lanzamientos.</p></section>', '</section>')
        self.assertIn('bio-solo-plantilla', fails(sin_seccion))

    def test_foto(self):
        self.assertIn('foto-credito-roto', fails(page(credit='Unknown authorUnknown author · Public domain')))
        self.assertIn('foto-de-pagina-de-autor-de-amazon', fails(page(credit='Amazon · Página de autor en Amazon')))
        self.assertIn('foto-alt-sin-nombre', fails(page(alt='Retrato')))

    def test_libros(self):
        repetidos = [('1', 'Uno', '2026-05-01'), ('1', 'Uno', '2026-05-01')]
        self.assertIn('libro-repetido-mismo-isbn', fails(page(cards=repetidos)))
        desordenados = [('1', 'Uno', '2025-05-01'), ('2', 'Dos', '2026-05-01')]
        self.assertIn('orden-libros-no-reciente-primero', fails(page(cards=desordenados)))
        self.assertIn('sin-libros-listados', fails(page(cards=[('x', 'x', '2026-01-01')]).replace('data-title', 'data-x').replace('catalogue-card"', 'otra"')))

    def test_enlaces_y_datos_estructurados(self):
        roto = '<a href="/recomendaciones/libros/no-existe/">x</a>'
        self.assertIn('enlace-libro-roto', fails(page(extra=roto), book_urls={'/recomendaciones/libros/otro/'}))
        self.assertIn('enlace-amazon-sin-tag', fails(page(extra='<a href="https://www.amazon.es/dp/B0">x</a>')))
        self.assertIn('ld-invalido', fails(page().replace('"@graph"', '"@graph":')))

    def test_tamano_de_imagen(self):
        webp_vp8x = b'RIFF\x00\x00\x00\x00WEBPVP8X' + b'\x0a\x00\x00\x00' + b'\x00' * 4 + (319).to_bytes(3, 'little') + (399).to_bytes(3, 'little')
        self.assertEqual(audit.image_size(webp_vp8x), (320, 400))


if __name__ == '__main__':
    unittest.main()
