"""Solo lo obligatorio decide: un no obligatorio en rojo o pendiente no frena la fusión (07/12, #1934)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('esperar_requeridos', ROOT / 'scripts/esperar_requeridos.py')
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)
REQ = {'Required merge gate', 'lighthouse'}


def con(checks, monkeypatch):
    monkeypatch.setattr(er, '_checks', lambda pr: json.dumps(checks))
    return er.estado(1, REQ)


def test_no_obligatorio_rojo_o_pendiente_no_frena(monkeypatch):
    assert con([{'name': 'Required merge gate', 'bucket': 'pass'}, {'name': 'lighthouse', 'bucket': 'pass'},
                {'name': 'recommendations', 'bucket': 'fail'}, {'name': 'check-links', 'bucket': 'pending'}],
               monkeypatch) == ([], [])


def test_obligatorio_rojo_se_nombra(monkeypatch):
    assert con([{'name': 'Required merge gate', 'bucket': 'fail'}, {'name': 'lighthouse', 'bucket': 'pass'}],
               monkeypatch) == (['Required merge gate'], [])


def test_obligatorio_aun_sin_aparecer_es_pendiente(monkeypatch):
    """El vigilante del 07/12 dio FIN con 0 checks: sin checks no hay verde."""
    assert con([], monkeypatch) == ([], sorted(REQ))


def test_relanzado_en_verde_gana_al_rojo_viejo(monkeypatch):
    assert con([{'name': 'lighthouse', 'bucket': 'fail'}, {'name': 'lighthouse', 'bucket': 'pass'},
                {'name': 'Required merge gate', 'bucket': 'pass'}], monkeypatch) == ([], [])


def test_cancelado_por_concurrencia_es_pendiente_no_rojo(monkeypatch):
    """08/12: un push nuevo cancela el run viejo; el vigilante no debe darlo por rojo."""
    assert con([{'name': 'Required merge gate', 'bucket': 'cancel'}, {'name': 'lighthouse', 'bucket': 'pass'}],
               monkeypatch) == ([], ['Required merge gate'])


def test_puerta_previa_avisa_de_lo_generado_y_lo_lento():
    texto = (ROOT / 'scripts/puerta_previa.py').read_text(encoding='utf-8')
    assert "rc == 124" in texto and 'LEE_GENERADO.search(salida)' in texto
    assert "entorno['PYTHONUTF8'] = '1'" in texto
