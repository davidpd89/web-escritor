"""«Sobre el autor» sale también con la nota biográfica guardada (con su fuente) y la ficha de autor dice de dónde es."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('constructor_autor', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

NOTA = {'nombre': 'Ana Prueba', 'slug': 'ana-prueba-x', 'biografia_breve': 'Ana J. Prueba es una novelista de Oviedo. Ganó dos premios. Vive en Lugo.',
        'biografia_fuente_url': 'https://es.wikipedia.org/wiki/Ana_Prueba', 'biografia_fuente_nombre': 'Wikipedia'}


def ficha(monkeypatch, autor, textos=None):
    monkeypatch.setattr(m, 'author_records', lambda: [autor])
    monkeypatch.setattr(m, '_author_by_name', lambda filas: {a['nombre']: a for a in filas})
    monkeypatch.setattr(m, 'AUTHOR_TEXTS', textos or {})
    monkeypatch.setattr(m, 'author_photo', lambda a: '')
    return m.author_about({'autores': [autor['nombre']]})


def test_sin_texto_propio_sale_la_nota_con_su_fuente(monkeypatch):
    html = ficha(monkeypatch, NOTA)
    assert 'Ana J. Prueba es una novelista de Oviedo. Ganó dos premios.</p>' in html
    assert 'Vive en Lugo' not in html
    assert 'es.wikipedia.org/wiki/Ana_Prueba' in html and 'CC BY-SA 4.0' in html


def test_el_texto_propio_manda_y_no_lleva_fuente(monkeypatch):
    html = ficha(monkeypatch, NOTA, {'ana-prueba-x': {'intro': 'Texto nuestro.'}})
    assert 'Texto nuestro.' in html and 'Wikipedia' not in html


def test_sin_fuente_o_sin_nota_no_sale(monkeypatch):
    assert ficha(monkeypatch, {k: v for k, v in NOTA.items() if k != 'biografia_fuente_url'}) == ''
    assert ficha(monkeypatch, {'nombre': 'Ana Prueba', 'slug': 'ana-prueba-x'}) == ''


def test_lugar_de_nacimiento_solo_en_la_ficha():
    a = {'nacimiento': '1977', 'lugar_nacimiento': 'Oxford'}
    assert m.life_line(a) == 'Nació: 1977'
    assert m.life_line(a, birthplace=True) == 'Nació: Oxford, 1977'
    assert m.life_line({'lugar_nacimiento': 'Oxford'}, birthplace=True) == 'Nació: Oxford'
    assert m.life_line({**a, 'fallecimiento': '2020'}, birthplace=True) == 'Oxford, 1977 – 2020'
