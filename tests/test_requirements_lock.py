"""Cada entorno Python es un par scripts/requirements*.in → .txt compilado con hashes (CI-025, 06/12).

El .in lleva las dependencias directas; el .txt es la salida de `uv pip compile --universal --generate-hashes`
y no se edita a mano. Es el emparejamiento que reconoce el PipCompileFileMatcher de Dependabot: antes el lock se
llamaba requirements.lock, Dependabot solo tocaba requirements.txt y el lock quedaba desfasado (#1882).
La puerta lo ejecuta en segundos antes de los jobs pesados (solo con scripts/ en el checkout).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
GITHUB = ROOT / '.github'
INSTALA = re.compile(r'pip install\b[^\n]*?(?:-r|--requirement)\s+"?[^\s"]*?(requirements[\w-]*\.(?:in|txt|lock))')


def fijadas(texto):
    return {m.group(1).lower().replace('_', '-'): m.group(2)
            for m in re.finditer(r'^([A-Za-z0-9_.-]+)==([^\s;\\]+)', texto, re.M)}


def pares():
    return sorted(SCRIPTS.glob('requirements*.in'))


class RequirementsLockTest(unittest.TestCase):
    def test_hay_pares(self):
        self.assertIn(SCRIPTS / 'requirements.in', pares())
        self.assertEqual(sorted(SCRIPTS.glob('requirements*.lock')), [], 'los locks son .txt emparejados con su .in')
        for txt in SCRIPTS.glob('requirements*.txt'):
            self.assertTrue(txt.with_suffix('.in').exists(), f'{txt.name} sin {txt.stem}.in: el .txt es salida compilada')

    def test_cada_lock_al_dia_con_su_manifiesto(self):
        for entrada in pares():
            lock = entrada.with_suffix('.txt')
            with self.subTest(entrada.name):
                comando = f'uv pip compile --universal --generate-hashes --python-version 3.12 {entrada.name} -o {lock.name}'
                lock_texto = lock.read_text(encoding='utf-8')
                self.assertIn(comando, lock_texto.split('\n', 3)[1], f'regenera {lock.name}: {comando} (desde scripts/)')
                directas, fijas = fijadas(entrada.read_text(encoding='utf-8')), fijadas(lock_texto)
                self.assertTrue(directas, f'{entrada.name} sin dependencias fijadas')
                for nombre, version in directas.items():
                    self.assertEqual(fijas.get(nombre), version, f'{nombre}: regenera {lock.name} ({comando})')
                # Un bloque por requisito (línea que empieza por nombre==): un marcador como
                # «; sys_platform == 'win32'» (colorama, que pide pytest en Windows) también lleva «==».
                bloques = re.split(r'(?m)^(?=[A-Za-z0-9_.-]+==)', lock_texto)[1:]
                self.assertTrue(bloques and all('--hash=sha256:' in b for b in bloques), f'{lock.name} sin hashes')

    @unittest.skipUnless(GITHUB.is_dir(), 'checkout parcial de la puerta: solo scripts/')
    def test_workflows_instalan_el_lock_con_hashes(self):
        vistos = set()
        for f in sorted(GITHUB.rglob('*.yml')):
            for linea in f.read_text(encoding='utf-8').splitlines():
                m = INSTALA.search(linea)
                if not m:
                    continue
                vistos.add(m.group(1))
                donde = f'{f.relative_to(ROOT).as_posix()}: {linea.strip()}'
                self.assertTrue(m.group(1).endswith('.txt'), f'instala un manifiesto o lock viejo, no el .txt: {donde}')
                self.assertIn('--require-hashes', linea, f'instala sin --require-hashes: {donde}')
        self.assertIn('requirements.txt', vistos)

    @unittest.skipUnless(GITHUB.is_dir(), 'checkout parcial de la puerta: solo scripts/')
    def test_ningun_workflow_usa_un_python_anterior_al_del_lock(self):
        # 02/01: el simulador de crecimiento seguía en 3.11 y numpy 2.6.0 ya no se publica para esa versión.
        viejos = [f'{f.relative_to(ROOT).as_posix()}: {v}' for f in sorted(GITHUB.rglob('*.yml'))
                  for v in re.findall(r'python-version:\s*[\'"]?(\d+\.\d+)', f.read_text(encoding='utf-8'))
                  if tuple(map(int, v.split('.'))) < (3, 12)]
        self.assertEqual(viejos, [], 'los requisitos se compilan para Python 3.12')

    @unittest.skipUnless(GITHUB.is_dir(), 'checkout parcial de la puerta: solo scripts/')
    def test_dependabot_mira_scripts(self):
        self.assertRegex((GITHUB / 'dependabot.yml').read_text(encoding='utf-8'),
                         r'package-ecosystem: "pip"\s+directory: "/scripts"')


if __name__ == '__main__':
    unittest.main()
