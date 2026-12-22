import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import reading_temporadas as rt  # noqa: E402


def libro(ident, titulo, sinopsis='', estado='publicado'):
    return {'id': ident, 'titulo': titulo, 'autores': ['Ana'], 'estado': estado, 'sinopsis_breve': sinopsis}


BOOKS = [
    libro('a', 'Un cuento', 'La noche de Nochebuena un niño espera a Papá Noel.'),
    libro('b', 'Tratado de álgebra', 'Grupos, anillos y cuerpos.'),
    libro('c', 'El verano de Lía', 'Vacaciones en el pueblo.'),
    libro('d', 'Fantasmas', 'Terror gótico.', estado='pendiente'),
    libro('e', 'La biblioteca perdida', 'Una librería en ruinas.'),
]


def test_candidatos_prefiltro_publicados_y_sin_juzgar():
    opinions = {'e': {'genero_gpt': 'Fantasía', 'temporadas_gpt': []}}
    assert [b['id'] for b in rt.candidatos(BOOKS, opinions)] == ['a', 'c']


def test_pregunta_lleva_criterios_ids_y_formato_fichas():
    q = rt.pregunta(BOOKS[:1])
    assert '"navidad"' in q and 'a | Un cuento | Ana' in q and '"fichas"' in q


def test_leer_valida_temporadas_e_ignora_ids_no_pedidos():
    answer = 'Aquí va:\n```json\n' + json.dumps({'fichas': [
        {'id': 'a', 'temporadas': ['navidad', 'Reyes Magos']},
        {'id': 'c', 'temporadas': []},
        {'id': 'x', 'temporadas': ['navidad']},
        {'id': 'b', 'temporadas': 'navidad'},
    ]}) + '\n```'
    assert rt.leer(answer, ['a', 'b', 'c']) == {'a': ['navidad', 'reyes'], 'c': []}
    assert rt.leer('sin json', ['a']) == {}


def test_guardar_conserva_la_opinion_publicada_y_la_local(tmp_path):
    (tmp_path / rt.OPINIONES).write_text(json.dumps({'c': {'genero_gpt': 'Juvenil', 'motivo': 'local'}, 'z': {'x': 1}}), encoding='utf-8')
    publicadas = {'a': {'genero_gpt': 'Infantil', 'motivo': 'publicada'}, 'c': {'genero_gpt': 'Viejo', 'motivo': 'vieja'}}
    assert rt.guardar(tmp_path, {'a': ['navidad'], 'c': []}, publicadas) == 2
    saved = json.loads((tmp_path / rt.OPINIONES).read_text(encoding='utf-8'))
    assert saved['a'] == {'genero_gpt': 'Infantil', 'motivo': 'publicada', 'temporadas_gpt': ['navidad']}
    assert saved['c'] == {'genero_gpt': 'Juvenil', 'motivo': 'local', 'temporadas_gpt': []}
    assert saved['z'] == {'x': 1}


def test_un_lote_marca_y_termina_cuando_no_queda_nada(tmp_path):
    asked = []

    def send(question, port, wait_min, follow_up):
        asked.append(question)
        return json.dumps({'fichas': [{'id': 'a', 'temporadas': ['navidad']}, {'id': 'c', 'temporadas': ['verano']}]})

    assert rt.un_lote(send, 9263, 5, tmp_path, BOOKS, {'e': {'temporadas_gpt': []}}) == 2
    assert rt.un_lote(send, 9263, 5, tmp_path, BOOKS, {'e': {'temporadas_gpt': []}}) is None
    assert len(asked) == 1
