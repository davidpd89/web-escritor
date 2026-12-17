#!/usr/bin/env python3
"""Exercise the clock publication coordinator without GitHub mutations."""
import importlib.util
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('publish', ROOT/'scripts/publish-radar-refresh.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
# Escenarios de antes del corte (ADR 0002): lo generado versionado. Tras el corte main_cambio_entradas y
# esperar_escritores no hacen nada (sin HTML en la PR de datos no hay StaleMerge).
module.materializar.versionado = lambda *a, **k: True
workflow = (ROOT/'.github/workflows/radar-clock-refresh.yml').read_text(encoding='utf-8')
# El job abre la PR con la App, activa el auto-merge y termina: ya no despacha ni espera CI (ver test_radar_abrir_pr.py).
assert 'python scripts/radar_abrir_pr.py --branch "$branch"' in workflow
assert 'publish-radar-refresh.py' not in workflow and 'actions: write' not in workflow
# An expired call must not leave its lychee exception behind to fail the bot's PR:
# the refresh prunes it, and workflow allowlist, git add and publisher all accept it.
prune = workflow.index('python tests/test-lychee-ignore-hygiene.py --prune-unused')
assert prune < workflow.index('name: Validate regenerated artifacts')
assert 'deadlines.ics|.lycheeignore|editoriales/*.html)' in workflow
# Pagefind fuera de git: el radar no lo reconstruye ni lo añade a su PR (reaparecería versionado).
assert 'build-pagefind-index' not in workflow
assert 'pagefind/' not in workflow.split('git add --')[1].split('git commit')[0]
assert "p.startswith('pagefind/')" not in (ROOT/'scripts/publish-radar-refresh.py').read_text(encoding='utf-8')
# The editorial stale warnings (>90 days) also follow the real clock and the merge gate checks them with the real
# date (check-professional-resources). The clock refresh detects that drift, regenerates and publishes them: on 10/11
# the intake that used to regenerate them failed and every PR went red at release-readiness.
clock = workflow[workflow.index('name: Resolve Madrid civil date'):workflow.index('name: Regenerate deterministic')]
assert 'python scripts/check-professional-resources.py' in clock
regen = workflow[workflow.index('name: Regenerate deterministic'):workflow.index('name: Detect whether')]
assert 'python scripts/build-editoriales.py --data data/editoriales.json --output .' in regen
git_add = workflow.split('git add --')[1].split('git commit')[0].split()  # rutas, no la indentacion del YAML
assert 'editoriales/' in git_add
publisher = (ROOT/'scripts/publish-radar-refresh.py').read_text(encoding='utf-8')
assert "p.startswith('editoriales/') and p.endswith('.html')" in publisher
assert '.lycheeignore' in git_add
assert "'.lycheeignore'}" in (ROOT/'scripts/publish-radar-refresh.py').read_text(encoding='utf-8')

def scenario(failure=None, skipped_job=False, plan_job=None, conflict=False, pr_runs=(), blocked=(), lagging_job=0, carga=0,
             rerun_lento=None):
    calls = []
    # Caso 15 (25/11): tras `run rerun` el listado devuelve aún `rerun_lento` veces el intento 1 fallido; luego el 2 verde.
    rerun = {'hecho': False, 'lento': rerun_lento or 0}
    carga = {'left': carga}
    lag = {'left': lagging_job}
    dispatched = set()
    def gh(*args):
        calls.append(args)
        if args[:3] == ('api', '--paginate', '--slurp'):
            return json.dumps([[{'filename': 'convocatorias-escritores/index.html'}]])
        if args[:2] == ('repo','view'):
            return 'owner/repo'
        if args[:2] == ('pr','view'):
            if args[-1] == 'files':
                return json.dumps({'files':[{'path':'convocatorias-escritores/index.html'}]})
            if args[-1] == 'mergeable,mergeStateStatus':
                return json.dumps({'mergeable':'CONFLICTING','mergeStateStatus':'DIRTY'})
            if args[-1] == 'state,mergeCommit':
                return json.dumps({'state':'MERGED','mergeCommit':{'oid':'merged-sha'}})
            return json.dumps({'number':1,'headRefOid':'expected-sha','baseRefName':'main','state':'OPEN'})
        if args[:2] == ('run','list'):
            name = args[3]
            if '--status' in args:
                # Carga nocturna en curso las primeras `carga` consultas; la propia ejecución (GITHUB_RUN_ID) no cuenta.
                if carga['left']:
                    carga['left'] -= 1
                    return json.dumps([{'databaseId': 99}, {'databaseId': 4242}])
                return json.dumps([{'databaseId': 4242}])
            if args[args.index('--event') + 1] == 'pull_request':
                if name in blocked:
                    # Waiting for approval or cancelled: never executes, so it must not be reused.
                    return json.dumps([
                        {'databaseId':7,'headSha':'expected-sha','status':'completed','conclusion':'action_required'},
                        {'databaseId':6,'headSha':'expected-sha','status':'completed','conclusion':'cancelled'},
                    ])
                if name not in pr_runs:
                    return json.dumps([])
                return json.dumps([
                    {'databaseId':5,'headSha':'different-sha','status':'completed','conclusion':'success'},
                    {'databaseId':4,'headSha':'expected-sha','status':'completed','conclusion':
                        'failure' if name == failure else 'success'},
                ])
            if name not in dispatched:
                return json.dumps([])
            if rerun_lento is not None and name == failure:
                fallido = {'databaseId':2,'headSha':'expected-sha','status':'completed','conclusion':'failure','attempt':1}
                if not rerun['hecho'] or rerun['lento']:
                    rerun['lento'] -= rerun['hecho']
                    return json.dumps([fallido])
                return json.dumps([{**fallido, 'conclusion':'success', 'attempt':2}])
            return json.dumps([
                {'databaseId':3,'headSha':'different-sha','status':'completed','conclusion':'success'},
                {'databaseId':2,'headSha':'expected-sha','status':'completed','conclusion':
                    'failure' if name == failure else 'success'},
                {'databaseId':1,'headSha':'expected-sha','status':'completed','conclusion':'success'},
            ])
        if args[0] == 'api' and args[1].endswith('...main'):
            return json.dumps({'ahead_by': 0, 'files': []})  # main no movió entradas de los builders
        if args[:2] == ('run','rerun'):
            rerun['hecho'] = True
        if args[:2] == ('pr','merge') and conflict:
            raise subprocess.CalledProcessError(1, ['gh', *args], stderr='Pull request is not mergeable')
        if args[0] == 'api' and args[1:3] == ('--method', 'POST') and args[3].endswith('/dispatches'):
            # R5-14: despacho por la API; devuelve el id de la ejecución creada, que se sigue por id.
            name = args[3].split('/')[-2]
            dispatched.add(name)
            return json.dumps({'workflow_run_id': 20 if name == 'deploy-pages.yml' else 2})
        if args[:3] == ('run', 'view', '20'):
            return json.dumps({'databaseId': 20, 'headSha': 'merged-sha', 'status': 'completed', 'conclusion': 'success'})
        if args[0] == 'api' and args[-1].split('?')[0].endswith('/jobs'):
            if lag['left']:
                # Run already completed, job record not yet closed.
                lag['left'] -= 1
                return json.dumps({'jobs':[{'name':name,'status':'in_progress','conclusion':None,
                                           'html_url':'https://github.com/owner/repo/actions/runs/2/job/1'}
                                          for name in module.required_contexts()]})
            jobs = [{'name':name,'status':'completed','conclusion':'skipped' if skipped_job else 'success',
                     'html_url':'https://github.com/owner/repo/actions/runs/2/job/1'}
                    for name in module.required_contexts()]
            if plan_job:  # el plan de CI (#1724) decide saltar el job: cuenta como superado, igual que en el ruleset
                jobs.insert(0, {'name':'plan / plan','status':'completed','conclusion':plan_job,
                                'html_url':'https://github.com/owner/repo/actions/runs/2/job/0'})
            return json.dumps({'jobs':jobs})
        return ''
    with patch.object(module, 'gh', gh), patch.object(module.time, 'sleep', lambda _s: None), \
            patch.dict(module.os.environ, {'GITHUB_RUN_ID': '4242'}):
        if conflict:
            try:
                module.run('automation/radar-clock-test')
                raise AssertionError('a conflicting PR must not be reported as merged')
            except module.StaleMerge:
                pass
        elif (failure and rerun_lento is None) or (skipped_job and plan_job != 'success'):
            try:
                module.run('automation/radar-clock-test')
                raise AssertionError('failed CI must stop publication')
            except RuntimeError:
                pass
        else:
            module.run('automation/radar-clock-test')
    merges = [call for call in calls if call[:2] == ('pr','merge')]
    despachos = [call[3].split('/')[-2] for call in calls if call[0] == 'api' and call[1:3] == ('--method', 'POST')
                 and call[3].endswith('/dispatches')]
    assert not any(call[:2] == ('workflow','run') for call in calls), 'R5-14: nada se despacha sin id'
    deployments = [name for name in despachos if name == 'deploy-pages.yml']
    successes = [call for call in calls if call[0] == 'api' and 'state=success' in call]
    if conflict:
        assert not deployments
    elif rerun_lento is not None:
        assert len(merges) == 1, 'el reintento verde se espera aunque el listado tarde en mostrarlo'
        assert sum(call[:2] == ('run','rerun') for call in calls) == 1
    elif failure or (skipped_job and plan_job != 'success'):
        assert not merges and not deployments
        # A failed run gets exactly one rerun of its failed jobs before publication stops.
        assert sum(call[:2] == ('run','rerun') for call in calls) == (1 if failure else 0)
    else:
        assert len(merges) == len(deployments) == 1
        # Workflows already running for the PR's exact commit are reused, never dispatched twice.
        assert sorted(despachos) == sorted(set(module.WORKFLOWS) - set(pr_runs) | {'deploy-pages.yml'}), despachos
        assert '--match-head-commit' in merges[0] and 'expected-sha' in merges[0]
        assert '--admin' not in merges[0]
        # R4-9: el estado a mano solo va en las ejecuciones despachadas; las pull_request ya figuran en la PR.
        assert len(successes) == sum(len(c) for w, c in module.REQUIRED_JOBS.items() if w not in pr_runs), successes
        assert all('job/1' in str(call) for call in successes)

scenario()
for workflow_name in module.WORKFLOWS:
    scenario(workflow_name)
scenario(skipped_job=True)
# 05/12 run 47486169725: lighthouse saltado por el plan (solo contenido generado) tumbó la carga.
scenario(skipped_job=True, plan_job='success')
# Un plan caído no autoriza saltos: el job tendría que haber corrido.
scenario(skipped_job=True, plan_job='failure')
reused = module.WORKFLOWS[:4]
scenario(pr_runs=reused)
scenario(reused[0], pr_runs=reused)
scenario(pr_runs=reused[2:], blocked=reused[:2])
scenario(conflict=True)
# A job record that lags behind its completed run is awaited, not reported as failed.
scenario(lagging_job=2)
# Con la carga en curso no se fusiona hasta que termine: espera, consulta otra vez y entonces fusiona.
scenario(carga=3)
scenario(module.WORKFLOWS[0], rerun_lento=3)
scenario(module.WORKFLOWS[0], rerun_lento=0)
# Si la carga no termina antes del plazo, la PR queda abierta y no se fusiona ni se despliega.
def sin_fin():
    calls = []
    def gh(*args):
        calls.append(args)
        return json.dumps([{'databaseId': 99}])
    with patch.object(module, 'gh', gh), patch.object(module.time, 'sleep', lambda _s: None):
        try:
            module.esperar_escritores(module.CARGA, deadline=0)
            raise AssertionError('una carga eterna no puede dejar fusionar')
        except TimeoutError as exc:
            assert 'PR abierta' in str(exc)
    assert not any(c[:2] == ('pr', 'merge') for c in calls)
    # Sin nada a lo que ceder (la propia carga publicando) no se consulta nada.
    calls.clear()
    with patch.object(module, 'gh', gh):
        module.esperar_escritores((), deadline=0)
    assert not calls
sin_fin()


def tras_el_corte():
    """Sin lo generado en git (ADR 0002) ni se cede a otros escritores ni se aborta por entradas cambiadas."""
    calls = []

    def gh(*args):
        calls.append(args)
        return '[]'

    module.materializar.versionado = lambda *a, **k: False
    try:
        with patch.object(module, 'gh', gh):
            module.esperar_escritores(module.CARGA, deadline=0)
            assert module.main_cambio_entradas('owner/repo', 'a' * 40) == []
        assert not calls, calls
    finally:
        module.materializar.versionado = lambda *a, **k: True


tras_el_corte()
print('PASS radar publication: all real workflows required, exact SHA, failed CI never merges/deploys')
