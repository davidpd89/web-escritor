"""Fotos de autores desde Wikipedia: solo retratos, nunca la firma o el logo que a veces encabeza el artículo."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('enrich_author_photos_test', ROOT / 'scripts/enrich-author-photos.py')
photos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(photos)


def page(image, description='escritora estadounidense', title='Ana Huang'):
    return {'query': {'pages': [{'title': title, 'pageimage': image, 'description': description}]}}


class AuthorPhotoCandidateTest(unittest.TestCase):
    def candidate(self, response):
        with mock.patch.object(photos.base, 'get_json', return_value=response), mock.patch.object(photos.time, 'sleep'):
            return photos.candidate('Ana Huang')

    def test_retrato_aceptado(self):
        self.assertEqual(self.candidate(page('Ana_Huang_2023.jpg')), 'Ana_Huang_2023.jpg')

    def test_firma_logo_o_portada_rechazados(self):
        for file in ('Signature_of_Ana_Huang.svg', 'Firma_de_Ana_Huang.png', 'Ana_Huang_logo.png', 'Twisted_Love_cover.jpg',
                     'Escudo_de_Madrid.jpg', 'Tumba_de_Ana.jpg'):
            self.assertIsNone(self.candidate(page(file)), file)

    def test_otro_articulo_o_no_escritor_rechazados(self):
        self.assertIsNone(self.candidate(page('Ana.jpg', title='Ana Huang (futbolista)')))
        self.assertIsNone(self.candidate(page('Ana.jpg', description='futbolista china')))


if __name__ == '__main__':
    unittest.main()
