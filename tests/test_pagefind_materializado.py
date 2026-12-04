"""Todo job que construye el dist público materializa Pagefind antes (04/12).

Pagefind salió de git en #1778 y el contrato del dist exige pagefind/pagefind-ui.js. Tres jobs quedaron sin
construirlo (guion 2/2, sitewide-console-errors) y solo cayeron cuando una PR tocó sus rutas. Este test lo mira para
todos los workflows a la vez, incluidos los que llaman a build-public-dist desde un script de qa/.
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LLAMADA = re.compile(r"""(?:python3?\s+|['"])scripts/build-public-dist\.py""")
# Solo cuenta construir el dist, no comprobar la lista de exclusiones ni compilarlo.
SIN_DIST = ('--check-assetsignore', 'py_compile')


def scripts_que_construyen():
    return {p.relative_to(ROOT).as_posix() for d in ('qa', 'scripts') for p in (ROOT / d).glob('*')
            if p.suffix in ('.mjs', '.js', '.sh') and LLAMADA.search(p.read_text(encoding='utf-8', errors='ignore'))}


def construye(run, scripts):
    lineas = [l for l in run.splitlines() if not any(s in l for s in SIN_DIST)]
    return any(LLAMADA.search(l) or any(s in l for s in scripts) for l in lineas)


def materializa_pagefind(paso):
    usa = paso.get('uses', '')
    if usa == './.github/actions/construir-como-despliegue':
        return True
    return usa == './.github/actions/materializar' and str((paso.get('with') or {}).get('pagefind', '')) not in ('', 'false')


class PagefindMaterializado(unittest.TestCase):
    def test_cada_job_que_construye_el_dist_tiene_pagefind_antes(self):
        scripts = scripts_que_construyen()
        self.assertIn('qa/sitewide-console-errors-browser.mjs', scripts)
        faltan = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for nombre, job in (yaml.safe_load(wf.read_text(encoding='utf-8')).get('jobs') or {}).items():
                listo = False
                for paso in job.get('steps') or []:
                    listo = listo or materializa_pagefind(paso)
                    if not listo and construye(str(paso.get('run', '')), scripts):
                        faltan.append(f'{wf.name}:{nombre}:{paso.get("name")}')
                        break
        self.assertEqual(faltan, [])


if __name__ == '__main__':
    unittest.main()
