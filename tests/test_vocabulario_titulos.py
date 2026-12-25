"""Títulos sin tildes o con nombres propios en minúscula, corregidos con el vocabulario de las sinopsis (25/12/2026)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from vocabulario_titulos import AMBIGUAS, generar, titulo_con_vocabulario, vocabulario  # noqa: E402


class VocabularioTitulos(unittest.TestCase):
    def test_corrige_tildes_y_nombres_propios(self):
        for sucio, limpio in {
            'Terapias grupales (Psicologia)': 'Terapias grupales (Psicología)',
            'Pack historia de españa en africa': 'Pack historia de España en África',
            'BIOGRAFIAS (COLECCION)': 'BIOGRAFÍAS (COLECCIÓN)',
            'La fabula del alienigena curioso': 'La fábula del alienígena curioso',
        }.items():
            with self.subTest(sucio=sucio):
                self.assertEqual(titulo_con_vocabulario(sucio), limpio)
                self.assertEqual(titulo_con_vocabulario(limpio), limpio, 'idempotente')

    def test_no_toca_lo_ambiguo_ni_lo_ingles(self):
        for bien in ('Lo que me llevo de aquí', 'Practica yoga cada día', 'El arco iris', 'Ya veras lo que quedara',
                     'La guerra del tequila / Tequila Wars: The Spirit of Mexico', 'The Art of Vision',
                     'Una historia de mujeres', 'Los libros de la señora Enigma'):
            with self.subTest(bien=bien):
                self.assertEqual(titulo_con_vocabulario(bien), bien)

    def test_generar_exige_muchos_libros_y_casi_unanimidad(self):
        def libros(n, texto):
            return [{'idioma': 'es', 'sinopsis_completa': texto}] * n
        datos = generar(libros(8, 'Viaja a la psicología de Okinawa con calma.') + libros(7, 'Un texto con la semántica.'))
        self.assertEqual(datos, {'tildes': {'psicologia': 'psicología'}, 'propios': {'okinawa': 'Okinawa'}})
        self.assertEqual(generar(libros(8, 'La reina manda') + libros(8, 'Dijo que la Reina manda')), {'tildes': {}, 'propios': {}})

    def test_el_fichero_no_lleva_palabras_ambiguas(self):
        self.assertFalse(AMBIGUAS & set(vocabulario()['tildes']))


if __name__ == '__main__':
    unittest.main()
