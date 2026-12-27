"""Lo que se busca en otras webs antes de que la IA escriba de una película o de los lugares de un libro."""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import documentar_obras as d  # noqa: E402

LARGO = 'La novela transcurre en el barrio de Lavapiés de Madrid, entre la plaza de Cabestreros y la calle del Olivar.'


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


def test_wikipedia_solo_el_articulo_de_la_obra():
    textos = {'El patio (novela)': 'El patio es una novela de Ana Ruiz.\n' + LARGO, 'Lavapiés': 'Lavapiés es un barrio.\n' + LARGO}

    def wiki(idioma, **pide):
        if pide.get('list') == 'search':
            return {'search': [{'title': t} for t in textos]}
        return {'pages': [{'extract': textos[pide['titles']]}]}
    paginas = d.wikipedia('lugares', {'titulo': 'El patio', 'autor': 'Ana Ruiz'}, wiki)
    assert [p['url'] for p in paginas] == ['https://es.wikipedia.org/wiki/El_patio_%28novela%29']
    assert paginas[0]['texto'] == LARGO


def test_si_wikipedia_no_responde_no_se_guarda_como_vacia():
    def caida(idioma, **pide):
        raise OSError('sin red')
    assert d.wikipedia('lugares', {'titulo': 'El patio', 'autor': 'Ana Ruiz'}, caida) is None


def test_no_abre_navegador_ni_buscadores():
    """27/12: DuckDuckGo dejó un captcha abierto en la pantalla de David."""
    codigo = (ROOT / 'scripts/documentar_obras.py').read_text(encoding='utf-8').split('import argparse', 1)[1]
    assert not any(x in codigo for x in ('EdgeEscaneo', '.buscar(', 'google.com', 'duckduckgo'))
