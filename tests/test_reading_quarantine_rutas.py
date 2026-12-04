"""drop_retired_pages solo toca rutas relativas dentro del árbol (Sonar S6350, 03/12)."""
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_quarantine as q  # noqa: E402


class RutasRetiradas(unittest.TestCase):
    def test_solo_rutas_dentro_del_arbol_llegan_a_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp) / 'repo'
            fuera = Path(tmp) / 'fuera.html'
            fuera.write_text('x', encoding='utf-8')
            buena = raiz / 'recomendaciones/libros/a/index.html'
            buena.parent.mkdir(parents=True)
            buena.write_text('x', encoding='utf-8')
            rutas = ['recomendaciones/libros/a/index.html', '../fuera.html', '--force', str(fuera)]
            with unittest.mock.patch.object(q, 'retired_pages', return_value=rutas), \
                    unittest.mock.patch.object(q.subprocess, 'run') as run:
                quitadas = q.drop_retired_pages({}, raiz)
            self.assertEqual(quitadas, ['recomendaciones/libros/a/index.html'])
            self.assertEqual(run.call_args.kwargs['input'], b'recomendaciones/libros/a/index.html')
            self.assertNotIn('recomendaciones/libros/a/index.html', run.call_args[0][0])
            self.assertFalse(buena.exists())
            self.assertTrue(fuera.exists())


    def test_git_rm_real_por_stdin(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=raiz, check=True)
            pag = raiz / 'recomendaciones/libros/con espacio/index.html'
            pag.parent.mkdir(parents=True)
            pag.write_text('x', encoding='utf-8')
            subprocess.run(['git', 'add', '.'], cwd=raiz, check=True)
            with unittest.mock.patch.object(q, 'retired_pages', return_value=['recomendaciones/libros/con espacio/index.html']):
                q.drop_retired_pages({}, raiz)
            indice = subprocess.run(['git', 'ls-files'], cwd=raiz, capture_output=True, text=True).stdout
            self.assertEqual(indice, '')


class CatalogoFuera(unittest.TestCase):
    def test_load_rechaza_rutas_fuera_del_repo_y_temporales(self):
        import reading_catalogue_store as store
        with self.assertRaises(ValueError):
            store.load(Path(ROOT.anchor) / 'Windows' / 'win.ini' if sys.platform == 'win32' else '/etc/passwd')

    def test_load_acepta_temporales(self):
        import json
        import reading_catalogue_store as store
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'c.json'
            f.write_text(json.dumps({'libros': []}), encoding='utf-8')
            self.assertEqual(store.load(f), {'libros': []})


if __name__ == '__main__':
    unittest.main()
