"""15/12 (run 49441665706, lote 3 de la carga nocturna, PR #2285): cinco fotos de autor llegaron a
data/reading-authors.json sin su fichero ni su alta en el manifiesto del almacén, las fichas enlazaban
/assets/reading-covers/autor-<slug>-v<hash>.webp y check-local-assets tumbó el lote.

Clase: una ficha de autor nunca enlaza una foto que no exista (disco o almacén). Sin fichero, la ficha cae a las
iniciales y la pasada de autores la vuelve a pedir; nunca se tumba la carga.
"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

spec = importlib.util.spec_from_file_location('builder_foto_sin_fichero', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location('enrich_foto_sin_fichero', ROOT / 'scripts/enrich-reading-authors.py')
enrich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enrich)

DIGEST = 'a' * 64


def foto(nombre):
    return {'url': f'/assets/reading-covers/{nombre}', 'ancho': 320, 'alto': 400, 'autor': 'X', 'licencia': 'CC BY 4.0',
            'fuente_url': 'https://commons.wikimedia.org/wiki/File:X.jpg'}


def ficha(slug, nombre_foto=None):
    a = {'slug': slug, 'nombre': slug.title(), 'descripcion': 'd' * 60, 'fuentes': [{'titulo': 't', 'url': 'https://example.org'}],
         'fecha_verificacion': '2026-12-15', 'nacimiento': '1900'}
    if nombre_foto:
        a['foto'] = foto(nombre_foto)
    return a


def raiz(tmp):
    root = Path(tmp)
    (root / 'assets/reading-covers').mkdir(parents=True)
    (root / 'data').mkdir()
    (root / 'assets/reading-covers/autor-en-disco-v11111111.webp').write_bytes(b'x')
    (root / 'data/reading-covers-store.json').write_text(json.dumps(
        {'base_url': 'https://almacen.example.org', 'archivos': ['autor-en-almacen-v22222222.webp'],
         'sha256': {'autor-en-almacen-v22222222.webp': DIGEST}}), encoding='utf-8')
    autores = [ficha('en-disco', 'autor-en-disco-v11111111.webp'), ficha('en-almacen', 'autor-en-almacen-v22222222.webp'),
               ficha('perdida', 'autor-perdida-v33333333.webp'), ficha('sin-foto')]
    (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': autores}), encoding='utf-8')
    return root


class FotoSinFichero(unittest.TestCase):
    def test_el_constructor_omite_la_foto_que_no_existe_y_conserva_la_ficha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = raiz(tmp)
            autores = {a['slug']: a for a in builder.author_records(root)}
            self.assertEqual(set(autores), {'en-disco', 'en-almacen', 'perdida', 'sin-foto'})
            self.assertIn('foto', autores['en-disco'])
            self.assertIn('foto', autores['en-almacen'])
            self.assertNotIn('foto', autores['perdida'])
            self.assertEqual(builder.FOTOS_SIN_FICHERO, ['perdida'])
            self.assertNotIn('autor-perdida', builder.author_photo(autores['perdida']))
            self.assertIn('catalogue-author-photo--initials', builder.author_photo(autores['perdida']))

    def test_la_pasada_de_autores_suelta_la_foto_sin_fichero_y_la_vuelve_a_pedir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = raiz(tmp)
            payload = json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8'))
            report = {'perdida': {'qid': 'Q1', 'fotos': enrich.PHOTO_SEARCH}, 'en-disco': {'qid': 'Q2', 'fotos': enrich.PHOTO_SEARCH}}
            self.assertEqual(enrich.soltar_fotos_sin_fichero(payload, report, root), 1)
            por_slug = {a['slug']: a for a in payload['autores']}
            self.assertNotIn('foto', por_slug['perdida'])
            self.assertIn('foto', por_slug['en-disco'])
            self.assertNotIn('fotos', report['perdida'])
            self.assertEqual(report['en-disco']['fotos'], enrich.PHOTO_SEARCH)
            self.assertTrue(enrich.unfinished(por_slug['perdida'], report['perdida'], True, __import__('datetime').date(2026, 12, 15)))

    def test_catalogo_real_ninguna_ficha_enlaza_una_foto_sin_fichero(self):
        for a in builder.author_records(ROOT):
            if a.get('foto'):
                self.assertTrue(builder.cover_store.exists(a['foto']['url'], ROOT), f"{a['slug']}: {a['foto']['url']}")


if __name__ == '__main__':
    unittest.main()
