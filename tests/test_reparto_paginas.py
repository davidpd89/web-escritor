"""Las fichas se pintan en varios procesos: mismo resultado y mismo orden que en serie (31/12)."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reparto  # noqa: E402

solo_linux = pytest.mark.skipif(not sys.platform.startswith('linux'), reason='el reparto usa fork, solo en Linux')


def test_en_serie_si_hay_pocas_paginas():
    assert reparto.procesos_libres(reparto.MINIMO - 1) == 1
    assert list(reparto.repartir(range(5), lambda n: n * 2)) == [0, 2, 4, 6, 8]


@solo_linux
def test_reparte_en_orden_y_con_los_objetos_heredados():
    tareas = [{'id': n} for n in range(500)]
    propios = {id(t) for t in tareas}
    padre = os.getpid()
    salidas = list(reparto.repartir(tareas, lambda t: (t['id'], id(t) in propios, os.getpid() != padre), procesos=2))
    assert [n for n, _, _ in salidas] == list(range(500))
    assert all(propio for _, propio, _ in salidas)
    assert sum(fuera for _, _, fuera in salidas) == 500 - reparto.EN_CASA


@solo_linux
def test_si_un_proceso_muere_se_termina_en_serie(capfd):
    padre = os.getpid()

    def pinta(n):
        if n == 300 and os.getpid() != padre:
            os._exit(1)
        return n

    assert list(reparto.repartir(range(500), pinta, procesos=2)) == list(range(500))
    assert 'Reparto cortado' in capfd.readouterr().err


@solo_linux
def test_un_error_de_datos_llega_con_su_motivo():
    def pinta(n):
        if n == 200:
            raise ValueError('Libro roto')
        return n

    with pytest.raises(ValueError, match='Libro roto'):
        list(reparto.repartir(range(500), pinta, procesos=2))


@solo_linux
def test_lo_escrito_por_los_hijos_queda_en_disco(tmp_path):
    def escribe(n):
        carpeta = tmp_path / str(n % 7)
        carpeta.mkdir(exist_ok=True)
        (carpeta / f'{n}.txt').write_text(str(n), encoding='utf-8')

    assert list(reparto.repartir(range(500), escribe, procesos=2)) == [None] * 500
    assert sorted(int(p.read_text(encoding='utf-8')) for p in tmp_path.rglob('*.txt')) == list(range(500))


def test_en_windows_va_en_serie(monkeypatch):
    monkeypatch.setattr(reparto.sys, 'platform', 'win32')
    assert reparto.procesos_libres(reparto.MINIMO) == 1
