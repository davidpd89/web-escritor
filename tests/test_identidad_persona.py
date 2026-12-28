"""Una persona tiene una sola identidad en el JSON-LD y sus nombres no son faltas de ortografía.

28/12/2026: «Check content indexes» llevaba todo el día en rojo en main: 114 personas con dos o más @id (una por oficio),
«Frances de la Tour» leída como el idioma sin tilde y «Corazon de tinta» tal como lo escribe Wikidata."""
import importlib.util
import json
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import extras_amazon  # noqa: E402
import obras_pantalla  # noqa: E402

spec = importlib.util.spec_from_file_location('constructor_identidad', RAIZ / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
tildes = m.copy_tildes


def persona(nombre, oficio):
    return {'nombre': nombre, 'url': f'/recomendaciones/{oficio}/{m.slugify(nombre)}/', 'oficio': oficio}


def nodos(nombre, *oficios_suyos, autores=()):
    """El nodo de `nombre` en la página de cada uno de sus oficios."""
    todos = {o: [persona(nombre, o)] for o in oficios_suyos}
    libro = {k: v for k, v in todos.items() if k in ('traductores', 'ilustradores', 'narradores')}
    pantalla = {k: v for k, v in todos.items() if k not in libro}
    with mock.patch.object(m, 'oficios', lambda data: libro), mock.patch.object(m, 'gente_pantalla', lambda data: pantalla):
        return [m.persona_jsonld(gente[0], {'libros': []}, dict(autores), 'oficio') for gente in todos.values()]


def test_la_misma_identidad_en_todos_sus_oficios():
    uno, dos = nodos('Ana Norte', 'traductores', 'directores')
    assert uno['@id'] == dos['@id'] == m.SITE + '/recomendaciones/traductores/ana-norte/#persona'
    assert uno['url'] == dos['url']


def test_con_ficha_de_autor_manda_la_suya():
    autor = {'nombre': 'Ana Norte', 'slug': 'ana-norte'}
    ids = {n['@id'] for n in nodos('Ana Norte', 'ilustradores', 'actores', autores={'Ana Norte': autor})}
    assert ids == {m.SITE + m.author_url(autor) + '#person'}


def test_una_empresa_no_es_persona_ni_tiene_puesto():
    nodo, = nodos('Disney', 'ilustradores')
    assert nodo['@type'] == 'Organization' and 'jobTitle' not in nodo


def faltas(texto):
    return [x.group() for x in tildes.WORD_RE.finditer(texto) if not tildes.technical_occurrence(texto, x)]


def test_el_nombre_de_quien_sale_en_pantalla_no_es_una_falta(monkeypatch):
    monkeypatch.setattr(tildes, 'screen_names', lambda: {'frances': ('Frances de la Tour',)})
    assert faltas('Con Frances de la Tour y Maggie Smith.') == []
    assert faltas('Un curso para aprender frances de verdad.') == ['frances']
    assert faltas('Con Frances de la Tour, en frances.') == ['frances']


def test_los_nombres_salen_del_dato():
    assert all(palabra in nombre.lower() for palabra, nombres in tildes.screen_names().items() for nombre in nombres)


def test_la_obra_y_sus_piezas_llegan_con_tildes_a_los_dos_lectores(tmp_path):
    datos = {'libros': {}, 'obras': {'Q1': {'nombre': 'Corazon de tinta', 'piezas': [
        {'id': 'P1', 'titulo': 'La ultima pagina', 'reparto': ['Edicion Pérez'], 'papeles': {'Edicion Pérez': 'Edicion'}}],
        'musica': [{'titulo': 'Corazon'}]}}}
    (tmp_path / 'data').mkdir()
    (tmp_path / obras_pantalla.DATOS).write_text(json.dumps(datos), encoding='utf-8')
    for leido in (obras_pantalla.leer(tmp_path), extras_amazon._datos(str(tmp_path))):
        obra = leido['obras']['Q1']
        assert (obra['nombre'], obra['piezas'][0]['titulo']) == ('Corazón de tinta', 'La última página')
        assert obra['piezas'][0]['reparto'] == ['Edicion Pérez'] and obra['musica'] == [{'titulo': 'Corazon'}]
