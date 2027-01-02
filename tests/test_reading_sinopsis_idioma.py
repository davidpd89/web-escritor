"""Sinopsis en otro idioma (18/12/2026): casos reales, textos que se conservan y contrato del catálogo.

Detector y reparador: scripts/reading_sinopsis_idioma.py (el mismo que usa reparar_en_origen, regla `sinopsis_idioma`).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reading_sinopsis_idioma as idioma  # noqa: E402
from contrato_libros import incumplen  # noqa: E402

AJENAS = {  # fragmentos reales publicados antes del arreglo
    'en': ('Blue is Johns favorite color in the whole wide world. The sky is blue, the sea is blue - and Johns very best '
           'friend is a soft blue elephant who goes with him to the park, to bed and to every single adventure they have.'),
    'it': ("Scopri l'universo di Panerai, la storica maison fiorentina che ha saputo unire l'eleganza del design italiano "
           'con la precisione degli strumenti per la marina militare, in una collezione che racconta la sua storia.'),
    'ca': ("Els invents més sorprenents surten de la butxaca màgica d'en Doraemon. Gaudeix de les aventures del gat "
           'còsmic que ha vingut del futur per ajudar el Nobita, que és un desastre a classe i amb els amics.'),
    'fr': ("Laissez-vous envoûter par la magie de l'Alsace, une terre d'exception où l'histoire se mêle harmonieusement "
           'aux traditions, avec ses villages fleuris, ses vignes et une cuisine qui sont au cœur de la région.'),
    'gl': ('Este libro estuda a historia da División Azul na fronte rusa dende unha perspectiva propia da historia social '
           'e cultural da guerra, a partir dos testemuños dos soldados galegos que foron ao leste e non volveron.'),
    'de': ('Im Herzen Europas, inmitten der bewegten Geschichte des 20. Jahrhunderts, erzählt der Roman von einer Familie, '
           'die sich nach dem Krieg auf der anderen Seite des Flusses ein neues Leben aufbauen muss und nicht aufgibt.'),
}
CASTELLANAS = [
    # Bilingüe: el castellano primero y la versión inglesa detrás (isbn-9788411239554): se conserva.
    ('Memoria visual de la metamorfosis de Bilbao: de ciudad industrial en declive a metrópoli de servicios, cultura y '
     'turismo. Las fotografías del autor recorren rincones singulares y documentan la construcción de los proyectos '
     'emblemáticos que cambiaron la ciudad para siempre. English version below. Visual memory of the metamorphosis of '
     'Bilbao: from a declining industrial city to a metropolis of services.'),
    # Castellano con títulos y nombres en inglés.
    ('Zapatillas de ballet es un clásico imprescindible de la literatura juvenil inglesa sobre aquellos lazos familiares '
     'que van más allá de la sangre. Pauline, Posy y Petrova Fossil son tres huérfanas que conviven en una gran casa de '
     'Londres, publicado como Ballet Shoes en 1936 y adaptado por la BBC.'),
    # Corto: no da para decidir.
    'The Secret Garden. Edición ilustrada.',
]


class Detector(unittest.TestCase):
    def test_casos_reales_en_otro_idioma(self):
        for codigo, texto in AJENAS.items():
            self.assertEqual(idioma.idioma_de(texto), codigo, texto[:40])

    def test_castellano_bilingue_y_corto_se_conservan(self):
        for texto in CASTELLANAS:
            self.assertIsNone(idioma.idioma_de(texto), texto[:40])

    def test_valores_raros_no_tumban_nada(self):
        for valor in (None, 7, '', '   '):
            self.assertIsNone(idioma.idioma_de(valor))


class Reparador(unittest.TestCase):
    def test_retira_la_ajena_y_conserva_la_castellana_con_su_procedencia(self):
        libro = {'sinopsis_completa': AJENAS['ca'], 'sinopsis_breve': CASTELLANAS[1][:300],
                 'sinopsis_fuente_url': 'https://www.todostuslibros.com/x', 'titulo': 'T'}
        self.assertEqual(idioma.repara_sinopsis_idioma(libro), 1)
        self.assertNotIn('sinopsis_completa', libro)
        self.assertEqual((libro['sinopsis_fuente_url'], libro['titulo']), ('https://www.todostuslibros.com/x', 'T'))
        self.assertIsNone(idioma.detecta_sinopsis_idioma(libro))

    def test_sin_ninguna_castellana_se_retira_tambien_la_procedencia(self):
        libro = {'sinopsis_completa': AJENAS['en'], 'sinopsis_breve': AJENAS['en'][:200],
                 'sinopsis_fuente_url': 'https://books.google.com/x', 'sinopsis_tipo': 'editorial',
                 'descripcion_breve': 'Descripción propia.'}
        self.assertEqual(idioma.repara_sinopsis_idioma(libro), 4)
        self.assertEqual(libro, {'descripcion_breve': 'Descripción propia.'})

    def test_recorta_la_traduccion_inglesa_que_sigue_a_la_castellana(self):
        # Casos reales de la ficha de Amazon (22/12): la cabecera va en línea tras el punto final, o en su párrafo.
        castellana = CASTELLANAS[1][:300].rsplit('.', 1)[0] + '.'
        for cola in (' ENGLISH DESCRIPTION Why do extraordinary companies end up competing over price?',
                     ' ENGLISH DESCRIPTION. Some secrets force you to run, and some force you to stay.',
                     ' English description a story where no one is who they claim to be.',
                     '\n\nENGLISH DESCRIPTION\n\nA woman returns to the village where she was born.'):
            libro = {'sinopsis_completa': castellana + cola, 'sinopsis_fuente_url': 'https://www.amazon.es/dp/X'}
            self.assertIsNotNone(idioma.detecta_sinopsis_idioma(libro))
            self.assertEqual(idioma.repara_sinopsis_idioma(libro), 1)
            self.assertEqual(libro, {'sinopsis_completa': castellana, 'sinopsis_fuente_url': 'https://www.amazon.es/dp/X'})
            self.assertIsNone(idioma.detecta_sinopsis_idioma(libro))
        # Mencionar el inglés dentro de una frase no es la cabecera.
        frase = {'sinopsis_completa': castellana + ' Incluye la versión en inglés del poema y un epílogo de la autora.'}
        self.assertIsNone(idioma.detecta_sinopsis_idioma(frase))

    def test_idempotente_y_no_toca_lo_castellano(self):
        for texto in CASTELLANAS:
            libro = {'sinopsis_completa': texto}
            # El bilingüe («… para siempre. English version below. Visual memory…») se queda en su parte castellana.
            esperado = texto.split(' English version below')[0]
            self.assertEqual(idioma.repara_sinopsis_idioma(libro), int(esperado != texto))
            self.assertEqual(libro, {'sinopsis_completa': esperado})
            self.assertEqual(idioma.repara_sinopsis_idioma(libro), 0)
        libro = {'sinopsis_completa': AJENAS['it']}
        idioma.repara_sinopsis_idioma(libro)
        self.assertEqual(idioma.repara_sinopsis_idioma(libro), 0)


class EdicionEnOtraLengua(unittest.TestCase):
    """P15: la sinopsis ajena más el título dicen si la edición entera es de otra lengua."""

    def libro(self, titulo, lengua):
        return {'id': 'x', 'titulo': titulo, 'idioma': 'es', 'estado': 'publicado', 'sinopsis_completa': AJENAS[lengua],
                'descripcion_breve': f'{titulo}, de A. Edición de B en castellano, en tapa blanda.'}

    def test_marca_explicita_en_el_titulo(self):
        self.assertEqual(idioma.lengua_del_titulo('Doraemon nº 07/15 (català): 7'), 'ca')
        self.assertEqual(idioma.lengua_del_titulo('Doraemon 05/15 (Catala) (Manga Kodomo)'), 'ca')
        # Sin paréntesis: 41 mangas de Planeta Cómic en catalán publicados como castellanos (02/01/2027).
        self.assertEqual(idioma.lengua_del_titulo('Naruto Català n. 50/72 (Manga Shonen)'), 'ca')
        self.assertEqual(idioma.lengua_del_titulo('Bola de Drac Sèrie Vermella n. 274 (Manga Shonen)'), 'ca')
        self.assertIsNone(idioma.lengua_del_titulo('La paloma de Ravensbrück. La vida de Neus Català'))
        self.assertIsNone(idioma.lengua_del_titulo('Bola de Dragón Serie Roja n. 274 (Manga Shonen)'))
        self.assertEqual(idioma.lengua_del_titulo('Italica (Versión en inglés) (Arte y patrimonio)'), 'en')

    def test_la_misma_sinopsis_en_varias_lenguas_separadas_por_rayas(self):
        es = ('"Berthe Morisot fue la primera representante femenina del Impresionismo. Al principio todavía trabajaba muy '
              'influida por el estilo de Manet, pero pronto desarrolló una escritura propia y única que la distinguió."')
        de = ('Berthe Morisot war die erste weibliche Vertreterin des Impressionismus. Zunächst arbeitete sie noch stark von '
              'Manets Stil beeinflusst, doch schon bald entwickelte sie ihre eigene und einzigartige Handschrift.')
        libro = {'titulo': 'Berthe Morisot', 'sinopsis_completa': f'{es} --- {de} --- {de}'}
        self.assertIn('traducción', idioma.detecta_sinopsis_idioma(libro))
        idioma.repara_sinopsis_idioma(libro)
        self.assertEqual(libro['sinopsis_completa'], es)
        self.assertIsNone(idioma.detecta_sinopsis_idioma(libro))
        self.assertIsNone(idioma.cola_traducida(f'{es} --- {es}'), 'dos partes en castellano no se cortan')

    def test_aviso_legal_en_ingles_detras_de_la_sinopsis(self):
        es = ('Este catálogo es una guía completa de todas las aves observadas en Andalucía. El autor ofrece una visión de la '
              'riqueza y la diversidad de la fauna de esta región de España.')
        en = ('This work has been selected by scholars as being culturally important, and is part of the knowledge base of '
              'civilization as we know it.')
        en2 = 'We appreciate your support of the preservation process, and thank you for being an important part of keeping it.'
        texto = f'{es}\n\n{en}\n\n{en2}'
        self.assertEqual(texto[:idioma.cola_traducida(texto)], es)
        self.assertIsNone(idioma.cola_traducida(f'{es}\n\n{en}\n\n{es}'), 'vuelve al castellano: es del texto')
        self.assertIsNone(idioma.cola_traducida(f'{es}\n\n{es}'))
        self.assertIsNone(idioma.cola_traducida(f'{en}\n\n{en2}'), 'sin castellano delante no hay nada que salvar')
        from sinopsis_google_books import sinopsis_de
        self.assertEqual(sinopsis_de(texto)[1], es)
        self.assertEqual(sinopsis_de(f'{es[:-1]}\n\n{en}')[1], es, 'sin punto final, pero con otro párrafo detrás: entera')

    def test_la_traduccion_delante_deja_solo_el_castellano(self):
        """26/12: «Artefactos mágicos» enseñaba la sinopsis inglesa delante de la española."""
        en = ('The book opens the doors to a universe of enchanted objects drawn from the cultures and the traditions of the '
              'world, with their origins, their powers and the legends that surround them in this visual inventory.')
        es = ('Este libro te invita a recorrer las espadas indestructibles y los amuletos protectores que han alimentado la '
              'imaginación de las culturas de todo el mundo, con el origen de cada objeto y los poderes que se le atribuyen.')
        libro = {'titulo': 'Artefactos mágicos', 'idioma': 'es', 'sinopsis_completa': f'{en} ___ {es}'}
        self.assertIsNotNone(idioma.detecta_sinopsis_idioma(libro))
        idioma.repara_sinopsis_idioma(libro)
        self.assertEqual(libro['sinopsis_completa'], es)
        self.assertIsNone(idioma.detecta_sinopsis_idioma(libro))
        self.assertIsNone(idioma.cabeza_traducida(f'{es} ___ {en}'))

    def test_la_ficha_desmiente_la_lengua_de_amazon(self):
        """26/12: con la lengua de Amazon a secas la carga retiró «Steve McQueen. 66-76-26», en castellano."""
        castellana = ('La obra de este pintor no puede adscribirse claramente a un movimiento, porque en ella se unen las '
                      'influencias de los maestros holandeses y la luz de los impresionistas que conoció en París.')

        def desmiente(titulo, lengua, editorial='X', sinopsis=None):
            return idioma.contradice_castellano({'titulo': titulo, 'editorial': editorial, 'sinopsis_completa': sinopsis}, lengua)
        self.assertTrue(desmiente('Max Liebermann (LOS GRANDES MAESTROS DEL ARTE)', 'de', 'Otra', castellana))
        self.assertTrue(desmiente("La legislació d'urgència i el seu control - La legislación de urgencia y su control", 'ca'))
        self.assertTrue(desmiente('Montserrat, Mare I Terra: madre y tierra / mother & land', 'ca'))
        self.assertFalse(desmiente('A Study in Scarlet: 1 (Universales)', 'en'))
        self.assertFalse(desmiente('The Transformative Power of EU Law', 'en', sinopsis=castellana), 'el título está en inglés')
        self.assertFalse(desmiente('Elles juguen fort', 'ca', sinopsis=castellana), 'un libro catalán con sinopsis castellana')

    def test_titulo_que_confirma_la_lengua_de_la_sinopsis(self):
        self.assertEqual(idioma.lengua_del_titulo("Diari d'una apàtrida", 'ca'), 'ca')
        self.assertEqual(idioma.lengua_del_titulo('Panerai - Leggende del tempo collection - Orologi di lusso', 'it'), 'it')
        self.assertEqual(idioma.lengua_del_titulo('Elements of corporate finance. Investment and financing', 'en'), 'en')

    def test_titulo_castellano_con_sinopsis_ajena_sigue_en_castellano(self):
        for titulo in ('El amor de una madre', 'Art for All: Surrealistas', 'En Construcción. Una Historia Real: Work in Progress'):
            self.assertIsNone(idioma.lengua_del_titulo(titulo, 'en'), titulo)
        self.assertIsNone(idioma.lengua_de_la_edicion(self.libro('El amor de una madre', 'en')))

    def test_marca_la_lengua_y_corrige_la_descripcion(self):
        libro = self.libro("Diari d'una apàtrida", 'ca')
        self.assertTrue(idioma.marca_lengua(libro))
        self.assertEqual(libro['idioma'], 'ca')
        self.assertIn(' en catalán,', libro['descripcion_breve'])
        self.assertFalse(idioma.marca_lengua(libro))

    def test_la_cuarentena_la_retira_a_borrador(self):
        import reading_quarantine
        libros = [self.libro("Diari d'una apàtrida", 'ca'), self.libro('El amor de una madre', 'en')]
        self.assertEqual(reading_quarantine.repair_retire_otra_lengua(libros, ROOT, '2026-12-18'), 1)
        self.assertEqual([b['estado'] for b in libros], ['borrador', 'publicado'])
        self.assertEqual(libros[0]['fecha_actualizacion'], '2026-12-18')


class ContratoDelCatalogo(unittest.TestCase):
    def test_ninguna_sinopsis_publicada_esta_en_otro_idioma(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        incumplen('sinopsis en otro idioma',
                  {b['id']: idioma.detecta_sinopsis_idioma(b) for b in data['libros']
                   if b.get('estado') == 'publicado' and idioma.detecta_sinopsis_idioma(b)})


if __name__ == '__main__':
    unittest.main()
