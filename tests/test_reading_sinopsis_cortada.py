"""Sinopsis cortadas por la fuente (15/12/2026): casos reales, textos válidos que no se tocan y contrato del catálogo.

Detector y reparador: scripts/reading_sinopsis_corte.py (el mismo que usa reparar_en_origen).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reading_sinopsis_corte as corte  # noqa: E402
from contrato_libros import incumplen  # noqa: E402

PLANETA = 'https://www.planetadelibros.com/libro-ninos-ancestrales/458553'
TODOS = 'https://www.todostuslibros.com/libros/x_979-13-88381-57-7'

ANTEQUERA = ('Antequera es Patrimonio Mundial desde 2016. Con orígenes en el Neolítico y la Edad del Cobre, el sitio '
             'reúne dólmenes, una ciudad y un paisaje singular.\n\nSu autor ha dirigido cuatro proyectos consecutivos '
             'del Plan Nacional y 16 tesis doctorales. En los últimos 25 años ha realizado investigaciones sobre las '
             'sociedades ibér')                                   # isbn-9791388381577: la fuente corta «ibérica»
PLANETA_CORTADA = ('Descubre los pilares que construyen la salud infantil desde antes de nacer\n\nNiños ancestrales '
                   'nos enseña cómo las decisiones tempranas moldean de forma decisiva el desarrollo inmunitario, '
                   'digestivo, neurológico y emocional del niño.\n\nA lo largo de sus capítulos, entenderás cómo '
                   'funciona el aparato digestivo...')           # isbn-9788413445564
RENTARO = ('La historia se centra en el estudiante de bachillerato Rentaro Aijo, quien en su vida se enamoró y confesó '
           'a exactamente 100 chicas, solo para ser rechazado por todas ellas. Mientras oraba en un santuario, el '
           'Dios del Amor se acerca a Rentaro, quien')           # isbn-9791388487880
VIAJE = ('Una novela con la capacidad de inspirar, emocionar y despertar la imaginación de quien la lea, página tras '
         'página. Un viaje fas')                                # mitad de palabra, 1121 caracteres en el catálogo

VALIDOS = [  # terminan bien o sin punto pero no están cortados
    ('Una novela de mucha emoción y una trama que atrapa desde la primera línea de texto.', TODOS),
    ('Una historia de suspense. Nadie sabe quién soy en realidad. No saben de lo que soy capaz...', TODOS),  # suspense
    ('Una novela de mucha emoción y una trama que atrapa desde la primera línea de texto. Artemisia gentileschi', TODOS),
    ('Una novela con frases largas que acaban bien.\n\n«Una joya imprescindible» Manuel Rodríguez Rivero, El País', TODOS),
    ('Una novela con frases largas que acaban bien.\n\nElogios de la crítica:\n\nCorriere della Sera\n\nIl Sole 24 Ore', TODOS),
    ('Una novela con frases largas que acaban bien.\n\nDr. William W. Li, autor de Comer para sanar', TODOS),
    ('Temario completo de oposiciones con ejercicios resueltos. Resumen', TODOS),
    ('Memento Procesal Penal 2027 + Memento Procesal Contencioso Administrativo 2027', TODOS),
    ('Una novela que acaba con puntos suspensivos y mucha intriga en el aire…', PLANETA),
    ('Fin del extracto cuidadosamente escogido por la editorial para presentar el libro al lector...' * 6, PLANETA),
]


class Detector(unittest.TestCase):
    def test_casos_reales_cortados_por_la_fuente(self):
        self.assertEqual(corte.sinopsis_cortada(PLANETA_CORTADA, PLANETA), 'adelanto de Planeta cortado con «...»')
        self.assertTrue(corte.sinopsis_cortada(ANTEQUERA, TODOS))
        self.assertTrue(corte.sinopsis_cortada(RENTARO, TODOS))
        self.assertTrue(corte.sinopsis_cortada(VIAJE, TODOS))

    def test_textos_validos_no_se_marcan(self):
        for texto, fuente in VALIDOS:
            self.assertIsNone(corte.sinopsis_cortada(texto, fuente), texto[-50:])

    def test_puntos_suspensivos_de_otra_editorial_no_son_corte(self):
        self.assertIsNone(corte.sinopsis_cortada(PLANETA_CORTADA, TODOS))


class Reparador(unittest.TestCase):
    def test_antequera_se_recorta_a_la_ultima_frase_completa(self):
        libro = {'sinopsis_completa': ANTEQUERA, 'sinopsis_fuente_url': TODOS}
        self.assertEqual(corte.repara_sinopsis_cortada(libro), 1)
        self.assertTrue(libro['sinopsis_completa'].endswith('16 tesis doctorales.'))
        self.assertNotIn('ibér', libro['sinopsis_completa'])
        self.assertIsNone(corte.detecta_sinopsis_cortada(libro))

    def test_planeta_pierde_los_puntos_suspensivos_y_la_frase_a_medias(self):
        libro = {'sinopsis_completa': PLANETA_CORTADA, 'sinopsis_fuente_url': PLANETA}
        corte.repara_sinopsis_cortada(libro)
        self.assertTrue(libro['sinopsis_completa'].endswith('emocional del niño.'))
        self.assertIsNone(corte.detecta_sinopsis_cortada(libro))

    def test_si_queda_demasiado_corta_se_descarta_sin_tocar_el_resto_de_la_ficha(self):
        libro = {'sinopsis_completa': 'Hola. ' + RENTARO[RENTARO.index('Mientras'):], 'sinopsis_fuente_url': TODOS,
                 'sinopsis_breve': 'Breve…', 'titulo': 'T'}
        corte.repara_sinopsis_cortada(libro)
        self.assertNotIn('sinopsis_completa', libro)
        self.assertEqual((libro['sinopsis_breve'], libro['titulo']), ('Breve…', 'T'))

    def test_texto_valido_y_repeticion_no_cambian_nada(self):
        for texto, fuente in VALIDOS:
            libro = {'sinopsis_completa': texto, 'sinopsis_fuente_url': fuente}
            self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)
            self.assertEqual(libro['sinopsis_completa'], texto)
        libro = {'sinopsis_completa': ANTEQUERA, 'sinopsis_fuente_url': TODOS}
        corte.repara_sinopsis_cortada(libro)
        antes = libro['sinopsis_completa']
        self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)
        self.assertEqual(libro['sinopsis_completa'], antes)

    def test_libro_sin_sinopsis_o_mal_formado_no_tumba_nada(self):
        for libro in ({}, {'sinopsis_completa': None}, {'sinopsis_completa': 7}, {'sinopsis_completa': ''}):
            self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)


class ContratoDelCatalogo(unittest.TestCase):
    def test_ninguna_sinopsis_publicada_esta_cortada_por_la_fuente(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        incumplen('sinopsis cortada por la fuente',
                  {b['id']: corte.detecta_sinopsis_cortada(b) for b in data['libros'] if corte.detecta_sinopsis_cortada(b)})


if __name__ == '__main__':
    unittest.main()
