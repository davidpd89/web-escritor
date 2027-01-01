"""La auditoría «como lector» de las fichas de editorial detecta cada clase de fallo y no se queja de una ficha sana."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import auditar_lector_editorial as audit  # noqa: E402

LD = ('{"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"%s","url":"https://x/e/sello/"},'
      '{"@type":"CollectionPage","hasPart":[{"@id":"a"},{"@id":"b"}]}]}')
CARD = '<li class="catalogue-card" data-book-id="{i}" data-published="{d}"><a href="/recomendaciones/libros/{i}/">x</a></li>'


def page(name='Sello Azul', cards=None, ld_name=None, extra=''):
    cards = cards or [('a', '2026-05-01'), ('b', '2025-05-01')]
    items = ''.join(CARD.format(i=i, d=d) for i, d in cards)
    return (f'<h1>{name}</h1><section aria-labelledby="publisher-books"><ul>{items}</ul></section>{extra}'
            '<script type="application/ld+json">' + LD % (ld_name or name) + '</script>')


def fails(html, **ctx):
    return audit.audit_page('sello-azul', 'Sello Azul', html, ctx)


def pub(slug, nombre, **kw):
    return {'slug': slug, 'nombre': nombre, 'grupo': kw.get('grupo', nombre), 'fuentes': kw.get('fuentes', []), 'origen': 'catalogo'}


def book(slug, editorial, autores=('Ana Pérez',), **kw):
    return {'editorial_catalogo_slug': slug, 'editorial': editorial, 'autores': list(autores), **kw}


class AuditarLectorEditorialPagina(unittest.TestCase):
    def test_ficha_sana(self):
        self.assertEqual(fails(page(), book_urls={'/recomendaciones/libros/a/', '/recomendaciones/libros/b/'}), [])

    def test_orden_enlaces_y_ld(self):
        self.assertIn('orden-libros-books', fails(page(cards=[('a', '2024-01-01'), ('b', '2026-01-01')])))
        self.assertIn('enlace-libro-roto', fails(page(), book_urls={'/recomendaciones/libros/a/'}))
        self.assertIn('ld-nombre-distinto-del-h1', fails(page(ld_name='Otro Sello')))
        self.assertIn('ld-invalido', fails(page(extra='<script type="application/ld+json">{roto</script>')))
        self.assertIn('h1-distinto-del-sello', fails(page(name='Otra Cosa')))
        self.assertIn('libro-repetido', fails(page(cards=[('a', '2026-01-01'), ('a', '2025-01-01')])))
        self.assertIn('enlace-blank-sin-noopener', fails(page(extra='<a href="https://x.es" target="_blank">x</a>')))
        # «DK (editorial)»: el builder distingue el sello de un autor homónimo; no es un nombre distinto.
        self.assertNotIn('ld-nombre-distinto-del-h1', fails(page(ld_name='Sello Azul (editorial)')))


class AuditarLectorEditorialDatos(unittest.TestCase):
    def test_clases_de_datos(self):
        pubs = [pub('planeta', 'Planeta'), pub('editorial-planeta', 'Editorial Planeta'), pub('ediciones', 'Ediciones'),
                pub('autoedicion', 'Autoedición'), pub('dist', 'Distribuciones Norte'), pub('ana-perez', 'Ana Pérez'),
                pub('bubok', 'Bubok'), pub('marca-vieja', 'Marca Vieja'),
                pub('azul', 'Azul', fuentes=[{'titulo': 'Web de Azul', 'url': 'https://www.otraempresa.com/'}])]
        books = [book('planeta', 'Planeta'), book('editorial-planeta', 'Editorial Planeta'), book('ediciones', 'Ediciones'),
                 book('autoedicion', 'Autoedición'), book('bubok', 'Bubok', autopublicado=True),
                 book('marca-vieja', 'Marca Vieja', autopublicado=True), book('dist', 'Distribuciones Norte'),
                 book('ana-perez', 'Ana Pérez'), book('azul', 'Rojo'),
                 *[book('', 'Sello Sin Ficha') for _ in range(audit.SIN_PAGINA_MIN)]]
        got = audit.auditar_datos(pubs, books, {'Ana Pérez'}, {})
        self.assertEqual(got['grafia-duplicada'], ['editorial-planeta = planeta'])
        self.assertIn('ediciones', got['sello-generico'])
        self.assertIn('autoedicion', got['sello-plataforma-autoedicion'])
        self.assertIn('marca-vieja', got['sello-solo-autopublicados'])
        # Marcado y con motivo: en la web pone «Autopublicado» y su sello no tiene ficha que auditar.
        self.assertNotIn('bubok', got['sello-plataforma-autoedicion'] + got['sello-solo-autopublicados'])
        self.assertIn('dist', got['sello-distribuidor-o-tienda'])
        self.assertIn('ana-perez', got['sello-es-su-autor'])
        self.assertEqual(got['libros-de-otro-sello'], ['azul (1: Rojo)'])
        self.assertTrue(got['web-oficial-de-otra-empresa'][0].startswith('azul'))
        self.assertEqual(got['sello-sin-ficha'], [f'Sello Sin Ficha ({audit.SIN_PAGINA_MIN})'])

    def test_web_del_grupo_o_con_el_sello_en_la_ruta_no_es_de_otra_empresa(self):
        self.assertFalse(audit.web_de_otra_empresa('Minotauro', 'https://www.planetadelibros.com/editorial/minotauro/21', 'Grupo Planeta'))
        self.assertFalse(audit.web_de_otra_empresa('Titania', 'https://www.edicionesurano.com/', 'Ediciones Urano'))
        self.assertFalse(audit.web_de_otra_empresa('Editora y Distribuidora Hispano Americana', 'https://www.edhasa.es/', 'Edhasa'))
        self.assertTrue(audit.web_de_otra_empresa('Sello Azul', 'https://www.tiendaxyz.com/', 'Sello Azul'))

    def test_texto(self):
        self.assertIn('texto-cortado', audit.texto_fallos('Sello Azul', {'intro': 'Sello Azul es una editorial de', 'historia': 'Nació.'}))
        self.assertIn('texto-habla-de-otra-editorial', audit.texto_fallos('Sello Azul', {'intro': 'Anagrama es una editorial.', 'historia': ''}))
        self.assertEqual(audit.texto_fallos('Sello Azul', {'intro': 'Sello Azul es una editorial.', 'historia': 'Nació en 1990.'}), [])


if __name__ == '__main__':
    unittest.main()
