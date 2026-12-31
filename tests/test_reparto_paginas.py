"""Las fichas se pintan en varios procesos: mismo resultado y mismo orden que en serie (31/12)."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue_reparto', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder  # los procesos hijos buscan la función por el nombre del módulo
spec.loader.exec_module(builder)
solo_linux = pytest.mark.skipif(not sys.platform.startswith('linux'), reason='el reparto usa fork, solo en Linux')


def test_en_serie_si_hay_pocas_paginas():
    assert builder.procesos_para_pintar(builder.REPARTO_MINIMO - 1) == 1
    assert list(builder.pinta_repartido(range(5), lambda n: n * 2)) == [0, 2, 4, 6, 8]


@solo_linux
def test_reparte_en_orden_y_con_los_objetos_heredados():
    tareas = [{'id': n} for n in range(500)]
    propios = {id(t) for t in tareas}
    padre = os.getpid()
    salidas = list(builder.pinta_repartido(tareas, lambda t: (t['id'], id(t) in propios, os.getpid() != padre), procesos=2))
    assert [n for n, _, _ in salidas] == list(range(500))
    assert all(propio for _, propio, _ in salidas)
    assert sum(fuera for _, _, fuera in salidas) == 500 - builder.REPARTO_EN_CASA


@solo_linux
def test_si_un_proceso_muere_se_termina_en_serie(capfd):
    padre = os.getpid()

    def pinta(n):
        if n == 300 and os.getpid() != padre:
            os._exit(1)
        return n

    assert list(builder.pinta_repartido(range(500), pinta, procesos=2)) == list(range(500))
    assert 'Reparto cortado' in capfd.readouterr().err


@solo_linux
def test_un_error_de_datos_llega_con_su_motivo():
    def pinta(n):
        builder.require(n != 200, 'Libro roto')
        return n

    with pytest.raises(builder.ValidationError, match='Libro roto'):
        list(builder.pinta_repartido(range(500), pinta, procesos=2))


def test_sin_registrar_se_pinta_en_serie(monkeypatch):
    monkeypatch.setattr(builder.sys, 'platform', 'linux')
    monkeypatch.delitem(sys.modules, spec.name)
    assert builder.procesos_para_pintar(builder.REPARTO_MINIMO) == 1
