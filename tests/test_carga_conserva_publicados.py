"""Conservar, no bloquear (03/12): un libro publicado que la ingesta pierde vuelve como estaba y la carga sigue.

La puerta de desaparición masiva tumbaba la carga entera por un fallo de datos. Ahora la carga devuelve los libros
publicados desaparecidos antes de la cuarentena y la puerta solo para lo que no pasa por la carga."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = cargar('check_catalogue_shrink_conserva', 'check-catalogue-shrink.py')
refresh = cargar('refresh_reading_conserva', 'refresh-reading-catalogue.py')


def libros(n, start=0, estado='publicado'):
    return [{'id': f'lib-{i}', 'estado': estado, 'isbn13': f'978{i:010d}', 'titulo': f'T{i}'} for i in range(start, start + n)]


class Restaurar(unittest.TestCase):
    def test_devuelve_solo_los_desaparecidos_publicados(self):
        base = {'libros': libros(500) + libros(3, 900, 'borrador')}
        head = {'libros': [b for b in base['libros'] if b['id'] not in {'lib-7', 'lib-8', 'lib-900'}]}
        head['libros'].append({'id': 'lib-1-b', 'estado': 'publicado', 'isbn13': '9780000000001'})
        head['libros'] = [b for b in head['libros'] if b['id'] != 'lib-1']  # renombrado: conserva el isbn13
        devueltos = guard.restore(base, head)
        self.assertEqual(devueltos, ['lib-7', 'lib-8'])
        self.assertEqual(guard.verdict(base, head), [])
        self.assertNotIn('lib-900', {b['id'] for b in head['libros']})  # un borrador no se resucita

    def test_perdida_total_se_devuelve_entera(self):
        base = {'libros': libros(2000)}
        head = {'libros': []}
        self.assertEqual(len(guard.restore(base, head)), 2000)
        self.assertEqual(guard.verdict(base, head), [])

    def test_lo_devuelto_es_una_copia(self):
        base = {'libros': libros(1)}
        head = {'libros': []}
        guard.restore(base, head)
        head['libros'][0]['titulo'] = 'otro'
        self.assertEqual(base['libros'][0]['titulo'], 'T0')


class ConservarEnLaCarga(unittest.TestCase):
    def test_la_carga_devuelve_lo_que_la_ingesta_pierde(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'data/reading-catalogue.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': libros(300)}), encoding='utf-8')
            git = ['git', '-C', tmp, '-c', 'user.name=t', '-c', 'user.email=t@t']
            subprocess.run([*git, 'init', '-q'], check=True)
            subprocess.run([*git, 'add', '-A'], check=True)
            subprocess.run([*git, 'commit', '-qm', 'base'], check=True)
            path.write_text(json.dumps({'libros': libros(250) + libros(1, 1000)}), encoding='utf-8')  # pierde 50
            report = {'stats': {}}
            devueltos = refresh.conservar_publicados(report, root)
            self.assertEqual(len(devueltos), 50)
            self.assertEqual(report['stats']['conservados'], 50)
            ids = {b['id'] for b in json.loads(path.read_text(encoding='utf-8'))['libros']}
            self.assertEqual(len(ids), 301)

    def test_sin_perdidas_no_toca_el_fichero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'data/reading-catalogue.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': libros(5)}), encoding='utf-8')
            git = ['git', '-C', tmp, '-c', 'user.name=t', '-c', 'user.email=t@t']
            subprocess.run([*git, 'init', '-q'], check=True)
            subprocess.run([*git, 'add', '-A'], check=True)
            subprocess.run([*git, 'commit', '-qm', 'base'], check=True)
            antes = path.read_bytes()
            self.assertEqual(refresh.conservar_publicados({'stats': {}}, root), [])
            self.assertEqual(path.read_bytes(), antes)

    def test_con_el_catalogo_troceado_tambien_conserva(self):
        """#1702: el catálogo va en trozos; con is_file() sobre data/reading-catalogue.json la guarda no actuaba."""
        store = refresh.catalogue_store
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'data/reading-catalogue.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': libros(300)}), encoding='utf-8')
            store.convert(path)
            self.assertFalse(path.is_file())
            git = ['git', '-C', tmp, '-c', 'user.name=t', '-c', 'user.email=t@t']
            subprocess.run([*git, 'init', '-q'], check=True)
            subprocess.run([*git, 'add', '-A'], check=True)
            subprocess.run([*git, 'commit', '-qm', 'base'], check=True)
            store.save(path, {'libros': libros(250) + libros(1, 1000)})
            self.assertEqual(len(refresh.conservar_publicados({'stats': {}}, root)), 50)
            self.assertFalse(path.is_file(), 'sigue troceado')
            self.assertEqual(len(store.load(path)['libros']), 301)


if __name__ == '__main__':
    unittest.main()
