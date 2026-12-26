#!/usr/bin/env python3
"""Presupuesto preventivo del índice Pagefind publicado.

El peso total crece con el catálogo: un tope fijo (32 MiB) tumbó la carga 46213001952 el 29/11 con 34,1 MB de un
índice sano. Lo que delata un índice inflado (páginas enteras o menús indexados) es el peso por página, así que el
presupuesto se mide en bytes por página indexada (`page_count` de pagefind-entry.json). Referencia de main el 29/11:
32 194 557 bytes / 14 578 páginas ≈ 2,2 KB por página.

26/12: con sinopsis, texto propio y reseñas en las fichas, el índice sano pesa 130 178 365 bytes / 31 456 páginas ≈ 4,1 KB
por página (4,2 con las 9.025 fichas de #3223) y el tope de 4 KB dejó en rojo main y la PR de textos. Tope: 6 KB.
"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'pagefind'
MAX_POR_PAGINA = 6 * 1024
MAX_ENTRY = 512 * 1024


def paginas_indexadas():
    entrada = json.loads((INDEX / 'pagefind-entry.json').read_text(encoding='utf-8'))
    return sum(int(idioma.get('page_count') or 0) for idioma in entrada.get('languages', {}).values())


class PagefindArtifactBudget(unittest.TestCase):
    def test_index_has_bounded_disk_size(self):
        self.assertTrue(INDEX.is_dir(), 'pagefind/: falta el directorio del índice generado')
        files = [p for p in INDEX.rglob('*') if p.is_file()]
        self.assertTrue(files, 'pagefind/: el índice no contiene archivos')
        total = sum(p.stat().st_size for p in files)
        paginas = paginas_indexadas()
        self.assertGreater(paginas, 0, 'pagefind/pagefind-entry.json: el índice no tiene páginas')
        self.assertLessEqual(
            total, MAX_POR_PAGINA * paginas,
            f'pagefind/: peso total {total} bytes para {paginas} páginas ({total // paginas} bytes por página); '
            f'presupuesto {MAX_POR_PAGINA} bytes por página',
        )

    def test_entry_module_has_bounded_size(self):
        entry = INDEX / 'pagefind.js'
        self.assertTrue(entry.is_file(), 'pagefind/pagefind.js: falta el módulo de búsqueda')
        size = entry.stat().st_size
        self.assertLessEqual(
            size, MAX_ENTRY,
            f'pagefind/pagefind.js: {size} bytes; presupuesto {MAX_ENTRY} bytes',
        )


if __name__ == '__main__':
    unittest.main()
