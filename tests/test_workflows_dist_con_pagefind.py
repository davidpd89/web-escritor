"""Todo job que construye el dist público necesita pagefind/, que ya no se versiona (#1778).

El 05/12 static-regression (postdeploy-deep-audit) construía el dist sin Pagefind: build-public-dist fallaba por
pagefind/pagefind-ui.js y release-readiness bloqueaba main y todas las PR. Este guardián cubre la clase: cualquier
job que llame a build-public-dist, release-readiness o al smoke SEO debe materializar Pagefind antes.
"""
import re
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONSTRUYE_DIST = re.compile(r'build-public-dist|release-readiness|test-seo-discoverability-smoke|SITEWIDE_DIST')
DEJA_PAGEFIND = re.compile(r"pagefind: ['\"]?true|build-pagefind-index|construir-como-despliegue")

SIN_PAGEFIND = """jobs:
  a:
    steps:
      - run: python scripts/release-readiness.py
"""
CON_PAGEFIND = """jobs:
  a:
    steps:
      - uses: ./.github/actions/materializar
        with:
          pagefind: 'true'
      - run: python scripts/release-readiness.py
"""


def jobs_sin_pagefind(workflows):
    faltan = []
    for wf in workflows:
        datos = yaml.safe_load(wf.read_text(encoding='utf-8')) or {}
        for nombre, job in (datos.get('jobs') or {}).items():
            pasos = yaml.safe_dump(job.get('steps', []), allow_unicode=True)
            if CONSTRUYE_DIST.search(pasos) and not DEJA_PAGEFIND.search(pasos):
                faltan.append(f'{wf.name} :: {nombre}')
    return faltan


class DistConPagefindTest(unittest.TestCase):
    def test_todo_job_que_construye_el_dist_materializa_pagefind(self):
        workflows = sorted((ROOT / '.github/workflows').glob('*.yml'))
        self.assertEqual(jobs_sin_pagefind(workflows), [])

    def test_detecta_el_caso_del_05_12(self):
        with tempfile.TemporaryDirectory() as tmp:
            wf = Path(tmp) / 'x.yml'
            wf.write_text(SIN_PAGEFIND, encoding='utf-8')
            self.assertEqual(jobs_sin_pagefind([wf]), ['x.yml :: a'])
            wf.write_text(CON_PAGEFIND, encoding='utf-8')
            self.assertEqual(jobs_sin_pagefind([wf]), [])


if __name__ == '__main__':
    unittest.main()
