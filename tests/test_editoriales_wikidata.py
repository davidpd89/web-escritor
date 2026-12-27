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


class SegundaSenalPorPais(unittest.TestCase):
    """27/12/2026: solo 65 de 1.000 sellos emparejaban; Wikidata apenas guarda prefijos de ISBN de editoriales españolas."""
    ENTIDAD = {'qid': 'Q3', 'nombre': 'Constitución y Leyes', 'alias': ['Colex'], 'prefijos': [], 'grupo': '',
               'web': 'https://www.colex.es/', 'paises': ['Q29'], 'fundacion': 1981, 'sede': 'Madrid'}
    COLEX = {'slug': 'colex', 'name': 'Colex', 'website_url': None}

    def test_pais_del_isbn_confirma_y_trae_los_datos(self):
        ok, _, _ = w.emparejar_datos([self.ENTIDAD], [self.COLEX], {'colex': ['9788483420010', '9791370650285']})
        self.assertEqual((ok['colex']['confirmado_por'], ok['colex']['fundacion'], ok['colex']['sede']), ('pais', 1981, 'Madrid'))

    def test_un_libro_u_otro_pais_no_bastan(self):
        for isbns in (['9788483420010'], ['9780000000002', '9780000000019', '9788483420010']):
            with self.subTest(isbns=isbns):
                self.assertEqual(w.emparejar_datos([self.ENTIDAD], [self.COLEX], {'colex': isbns})[0], {})

    def test_alias_ajeno_al_nombre_y_a_la_web_no_basta(self):
        grupo = dict(self.ENTIDAD, nombre='Grupo Ígneo', alias=['Caduceus'], web='https://grupoigneo.com/')
        ficha = {'slug': 'caduceus', 'name': 'Caduceus', 'website_url': None}
        self.assertEqual(w.emparejar_datos([grupo], [ficha], {'caduceus': ['9788483420010', '9788483420027']})[0], {})

    def test_dos_fichas_con_la_misma_entidad_dejan_la_de_mas_libros(self):
        otra = {'slug': 'editorial-colex', 'name': 'Editorial Colex', 'website_url': None}
        ok, sin, _ = w.emparejar_datos([self.ENTIDAD], [self.COLEX, otra], {
            'colex': ['9788483420010', '9788483420027', '9788483420034'], 'editorial-colex': ['9788483420041', '9788483420058']})
        self.assertEqual((list(ok), [x['slug'] for x in sin]), (['colex'], ['editorial-colex']))

    def test_un_dato_con_dos_valores_se_deja_fuera(self):
        fila = {'e': 'http://www.wikidata.org/entity/Q9', 'eLabel': 'Sello', 'pais': 'http://www.wikidata.org/entity/Q29',
                'nombres': 'Sello', 'sedeLabel': 'Barcelona', 'fund': '1949-01-01T00:00:00Z'}
        entidades = {}
        w.sumar_hispanas(entidades, [fila, dict(fila, fund='1950-01-01T00:00:00Z')])
        self.assertNotIn('fundacion', entidades['Q9'])
        self.assertEqual(entidades['Q9']['sede'], 'Barcelona')


class FraseDeOrigen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('build_reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
        cls.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.builder)

    def test_frase_con_y_sin_texto_propio(self):
        datos = {'fundacion': 1949, 'sede': 'Barcelona'}
        frase = self.builder.publisher_origin
        self.assertEqual(frase(datos, None), 'Fundada en 1949, con sede en Barcelona. ')
        self.assertEqual(frase({'sede': 'Barcelona'}, None), 'Tiene su sede en Barcelona. ')
        self.assertEqual(frase({}, None), '')
        # El texto propio da otro año: no se contradice en la misma página.
        self.assertNotIn('1949', frase(datos, {'intro': 'Sello fundado en 1950 en Barcelona.'}))


class DatosPublicados(unittest.TestCase):
    def setUp(self):
        self.datos = json.loads((ROOT / 'data/editoriales-wikidata.json').read_text(encoding='utf-8'))

    def test_cada_entrada_es_coherente(self):
        for slug, e in self.datos['editoriales'].items():
            with self.subTest(slug=slug):
                self.assertRegex(e['qid'], r'^Q\d+$')
                self.assertEqual(e['url'], 'https://www.wikidata.org/wiki/' + e['qid'])
                self.assertIn(e['confirmado_por'], {'isbn', 'web', 'pais'})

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
