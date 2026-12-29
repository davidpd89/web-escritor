"""El hilo del barrido rápido vuelve a arrancar si cae (28/12, avisos lote 2349: parado 15 h por una excepción)."""
import importlib.util
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_amazon_audit_vigilado', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_una_excepcion_no_para_el_barrido():
    llamadas = []

    def barrer(horas=None, parar=None, **kw):
        llamadas.append((horas, kw))
        if len(llamadas) < 3:
            raise PermissionError('Acceso denegado')

    parar = threading.Event()
    audit.barrer_vigilado(barrer, parar, horas=None, espera=0, pestanas=1)
    assert len(llamadas) == 3 and all(kw == {'pestanas': 1} for _, kw in llamadas)


def test_relanza_solo_con_las_horas_que_quedan_y_respeta_parar():
    t = [0.0]
    vistas = []

    def barrer(horas=None, parar=None, **kw):
        vistas.append(horas)
        t[0] += 1800  # media hora y cae
        raise RuntimeError('pestaña')

    audit.barrer_vigilado(barrer, threading.Event(), horas=1, espera=0, reloj=lambda: t[0])
    assert vistas == [1.0, 0.5]

    parar = threading.Event()
    parar.set()
    audit.barrer_vigilado(lambda **kw: vistas.append('no'), parar, horas=1, espera=0)
    assert 'no' not in vistas


def test_la_primera_vez_pasa_las_horas_pedidas_tal_cual():
    """29/12 (main-contratos rojo): con un reloj fino (Linux) restar el reloj daba 23.4999… y no 23.5."""
    t = [0.0]

    def reloj():
        t[0] += 0.001
        return t[0]

    vistas = []
    audit.barrer_vigilado(lambda horas=None, parar=None, **kw: vistas.append(horas), threading.Event(), horas=23.5,
                          espera=0, reloj=reloj)
    assert vistas == [23.5]
