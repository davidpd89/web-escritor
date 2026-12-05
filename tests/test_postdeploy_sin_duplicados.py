"""static-regression (postdeploy-deep-audit) no repite en la PR lo que ya corre la puerta (05/12).

En pull_request, «Re-run global static contracts» y release-readiness se saltan porque content-index-check y
required-merge-gate (obligatorios) ya ejecutan esos comandos: eran 43 de los 44 min del job. Si alguien añade un
contrato a ese paso que no corre en la puerta, la PR dejaría de comprobarlo: este test lo impide.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows'


def _paso(texto, nombre):
    """Bloque YAML (texto) del paso con ese nombre, hasta el siguiente «- name:»."""
    m = re.search(r'- name: ' + re.escape(nombre) + r'\n(.*?)(?=\n      - name: |\n  \S|\Z)', texto, re.S)
    if not m:
        raise AssertionError(f'falta el paso «{nombre}»')
    return m.group(1)


def _normal(cmd):
    return ' '.join(cmd.split())


class PostdeploySinDuplicados(unittest.TestCase):
    def setUp(self):
        self.postdeploy = (WF / 'postdeploy-deep-audit.yml').read_text(encoding='utf-8')

    def test_pasos_caros_solo_fuera_de_pr(self):
        for nombre in ('Re-run global static contracts after main integration', 'Generate consolidated static evidence'):
            self.assertIn("github.event_name != 'pull_request'", _paso(self.postdeploy, nombre), nombre)

    def test_cada_contrato_saltado_corre_en_la_puerta(self):
        gate = (WF / 'required-merge-gate.yml').read_text(encoding='utf-8')
        indices = (WF / 'content-index-check.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/release-readiness.py', gate, 'la puerta debe generar release-readiness')
        rr = (ROOT / 'scripts' / 'release-readiness.py').read_text(encoding='utf-8')
        cubiertos = {_normal(c) for c in re.findall(r'"((?:python|node) [^"]+)"', rr)}
        cubiertos |= {_normal(l) for t in (gate, indices) for l in t.splitlines()
                      if l.strip().startswith(('python ', 'node ', 'run: python ', 'run: node '))}
        cubiertos = {c.removeprefix('run: ') for c in cubiertos}
        bloque = _paso(self.postdeploy, 'Re-run global static contracts after main integration')
        comandos = [_normal(l) for l in bloque.splitlines() if l.strip().startswith(('python ', 'node '))]
        self.assertGreater(len(comandos), 5)
        faltan = [c for c in comandos if c not in cubiertos]
        self.assertEqual(faltan, [], 'contratos que la PR dejaría de comprobar: muévelos a «Contracts not covered '
                                     'by the PR gate» o añádelos a la puerta')


if __name__ == '__main__':
    unittest.main()
