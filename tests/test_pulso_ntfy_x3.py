"""Una recuperación breve no debe reiniciar el margen de avisos al móvil."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import pulso


def test_recaida_se_deduplica_tres_horas_aunque_cambien_las_cifras():
    t = dt.datetime(2026, 12, 17, 12, tzinfo=dt.timezone.utc)
    caidos, _, estado = pulso.decidir_avisos({'a': (False, '2 pendientes')}, {}, t)
    assert len(caidos) == 1
    _, _, estado = pulso.decidir_avisos({'a': (True, 'bien')}, estado, t + dt.timedelta(minutes=5))
    caidos, _, estado = pulso.decidir_avisos({'a': (False, '7 pendientes')}, estado, t + dt.timedelta(hours=1))
    assert caidos == []
    caidos, _, _ = pulso.decidir_avisos({'a': (False, '8 pendientes')}, estado, t + dt.timedelta(hours=3))
    assert caidos == [('a', '8 pendientes')]


def test_causas_distintas_no_se_silencian_entre_si():
    t = dt.datetime(2026, 12, 17, 12, tzinfo=dt.timezone.utc)
    _, _, estado = pulso.decidir_avisos({'a': (False, 'mal')}, {}, t)
    caidos, _, _ = pulso.decidir_avisos({'a': (False, 'mal'), 'b': (False, 'mal')}, estado, t)
    assert caidos == [('b', 'mal')]


def test_solo_lo_que_hace_david_llega_al_movil(tmp_path, monkeypatch):
    """24/12: 50 avisos al día al móvil sin nada que él pudiera hacer. El resto, a la bandeja que revisa un trabajador."""
    enviados = []
    monkeypatch.setattr(pulso.urllib.request, 'urlopen', lambda *a, **k: enviados.append(a) or __import__('io').BytesIO())
    monkeypatch.setattr(pulso, 'BANDEJA', tmp_path / 'avisos')
    monkeypatch.setenv('PULSO_NTFY_TOPIC', 'tema-de-prueba')
    assert pulso.ntfy('Pulso: 1 proceso(s) parados', '• tarea «x»: parada') is True
    assert enviados == []
    fila, = (tmp_path / 'avisos' / 'bandeja.jsonl').read_text(encoding='utf-8').splitlines()
    assert '«x»: parada' in fila and '"origen": "pulso"' in fila
    assert pulso.ntfy_david('Copilot sin sesión', 'entra') is True
    assert len(enviados) == 1


def test_sin_bandeja_en_actions_no_falla(tmp_path, monkeypatch):
    monkeypatch.setattr(pulso, 'BANDEJA', tmp_path / 'no-existe' / 'avisos')
    assert pulso.ntfy('a', 'b') is True
    assert not (tmp_path / 'no-existe').exists()
