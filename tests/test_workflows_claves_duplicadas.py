"""Ningún YAML de .github repite una clave en el mismo mapa.

GitHub rechaza el workflow entero («workflow file issue», 0 jobs) y no lo ejecuta ni en su horario, mientras que
PyYAML se queda con la última sin avisar. 04/12: #1759 y #1726 añadieron cada una su `concurrency:` a los mismos
tres monitores, las dos PR pasaron por separado y main dejó de ejecutarlos."""
from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class _SinDuplicadas(yaml.SafeLoader):
    pass


def _mapa(loader, node, deep=False):
    vistas = {}
    for clave_nodo, _ in node.value:
        clave = loader.construct_object(clave_nodo, deep=deep)
        if clave in vistas:
            raise ValueError(f"clave «{clave}» repetida en las líneas {vistas[clave]} y {clave_nodo.start_mark.line + 1}")
        vistas[clave] = clave_nodo.start_mark.line + 1
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_SinDuplicadas.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapa)


def duplicadas(texto: str) -> str | None:
    try:
        yaml.load(texto, Loader=_SinDuplicadas)
    except ValueError as e:
        return str(e)
    return None


class ClavesDuplicadasTests(unittest.TestCase):
    def test_el_detector_ve_la_clave_repetida(self):
        self.assertIn("concurrency", duplicadas("on: push\nconcurrency: a\njobs: {}\nconcurrency: b\n"))
        self.assertIsNone(duplicadas("on: push\nconcurrency: a\njobs: {}\n"))

    def test_ningun_yaml_de_github_repite_claves(self):
        ficheros = sorted((ROOT / ".github").rglob("*.yml")) + sorted((ROOT / ".github").rglob("*.yaml"))
        self.assertTrue(ficheros)
        for f in ficheros:
            with self.subTest(f=f.relative_to(ROOT).as_posix()):
                self.assertIsNone(duplicadas(f.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
