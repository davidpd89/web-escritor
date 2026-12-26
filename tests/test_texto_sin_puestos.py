"""El puesto de ventas y el peso no se publican en los textos propios ni se mandan a las IA (27/12/2026). Textos sintéticos."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from texto_sin_puestos import sin_puestos  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_texts_puestos', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)

DICE = 'Una saga familiar en el puerto de Gijón durante la posguerra.'


class SinPuestosTest(unittest.TestCase):
    def test_se_va_la_frase_del_puesto_y_queda_lo_demas(self):
        for frase in ('Alcanzó el nº 149 en Metafísica el 26 de diciembre de 2026.',
                      'En Amazon registró el puesto nº 1818 en Cómics, manga y novelas gráficas.',
                      'El 26 de diciembre de 2026 figura como nº 85613 en Religión.',
                      'Pesa 195 g.', 'Pesa 513 g y mide 15.6 × 1.93 × 23.39 cm.'):
            self.assertEqual(sin_puestos(f'{DICE} {frase}'), DICE, frase)

    def test_la_coletilla_se_corta_sin_perder_la_frase(self):
        for cola in (', con el puesto 564 en Hechos reales el 26 de diciembre de 2026.',
                     ', alcanzando el nº 742 en Cómics, manga y novelas gráficas el 26 de diciembre de 2026.'):
            self.assertEqual(sin_puestos(DICE[:-1] + cola), DICE)

    def test_no_toca_numeros_que_no_son_ventas(self):
        for texto in ('Es el nº 2 en la serie y sigue a una inspectora.', 'Vivió en el número 10 de Downing Street hasta 1945.',
                      'Pesa 90 kilos y nadie le cree: así empieza la denuncia de Marta.', DICE):
            self.assertEqual(sin_puestos(texto), texto)

    def test_un_bloque_que_solo_decia_eso_queda_vacio(self):
        self.assertEqual(sin_puestos('Alcanza el puesto nº 183 en Lectura el 26 de diciembre de 2026.'), '')

    def test_las_ia_no_reciben_ni_el_puesto_ni_el_peso(self):
        p = {'id': 'a', 'modulos_permitidos': [], 'evidencias': {
            'titulo': 'Uno', 'traduccion': 'Traducción de L', 'medidas_y_peso': '320 g', 'mas_vendidos_amazon': ['nº 3 en X (2026-12-20)']}}
        self.assertEqual(set(texts.fila_para_ia(p)['evidencias']), {'titulo', 'traduccion'})


if __name__ == '__main__':
    unittest.main()
