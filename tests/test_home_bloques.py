"""La portada se agrupa en cuatro bloques fijos (autor, catálogo, escritor, comunidad).

El tour guiado y la CI localizan las zonas por `data-home-block`; si un bloque cambia de nombre, de orden o
desaparece, este contrato falla antes que ellos. Los enlaces de las tarjetas nuevas deben llevar a páginas
que existen (las de /recomendaciones/ se generan en la carga y no están en el árbol de un worktree ligero).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'assets/v1-home-editorial-v3.js').read_text(encoding='utf-8')
BLOQUES = ['author', 'catalog', 'writer', 'community']


def _cuerpo(nombre: str) -> str:
    marca = f'  function {nombre}('
    assert SOURCE.count(marca) == 1, f'Función ausente o duplicada: {nombre}'
    return SOURCE.split(marca, 1)[1].split('\n  function ', 1)[0]


def test_build_flow_monta_los_cuatro_bloques_en_orden():
    flujo = _cuerpo('buildFlow')
    vistos = re.findall(r"createHomeBlock\('([a-z]+)'", flujo)
    assert vistos == BLOQUES


def test_cada_seccion_va_dentro_de_un_bloque():
    flujo = _cuerpo('buildFlow')
    # Fuera de los bloques solo quedan el boletín y la instalación (comunes a toda la portada).
    sueltas = re.findall(r'flow\.append\((create[A-Za-z]+)\(\)\)', flujo)
    assert sueltas == ['createYaleSignupStrip', 'createInstallBlock']


def test_el_bloque_es_neutro_y_localizable():
    bloque = _cuerpo('createHomeBlock')
    assert "make('div', 'home-block')" in bloque
    assert 'block.id = `home-${name}`' in bloque
    assert 'block.dataset.homeBlock = name' in bloque


def test_enlaces_de_las_tarjetas_nuevas_existen():
    rutas = set()
    for nombre in ('createAuthorPress', 'createCatalogBlock', 'createCommunityBlock', 'createYaleToolsFeature'):
        rutas.update(re.findall(r"'(/[^'\s]*)'", _cuerpo(nombre)))
    faltan = []
    for ruta in sorted(rutas):
        camino = ruta.split('#', 1)[0].lstrip('/')
        if camino.startswith('recomendaciones/'):
            continue
        destino = ROOT / camino
        if camino.endswith('/') or not camino:
            destino = destino / 'index.html'
        if not destino.exists():
            faltan.append(ruta)
    assert not faltan, f'Enlaces sin página: {faltan}'


def test_anclas_de_comunidad_existen():
    comunidad = (ROOT / 'comunidad/index.html').read_text(encoding='utf-8')
    for ancla in ('telegram', 'discord'):
        assert f'id="{ancla}"' in comunidad, ancla
