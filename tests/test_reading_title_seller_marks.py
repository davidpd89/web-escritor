"""Títulos con marcas del vendedor: tidy_title las quita en la alta y repair_titles en lo ya guardado.

08/12: la página de fantasía mostraba «*** the legend OF zelda perfect edition Box (Sin derecho a devolu» en su
introducción y en sus preguntas frecuentes (revisión GPT de SEO y conversión, ronda 4).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_titles import tidy_title  # noqa: E402


class SellerMarks(unittest.TestCase):
    def test_marks_note_and_open_tail_are_removed(self):
        cases = {
            '*** the legend OF zelda perfect edition Box (Sin derecho a devolu': 'The legend OF zelda perfect edition Box',
            'Libro (Sin derecho a devolución)': 'Libro',
            'Otro libro [sin derecho a devolución]': 'Otro libro',
            '• Mi libro': 'Mi libro',
            'Algo (vol. 2': 'Algo',
        }
        for raw, want in cases.items():
            self.assertEqual(tidy_title(raw), want, raw)

    def test_lowercase_start_takes_capital_but_brands_stay(self):
        self.assertEqual(tidy_title('caos'), 'Caos')
        self.assertEqual(tidy_title('poemas de amor (Los Tres Mundos)'), 'Poemas de amor (Los Tres Mundos)')
        for keep in ('iPhone para torpes', 'eBook fácil', '#drcl midnight children, vol.7',
                     'Sin derecho a retorno', 'Historia (de España)'):
            self.assertEqual(tidy_title(keep), keep)

    def test_never_empties_a_title(self):
        for raw in ('***', '(', '(Sin derecho a devolución)'):
            self.assertTrue(tidy_title(raw).strip(), raw)

    def test_idempotent(self):
        for raw in ('*** the legend OF zelda perfect edition Box (Sin derecho a devolu', 'caos', 'MUNDO, EL'):
            once = tidy_title(raw)
            self.assertEqual(tidy_title(once), once)

    def test_seller_regexes_stay_linear_on_long_blank_runs(self):
        # Un \s* suelto delante de un texto anclado a $ retrocede en cuadrático (Sonar S8786): 20 000 espacios
        # tardaban 8 s solo en SELLER_NOTE.
        import time
        import reading_titles
        text = 'a' + ' ' * 20000 + 'x(' + ' ' * 20000
        for name in ('SELLER_MARKS', 'SELLER_NOTE', 'OPEN_TAIL'):
            start = time.perf_counter()
            getattr(reading_titles, name).sub('', text)
            self.assertLess(time.perf_counter() - start, 0.5, name)


if __name__ == '__main__':
    unittest.main()
