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
    return {'nombre': nombre, 'slug': m.slugify(nombre), 'url': f'/recomendaciones/{oficio}/{m.slugify(nombre)}/', 'oficio': oficio}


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
    autor = {'nombre': 'Ana Norte', 'slug': 'ana-norte', 'wikidata': 'Q5'}
    with mock.patch.object(m, 'personas_fotos', lambda data: {'ana-norte': {'qid': 'Q5', 'foto': None}}):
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


def test_el_titulo_de_una_banda_sonora_no_es_una_falta(monkeypatch):
    """Run 52343182256 (28/12): 199 «version» en «… (English Version), en Amazon; otra pestaña» de las tarjetas."""
    disco = 'Alice In Wonderland Original Soundtrack (English Version)'
    monkeypatch.setattr(tildes, 'screen_names', lambda: {'version': (disco,), 'english': (disco,)})
    assert faltas(f'({disco}, en Amazon; otra pestaña)') == []
    assert faltas(f'({disco}, otra version en Amazon)') == ['version']


def test_un_personaje_que_el_documento_ya_ha_nombrado_no_es_una_falta():
    """Conversaciones entre amigos (Frances), texto de pantalla del 28/12: «Frances y Bobbi» la nombra, y entonces «la voz
    interior de Frances» también es ella; «traducida del Ingles» sigue siendo una falta."""
    nombres = tildes.names_in(['La novela sigue a Frances y Bobbi en Dublín.', 'Traducida del Ingles y del Frances.'])
    assert nombres == {'frances'}
    assert tildes.named('El libro aporta la voz interior de Frances.', 'frances', nombres)
    assert not tildes.named('La voz de Frances, traducida del frances.', 'frances', nombres)
    assert not tildes.named('Traducida del Ingles.', 'ingles', nombres)
    assert tildes.names_in(['Un curso de Ingles y Frances.']) == set()


def texto_pantalla(**campos):
    return {'slug': 'q1', 'identificado': True, 'intro': 'La película se estrenó en 2020.', 'diferencias': 'Cambia el final.',
            'leer_o_ver': 'Conviene leer el libro antes.', 'musica': '', 'piezas': [], 'faq': [], 'fuentes': [], **campos}


def test_el_texto_de_pantalla_se_publica_con_sus_tildes(monkeypatch):
    monkeypatch.setattr(tildes, 'screen_names', lambda: {'version': ('(Epic Version)',)})
    t = m.publishable_screen_text(texto_pantalla(
        leer_o_ver='Conviene ver la serie despues.', musica='Suena Barou Theme (Epic Version) en la version doblada.',
        fuentes=[{'titulo': 'Captain Tsubasa - Wikipedia en ingles', 'url': 'https://en.wikipedia.org/wiki/Captain_Tsubasa'}]))
    assert t['leer_o_ver'] == 'Conviene ver la serie después.'
    assert t['musica'] == 'Suena Barou Theme (Epic Version) en la versión doblada.'
    assert t['fuentes'][0]['titulo'] == 'Captain Tsubasa - Wikipedia en inglés'
    t = m.publishable_screen_text(texto_pantalla(intro='Sigue a Frances y Bobbi.', diferencias='Pierde la voz de Frances.'))
    assert t['diferencias'] == 'Pierde la voz de Frances.'


def test_el_texto_de_pantalla_entero_sin_tildes_no_se_publica():
    sin = 'La pelicula adapta la novela y despues cambia el final; tambien la cancion. ' * 12
    assert m.publishable_screen_text(texto_pantalla(diferencias=sin)) is None


def test_las_bandas_sonoras_del_dato_estan_en_la_lista():
    discos = {d['titulo'] for o in json.loads((RAIZ / 'data/reading-pantalla.json').read_text(encoding='utf-8'))['obras'].values()
              for d in o.get('musica') or () if tildes.WORD_RE.search(d.get('titulo') or '')}
    titulos = {n for nombres in tildes.screen_names().values() for n in nombres}
    assert discos and discos <= titulos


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
