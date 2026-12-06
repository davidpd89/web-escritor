"""Ningún script cita un asset versionado con una `?v=` distinta de la vigente en TRACKED_ASSETS (06/12, #1874).

`regenerar_pr.py` sube `<asset>?v=N` a N+1 en todo fichero seguido que cite la versión vigente, builders incluidos.
Un literal que ya iba atrasado (`?v=43` con la vigente en 45) no coincide con ningún patrón de subida y se queda
atrás para siempre: cada regeneración reescribe las páginas con la versión vieja y la PR sale roja en
«Comprobaciones del artefacto» con miles de avisos (#1873). Este guardián falla en la PR que introduce el desfase.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Documentan incidentes con versiones viejas a propósito (docstrings y ejemplos de uso).
EXENTOS = {'scripts/check-asset-versions.py', 'scripts/bump-asset-version.py'}


def _tracked_assets() -> dict[str, str]:
    spec = importlib.util.spec_from_file_location('check_asset_versions', ROOT / 'scripts' / 'check-asset-versions.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.TRACKED_ASSETS


def desfases(textos: dict[str, str], tracked: dict[str, str]) -> list[str]:
    """`fichero: asset?v=X (vigente Y)` por cada cita con versión distinta de la vigente."""
    salida = []
    for nombre, texto in textos.items():
        for asset, vigente in tracked.items():
            for m in re.finditer(r'(?<![\w.-])' + re.escape(asset) + r'\?v=([\w.-]+)', texto):
                if m.group(1) != vigente:
                    salida.append(f'{nombre}: {asset}?v={m.group(1)} (vigente {vigente})')
    return salida


class BuildersVersionesVigentesTest(unittest.TestCase):
    def test_scripts_citan_la_version_vigente(self):
        ficheros = subprocess.run(['git', 'ls-files', '-z', '--', 'scripts/*.py'], cwd=ROOT, capture_output=True,
                                  text=True, check=True).stdout.split('\0')
        textos = {f: (ROOT / f).read_text(encoding='utf-8') for f in ficheros if f and f not in EXENTOS and (ROOT / f).is_file()}
        self.assertTrue(textos)
        errores = desfases(textos, _tracked_assets())
        self.assertEqual(errores, [], 'Iguala la versión a TRACKED_ASSETS (regenerar_pr.py solo sube la vigente):\n'
                         + '\n'.join(errores[:20]))

    def test_detecta_literal_atrasado_y_respeta_prefijos(self):
        tracked = {'reading-catalogue.css': '45', 'catalogue.css': '3'}
        textos = {'a.py': '<link href="/assets/reading-catalogue.css?v=43">', 'b.py': 'reading-catalogue.css?v=45'}
        self.assertEqual(desfases(textos, tracked), ['a.py: reading-catalogue.css?v=43 (vigente 45)'])


if __name__ == '__main__':
    unittest.main()
