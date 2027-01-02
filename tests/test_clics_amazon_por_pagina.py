"""Clics a Amazon por página: solo cuenta los que traen la página donde se pulsó."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import clics_amazon_por_pagina as c


class ClicsPorPagina(unittest.TestCase):
    def pedir(self, url, token):
        if '/stats/hits/7?' in url:
            segunda = 'offset=2' in url
            return {'more': not segunda, 'refs': [{'name': '/recomendaciones/libros/a', 'count': 1}] if segunda else [
                {'name': '/recomendaciones/libros/a', 'count': 3}, {'name': 'Google', 'count': 9}]}
        if 'exclude_paths=1' in url:
            return {'more': False, 'hits': [{'path': 'comprar-amazon', 'path_id': 7, 'event': True, 'count': 13}]}
        return {'more': True, 'hits': [{'path': '/', 'path_id': 1, 'event': False, 'count': 50},
                                       {'path': 'article-header_menu_click', 'path_id': 2, 'event': True, 'count': 5}]}

    def test_suma_por_pagina_y_separa_los_referentes_ajenos(self):
        datos, total, con_pagina = c.leer(dt.date(2027, 1, 3), dt.date(2027, 1, 9), 't', self.pedir, lambda s: None)
        self.assertEqual({k: dict(x) for k, x in datos.items()}, {'/recomendaciones/libros/a/': {'comprar-amazon': 4}})
        self.assertEqual((total, con_pagina), (13, 4))


if __name__ == '__main__':
    unittest.main()
