"""Enlace de editoriales con Wikidata: solo con dos señales independientes y sin inventar datos."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import editoriales_wikidata as w  # noqa: E402

ENTIDADES = [
    {'qid': 'Q1', 'nombre': 'Ediciones Siruela', 'alias': ['Siruela'], 'prefijos': ['978-84-7844'], 'grupo': '', 'web': 'https://www.siruela.com/'},
    {'qid': 'Q2', 'nombre': 'Siruela', 'alias': [], 'prefijos': ['978-1-111'], 'grupo': '', 'web': 'https://otra.example/'},
]
FICHA = {'slug': 'ediciones-siruela', 'name': 'Ediciones Siruela', 'website_url': None}


class EmparejarDatos(unittest.TestCase):
    def test_nombre_mas_prefijo_isbn_se_acepta(self):
        ok, sin, nada = w.emparejar_datos(ENTIDADES[:1], [FICHA], {'ediciones-siruela': ['9788478440009']})
        self.assertEqual(ok['ediciones-siruela']['qid'], 'Q1')
        self.assertEqual(ok['ediciones-siruela']['confirmado_por'], 'isbn')
        self.assertEqual((sin, nada), ([], []))

    def test_solo_el_nombre_no_basta(self):
        ok, sin, _ = w.emparejar_datos(ENTIDADES[:1], [FICHA], {'ediciones-siruela': ['9780000000002']})
        self.assertEqual(ok, {})
        self.assertEqual(sin[0]['slug'], 'ediciones-siruela')

    def test_misma_web_confirma_sin_libros(self):
        ficha = dict(FICHA, website_url='https://siruela.com/contacto')
        ok, _, _ = w.emparejar_datos(ENTIDADES[:1], [ficha], {})
        self.assertEqual(ok['ediciones-siruela']['confirmado_por'], 'web')

    def test_la_web_oficial_viaja_con_el_emparejado_solo_si_es_https(self):
        ok, _, _ = w.emparejar_datos(ENTIDADES[:1], [FICHA], {'ediciones-siruela': ['9788478440009']})
        self.assertEqual(ok['ediciones-siruela']['web'], 'https://www.siruela.com/')
        http = [dict(ENTIDADES[0], web='http://www.siruela.com/')]
        ok, _, _ = w.emparejar_datos(http, [FICHA], {'ediciones-siruela': ['9788478440009']})
        self.assertNotIn('web', ok['ediciones-siruela'])
        # Sin confirmar no hay web: el nombre solo no basta tampoco para enlazar su página.
        ok, sin, _ = w.emparejar_datos(ENTIDADES[:1], [FICHA], {'ediciones-siruela': ['9780000000002']})
        self.assertEqual(ok, {})

    def test_web_oficial_lee_solo_emparejadas(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'data').mkdir()
            (Path(tmp) / 'data/editoriales-wikidata.json').write_text(json.dumps({'editoriales': {
                'siruela': {'qid': 'Q1', 'url': 'https://www.wikidata.org/wiki/Q1', 'web': 'https://www.siruela.com/'},
                'otra': {'qid': 'Q2', 'url': 'https://www.wikidata.org/wiki/Q2'}}}), encoding='utf-8')
            self.assertEqual(w.web_oficial('siruela', tmp), 'https://www.siruela.com/')
            self.assertEqual((w.web_oficial('otra', tmp), w.web_oficial('nada', tmp)), ('', ''))
            import reading_author_links
            (Path(tmp) / 'data/reading-authors.json').write_text('{"autores": []}', encoding='utf-8')
            self.assertEqual(reading_author_links.urls(Path(tmp)), ['https://www.siruela.com/'])

    def test_dos_entidades_confirmadas_es_ambiguo(self):
        # «Siruela» es alias de Q1 y etiqueta de Q2: con libros de ambos prefijos no se elige ninguna.
        ficha = {'slug': 'siruela', 'name': 'Siruela', 'website_url': None}
        ok, sin, _ = w.emparejar_datos(ENTIDADES, [ficha], {'siruela': ['9788478440009', '9781111000001']})
        self.assertEqual(ok, {})
        self.assertEqual(sin[0]['confirmados'], 2)

    def test_sin_candidato_no_se_inventa(self):
        ok, sin, nada = w.emparejar_datos(ENTIDADES, [{'slug': 'x', 'name': 'Editorial Inexistente', 'website_url': None}], {})
        self.assertEqual((ok, sin, nada), ({}, [], ['x']))

    def test_normalizar_ignora_tildes_y_prefijos_genericos(self):
        self.assertEqual(w.normalizar('Editorial Plaza & Janés, S.A.'), 'plaza janes')


class DatosPublicados(unittest.TestCase):
    def setUp(self):
        self.datos = json.loads((ROOT / 'data/editoriales-wikidata.json').read_text(encoding='utf-8'))

    def test_cada_entrada_es_coherente(self):
        for slug, e in self.datos['editoriales'].items():
            with self.subTest(slug=slug):
                self.assertRegex(e['qid'], r'^Q\d+$')
                self.assertEqual(e['url'], 'https://www.wikidata.org/wiki/' + e['qid'])
                self.assertIn(e['confirmado_por'], {'isbn', 'web'})

    def test_las_fichas_existen(self):
        slugs = {r['slug'] for r in json.loads((ROOT / 'data/editoriales.json').read_text(encoding='utf-8'))['publishers']}
        slugs |= {r['slug'] for r in json.loads((ROOT / 'data/reading-publishers.json').read_text(encoding='utf-8'))['editoriales']}
        self.assertEqual(set(self.datos['editoriales']) - slugs, set())

    def test_wikidata_url_solo_devuelve_confirmadas(self):
        confirmada = next(iter(self.datos['editoriales']))
        self.assertTrue(w.wikidata_url(confirmada).startswith('https://www.wikidata.org/wiki/Q'))
        self.assertEqual(w.wikidata_url('no-existe-xyz'), '')
        for dudosa in self.datos['sin_confirmar']:
            self.assertEqual(w.wikidata_url(dudosa['slug']), '')


class JsonLdEditorial(unittest.TestCase):
    def test_las_dos_plantillas_publican_sameas_solo_si_hay_enlace(self):
        for nombre in ('scripts/build-editoriales.py', 'scripts/build-reading-catalogue.py'):
            fuente = (ROOT / nombre).read_text(encoding='utf-8')
            self.assertRegex(fuente, r'wikidata_url\(', nombre)
            self.assertTrue(re.search(r'"sameAs"|\'sameAs\'', fuente), nombre)


if __name__ == '__main__':
    unittest.main()
