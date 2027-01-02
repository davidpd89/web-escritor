"""El barrido da una vuelta al día (David, 02/01/2027): terminada la de hoy, espera a mañana."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_barrido  # noqa: E402
import pulso  # noqa: E402


def coordinador(inicio, ahora):
    est = {'vuelta': {'n': 4, 'inicio': inicio}}
    return amazon_barrido.Coordinador(est, lambda fila: None, fecha=lambda: ahora)


def test_no_empieza_otra_el_mismo_dia():
    assert not coordinador('2027-01-02T00:42:40', '2027-01-02T21:00:00').toca_otra_vuelta()


def test_al_dia_siguiente_si():
    assert coordinador('2027-01-02T00:42:40', '2027-01-03T00:10:00').toca_otra_vuelta()


def test_el_pulso_entiende_la_espera():
    linea = '21:00:00 vuelta de hoy terminada, la siguiente mañana; vuelta 4 páginas 9'
    assert re.search(pulso.PAUSAS['altas-en-pausa'], linea, re.M)
    assert not re.search(pulso.PATRONES['barrido'], linea, re.M)
