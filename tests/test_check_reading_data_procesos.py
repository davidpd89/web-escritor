"""La puerta de datos reparte sus contratos unittest en procesos, un módulo por proceso, y no pierde nada al juntar.

28/11: en un solo proceso tardaba 17-18 min por pasada (119 contratos) y la carga la repite en cada vuelta de la
cuarentena. Aquí se prueba con módulos sintéticos en un repo temporal que el reparto conserva los libros que declara
cada contrato, que un módulo que no carga o se cuelga cuenta como fallo sin libros (la carga no lo da por bueno) y
que `--solo` limita la pasada a lo que se pide.
"""
import importlib.util
import json
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_reading_data', ROOT / 'scripts/check-reading-data.py')
puerta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(puerta)

BIEN = '''import unittest
class T(unittest.TestCase):
    def test_a(self): pass
    def test_b(self): pass
'''
LIBROS = '''import unittest
from contrato_libros import incumplen
class T(unittest.TestCase):
    def test_libros(self):
        incumplen("regla sintética", {"isbn-9780000000001": "mal"})
    def test_sin_libros(self):
        self.assertEqual(1, 2)
'''
COLGADO = '''import time, unittest
class T(unittest.TestCase):
    def test_eterno(self): time.sleep(60)
'''
VACIO = '''import unittest
class T(unittest.TestCase):
    pass
'''
SCRIPT = '''assert 1 + 1 == 2, "regla sintética"
'''
SCRIPT_MAL = '''assert 1 + 1 == 3, "regla sintética rota"
'''
SALE = '''import sys
sys.exit(1)
'''
VARIAS = '''import unittest
from contrato_libros import incumplen
class T(unittest.TestCase):
    def test_varias(self):
        incumplen("regla uno", {"isbn-9780000000001": "mal"})
        with self.subTest("dentro"):
            incumplen("regla dos", {"isbn-9780000000002": "mal"})
        self.assertEqual(1, 2, "consecuencia")
    def test_z_otra(self):
        self.assertEqual(1, 2)
'''
FIXTURE = '''import unittest
from contrato_libros import incumplen
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        incumplen("regla de fixture", {"isbn-9780000000002": "mal"})
    def test_a(self): pass
'''


class ProcesosTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'scripts').mkdir()
        (self.root / 'tests').mkdir()
        shutil.copy(ROOT / 'scripts/check-reading-data.py', self.root / 'scripts/check-reading-data.py')
        shutil.copy(ROOT / 'tests/contrato_libros.py', self.root / 'tests/contrato_libros.py')
        for name, body in (('test_bien', BIEN), ('test_libros', LIBROS), ('test_colgado', COLGADO), ('test_vacio', VACIO),
                           ('test_script', SCRIPT), ('test_script_mal', SCRIPT_MAL), ('test_sale', SALE), ('test_fixture', FIXTURE),
                           ('test_varias', VARIAS)):
            (self.root / 'tests' / f'{name}.py').write_text(body, encoding='utf-8')

    def test_un_modulo_por_proceso_en_el_orden_de_la_lista(self):
        self.assertEqual(puerta.grupos(['m.A.test_1', 'n', 'm.A.test_2', 'o.B']),
                         [['m.A.test_1', 'm.A.test_2'], ['n'], ['o.B']])

    def test_los_procesos_conservan_los_libros_declarados_y_cuentan_todo(self):
        corridos, fallos = puerta.run_units(['test_bien', 'test_libros'], workers=2, root=self.root)
        self.assertEqual(corridos, 4)
        por_test = {f['test'].rsplit('.', 1)[-1]: f for f in fallos}
        self.assertEqual(sorted(por_test), ['test_libros', 'test_sin_libros'])
        self.assertEqual(por_test['test_libros']['libros'], {'isbn-9780000000001': 'mal'})
        self.assertEqual(por_test['test_libros']['regla'], 'regla sintética')
        self.assertNotIn('libros', por_test['test_sin_libros'])

    def test_una_prueba_declara_todas_las_reglas_que_incumple(self):
        # Codex #3351: con la primera sola, los libros de las demás reglas no quedaban marcados
        corridos, fallos = puerta.run_units(['test_varias'], workers=1, root=self.root)
        self.assertEqual([(f['test'].rsplit('.', 1)[-1], f.get('regla'), f.get('libros')) for f in fallos],
                         [('test_varias', 'regla uno', {'isbn-9780000000001': 'mal'}),
                          ('test_varias', 'regla dos', {'isbn-9780000000002': 'mal'}),
                          ('test_z_otra', None, None)])

    def test_un_modulo_que_no_carga_es_un_fallo_sin_libros(self):
        corridos, fallos = puerta.run_units(['test_no_existe', 'test_bien'], workers=2, root=self.root)
        self.assertEqual(corridos, 3)  # unittest cuenta el import fallido como un test con error
        self.assertEqual(len(fallos), 1)
        self.assertIn('test_no_existe', fallos[0]['test'])
        self.assertNotIn('libros', fallos[0])
        self.assertEqual(fallos[0]['tipo'], 'no_carga')  # de la clase de la excepción, no del texto (Codex #1634)

    def test_un_modulo_que_sale_al_importar_no_cargo(self):
        # sys.exit() al importar no pasa por _FailedTest: lo marca load() por la clase de la excepción
        corridos, fallos = puerta.run_units(['test_sale'], workers=1, root=self.root)
        self.assertEqual([(f['test'], f['tipo']) for f in fallos], [('test_sale', 'no_carga')])

    def test_un_fallo_de_setupclass_conserva_sus_libros(self):
        # CodeRabbit #1634: sin tests corridos, el error de la fixture se sustituía por «ningún test corrido».
        corridos, fallos = puerta.run_units(['test_fixture'], workers=1, root=self.root)
        self.assertEqual(len(fallos), 1)
        self.assertEqual(fallos[0].get('libros'), {'isbn-9780000000002': 'mal'})
        self.assertNotIn('ningún test corrido', fallos[0].get('texto', ''))

    def test_una_seleccion_que_no_corre_nada_no_pasa(self):
        corridos, fallos = puerta.run_units(['test_vacio'], workers=1, root=self.root)
        self.assertEqual(corridos, 0)
        self.assertEqual(len(fallos), 1)
        self.assertIn('ningún test corrido', fallos[0]['texto'])
        self.assertNotIn('libros', fallos[0])

    def test_un_modulo_en_script_pasa_al_importar_y_falla_si_su_asercion_falla(self):
        corridos, fallos = puerta.run_units(['test_script'], workers=1, root=self.root)
        self.assertEqual((corridos, fallos), (0, []))
        corridos, fallos = puerta.run_units(['test_script_mal'], workers=1, root=self.root)
        self.assertEqual(len(fallos), 1)
        self.assertIn('regla sintética rota', fallos[0]['texto'])
        self.assertEqual(fallos[0]['tipo'], 'fallo')  # una aserción al importar es el contrato, no «no cargó»

    def test_los_tests_no_heredan_el_almacen_vivo_ni_credenciales(self):
        vivo = {'READING_COVERS_STORE_DIR': '/x', 'READING_COVERS_STORE_URL': 'https://x', 'GH_TOKEN': 't',
                'REPARADOR_APP_PRIVATE_KEY': 'k', 'AMAZON_CREATORS_CLIENT_SECRET': 's', 'GOOGLE_BOOKS_API_KEY': 'g', 'PUBLICAR_HASTA': '1',
                'PATH_EXTRA': 'queda'}
        with unittest.mock.patch.dict(puerta.os.environ, vivo):
            env = puerta.entorno_de_prueba(OTRA='1')
        self.assertEqual({k for k in vivo if k in env}, {'PATH_EXTRA'})
        self.assertEqual(env['OTRA'], '1')

    def test_un_modulo_colgado_no_se_come_la_carga(self):
        with unittest.mock.patch.object(puerta, 'GRUPO_LIMITE', 3):
            corridos, fallos = puerta.run_units(['test_colgado', 'test_bien'], workers=2, root=self.root)
        self.assertEqual(corridos, 2)
        self.assertEqual(fallos, [{'test': 'test_colgado', 'tipo': 'tiempo', 'texto': 'sin terminar en 3 s'}])

    def test_solo_separa_unittest_de_scripts_y_sin_solo_va_todo(self):
        self.assertEqual(puerta.elegidos(['--solo', 'a.B.test_c,tests/test-x.py,scripts/check-x.py --check', '--fallos', 'f']),
                         (['a.B.test_c'], ['test-x.py'], ['scripts/check-x.py --check']))
        todos, scripts, artefacto = puerta.elegidos(['--fallos', 'f'])
        self.assertEqual(todos, puerta.contracts())
        self.assertIsNone(scripts)
        self.assertEqual(artefacto, [], 'el artefacto solo va en la pasada amplia')

    def test_main_deja_el_json_de_fallos_que_lee_la_carga(self):
        out = self.root / 'f.json'
        with unittest.mock.patch.object(puerta, 'ROOT', self.root):
            code = puerta.main(['--solo', 'test_bien,test_libros', '--fallos', str(out)])
        self.assertEqual(code, 1)
        fallos = json.loads(out.read_text(encoding='utf-8'))
        self.assertEqual(sum(1 for f in fallos if f.get('libros')), 1)


SEO_MAL = '''print("FAIL — 1 SEO meta quality issue(s):")
print("- Duplicate description in ['recomendaciones/libros/a-9780000000001/index.html']")
raise SystemExit(1)
'''
READINESS = '''CHECKS = [
    ("bien", "python scripts/check-bien.py --check"),
    ("seo", "python scripts/check-seo.py"),
    ("test en script", "python tests/test-x.py"),
    ("node", "node qa/x.mjs"),
]
'''


class ArtefactoTest(unittest.TestCase):
    """07/12: #1926 cayó en «Comprobaciones del artefacto» por una meta description repetida entre dos fichas nuevas;
    ese comprobador no corría en la carga y se perdió el lote. La pasada amplia corre los de release-readiness."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts/release-readiness.py').write_text(READINESS, encoding='utf-8')
        (self.root / 'scripts/check-bien.py').write_text('import sys; assert sys.argv[1:] == ["--check"]', encoding='utf-8')
        (self.root / 'scripts/check-seo.py').write_text(SEO_MAL, encoding='utf-8')

    def test_la_lista_sale_de_release_readiness_y_solo_son_scripts(self):
        self.assertEqual(puerta.comprobaciones_del_artefacto(self.root), ['scripts/check-bien.py --check', 'scripts/check-seo.py'])
        reales = puerta.comprobaciones_del_artefacto()
        self.assertIn('scripts/check-seo-meta-quality.py', reales)
        self.assertTrue(all(r.startswith('scripts/') for r in reales), reales)

    def test_corre_con_sus_argumentos_y_guarda_la_salida_que_cita_la_ficha(self):
        fallos = puerta.run_artefacto(puerta.comprobaciones_del_artefacto(self.root), root=self.root)
        self.assertEqual([(f['test'], f['tipo']) for f in fallos], [('scripts/check-seo.py', 'fallo')])
        self.assertIn('a-9780000000001', fallos[0]['texto'])

    def test_va_en_la_amplia_y_se_repite_con_solo(self):
        with unittest.mock.patch.object(puerta, 'ROOT', self.root), unittest.mock.patch.object(puerta, 'amplia', lambda: []):
            self.assertEqual(puerta.elegidos(['--amplia'])[2], ['scripts/check-bien.py --check', 'scripts/check-seo.py'])
            out = self.root / 'f.json'
            code = puerta.main(['--solo', 'scripts/check-seo.py', '--fallos', str(out)])
        self.assertEqual(code, 1)
        self.assertEqual([f['test'] for f in json.loads(out.read_text(encoding='utf-8'))], ['scripts/check-seo.py'])


if __name__ == '__main__':
    unittest.main()
