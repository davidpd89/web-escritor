"""Las visitas de Viator del atlas: con la duda no se quita ninguna; las retiradas se van con su página si queda vacía."""
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import viator_visitas as v  # noqa: E402


def falla(codigo):
    def abrir(peticion, timeout):
        raise urllib.error.HTTPError(peticion.full_url, codigo, 'x', {}, None)
    return abrir


def test_codigo_del_producto():
    assert v.codigo('https://www.viator.com/es-ES/tours/Barcelona/X/d562-5574BCNMOVIESHADOW') == '5574BCNMOVIESHADOW'


def test_solo_el_404_es_una_visita_que_no_existe():
    assert v.estado('X', 'k', falla(404)) == 'NO EXISTE'
    assert v.estado('X', 'k', falla(500)) is None
    esperas = []
    assert v.estado('X', 'k', falla(429), esperas.append) is None
    assert esperas == [15] * 4


def test_quitar_una_visita_vacia_su_pagina():
    datos = {'pid': 'P', 'visitas': {'a': {}, 'b': {}}, 'paginas': {'roma': ['a'], 'paris': ['a', 'b']}}
    nuevo = v.quitar(datos, {'a'})
    assert nuevo['visitas'] == {'b': {}} and nuevo['paginas'] == {'paris': ['b']} and nuevo['pid'] == 'P'
