"""Actores, directores y músicos de las películas de los libros: quién tiene página y qué se dice de él."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import extras_amazon  # noqa: E402
import oficios_libro as of  # noqa: E402


def pieza(i, anio=2012, **k):
    return {'id': f'F{i}', 'titulo': f'Película {i}', 'anio': anio, 'tipo': 'Película', **k}


def grupo(nombre, piezas, n=1):
    return {'slug': nombre, 'nombre': nombre, 'piezas': piezas, 'musica': [], 'libros': [(0, {'id': f'{nombre}{i}'}) for i in range(n)]}


def test_dos_peliculas_con_personaje_o_tres_sin_el():
    con = [grupo('a', [pieza(i, reparto=['Jennifer Lawrence', 'Sin Papel'], papeles={'Jennifer Lawrence': 'Katniss'}) for i in (1, 2)])]
    assert [p['slug'] for p in of.personas_pantalla(con, 'actores')] == ['jennifer-lawrence']
    assert {p['slug'] for p in of.personas_pantalla([grupo('a', con[0]['piezas'] + [pieza(3, reparto=['Sin Papel'])])], 'actores')} == {'jennifer-lawrence', 'sin-papel'}
    assert of.personas_pantalla([grupo('a', [pieza(1, direccion=['Gary Ross'])])], 'directores') == []


def test_una_pelicula_en_el_tomo_y_en_la_saga_cuenta_una_vez_y_es_del_tomo():
    x = [pieza(i, direccion=['Peter Jackson']) for i in (1, 2)]
    p = of.personas_pantalla([grupo('saga', x, 9), grupo('tomo', x[:1])], 'directores')[0]
    assert {(y['id'], g['slug']) for y, g, _ in p['piezas']} == {('F1', 'tomo'), ('F2', 'saga')}


def test_el_reparto_enlaza_a_quien_tiene_pagina():
    html = extras_amazon.lista_piezas([pieza(1, reparto=['Ana Ruiz', 'Iván Gil'], papeles={'Ana Ruiz': 'Eva'})], 'x-21', '2026-12-27',
                                      gente={('reparto', 'Ana Ruiz'): '/recomendaciones/actores/ana-ruiz/', ('reparto', 'Iván Gil'): '/recomendaciones/actores/ivan-gil/'})
    assert '<a href="/recomendaciones/actores/ana-ruiz/">Ana Ruiz</a> (Eva) e <a href="/recomendaciones/actores/ivan-gil/">Iván Gil</a>' in html


def test_la_barra_marca_autores_en_los_demas_oficios_igual_en_python_y_en_js():
    py = (RAIZ / 'scripts/build-section-context-nav.py').read_text(encoding='utf-8')
    js = (RAIZ / 'assets/v1-editorial-interior-v4.js').read_text(encoding='utf-8')
    for o in (*of.OFICIOS.values(), *of.PANTALLA.values()):
        corto = o['base'].split('/')[2]
        assert f'"{corto}"' in py and f"'{corto}'" in js, json.dumps(o['base'])
