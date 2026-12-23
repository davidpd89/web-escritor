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


class _Hecho:
    def __init__(self, rc=0, out='', err=''):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _gh_falso(monkeypatch, estados, merge):
    """estados: lo que contesta `gh pr view` en cada llamada; merge: resultado de `gh pr merge` o una excepción."""
    llamadas = []

    def run(cmd, **kw):
        llamadas.append(cmd[2])
        assert kw.get('timeout') and kw.get('stdin') is er.subprocess.DEVNULL, 'gh sin plazo o con la entrada heredada'
        if cmd[2] == 'view':
            return _Hecho(out=estados.pop(0) + '\n')
        if isinstance(merge, BaseException):
            raise merge
        return merge

    monkeypatch.setattr(er.proceso, 'run', run)
    return llamadas


def test_fusionar_ya_fusionada_por_el_auto_merge_no_llama_a_merge(monkeypatch):
    """23/12: cuatro vigilantes seguían vivos horas después de que el auto-merge fusionara su PR."""
    llamadas = _gh_falso(monkeypatch, ['MERGED'], _Hecho(rc=1))
    assert er.fusionar(5) == 0
    assert llamadas == ['view']


def test_fusionar_sin_respuesta_de_gh_no_cuelga(monkeypatch):
    _gh_falso(monkeypatch, ['OPEN', 'OPEN'], er.subprocess.TimeoutExpired('gh', 300))
    assert er.fusionar(5) == 3


def test_fusionar_falla_pero_entretanto_se_fusiono(monkeypatch):
    _gh_falso(monkeypatch, ['OPEN', 'MERGED'], _Hecho(rc=1, err='already merged'))
    assert er.fusionar(5) == 0


def test_fusionar_bien(monkeypatch):
    llamadas = _gh_falso(monkeypatch, ['OPEN'], _Hecho())
    assert er.fusionar(5) == 0
    assert llamadas == ['view', 'merge']


def test_checks_sin_respuesta_es_pendiente(monkeypatch):
    def run(cmd, **kw):
        raise er.subprocess.TimeoutExpired('gh', 300)
    monkeypatch.setattr(er.proceso, 'run', run)
    assert er.estado(1, REQ) == ([], sorted(REQ))
