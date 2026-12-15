"""Los títulos no llevan espacio antes de «:» («A bordo de sí misma :los relatos…»), venga de la fuente que venga.

Causa: las fuentes (Amazon, editoriales) traen el título tal cual y clean_title solo colapsaba espacios. La clase de
fallo es «puntuación pegada mal»: el control mira todo el catálogo publicado, no un caso.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
from reading_intake_core import clean_title  # noqa: E402
from reading_titles import ANTES_DE_DOS_PUNTOS  # noqa: E402 — el mismo detector que usa reparar_en_origen



class DosPuntos(unittest.TestCase):
    def test_pega_los_dos_puntos_a_la_palabra(self):
        self.assertEqual(clean_title('A bordo de sí misma :los relatos'), 'A bordo de sí misma: los relatos')
        self.assertEqual(clean_title('The Hidden Society : Sueños y destellos: 3'), 'The Hidden Society: Sueños y destellos: 3')

    def test_no_toca_lo_que_no_es_un_subtitulo(self):
        for t in ('Re:Zero Chapter 3', 'Proporción 1 : 2', 'Hora 10 : 30', 'Tu cita :)'):
            self.assertEqual(clean_title(t), t)

    def test_es_idempotente(self):
        t = clean_title('Fracturas abiertas :violencia y colonialidad')
        self.assertEqual(clean_title(t), t)

    def test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos(self):
        # Mismo detector que el reparador de la entrada (reparar_en_origen.detecta_dos_puntos).
        from reparar_en_origen import detecta_dos_puntos
        malos = [b['id'] + ': ' + b['titulo'] for b in store.load(ROOT / 'data/reading-catalogue.json')['libros']
                 if detecta_dos_puntos(b) or ANTES_DE_DOS_PUNTOS.search(b['titulo'])]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos con espacio antes de «:»')

    def test_el_reparador_de_la_entrada_lo_corrige(self):
        from reparar_en_origen import reparar, sin_reparar
        libro = {'id': 'isbn-x', 'titulo': 'A bordo de sí misma :los relatos',
                 'descripcion_breve': 'A bordo de sí misma :los relatos, de Ana. Edición de X.'}
        reparar([libro])  # lo arregla normalizar() o, si no, la regla dos_puntos
        self.assertEqual(libro['titulo'], 'A bordo de sí misma: los relatos')
        self.assertTrue(libro['descripcion_breve'].startswith('A bordo de sí misma: los relatos, de Ana'))
        self.assertEqual(sin_reparar(libro), [])


if __name__ == '__main__':
    unittest.main()
