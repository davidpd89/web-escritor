"""Autopublicados y ediciones en otra lengua sin sinopsis (23/12/2026, PENDIENTES: «Filtro editorial/autopublicado (KDP
sin ISBN) y limpieza de otros idiomas al publicar»). Solo libros sintéticos.

- scripts/reading_autopublicado.py: detector único y campo derivado `autopublicado: true` (cada carga, todo el
  catálogo: reading_quarantine.repair_autopublicado). Desde el 23/12 (David: la web es solo de libros con editorial)
  un autopublicado no sale en la web (portada_provisional.en_la_web) ni entra en la carga; no hay casilla en el panel.
  El contrato de que no aparece en ninguna página, sitemap ni índice está en tests/test_autopublicados_fuera_web.py.
- scripts/reading_sinopsis_idioma.py: lengua de la edición por título + ISBN cuando no hay sinopsis castellana, y el
  «Idioma» de la ficha de Amazon (reading-amazon-audit.apply_ficha_completa). La carga retira a borrador (se conserva).
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_autopublicado as auto  # noqa: E402
import reading_quarantine  # noqa: E402
import reading_sinopsis_idioma as idioma  # noqa: E402

bspec = importlib.util.spec_from_file_location('build_catalogue_autopublicado', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(bspec)
bspec.loader.exec_module(builder)
aspec = importlib.util.spec_from_file_location('reading_amazon_audit_autopublicado', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(aspec)
aspec.loader.exec_module(audit)

CASTELLANA = ('Una joven llega a la ciudad para buscar a su hermana, desaparecida hace años, y descubre que la familia '
              'guarda un secreto que cambiará su vida para siempre.')


def libro(**campos):
    base = {'id': 'isbn-9780000000001', 'titulo': 'Un título', 'autores': ['Ana Pérez Gil'], 'editorial': 'Anagrama',
            'isbn13': '9780000000001', 'idioma': 'es', 'estado': 'publicado'}
    return {**base, **campos}


class Detector(unittest.TestCase):
    def test_plataformas_de_autopublicacion(self):
        for sello in ('Independently Published', 'Sello: Independently Published', 'Lulu.com', 'Lulu Press, Inc.',
                      'Createspace Independent Publishing Platform', 'Amazon KDP', 'Self Publisher', 'Autoeditado',
                      'Grupo Editorial Círculo Rojo', 'Bubok Publishing', 'Palibrio',
                      'PublishDrive', 'Bookmundo', 'Lucid Page Media', 'tiptop', 'Luprion', 'EduMaterial',
                      'Editorial Letra Minúscula', 'Mascarón de Proa', 'Edición Punto Didot', 'Colección Dorada Editorial'):
            self.assertTrue(auto.motivo(libro(editorial=sello)), sello)

    def test_isbn_de_autor_editor_y_asin_sin_isbn(self):
        self.assertIn('978-84-09', auto.motivo(libro(isbn13='9788409123456')))
        # «GTA VI», de «Jack Press» como autor y como sello: el ISBN es de Lulu (27/12).
        self.assertIn('9780557', auto.motivo(libro(isbn13='9780557000005', editorial='Jack Press', autores=['Jack Press'])))
        self.assertIn('9798237', auto.motivo(libro(isbn13='9798237000009', editorial='Grupo Editorial Inventado')))
        self.assertIsNone(auto.motivo(libro(isbn13='9798217000003', editorial='Penguin Workshop')))
        self.assertIn('ASIN', auto.motivo(libro(isbn13='', asin='B0ABCDEFGH')))
        self.assertIsNone(auto.motivo(libro(isbn13='', asin='8433900000')))

    def test_el_autor_como_sello_solo_si_es_una_persona_sin_ficha_de_sello(self):
        self.assertTrue(auto.motivo(libro(editorial='Ana Pérez Gil')))
        self.assertTrue(auto.motivo(libro(editorial='ana perez gil')))
        # Autor corporativo, sello con ficha o una sola palabra: no es el autor firmando como editor.
        self.assertIsNone(auto.motivo(libro(editorial='Susaeta Ediciones', autores=['Susaeta Ediciones'])))
        self.assertIsNone(auto.motivo(libro(editorial='Ana Pérez Gil', editorial_catalogo_slug='ana-perez-gil')))
        self.assertIsNone(auto.motivo(libro(editorial='DK', autores=['DK'])))

    def test_editoriales_normales_y_valores_raros(self):
        for book in (libro(), libro(editorial='Lumen'), libro(editorial=None), libro(editorial=123, autores=None),
                     libro(isbn13='9788433900000'), {}):
            self.assertIsNone(auto.motivo(book), book)
        self.assertIsNone(auto.motivo('no es un libro'))
        self.assertFalse(auto.marca(None))

    def test_editoriales_reconocidas_aunque_el_isbn_sea_de_autor_editor(self):
        self.assertIsNone(auto.motivo(libro(editorial='RBA Libros', isbn13='9788409805600')))
        self.assertIsNone(auto.motivo(libro(editorial='Wizards of the Coast', autores=['Wizards of the Coast'])))

    def test_rotulo_solo_con_marca_y_motivo(self):
        suyo = libro(editorial='Editorial Letra Minúscula', autopublicado=True, editorial_catalogo_slug='letra-minuscula')
        vieja = libro(editorial='RBA Libros', isbn13='9788409805600', autopublicado=True, editorial_slug='rba')
        normal = libro(editorial_slug='anagrama')
        self.assertEqual([auto.editorial_visible(b) for b in (suyo, vieja, normal)], ['Autopublicado', 'RBA Libros', 'Anagrama'])
        self.assertEqual([builder.book_publisher_slug(b) for b in (suyo, vieja, normal)], ['', 'rba', 'anagrama'])
        for _ in range(2):  # idempotente
            auto.rotular([suyo, vieja, normal])
            self.assertEqual([b['editorial'] for b in (suyo, vieja, normal)], ['Autopublicado', 'RBA Libros', 'Anagrama'])
            self.assertNotIn('editorial_catalogo_slug', suyo)
        self.assertEqual([builder.sello_real(b) for b in (suyo, vieja, {})], ['', 'RBA Libros', ''])

    def test_autopublicado_con_sello_de_plataforma_no_enlaza_ficha(self):
        # Forma de los libros que tumbaron la paridad de editoriales el 02/01 (run 53294439975): isbn-9788409923762,
        # ISBN de autor-editor con `editorial_slug` 'autoedicion', y BoD con 'bod-books-on-demand' (isbn-9788410929999).
        autor_editor = libro(id='isbn-9788409923762', isbn13='9788409923762', editorial='Autoedición',
                             autopublicado=True, editorial_slug='autoedicion')
        bod = libro(id='isbn-9788410929999', isbn13='9788410929999', editorial='BoD - Books on Demand',
                    autopublicado=True, editorial_slug='bod-books-on-demand')
        con_sello = libro(editorial_catalogo_slug='anagrama-cat', editorial_slug='anagrama')
        self.assertEqual([auto.slug_ficha_editorial(b) for b in (autor_editor, bod, con_sello, None)],
                         ['', '', 'anagrama-cat', ''])
        self.assertEqual([builder.book_publisher_slug(b) for b in (autor_editor, bod, con_sello)], ['', '', 'anagrama-cat'])

    def test_contratos_de_enlace_editorial_usan_la_regla_del_constructor(self):
        # Clase del fallo del 02/01: un contrato con su propia copia de «qué ficha de sello enlaza el libro» deja de
        # coincidir con el constructor. Todo contrato que compruebe ese enlace usa slug_ficha_editorial (o rotula antes).
        copian = []
        for path in sorted((ROOT / 'tests').glob('test*.py')):
            text = path.read_text(encoding='utf-8')
            if path.name == Path(__file__).name or 'editorial_slug' not in text:
                continue
            if ("'catalogue-publisher'" in text or "'/recomendaciones/editoriales/' +" in text) and not any(
                    regla in text for regla in ('slug_ficha_editorial', 'rotular(', 'book_publisher_slug')):
                copian.append(path.name)
        self.assertEqual(copian, [])

    def test_los_textos_no_tratan_autopublicado_como_una_empresa(self):
        book = {'editorial': auto.ROTULO, 'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2024-01-02'}
        self.assertTrue(builder.edition_label(book).startswith('la autopublicada ('))
        self.assertTrue(builder.edition_label({**book, 'editorial': ''}).startswith('la de otra editorial'))
        self.assertIn('Edición autopublicada en castellano', builder.base_description(
            'X, de Ana Pérez. Edición de Letra Minúscula en castellano, en tapa blanda.', 'X', auto.ROTULO))

    def test_marca_pone_y_quita_el_campo_y_es_idempotente(self):
        book = libro(editorial='Independently Published')
        self.assertTrue(auto.marca(book))
        self.assertIs(book['autopublicado'], True)
        self.assertFalse(auto.marca(book))
        book['editorial'] = 'Anagrama'
        self.assertTrue(auto.marca(book))
        self.assertNotIn('autopublicado', book)
        self.assertFalse(auto.marca(book))

    def test_la_carga_lo_calcula_sin_retirar_ni_fechar(self):
        libros = [libro(editorial='Lulu.com'), libro(), libro(editorial='Anagrama', autopublicado=True)]
        self.assertIn(reading_quarantine.repair_autopublicado, reading_quarantine.REPAIRS)
        self.assertEqual(reading_quarantine.repair_autopublicado(libros, ROOT, '2026-12-23'), 2)
        self.assertEqual([b.get('autopublicado') for b in libros], [True, None, None])
        self.assertEqual({b['estado'] for b in libros}, {'publicado'})
        self.assertFalse(any('fecha_actualizacion' in b for b in libros))

    def test_las_listas_son_las_mismas_en_la_alta(self):
        import reading_ttl_source
        spec = importlib.util.find_spec('reading_intake_pipeline')
        self.assertIsNotNone(spec)
        self.assertIs(reading_ttl_source.SELF_PUBLISHED, auto.ISBN_AUTOR_EDITOR)
        texto = (ROOT / 'scripts/reading_intake_pipeline.py').read_text(encoding='utf-8')
        self.assertNotIn('SELF_PUBLISHING', texto)


class AltaAdmitida(unittest.TestCase):
    """Los autopublicados entran como los demás (David, 02/01/2027); el detector solo los marca."""

    def test_amazon_los_monta(self):
        import catalogo_amazon as ca
        from test_catalogo_amazon import isbn, item
        for caso in (item(publisher='Independently published'), item(publisher='Lulu.com'),
                     item(ean=isbn('978840900001')), item(publisher='Benito Pérez Galdós')):
            with self.subTest(caso['itemInfo']['byLineInfo']['manufacturer']):
                self.assertTrue(ca.to_record({'item': caso}, '2026-12-23')['editorial'])


class PanelDelCatalogo(unittest.TestCase):
    def test_campo_valido_solo_true(self):
        self.assertIn('autopublicado', builder.BOOK_FIELDS)
        texto = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn('b.get("autopublicado", True) is True', texto)

    def test_sin_casilla_de_autopublicados(self):
        self.assertFalse(hasattr(builder, 'SELF_PUBLISHED'))
        self.assertEqual(builder.edition_tokens({'titulo': 'Dune', 'autopublicado': True}), [])
        self.assertEqual(builder.edition_tokens({'titulo': 'Dune (Edición coleccionista)'}), [builder.SPECIAL_EDITION, 'edicion-coleccionista'])


class EdicionSinSinopsisCastellana(unittest.TestCase):
    def test_titulo_ajeno_con_isbn_de_fuera(self):
        self.assertEqual(idioma.lengua_de_la_edicion(libro(titulo='Dawn of the Zombie Apocalypse', editorial='Ifwg')), 'en')
        self.assertEqual(idioma.lengua_de_la_edicion(libro(titulo='O desenvolvemento infantil ata os 6 anos',
                                                           editorial='Lulu.com')), 'pt')

    def test_lo_dudoso_sigue_publicado(self):
        casos = (
            libro(titulo='Dawn of the Zombie Apocalypse', isbn13='9788400000001'),            # ISBN español
            libro(titulo='Dawn of the Zombie Apocalypse', sinopsis_completa=CASTELLANA),      # texto castellano
            libro(titulo='Vivir adrede / To Live Purposely'),                                 # bilingüe
            libro(titulo='Abecedarios: Mexican Folk Art ABCs in English and Spanish'),
            libro(titulo='Puedo Ser Fuerte (I Can Be)'),                                      # traducción entre paréntesis
            libro(titulo='The witch and the beast, 5', editorial='Pika Ediciones'),           # sello castellano
            libro(titulo='Ravenloft: The Horrors Within | Libro de expansión'),               # tildes castellanas
            libro(titulo='Programas de intervención para alumnos con n.E.E'),                 # «e» repetida
            libro(titulo='The Old Man'),                                                      # una sola palabra propia
            libro(titulo='Dawn of the Zombie Apocalypse', isbn13=''),
        )
        for book in casos:
            self.assertIsNone(idioma.lengua_de_la_edicion(book), book['titulo'])

    def test_la_carga_la_aparta_sin_borrar_nada(self):
        libros = [libro(titulo='Charro Claus and the Tejas Kid', descripcion_breve='X, de A. Edición de B en castellano, en tapa.'),
                  libro(titulo='El amor de una madre')]
        self.assertEqual(reading_quarantine.repair_retire_otra_lengua(libros, ROOT, '2026-12-23'), 1)
        self.assertEqual([b['estado'] for b in libros], ['borrador', 'publicado'])
        self.assertEqual(libros[0]['idioma'], 'en')
        self.assertEqual(libros[0]['titulo'], 'Charro Claus and the Tejas Kid')
        self.assertIn(' en inglés,', libros[0]['descripcion_breve'])


class IdiomaDeLaFichaDeAmazon(unittest.TestCase):
    def test_codigo_lengua(self):
        for nombre, codigo in (('Español', 'es'), ('castellano', 'es'), ('Spanish', 'es'), ('Inglés', 'en'),
                               ('English', 'en'), ('Portugués', 'pt'), ('Catalán', 'ca'), ('Francés', 'fr'),
                               ('Alemán, Español, Francés, Inglés', 'es'), ('Catalán, Español', 'es'),
                               ('Catalán, Inglés', 'ca'), ('Klingon', None), ('', None), (None, None)):
            self.assertEqual(idioma.codigo_lengua(nombre), codigo, nombre)

    def record(self, lengua, isbn='9780000000001'):
        return {'estado': 'ok', 'asin': '0000000001', 'fecha': '2026-12-23', 'ficha': {'idioma': lengua, 'isbn13': isbn}}

    def test_ficha_de_esta_edicion_en_otra_lengua_anota_el_idioma(self):
        book = libro(titulo='Dawn of the Zombie Apocalypse')
        self.assertIn('idioma', audit.apply_ficha(book, self.record('Inglés')))
        self.assertEqual(book['idioma'], 'en')
        self.assertEqual(idioma.lengua_de_la_edicion(book), 'en')
        self.assertNotIn('idioma', audit.apply_ficha(book, self.record('Inglés')))

    def test_ficha_castellana_o_de_otra_edicion_no_cambia_nada(self):
        for record in (self.record('Español'), self.record('Inglés', isbn='9780000000099'), self.record(None),
                       self.record('Alemán, Español, Francés')):
            book = libro()
            self.assertNotIn('idioma', audit.apply_ficha(book, record))
            self.assertEqual(book['idioma'], 'es')


if __name__ == '__main__':
    unittest.main()
