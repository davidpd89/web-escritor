"""scripts/antes_de_push.py: una sola orden que repite lo que los trabajadores olvidaban (rebase, builders, Sonar S8707)."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('antes_de_push', ROOT / 'scripts' / 'antes_de_push.py')
adp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adp)


def repo(tmp: Path) -> Path:
    for orden in (['init', '-q'], ['config', 'user.email', 'a@b'], ['config', 'user.name', 'a'],
                  ['commit', '-q', '--allow-empty', '-m', 'x']):
        subprocess.run(['git', *orden], cwd=tmp, check=True, capture_output=True)
    subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', 'HEAD'], cwd=tmp, check=True)
    return tmp


class RutasLibres(unittest.TestCase):
    def comprobar(self, nombre, texto):
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t)
            (raiz / nombre).parent.mkdir(parents=True, exist_ok=True)
            (raiz / nombre).write_text(texto, encoding='utf-8')
            return adp.rutas_libres_por_cli([nombre], raiz)

    def test_opcion_de_salida_sin_acotar_falla(self):
        self.assertEqual(self.comprobar('scripts/x.py', "ap.add_argument('--out')\nopen(a.out, 'w')\n"), ['scripts/x.py'])

    def test_con_basename_o_marca_pasa(self):
        self.assertEqual(self.comprobar('qa/x.py', "ap.add_argument('--json')\nos.path.basename(a.json)\n"), [])
        self.assertEqual(self.comprobar('qa/x.py', "ap.add_argument('--out')  # sonar-ok: temporal\n"), [])

    def test_opcion_de_datos_de_entrada_sin_acotar_falla(self):
        # 24/12: --datos/--desde-datos de consumo_actions.py pasaron la puerta y Sonar tumbó #2848.
        self.assertEqual(self.comprobar('scripts/x.py', "ap.add_argument('--desde-datos')\nopen(a.desde_datos)\n"),
                         ['scripts/x.py'])

    def test_sin_opcion_de_ruta_pasa(self):
        self.assertEqual(self.comprobar('scripts/x.py', "ap.add_argument('--puerto')\n"), [])

    def test_mjs_que_escribe_desde_argv_sin_acotar_falla(self):
        self.assertEqual(self.comprobar('qa/x.mjs', "const o = process.argv[2]; fs.writeFileSync(o, 'x');\n"), ['qa/x.mjs'])
        self.assertEqual(self.comprobar('qa/x.mjs', "const o = path.basename(process.argv[2]); fs.writeFileSync(o, 'x');\n"), [])

    def test_otras_carpetas_se_ignoran(self):
        self.assertEqual(self.comprobar('tests/x.py', "ap.add_argument('--out')\n"), [])


class Marca(unittest.TestCase):
    def test_pasa_una_vez_y_se_repite_tras_un_rebase(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as fuera:
            r = repo(Path(t))
            marca = Path(fuera) / 'marca.json'
            self.assertFalse(adp.ya_paso(r, marca))
            marca.write_text(json.dumps(adp.marca_actual(r)), encoding='utf-8')
            self.assertTrue(adp.ya_paso(r, marca))
            # «rebase»: cambia el commit (misma base) o cambia main (mismo commit): hay que repetir
            subprocess.run(['git', 'commit', '-q', '--allow-empty', '-m', 'y'], cwd=r, check=True, capture_output=True)
            self.assertFalse(adp.ya_paso(r, marca))
            marca.write_text(json.dumps(adp.marca_actual(r)), encoding='utf-8')
            subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', 'HEAD'], cwd=r, check=True)
            self.assertFalse(adp.ya_paso(r, marca))

    def test_arbol_sucio_no_cuenta(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as fuera:
            r = repo(Path(t))
            marca = Path(fuera) / 'marca.json'
            (r / 'nuevo.txt').write_text('x')
            marca.write_text(json.dumps({**adp.marca_actual(r), 'limpio': True}), encoding='utf-8')
            self.assertFalse(adp.ya_paso(r, marca))


class Principal(unittest.TestCase):
    def test_un_fallo_devuelve_1_y_no_anota_marca(self):
        with tempfile.TemporaryDirectory() as t:
            marca = Path(t) / 'm.json'
            with mock.patch.object(adp, 'MARCA', marca), mock.patch.object(adp, 'cambiados', return_value=['a.html']), \
                    mock.patch.object(adp, '_correr', return_value=('x', 1, 0.0, 'roto')):
                self.assertEqual(adp.main([]), 1)
            self.assertFalse(marca.exists())

    def test_todo_ok_anota_la_marca_y_corre_builders_si_toca_html(self):
        with tempfile.TemporaryDirectory() as t:
            marca = Path(t) / 'm.json'
            llamadas = []

            def falso(orden, cwd=adp.RAIZ):
                llamadas.append(orden)
                return ('x', 0, 0.0, '')
            with mock.patch.object(adp, 'MARCA', marca), mock.patch.object(adp, 'cambiados', return_value=['a.html']), \
                    mock.patch.object(adp, '_correr', side_effect=falso):
                self.assertEqual(adp.main([]), 0)
            self.assertTrue(marca.exists())
            self.assertIn(('scripts/build-feed.py', '--check'), llamadas)

    def test_sin_html_ni_data_no_corre_builders(self):
        llamadas = []
        with tempfile.TemporaryDirectory() as t, mock.patch.object(adp, 'MARCA', Path(t) / 'm.json'), \
                mock.patch.object(adp, 'cambiados', return_value=['docs/a.md']), \
                mock.patch.object(adp, '_correr', side_effect=lambda o, cwd=adp.RAIZ: (llamadas.append(o), ('x', 0, 0.0, ''))[1]):
            self.assertEqual(adp.main([]), 0)
        self.assertNotIn(('scripts/build-feed.py', '--check'), llamadas)


class Gancho(unittest.TestCase):
    def test_el_gancho_instalable_llama_a_antes_de_push(self):
        spec2 = importlib.util.spec_from_file_location('puerta_previa', ROOT / 'scripts' / 'puerta_previa.py')
        pp = importlib.util.module_from_spec(spec2)
        sys.path.insert(0, str(ROOT / 'scripts'))
        spec2.loader.exec_module(pp)
        self.assertIn('antes_de_push.py', pp.GANCHO)
        self.assertIn('<<<<<<<', pp.GANCHO)


if __name__ == '__main__':
    unittest.main()
