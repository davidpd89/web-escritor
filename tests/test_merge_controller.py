"""Contrato del controlador de fusión en serie (ADR 0008, F1): casos borde de la decisión, CI05 y CI08.

La decisión es una función pura sobre lo que GitHub dice en este momento; aquí se prueba sin red.
"""
import datetime as dt
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('merge_controller', ROOT / 'scripts/merge_controller.py')
mc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mc)

ESPERADO = mc.leer_esperado()
REQ = ESPERADO['checks']
VERDE = [{'name': c, 'status': 'COMPLETED', 'conclusion': 'SUCCESS', 'startedAt': '2026-12-15T10:00:00Z'}
         for c in sorted(REQ)]


@pytest.fixture(autouse=True)
def en_sombra(monkeypatch):
    # Con MERGE_CONTROLLER_MODO=real en el entorno, las pruebas de main() llamarían a GitHub.
    monkeypatch.delenv('MERGE_CONTROLLER_MODO', raising=False)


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
    assert len(REQ) == 2 and ESPERADO['strict'] is False


def test_verde_al_dia_y_clean_se_fusiona_con_la_cabeza_validada():
    [a] = decidir([pr(1)])
    assert (a['accion'], a['sha']) == ('fusionar', 'sha1')


def test_por_detras_de_main_se_actualiza_antes_de_esperar_checks():
    pendiente = [c for c in VERDE if c['name'] != 'public-artifact-contract']
    assert acciones([pr(1, behind=3, statusCheckRollup=pendiente)]) == [('actualizar', 1)]


def test_checks_pendientes_esperan():
    pendiente = [c for c in VERDE if c['name'] != 'public-artifact-contract']
    assert acciones([pr(1, statusCheckRollup=pendiente)]) == [('esperar', 1)]


def test_verde_pero_no_clean_espera():
    assert acciones([pr(1, mergeStateStatus='BLOCKED')]) == [('esperar', 1)]


def test_estado_sin_calcular_o_api_sin_behind_nunca_cuenta_como_exito():
    assert acciones([pr(1, mergeStateStatus='UNKNOWN')]) == [('esperar', 1)]
    assert acciones([pr(1, behind=None)]) == [('esperar', 1)]


def test_rojo_o_cancelado_se_aparta_y_se_pasa_a_la_siguiente():
    roja = [dict(c, conclusion='CANCELLED') if c['name'] == 'public-artifact-contract' else c for c in VERDE]
    assert acciones([pr(1, statusCheckRollup=roja), pr(2)]) == [('apartar', 1), ('fusionar', 2)]


def test_rojo_sobre_base_vieja_se_actualiza_y_detiene_el_avance():
    roja = [dict(c, conclusion='FAILURE') if c['name'] == 'public-artifact-contract' else c for c in VERDE]
    [a] = decidir([pr(1, behind=5, statusCheckRollup=roja), pr(2)])
    assert a['accion'] == 'actualizar'
    assert a['motivo'] == 'rojo sobre base vieja: revalidar'
    assert a['sha'] == 'sha1'


def test_rojo_real_se_aparta_en_la_siguiente_pasada_al_dia():
    roja = [dict(c, conclusion='FAILURE') if c['name'] == 'public-artifact-contract' else c for c in VERDE]
    assert acciones([pr(1, behind=0, statusCheckRollup=roja), pr(2)]) == [('apartar', 1), ('fusionar', 2)]


# ---- inanición de la cabeza (fusion-015): plazo = p90 de la CI medida; la cabeza cede y recupera el turno

AHORA = dt.datetime(2026, 12, 17, 20, 0, tzinfo=dt.timezone.utc)


def hace(minutos):
    return (AHORA - dt.timedelta(minutes=minutos)).strftime('%Y-%m-%dT%H:%M:%SZ')


def verde_en(ini_min, dur_min):
    """Obligatorios verdes que empezaron hace `ini_min` y tardaron `dur_min` en total."""
    return [{'name': c, 'status': 'COMPLETED', 'conclusion': 'SUCCESS', 'startedAt': hace(ini_min),
             'completedAt': hace(ini_min - dur_min)} for c in sorted(REQ)]


def pendiente_desde(minutos):
    """Un obligatorio sin terminar: la última actividad de la cabeza es el inicio del check."""
    return [dict(c, startedAt=hace(minutos), completedAt=hace(minutos)) for c in VERDE
            if c['name'] != 'public-artifact-contract']


def decidir_a(prs, **k):
    return mc.decidir(prs, {'checks': set(REQ), 'strict': False}, ESPERADO, False, ahora=AHORA)


def acc(prs):
    return [(a['accion'], a.get('pr')) for a in decidir_a(prs)]


def test_plazo_ci_es_el_p90_de_lo_medido_y_sin_muestras_no_hay_plazo():
    assert mc.plazo_ci([pr(1)], REQ) is None  # VERDE sin completedAt: nada que medir
    muestras = [pr(n, statusCheckRollup=verde_en(300, d)) for n, d in enumerate([10, 20, 30, 40, 100], start=1)]
    assert mc.plazo_ci(muestras, REQ) == dt.timedelta(minutes=100)
    solo_rojas = [pr(1, statusCheckRollup=[dict(c, conclusion='FAILURE') for c in verde_en(300, 5)])]
    assert mc.plazo_ci(solo_rojas, REQ) is None  # un rojo corto no acorta el plazo


def test_cabeza_bloqueada_cede_el_turno_a_la_siguiente_apta():
    """#1 espera un check que nunca termina desde hace 3 h (plazo 30 min): #2 verde y al día avanza."""
    cabeza = pr(1, statusCheckRollup=pendiente_desde(180))
    siguiente = pr(2, statusCheckRollup=verde_en(300, 30))
    [ceder, fusionar] = decidir_a([cabeza, siguiente])
    assert (ceder['accion'], ceder['pr'], fusionar['accion'], fusionar['pr']) == ('ceder', 1, 'fusionar', 2)
    assert 'sin avanzar desde hace 180 min' in ceder['motivo'] and 'p90: 30 min' in ceder['motivo']
    assert 'cede el turno a #2' in ceder['motivo'] and 'pendiente public-artifact-contract' in ceder['motivo']


def test_cabeza_estancada_en_actualizar_sin_efecto_tambien_cede():
    cabeza = pr(1, behind=2, statusCheckRollup=verde_en(300, 30))  # update-branch no cambia su SHA ni sus checks
    assert acc([cabeza, pr(2, statusCheckRollup=verde_en(300, 30))]) == [('ceder', 1), ('fusionar', 2)]


def test_la_cabeza_recupera_el_turno_cuando_cambia_su_sha_o_su_estado():
    siguiente = pr(2, statusCheckRollup=verde_en(300, 30))
    estancada = pr(1, statusCheckRollup=pendiente_desde(180))
    assert acc([estancada, siguiente]) == [('ceder', 1), ('fusionar', 2)]
    # SHA nuevo: commit reciente y checks nuevos que empiezan; ya no cede y, esperando, retiene el turno.
    nueva = pr(1, headRefOid='sha1b', commitFecha=hace(1), statusCheckRollup=pendiente_desde(1))
    assert acc([nueva, siguiente]) == [('esperar', 1)]
    # Mismo SHA pero un check terminó hace poco: estado distinto, mantiene el turno.
    moviendose = pr(1, statusCheckRollup=pendiente_desde(180)[:-1] + [dict(pendiente_desde(180)[-1], completedAt=hace(2))])
    assert acc([moviendose, siguiente]) == [('esperar', 1)]
    # Y en cuanto esté verde, la cabeza (la primera) se fusiona antes que la siguiente.
    assert acc([pr(1, statusCheckRollup=verde_en(10, 8)), siguiente]) == [('fusionar', 1)]


def test_una_sola_pr_sin_regresion_aunque_este_estancada():
    sola = pr(1, statusCheckRollup=pendiente_desde(600))
    assert acc([sola]) == [('esperar', 1)]
    # Sin muestras de duración no hay plazo: la cabeza que espera sigue reteniendo la cola como antes.
    assert acc([sola, pr(2)]) == [('esperar', 1)]


def test_si_la_siguiente_tampoco_puede_avanzar_la_cabeza_conserva_su_decision():
    cabeza = pr(1, statusCheckRollup=pendiente_desde(180))
    otra = pr(2, statusCheckRollup=pendiente_desde(5))
    verde = pr(9, labels=[], statusCheckRollup=verde_en(300, 30))  # solo aporta la muestra del plazo
    assert acc([cabeza, otra, verde]) == [('esperar', 1)]


def test_tras_una_cabeza_estancada_se_sigue_buscando_mas_alla_de_las_que_solo_esperan():
    """Codex P2 (#2547/#2613): #1 estancada, #2 con checks recién empezados y #3 verde: avanza #3."""
    cabeza = pr(1, statusCheckRollup=pendiente_desde(180))
    otra = pr(2, statusCheckRollup=pendiente_desde(5))
    verde = pr(3, statusCheckRollup=verde_en(300, 30))
    assert acc([cabeza, otra, verde]) == [('ceder', 1), ('fusionar', 3)]


def test_apartar_sigue_su_camino_con_una_cabeza_estancada_delante():
    dirty = pr(2, mergeStateStatus='DIRTY')
    cabeza = pr(1, statusCheckRollup=pendiente_desde(180))
    resultado = acc([cabeza, dirty, pr(3, statusCheckRollup=verde_en(300, 30))])
    assert resultado == [('apartar', 2), ('ceder', 1), ('fusionar', 3)]


def test_ruleset_efectivo_excluye_desactivados_y_otras_ramas(monkeypatch):
    from types import SimpleNamespace

    def regla(contexto, strict=False):
        return {'type': 'required_status_checks', 'parameters': {
            'required_status_checks': [{'context': contexto}],
            'strict_required_status_checks_policy': strict}}

    # El endpoint antiguo enumera también reglas desactivadas y de otras ramas.
    respuestas = {
        f'repos/{mc.REPO}/rulesets': [
            {'id': 1, 'enforcement': 'active'}, {'id': 2, 'enforcement': 'disabled'},
            {'id': 3, 'enforcement': 'active'}],
        f'repos/{mc.REPO}/rulesets/1': {'rules': [regla('vigente')]},
        f'repos/{mc.REPO}/rulesets/2': {'rules': [regla('desactivado', True)]},
        f'repos/{mc.REPO}/rulesets/3': {'rules': [regla('otra-rama', True)]},
        f'repos/{mc.REPO}/rules/branches/main': [
            {'type': 'deletion'}, regla('vigente'), regla('otro-vigente', True)]}
    llamadas = []

    def gh(*args):
        llamadas.append(args)
        return SimpleNamespace(stdout=json.dumps(respuestas[args[1]]))

    monkeypatch.setattr(mc.cola, 'gh', gh)
    assert mc.leer_ruleset() == {'checks': {'vigente', 'otro-vigente'}, 'strict': True}
    assert llamadas == [('api', f'repos/{mc.REPO}/rules/branches/main')]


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


def test_no_fusionar_excluye_aunque_lleve_ready_to_merge_y_lo_explica():
    vetada = pr(1, labels=[{'name': 'ready-to-merge'}, {'name': 'no-fusionar'}])
    [a, b] = decidir([vetada, pr(2)])
    assert (a['accion'], a['pr']) == ('fusionar', 2)
    assert (b['accion'], b['pr']) == ('excluir', 1) and 'no-fusionar' in b['motivo']
    assert [x['accion'] for x in decidir([vetada])] == ['nada', 'excluir']
    con_auto = pr(3, labels=[{'name': 'no-fusionar'}], autoMergeRequest={'mergeMethod': 'SQUASH'})
    assert [x['accion'] for x in decidir([con_auto], sombra=True)] == ['nada', 'excluir']


def test_las_ramas_automation_del_bot_siguen_siendo_candidatas():
    assert acciones([pr(1, headRefName='automation/reading-catalogue-1')]) == [('fusionar', 1)]


def test_auto_merge_cuenta_solo_en_sombra():
    p = pr(1, labels=[], autoMergeRequest={'mergeMethod': 'SQUASH'})
    assert acciones([p]) == [('nada', None)]
    assert decidir([p], sombra=True)[0]['origen'] == 'auto-merge'


def test_ci08_ruleset_cambiado_detiene_sin_fusionar():
    assert acciones([pr(1)], ruleset={'checks': REQ | {'nuevo'}, 'strict': False}) == [('detenido', None)]
    assert acciones([pr(1)], ruleset={'checks': REQ - {'public-artifact-contract'}, 'strict': False}) == [('detenido', None)]
    assert acciones([pr(1)], ruleset={'checks': set(REQ), 'strict': True}) == [('detenido', None)]


def test_no_fusiona_si_main_avanzo_desde_la_lectura(monkeypatch):
    from types import SimpleNamespace
    llamadas = []

    def gh_con(atras):
        def gh(*args, check=True):
            llamadas.append(args)
            return SimpleNamespace(stdout=atras if args[0] == 'api' else '', stderr='', returncode=0)
        return gh

    accion = {'accion': 'fusionar', 'pr': 7, 'sha': 'sha7'}
    for atras in ('2', ''):  # main avanzó, o la API no lo dice: no se fusiona
        llamadas.clear()
        monkeypatch.setattr(mc.cola, 'gh', gh_con(atras))
        assert mc.ejecutar(dict(accion)).startswith('aplazada')
        assert [a[0] for a in llamadas] == ['api']
    llamadas.clear()
    monkeypatch.setattr(mc.cola, 'gh', gh_con('0'))
    assert mc.ejecutar(dict(accion)) == 'ok'
    assert llamadas[0] == ('api', f'repos/{mc.REPO}/compare/main...sha7', '-q', '.behind_by')
    assert llamadas[1][:2] == ('pr', 'merge')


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
    # workflow_run, solo para la carga de libros en main (pausar y reanudar); la puerta de una PR lo lanza por dispatch.
    sin_comentarios = '\n'.join(l for l in on.splitlines() if not l.lstrip().startswith('#'))
    assert re.search(r"^  workflow_run:\n    workflows: \['Reading catalogue intake'\]\n"
                     r"    types: \[in_progress, completed\]\n    branches: \[main\]$", sin_comentarios, re.M)
    assert re.search(r"^  workflow_dispatch:", sin_comentarios, re.M)
    # Con esos disparadores, el token sigue siendo de solo lectura (permisos globales y ningún job los amplía).
    assert not re.search(r'(contents|pull-requests|actions|issues|checks): write', wf.split('\njobs:')[0])
    assert not re.search(r'^\s+permissions:\s*\n(\s+[\w-]+: .*\n)*?\s+[\w-]+: write', wf.split('\njobs:')[1], re.M)


def test_puerta_dispara_el_controlador_con_dispatch_y_actions_write_solo_en_ese_job():
    """ADR 0008 F1: al acabar en verde la puerta, un job final lanza el controlador sobre main (workflow_dispatch)."""
    import yaml
    wf = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))
    job = wf['jobs']['disparar-controlador']
    assert job['needs'] == 'required-merge-gate'
    assert "needs.required-merge-gate.result == 'success'" in job['if']
    assert job['permissions'] == {'actions': 'write'}
    cmds = [p['run'] for p in job['steps']]
    assert cmds == ['gh workflow run merge-controller.yml --ref main --repo "$GITHUB_REPOSITORY"']
    assert job['steps'][0]['env'] == {'GH_TOKEN': '${{ secrets.GITHUB_TOKEN }}'}
    # Ningún otro job tiene escritura y este no hace checkout (no ejecuta código de la PR).
    assert wf['permissions'].get('actions') == 'read'
    for nombre, otro in wf['jobs'].items():
        if nombre != 'disparar-controlador':
            assert 'write' not in (otro.get('permissions') or {}).values(), nombre
    assert not any('uses' in p for p in job['steps'])


def test_esperado_es_json_valido():
    d = json.loads((ROOT / 'config/ruleset-esperado.json').read_text(encoding='utf-8'))
    assert sorted(d['required_status_checks']) == d['required_status_checks']


# ---------------------------------------------------------------- PR huérfanas (19/12, #2516)

AHORA = dt.datetime(2026, 12, 19, 12, 0, tzinfo=dt.timezone.utc)
ROJO = [dict(c, conclusion='FAILURE') if c['name'] == sorted(REQ)[0] else c for c in VERDE]


def huerfana(n=1, **k):
    base = pr(n, labels=[], headRefName='automation/reading-catalogue-textos-2026-12-18',
              createdAt='2026-12-19T09:00:00Z', commitFecha='2026-12-19T10:00:00Z')
    base.update(k)
    return base


def regen(creada, status='completed', conclusion='failure'):
    return {'displayTitle': 'Regenerar PR #1', 'status': status, 'conclusion': conclusion, 'createdAt': creada}


def test_huerfana_es_pr_del_bot_sin_auto_merge_ni_etiqueta_con_mas_de_una_hora():
    assert mc.es_huerfana(huerfana(), AHORA)
    assert not mc.es_huerfana(huerfana(createdAt='2026-12-19T11:30:00Z'), AHORA)
    assert not mc.es_huerfana(huerfana(autoMergeRequest={'mergeMethod': 'SQUASH'}), AHORA)
    assert not mc.es_huerfana(huerfana(labels=[{'name': 'ready-to-merge'}]), AHORA)
    assert not mc.es_huerfana(huerfana(labels=[{'name': 'no-fusionar'}]), AHORA)
    assert not mc.es_huerfana(huerfana(isDraft=True), AHORA)
    assert not mc.es_huerfana(huerfana(headRefName='fix/algo'), AHORA)


def test_huerfana_en_verde_se_adopta_con_auto_merge_de_su_cabeza():
    a = mc.decidir_huerfana(huerfana(), REQ, [], avisada=False)
    assert (a['accion'], a['sha']) == ('adoptar', 'sha1')


def test_huerfana_en_rojo_se_regenera_una_vez_por_cabeza_y_despues_se_avisa_una_vez():
    p = huerfana(statusCheckRollup=ROJO)
    assert mc.decidir_huerfana(p, REQ, [], False)['accion'] == 'regenerar'
    assert mc.decidir_huerfana(p, REQ, [regen('2026-12-19T09:30:00Z')], False)['accion'] == 'regenerar'
    assert mc.decidir_huerfana(p, REQ, [regen('2026-12-19T10:30:00Z')], False)['accion'] == 'avisar'
    assert mc.decidir_huerfana(p, REQ, [regen('2026-12-19T10:30:00Z')], True)['accion'] == 'esperar'


def test_huerfana_espera_regeneracion_en_curso_o_checks_pendientes():
    assert mc.decidir_huerfana(huerfana(statusCheckRollup=ROJO), REQ,
                               [regen('2026-12-19T11:00:00Z', status='in_progress', conclusion='')],
                               False)['accion'] == 'esperar'
    assert mc.decidir_huerfana(huerfana(statusCheckRollup=VERDE[1:]), REQ, [], False)['accion'] == 'esperar'


def test_huerfana_no_se_regenera_otra_vez_si_su_run_sale_de_la_ventana_global():
    """Codex P2 (#2547): sin runs visibles (40 regeneraciones de otras PR los desplazaron), la marca persistente
    de la cabeza basta para no volver a regenerar; y una cabeza ya avisada tampoco se regenera."""
    p = huerfana(statusCheckRollup=ROJO)
    assert mc.decidir_huerfana(p, REQ, [], False, regenerada=True)['accion'] == 'avisar'
    assert mc.decidir_huerfana(p, REQ, [], True, regenerada=True)['accion'] == 'esperar'
    assert mc.decidir_huerfana(p, REQ, [], True)['accion'] == 'esperar'
    a = mc.decidir_huerfana(p, REQ, [], False)
    assert (a['accion'], a['sha']) == ('regenerar', 'sha1')


def test_regenerar_deja_la_marca_de_la_cabeza_en_la_pr(monkeypatch):
    llamadas = []

    def gh(*args, check=True):
        llamadas.append(args)
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(mc.cola, 'gh', gh)
    assert mc.ejecutar({'accion': 'regenerar', 'pr': 7, 'sha': 'abc'}) == 'ok'
    assert any('workflow' in a for a in llamadas)
    assert any(mc.MARCA_REGENERADA.format(sha='abc') in ' '.join(map(str, a)) for a in llamadas)


AUTO = {'enabledAt': '2026-12-28T00:00:00Z'}


def pausa(cargando, ficheros=('data/atlas/ciudades.json',), **k):
    a = mc.decidir_pausa(pr(1, **{'labels': [], **k}), cargando, lambda: ficheros)
    return a and a['accion']


def test_con_carga_se_pausa_solo_lo_que_toca_sus_datos():
    assert pausa(True, autoMergeRequest=AUTO) == 'pausar'
    assert pausa(True, ficheros=('scripts/a.py', 'tests/b.py'), autoMergeRequest=AUTO) is None
    assert pausa(True, ficheros=None, autoMergeRequest=AUTO) == 'pausar'  # sin saber qué toca, espera
    assert pausa(True) is None  # sin auto-merge no se va a fusionar sola
    assert pausa(True, autoMergeRequest=AUTO, headRefName='automation/reading-catalogue-2026-12-28-1') is None


def test_al_acabar_la_carga_se_devuelve_el_auto_merge_solo_a_las_pausadas():
    etiqueta = [{'name': mc.PAUSADA}]
    assert pausa(False, labels=etiqueta) == 'reanudar'
    assert pausa(False) is None
    assert pausa(False, labels=etiqueta + [{'name': mc.EXCLUIDA}]) is None


def test_pausar_etiqueta_antes_de_quitar_el_auto_merge(monkeypatch):
    llamadas = []

    def gh(*args, check=True):
        llamadas.append(args)
        return subprocess.CompletedProcess(args, 1 if '--add-label' in args else 0, '', 'no')
    monkeypatch.setattr(mc.cola, 'gh', gh)
    assert mc.ejecutar({'accion': 'pausar', 'pr': 7, 'sha': 'abc'}).startswith('falló')
    assert not any('--disable-auto' in a for a in llamadas)


TEXTOS = 'automation/reading-catalogue-textos-2026-12-29-025618'
DATOS = ('data/reading-texts/00.json',)


def test_las_tandas_de_textos_no_pasan_por_carga():
    # La #3401 entró en plena carga y dejó la #3403 en conflicto: comparte el prefijo, no es la carga.
    assert pausa(True, DATOS, autoMergeRequest=AUTO, headRefName=TEXTOS) == 'pausar'


def frena(accion, cargando=True, ficheros=DATOS, rama=TEXTOS):
    p = pr(1, headRefName=rama)
    a = {'accion': accion, 'pr': 1, 'sha': 'sha1', 'motivo': 'en verde'}
    return mc.frenar_por_carga([a], [p], cargando, lambda n: ficheros)[0]['accion']


def test_con_carga_ni_se_adopta_ni_se_fusiona_lo_que_toca_sus_datos():
    for accion in ('adoptar', 'fusionar'):
        assert frena(accion) == 'esperar'
        assert frena(accion, ficheros=None) == 'esperar'
        assert frena(accion, cargando=False) == accion
        assert frena(accion, ficheros=('scripts/a.py',)) == accion
        assert frena(accion, rama='automation/reading-catalogue-2026-12-29-1') == accion
    assert frena('regenerar') == 'regenerar'


def test_main_frena_la_adopcion_con_una_carga_en_marcha(monkeypatch, capsys):
    p = huerfana()
    monkeypatch.setattr(mc, 'leer_prs', lambda: [p])
    monkeypatch.setattr(mc, 'leer_ruleset', lambda: {'checks': REQ, 'strict': False})
    monkeypatch.setattr(mc, 'leer_esperado', lambda: {'checks': REQ, 'strict': False})
    monkeypatch.setattr(mc, 'hay_carga', lambda: True)
    monkeypatch.setattr(mc, 'leer_ficheros', lambda n: list(DATOS))
    monkeypatch.setattr(mc, 'acciones_huerfanas', lambda prs, *a: [
        {'accion': 'adoptar', 'pr': x['number'], 'sha': 'sha1', 'motivo': 'huérfana en verde'} for x in prs])
    monkeypatch.setattr(mc.sys, 'argv', ['merge_controller.py'])
    mc.main()
    salida = capsys.readouterr().out
    assert 'carga en curso' in salida and '"adoptar"' not in salida


def test_una_tanda_frenada_no_tapa_a_la_siguiente_de_la_cola(monkeypatch, capsys):
    # Codex P2 (#3407): la de datos espera a la carga; la de solo código que va detrás entra ya.
    monkeypatch.setattr(mc, 'leer_prs', lambda: [pr(1, headRefName=TEXTOS), pr(2)])
    monkeypatch.setattr(mc, 'leer_ruleset', lambda: {'checks': REQ, 'strict': False})
    monkeypatch.setattr(mc, 'hay_carga', lambda: True)
    monkeypatch.setattr(mc, 'leer_ficheros', lambda n: list(DATOS) if n == 1 else ['scripts/a.py'])
    monkeypatch.setattr(mc, 'acciones_huerfanas', lambda *a: [])
    monkeypatch.setattr(mc.sys, 'argv', ['merge_controller.py'])
    mc.main()
    hechas = [mc.json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith('{')]
    assert [(a['accion'], a['pr']) for a in hechas] == [('esperar', 1), ('fusionar', 2)]
