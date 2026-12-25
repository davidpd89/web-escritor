"""25/12, revisión como lector de las fichas de autor: 40 fotos mostraban «Unknown authorUnknown author» (o
«AnonymousUnknown author») como autoría. El campo `Artist` de Commons trae dos nodos con el mismo texto y la carga
quitaba las etiquetas sin separarlas. Clase: la autoría de una foto nunca sale pegada ni en inglés genérico, ni en la
ficha del autor (datos estructurados), ni en la página de créditos, ni al pedir la foto de nuevo."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from author_names import photo_credit_name  # noqa: E402

spec = importlib.util.spec_from_file_location('builder_foto_credito', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

FOTO = {'url': '/assets/reading-covers/autor-x-v1.webp', 'ancho': 320, 'alto': 400, 'licencia': 'Public domain',
        'fuente_url': 'https://commons.wikimedia.org/wiki/File:X.jpg'}


class FotoAutorCredito(unittest.TestCase):
    def test_pegados_y_repetidos(self):
        casos = {
            'Unknown authorUnknown author': 'Autor desconocido',
            'AnonymousUnknown author': 'Anónimo',
            'Anonymous': 'Anónimo',
            'Unknown author': 'Autor desconocido',
            'Unknown authorUnknown author; Restored by Yann Forget and Adam Cuerden': 'Autor desconocido; Restored by Yann Forget and Adam Cuerden',
            'Unknown authorUnknown author (Service international photographique / SIPHO S.A.)': 'Autor desconocido (Service international photographique / SIPHO S.A.)',
            'Kevin PaulKevin Paul': 'Kevin Paul',
        }
        for crudo, esperado in casos.items():
            self.assertEqual(photo_credit_name(crudo), esperado, crudo)

    def test_no_toca_lo_correcto(self):
        for texto in ('Kyle Cassidy', 'Daniel Ogren', 'Cassandra Austen', 'Joop van Bilsen for Anefo', 'Anónimo', 'Autor desconocido'):
            self.assertEqual(photo_credit_name(texto), texto)
        self.assertEqual(photo_credit_name('Jose  Luis\n Mol'), 'Jose Luis Mol')

    def test_la_ficha_y_los_creditos_usan_la_autoria_limpia(self):
        autor = {'slug': 'karl-elze', 'nombre': 'Karl Elze', 'foto': {**FOTO, 'autor': 'Unknown authorUnknown author'}}
        imagen = builder.photo_object(autor)
        self.assertEqual(imagen['creditText'], 'Autor desconocido · Public domain')
        self.assertEqual(imagen['creator']['name'], 'Autor desconocido')
        credito = builder.photo_credit(autor)
        self.assertIn('>Autor desconocido', credito)
        self.assertNotIn('Unknown', credito)

    def test_la_carga_separa_los_nodos_de_commons(self):
        spec_e = importlib.util.spec_from_file_location('enrich_foto_credito', ROOT / 'scripts/enrich-reading-authors.py')
        enrich = importlib.util.module_from_spec(spec_e)
        spec_e.loader.exec_module(enrich)
        meta = {'Artist': {'value': '<bdi>Unknown author</bdi><span class="x">Unknown author</span>'},
                'LicenseShortName': {'value': 'Public domain'}}
        info = {'thumburl': 'https://upload.example/t.jpg', 'descriptionurl': 'https://commons.example/File:X.jpg', 'extmetadata': meta}
        guardada = {}
        enrich.get_json = lambda *a, **k: {'query': {'pages': [{'imageinfo': [info]}]}}
        enrich.get_bytes = lambda url: b''
        enrich.store_photo = lambda content, slug, root: {'url': '/assets/reading-covers/autor-x.webp', 'ancho': 320, 'alto': 400}
        enrich.PAUSE = 0
        resultado = enrich.photo_file('File:X.jpg', 'x', ROOT)
        guardada.update(resultado or {})
        self.assertEqual(guardada.get('autor'), 'Autor desconocido')


if __name__ == '__main__':
    unittest.main()
