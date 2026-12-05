"""Atajos de rendimiento del render del catálogo: misma salida que el camino largo."""
import importlib.util
import sys
import unittest
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_intake_core as core  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_render_atajos', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def strip_sin_atajo(text):
    """El recorrido completo, con el atajo desactivado."""
    original = core._sin_gritos
    core._sin_gritos = lambda _text: False
    try:
        return core.strip_shouting(text)
    finally:
        core._sin_gritos = original


class StripShoutingAtajo(unittest.TestCase):
    CASOS = [
        'Una novela sobre el mar y la memoria de una familia gallega durante tres generaciones distintas.',
        'EL GRAN libro de la cocina de siempre, con recetas de la abuela y trucos de toda la vida en casa.',
        'Ganador del premio NACIONAL de la crítica: una historia de AC/DC y L\'ESPRIT en el siglo XX contada.',
        'Tres palabras SON MUY RARAS aquí dentro, pero no al principio del texto de esta sinopsis larga.',
        'UNA NOVELA INOLVIDABLE Cuenta la historia de una mujer que vuelve a su pueblo después de muchos años.',
        '«Imprescindible» El País Una mirada nueva sobre la ciudad y sus gentes a lo largo del último siglo.',
        'Corto.',
        '',
    ]

    def test_misma_salida_con_y_sin_atajo(self):
        for texto in self.CASOS:
            with self.subTest(texto=texto[:30]):
                self.assertEqual(core.strip_shouting(texto), strip_sin_atajo(texto))

    def test_el_atajo_aplica_sin_mayusculas_ni_cita(self):
        texto = self.CASOS[0]
        self.assertTrue(core._sin_gritos(core.clean_title(texto)))
        self.assertEqual(core.strip_shouting(texto), core.clean_title(texto))


class BusquedaPorFormato(unittest.TestCase):
    def test_url_igual_que_urlencode(self):
        libro = {'titulo': 'Café & té: 100% ñandú/«río»', 'autores': ['José Ñúñez+Pérez', 'Otro'],
                 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=978&tag=mi-tag-21'}
        palabras = 'Café & té: 100% ñandú/«río» José Ñúñez+Pérez'
        for formato, indice in builder.SEARCH_INDEX.items():
            esperado = 'https://www.amazon.es/s?' + urlencode({'k': palabras, 'i': indice, 'tag': 'mi-tag-21'})
            self.assertEqual(builder.amazon_format_search(libro, formato), esperado)

    def test_sin_etiqueta_no_hay_busqueda(self):
        self.assertIsNone(builder.amazon_format_search({'titulo': 'X', 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=1'}, 'ebook'))
        self.assertIsNone(builder.amazon_format_search({'titulo': 'X'}, 'ebook'))


class IndiceDeAutores(unittest.TestCase):
    def test_primera_ficha_y_lista_modificada(self):
        autores = [{'nombre': 'Ana', 'slug': 'ana'}, {'nombre': 'Ana', 'slug': 'ana-2'}]
        self.assertEqual(builder.author_index(autores)['Ana']['slug'], 'ana')
        autores.append({'nombre': 'Luis', 'slug': 'luis'})
        self.assertIn('Luis', builder.author_index(autores))
        html = builder.author_links({'autores': ['Luis', 'Nadie']}, autores)
        self.assertIn('/recomendaciones/autores/luis/', html)
        self.assertIn('Nadie', html)


if __name__ == '__main__':
    unittest.main()
