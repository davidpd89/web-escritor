"""Página «del libro a la pantalla» de cada obra: solo con texto propio, una por obra, con sus enlaces de afiliado."""
import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogo_pantalla', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
PLANTILLA = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')


def libro(i, titulo, autor):
    return {'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'estado': 'publicado', 'editorial': 'Sello', 'isbn13': '9780000000002',
            'edicion': 'Tapa blanda · Sello', 'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2024-01-01', 'fecha_actualizacion': '2026-12-01',
            'portada_local': '/assets/reading-covers/x.webp', 'portada_ancho': 800, 'portada_alto': 1200, 'numero_paginas': 300, 'idioma': 'es',
            'descripcion_breve': 'Una novela.', 'sinopsis_completa': 'Una novela.', 'enlaces_compra': []}


def pieza(i, **extra):
    return {'id': i, 'tipo': 'Película', 'titulo': 'El faro', 'anio': 2001, 'direccion': ['Ana Norte'], 'visto': '2026-12-27', **extra}


LIBROS = [libro('uno', 'El faro', 'Luis Mar'), libro('dos', 'El faro: Edición ilustrada', 'Luis Mar'), libro('tres', 'El faro', 'Otra Persona')]
DATOS = {'libros': {'uno': {'libro': ['Q1']}, 'dos': {'libro': ['de-Q9']}, 'tres': {'libro': ['Q3']}},
         'obras': {'Q1': {'piezas': [pieza('P1'), pieza('P2', asin='B0AAAAAAA1', prime=True, anio=2010)], 'musica': [{'asin': 'B0MUSICA01', 'titulo': 'El faro (BSO)'}]},
                   'de-Q9': {'piezas': [pieza('P1')]}, 'Q3': {'piezas': [pieza('P3', tipo='Serie')]}}}


def texto(slug, **extra):
    return {'slug': slug, 'identificado': True, 'intro': 'El faro es la novela de Luis Mar que se llevó al cine en 2001.', 'diferencias': 'La película cambia la época.\n\nTambién el lugar.',
            'leer_o_ver': 'La novela puede leerse antes.', 'piezas': [{'id': 'P2', 'texto': 'La versión de 2010 añade <un> personaje.'}], 'musica': 'La compuso Eva Sur.',
            'faq': [{'pregunta': '¿Quién la dirigió?', 'respuesta': 'Ana Norte.'}], 'fuentes': [{'titulo': 'Filmoteca', 'url': 'https://ejemplo.es/faro'}],
            'fecha_revision': '2026-12-27', **extra}


class PaginasPantalla(unittest.TestCase):
    def setUp(self):
        self.textos = {'q1': texto('q1'), 'q3': texto('q3', piezas=[{'id': 'P3', 'texto': 'La serie.'}])}
        for objetivo, valor in ((mock.patch.object(m.obras_pantalla, 'leer', lambda root: DATOS), None), (mock.patch.object(m.obras_pantalla, 'leer_textos', lambda root: self.textos), None),
                                (mock.patch.object(m, 'HOY', '2026-12-27'), None)):
            objetivo.start()
            self.addCleanup(objetivo.stop)
        self.data = {'libros': LIBROS, 'libro_categorias': [], 'categorias': []}

    def test_una_por_obra_y_dos_obras_del_mismo_nombre_no_chocan(self):
        paginas = m.paginas_pantalla(self.data)
        self.assertEqual([(g['url'], len(g['libros'])) for g in paginas],
                         [('/recomendaciones/en-pantalla/el-faro/', 2), ('/recomendaciones/en-pantalla/el-faro-otra-persona/', 1)])

    def test_por_que_libro_seguir_tras_la_pelicula(self):
        """Solo si todo lo filmado sale de un libro: con una saga entera no sabemos hasta dónde ha visto."""
        costa = libro('cuatro', 'La costa', 'Luis Mar')
        with mock.patch.object(m, 'saga_siguiente', lambda data, b: {'libro': costa, 'numero': 2, 'ediciones': [costa]}), \
                mock.patch.object(m, 'saga_page_of', lambda data, b: {'nombre': 'Saga del mar', 'slug': 'saga-del-mar'}):
            html = m.pantalla_continuacion({'nombre': 'El faro', 'obras': ['Q1']}, LIBROS[0], self.data)
            for otra in ({'nombre': 'El faro', 'obras': ['Q1', 'Q2']}, {'nombre': 'Saga del mar', 'obras': ['Q1']}):
                self.assertEqual(m.pantalla_continuacion(otra, LIBROS[0], self.data), '')
        self.assertIn('href="' + m.url(costa) + '">La costa</a>', html)
        self.assertIn('el libro 1 de la saga «Saga del mar»', html)

    def test_la_saga_reune_las_peliculas_de_sus_tomos(self):
        libros = [libro('uno', 'El faro', 'Luis Mar'), libro('dos', 'La costa', 'Luis Mar'), libro('tres', 'Los tres tomos', 'Luis Mar')]
        obras = {'Q1': {'nombre': 'Saga del mar', 'piezas': [pieza('S1')]}, 'Q2': {'nombre': 'El faro', 'piezas': [pieza('P1')], 'musica': [{'asin': 'B0M', 'titulo': 'x'}]}}
        datos = {'obras': obras, 'libros': {'uno': {'libro': ['Q2'], 'saga': ['Q1']}, 'dos': {'saga': ['Q1']}}}
        saga, tomo = m.obras_pantalla.grupos(libros, datos)
        self.assertEqual([(g['nombre'], [p['id'] for p in g['piezas']], len(g['musica'])) for g in (saga, tomo)], [('Saga del mar', ['S1', 'P1'], 1), ('El faro', ['P1'], 1)])
        # Un único libro con toda la saga: los tomos no tienen libro propio y todo es la misma página.
        [unica] = m.obras_pantalla.grupos(libros, {'obras': obras, 'libros': {'tres': {'saga': ['Q1', 'Q2']}}})
        self.assertEqual((unica['slug'], [p['id'] for p in unica['piezas']]), ('q1', ['S1', 'P1']))

    def test_datos_de_wikidata_nombre_comun_tomos_y_reparto(self):
        spec = importlib.util.spec_from_file_location('lep', ROOT / 'scripts/libros_en_pantalla.py')
        lep = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lep)
        tipo = next(iter(lep.TIPOS))
        filas = lambda *f: {'filas': list(f)}  # noqa: E731
        obras = lep.adaptaciones({
            'relacion': filas({'f': 'P1', 'w': 'SAGA', 'tipo': tipo}, {'f': 'P2', 'w': 'TOMO', 'tipo': tipo}),
            'nombres': filas({'w': 'SAGA', 'l': 'Harry Potter', 'i': 'mul'}, {'w': 'TOMO', 'l': 'El retorno', 'i': 'es'}),
            'titulos': filas({'f': 'P1', 'l': 'Harry Potter', 'i': 'mul'}, {'f': 'P2', 'l': 'The Return', 'i': 'en'}, {'f': 'P2', 'l': 'Original', 'i': 'mul'}),
            'autores': filas({'w': 'SAGA', 'l': 'Ana'}, {'w': 'TOMO', 'l': 'Ana'}), 'estrenos': filas({'f': 'P1', 'l': '2001'}, {'f': 'P2', 'l': '2003'}),
            'fama': filas({'f': 'P1', 'l': '9'}, {'f': 'P2', 'l': '9'}), 'partes': filas({'w': 'TOMO', 's': 'SAGA'}, {'w': 'TOMO', 's': 'OTRA'})})
        self.assertEqual((obras['SAGA']['nombre'], obras['SAGA']['piezas']['P1']['titulos'], obras['TOMO']['piezas']['P2']['titulos']),
                         ('Harry Potter', {'en': 'Harry Potter'}, {'en': 'The Return'}))
        self.assertEqual(lep.usadas_en({'x': {'saga': ['SAGA']}}, obras), ['SAGA', 'TOMO'])
        self.assertEqual(lep.leer_detalles({'direccion': filas({'f': 'P1', 'l': 'David Lynch'}), 'reparto': filas({'f': 'P1', 'l': 'David Lynch', 'n': '90'}, {'f': 'P1', 'l': 'Sting', 'n': '80'})}),
                         {'P1': {'direccion': ['David Lynch'], 'reparto': ['Sting']}})

    def test_sin_texto_propio_no_hay_pagina(self):
        self.textos.clear()
        self.assertEqual(m.paginas_pantalla(self.data), [])
        self.assertEqual(m.pantalla_registry_entries([]), [])

    def test_lleva_lo_escrito_escapado_y_los_enlaces_de_afiliado(self):
        html = m.render_pantalla(m.paginas_pantalla(self.data)[0], self.data, PLANTILLA)
        principal = html[html.index('<main'):html.index('</main>')]
        self.assertIn('añade &lt;un&gt; personaje', principal)
        self.assertLess(principal.index('El faro (2010)'), principal.index('El faro (2001)'))
        for asin in ('B0AAAAAAA1', 'B0MUSICA01'):
            self.assertRegex(principal, r'<a [^>]*href="https://www\.amazon\.es/dp/' + asin + r'\?tag=[^"]+"[^>]*rel="sponsored nofollow')
        self.assertIn('<h2 id="pantalla-diferencias">', principal)
        # David, 01/01/2027: nada de «texto plano»; cada cambio en su recuadro, el consejo con el libro y la música con sus discos.
        cambios = re.search(r'<ul class="bk-cambios">(.*?)</ul>', principal, re.S).group(1)
        self.assertEqual(cambios.count('<li><p>'), 2)
        self.assertRegex(principal, r'<div class="bk-antes"><a class="bk-antes__libro" href="/recomendaciones/libros/[^"]+" tabindex="-1" aria-hidden="true">')
        self.assertRegex(principal, r'<div class="bk-musica">(<div><p>.*?</div>)?<div class="bk-pruebas">')
        self.assertEqual(principal.count('<h1'), 1)
        grafo = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))['@graph']
        self.assertEqual([x['@type'] for x in grafo], ['WebPage', 'CreativeWork', 'Movie', 'Movie', 'BreadcrumbList'])

    def test_el_indice_enlaza_todas_y_la_ficha_a_su_obra(self):
        paginas = m.paginas_pantalla(self.data)
        indice = m.render_pantalla_indice(paginas, self.data, PLANTILLA)
        self.assertTrue(all(f'href="{g["url"]}"' in indice for g in paginas))
        self.assertIn('data-catalogue-hub="pantalla"', indice)
        self.assertIn('Libro en Amazon', indice)
        self.assertEqual(m.pantalla_de(self.data)['dos']['url'], paginas[0]['url'])


if __name__ == '__main__':
    unittest.main()
