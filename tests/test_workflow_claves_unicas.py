"""Ningún workflow puede repetir una clave YAML en el mismo mapa.

04/12: #1759 y #1726 añadieron cada una un bloque `concurrency:` a los mismos tres workflows. Cada PR salió verde
por separado; al juntarse en main, GitHub rechazó los tres ficheros («workflow file issue») y dejaron de correr.
PyYAML acepta la clave repetida en silencio (gana la última), por eso hace falta un cargador que la rechace.
"""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml")) + sorted(
    (ROOT / ".github" / "actions").glob("**/action.y*ml")
)


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader, node, deep=False):
    seen = {}
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"clave repetida {key!r} (antes en línea {seen[key] + 1})", key_node.start_mark
            )
        seen[key] = key_node.start_mark.line
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


class ClavesUnicas(unittest.TestCase):
    """Con unittest, no pytest: la puerta lo corre con `python -m unittest discover` y el runner no tiene pytest."""

    def test_hay_workflows(self):
        self.assertGreater(len(WORKFLOWS), 10)

    def test_sin_claves_repetidas(self):
        for path in WORKFLOWS:
            with self.subTest(path.name):
                yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)

    def test_el_cargador_detecta_la_repeticion(self):
        with self.assertRaisesRegex(yaml.constructor.ConstructorError, "concurrency"):
            yaml.load("concurrency: {a: 1}\njobs: {}\nconcurrency: {b: 2}\n", Loader=_UniqueKeyLoader)


if __name__ == "__main__":
    unittest.main()
