"""static-regression (postdeploy-deep-audit) partido en trozos: la unión de los trozos es la lista completa (24/12).

En la run 51534340351 el job único pasó de 60 min: 36 min de contratos en serie (17 de 23 repetidos dentro de
release-readiness) y release-readiness entero en 4 CPU. Ahora es una matriz de como mucho 4 trozos; cada trozo
corre su parte de release-readiness (--parte K/4) y su parte de los contratos que release-readiness no ejecuta.
Este test impide que un contrato se pierda al repartir, que corra dos veces o que se pase de 4 trozos.
"""
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows' / 'postdeploy-deep-audit.yml'
PASOS_CONTRATOS = ('Contracts not covered by the PR gate', 'Re-run global static contracts after main integration')
PASO_READINESS = 'Generate consolidated static evidence'

# Lista que corría el job único antes de partirlo (run 51534340351). Quitar una de aquí es quitar una comprobación.
LISTA_COMPLETA = [
    'python scripts/check-orphan-assets.py --exclude-campaign-assets',
    'python scripts/check-responsive-images.py',
    'python scripts/check-professional-resources.py',
    'python scripts/check-global-discoverability.py',
    'python scripts/check-dom-integrity.py',
    'python scripts/check-seo-meta-quality.py',
    'python scripts/check-breadcrumb-parity.py',
    'python scripts/check-heading-structure.py',
    'python scripts/check-jsonld-absolute-urls.py',
    'python scripts/check-social-cards.py --strict',
    'python scripts/check-local-assets.py',
    'python scripts/check-internal-graph.py',
    'python scripts/check-navigation-coverage.py',
    'python scripts/check-asset-versions.py',
    'python scripts/check-secrets.py',
    'python scripts/audit-public-email-exposure.py --strict',
    'python scripts/check-wikidata-sameas.py',
    'python scripts/check-copy-tildes.py',
    'python scripts/check-public-text-encoding.py',
    'python scripts/check-public-html-safety.py',
    'python scripts/check-head-icons.py --check',
    'python tests/test-head-icon-normalizer.py',
    'python scripts/check-interaction-a11y-contracts.py',
    'python scripts/check-public-document-form-contract.py',
    'python scripts/check-hrefs.py',
]


def _normal(cmd):
    return ' '.join(cmd.split())


def _rr():
    spec = importlib.util.spec_from_file_location('release_readiness', ROOT / 'scripts' / 'release-readiness.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ramas(run):
    """{trozo: [comandos]} de un `case "$TROZO" in K) ... ;;` de bash."""
    ramas, actual = {}, None
    for linea in run.splitlines():
        s = linea.strip()
        m = re.fullmatch(r'(\d+)\)', s)
        if m:
            actual = int(m.group(1))
            ramas.setdefault(actual, [])
        elif s == ';;':
            actual = None
        elif s.startswith(('python ', 'node ')):
            if actual is None:
                raise AssertionError(f'comando fuera de un trozo (correría en todos): {s}')
            ramas[actual].append(_normal(s))
    return ramas


class PostdeployTrozos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job = yaml.safe_load(WF.read_text(encoding='utf-8'))['jobs']['static-regression']
        cls.pasos = {p.get('name'): p for p in cls.job['steps']}
        cls.trozos = cls.job['strategy']['matrix']['trozo']
        cls.rr = _rr()

    def test_como_mucho_cuatro_trozos_sin_cortar_al_primer_fallo(self):
        self.assertEqual(self.trozos, list(range(1, len(self.trozos) + 1)))
        self.assertLessEqual(len(self.trozos), 4, 'hay 20 jobs simultáneos para todo')
        self.assertIs(self.job['strategy']['fail-fast'], False)
        # El límite no es la solución: cada trozo debe caber de sobra.
        # 29/12: 90 = esperar la caché y construir en frío (74) + ~15 propios (test_timeout_cubre_espera_cache.py).
        self.assertLessEqual(int(self.job['timeout-minutes']), 90)

    def test_cada_trozo_tiene_su_grupo_de_concurrencia(self):
        # Con un grupo común y queue: max los cuatro trozos irían en fila y volverían a sumar más de 60 min.
        self.assertIn('matrix.trozo', self.job['concurrency']['group'])

    def test_readiness_reparte_la_lista_entera_en_los_trozos(self):
        run = self.pasos[PASO_READINESS]['run']
        self.assertIn(f'--parte ${{{{ matrix.trozo }}}}/{len(self.trozos)}', run)
        self.assertNotIn('--omitir-cubiertos', run)
        self.assertIn('${{ matrix.trozo }}', self.job['steps'][-1]['with']['name'], 'un artefacto por trozo')
        checks = list(self.rr.CHECKS)
        partes = [self.rr.repartir(checks, k, len(self.trozos)) for k in self.trozos]
        union = [c for p in partes for c in p]
        self.assertEqual(sorted(union), sorted(checks), 'cada check de release-readiness en un solo trozo')

    def test_la_union_de_los_trozos_es_la_lista_completa(self):
        por_trozo = {}
        for nombre in PASOS_CONTRATOS:
            for trozo, cmds in _ramas(self.pasos[nombre]['run']).items():
                self.assertIn(trozo, self.trozos, f'{nombre}: trozo {trozo} fuera de la matriz')
                por_trozo.setdefault(trozo, []).extend(cmds)
        contratos = [c for cmds in por_trozo.values() for c in cmds]
        self.assertEqual(len(contratos), len(set(contratos)), 'un contrato en dos trozos corre dos veces')
        readiness = {_normal(c[1]) for c in self.rr.CHECKS}
        repetidos = sorted(set(contratos) & readiness)
        self.assertEqual(repetidos, [], 'ya los corre release-readiness en este mismo run')
        faltan = [c for c in LISTA_COMPLETA if c not in set(contratos) | readiness]
        self.assertEqual(faltan, [], 'comprobaciones que el reparto en trozos dejaría de ejecutar')


if __name__ == '__main__':
    unittest.main()
