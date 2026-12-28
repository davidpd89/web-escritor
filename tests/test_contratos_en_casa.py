"""Los contratos de datos corren en el PC antes de enviar: el libro que falla no sale y el resto sí (28/12/2026)."""
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import contratos_en_casa  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Fallos(unittest.TestCase):
    def correr(self, contenido=None, exc=None):
        def orden(cmd, **k):
            self.assertIn('--sin-paginas', cmd)
            if exc:
                raise exc
            if contenido is not None:
                Path(cmd[cmd.index('--fallos') + 1]).write_text(json.dumps(contenido), encoding='utf-8')
            return SimpleNamespace(returncode=1, stdout='', stderr='roto')
        with redirect_stdout(io.StringIO()) as salida:
            return contratos_en_casa.fallos('.', orden), salida.getvalue()

    def test_si_no_se_pueden_correr_no_se_para_la_publicacion_y_se_avisa(self):
        for args in ({'exc': subprocess.TimeoutExpired('x', 1)}, {'exc': OSError()}, {}):
            encontrados, salida = self.correr(**args)
            self.assertEqual(encontrados, [])
            self.assertIn('::warning::', salida)

    def test_devuelve_los_fallos(self):
        self.assertEqual(self.correr([{'test': 't'}])[0], [{'test': 't'}])


class Publicacion(unittest.TestCase):
    def test_amazon_devuelve_a_main_solo_el_libro_cambiado_que_falla(self):
        audit = cargar('audit_contratos', 'scripts/reading-amazon-audit.py')
        import reading_quarantine
        main = {'libros': [{'id': 'isbn-1', 't': 'a'}, {'id': 'isbn-2', 't': 'b'}, {'id': 'isbn-3', 't': 'c'}], 'libro_categorias': []}
        nuevo = {'libros': [{'id': 'isbn-1', 't': 'a2'}, {'id': 'isbn-2', 't': 'b2'}, {'id': 'isbn-3', 't': 'c'}], 'libro_categorias': []}
        guardado, pedido = [], []

        def isolate(data, raiz, previo, por_libro):
            pedido.append(por_libro)
            return 'limpio', []
        with patch.object(catalogue_store, 'exists', lambda p: True), patch.object(catalogue_store, 'load', lambda p: nuevo), \
                patch.object(catalogue_store, 'save', lambda p, d: guardado.append(d)), \
                patch.object(reading_quarantine, 'isolate', isolate), redirect_stdout(io.StringIO()), \
                patch.object(contratos_en_casa, 'libros_que_fallan', lambda t: {'isbn-2': 'tilde', 'isbn-3': 'ya estaba en main'}):
            avisos = audit.contratos_antes_de_pr(Path('.'), main)
        self.assertEqual((pedido, guardado), ([{'isbn-2': 'tilde'}], ['limpio']))
        self.assertEqual(len(avisos), 1)

    def test_los_textos_rechazados_vuelven_a_main_y_los_demas_salen(self):
        textos = cargar('textos_contratos', 'scripts/reading-texts.py')
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            carpeta = tree / 'data/reading-texts'
            carpeta.mkdir(parents=True)

            def git(*a):
                subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *a], cwd=tree, check=True, capture_output=True)
            (carpeta / 'isbn-1.json').write_text('main', encoding='utf-8')
            git('init', '-q')
            git('add', '-A')
            git('commit', '-qm', 'x')
            for i in (1, 2, 3):
                (carpeta / f'isbn-{i}.json').write_text('nuevo', encoding='utf-8')
            with patch.object(contratos_en_casa, 'libros_que_fallan', lambda t: {'isbn-1': 'm', 'isbn-2': 'm', 'isbn-9': 'm'}), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(textos.retirar_textos_rechazados(tree), ['isbn-1', 'isbn-2'])
            self.assertEqual({f.name: f.read_text(encoding='utf-8') for f in carpeta.iterdir()},
                             {'isbn-1.json': 'main', 'isbn-3.json': 'nuevo'})


if __name__ == '__main__':
    unittest.main()
