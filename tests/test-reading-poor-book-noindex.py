"""Las fichas sin nada que indexar salen noindex; una con enlace de producto, precio, sinopsis o autor con ficha, no."""
import importlib.util, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('brc', ROOT / 'scripts/build-reading-catalogue.py')
brc = importlib.util.module_from_spec(spec); spec.loader.exec_module(brc)

POBRE = {'id': 'x', 'autores': ['Nadie Conocido'], 'portada_fuente_url': 'https://www.todostuslibros.com/img/x.jpg', 'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/s?k=1'}]}
AUTORES = [{'nombre': 'Con Foto', 'foto': {'url': '/a.webp'}}, {'nombre': 'Nadie Conocido'}]

class PoorBook(unittest.TestCase):
    def test_pobre(self):
        self.assertTrue(brc.ficha_pobre(POBRE, AUTORES))
    def test_cada_dato_la_salva(self):
        cambios = [{'sinopsis_breve': 'Algo'}, {'autores': ['Con Foto']}, {'url_amazon_afiliada': 'https://www.amazon.es/dp/B000000000'},
                   {'formatos_compra': [{'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B000000000'}]},
                   {'formatos_compra': [{'formato': 'ebook', 'url': 'https://www.amazon.es/s?k=1', 'precio_centimos': 500}]},
                   {'portada_fuente_url': 'https://editorial.example/p.jpg', 'portada_sustituida': True}]
        for c in cambios:
            with self.subTest(c=c):
                self.assertFalse(brc.ficha_pobre({**POBRE, **c}, AUTORES))

if __name__ == '__main__':
    unittest.main()
