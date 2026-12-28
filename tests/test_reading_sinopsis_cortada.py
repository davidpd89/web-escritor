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


class PalabraCortadaSinPistas(unittest.TestCase):
    """Falsos negativos (15/12): última palabra que no existe y es el comienzo de una que sí (vocabulario del catálogo)."""
    CORTADAS = [  # (ficha, final real)
        ('isbn-9791399116830', 'Cuenta su vida. A través de numerosas entrev'),
        ('isbn-9791388366390', 'Casos Prácticos Auditoría. Un enfoque metodol'),
        ('isbn-9791370580780', 'Además, ¿cómo se relaciona el Rey de los Monst'),
        ('isbn-9788367600729', 'Las explicaciones sencillas presentan característi'),
        ('isbn-9798237729597', 'Estas páginas te recordarán la fidelidad de Aquel que prome'),
        ('isbn-9788409929764', 'Una aventura coral donde lo cotidiano se abre a lo impo'),
        ('isbn-9791370632496', 'Una vida auténtica con Dios, sin intermediarios y sin cadenas, porq'),
    ]
    NO_MARCAR = [
        'Una historia en la que ya nadie recuerda quién fue la autora del best seller Grit',   # título/nombre corto
        'Un ensayo con prólogos de varios autores contemporáneos –Francisco Ayala, Pedro Laín, José Luis Ara',  # lista
        'Una novela con frases largas que acaban bien.\n\nTEMA: SEINEN',                                       # rótulo
        'Una novela con frases largas que acaban bien.\n\nHEINRICH BÖLL, premio nobel de literatura',          # firma
        'Una novela con frases largas que acaban bien.\n\nOtros títulos: Memento, Prácticas, Resumen',        # índice
    ]

    def test_palabra_truncada_se_marca(self):
        for ficha, texto in self.CORTADAS:
            self.assertEqual(corte.sinopsis_cortada('Una historia larga y emocionante. ' + texto, TODOS),
                             'palabra cortada a mitad', ficha)

    def test_nombres_listas_y_firmas_no_se_marcan(self):
        for texto in self.NO_MARCAR:
            self.assertIsNone(corte.sinopsis_cortada(texto, TODOS), texto[-40:])

    def test_sin_vocabulario_no_se_marca_nada_nuevo(self):
        corte._vocabulario.cache_clear()
        anterior = corte.VOCABULARIO
        corte.VOCABULARIO = ROOT / 'no-existe.txt'
        try:
            self.assertIsNone(corte.sinopsis_cortada('Una aventura coral donde lo cotidiano se abre a lo impo', TODOS))
        finally:
            corte.VOCABULARIO = anterior
            corte._vocabulario.cache_clear()

    def test_reparacion_recorta_a_la_frase_y_es_estable(self):
        libro = {'sinopsis_completa': 'Una frase completa y bastante larga que cuenta el argumento del libro con detalle '
                                      'suficiente para publicarse. Un viaje a lo impo', 'sinopsis_fuente_url': TODOS}
        self.assertEqual(corte.repara_sinopsis_cortada(libro), 1)
        self.assertTrue(libro['sinopsis_completa'].endswith('para publicarse.'))
        self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)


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
                 'sinopsis_breve': 'Una breve que acaba bien.', 'titulo': 'T'}
        corte.repara_sinopsis_cortada(libro)
        self.assertNotIn('sinopsis_completa', libro)
        self.assertEqual((libro['sinopsis_breve'], libro['titulo']), ('Una breve que acaba bien.', 'T'))

    def test_descartada_la_completa_la_breve_en_puntos_suspensivos_no_se_publica_como_sinopsis(self):
        # 26/12: la ficha pintaba entera la breve «…» (24 fichas cortadas a la vista). Vuelve a la cola de lectura.
        libro = {'sinopsis_completa': 'Hola. ' + RENTARO[RENTARO.index('Mientras'):], 'sinopsis_fuente_url': TODOS,
                 'sinopsis_breve': 'Breve…', 'sinopsis_tipo': 'extracto_editorial', 'titulo': 'T', 'estado': 'publicado',
                 'isbn13': '9791388487880'}
        self.assertEqual(corte.repara_sinopsis_cortada(libro), 1)
        self.assertEqual(libro, {'titulo': 'T', 'estado': 'publicado', 'isbn13': '9791388487880'})
        self.assertIsNone(corte.detecta_sinopsis_cortada(libro))
        import sinopsis_google_books
        self.assertTrue(sinopsis_google_books.sin_sinopsis(libro), 'vuelve a la cola de sinopsis')


class SoloBreveCortada(unittest.TestCase):
    """Fichas reales del 25/12 (.ci/repaso-final-web-2026-12-25.md, clase 9): solo breve y acaba en «…»."""
    CASOS = [
        ('isbn-9791388484223', 'El ladrón más pícaro de todos, Lupin III, siempre encuentra el modo de meterse…'),
        ('isbn-9788448049188', 'Durante más de 60 años, los Rolling Stones han redefinido el rock and roll...'),
        ('isbn-9788410362697', 'Victor von Doom nunca fue de los que se limitan a aceptar su...'),
    ]

    def test_se_marcan_y_vuelven_a_la_cola(self):
        for ficha, breve in self.CASOS:
            libro = {'id': ficha, 'estado': 'publicado', 'sinopsis_breve': breve, 'sinopsis_tipo': 'extracto_editorial',
                     'sinopsis_fuente_url': TODOS}
            self.assertEqual(corte.detecta_sinopsis_cortada(libro), 'solo la sinopsis breve, cortada en «…»', ficha)
            self.assertEqual(corte.repara_sinopsis_cortada(libro), 1)
            self.assertEqual(libro, {'id': ficha, 'estado': 'publicado'})
            self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)

    def test_no_se_marcan_con_completa_resumen_propio_o_breve_acabada(self):
        for libro in ({'sinopsis_breve': 'Corta…', 'sinopsis_completa': 'Una sinopsis entera que acaba bien.'},
                      {'sinopsis_breve': 'Corta…', 'sinopsis_tipo': 'resumen_propio'},
                      {'sinopsis_breve': 'Una breve que acaba bien.'}, {'sinopsis_breve': None}, {}):
            antes = dict(libro)
            self.assertIsNone(corte.solo_breve_cortada(libro), libro)
            self.assertEqual(corte.repara_sinopsis_cortada(libro), 0)
            self.assertEqual(libro, antes)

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


class RenglonesDeImprenta(unittest.TestCase):
    """28/12: «La compañia blanca» (isbn-9788477020998) llegó con cada renglón convertido en párrafo y cortada."""

    PARTIDA = ('Ambientada en el siglo XIV, La Compañía Blanca narra las peripecias y aventuras que\n\n'
               'acontecen a tres amigos en su lucha contra las fuerzas del rey usurpador.\n\n'
               'Una novela llena de humor y de acción, en una época de caballeros andantes\n\n'
               'que Conan Doyle supo recrear con')

    def test_une_la_frase_partida_y_recorta_la_que_quedo_a_medias(self):
        self.assertEqual(corte.unir_renglones(self.PARTIDA).count('\n\n'), 1)
        libro = {'sinopsis_completa': self.PARTIDA}
        self.assertEqual(corte.repara_sinopsis_en_renglones(libro), 1)
        self.assertEqual(corte.repara_sinopsis_en_renglones(libro), 0)
        self.assertEqual(corte.repara_sinopsis_sin_final(libro), 1)
        self.assertEqual(corte.repara_sinopsis_sin_final(libro), 0)
        self.assertTrue(libro['sinopsis_completa'].endswith('del rey usurpador.'), libro['sinopsis_completa'])

    def test_lo_que_si_cierra_la_frase_no_es_un_corte(self):
        for texto in ('Lo que no ha cambiado es el espíritu del Torneo: sólo puede quedar uno',
                      'Han hecho este cómic con cariño: compra siete ejemplares para cada una',
                      'Edición ilustrada, tapa dura, papel de calidad y cinta marcapáginas', 'Autor de La', None):
            self.assertIsNone(corte.sinopsis_sin_final(texto), texto)

    def test_sin_frase_completa_tampoco_queda_la_breve_con_el_mismo_trozo(self):
        """isbn-9781105127274: quitar solo la completa dejaba la ficha con «…el enfoque de» en la breve."""
        trozo = 'Este libro de texto presenta la materia desde el enfoque de'
        base = {'sinopsis_completa': trozo, 'sinopsis_fuente_url': 'https://x.es/1'}
        libro = {**base, 'sinopsis_breve': trozo, 'sinopsis_tipo': 'editorial'}
        self.assertEqual(corte.repara_sinopsis_sin_final(libro), 1)
        self.assertEqual(libro, {})
        for breve, tipo in (('Un manual para empezar.', 'editorial'), (trozo, 'resumen_propio')):
            libro = {**base, 'sinopsis_breve': breve, 'sinopsis_tipo': tipo}
            corte.repara_sinopsis_sin_final(libro)
            self.assertNotIn('sinopsis_completa', libro)
            self.assertEqual(libro['sinopsis_breve'], breve)

    def test_versos_listas_y_parrafos_normales_quedan_igual(self):
        for texto in ('Verde que te quiero verde,\n\nverde viento, verdes ramas,\n\nel barco sobre la mar',
                      'Incluye:\n\nmapas a color\n\ntablas de conjugación\n\nsoluciones',
                      'Una historia de amor que cambió para siempre la vida de todos los vecinos del pueblo.\n\n'
                      'iPhone y otras palabras que empiezan en minúscula.',
                      'La novela que ha conquistado a millones de lectores en todo el mundo durante décadas\n\n'
                      'Hayden Houston pasó su infancia viajando.', '', None, 7):
            self.assertEqual(corte.unir_renglones(texto), texto)


class ContratoDelCatalogo(unittest.TestCase):
    def test_ninguna_sinopsis_publicada_esta_cortada_por_la_fuente(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        incumplen('sinopsis cortada por la fuente',
                  {b['id']: corte.detecta_sinopsis_cortada(b) for b in data['libros'] if corte.detecta_sinopsis_cortada(b)})


if __name__ == '__main__':
    unittest.main()
