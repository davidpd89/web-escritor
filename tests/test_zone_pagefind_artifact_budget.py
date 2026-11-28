#!/usr/bin/env python3
"""Presupuesto preventivo del índice Pagefind publicado.

Los límites deben calibrarse con las mediciones del artefacto de referencia.

El peso crece en línea con las páginas indexadas (un fragmento de ~1,1 KB por página más su parte del
índice) y la carga nocturna añade cientos de fichas al día: un techo fijo de 32 MiB acababa en rojo por
crecimiento legítimo (main ya estaba en 32,0 MB el 28/11). Por eso el control principal es el peso medio
por página, que es lo que delata un índice inflado (texto repetido, chrome sin excluir), con un techo
absoluto holgado como red de seguridad. Medido el 28/11: ≈2,1 KB por página con 16.038 páginas.
"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'pagefind'
MAX_TOTAL = 96 * 1024 * 1024
MAX_PER_PAGE = 2816  # bytes de media por página indexada (≈2,1 KB medidos + margen)
MAX_ENTRY = 512 * 1024


class PagefindArtifactBudget(unittest.TestCase):
    def test_index_has_bounded_disk_size(self):
        self.assertTrue(INDEX.is_dir(), 'pagefind/: falta el directorio del índice generado')
        files = [p for p in INDEX.rglob('*') if p.is_file()]
        self.assertTrue(files, 'pagefind/: el índice no contiene archivos')
        total = sum(p.stat().st_size for p in files)
        self.assertLessEqual(
            total, MAX_TOTAL,
            f'pagefind/: peso total {total} bytes; presupuesto {MAX_TOTAL} bytes',
        )

    def test_index_weight_per_page_is_bounded(self):
        manifest = json.loads((INDEX / 'eligible-manifest.json').read_text(encoding='utf-8'))
        pages = manifest['page_count']
        self.assertGreater(pages, 0, 'pagefind/: el manifiesto no declara páginas')
        total = sum(p.stat().st_size for p in INDEX.rglob('*') if p.is_file())
        self.assertLessEqual(
            total / pages, MAX_PER_PAGE,
            f'pagefind/: {total / pages:.0f} bytes por página ({total} / {pages}); presupuesto {MAX_PER_PAGE}',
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
