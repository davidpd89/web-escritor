#!/usr/bin/env python3
"""Ningún HTML versionado lleva una URL pegada a otra («https://davidportodiaz.comhttps://...»).

05/12: el hub del atlas sumaba SITE + href y, con webs oficiales externas, publicaba 60 URLs rotas en el
JSON-LD. La guarda mira todo el HTML del repositorio, no solo el atlas: cubre cualquier generador que
concatene un dominio delante de una URL ya absoluta.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)

DOBLE = re.compile(r'https?://[a-z0-9.-]+\.[a-z]{2,}https?://', re.I)


def html_versionado() -> list[Path]:
    salida = arbol_publicado.check_output(['git', 'ls-files', '-z', '*.html'], cwd=ROOT)
    return [ROOT / p for p in salida.decode('utf-8').split('\0') if p]


class UrlsDoblesTest(unittest.TestCase):
    def test_patron_detecta_la_concatenacion(self) -> None:
        self.assertTrue(DOBLE.search('"url":"https://davidportodiaz.comhttps://kb.dk"'))
        self.assertFalse(DOBLE.search('"url":"https://davidportodiaz.com/atlas-literario/?u=https://kb.dk"'))

    def test_ningun_html_concatena_dos_urls(self) -> None:
        malas = []
        for ruta in html_versionado():
            if not ruta.exists():
                continue
            m = DOBLE.search(ruta.read_text(encoding='utf-8', errors='replace'))
            if m:
                malas.append(f'{ruta.relative_to(ROOT).as_posix()}: {m.group(0)}')
        self.assertEqual(malas, [], '\n'.join(malas[:20]))


if __name__ == '__main__':
    unittest.main()
