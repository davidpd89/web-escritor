"""Servicios de Amazon por libro (película, banda sonora, estudiantes, listas): solo donde los hay de verdad."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import extras_amazon as extras  # noqa: E402
import libros_en_pantalla as pantalla  # noqa: E402

HOY = '2026-12-27'
VIDEO = {'asin': 'B0CBLFGBBW', 'titulo': 'Mujercitas', 'anio': 2019, 'prime': True, 'serie': False, 'visto': HOY}
DATOS = {'obras': {'Q1': {'video': [VIDEO], 'musica': [{'asin': 'B0092LKAYO', 'titulo': 'Little Women (Soundtrack)', 'visto': HOY}]}},
         'libros': {'isbn-1': ['Q1']}}


def libro(titulo='Mujercitas', rutas=(), clave='isbn-1'):
    return {'id': clave, 'titulo': titulo, 'categorias_amazon': list(rutas)}


def pieza(titulos, anios, serie=False):
    return {'titulos': dict(zip(('es', 'en'), titulos)), 'anios': set(anios), 'serie': serie}


class Extras(unittest.TestCase):
    def setUp(self):
        parche = mock.patch.object(extras, '_datos', lambda raiz: DATOS)
        parche.start()
        self.addCleanup(parche.stop)

    def test_pelicula_con_su_enlace_y_la_prueba_de_prime(self):
        html = extras.bloque(libro(), 'davidporto-21', HOY)
        self.assertIn('https://www.amazon.es/dp/B0CBLFGBBW?tag=davidporto-21', html)
        self.assertIn('Película incluida con Prime', html)
        self.assertIn('/pruebaprime?tag=davidporto-21', html)
        self.assertEqual(html.count('rel="sponsored nofollow noopener noreferrer"'), html.count('<a '))

    def test_incluida_con_prime_caduca(self):
        html = extras.bloque(libro(), 'davidporto-21', '2027-04-01')
        self.assertIn('Película en Prime Video', html)
        self.assertNotIn('incluida', html)
        self.assertNotIn('pruebaprime', html)

    def test_sin_etiqueta_o_sin_nada_propio_no_hay_bloque(self):
        self.assertEqual(extras.bloque(libro(), '', HOY), '')
        self.assertEqual(extras.bloque(libro(clave='isbn-2'), 'davidporto-21', HOY), '')

    def test_pregunta_solo_si_hay_pelicula(self):
        self.assertIn('¿Hay película de Mujercitas?', extras.pregunta(libro(), 'Mujercitas', HOY))
        self.assertIsNone(extras.pregunta(libro(clave='isbn-2'), 'Otro', HOY))

    def test_filtro(self):
        self.assertEqual(extras.tokens(libro()), [('pantalla', extras.EN_PANTALLA), ('pantalla', extras.CON_MUSICA)])

    def test_nacimiento_en_guias_y_nunca_en_duelo_ni_en_cuentos_con_bebes(self):
        familia = ['Salud, familia y desarrollo personal > Familia y relaciones']
        self.assertTrue(extras.lista_nacimiento(libro('Mi agenda de embarazo', familia)))
        self.assertTrue(extras.lista_nacimiento(libro('MI MANZANITA. Libro de tela. (LIBROS PARA BEBÉS)', ['Infantil'])))
        for titulo in ('Maternidad, Duelo Perinatal y Protección Laboral', 'Bebés que no llegan: la pérdida gestacional',
                       'Cómo quedarse embarazada de forma natural', 'El negocio de los bebés: La gestación subrogada'):
            self.assertFalse(extras.lista_nacimiento(libro(titulo, familia)), titulo)
        self.assertFalse(extras.lista_nacimiento(libro('Erizos Bebés (El Principio de los)', ['Infantil > Animales y mascotas > Mamíferos'])))
        self.assertFalse(extras.lista_nacimiento(libro('El pájaro que bebe lágrimas', familia)))

    def test_boda_no_sale_en_novelas(self):
        self.assertTrue(extras.lista_boda(libro('Guía de supervivencia nupcial: Organiza tu boda paso a paso')))
        for titulo in ('La novia gitana', 'Bodas de sangre: Edición para ESO', 'Tu boda, mi secreto: 3260 (Bianca)'):
            self.assertFalse(extras.lista_boda(libro(titulo)), titulo)


class Pantalla(unittest.TestCase):
    def test_solo_vale_el_mismo_titulo_y_anio(self):
        p = pieza(('Mujercitas', 'Little Women'), [2019])
        self.assertTrue(pantalla.casa_video(VIDEO, p))
        for titulo, anio in (('Mujercitas', 1994), ('La Navidad de una mujercita', 2019), ('Mujercitas', None)):
            self.assertFalse(pantalla.casa_video({'titulo': titulo, 'anio': anio}, p), titulo)

    def test_la_pelicula_que_se_llama_como_el_libro(self):
        p = pieza(('Canción de Navidad', 'A Christmas Carol'), [1984])
        hallado = {'asin': 'B0', 'titulo': 'Un cuento de Navidad', 'anio': 1984, 'prime': True}
        self.assertTrue(pantalla.casa_video(hallado, p, {'cuento de navidad'}))
        self.assertFalse(pantalla.casa_video({**hallado, 'anio': 2009}, p, {'cuento de navidad'}))

    def test_primero_la_que_se_llama_como_el_libro(self):
        burro = {'asin': 'B1', 'titulo': 'Donkey Xote', 'anio': 2007, 'prime': True}
        hidalgo = {'asin': 'B2', 'titulo': 'El caballero Don Quijote', 'anio': 2002, 'prime': True}
        obra = {'titulos': {'don quijote de la mancha'}, 'piezas': {'A': pieza(('Donkey Xote', 'Donkey Xote'), [2007]),
                                                                  'B': pieza(('El caballero Don Quijote', ''), [2002])}}
        cache = {'v:donkey xote': {'fecha': HOY, 'r': [burro, hidalgo]}}
        self.assertEqual([v['asin'] for v in pantalla.por_obra(obra, cache)['video']], ['B2', 'B1'])

    def test_temporada_de_una_serie(self):
        p = pieza(('Los Buddenbrook', 'Buddenbrooks'), [2008], serie=True)
        self.assertTrue(pantalla.casa_video({'titulo': 'Los Buddenbrook - Temporada 1', 'anio': 2008}, p))
        self.assertFalse(pantalla.casa_video({'titulo': 'Los Buddenbrook', 'anio': 1979}, p))

    def test_banda_sonora(self):
        p = pieza(('Drácula, de Bram Stoker', "Bram Stoker's Dracula"), [1992])
        self.assertTrue(pantalla.casa_musica({'titulo': "Bram Stoker's Dracula: Original Motion Picture Soundtrack"}, p))
        self.assertFalse(pantalla.casa_musica({'titulo': 'Dracula Untold (Original Motion Picture Soundtrack)'}, p))

    def test_mismo_autor(self):
        self.assertTrue(pantalla.mismo_autor('Louisa May Alcott', 'Louisa Alcott'))
        self.assertFalse(pantalla.mismo_autor('Alcott', 'Louisa May Alcott'))
        self.assertFalse(pantalla.mismo_autor('Charlotte Brontë', 'Emily Brontë'))

    def test_un_corte_de_amazon_conserva_lo_buscado(self):
        obra = {'titulos': {'mujercitas'}, 'autores': {'x y'}, 'piezas': {'F1': pieza(('Mujercitas', 'Little Women'), [2019])}}
        respuestas = [pantalla.Frenado('captcha'), [VIDEO], *[pantalla.Frenado('captcha')] * 3]

        def pagina(_texto, _indice):
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        with tempfile.TemporaryDirectory() as d, mock.patch.object(pantalla, 'CACHE', Path(d) / 'c.json'), \
                mock.patch.object(pantalla, 'pagina', pagina), mock.patch.object(pantalla, 'leer_video', lambda c: c), \
                mock.patch.object(pantalla, 'PAUSA', 0), mock.patch.object(pantalla, 'ESPERAS', (0, 0)):
            cache = pantalla.buscar({'Q1': obra}, ['Q1'], 10, 30)
            self.assertEqual(list(cache), ['v:mujercitas'])
            self.assertEqual(respuestas, [])
            self.assertEqual(json.loads((Path(d) / 'c.json').read_text(encoding='utf-8')), cache)
        self.assertEqual(pantalla.por_obra(obra, cache)['video'][0]['asin'], 'B0CBLFGBBW')


if __name__ == '__main__':
    unittest.main()
