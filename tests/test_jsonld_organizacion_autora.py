"""Una marca o institución que firma libros no lleva en el JSON-LD datos que schema.org solo admite en personas.

La carga 52040424785 (27/12/2026, 5.256 altas) se perdió tras tres horas porque Disney, reconocida como Organization, llevaba
`nationality`: 217 páginas con el mismo fallo de tests/test-published-jsonld-integrity.py, que no nombra ningún libro."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import jsonld_reglas  # noqa: E402

spec = importlib.util.spec_from_file_location('constructor_organizacion', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SOLO_PERSONA = {'nationality', 'birthDate', 'deathDate', 'birthPlace'}


@pytest.fixture(scope='module')
def datos():
    libros = json.loads((ROOT / 'data/reading-catalogue/libros/00.json').read_text(encoding='utf-8'))
    libros = libros['libros'] if isinstance(libros, dict) else libros
    base = json.loads((ROOT / 'data/reading-catalogue/meta.json').read_text(encoding='utf-8')) | {'libro_categorias': []}
    return base, [b for b in libros if b.get('portada_local') and b.get('estado') == 'publicado'][:3]


def autor(nombre):
    return {'nombre': nombre, 'slug': m.slugify(nombre), 'pais': 'España', 'pais_wikidata': 'Q29', 'nacimiento': '1950-01-01',
            'fallecimiento': '2020-01-01', 'lugar_nacimiento': 'Madrid', 'tipo': 'bibliografico', 'fuentes': [], 'identificadores': {}}


def nodo(datos, nombre):
    base, libros = datos
    libros = [{**b, 'autores': [nombre]} for b in libros]
    plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl')
    html = m.render_author(autor(nombre), {**base, 'libros': libros}, libros, plantilla.read_text(encoding='utf-8'), [autor(nombre)])
    bloques = jsonld_reglas.bloques(html)
    assert [e for e in jsonld_reglas.errores_pagina(bloques) if e[0] == 'propiedad-fuera-de-tipo'] == []
    return next(n for b in bloques for _r, n in jsonld_reglas.nodos(json.loads(b)) if n.get('@id', '').endswith('#person') and 'name' in n)


@pytest.mark.parametrize('nombre', ['Disney', 'Fundación Gustavo Bueno'])
def test_una_organizacion_no_lleva_datos_de_persona(datos, nombre):
    n = nodo(datos, nombre)
    assert n['@type'] == 'Organization'
    assert not SOLO_PERSONA & set(n)


def test_una_persona_los_conserva(datos):
    n = nodo(datos, 'Ana Ruiz Prueba')
    assert n['@type'] == 'Person'
    assert SOLO_PERSONA <= set(n)


def test_el_pais_se_escribe_como_en_espanol(datos):
    """Wikidata da «Imperio aleman (1871-1949)» para Lou Andreas-Salomé: la línea de vida lo copiaba tal cual y
    check-copy-tildes dejó main en rojo (27/12)."""
    base, libros = datos
    a = {**autor('Ana Ruiz Prueba'), 'pais': 'Imperio aleman (1871-1949)'}
    libros = [{**b, 'autores': [a['nombre']]} for b in libros]
    plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    html = m.render_author(a, {**base, 'libros': libros}, libros, plantilla, [a])
    assert 'Imperio alemán' in html
    assert 'Imperio aleman' not in html
