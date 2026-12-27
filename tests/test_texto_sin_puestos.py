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

    def test_las_fechas_del_catalogo_se_leen_en_espanol(self):
        for crudo, legible in (
                ('Sale en tapa blanda el 2026-10-15.', 'Sale en tapa blanda el 15 de octubre de 2026.'),
                ('La edición de Desclée de 2008-04-02 tiene notas.', 'La edición de Desclée del 2 de abril de 2008 tiene notas.'),
                ('En castellano, con fecha 2026-10-28.', 'En castellano, con fecha del 28 de octubre de 2026.'),
                ('La edición tiene fecha editorial 2026-11-03.', 'La edición tiene fecha editorial del 3 de noviembre de 2026.'),
                ('Está en castellano, fechada 2026-11-23.', 'Está en castellano, fechada el 23 de noviembre de 2026.'),
                ('La fecha indicada es 2026-10-05.', 'La fecha indicada es el 5 de octubre de 2026.'),
                ('Tiene 89 páginas en idioma es.', 'Tiene 89 páginas en español.')):
            self.assertEqual(sin_puestos(crudo), legible)
        for igual in ('El certificado SSC-2026-10-15 lo pide.', 'Va del curso 2025-26 al 2027.'):
            self.assertEqual(sin_puestos(igual), igual)

    def test_el_control_devuelve_la_jerga_del_encargo(self):
        for malo in ('La edad indicada en evidencias es de 5 a 9 años.', 'Los datos disponibles no permiten precisar su premisa.'):
            self.assertTrue(texts.META.search(malo), malo)
        for bueno in ('Medicina basada en evidencias.', 'Inés es especialista en evidencias sonoras.'):
            self.assertIsNone(texts.META.search(bueno), bueno)

    def test_un_bloque_que_solo_decia_eso_queda_vacio(self):
        self.assertEqual(sin_puestos('Alcanza el puesto nº 183 en Lectura el 26 de diciembre de 2026.'), '')

    def test_las_ia_no_reciben_ni_el_puesto_ni_el_peso(self):
        p = {'id': 'a', 'modulos_permitidos': [], 'evidencias': {
            'titulo': 'Uno', 'traduccion': 'Traducción de L', 'medidas_y_peso': '320 g', 'mas_vendidos_amazon': ['nº 3 en X (2026-12-20)']}}
        self.assertEqual(set(texts.fila_para_ia(p)['evidencias']), {'titulo', 'traduccion'})


if __name__ == '__main__':
    unittest.main()
