"""Fotos de autores desde Wikipedia: solo retratos, nunca la firma o el logo que a veces encabeza el artículo."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('enrich_author_photos_test', ROOT / 'scripts/enrich-author-photos.py')
photos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(photos)


def page(image, description='escritora estadounidense', title='Ana Huang', extract='Autora de Twisted Love.'):
    return {'query': {'pages': [{'title': title, 'pageimage': image, 'description': description, 'extract': extract}]}}


class AuthorPhotoCandidateTest(unittest.TestCase):
    def candidate(self, response, titles=('Twisted Love',)):
        with mock.patch.object(photos.base, 'get_json', return_value=response), mock.patch.object(photos.time, 'sleep'):
            return photos.candidate('Ana Huang', titles)

    def test_retrato_aceptado(self):
        self.assertEqual(self.candidate(page('Ana_Huang_2023.jpg')), 'Ana_Huang_2023.jpg')

    def test_firma_logo_o_portada_rechazados(self):
        for file in ('Signature_of_Ana_Huang.svg', 'Firma_de_Ana_Huang.png', 'Ana_Huang_logo.png', 'Twisted_Love_cover.jpg',
                     'Escudo_de_Madrid.jpg', 'Tumba_de_Ana.jpg'):
            self.assertIsNone(self.candidate(page(file)), file)

    def test_homonimo_cuyo_articulo_no_nombra_ningun_libro_rechazado(self):
        self.assertIsNone(self.candidate(page('Ana.jpg', extract='Escritora de manuales de cocina.')))
        self.assertIsNone(self.candidate(page('Ana.jpg'), titles=()))

    def test_cabecera_que_no_nombra_al_autor_rechazada(self):
        """Codex P2 (#2547/#2613): una librería o una sala no se publican como retrato aunque el artículo case."""
        for file in ('Kinokuniya_Shinjuku_2008.jpg', 'Library_interior.jpg', 'Ana.jpg'):
            self.assertIsNone(self.candidate(page(file)), file)
        self.assertEqual(self.candidate(page('Huang_en_Madrid.jpg')), 'Huang_en_Madrid.jpg')

    def test_otro_articulo_o_no_escritor_rechazados(self):
        self.assertIsNone(self.candidate(page('Ana.jpg', title='Ana Huang (futbolista)')))
        self.assertIsNone(self.candidate(page('Ana.jpg', description='futbolista china')))


class AuthorPhotoRunTest(unittest.TestCase):
    """La pasada anota el intento en el informe de Wikidata, nunca en la ficha (su contrato no admite campos de proceso)."""
    HOY = photos.dt.date(2026, 12, 8)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        autores = [{'slug': s, 'nombre': n, 'descripcion': 'x', 'fuentes': [], 'fecha_verificacion': '2026-12-01', 'nacimiento': ''}
                   for s, n in (('ana', 'Ana Huang'), ('casado', 'Casado'), ('nuevo', 'Nuevo'), ('reciente', 'Reciente'),
                                ('viejo', 'Viejo'), ('varios', 'Varios autores'))]
        autores[1]['foto'] = {'src': 'x'}
        self.write('reading-authors.json', {'schema_version': 1, 'autores': autores})
        self.write('reading-authors-wikidata.json', {
            'ana': {'qid': None, 'fecha': '2026-12-01'}, 'casado': {'qid': 'Q1'}, 'reciente': {'qid': None, 'wikipedia_foto': '2026-12-01'},
            'viejo': {'qid': None, 'wikipedia_foto': '2026-01-01'}, 'varios': {'qid': None}})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        (self.root / 'data' / name).write_text(json.dumps(data), encoding='utf-8')

    def read(self, name):
        return json.loads((self.root / 'data' / name).read_text(encoding='utf-8'))

    def run_pass(self, candidate, stop=lambda: False):
        with mock.patch.object(photos.base.cover_store, 'store_dir', return_value=self.root), \
                mock.patch.object(photos, 'candidate', side_effect=lambda name, titles: candidate(name)), \
                mock.patch.object(photos.base, 'photo', return_value={'src': 'autor-ana.webp'}), \
                mock.patch.object(photos.time, 'sleep'):
            return photos.run(self.root, stop=stop, today=self.HOY, log=lambda m: None)

    def test_solo_no_casados_sin_foto_y_con_intento_caducado(self):
        vistos = []
        self.run_pass(lambda name: vistos.append(name))
        self.assertEqual(vistos, ['Ana Huang', 'Viejo'])

    def test_marca_en_el_informe_y_la_ficha_cumple_el_contrato(self):
        stats = self.run_pass(lambda name: 'Ana_Huang_2023.jpg' if name == 'Ana Huang' else None)
        self.assertEqual((stats['probados'], stats['fotos']), (2, 1))
        informe, autores = self.read('reading-authors-wikidata.json'), self.read('reading-authors.json')['autores']
        self.assertEqual((informe['ana']['wikipedia_foto'], informe['viejo']['wikipedia_foto']), ('2026-12-08', '2026-12-08'))
        self.assertEqual(autores[0]['foto'], {'src': 'autor-ana.webp'})
        self.assertTrue(all(set(a) <= {'slug', 'nombre', 'descripcion', 'fuentes', 'fecha_verificacion', 'nacimiento', 'foto'}
                            for a in autores))

    def test_un_error_de_red_no_anota_el_intento(self):
        def falla(name):
            raise OSError('red')
        stats = self.run_pass(falla)
        self.assertEqual(stats['errores'], 2)
        self.assertNotIn('wikipedia_foto', self.read('reading-authors-wikidata.json')['ana'])

    def test_plazo_agotado_para_antes_de_mirar(self):
        stats = self.run_pass(lambda name: self.fail('no debía consultar'), stop=lambda: True)
        self.assertEqual(stats['probados'], 0)

    def test_contar_sin_limite_no_toca_la_red(self):
        with mock.patch.object(photos, 'candidate', side_effect=lambda *a: self.fail('no debía consultar')):
            stats = photos.run(self.root, count=True, today=self.HOY, log=lambda m: None)
        self.assertEqual((stats['pendientes'], stats['probados']), (2, 0))

    def test_contar_con_limite_sondea_solo_esos(self):
        vistos = []
        with mock.patch.object(photos, 'candidate', side_effect=lambda n, t: vistos.append(n) or 'F.jpg'), mock.patch.object(photos.time, 'sleep'):
            stats = photos.run(self.root, count=True, limit=1, today=self.HOY, log=lambda m: None)
        self.assertEqual((vistos, stats['fotos']), (['Ana Huang'], 1))

    def test_sin_almacen_no_lee_ni_escribe(self):
        with mock.patch.object(photos.base.cover_store, 'store_dir', return_value=None):
            stats = photos.run(Path(self.tmp.name) / 'no-existe', log=lambda m: None)
        self.assertEqual(stats['probados'], 0)


class AmazonPhotoRunTest(unittest.TestCase):
    """Último recurso: la foto que el lector de autores encontró en la página de Amazon del autor."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        autores = [{'slug': 'ana', 'nombre': 'Ana', 'amazon_autor_id': 'B000AQ01G2'},
                   {'slug': 'con', 'nombre': 'Con foto', 'amazon_autor_id': 'B000000001', 'foto': {'url': 'x'}},
                   {'slug': 'sin', 'nombre': 'Sin id'},
                   {'slug': 'cae', 'nombre': 'Cae', 'amazon_autor_id': 'B000000002'}]
        (self.root / 'data/reading-authors.json').write_text(json.dumps({'autores': autores}), encoding='utf-8')
        self.publicado = json.dumps({
            'B000AQ01G2': {'foto': 'https://m.media-amazon.com/images/S/amzn-author-media-prod/a.jpg'},
            'B000000001': {'foto': 'https://m.media-amazon.com/images/S/amzn-author-media-prod/b.jpg'},
            'B000000002': {'foto': 'https://m.media-amazon.com/images/S/amzn-author-media-prod/c.jpg'}})

    def tearDown(self):
        self.tmp.cleanup()

    def run_pass(self, stop=lambda: False):
        def bajar(url):
            if url.endswith('c.jpg'):
                raise OSError('caída')
            return b'img'
        with mock.patch.object(photos.base.cover_store, 'store_dir', return_value=self.root), \
                mock.patch.object(photos.base, 'store_photo', return_value={'url': 'autor-ana.webp', 'ancho': 320, 'alto': 400}):
            return photos.amazon_run(self.root, stop=stop, log=lambda m: None, leer=lambda nombre: self.publicado,
                                     get_bytes=bajar)

    def autores(self):
        return {a['slug']: a for a in json.loads((self.root / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']}

    def test_solo_sin_foto_con_id_y_con_credito_a_la_pagina(self):
        self.assertEqual(self.run_pass(), {'candidatos': 2, 'fotos': 1, 'errores': 1})
        autores = self.autores()
        self.assertEqual(autores['ana']['foto'], {'url': 'autor-ana.webp', 'ancho': 320, 'alto': 400, 'autor': 'Amazon',
                                                  'licencia': 'Página de autor en Amazon',
                                                  'fuente_url': 'https://www.amazon.es/stores/author/B000AQ01G2'})
        self.assertEqual(autores['con']['foto'], {'url': 'x'})
        self.assertNotIn('foto', autores['cae'])

    def test_sin_publicacion_o_con_plazo_agotado_no_toca_nada(self):
        self.publicado = None
        self.assertEqual(self.run_pass()['candidatos'], 0)
        self.publicado = json.dumps({'B000AQ01G2': {'foto': 'https://m.media-amazon.com/a.jpg'}})
        self.assertEqual(self.run_pass(stop=lambda: True)['fotos'], 0)
        self.assertNotIn('foto', self.autores()['ana'])


if __name__ == '__main__':
    unittest.main()
