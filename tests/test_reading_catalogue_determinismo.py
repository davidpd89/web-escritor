"""El HTML del catálogo no depende de la semilla de hash del proceso.

Carga del 10/12: el filtro «Grupo editorial» del índice de autores tenía «Grupo Anaya» y «GRUPO ANAYA» (mismo slug,
mismo casefold); el orden empataba, decidía el set y cada proceso pintaba un rótulo, así que el --check de
build-reading-catalogue.py salía rojo justo después de escribir. Este test renderiza los filtros en procesos con
semillas distintas y exige el mismo resultado, y que el rótulo elegido sea el que no va en mayúsculas.
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SNIPPET = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location("brc_det", sys.argv[1])
brc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brc)
owners_by_row = [["GRUPO ANAYA"], ["Grupo Anaya"], ["Grupo Anaya", "Planeta"], ["PLANETA"], ["Planeta"]] * 3
rows = []
for owners in owners_by_row:
    extra = ["editorial-" + brc.slugify(o) for o in owners]
    rows.append({"categories": extra, "groups": [], "owners": owners, "dates": ["2020-01-01"], "latest": "2020-01-01",
                 "pairs": [("editorial", v) for v in extra], "genres": []})
data = {"categorias": []}
sys.stdout.write(brc.render_author_filters(data, rows, brc.author_facet_counts(rows)))
'''


def render(seed):
    env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONIOENCODING='utf-8')
    out = subprocess.run([sys.executable, '-c', SNIPPET, str(ROOT / 'scripts/build-reading-catalogue.py')],
                         cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', check=True, timeout=120)
    return out.stdout


class AuthorFiltersDeterminismTests(unittest.TestCase):
    def test_group_labels_do_not_depend_on_hash_seed(self):
        outputs = {render(seed) for seed in (0, 1, 2, 3, 7, 42)}
        self.assertEqual(len(outputs), 1, 'el filtro de grupos cambia con PYTHONHASHSEED')
        html = outputs.pop()
        self.assertIn('<span>Grupo Anaya</span>', html)
        self.assertIn('<span>Planeta</span>', html)
        self.assertNotIn('GRUPO ANAYA', html)
        self.assertNotIn('PLANETA', html)
        self.assertEqual(html.count('id="casilla-editorial=editorial-grupo-anaya"'), 1)


if __name__ == '__main__':
    unittest.main()
