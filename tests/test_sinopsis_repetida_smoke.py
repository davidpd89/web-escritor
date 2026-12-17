import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
from reparar_en_origen import sinopsis_repetida_entre_autores  # noqa: E402

# Casos reales de la fuente (16/12/2026): el texto de otra obra bajo su ISBN.
CASOS_REALES = ('isbn-9791388495380',  # «La nobleza de las flores 21» con la sinopsis de «Hirayasumi 10»
                'isbn-9791387593391')  # «Old knight, new post 1» con la de «Persona 5 vol. 2»


class SinSinopsisDeOtraObra(unittest.TestCase):
    def test_ninguna_sinopsis_larga_se_repite_en_libros_de_autores_distintos(self):
        # Mismo detector que el reparador de entrada (reparar_en_origen.repara_sinopsis_repetida): lo que se rechaza
        # aquí es exactamente lo que se repara al entrar el dato, retirando la sinopsis que no es del libro.
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        incumplen('sinopsis larga repetida en otra obra de otro autor', sinopsis_repetida_entre_autores(catalogue['libros']))

    def test_los_casos_reales_ya_no_llevan_la_sinopsis_ajena(self):
        libros = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
        ajenas = sinopsis_repetida_entre_autores(libros)
        incumplen('caso real de sinopsis ajena', {i: ajenas[i] for i in CASOS_REALES if i in ajenas})


if __name__ == '__main__':
    unittest.main()
