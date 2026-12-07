"""Toda instalación con pip en los workflows usa --only-binary :all: (Sonar: sin ella, un sdist ejecuta setup.py).

Antes cada workflow nuevo copiaba la línea sin la opción y SonarCloud tumbaba la PR por seguridad (#1920).
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PIP = re.compile(r'\bpip3? install\b(?P<resto>.*)')


class PipSoloBinariosTest(unittest.TestCase):
    def test_every_workflow_pip_install_is_binary_only(self):
        sin = []
        for wf in sorted([*(RAIZ / '.github' / 'workflows').glob('*.y*ml'), *(RAIZ / '.github' / 'actions').glob('*/action.y*ml')]):
            for n, linea in enumerate(wf.read_text(encoding='utf-8').splitlines(), 1):
                m = PIP.search(linea)
                if m and '--only-binary :all:' not in m.group('resto') and '--upgrade pip' not in linea:
                    sin.append(f'{wf.relative_to(RAIZ).as_posix()}:{n}: {linea.strip()}')
        self.assertEqual(sin, [], 'pip install sin --only-binary :all::\n' + '\n'.join(sin))


if __name__ == '__main__':
    unittest.main()
