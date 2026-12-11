import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import resumenes_propios as rp  # noqa: E402

DATOS = ('En una aldea de la costa gallega, la farera Uxía Lema encuentra un cuaderno escondido bajo la escalera. '
         'Sus páginas recogen los nombres de once marineros desaparecidos en 1957 y obligan a su familia a revisar '
         'lo que siempre se contó sobre aquel naufragio.')
BUENO = ('Una novela situada en el litoral gallego. Uxía Lema, encargada de un faro, halla unas anotaciones sobre '
         'once hombres que se perdieron en el mar en 1957, y el hallazgo pone en duda el relato familiar del suceso.')


def libro(isbn, **extra):
    return {'id': isbn, 'isbn13': isbn, 'estado': 'publicado', 'titulo': 'El cuaderno del faro', 'autores': ['Ana Roel'], **extra}


def ficha():
    return rp.ficha_para(libro('9780000000001'), 'https://www.todostuslibros.com/libros/x', DATOS)


def test_resumen_con_redaccion_propia_se_acepta():
    assert rp.errores(ficha(), BUENO) == []


@pytest.mark.parametrize('texto, motivo', [
    (DATOS, 'calco'),
    (BUENO.replace('en 1957', 'en 1961'), 'cifras sin respaldo'),
    (BUENO.replace('Uxía Lema, encargada', 'La vecina de Pontevedra, encargada'), 'nombres sin respaldo'),
    (BUENO.replace('Una novela', 'Una novela trepidante'), 'valoración'),
    (BUENO.replace('Una novela', '¿Qué pasó? Una novela'), 'preguntas'),
])
def test_resumen_sin_respaldo_o_calcado_se_rechaza(texto, motivo):
    assert any(motivo in e for e in rp.errores(ficha(), texto))


def test_conversar_pide_correccion_y_se_queda_con_la_buena():
    turnos = []

    def enviar(pregunta, seguir):
        assert DATOS[:40] in pregunta
        turnos.append(seguir(json.dumps({'fichas': [{'id': '9780000000001', 'resumen': DATOS}]}), 1))
        turnos.append(seguir(json.dumps({'fichas': [{'id': '9780000000001', 'resumen': BUENO}]}), 2))

    buenos, malos = rp.conversar([ficha()], enviar)
    assert buenos == {'9780000000001': BUENO} and malos == {}
    assert 'calco' in turnos[0] and turnos[1] is None


def test_cola_ordena_por_impresiones_y_salta_lo_hecho():
    cat = {'libros': [libro('9780000000001'), libro('9780000000002'), libro('9780000000003'),
                      libro('9780000000004', sinopsis_breve='x' * 40)]}
    vistas = rp.impresiones({'todas_las_paginas': [
        {'keys': ['https://davidportodiaz.com/recomendaciones/libro-9780000000002/'], 'impressions': 5},
        {'keys': ['https://davidportodiaz.com/recomendaciones/libro-9780000000003/'], 'impressions': 90},
    ]})
    estado = {'9780000000001': {'resumen': BUENO}}
    assert [b['isbn13'] for b in rp.cola(cat, estado, vistas, date(2026, 12, 11))] == ['9780000000003', '9780000000002']
    estado = {'9780000000002': {'sin_datos': '2026-12-01'}, '9780000000003': {'rechazos': rp.INTENTOS}}
    assert [b['isbn13'] for b in rp.cola(cat, estado, vistas, date(2026, 12, 11))] == ['9780000000001']


def test_aplicar_no_pisa_una_sinopsis_que_llego_despues():
    cat = {'libros': [libro('9780000000001'), libro('9780000000002', sinopsis_breve='La de la editorial, llegada antes.')]}
    estado = {i: {'resumen': BUENO, 'fuente': 'https://ejemplo.es/x'} for i in ('9780000000001', '9780000000002')}
    assert rp.aplicar(cat, estado, date(2026, 12, 11)) == 1
    assert cat['libros'][0]['fecha_actualizacion'] == '2026-12-11' and 'fecha_actualizacion' not in cat['libros'][1]
    assert cat['libros'][0]['sinopsis_tipo'] == 'resumen_propio'
    assert cat['libros'][1]['sinopsis_breve'].startswith('La de la editorial')


@pytest.mark.parametrize('rama', [rp.RAMA_CARGA + '2026-12-11', rp.PREFIJO_RAMA + '20261211-150000'])
def test_publicar_espera_si_la_carga_o_la_anterior_siguen_abiertas(monkeypatch, rama):
    ordenes = []

    def gh(*args):
        ordenes.append(args[1])
        return json.dumps([{'number': 7, 'headRefName': rama, 'mergeStateStatus': 'BLOCKED'}])

    monkeypatch.setattr(rp, 'gh', gh)
    monkeypatch.setattr(rp, 'git', lambda *a, **k: pytest.fail('no debe tocar git'))
    assert rp.publicar() is None and ordenes == ['list']


def test_generar_guarda_sin_el_texto_de_la_fuente(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, 'ESTADO', tmp_path / 'estado.json')
    monkeypatch.setattr(rp, 'evidencia', lambda consulta, isbn: ('https://ejemplo.es/' + isbn, DATOS)
                        if isbn.endswith('1') else ())

    def enviar(pregunta, seguir):
        seguir(json.dumps({'fichas': [{'id': '9780000000001', 'resumen': BUENO}]}), 1)

    monkeypatch.setattr(rp, 'GSC', tmp_path / 'no.json')
    args = argparse.Namespace(libros=0)
    cat = {'libros': [libro('9780000000001'), libro('9780000000002')]}
    assert rp.generar(args, cat, consulta=lambda isbn: '', enviar=enviar) == 1
    guardado = (tmp_path / 'estado.json').read_text(encoding='utf-8')
    assert 'farera' not in guardado
    assert json.loads(guardado)['9780000000002'] == {'sin_datos': date.today().isoformat()}
