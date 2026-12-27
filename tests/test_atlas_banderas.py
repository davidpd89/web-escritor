"""Cada bandera del Atlas está en su fila del sprite y todas las ciudades publicadas tienen la de su país."""
import importlib.util
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('atlas_pages', RAIZ / 'scripts/build-atlas-pages.py')
atlas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(atlas)


def test_cada_clase_apunta_a_su_fila():
    css = (RAIZ / 'assets/v1-atlas.css').read_text(encoding='utf-8')
    filas = {iso: int(y) for iso, y in re.findall(r'\.pais-flag--([a-z-]+)\{background-position-y:-(\d+)px\}', css)}
    isos = list(atlas.BANDERAS.values())
    assert filas == {iso: 21 * n for n, iso in enumerate(isos) if n}


def test_el_atlas_puede_leer_el_menu_y_contar_clics():
    pagina = atlas.inject_shell_auto(atlas.wrap('T', 'D', 'https://davidportodiaz.com/atlas-literario/', {}, '<main id="contenido"></main>', hub=True))
    politica = re.search(r'Content-Security-Policy" content="([^"]*)"', pagina)
    assert politica and "connect-src 'none'" not in politica[1] and 'goatcounter' in politica[1]
    assert pagina.count('src="/script.js') == 1


def test_las_ciudades_publicadas_tienen_bandera():
    ciudades = json.loads((RAIZ / 'data/atlas/ciudades.json').read_text(encoding='utf-8'))['ciudades']
    assert [c['nombre'] for c in ciudades if c['publicada'] and c.get('pais') not in atlas.BANDERAS] == []
