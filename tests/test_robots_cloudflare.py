"""El deep audit compara el robots.txt de producción sin el bloque que antepone Cloudflare (06/12, #1825)."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'sin node')
class RobotsCloudflareTest(unittest.TestCase):
    def test_node(self):
        r = subprocess.run(['node', '--test', 'qa/robots-cloudflare.test.mjs'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', check=False)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    def test_el_audit_usa_el_filtro(self):
        audit = (ROOT / 'qa/production-global-integrity-audit.mjs').read_text(encoding='utf-8')
        self.assertIn('sinBloqueCloudflare(r.body)', audit)


if __name__ == '__main__':
    unittest.main()
