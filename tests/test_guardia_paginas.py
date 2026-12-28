"""Antes de construir corre todo contrato que no toque páginas, prueba a prueba (28/12/2026, carga 52194225492).

Una tilde y un nombre se vieron 75 min tarde porque otra prueba de su fichero nombraba «.html». Aquí se comprueba, con un
repositorio pequeño y libros rotos a propósito, que la puerta los ve antes de construir y aplaza solo lo que lee páginas.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MIXTO = '''
import json, os, subprocess, sys, unittest
from pathlib import Path
from contrato_libros import incumplen
ROOT = Path(__file__).resolve().parents[1]
PAGINA = ROOT / 'recomendaciones/libros/a/index.html'


class Datos(unittest.TestCase):
    def test_titulo(self):
        libros = json.loads((ROOT / 'data/libros.json').read_text(encoding='utf-8'))
        incumplen('título con texto', {b['id']: 'sin título' for b in libros if not b['titulo']})

    def test_abre_una_pagina(self):
        self.assertIn('h1', PAGINA.read_text(encoding='utf-8'))

    def test_se_traga_el_corte(self):
        try:
            PAGINA.read_text(encoding='utf-8')
        except Exception:
            pass

    def test_si_no_existe_no_mira(self):
        if not PAGINA.exists():
            return

    def test_se_salta_sin_paginas(self):
        if not list((ROOT / 'recomendaciones').glob('*')):
            self.skipTest('sin páginas')

    def test_lanza_un_proceso(self):
        subprocess.run([sys.executable, '-c', 'pass'], check=True)


class ConPreparacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGINA.read_text(encoding='utf-8')

    def test_a(self):
        self.assertIn('h1', self.html)


class PreparacionQueTraga(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hay = PAGINA.parent.exists() if os.environ.get('X') else None
        try:
            cls.html = PAGINA.read_text(encoding='utf-8')
        except Exception:
            cls.html = ''

    def test_b(self):
        self.assertEqual(self.html[:3], '<h1')
'''


class PuertaPrevia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = root = Path(cls.tmp.name)
        for carpeta in ('scripts', 'tests', 'data', 'recomendaciones/libros/a'):
            (root / carpeta).mkdir(parents=True)
        for nombre in ('scripts/check-reading-data.py', 'scripts/guardia_paginas.py', 'tests/contrato_libros.py'):
            shutil.copy(ROOT / nombre, root / nombre)
        cls.pon('tests/test_mixto.py', MIXTO)
        cls.pon('tests/test_al_cargar.py', '''
            from pathlib import Path
            HTML = (Path(__file__).resolve().parents[1] / 'recomendaciones/libros/a/index.html').read_text(encoding='utf-8')
            assert 'h1' in HTML
        ''')
        cls.pon('tests/test-guion-datos.py', '''
            import json
            from pathlib import Path
            from contrato_libros import incumplen
            libros = json.loads((Path(__file__).resolve().parents[1] / 'data/libros.json').read_text(encoding='utf-8'))
            incumplen('autor', {b['id']: 'sin autor' for b in libros if not b['autor']})
        ''')
        cls.pon('tests/test-guion-paginas.py', '''
            from pathlib import Path
            assert 'h1' in (Path(__file__).resolve().parents[1] / 'recomendaciones/libros/a/index.html').read_text(encoding='utf-8')
        ''')

    @classmethod
    def pon(cls, ruta, texto):
        (cls.root / ruta).write_text(textwrap.dedent(texto), encoding='utf-8')

    TODOS = 'test_mixto,test_al_cargar,tests/test-guion-datos.py,tests/test-guion-paginas.py'

    def puerta(self, *args):
        fallos, aplazados = self.root / 'f.json', self.root / 'a.json'
        fallos.unlink(missing_ok=True)
        # dos hijos a la vez y la memoria del equipo no cuenta: estos contratos no cargan el catálogo
        r = subprocess.run([sys.executable, 'scripts/check-reading-data.py', *args, '--fallos', str(fallos)], cwd=self.root,
                           capture_output=True, text=True, encoding='utf-8',
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PUERTA_PROCESOS': '2'})
        return r, json.loads(fallos.read_text(encoding='utf-8')), aplazados

    def libros(self, *libros):
        (self.root / 'data/libros.json').write_text(json.dumps(libros), encoding='utf-8')

    def test_los_libros_rotos_se_ven_antes_de_construir_y_solo_se_aplaza_lo_que_lee_paginas(self):
        self.libros({'id': 'bien', 'titulo': 'Uno', 'autor': 'Ana'}, {'id': 'sin-titulo', 'titulo': '', 'autor': 'Ana'},
                    {'id': 'sin-autor', 'titulo': 'Dos', 'autor': ''})
        pagina = self.root / 'recomendaciones/libros/a/index.html'
        pagina.unlink(missing_ok=True)
        r, fallos, a = self.puerta('--sin-paginas', '--solo', self.TODOS, '--aplazados', str(self.root / 'a.json'))
        self.assertEqual({k for f in fallos for k in f.get('libros', {})}, {'sin-titulo', 'sin-autor'}, r.stdout + r.stderr)
        self.assertEqual(len(fallos), 2, 'nada de lo aplazado cuenta como fallo')
        self.assertEqual(r.returncode, 1)
        aplazados = json.loads(a.read_text(encoding='utf-8'))
        self.assertEqual(set(aplazados), {
            'test_al_cargar', 'test_mixto.ConPreparacion', 'test_mixto.PreparacionQueTraga.test_b',
            'test_mixto.Datos.test_abre_una_pagina', 'test_mixto.Datos.test_lanza_un_proceso',
            'test_mixto.Datos.test_se_salta_sin_paginas', 'test_mixto.Datos.test_se_traga_el_corte',
            'test_mixto.Datos.test_si_no_existe_no_mira', 'tests/test-guion-paginas.py'})
        # Con los libros arreglados pasa, y tras construir corre exactamente lo aplazado, también si falla.
        self.libros({'id': 'bien', 'titulo': 'Uno', 'autor': 'Ana'})
        r, fallos, a = self.puerta('--sin-paginas', '--solo', self.TODOS, '--aplazados', str(self.root / 'a.json'))
        self.assertEqual((r.returncode, fallos), (0, []), r.stdout + r.stderr)
        pagina.write_text('<h1>Uno</h1>', encoding='utf-8')
        r, fallos, _ = self.puerta('--con-paginas', str(a))
        self.assertEqual((r.returncode, fallos), (0, []), r.stdout + r.stderr)
        pagina.write_text('<p>Uno</p>', encoding='utf-8')
        r, fallos, _ = self.puerta('--con-paginas', str(a))
        self.assertEqual(r.returncode, 1)
        self.assertEqual({f['test'].split('.')[-1] for f in fallos if '.test_' in f['test']} & {'test_abre_una_pagina', 'test_a', 'test_b'},
                         {'test_abre_una_pagina', 'test_a', 'test_b'}, r.stdout + r.stderr)
        self.assertIn('tests/test-guion-paginas.py', {f['test'] for f in fallos})


class QueEsUnaPagina(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('guardia_paginas_prueba', ROOT / 'scripts/guardia_paginas.py')
        cls.modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.modulo)
        cls.guardia = cls.modulo.Guardia(ROOT)

    def test_lo_que_sale_del_montaje(self):
        for ruta in ('recomendaciones', 'recomendaciones/llms.txt', 'index.html', 'sitemap.xml', 'data/content-registry.json',
                     'pagefind/pagefind.js', 'atlas-literario/x/index.html', 'recomendaciones/indice-catalogo.json'):
            self.assertTrue(self.guardia.generada(ROOT / ruta), ruta)

    def test_los_datos_las_plantillas_y_lo_de_fuera_no(self):
        for ruta in ('data/reading-catalogue.json', 'data/reading-catalogue/libros', 'assets/reading-market.json',
                     'scripts/templates/reading-catalogue.html.tmpl', 'tests/fixtures/a.html', 'assets/reading-catalogue.js', '.'):
            self.assertFalse(self.guardia.generada(ROOT / ruta), ruta)
        self.assertFalse(self.guardia.generada(Path(tempfile.gettempdir()) / 'recomendaciones/index.html'))
        self.assertFalse(self.guardia.generada(3), 'un descriptor ya abierto')

    def test_todo_lo_que_declara_el_montaje_es_pagina(self):
        """Un builder nuevo que escriba en otro sitio tiene que entrar en la guardia."""
        sys.path.insert(0, str(ROOT / 'scripts'))
        import materializar_generados as mat
        for patron in (*mat.GENERADOS, *mat.REGENERADOS_VERSIONADOS, *mat.REGENERADAS_POR_SECUNDARIOS):
            self.assertTrue(self.guardia.generada(ROOT / patron.replace('*', 'x')), patron)


if __name__ == '__main__':
    unittest.main()
