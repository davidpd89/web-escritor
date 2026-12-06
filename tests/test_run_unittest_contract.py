"""run-unittest-contract.py solo da 0 si el contrato pasó de verdad (CI-020 de la auditoría de Actions, 06/12).

`unittest discover` devuelve 5 («NO TESTS RAN») también cuando setUpClass revienta (CPython #136442) y la
puerta aceptaba ese 5: un contrato roto en su preparación salía verde.
"""
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / 'scripts' / 'run-unittest-contract.py'

CASOS = {
    'test_setupclass_roto.py': ('''
        import unittest
        class T(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise RuntimeError('preparación rota')
            def test_a(self):
                pass
        ''', 1),
    'test_import_roto.py': ('import modulo_que_no_existe_xyz\n', 1),
    'test_asercion_falla.py': ('''
        import unittest
        class T(unittest.TestCase):
            def test_a(self):
                self.assertEqual(1, 2)
        ''', 1),
    'test_correcto.py': ('''
        import unittest
        class T(unittest.TestCase):
            def test_a(self):
                self.assertTrue(True)
        ''', 0),
    'test_saltado.py': ('''
        import unittest
        class T(unittest.TestCase):
            @unittest.skip('sin red')
            def test_a(self):
                pass
        ''', 0),
    'test_al_importar.py': ('assert 1 + 1 == 2\nprint("contrato al importar")\n', 0),
    'test_clase_vacia.py': ('''
        import unittest
        class T(unittest.TestCase):
            pass
        ''', 1),
    'test-con-guion.py': ('assert True\n', 1),   # discover no importa nombres no válidos: no cuenta
    # Módulos que no comprueban nada: vacío, solo imports, solo constantes (CodeRabbit en #1895).
    'test_vacio.py': ('', 1),
    'test_solo_imports.py': ('import os\nimport sys\nsys.path.insert(0, ".")\n', 1),
    'test_solo_constantes.py': ('"""doc"""\nX = 1\nif __name__ == "__main__":\n    print(X)\n', 1),
    # Estilo pytest (CI-036): unittest no las ve; van a pytest con sus fixtures.
    'test_pytest_pasa.py': ('def test_a(tmp_path):\n    (tmp_path / "x").write_text("1")\n    assert (tmp_path / "x").exists()\n', 0),
    'test_pytest_falla.py': ('def test_a(monkeypatch):\n    monkeypatch.setenv("X", "1")\n    assert False\n', 1),
    'test_pytest_fixture_rota.py': ('def test_a(fixture_que_no_existe):\n    pass\n', 1),
}


class RunUnittestContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        (cls.root / 'tests').mkdir()
        for nombre, (codigo, _) in CASOS.items():
            (cls.root / 'tests' / nombre).write_text(textwrap.dedent(codigo), encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def correr(self, *args):
        return subprocess.run([sys.executable, str(WRAPPER), *args], cwd=self.root, capture_output=True,
                              text=True, encoding='utf-8', errors='replace', timeout=120, check=False)

    def test_cada_forma_de_contrato(self):
        for nombre, (_, esperado) in CASOS.items():
            with self.subTest(nombre):
                r = self.correr(f'tests/{nombre}')
                self.assertEqual(r.returncode, esperado, r.stdout + r.stderr)

    def test_fichero_ausente_falla(self):
        self.assertEqual(self.correr('tests/test_no_existe.py').returncode, 1)

    def test_sin_argumento_es_error_de_uso(self):
        self.assertEqual(self.correr().returncode, 2)

    def test_unittest_daba_5_con_setupclass_roto(self):
        """La causa: sin envoltorio, el rc no distingue el fallo de preparación de «sin tests»."""
        r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p',
                            'test_setupclass_roto.py'], cwd=self.root, capture_output=True, text=True, check=False)
        self.assertNotEqual(r.returncode, 0)


if __name__ == '__main__':
    unittest.main()
