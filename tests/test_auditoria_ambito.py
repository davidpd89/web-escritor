"""ADR 0004: tras el despliegue, muestra de la versión viva; el sitio entero, de noche (08/12/2026).

Las auditorías de producción que recorren todas las páginas públicas crecen con el catálogo (24.000 fichas):
production-parity no terminó ni una vez en 150 runs con 45 min. Este contrato exige que todas pasen por
qa/lib/audit-scope.mjs y que el workflow elija el ámbito por evento.
"""
import re
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RECORREN_EL_SITIO = [
    'qa/production-global-integrity-audit.mjs',
    'qa/production-semantic-parity.mjs',
    'qa/production-metadata-artifacts-audit.mjs',
    'qa/production-asset-parity.mjs',
    'qa/production-jsonld-link-integrity.mjs',
]


class AuditoriaAmbitoTest(unittest.TestCase):
    def test_node(self):
        r = subprocess.run(['node', '--test', 'qa/audit-scope.test.mjs'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', check=False)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    def test_las_auditorias_de_todo_el_sitio_usan_el_ambito(self):
        for ruta in RECORREN_EL_SITIO:
            self.assertIn('scopePages(', (ROOT / ruta).read_text(encoding='utf-8'), ruta)

    def test_ninguna_otra_auditoria_recorre_el_registro_entero_sin_ambito(self):
        """Una auditoría nueva que recorra todas las páginas públicas debe pasar por scopePages."""
        patron = re.compile(r"status===['\"]public['\"]")
        for ruta in sorted((ROOT / 'qa').glob('production-*.mjs')):
            texto = ruta.read_text(encoding='utf-8')
            if patron.search(texto) and 'pool(' in texto and 'sample' not in texto and 'routes' not in texto:
                self.assertIn('scopePages(', texto, ruta.name)

    def test_el_workflow_elige_el_ambito_por_evento(self):
        wf = yaml.safe_load((ROOT / '.github/workflows/postdeploy-deep-audit.yml').read_text(encoding='utf-8'))
        job = wf['jobs']['production-parity']
        self.assertEqual(job['env']['AUDIT_SCOPE'],
                         "${{ github.event_name == 'workflow_run' && 'muestra' || 'completo' }}")
        self.assertIn("workflow_run' && 45", str(job['timeout-minutes']))


if __name__ == '__main__':
    unittest.main()
