"""Todo job que construye el dist público materializa Pagefind antes (04/12).

Pagefind salió de git en #1778 y el contrato del dist exige pagefind/pagefind-ui.js. Tres jobs quedaron sin
construirlo (guion 2/2, sitewide-console-errors) y solo cayeron cuando una PR tocó sus rutas. Este test lo mira para
todos los workflows a la vez, incluidos los que llaman a build-public-dist desde un script de qa/.

Segunda clase (05/12): production-focus-contract sirve la rama en local y ejecuta test-production-pagefind-retry.mjs,
que lanza production-pagefind-search.mjs y carga /pagefind/; materializaba sin Pagefind y cada PR salía roja con
«deployed pagefind.js missing». El consumo es indirecto: se sigue el cierre transitivo, no una lista de nombres.
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LLAMADA = re.compile(r"""(?:python3?\s+|['"])scripts/build-public-dist\.py""")
# Solo cuenta construir el dist, no comprobar la lista de exclusiones ni compilarlo.
SIN_DIST = ('--check-assetsignore', 'py_compile')
CARGA_INDICE = re.compile(r"pagefind/pagefind\.js|['\"]/pagefind/")
CONSTRUYE = re.compile(r'build-pagefind-index|pagefind\s+--site')


def consumidores():
    """Scripts que cargan el índice, más los que lanzan a alguno de ellos (cierre transitivo)."""
    candidatos = {p.relative_to(ROOT).as_posix(): p.read_text(encoding='utf-8', errors='ignore')
                  for carpeta in ('qa', 'scripts', 'tests/mejoras-web')
                  for p in (ROOT / carpeta).rglob('*') if p.suffix in ('.mjs', '.js', '.sh')}
    hallados = {r for r, t in candidatos.items() if CARGA_INDICE.search(t)}
    while True:
        nuevos = {r for r, t in candidatos.items() if r not in hallados and any(h in t for h in hallados)}
        if not nuevos:
            return hallados
        hallados |= nuevos


def _usados_sin_pagefind(job, consumen):
    """Scripts que consumen el índice en un job que materializa sin pagefind: true (vacío si está bien)."""
    pasos = job.get('steps') or []
    texto = '\n'.join(str(p.get('run', '')) for p in pasos)
    usados = sorted(c for c in consumen if c in texto)
    materializa = [p for p in pasos if str(p.get('uses', '')).endswith('actions/materializar')]
    if not usados or not materializa or CONSTRUYE.search(texto):
        return []   # sin consumo, contra producción (no materializa) o construye el índice él mismo
    if any(str((p.get('with') or {}).get('pagefind', '')).lower() == 'true' for p in materializa):
        return []
    return usados


def jobs_sin_pagefind(consumen):
    fallos = []
    for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
        datos = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        for nombre, job in (datos.get('jobs') or {}).items():
            usados = _usados_sin_pagefind(job, consumen)
            if usados:
                fallos.append(f'{f.name}:{nombre} -> {usados}')
    return fallos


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


class PagefindConsumidoLocal(unittest.TestCase):
    def test_hay_consumidores_indirectos(self):
        c = consumidores()
        self.assertIn('qa/production-pagefind-search.mjs', c)
        self.assertIn('qa/test-production-pagefind-retry.mjs', c)   # lo lanza, no lo nombra en /pagefind/

    def test_los_jobs_locales_que_usan_pagefind_lo_materializan(self):
        self.assertEqual(jobs_sin_pagefind(consumidores()), [],
                         "añadir `with: pagefind: 'true'` al paso materializar")


if __name__ == '__main__':
    unittest.main()
