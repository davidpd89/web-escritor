"""Paginador del catálogo con saltos rastreables cada 10 páginas (ronda GPT UX r4, P1, 09/12/2026).

Con solo Anterior/Siguiente y la ventana 1 … n-1 n n+1 … N, una página intermedia de un catálogo de 215 páginas
quedaba a decenas de clics: los buscadores y el lector no llegaban."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_pager_jumps', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def depth(pages):
    """Clics mínimos desde la página 1 hasta cada página siguiendo los enlaces del paginador."""
    seen, frontier, level = {1: 0}, [1], 0
    while frontier:
        level += 1
        nxt = []
        for page in frontier:
            html = builder.catalogue_pager(page, pages)
            for href in re.findall(r'href="([^"]+)"', html):
                m = re.search(r'/pagina/(\d+)/', href)
                target = int(m.group(1)) if m else 1
                if target not in seen:
                    seen[target] = level
                    nxt.append(target)
        frontier = nxt
    return seen


class PagerJumps(unittest.TestCase):
    def test_jumps_every_ten_without_repeating_the_window(self):
        self.assertEqual(builder.pager_jumps(1, 45), [10, 20, 30, 40])
        self.assertEqual(builder.pager_jumps(20, 45), [10, 30, 40])  # 20 ya está en la ventana
        self.assertEqual(builder.pager_jumps(1, 9), [])

    def test_step_grows_so_the_row_stays_short(self):
        for pages in (215, 251, 600, 2000):
            jumps = builder.pager_jumps(1, pages)
            self.assertLessEqual(len(jumps), builder.PAGER_MAX_JUMPS, pages)
            self.assertTrue(all(j % 10 == 0 for j in jumps), pages)

    def test_every_page_is_a_few_clicks_away(self):
        reach = depth(215)
        self.assertEqual(len(reach), 215)
        self.assertLessEqual(max(reach.values()), 8)

    def test_html_links_are_crawlable_and_outside_the_numbered_window(self):
        html = builder.catalogue_pager(1, 30)
        ranges = re.search(r'<details class="catalogue-pagination__ranges"><summary>Ir a otra página</summary><span>(.*?)</span></details>', html).group(1)
        self.assertIn('href="/recomendaciones/pagina/10/"', ranges)
        self.assertIn('href="/recomendaciones/pagina/20/"', ranges)
        self.assertNotIn('data-catalogue-page', ranges)  # el JS no los cuenta como páginas del paginador
        self.assertNotIn('catalogue-pagination__ranges', builder.catalogue_pager(1, 5))
        self.assertIn('href="/autores/pagina/10/"', builder.catalogue_pager(1, 30, '/autores/'))


if __name__ == '__main__':
    unittest.main()
