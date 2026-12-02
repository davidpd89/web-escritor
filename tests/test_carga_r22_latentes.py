"""Fallos latentes de la carga hallados en la ronda r22 (02/12): rutas por argv, JSONL truncado a mitad de UTF-8."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalogo_amazon as ca  # noqa: E402
import git_estado  # noqa: E402


def git(cwd, *args):
    subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True)


class RutasMasivasTest(unittest.TestCase):
    def test_registrar_quitar_y_en_commit_con_muchas_rutas_y_tildes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, 'init', '-q')
            git(repo, 'config', 'user.email', 'qa@example.invalid'); git(repo, 'config', 'user.name', 'qa')
            rutas = [f'fichas/canción-{i:04d}.html' for i in range(1200)]
            (repo / 'fichas').mkdir()
            for r in rutas:
                (repo / r).write_text('x', encoding='utf-8')
            git_estado.registrar_intencion(repo, rutas)
            git(repo, 'add', '-A'); git(repo, 'commit', '-qm', 'base')
            # más rutas que un lote: en_commit las ve todas aunque vayan en varias llamadas
            self.assertGreater(len(rutas), git_estado.LOTE_ARGV)
            self.assertEqual(set(git_estado.en_commit(repo, 'HEAD', rutas + ['fichas/no-existe.html'])), set(rutas))
            git_estado.quitar_del_indice(repo, rutas[:700])
            indice = subprocess.check_output(['git', 'ls-files', '-z'], cwd=repo).decode('utf-8').split('\0')
            self.assertEqual(len([p for p in indice if p]), 500)

    def test_ningun_script_pasa_listas_de_rutas_por_argv_a_git(self):
        """Clase de fallo: `'--', *rutas` con decenas de miles de fichas da E2BIG. Va por stdin o en lotes
        marcados `# argv-acotado`; las constantes en mayúsculas (pocas rutas fijas) se permiten."""
        malos = []
        for path in sorted((ROOT / 'scripts').glob('*.py')):
            for n, linea in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r"'--', \*[a-z_]", linea) and "'git'" in linea and 'argv-acotado' not in linea:
                    malos.append(f'{path.name}:{n}')
        self.assertEqual(malos, [])

    def test_fichero_cerca_del_limite_de_github_no_se_prepara(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, 'init', '-q')
            (repo / 'data').mkdir()
            (repo / 'data/pequeno.json').write_text('{}', encoding='utf-8')
            with open(repo / 'data/catalogo.json', 'wb') as fh:
                fh.truncate(git_estado.FICHERO_MAXIMO)   # disperso: no ocupa disco
            with self.assertRaises(git_estado.FicheroDemasiadoGrande) as caso:
                git_estado.preparar(repo, ['data/pequeno.json', 'data/catalogo.json'])
            self.assertIn('data/catalogo.json', str(caso.exception))
            self.assertEqual(subprocess.check_output(['git', 'ls-files'], cwd=repo), b'')
            self.assertEqual(git_estado.preparar(repo, ['data/pequeno.json']), ['data/pequeno.json'])


class JsonlTruncadoTest(unittest.TestCase):
    def test_utf8_cortado_y_json_partido_no_tumban_la_lectura(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / 'raw.jsonl'
            raw.write_bytes(b'{"isbn13": "9788400000001", "titulo": "Espa\xc3\xb1a"}\n\n'
                            b'{"isbn13": "9788400000002", "titulo": "Espa\xc3\n'
                            b'{"isbn13": "97884\n'
                            b'{"isbn13": "9788400000003"}\n')
            salida = list(ca.lineas_jsonl(raw))
            self.assertEqual([n for n, _ in salida], [1, 3, 4, 5])
            self.assertEqual(salida[0][1]['titulo'], 'España')
            self.assertIs(salida[1][1], ca.ILEGIBLE)
            self.assertIs(salida[2][1], ca.ILEGIBLE)
            self.assertEqual(salida[3][1]['isbn13'], '9788400000003')


if __name__ == '__main__':
    unittest.main()
