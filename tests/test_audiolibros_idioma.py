"""La lengua de un audiolibro se demuestra por quién lo lee: sin prueba no se apunta, y en otra lengua no se ofrece."""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audiolibros_idioma as ai  # noqa: E402

ES, LAT = ('spanish', 'Castilian Spanish'), ('spanish', 'Latin American Spanish')


def p(titulo, lengua, *voces):
    return (titulo, *lengua, list(voces))


def test_la_voz_que_lee_a_ese_autor_solo_en_ingles_es_la_grabacion_inglesa():
    por_titulo = [p('La compañera', ES, 'Otra Voz')]
    assert ai.decidir('La compañera', ['Voz Inglesa'], por_titulo,
                      [p('The Coworker', ('english', None), 'Voz Inglesa')]) == 'en'


def test_la_voz_del_mismo_titulo_da_el_acento():
    por_titulo = [p('El príncipe', LAT, 'Ana'), p('El Príncipe', ES, 'Berta')]
    assert ai.decidir('El príncipe: edición especial', ['Berta'], por_titulo) == 'castellano'


def test_sin_voz_vale_solo_si_no_hay_duda():
    assert ai.decidir('Nudos', [], [p('Nudos', ES, 'Ana'), p('Otro libro', LAT, 'Eva')]) == 'castellano'
    assert ai.decidir('Nudos', [], [p('Nudos', ES, 'Ana'), p('Nudos', LAT, 'Eva')]) is None
    assert ai.decidir('Nudos', [], [p('Nudos', ('english', None), 'Ana')]) is None


def test_libro_en_catalan_con_su_titulo_no_se_toca():
    assert ai.decidir('El mag', ['Jordi'], [p('El mag', ('catalan', None), 'Jordi')]) is None


def test_voz_con_obras_en_las_dos_lenguas_no_decide():
    assert ai.decidir('Los Medina', ['Roger'], [], [p('Por', ('catalan', None), 'Roger'), p('Miedo', ES, 'Roger')]) is None


def test_una_voz_que_nunca_lee_en_espanol_basta_con_muchas_obras():
    muchas = [p(f'Book {n}', ('english', None), 'Edo') for n in range(ai.MIN_VOZ)]
    assert ai.decidir('El tercer reino', ['Edo'], [], [], muchas) == 'en'
    assert ai.decidir('El tercer reino', ['Edo'], [], [], muchas[:3]) is None


def libro(n, **k):
    return {'titulo': f'Libro {n}', 'autores': ['Autora'], 'narradores': ['Ana'],
            'formatos_compra': [{'formato': 'audiolibro', 'url': f'https://www.amazon.es/dp/B00000000{n}'}], **k}


def test_repaso_guarda_solo_lo_demostrado_y_salta_lo_sabido(tmp_path):
    ruta = tmp_path / 'a.json'
    ai.guardar({'B000000001': 'latino'}, ruta)
    preguntados = []

    def preguntar(titulo, autor, voces):
        preguntados.append(titulo)
        return {'Libro 2': 'en'}.get(titulo)
    ai.repasar([libro(1), libro(2), libro(3), libro(4, idioma='ca')], ruta, hoy=date(2026, 12, 28), preguntar=preguntar)
    assert sorted(preguntados) == ['Libro 2', 'Libro 3']
    assert json.loads(ruta.read_text(encoding='utf-8')) == {'B000000001': 'latino', 'B000000002': 'en'}


def test_si_audible_frena_se_guarda_lo_hecho(tmp_path):
    ruta, veces = tmp_path / 'a.json', []

    def preguntar(*_):
        veces.append(1)
        if len(veces) == 2:
            raise ai.Frenado('429')
        return 'castellano'
    ai.repasar([libro(n) for n in range(1, 6)], ruta, preguntar=preguntar)
    assert len(json.loads(ruta.read_text(encoding='utf-8'))) == 1 and len(veces) == 2
