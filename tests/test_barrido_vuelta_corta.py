"""Vuelta corta del barrido: solo por fecha y mientras haya algo reciente; la completa, cada 30 días (02/01/2027)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_barrido  # noqa: E402

HOY = '2027-01-05T00:10:00'


def coordinador(**est):
    return amazon_barrido.Coordinador(est, lambda fila: None, fecha=lambda: HOY)


def corto(**hojas):
    return coordinador(vuelta={'n': 5, 'inicio': HOY, 'corta': True}, completa_fin='2027-01-04T00:00:00',
                       arbol={amazon_barrido.RAIZ: {'nombre': 'Libros', 'padre': None}}, hojas=hojas)


def pagina(fecha, ultima=75):
    return {'tarjetas': [{'asin': 'B000000001', 'fecha': fecha}], 'ultima_pagina': ultima, 'siguiente': True}


def cola(c):
    return {(nodo, p) for *_, nodo, p in c.cola}


def test_solo_pide_la_siguiente_mientras_hay_algo_reciente():
    c = corto()
    c.cola.clear()
    c.anotar('1', 1, pagina('3 de marzo de 2027'))
    assert cola(c) == {('1', 2)}  # ni las 74 restantes ni los otros órdenes
    c.cola.clear()
    c.anotar('1', 2, pagina('1 de mayo de 2019'))
    assert not cola(c) and 'sigue' not in c.hojas['1']


def test_al_reiniciar_sigue_por_donde_iba():
    c = corto(**{'1': {'ultima': 9, 'sigue': 4}})
    c.hechas.add(('1', 1))
    c.cola.clear()
    c.sembrar()
    assert ('1', 4) in cola(c) and ('1', 2) not in cola(c)


def test_tras_una_completa_toca_corta_y_al_mes_otra_completa():
    c = coordinador(vuelta={'n': 4, 'inicio': '2026-12-30T00:00:00'})
    c.nueva_vuelta()
    assert c.corta() and c.est['completa_fin'] == HOY
    c = coordinador(vuelta={'n': 40, 'inicio': '2027-01-04T00:00:00', 'corta': True}, completa_fin='2026-12-01T00:00:00')
    c.nueva_vuelta()
    assert not c.corta()
