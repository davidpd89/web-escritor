"""Lo que se busca en otras webs antes de que la IA escriba de una película o de los lugares de un libro."""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import documentar_obras as d  # noqa: E402

LARGO = 'La novela transcurre en el barrio de Lavapiés de Madrid, entre la plaza de Cabestreros y la calle del Olivar.'


class Edge:
    def __init__(self, webs):
        self.webs, self.busquedas = webs, []

    def buscar(self, q):
        self.busquedas.append(q)
        return 'google', list(self.webs)

    def leer(self, url):
        if self.webs[url] is None:
            raise TimeoutError('lenta')
        return {'url': url + '#:~:text=x', 'titulo': 'Una web', 'texto': self.webs[url]}


def test_guarda_solo_los_parrafos_utiles_de_paginas_que_hablan_del_libro():
    edge = Edge({
        'https://a.es/ruta': 'Ana Ruiz firma El patio.\n' + LARGO + '\nAcepta las cookies para seguir navegando por esta página web sin anuncios molestos.',
        'https://b.es/otro': 'El patio de mi casa. ' + LARGO,          # no nombra a su autora
        'https://www.amazon.es/dp/1': 'Ana Ruiz El patio ' + LARGO,    # tienda: ni se abre
        'https://www.reddit.com/r/libros/1': 'Ana Ruiz El patio ' + LARGO,
        'https://c.es/lenta': None})
    paginas = d.documentar('lugares', {'titulo': 'El patio', 'autor': 'Ana Ruiz'}, edge)
    assert [p['url'] for p in paginas] == ['https://a.es/ruta']
    assert paginas[0]['texto'] == LARGO
    assert 'El patio' in edge.busquedas[0] and 'Ana Ruiz' in edge.busquedas[0]


def test_la_pelicula_se_busca_tambien_por_su_titulo_original():
    assert len(d.consultas('pantalla', {'nombre': 'Los juegos del hambre', 'original': 'The Hunger Games'})) == 2
    assert len(d.consultas('pantalla', {'nombre': 'Dune', 'original': 'Dune'})) == 1


def test_el_encargo_lleva_lo_encontrado_con_su_url_y_un_tope(tmp_path):
    f = d.ruta('lugares', 'x1', tmp_path)
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'fecha': date.today().isoformat(), 'paginas': [
        {'url': 'https://a.es/ruta', 'titulo': 'Ruta', 'texto': LARGO}, {'url': 'https://a.es/larga', 'titulo': 'L', 'texto': 'x' * 900}]}), encoding='utf-8')
    texto = d.apartado('lugares', {'x1': 'El patio', 'x2': 'Otro'}, 400, tmp_path)
    assert 'https://a.es/ruta' in texto and LARGO in texto and 'https://a.es/larga' not in texto
    assert d.apartado('lugares', {'x2': 'Otro'}, almacen=tmp_path) == ''


def test_lo_viejo_se_vuelve_a_buscar(tmp_path):
    f = d.ruta('pantalla', 'x', tmp_path)
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'fecha': '2020-01-01', 'paginas': []}), encoding='utf-8')
    assert d.guardada('pantalla', 'x', tmp_path) is None


def test_sin_ningun_resultado_es_el_buscador_y_no_la_obra():
    with pytest.raises(d.Bloqueado):
        d.documentar('lugares', {'titulo': 'El patio', 'autor': 'Ana Ruiz'}, Edge({}))


def test_wikipedia_solo_el_articulo_de_la_obra():
    textos = {'El patio (novela)': 'El patio es una novela de Ana Ruiz.\n' + LARGO, 'Lavapiés': 'Lavapiés es un barrio.\n' + LARGO}

    def wiki(idioma, **pide):
        if pide.get('list') == 'search':
            return {'search': [{'title': t} for t in textos]}
        return {'pages': [{'extract': textos[pide['titles']]}]}
    paginas = d.wikipedia('lugares', {'titulo': 'El patio', 'autor': 'Ana Ruiz'}, wiki)
    assert [p['url'] for p in paginas] == ['https://es.wikipedia.org/wiki/El_patio_%28novela%29']
    assert paginas[0]['texto'] == LARGO
