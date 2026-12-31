"""Cómo entra una persona entrevistada en la web: su autor, sus libros y sus redes, y la vuelta desde esas fichas.

Todo sintético: ninguna persona ni libro reales.
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import entrevista_alta  # noqa: E402
import entrevistas  # noqa: E402
import portada_provisional  # noqa: E402

spec = importlib.util.spec_from_file_location('builder_entrevistados', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

ISBN = '9788400000004'
AUTORA = {'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'tipo': 'bibliografico', 'descripcion': 'Autora de prueba.'}
LIBRO = {'id': 'l1', 'slug': 'un-libro', 'titulo': 'Un libro', 'autores': ['Ana Prueba'], 'editorial': 'Sello', 'estado': 'publicado', 'isbn13': ISBN, 'edicion': 'Tapa blanda · 2024', 'idioma': 'es', 'paginas': 200,
         'fecha_publicacion': '2024-03-01', 'fecha_actualizacion': '2026-12-01', 'portada_local': '/assets/portadas/un-libro.webp',
         'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': 'Sinopsis.'}
FICHA = {'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'oficio': 'Escritura', 'profesion': 'Escritora', 'libro': 'Un libro',
         'frase': 'Escribo para entender.', 'foto': '/assets/entrevistas/ana.webp', 'fecha': '2027-01-15', 'aprobada': True,
         'autor': 'ana-prueba', 'isbn': [ISBN], 'redes': [{'nombre': 'Su web', 'url': 'https://ana.example/'}]}
PAGINA = '/recomendaciones/entrevistas/ana-prueba/'


def raiz(tmp, **cambios):
    root = Path(tmp)
    (root / 'data/entrevistas').mkdir(parents=True)
    (root / 'assets/entrevistas').mkdir(parents=True)
    (root / 'assets/entrevistas/ana.webp').write_bytes(b'x')
    (root / 'data/entrevistas/ana-prueba.json').write_text(json.dumps({**FICHA, **cambios}), encoding='utf-8')
    return root


def esquema(html):
    return next(g for bloque in re.findall(r'<script type="application/ld[+]json"[^>]*>(.*?)</script>', html, re.S)
                for g in json.loads(bloque).get('@graph', []) if g.get('@type') == 'Article')


class Formato(unittest.TestCase):
    def test_vinculos_mal_escritos_se_rechazan(self):
        for cambios in ({'autor': 'Ana Prueba'}, {'isbn': ISBN}, {'isbn': ['9788400000005']}, {'redes': [{'nombre': 'X', 'url': 'http://x.es'}]},
                        {'redes': [{'nombre': '', 'url': 'https://x.es'}]}, {'redes': [{'nombre': 'Tienda', 'url': 'https://www.amazon.es/ana'}]},
                        {'actualizada': '2027-01-14'}):
            with self.subTest(cambios), tempfile.TemporaryDirectory() as tmp, self.assertRaises(entrevistas.InterviewError):
                entrevistas.load(raiz(tmp, **cambios))

    def test_bien_escritos_pasan(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(len(entrevistas.load(raiz(tmp, actualizada='2027-02-01'))), 1)


    def test_lo_que_se_salta_no_se_publica(self):
        cambios = {b: [{'p': f'Respondida {b}', 'r': 'Sí.'}, {'p': f'Saltada {b}', 'r': ' '}] for b in ('preguntas', 'propias')}
        with tempfile.TemporaryDirectory() as tmp:
            item = entrevistas.load(raiz(tmp, rapidas=[{'p': 'Saltada', 'r': ''}], **cambios))[0]
        html = entrevistas.cuerpo(item, 'https://x.es/', {'whatsapp': '#', 'telegram': '#', 'discord': '#'})
        self.assertEqual(html.count('Respondida'), 2)
        self.assertNotIn('Saltada', html)
        self.assertNotIn('en-una-linea', html)

    def test_profesion_larga_no_corta_el_titulo(self):
        title, description = builder.interview_seo({**FICHA, 'nombre': 'Ana Pérez',
                                                    'profesion': 'Escritora y profesora de literatura española e hispanoamericana'})
        self.assertEqual(title, 'Entrevista a Ana Pérez: «Un libro»')
        self.assertLessEqual(len(description), 160)


class Autopublicados(unittest.TestCase):
    def visible(self, **cambios):
        with tempfile.TemporaryDirectory() as tmp:
            isbn = entrevistas.isbn_entrevistados.__wrapped__(raiz(tmp, **cambios))
        with mock.patch.object(entrevistas, 'isbn_entrevistados', return_value=isbn):
            return portada_provisional.en_la_web({**LIBRO, 'autopublicado': True})

    def test_solo_con_entrevista_publicada(self):
        self.assertTrue(self.visible())
        self.assertFalse(self.visible(aprobada=False))
        self.assertFalse(self.visible(ejemplo=True))
        self.assertFalse(self.visible(isbn=[]))

    def test_sigue_haciendo_falta_portada_real(self):
        with mock.patch.object(entrevistas, 'isbn_entrevistados', return_value=frozenset({ISBN})):
            self.assertFalse(portada_provisional.en_la_web({**LIBRO, 'autopublicado': True, 'autorizacion_o_base_uso': portada_provisional.GENERATED_BASIS}))
            self.assertFalse(portada_provisional.en_la_web({**LIBRO, 'autopublicado': True, 'estado': 'borrador'}))

    def test_los_que_david_conserva_tienen_pagina(self):
        libro = {**LIBRO, 'autopublicado': True}
        with mock.patch.object(entrevistas, 'isbn_entrevistados', return_value=frozenset()):
            self.assertFalse(portada_provisional.en_la_web(libro))
            for isbn in portada_provisional.AUTOPUBLICADOS_CON_PAGINA:
                self.assertTrue(portada_provisional.en_la_web({**libro, 'isbn13': isbn}))

    def test_un_fichero_roto_no_para_la_carga(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = raiz(tmp)
            (root / 'data/entrevistas/rota.json').write_text('{', encoding='utf-8')
            (root / 'data/entrevistas/lista.json').write_text('[1]', encoding='utf-8')
            self.assertEqual(entrevistas.isbn_entrevistados.__wrapped__(root), frozenset({ISBN}))


class IdaYVuelta(unittest.TestCase):
    def setUp(self):
        self.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.data = {'categorias': [], 'libros': [LIBRO], 'libro_categorias': []}
        builder.index_categories(self.data)
        for patch in (mock.patch.dict(builder.AUTHOR_TEXTS, {}, clear=True), mock.patch.object(builder, 'image', return_value='')):
            patch.start()
            self.addCleanup(patch.stop)

    def con(self, *items):
        return mock.patch.object(entrevistas, 'publicadas', return_value=items)

    def test_la_ficha_de_autor_enlaza_y_se_indexa(self):
        def ficha():
            return builder.render_author(AUTORA, self.data, [LIBRO], self.template, [AUTORA], '2026-12-31')
        with self.con():
            self.assertNotIn(entrevistas.BASE + 'ana', ficha())
            self.assertTrue(builder.author_is_thin(AUTORA, 1))
        with self.con(FICHA):
            html = ficha()
            self.assertFalse(builder.author_is_thin(AUTORA, 1))
        self.assertIn(f'href="{PAGINA}"', html)
        self.assertIn('https://ana.example/', html)
        self.assertNotIn('noindex', html.split('</head>')[0])

    def test_la_ficha_del_libro_enlaza(self):
        with self.con():
            self.assertNotIn(PAGINA, builder.render_book(self.data, LIBRO, self.template))
        with self.con(FICHA):
            html = builder.render_book(self.data, LIBRO, self.template)
        self.assertIn(f'href="{PAGINA}"', html)
        self.assertIn('Entrevista a Ana Prueba sobre este libro', html)

    def pagina(self, **cambios):
        item = {**FICHA, **cambios}
        return builder.render_interview_page(self.template, item, *builder.interview_links(item, [AUTORA], [LIBRO]))

    def test_la_entrevista_enlaza_a_su_gente_y_sus_libros(self):
        html = self.pagina()
        self.assertIn('href="/recomendaciones/autores/ana-prueba/"', html)
        self.assertIn('href="/recomendaciones/libros/un-libro/"', html)
        web = re.search(r'<a href="https://ana[.]example/"[^>]*>', html)[0]
        self.assertNotIn('nofollow', web)
        articulo = esquema(html)
        persona, libro = articulo['about']
        self.assertEqual(persona['@id'], 'https://davidportodiaz.com/recomendaciones/autores/ana-prueba/#person')
        self.assertEqual(persona['sameAs'], ['https://ana.example/'])
        self.assertEqual(libro['@id'], 'https://davidportodiaz.com/recomendaciones/libros/un-libro/#book')
        self.assertEqual(articulo['dateModified'], '2027-01-15')

    def test_quien_traduce_ilustra_o_narra_se_enlaza_en_los_dos_sentidos(self):
        for oficio, campo in (('traductores', 'traductores'), ('ilustradores', 'ilustradores'), ('narradores', 'narradores')):
            with self.subTest(oficio):
                nombre, ficha = 'Berta Ejemplo', f'/recomendaciones/{oficio}/berta-ejemplo/'
                p = {'oficio': oficio, 'nombre': nombre, 'url': ficha, 'libros': [{**LIBRO, campo: [nombre]}]}
                item = {**FICHA, 'nombre': nombre, 'autor': None, 'ficha_oficio': ficha}
                with mock.patch.object(builder, 'oficios', return_value={oficio: [p]}), mock.patch.object(builder, 'gente_pantalla', return_value={}):
                    builder.index_categories(self.data)
                    with self.con():
                        self.assertNotIn(PAGINA, builder.render_oficio(p, self.data, self.template, {}))
                    with self.con(item):
                        suya = builder.render_oficio(p, self.data, self.template, {})
                    charla = builder.render_interview_page(self.template, item, *builder.interview_links(item, [AUTORA], [LIBRO], self.data))
                self.assertIn(f'href="{PAGINA}"', suya)
                self.assertIn(f'href="{ficha}"', charla)
                persona = esquema(charla)['about'][0]
                self.assertEqual(persona['@id'], f'https://davidportodiaz.com{ficha}#persona')
                self.assertIn(f'"@id":"{persona["@id"]}"', suya.replace('": "', '":"'))
                self.assertIn('subjectOf', suya)

    def test_sin_catalogo_la_entrevista_sale_igual(self):
        html = self.pagina(autor='nadie', isbn=['9788400000011'], redes=[])
        self.assertNotIn('Dónde seguir', html)
        self.assertEqual(esquema(html)['about'][1], {'@type': 'Book', 'name': 'Un libro'})

    def test_titulo_y_descripcion_caben_sin_cortarse(self):
        for nombre, libro in (('Ana Prueba', 'Un libro'), ('María de las Mercedes Fernández-Villaverde', 'El larguísimo título de una novela que no se acaba nunca')):
            title, description = builder.interview_seo({**FICHA, 'nombre': nombre, 'libro': libro})
            self.assertLessEqual(len(title), 75)
            self.assertLessEqual(len(description), 160)
            self.assertTrue(title.startswith(f'Entrevista a {nombre}, escritora'))


class Alta(unittest.TestCase):
    def test_foto_sin_ubicacion_y_sin_aprobar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = raiz(tmp)
            exif = Image.Exif()
            exif[0x0112] = 6                      # tumbada, como sale de un móvil
            exif[0x8825] = {1: 'N', 2: (43.0, 0.0, 0.0)}  # ubicación
            foto = root / 'movil.jpg'
            Image.new('RGB', (1600, 1200), 'navy').save(foto, exif=exif)
            datos = {k: FICHA[k] for k in ('nombre', 'oficio', 'profesion', 'libro', 'frase')}
            ficha = entrevista_alta.alta(root, 'eva-prueba', datos, foto, foto)
            item = json.loads(ficha.read_text(encoding='utf-8'))
            self.assertIs(item['aprobada'], False)
            with Image.open(root / item['foto'][1:]) as im:
                self.assertEqual((im.size, len(im.getexif())), ((800, 1000), 0))
            with Image.open(root / item['libro_portada'][1:]) as im:
                self.assertGreater(im.height, im.width)  # enderezada
            with self.assertRaises(SystemExit):
                entrevista_alta.alta(root, 'eva-prueba', datos, foto)


if __name__ == '__main__':
    unittest.main()
