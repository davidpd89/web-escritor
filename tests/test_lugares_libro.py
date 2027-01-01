"""Los lugares que comprueban las IA salen en la ficha del libro (01/01/2027: 17.953 frases publicadas que nadie leía)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import lugares_libro  # noqa: E402

LONDRES = {'ciudad': 'Londres', 'pais': 'Reino Unido', 'sitio': 'Baker Street', 'que': 'Aquí vive <Holmes>.', 'fuente': 'https://a.es'}


def raiz(tmp_path, *lugares):
    (tmp_path / 'data/atlas').mkdir(parents=True)
    (tmp_path / lugares_libro.DATOS).write_text(json.dumps({'libros': {'x': {'lugares': list(lugares)}}}), encoding='utf-8')
    (tmp_path / lugares_libro.CIUDADES).write_text(json.dumps({'ciudades': [
        {'nombre': 'Londres', 'pais': 'Reino Unido', 'slug': 'londres', 'publicada': True},
        {'nombre': 'Haworth', 'pais': 'Reino Unido', 'slug': 'haworth', 'publicada': False}]}), encoding='utf-8')
    return tmp_path


def test_enlaza_solo_a_ciudades_con_pagina_y_escapa(tmp_path):
    haworth = {'ciudad': 'Haworth', 'pais': 'Reino Unido', 'que': 'El páramo.'}
    filas = lugares_libro.cargar(raiz(tmp_path, LONDRES, haworth))['x']
    salida = lugares_libro.lista(filas)
    assert '<a href="/atlas-literario/londres/">Baker Street, Londres</a> (Reino Unido)' in salida
    assert '<strong>Haworth</strong>' in salida and '/haworth/' not in salida
    assert '&lt;Holmes&gt;' in salida


def test_no_repite_frases_ni_ciudad_ni_pais(tmp_path):
    singapur = {'ciudad': 'Singapur', 'pais': 'Singapur', 'sitio': 'Puerto de Singapur', 'que': 'El puerto.'}
    estado = {'ciudad': 'Singapur', 'pais': 'Singapur', 'que': 'La ciudad.'}
    filas = lugares_libro.cargar(raiz(tmp_path, LONDRES, LONDRES, singapur, estado))['x']
    assert [x['nombre'] for x in filas] == ['Baker Street, Londres', 'Puerto de Singapur', 'Singapur']
    assert filas[2]['pais'] == ''
    assert lugares_libro.esquema(filas)[0] == {'@type': 'Place', 'name': 'Baker Street, Londres, Reino Unido'}


def test_sin_frase_publicable_no_hay_seccion(tmp_path):
    assert lugares_libro.cargar(raiz(tmp_path, LONDRES), limpia=lambda t: None) == {}


def test_sin_ficheros_no_falla(tmp_path):
    assert lugares_libro.cargar(tmp_path) == {}


def test_la_ficha_de_libro_los_pinta():
    codigo = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
    assert 'BOOK_PLACES.update(lugares_libro.cargar(root, publishable_prose))' in codigo
    assert '+screen+review+places+near+' in codigo


def test_la_frase_acaba_siempre_en_punto(tmp_path):
    (tmp_path / 'data/atlas').mkdir(parents=True)
    lugares = [{'ciudad': 'Lyon', 'pais': 'Francia', 'que': 'Aquí empieza la trama'}, {'ciudad': 'Roma', 'pais': 'Italia', 'que': 'Aquí acaba.'}]
    (tmp_path / lugares_libro.DATOS).write_text(json.dumps({'libros': {'x': {'lugares': lugares}}}), encoding='utf-8')
    assert [x['que'] for x in lugares_libro.cargar(tmp_path)['x']] == ['Aquí empieza la trama.', 'Aquí acaba.']
