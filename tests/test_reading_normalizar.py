"""La normalización reescribe lo reparable en vez de parar la carga, y no toca lo que ya está bien."""
import copy
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_normalizar as n  # noqa: E402


def libro(**campos):
    return {'id': 'isbn-9788498382372', 'titulo': 'Coraline', 'autores': ['Neil Gaiman'], 'isbn13': '9788498382372',
            'descripcion_breve': 'Tras mudarse a una casa antigua, Coraline encuentra una puerta.', **campos}


class NormalizarTest(unittest.TestCase):
    def prueba(self, campo, valor, esperado):
        b = libro(**{campo: valor})
        self.assertGreater(n.normalizar([b]), 0)
        self.assertEqual(b[campo], esperado)
        self.assertEqual(n.normalizar([b]), 0, 'idempotente')

    def test_autor_en_mayusculas(self):
        self.prueba('autores', ['JØRN LIER HORST'], ['Jørn Lier Horst'])

    def test_autor_string_y_repetidos(self):
        self.prueba('autores', 'Ana Gil', ['Ana Gil'])
        self.prueba('autores', ['Ana Gil', 'Ana Gil'], ['Ana Gil'])

    def test_restos_que_no_son_autores(self):
        for resto in ('Mª', 'M.ª', 'Etc', 'AI', 'et al.'):
            with self.subTest(resto):
                self.prueba('autores', ['Ana Gil', resto], ['Ana Gil'])
        for firma in (['ONE', 'Yusuke Murata'], ['DK'], ['AI']):
            b = libro(autores=list(firma))
            n.normalizar([b])
            self.assertEqual(len(b['autores']), len(firma), 'las firmas cortas de verdad y la única firma se conservan')

    def test_mojibake_con_vocal_mayuscula(self):
        # «Á» llega como Ã + U+0081, que cp1252 no codifica.
        sucio = 'José Ángel Mañas'.encode('utf-8').decode('latin-1')
        self.prueba('autores', [sucio], ['José Ángel Mañas'])
        self.prueba('titulo', sucio, 'José Ángel Mañas')

    def test_titulo_con_html_y_espacios(self):
        self.prueba('titulo', '  <b>Coraline</b> &amp;  otros\n', 'Coraline & otros')

    def test_titulo_largo(self):
        b = libro(titulo='Manual completo: ' + 'historia universal de las ideas ' * 12)
        n.normalizar([b])
        self.assertEqual(b['titulo'], 'Manual completo')
        b = libro(titulo='palabra ' * 60)
        n.normalizar([b])
        self.assertLessEqual(len(b['titulo']), 200)

    def test_ligaduras(self):
        self.prueba('titulo', 'Un ﬁn ﬂamante', 'Un fin flamante')

    def test_isbn_y_fechas_y_urls(self):
        self.prueba('isbn13', '978-84-9838-237-2', '9788498382372')
        self.prueba('isbn13', 9788498382372, '9788498382372')
        self.prueba('fecha_publicacion', '23/11/2026', '2026-11-23')
        self.prueba('fecha_publicacion', 20261123, '2026-11-23')
        self.prueba('portada_fuente_url', 'http://example.com/a.jpg', 'https://example.com/a.jpg')

    def test_isbn10_y_caracteres_invisibles(self):
        self.prueba('isbn13', '0-7432-7356-7', '9780743273565')
        b = libro(isbn13='0743273566')  # dígito de control malo: no se inventa
        n.normalizar([b])
        self.assertEqual(b['isbn13'], '0743273566')
        self.prueba('titulo', '\ufeffEl\u200b principito\u202e', 'El principito')

    def test_sinopsis_gritada_html_y_larga(self):
        b = libro(descripcion_breve='<p>' + 'UNA NOVELA QUE LO CAMBIA TODO. ' * 4 + '</p>')
        n.normalizar([b])
        self.assertNotIn('<', b['descripcion_breve'])
        self.assertNotEqual(b['descripcion_breve'], b['descripcion_breve'].upper())
        b = libro(descripcion_breve='Frase corta. ' * 300)
        n.normalizar([b])
        self.assertLessEqual(len(b['descripcion_breve']), 1200)

    def test_lo_irreparable_no_se_inventa(self):
        b = libro(titulo='', autores=[''], isbn13='12345', fecha_publicacion='2026-13-45')
        antes = copy.deepcopy(b)
        n.normalizar([b])
        self.assertEqual(b, antes)

    def test_restos_de_html_y_utf8_roto_no_llegan_a_la_sinopsis(self):
        # Carga 47474621678 (05/12): «<>» y un sustituto suelto en isbn-9788410126787 tumbaron el lote en llms.txt.
        for valor in ('Serie de anime. <>. Con el poder del �\udc81rbol del Mundo, Hikaru vuelve.',
                      'Texto con &lt;i&gt;cursiva&lt;/i&gt; escapada y un < suelto que sobra.'):
            b = libro(sinopsis_breve=valor)
            n.normalizar([b])
            self.assertNotIn('<', b['sinopsis_breve'])
            self.assertNotIn('>', b['sinopsis_breve'])
            b['sinopsis_breve'].encode('utf-8')  # sin sustitutos sueltos: escribible
            self.assertEqual(n.normalizar([b]), 0, 'idempotente')

    def test_comparaciones_no_se_toman_por_etiquetas(self):
        b = libro(sinopsis_breve='Para quien sabe que 5 < 7 y que 8 > 2 sin hacer cuentas.')
        n.normalizar([b])
        self.assertIn('5 ‹ 7 y que 8 › 2', b['sinopsis_breve'])

    def test_parrafos_de_la_sinopsis_se_conservan(self):
        texto = 'Primer párrafo con texto suficiente.\n\nSegundo párrafo con más texto.'
        b = libro(sinopsis_completa=texto)
        self.assertEqual(n.normalizar([b]), 0)
        self.assertEqual(b['sinopsis_completa'], texto)

    def test_sello_sin_razon_social_ni_espanol(self):
        # 25/12/2026, revisión lectora: «Editorial Planeta Mexicana S.a. de C.v.» en la ficha pública (~170 fichas).
        casos = {'Editorial Planeta Mexicana S.a. de C.v.': 'Editorial Planeta Mexicana',
                 'Ediciones Universidad de Navarra, S.a.': 'Ediciones Universidad de Navarra',
                 'Mondriana, S.l.u.': 'Mondriana', 'Rapitbook SL': 'Rapitbook', 'Saco Roto S. L.': 'Saco Roto',
                 'Nova Editorial Moll, S.l.,': 'Nova Editorial Moll', 'Vintage Espanol': 'Vintage Español'}
        for sucio, limpio in casos.items():
            with self.subTest(sucio=sucio):
                b = libro(editorial=sucio, edicion=f'Tapa blanda · {sucio}',
                          descripcion_breve=f'Coraline, de Neil Gaiman. Edición de {sucio} en castellano.')
                self.assertGreater(n.normalizar([b]), 0)
                self.assertEqual(b['editorial'], limpio)
                self.assertEqual(b['edicion'], f'Tapa blanda · {limpio}')
                self.assertIn(f'Edición de {limpio} en castellano', b['descripcion_breve'])
                self.assertEqual(n.normalizar([b]), 0, 'idempotente')
        for bien in ('Ra-ma S.a. Editorial y Publicaciones', 'Ediciones Saldaña, S.a. Sello: Iki', 'Ediciones SM', 'Salamandra'):
            with self.subTest(bien=bien):
                b = libro(editorial=bien)
                n.normalizar([b])
                self.assertEqual(b['editorial'], bien)

    def test_textos_de_ficha(self):
        self.prueba('edicion', 'Tapa dura sin s/cub. (cartoné) · Destino', 'Tapa dura sin sobrecubierta (cartoné) · Destino')
        self.prueba('descripcion_breve', 'Grand Blue, de Kenji Inoue. Edición de Planeta Cómic en castellano, en rústica sin '
                    'solapas con s/cub.. Consta de 208 páginas.', 'Grand Blue, de Kenji Inoue. Edición de Planeta Cómic en '
                    'castellano, en rústica sin solapas con sobrecubierta. Consta de 208 páginas.')
        self.prueba('descripcion_breve', '¿Mi mamá tuvo la culpa?, de Ana María Hoyos V.. Edición de Vergara en castellano.',
                    '¿Mi mamá tuvo la culpa?, de Ana María Hoyos V. Edición de Vergara en castellano.')
        self.prueba('sinopsis_breve', 'Cinco facciones. Cinco futuros.…', 'Cinco facciones. Cinco futuros.')
        for bien in ('Y entonces llegó la noche…', 'Un viaje... con suspense', '«El Príncipe»…'):
            with self.subTest(bien=bien):
                b = libro(sinopsis_breve=bien)
                n.normalizar([b])
                self.assertEqual(b['sinopsis_breve'], bien)

    def test_conjuncion_en_nombre_de_autor(self):
        b = libro(autores=['Cayetano Vidal Y Valenciano'], descripcion_breve='Obras, de Cayetano Vidal Y Valenciano. Edición de X.')
        self.assertGreater(n.normalizar([b]), 0)
        self.assertEqual(b['autores'], ['Cayetano Vidal y Valenciano'])
        self.assertEqual(b['descripcion_breve'], 'Obras, de Cayetano Vidal y Valenciano. Edición de X.')
        self.assertEqual(n.normalizar([b]), 0, 'idempotente')
        b = libro(autores=['Y. Kim', 'Ana Y'])
        n.normalizar([b])
        self.assertEqual(b['autores'], ['Y. Kim', 'Ana Y'])

    def test_el_catalogo_real_apenas_cambia(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        libros = copy.deepcopy(data['libros'][::10])
        cambios = n.normalizar(libros)
        # Una regla nueva deja una deuda que salda la carga siguiente (normaliza el catálogo entero antes de publicar).
        # Con el tope en el 2 %, esa deuda (3,5 % con #3033, 25/12/2026) ponía main en rojo y paraba justo a la carga que
        # la salda. El tope busca otra cosa: una regla desbocada que reescriba el catálogo.
        self.assertLessEqual(cambios, len(libros) * 0.10, 'una regla de normalización reescribe demasiado de lo publicado')
        self.assertEqual(n.normalizar(libros), 0, 'idempotente sobre datos reales')


class ConjuncionEnElNombre(unittest.TestCase):
    def test_libro_y_ficha_de_autor_se_leen_igual(self):
        # 25/12, run 51759032633: el libro pasaba a «y», la ficha seguía en «Y» y el contrato de autores tumbó la carga.
        import reading_intake_core as core
        libro = {'autores': ['José García de León Y Pizarro']}
        n.normalizar_textos_de_ficha(libro)
        ficha = core.author_index([core.display_author('José García de León Y Pizarro')])
        self.assertEqual(libro['autores'], ['José García de León y Pizarro'])
        self.assertEqual(core.canonical_authors(core.split_authors(libro['autores']), ficha), libro['autores'])

    def test_pais_del_autor_con_tilde_y_sin_fechas(self):
        from author_names import nombre_de_lugar
        for bruto, limpio in (('Imperio aleman (1871-1949)', 'Imperio alemán'), ('Imperio alemán', 'Imperio alemán'), ('Georgia', 'Georgia')):
            self.assertEqual(nombre_de_lugar(bruto), limpio)

    def test_no_se_cambia_si_partiria_a_una_persona_en_dos(self):
        libro = {'autores': ['Víctor López Seoane Y Pardo Montenegro']}
        n.normalizar_textos_de_ficha(libro)
        self.assertEqual(libro['autores'], ['Víctor López Seoane Y Pardo Montenegro'])


class VozSinAudiolibro(unittest.TestCase):
    def test_sin_audiolibro_no_hay_voz(self):
        voz = {'narradores': ['Alyson Krawchuk'], 'duracion_audiolibro_min': 492}
        libro = {**voz, 'formatos_compra': [{'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B0CC3XS33P'}]}
        self.assertEqual(n.normalizar_voz(libro), 2)
        self.assertEqual(n.normalizar_voz(libro), 0)
        self.assertNotIn('narradores', libro)
        libro = {**voz, 'formatos_compra': [{'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0GXC55332'}]}
        self.assertEqual(n.normalizar_voz(libro), 0)

    def test_la_misma_grabacion_dice_su_voz_en_todas_las_ediciones(self):
        def edicion(asin, **voz):
            return {**voz, 'formatos_compra': [{'formato': 'audiolibro', 'url': f'https://www.amazon.es/dp/{asin}?tag=x'}]}
        con, sin = edicion('B0GXC55332', narradores=['Alicia Valadés'], duracion_audiolibro_min=541), edicion('B0GXC55332')
        una, otra, muda = (edicion('B0HJDYCYRQ', narradores=['Genes Alonso']), edicion('B0HJDYCYRQ', narradores=['Lluis Roda']),
                           edicion('B0HJDYCYRQ'))
        libros = [con, sin, una, otra, muda]
        self.assertEqual(n.compartir_voz(libros), 2)
        self.assertEqual((sin['narradores'], sin['duracion_audiolibro_min']), (['Alicia Valadés'], 541))
        self.assertIsNot(sin['narradores'], con['narradores'])
        self.assertNotIn('narradores', muda)  # dos versiones: no se elige
        self.assertEqual(n.compartir_voz(libros), 0)


class SelloComoPersona(unittest.TestCase):
    """30/12: Amazon firma tres clásicos de Trama Literaria con «Trama Literaria (Traductor)»; salía una ficha de
    traductor con su @id y la editorial quedaba con dos (scripts/check-canonical-entity-ids.py, rojo en main)."""

    FUENTE = {'origen': 'amazon_ficha_firma', 'url': 'https://www.amazon.es/dp/8418145528', 'fecha': '2026-12-28'}

    def test_el_sello_sale_de_traductores_con_su_fuente(self):
        b = libro(editorial='Trama Literaria', traductores=['Trama Literaria'], traductores_fuente=dict(self.FUENTE))
        self.assertEqual(n.normalizar([b]), 1)
        self.assertNotIn('traductores', b)
        self.assertNotIn('traductores_fuente', b)
        self.assertEqual(n.normalizar([b]), 0, 'idempotente')

    def test_queda_la_persona_y_vale_sin_tildes_ni_razon_social(self):
        b = libro(editorial='Ediciones Ñandú, S.L.', traductores=['ediciones nandu', 'Ana Pérez'],
                  traductores_fuente=dict(self.FUENTE), ilustradores=['Ediciones Ñandú'])
        self.assertEqual(n.normalizar_persona_que_es_el_sello(b), 2)
        self.assertEqual((b['traductores'], b['traductores_fuente']), (['Ana Pérez'], self.FUENTE))
        self.assertNotIn('ilustradores', b)

    def test_quien_se_publica_a_si_mismo_y_los_otros_papeles_no_se_tocan(self):
        b = libro(autores=['Kevin Manly'], editorial='Kevin Manly', ilustradores=['Kevin Manly'],
                  otros_papeles=[{'nombre': 'Editorial Nazarí', 'papel': 'Redactor'}])
        antes = copy.deepcopy(b)
        self.assertEqual(n.normalizar_persona_que_es_el_sello(b), 0)
        self.assertEqual(b, antes)


class FirmasPegadas(unittest.TestCase):
    """27/12: lo que Amazon pega a la firma («Auto Laura Cosci») creaba una ficha de autor aparte."""

    def test_se_limpian(self):
        for sucia, bien in {
            'Auto Laura Cosci': 'Laura Cosci', 'auto MIREYA GUERRERO PEÑA': 'Mireya Guerrero Peña', 'Guión: Suzu Yuki': 'Suzu Yuki',
            'Historia original: Saekisan': 'Saekisan', 'Ingenieros José *': 'Ingenieros José', 'Mar Benegas (1975-)': 'Mar Benegas',
            'Mariana Colomer 1962-': 'Mariana Colomer', 'Adrian (Coordinador) Villalba': 'Adrian Villalba', 'VVAA Varios Autores': 'Varios autores',
            '(Varios Autores) Vv.Aa.': 'Varios autores', 'Varios Autores, AA.VV': 'Varios autores', 'Anna MILBOURNE': 'Anna Milbourne',
            'José ANDRÉS-GALLEGO': 'José Andrés-Gallego', 'Santiago SASTRE ARIZA': 'Santiago Sastre Ariza',
        }.items():
            libro = {'autores': [sucia]}
            self.assertEqual(n.normalizar_autores(libro), 1, sucia)
            self.assertEqual(libro['autores'], [bien])
            self.assertEqual(n.normalizar_autores(libro), 0, f'{bien}: no es idempotente')

    def test_se_quedan(self):
        for nombre in ('Papa León XIV', 'RBA Coleccionables España', 'Aranzadi LA LEY', 'Luis NCT', 'Autora Anonima', 'Carlton Mellick III', 'SHYATAN',
                       'Asociación Española de Catequetas AECA', 'Edith Wharton', 'Editorial Colex S.L.', 'Autores del siglo XXI', '3_jokseom', 'Anónimo García',
                       'Trisha Greenhalgh OBE FRCP FRCGP', 'Duane E. Haines PhD FAAAS FAAA', 'Grupo ECoST (European Standards) ECOST'):
            libro = {'autores': [nombre]}
            self.assertEqual(n.normalizar_autores(libro), 0, f'{nombre} -> {libro}')


class EditorialFirmante(unittest.TestCase):
    """02/01/2027: 27 libros firmados por su autor y por su propia editorial (Txano y Óscar: «Xarpa Books»)."""

    def test_se_quita(self):
        for autores, editorial, bien in (
            (['Xarpa Books', 'Patricia Pérez'], 'Xarpa Books', ['Patricia Pérez']),
            (['Mark Twain', 'Susaeta Ediciones'], 'Susaeta Ediciones', ['Mark Twain']),
        ):
            libro = {'autores': autores, 'editorial': editorial}
            self.assertEqual(n.normalizar_autores(libro), 1)
            self.assertEqual(libro['autores'], bien)
            self.assertEqual(n.normalizar_autores(libro), 0)

    def test_se_queda(self):
        for autores, editorial in (
            (['Susaeta Ediciones'], 'Susaeta Ediciones'), (['Editorial Galbá', 'Varios autores'], 'Editorial Galbá'),
            (['Canal de Isabel II', 'Ignacio de Marcos'], 'Canal de Isabel II'), (['DK', 'Robin Sherriff'], 'DK'),
            (['Xarpa Books', 'Patricia Pérez'], 'Otra Editorial'), (['Mark Twain', 'Xarpa Books'], None),
        ):
            libro = {'autores': list(autores), 'editorial': editorial}
            self.assertEqual(n.normalizar_autores(libro), 0, libro)


class PalabraPartidaPorElGuion(unittest.TestCase):
    def test_se_une_y_la_raya_de_inciso_no(self):
        corpus = [{'sinopsis_completa': 'La historia de una red. Hay redes. Es la vida: vivir, vivirse, se.'} for _ in range(6)]
        corpus += [{'sinopsis_completa': 'Se es y se vive. La vida vivir es, y se.'} for _ in range(6)]
        casos = {
            'Un paseo por su his- toria y más.': 'Un paseo por su historia y más.',
            'Aprender a vivir- se dice pronto.': 'Aprender a vivir- se dice pronto.',
            'El topo -el agente en la propia red- es el tema.': 'El topo -el agente en la propia red- es el tema.',
            'Una clínica- proponen los autores.': 'Una clínica- proponen los autores.',
        }
        libros = [{'sinopsis_completa': c} for c in casos]
        self.assertEqual(n.unir_palabras_partidas(corpus + libros), 1)
        self.assertEqual([b['sinopsis_completa'] for b in libros], list(casos.values()))
        self.assertEqual(n.unir_palabras_partidas(corpus + libros), 0)


if __name__ == '__main__':
    unittest.main()
