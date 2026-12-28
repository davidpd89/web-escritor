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
    assert politica and "connect-src 'none'" not in politica[1] and 'unsafe-inline' not in politica[1] and 'goatcounter' in politica[1]
    assert pagina.count('src="/script.js') == 1
    # Fuera del <head> el navegador ignora la política entera
    cabeza = pagina.index('</head>')
    assert politica.start() < cabeza and pagina.index('name="referrer"') < cabeza


def test_ninguna_pagina_guardada_declara_la_politica_fuera_del_head():
    fuera = []
    for carpeta in ('atlas-literario', 'cuaderno', 'editoriales', 'concursos-literarios', 'herramientas'):
        for ruta in (RAIZ / carpeta).rglob('*.html'):
            texto = ruta.read_text(encoding='utf-8')
            fin = texto.find('</head>')
            fuera += [str(ruta) for m in ('http-equiv="Content-Security-Policy"', 'name="referrer"') if 0 < fin < texto.find(m)]
    assert fuera == []


def test_las_ciudades_publicadas_tienen_bandera():
    ciudades = json.loads((RAIZ / 'data/atlas/ciudades.json').read_text(encoding='utf-8'))['ciudades']
    assert [c['nombre'] for c in ciudades if c['publicada'] and c.get('pais') not in atlas.BANDERAS] == []


def test_el_atlas_precarga_su_letra():
    """`font-display: optional`: sin precarga, la primera visita se queda en Arial."""
    pagina = atlas.wrap('T', 'D', 'https://davidportodiaz.com/atlas-literario/', {}, '<main id="contenido"></main>')
    letra = pagina.index('/assets/v1-fonts.css')
    for nombre in ('is-normal-400-latin', 'mr-normal-400-700-latin'):
        assert (RAIZ / f'assets/fonts/{nombre}.woff2').is_file()
        assert 0 < pagina.index(f'/assets/fonts/{nombre}.woff2" as="font"') < letra
