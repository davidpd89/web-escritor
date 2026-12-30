"""Un título no se publica sin las tildes que su propia sinopsis sí escribe (28/12/2026).

Causa: la tienda guarda muchos títulos sin acentos («Pension de jubilacion en el regimen general», «Guia…»). La regla
no lleva diccionario: usa la sinopsis de la ficha y lo que escribe el resto del catálogo (reading_titulos_tildes).
"""
import copy
import sys
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_titulos_tildes as tildes  # noqa: E402
import reparar_en_origen as origen  # noqa: E402

FONDO = ('La guía, la jubilación y el régimen en México; edición, crítica, visión y astérix. El dragón voló. ¿Cómo está? '
         'Aquí, París y una mansión')


def _corrige(titulo, sinopsis, fondo=FONDO, veces=30, extra=()):
    libros = [{'titulo': f'Libro {i}', 'sinopsis_completa': fondo} for i in range(veces)]
    libros += [{'titulo': 'Otro', 'sinopsis_completa': t} for t in extra]
    libros.append({'titulo': titulo, 'sinopsis_completa': sinopsis})
    tildes.repara_titulos_sin_tilde(libros)
    return libros[-1]['titulo']


class TituloSinTilde(unittest.TestCase):
    def test_pone_las_tildes_que_confirma_su_sinopsis(self):
        self.assertEqual(_corrige('Pension de jubilacion en el regimen general', 'La jubilación en el régimen general.'),
                         'Pension de jubilación en el régimen general')

    def test_conserva_mayusculas_y_signos(self):
        self.assertEqual(_corrige('GUIA (Edicion 2026): Mexico', 'Una guía de México, edición nueva.'),
                         'GUÍA (Edición 2026): México')

    def test_sin_confirmacion_de_su_sinopsis_no_toca(self):
        for sinopsis in ('Un libro.', '', None, 'La guia y la guía.'):
            self.assertEqual(_corrige('Guia de campo', sinopsis), 'Guia de campo')

    def test_el_nombre_de_la_coleccion_tambien(self):
        def saga(nombre):
            libros = [{'titulo': f'Libro {i}', 'sinopsis_completa': 'La edición clásica y la visión de los héroes.'}
                      for i in range(60)] + [{'titulo': 'X', 'saga_amazon': {'nombre': nombre, 'numero': 1}}]
            primera, segunda = tildes.repara_sagas_sin_tilde(libros), tildes.repara_sagas_sin_tilde(libros)
            self.assertEqual(segunda, 0)
            self.assertEqual(libros[-1]['saga_amazon']['numero'], 1)
            return primera, libros[-1]['saga_amazon']['nombre']
        self.assertEqual(saga('BIBLIOTECA CLASICA DE SIGLO VEINTIUNO'), (1, 'BIBLIOTECA CLÁSICA DE SIGLO VEINTIUNO'))
        self.assertEqual(saga('La edicion clasica'), (1, 'La edición clásica'))
        for ajena in ('Dragon Ball Heroes', 'Uranian Vision Collection', 'THE VISION'):
            self.assertEqual(saga(ajena), (0, ajena))

    def test_dos_palabras_validas_no_se_confunden(self):
        extra = ['Haz como quieras, esta vez con Dragon Ball'] * 20
        self.assertEqual(_corrige('Como esta el Dragon', '¿Cómo está el dragón?', extra=extra), 'Como esta el Dragon')

    def test_palabra_rara_en_el_catalogo_no_basta(self):
        self.assertEqual(_corrige('Guia', 'La guía', veces=3), 'Guia')

    def test_otro_idioma_y_bilingues_no_se_tocan(self):
        self.assertEqual(_corrige('Parenting with a Global Vision (Edicion)', 'Una visión global. Edición nueva'),
                         'Parenting with a Global Vision (Edición)')
        self.assertEqual(_corrige('A Força em Mexico', 'En México.'), 'A Força em Mexico')
        self.assertEqual(_corrige('Asterix in Britain. Astérix en Bretaña', 'Con Astérix.'),
                         'Asterix in Britain. Astérix en Bretaña')

    def test_titulo_confirmado_completa_las_palabras_inequivocas(self):
        self.assertEqual(_corrige('Guia de jubilacion', 'Una guía.', veces=60), 'Guía de jubilación')
        self.assertEqual(_corrige('Guia de jubilacion', 'Una guía.', veces=30), 'Guía de jubilacion')

    def test_el_titulo_que_demuestra_ser_espanol_no_necesita_su_sinopsis(self):
        fondo = 'La educación, la filosofía, la teoría y el paraíso de los héroes'
        for titulo, bien in (('Educacion en el paraiso', 'Educación en el paraíso'),
                             ('Los heroes (SIN EDUCACION)', 'Los héroes (SIN EDUCACIÓN)'),
                             ('Filosofia y teoria', 'Filosofía y teoría')):
            self.assertEqual(_corrige(titulo, 'Un libro.', fondo=fondo, veces=60), bien)
        # Catalán, italiano o un nombre inglés: sin prueba de que sea español, no se toca.
        for titulo in ('La filosofia', 'Teoria del paradiso', 'Dragon Ball Heroes', 'Heroes of the Educacion'):
            self.assertEqual(_corrige(titulo, 'Un libro.', fondo=fondo, veces=60), titulo)
        self.assertEqual(_corrige('Los heroes', 'Dragon Ball Heroes.', fondo=fondo, veces=200), 'Los heroes')

    def test_completar_no_toca_el_nombre_extranjero_de_una_bilingue(self):
        self.assertEqual(_corrige('Asterix gladiator. Astérix gladiador (Edicion)', 'Una edición de Astérix.', veces=60),
                         'Asterix gladiator. Astérix gladiador (Edición)')

    def test_les_y_os_son_pronombres_espanoles(self):
        self.assertEqual(_corrige('Guia de lo que les pasa', 'Una guía.'), 'Guía de lo que les pasa')
        self.assertEqual(_corrige('Guia que os ayuda', 'Una guía.'), 'Guía que os ayuda')

    def test_enlaces_que_tambien_son_espanoles_no_marcan_otro_idioma(self):
        self.assertEqual(_corrige('Guia de armonia en do mayor', 'Una guía.'), 'Guía de armonia en do mayor')
        self.assertEqual(_corrige('La guia que nos une', 'Una guía.'), 'La guía que nos une')

    def test_lo_que_su_sinopsis_escribe_sin_tilde_no_se_completa(self):
        self.assertEqual(_corrige('Guia: lo que publico', 'Esta guía recoge lo que publico.',
                                  fondo='La guía del público', veces=60), 'Guía: lo que publico')

    def test_la_e_espanola_no_es_otro_idioma(self):
        self.assertEqual(_corrige('Vision e historia', 'Una visión.'), 'Visión e historia')

    def test_los_acentos_sueltos_del_titulo_no_confirman_una_tilde(self):
        titulo = unicodedata.normalize('NFD', 'The Vision Guidé: psicologia')
        self.assertEqual(_corrige(titulo, 'Una visión.', fondo='La psicología y una visión.', veces=60), titulo)

    def test_la_descripcion_que_abre_con_el_titulo_cambia_con_el(self):
        libros = [{'id': f'x{i}', 'titulo': f'Libro {i}', 'sinopsis_completa': f'{FONDO} {i}'} for i in range(9)]
        libros.append({'id': 'x', 'titulo': 'Guia de campo', 'sinopsis_completa': 'Una guía de campo',
                       'descripcion_breve': 'Guia de campo, de Ana. Edición en castellano.'})
        origen.reparar_de_lote(libros)
        self.assertEqual(libros[-1]['descripcion_breve'], 'Guía de campo, de Ana. Edición en castellano.')

    def test_la_ene_no_es_una_tilde(self):
        self.assertEqual(_corrige('Mana', 'La maña.', fondo='La maña'), 'Mana')

    def test_entra_en_las_reglas_de_lote_de_la_carga(self):
        libros = [{'id': f'x{i}', 'titulo': f'Libro {i}', 'sinopsis_completa': f'{FONDO} {i}'} for i in range(9)]
        libros.append({'id': 'x', 'titulo': 'Guia de campo', 'sinopsis_completa': 'Una guía de campo'})
        self.assertEqual(origen.reparar_de_lote(libros).get('titulo_sin_tilde'), 1)
        antes = copy.deepcopy(libros)
        self.assertIsNone(origen.reparar_de_lote(libros).get('titulo_sin_tilde'))
        self.assertEqual(libros, antes)


if __name__ == '__main__':
    unittest.main()
