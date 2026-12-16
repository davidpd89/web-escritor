"""Contrato del controlador de fusión en serie (ADR 0008, F1): casos borde de la decisión, CI05 y CI08.

La decisión es una función pura sobre lo que GitHub dice en este momento; aquí se prueba sin red.
"""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('merge_controller', ROOT / 'scripts/merge_controller.py')
mc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mc)

ESPERADO = mc.leer_esperado()
REQ = ESPERADO['checks']
VERDE = [{'name': c, 'status': 'COMPLETED', 'conclusion': 'SUCCESS', 'startedAt': '2026-12-15T10:00:00Z'}
         for c in sorted(REQ)]


def pr(n, **k):
    base = {'number': n, 'isDraft': False, 'state': 'OPEN', 'labels': [{'name': 'ready-to-merge'}],
            'createdAt': f'2026-12-15T0{n % 10}:00:00Z', 'headRefName': f'rama-{n}', 'headRefOid': f'sha{n}',
            'mergeStateStatus': 'CLEAN', 'autoMergeRequest': None, 'statusCheckRollup': VERDE, 'behind': 0}
    base.update(k)
    return base


def decidir(prs, sombra=False, ruleset=None):
    return mc.decidir(prs, ruleset or {'checks': set(REQ), 'strict': False}, ESPERADO, sombra)


def acciones(prs, **k):
    return [(a['accion'], a.get('pr')) for a in decidir(prs, **k)]


def test_el_esperado_coincide_con_lo_que_vigila_la_puerta():
    assert len(REQ) == 10 and ESPERADO['strict'] is False


def test_verde_al_dia_y_clean_se_fusiona_con_la_cabeza_validada():
    [a] = decidir([pr(1)])
    assert (a['accion'], a['sha']) == ('fusionar', 'sha1')


def test_por_detras_de_main_se_actualiza_antes_de_esperar_checks():
    pendiente = [c for c in VERDE if c['name'] != 'lighthouse']
    assert acciones([pr(1, behind=3, statusCheckRollup=pendiente)]) == [('actualizar', 1)]


def test_checks_pendientes_esperan():
    pendiente = [c for c in VERDE if c['name'] != 'lighthouse']
    assert acciones([pr(1, statusCheckRollup=pendiente)]) == [('esperar', 1)]


def test_verde_pero_no_clean_espera():
    assert acciones([pr(1, mergeStateStatus='BLOCKED')]) == [('esperar', 1)]


def test_estado_sin_calcular_o_api_sin_behind_nunca_cuenta_como_exito():
    assert acciones([pr(1, mergeStateStatus='UNKNOWN')]) == [('esperar', 1)]
    assert acciones([pr(1, behind=None)]) == [('esperar', 1)]


def test_rojo_o_cancelado_se_aparta_y_se_pasa_a_la_siguiente():
    roja = [dict(c, conclusion='CANCELLED') if c['name'] == 'lighthouse' else c for c in VERDE]
    assert acciones([pr(1, statusCheckRollup=roja), pr(2)]) == [('apartar', 1), ('fusionar', 2)]


def test_rojo_se_aparta_aunque_vaya_por_detras():
    roja = [dict(c, conclusion='FAILURE') if c['name'] == 'Required merge gate' else c for c in VERDE]
    assert acciones([pr(1, behind=5, statusCheckRollup=roja)]) == [('apartar', 1)]


def test_conflicto_se_aparta():
    assert acciones([pr(1, mergeStateStatus='DIRTY'), pr(2)]) == [('apartar', 1), ('fusionar', 2)]


def test_en_serie_una_sola_accion_de_avance_por_pasada():
    """Dos PR verdes incompatibles: solo se toca la primera; la segunda se recalcula tras el nuevo main."""
    assert acciones([pr(1), pr(2), pr(3, behind=1)]) == [('fusionar', 1)]


def test_la_nocturna_va_primero_y_despues_la_mas_antigua():
    nocturna = pr(9, headRefName='automation/reading-catalogue-2026-12-15', createdAt='2026-12-15T23:00:00Z')
    assert acciones([pr(2), nocturna, pr(1)]) == [('fusionar', 9)]
    assert acciones([pr(2), pr(1)]) == [('fusionar', 1)]


def test_borrador_cerrada_o_sin_peticion_no_son_candidatas():
    prs = [pr(1, isDraft=True), pr(2, state='CLOSED'), pr(3, labels=[])]
    assert acciones(prs) == [('nada', None)]


def test_auto_merge_cuenta_solo_en_sombra():
    p = pr(1, labels=[], autoMergeRequest={'mergeMethod': 'SQUASH'})
    assert acciones([p]) == [('nada', None)]
    assert decidir([p], sombra=True)[0]['origen'] == 'auto-merge'


def test_ci08_ruleset_cambiado_detiene_sin_fusionar():
    assert acciones([pr(1)], ruleset={'checks': REQ | {'nuevo'}, 'strict': False}) == [('detenido', None)]
    assert acciones([pr(1)], ruleset={'checks': REQ - {'lighthouse'}, 'strict': False}) == [('detenido', None)]
    assert acciones([pr(1)], ruleset={'checks': set(REQ), 'strict': True}) == [('detenido', None)]


def test_fusiona_sin_admin_con_cabeza_fija_y_update_branch_con_sha_esperado():
    texto = (ROOT / 'scripts/merge_controller.py').read_text(encoding='utf-8')
    assert "'--match-head-commit'" in texto and "expected_head_sha=" in texto
    assert '--admin' not in texto


def test_ci05_nadie_mas_fusiona_con_admin():
    """Solo el controlador fusiona saltándose nada; ningún script ni workflow usa `gh pr merge --admin`."""
    culpables = []
    for ruta in [*ROOT.glob('scripts/**/*.py'), *ROOT.glob('scripts/**/*.sh'), *ROOT.glob('scripts/**/*.mjs'),
                 *ROOT.glob('.github/workflows/*.yml')]:
        texto = ruta.read_text(encoding='utf-8', errors='replace')
        if re.search(r'pr\s+merge[^\n]*--admin', texto):
            culpables.append(str(ruta.relative_to(ROOT)))
    assert not culpables, f'fusionan con --admin fuera del controlador: {culpables}'


def test_workflow_en_sombra_no_puede_escribir():
    wf = (ROOT / '.github/workflows/merge-controller.yml').read_text(encoding='utf-8')
    assert "cancel-in-progress: false" in wf
    assert re.search(r'^permissions:\s*\n\s+contents: read\s*\n\s+pull-requests: read', wf, re.M)
    assert "vars.MERGE_CONTROLLER_MODO" in wf
    # En modo real el token es el de la App: lo que fusiona GITHUB_TOKEN no dispara el despliegue de main.
    assert 'app_token.mjs' in wf
    # GitHub descarta los cron: la pasada también arranca por push a main y al terminar la puerta obligatoria.
    on = wf.split('\npermissions:')[0]
    assert re.search(r"^  push:\s*\n\s+branches: \[main\]", on, re.M)
    assert re.search(
        r"^  workflow_run:\s*\n\s+workflows: \['Required merge gate'\]\s*\n\s+types: \[completed\]", on, re.M)
    # Con esos disparadores, el token sigue siendo de solo lectura (permisos globales y ningún job los amplía).
    assert not re.search(r'(contents|pull-requests|actions|issues|checks): write', wf.split('\njobs:')[0])
    assert not re.search(r'^\s+permissions:\s*\n(\s+[\w-]+: .*\n)*?\s+[\w-]+: write', wf.split('\njobs:')[1], re.M)


def test_esperado_es_json_valido():
    d = json.loads((ROOT / 'config/ruleset-esperado.json').read_text(encoding='utf-8'))
    assert sorted(d['required_status_checks']) == d['required_status_checks']
