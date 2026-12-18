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

    def test_idempotente_y_no_toca_lo_castellano(self):
        for texto in CASTELLANAS:
            libro = {'sinopsis_completa': texto}
            self.assertEqual(idioma.repara_sinopsis_idioma(libro), 0)
            self.assertEqual(libro, {'sinopsis_completa': texto})
        libro = {'sinopsis_completa': AJENAS['it']}
        idioma.repara_sinopsis_idioma(libro)
        self.assertEqual(idioma.repara_sinopsis_idioma(libro), 0)


class ContratoDelCatalogo(unittest.TestCase):
    def test_ninguna_sinopsis_publicada_esta_en_otro_idioma(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        incumplen('sinopsis en otro idioma',
                  {b['id']: idioma.detecta_sinopsis_idioma(b) for b in data['libros']
                   if b.get('estado') == 'publicado' and idioma.detecta_sinopsis_idioma(b)})


if __name__ == '__main__':
    unittest.main()
