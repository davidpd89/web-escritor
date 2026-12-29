#!/usr/bin/env python3
"""Run real CI for a generated radar PR, merge through rules, then deploy.

GITHUB_TOKEN pushes/PRs do not automatically start the required workflows.
Explicit workflow_dispatch is supported by that token and needs no PAT.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci import proceso  # noqa: E402  (git de red con plazo y árbol entero)
import materializar_generados as materializar  # noqa: E402
import gh_listas  # noqa: E402

STALE_EXIT_CODE = 75  # EX_TEMPFAIL: main avanzó durante la CI; regenerar desde main


RED_INTENTOS = 4


def remote_heads(pattern, cwd=None, intentos=RED_INTENTOS):
    """`git ls-remote --heads origin <pattern>` repetido con espera ante un error de red (502, corte).

    save_checkpoint() pide aquí el nombre del punto de guardado tras ~80 min de ingesta: un 502 suelto tiraba
    todo lo consultado sin guardarlo (S01, ronda 5 de la revisión GPT, 25/11)."""
    for intento in range(1, intentos + 1):
        try:
            return proceso.red(['git', 'ls-remote', '--heads', 'origin', pattern], cwd=cwd, text=True,
                              capture_output=True, check=True).stdout
        except subprocess.CalledProcessError as exc:
            if intento == intentos:
                raise
            print(f'::warning::git ls-remote falló (intento {intento}/{intentos}): {(exc.stderr or "")[-200:]}',
                  flush=True)
            time.sleep(10 * intento)


def run_url():
    """Enlace a la ejecución actual para issues y avisos (no para nombrar ramas: eso es fresh_branch)."""
    run_id = os.environ.get('GITHUB_RUN_ID')
    if not run_id:
        return ''
    return f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{run_id}"


def fresh_branch(prefix, cwd=None):
    """Nombre de rama que no existe ni en local ni en origin.

    Run 41797609876: el reintento por código 75 repetía GITHUB_RUN_ID y `git switch -c` abortaba con la rama
    del primer intento. El intento de Actions (re-run) y un sufijo creciente hacen cada nombre único.
    """
    run_id = os.environ.get('GITHUB_RUN_ID') or datetime.now().strftime('%H%M%S')
    attempt = os.environ.get('GITHUB_RUN_ATTEMPT', '1')
    base = prefix + run_id + ('' if attempt in ('', '1') else '-a' + attempt)
    out = lambda *a: subprocess.check_output(['git', *a], cwd=cwd, text=True)
    taken = set(out('for-each-ref', '--format=%(refname:short)', 'refs/heads/').split())
    taken |= {line.split('refs/heads/', 1)[1] for line in
              remote_heads(prefix + '*', cwd).splitlines() if 'refs/heads/' in line}
    name, n = base, 2
    while name in taken:
        name, n = f'{base}-r{n}', n + 1
    return name

# Solo lo que exige el ruleset (config/checks-requeridos.json, `pr`), igual que cualquier otra PR. Hasta el 24/12 el
# publicador se exigía además otros siete flujos (reflow, Pa11y, Lighthouse, visual, índices, enlaces externos…): una web
# ajena caída o una captura inestable dejaba la noche sin libros. Esa QA corre en main (ADR 0009) y de noche.
WORKFLOWS = (
    'required-merge-gate.yml',
    # Obligatorio en el ruleset (04/12) y solo escucha pull_request: una PR abierta con GITHUB_TOKEN no lo lanza.
    'pr-marcadores.yml',
)
# Workflow -> contextos obligatorios del ruleset que publica (nombres de job). Un workflow puede dar varios: la puerta
# lleva también public-artifact-contract, que antes era un workflow suelto que repetía el mismo build (06/12).
REQUIRED_JOBS = {
    'required-merge-gate.yml': ('Required merge gate', 'public-artifact-contract'),
    'pr-marcadores.yml': ('Marcadores de salto de CI',),
}


def required_contexts():
    """Todos los contextos obligatorios, sin el workflow que los publica."""
    return {context for contexts in REQUIRED_JOBS.values() for context in contexts}


def contextos_ruleset(repo):
    """Contextos obligatorios del ruleset vigente de main (misma lectura que bypass_usado.py)."""
    reglas = json.loads(gh('api', f'repos/{repo}/rules/branches/main', '--paginate', '--slurp'))
    planas = [r for pagina in reglas for r in pagina] if reglas and isinstance(reglas[0], list) else reglas or []
    return {c['context'] for r in planas if r.get('type') == 'required_status_checks'
            for c in r.get('parameters', {}).get('required_status_checks', [])}


def comprobar_ruleset(repo, workflows):
    """Falla en el acto si el ruleset pide un contexto que ningún workflow despachado publica.

    REQUIRED_JOBS es una lista a mano: cuando #1890 partió content-indexes en tres grupos y el ruleset ganó
    «Marcadores de salto de CI», las PR generadas (#1914) quedaron BLOCKED hasta agotar el plazo sin decir por qué.
    Si el ruleset no se puede leer (permiso, red) se sigue: la fusión final lo vuelve a exigir.
    """
    try:
        pedidos = contextos_ruleset(repo)
    except Exception as error:  # noqa: BLE001 — solo diagnóstico; nunca tumba la publicación por leer el ruleset
        print(f'No se pudo leer el ruleset ({error}); se sigue con REQUIRED_JOBS', flush=True)
        return
    cubiertos = {context for workflow in workflows for context in REQUIRED_JOBS.get(workflow, ())}
    faltan = sorted(pedidos - cubiertos)
    if faltan:
        raise RuntimeError('El ruleset de main pide contextos que esta publicación no produce: '
                           f'{", ".join(faltan)}. Añadirlos a REQUIRED_JOBS/WORKFLOWS de publish-radar-refresh.py')


def saltado_por_plan(jobs, job):
    """Job obligatorio saltado porque el plan de CI (ci-plan.yml, #1724) decidió que no había nada que medir.

    El ruleset cuenta un job saltado por su `if:` como superado; la carga debe opinar igual o cae cada noche que solo
    trae contenido generado (05/12, run 47486169725: lighthouse `run=false` y «required job missing, skipped»). Solo
    vale con un `plan / ...` en verde en el mismo run: si el plan cae, el `if: !cancelled()` hace que el job corra.
    """
    return job.get('conclusion') == 'skipped' and any(
        j.get('name', '').split(' / ')[0] == 'plan' and j.get('conclusion') == 'success' for j in jobs)


def report_job(repo, sha, context, state, url, description='Generated update: verified workflow_dispatch job result'):
    # Dispatch runs are not associated with the PR's checks tab. Report the
    # actual job result on its exact commit, with a link to the real evidence.
    gh('api', '--method', 'POST', f'repos/{repo}/statuses/{sha}',
       '-f', f'state={state}', '-f', f'context={context}', '-f', f'target_url={url}',
       '-f', f'description={description}')


# Hueco 2 del 17/12 (.ci/cargas-2407-2399-2026-12-17.md): publish_generated marca `pending` antes de esperar y, si
# salía sin veredicto (excepción, plazo, rama desaparecida) o lo mataban, nadie los cerraba. Se cierran con `error` y
# esta descripción: no es un veredicto de la CI, así que failed_checks (publish-reading-refresh) no lo cuenta como
# rojo y la siguiente publicación lo vuelve a marcar `pending` y lo valida. Nunca se convierte un pending en success.
INTERRUMPIDA = 'publicación interrumpida'


def cerrar_interrumpidos(abiertos):
    """Cierra con `error` INTERRUMPIDA los estados que quedaron `pending` ({(repo, sha, contexto): url})."""
    for (repo, sha, context), url in list(abiertos.items()):
        try:
            report_job(repo, sha, context, 'error', url, description=INTERRUMPIDA)
            print(f'{context} @ {sha[:12]}: pending cerrado como «{INTERRUMPIDA}»', flush=True)
        except Exception as error:  # noqa: BLE001 - el cierre nunca tapa la excepción que interrumpió la publicación
            print(f'::warning::No se pudo cerrar el pending de {context} @ {sha[:12]} ({error})', flush=True)
        abiertos.pop((repo, sha, context), None)


def cerrar_pendientes_viejos(repo, sha, plazo, ahora=None):
    """Recuperación de un proceso matado (el `finally` no corre): los obligatorios propios que siguen `pending` desde
    hace más de `plazo` segundos se cierran con `error` INTERRUMPIDA. Devuelve los contextos cerrados."""
    ahora = ahora or datetime.now(timezone.utc)
    paginas = json.loads(gh('api', '--paginate', '--slurp', f'repos/{repo}/commits/{sha}/status?per_page=100'))
    propios = required_contexts()
    viejos = {}
    for estado in (s for pagina in paginas for s in pagina.get('statuses', [])):
        if estado.get('state') != 'pending' or estado.get('context') not in propios:
            continue
        marcado = datetime.fromisoformat((estado.get('updated_at') or estado['created_at']).replace('Z', '+00:00'))
        if (ahora - marcado).total_seconds() > plazo:
            viejos[(repo, sha, estado['context'])] = estado.get('target_url') or f'https://github.com/{repo}/commit/{sha}'
    cerrados = sorted(context for _, _, context in viejos)
    cerrar_interrumpidos(viejos)
    return cerrados


class StaleMerge(RuntimeError):
    """The PR could not merge because main moved while its CI was running."""


class PrAbierta(TimeoutError):
    """La CI de la PR no acabó a tiempo (Actions saturado, otra carga delante). La PR queda abierta y la siguiente
    carga la reanuda (`resume_pending`): no es un fallo de datos y no pone la carga en rojo (26/11, carga
    45797789304: Actions lleno de PR, broken-links/pa11y/reflow sin terminar y la carga roja con los datos sanos)."""


# Fallos de GitHub que no dicen nada del comando: repetirlo es seguro y casi siempre funciona.
# Run 41818107338: un «GraphQL: Something went wrong» en `gh pr create` tiró una carga ya trasladada y empujada.
TRANSIENT_GH = ('Something went wrong', 'HTTP 500', 'HTTP 502', 'HTTP 503', 'HTTP 504', 'Bad Gateway',
                'Service Unavailable', 'Gateway Timeout', 'timed out', 'connection reset', 'TLS handshake timeout',
                # 21/12: un «unexpected EOF» de la API tumbó la publicación de textos sin reintento.
                'unexpected EOF', 'connection refused', 'i/o timeout', 'no such host')
GH_ATTEMPTS = 4
# Cuota de GitHub (25/11, caso 17 de la revisión GPT): un 429 o «secondary rate limit» se pasa esperando, no en 5 s.
RATE_LIMIT_GH = ('rate limit', 'HTTP 429', 'abuse detection')
GH_TIMEOUT_S = 600  # un gh colgado (red) no se come el job de 240 min: se trata como un fallo transitorio
# Lecturas y `pr create` (que antes de repetir busca la PR) se repiten tal cual. Las escrituras solo con una
# comprobación previa (_comprobacion_escritura): repetir a ciegas un `workflow run` o un `pr merge` que sí llegó a
# GitHub duplicaría ejecuciones o fallaría tras haber funcionado.
READ_ONLY_GH = {('pr', 'view'), ('pr', 'list'), ('pr', 'checks'), ('pr', 'diff'), ('run', 'list'), ('run', 'view'),
                ('repo', 'view'), ('workflow', 'view'), ('pr', 'create')}


def _retryable(args):
    if tuple(args[:2]) in READ_ONLY_GH:
        return True
    return args[:1] == ('api',) and not any(a in ('--method', '-X', '-f', '-F', '--field', '--raw-field', '--input') for a in args)


def _existing_pr(args):
    """URL de la PR que un `gh pr create` fallido pudo llegar a crear, para no duplicarla al repetir.

    Si no se puede saber (gh falla, lista truncada, JSON roto) se lanza: «no lo sé» nunca vale como «no hay», porque
    el reintento crearía una PR duplicada (Fable R5-11, hallazgo 30)."""
    if args[:2] != ('pr', 'create') or '--head' not in args:
        return None
    head = args[args.index('--head') + 1]
    def crudo(*a):
        return subprocess.run(['gh', *a], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    found = gh_listas.lista(crudo, 'pr', 'list', '--head', head, '--state', 'open', '--json', 'url')
    return found[0]['url'] if found else None


APP_VARS = ('REPARADOR_APP_ID', 'REPARADOR_APP_INSTALLATION_ID', 'REPARADOR_APP_PRIVATE_KEY')


def app_env():
    """Entorno con el token de la App para `gh pr create`, o None si no hay App o falla (R4-9).

    Una PR abierta con GITHUB_TOKEN no dispara ninguna CI: la carga tenía que despachar cada workflow y publicar a
    mano sus estados en el commit. Abierta con la App, GitHub lanza las comprobaciones `pull_request` de siempre y
    publish_generated solo las reutiliza. El token caduca a la hora, por eso se genera aquí, justo antes de usarlo, y
    no al empezar el paso (la PR del 16/11 se abrió 51 min después). Sin App, o si falla, se sigue con el token por
    defecto: la vía de despacho funciona igual que antes.
    """
    if not all(os.environ.get(name) for name in APP_VARS):
        return None
    try:  # la rama ya está empujada: nada de aquí puede tumbar la carga (sin node, colgado, clave mala)
        made = subprocess.run(['node', str(Path(__file__).with_name('app_token.mjs'))], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=60)
        problema = '' if made.returncode == 0 and made.stdout.strip() else made.stderr.strip()[:200] or 'sin salida'
    except (OSError, subprocess.SubprocessError) as exc:
        problema = exc.__class__.__name__
    if problema:
        print(f'AVISO: sin token de la App ({problema}); la PR se abre con el token por defecto', file=sys.stderr, flush=True)
        return None
    return {**os.environ, 'GH_TOKEN': made.stdout.strip()}


def _flag(args, nombre):
    return args[args.index(nombre) + 1] if nombre in args and args.index(nombre) + 1 < len(args) else None


def _comprobacion_escritura(args):
    """F7 (Fable R4-10): para una escritura, (foto previa, ¿ya ocurrió?) o None si no se sabe comprobar.

    Antes de repetir una escritura cuyo primer intento dio un 5xx se mira si sí llegó a GitHub: un `pr merge` que
    fusionó, un `workflow run` que creó la ejecución, un `run rerun` que subió el número de intento, un `pr close` o
    un `run cancel` que ya tienen efecto. Un status (POST) es idempotente: se repite sin comprobar nada
    (`(None, None)`) y tras su último fallo no se espera. `update-branch` con `expected_head_sha` llegó si la cabeza
    nueva de la PR es un merge de dos padres: la cabeza esperada y una base que contiene la punta que tenía la rama
    base justo antes del PUT (foto previa). main puede avanzar mientras se espera el reintento: compararlo con la punta
    de ahora daría la actualización por no llegada y el reintento, un 422 (repetirlo daría 422; un merge con un main
    anterior a la foto no es esta actualización). Un push lineal sobre la cabeza esperada u otro movimiento no prueban nada y
    se repite (su 422 es el StaleMerge de siempre). `workflow run` no se
    repite: sin el id de la ejecución, una ejecución nueva en la misma rama puede ser de otro despacho (R5-14 usará
    `return_run_details`). Sin comprobación, la escritura no se repite (como antes).
    """
    a = tuple(args)
    if a[:2] == ('pr', 'merge') and len(a) > 2:
        return None, lambda _: json.loads(gh('pr', 'view', a[2], '--json', 'state'))['state'] == 'MERGED'
    if a[:2] == ('pr', 'close') and len(a) > 2:
        return None, lambda _: json.loads(gh('pr', 'view', a[2], '--json', 'state'))['state'] != 'OPEN'
    if a[:2] == ('run', 'cancel') and len(a) > 2:
        return None, lambda _: json.loads(gh('run', 'view', a[2], '--json', 'status'))['status'] == 'completed'
    if a[:2] == ('run', 'rerun') and len(a) > 2:
        def intento():
            return json.loads(gh('run', 'view', a[2], '--json', 'attempt'))['attempt']
        return intento(), lambda antes: intento() > antes
    if a[:1] == ('api',) and _flag(a, '--method') in ('POST', 'PUT'):
        ruta = next((x for x in a[1:] if x.startswith('repos/')), '')
        if re.fullmatch(r'repos/[^/]+/[^/]+/statuses/[0-9a-f]{7,40}', ruta):
            return None, None
        pr = re.fullmatch(r'repos/([^/]+/[^/]+)/pulls/(\d+)/update-branch', ruta)
        previa = next((x.split('=', 1)[1] for x in a if x.startswith('expected_head_sha=')), None)
        if pr and previa:
            def datos_pr():
                return json.loads(gh('api', f'repos/{pr[1]}/pulls/{pr[2]}', '--jq', '{cabeza: .head.sha, base: .base.ref}'))

            def punta(base):
                return gh('api', f'repos/{pr[1]}/git/ref/heads/{base}', '--jq', '.object.sha')

            try:
                foto = punta(datos_pr()['base'])
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, KeyError):
                foto = None  # sin foto solo vale la punta de después

            def aplicado(foto):
                datos = datos_pr()
                cabeza = datos['cabeza']
                if cabeza.startswith(previa) or previa.startswith(cabeza):
                    return False
                padres = json.loads(gh('api', f'repos/{pr[1]}/commits/{cabeza}', '--jq', '[.parents[].sha]'))
                otros = [p for p in padres if not p.startswith(previa)]
                if len(padres) != 2 or len(otros) != 1:
                    return False
                if otros[0] in (foto, punta(datos['base'])):
                    return True
                return bool(foto) and comparar(pr[1], foto, otros[0], jq='.status') in ('ahead', 'identical')
            return foto, aplicado
    return None


# Lo que devuelve gh() cuando un intento falló pero la escritura sí llegó a GitHub: no hay salida de gh que dar, y
# '' parecería una salida vacía real (Fable R5-14, hallazgo 27). Quien lo use como JSON o URL falla a la vista.
YA_APLICADA = '<escritura ya aplicada en GitHub>'


def _con_app(args) -> bool:
    """Órdenes que crean una PR o un commit en su rama: con GITHUB_TOKEN, GitHub no lanza la CI `pull_request`.

    `pr create` abierta con GITHUB_TOKEN no dispara nada (R4-9); `update-branch` con GITHUB_TOKEN deja el merge
    commit de la REFRESH con todas sus comprobaciones en `action_required` (#1915, 07/12): la PR espera a que alguien
    las apruebe a mano y la carga sale por plazo. Cualquier escritura nueva que mueva la cabeza de una PR va aquí.
    """
    if tuple(args[:2]) == ('pr', 'create'):
        return True
    return args[:1] == ('api',) and any(re.fullmatch(r'repos/[^/]+/[^/]+/pulls/\d+/update-branch', a) for a in args[1:])


def gh(*args: str):
    env = app_env() if _con_app(args) else None
    comprobacion = None if _retryable(args) else _comprobacion_escritura(args)
    efecto = comprobacion[1] if comprobacion else None  # None: no hay efecto que comprobar
    for attempt in range(1, GH_ATTEMPTS + 1):
        try:
            result = subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace',
                                    env=env, timeout=GH_TIMEOUT_S)
            return result.stdout.strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            # capture_output hides gh's own explanation; surface it in the job log.
            if isinstance(exc, subprocess.TimeoutExpired):
                stderr = f'gh timed out after {GH_TIMEOUT_S} s'
            else:
                stderr = (exc.stderr or '').strip()
            print(f'gh {" ".join(args[:3])} failed: {stderr}', file=sys.stderr, flush=True)
            repetible = _retryable(args) or comprobacion is not None
            cuota = any(m.lower() in stderr.lower() for m in RATE_LIMIT_GH)
            if not repetible or not (cuota or any(m.lower() in stderr.lower() for m in TRANSIENT_GH)):
                raise
            # Tras el último intento solo se espera si hay un efecto que comprobar; una lectura se rinde ya.
            if attempt == GH_ATTEMPTS and efecto is None and tuple(args[:2]) != ('pr', 'create'):
                raise
            time.sleep((60 if cuota else 5) * attempt)
            # El efecto se comprueba también tras el último intento: un merge que llegó con 502 no es un fallo.
            created = _existing_pr(args)
            if created:
                return created
            if efecto is not None and efecto(comprobacion[0]):
                print(f'gh {" ".join(args[:3])}: el intento fallido sí llegó a GitHub; no se repite', flush=True)
                return YA_APLICADA
            if attempt == GH_ATTEMPTS:
                raise


def despachar(repo, workflow, ref, **inputs):
    """R5-14 (hallazgos 26-29, E14): despacha y devuelve el id de LA ejecución creada (`return_run_details`).

    Sin listados de antes y después: la ejecución se crea de forma asíncrona (a los 5 s puede no estar listada y se
    despacharía dos veces) y un despacho ajeno en medio daba un falso «ya llegó». Con el id se sigue esa ejecución y
    ninguna otra. Un fallo del POST no se repite a ciegas (gh() no tiene comprobación para él): sin id no se sabe si
    llegó, y una carga que falla se reintenta entera mejor que duplicar despliegues.
    """
    campos = [x for k, v in inputs.items() for x in ('-f', f'inputs[{k}]={v}')]
    respuesta = gh('api', '--method', 'POST', f'repos/{repo}/actions/workflows/{workflow}/dispatches',
                   '-f', f'ref={ref}', '-F', 'return_run_details=true', *campos)
    try:
        return int(json.loads(respuesta)['workflow_run_id'])
    except (ValueError, KeyError, TypeError):
        raise RuntimeError(f'El despacho de {workflow} no devolvió el id de su ejecución: {respuesta[:200]!r}') from None


GH_API_PLAZO = 30


def consultar_ejecucion(repo, run_id):
    """(código HTTP, ejecución o None) leyendo la línea de estado de `gh api -i`, no el texto de error de gh
    (Codex #1508: decidir por el mensaje dependía de su formato)."""
    try:
        salida = subprocess.run(['gh', 'api', '-i', f'repos/{repo}/actions/runs/{int(run_id)}'], capture_output=True,
                                text=True, encoding='utf-8', errors='replace', timeout=GH_API_PLAZO).stdout
    except subprocess.TimeoutExpired:
        # Una conexión colgada no debe agotar el job: se trata como «sin respuesta» y se reintenta (r25-04).
        print(f'gh api {run_id}: sin respuesta en {GH_API_PLAZO} s; se reintenta', file=sys.stderr, flush=True)
        return 0, None
    cabecera, _, cuerpo = salida.replace('\r\n', '\n').partition('\n\n')
    partes = cabecera.split(None, 2)
    if len(partes) < 2 or not partes[0].startswith('HTTP/') or not partes[1].isdigit():
        # Sin línea de estado no hubo respuesta (red caída, conexión cortada): código 0, que se reintenta como un
        # 5xx dentro de la misma espera acotada (CodeRabbit #1508).
        print(f'gh api {run_id}: sin respuesta HTTP; se reintenta', file=sys.stderr, flush=True)
        return 0, None
    codigo = int(partes[1])
    if codigo != 200:
        return codigo, None
    run = json.loads(cuerpo)
    return codigo, {'databaseId': run['id'], 'headSha': run['head_sha'], 'status': run['status'],
                    'conclusion': run['conclusion']}


def ejecucion(repo, run_id, hasta=None, espera=180):
    """Estado de una ejecución por su id. Una recién despachada puede dar 404 unos segundos aunque el despacho ya
    devolvió su id (20/11, carga 44792117743: fusionó, despachó Pages y cayó en rojo al leerlo): ese 404 (y un 5xx
    pasajero) se espera hasta `espera` segundos y nunca más allá de `hasta`, el límite del job (CodeRabbit #1508).
    Sin respuesta (código 0: red o gh colgados) se espera hasta `hasta` si lo hay: el 25/12 y el 27/12 la publicación
    de Amazon ya había fusionado y cayó en «fallida» tras 3 plazos de 30 s sin red (avisos lote 20261227-1729)."""
    limite = time.monotonic() + espera
    if hasta is not None:
        limite = min(limite, hasta)
    while True:
        codigo, run = consultar_ejecucion(repo, run_id)
        if run is not None:
            return run
        if not (codigo in (0, 404) or codigo >= 500):
            raise RuntimeError(f'No se pudo leer la ejecución {run_id}: HTTP {codigo}')
        tope = hasta if codigo == 0 and hasta is not None else limite
        restante = tope - time.monotonic()
        if restante <= 0:
            raise RuntimeError(f'La ejecución {run_id} sigue sin poder leerse (HTTP {codigo})')
        time.sleep(min(10, restante))


def deploy_publico(repo, run_id):
    """Si el job `deploy` de esa ejecución de Pages terminó en success. Un cron fuera de su día (job `dia` con
    seguir=false) acaba en success con build y deploy saltados: no publicó nada (r25-01)."""
    conclusiones = gh('api', f'repos/{repo}/actions/runs/{int(run_id)}/jobs', '--jq',
                      '.jobs[] | select(.name == "deploy") | .conclusion').split()
    return 'success' in conclusiones


def superseding_pages(repo, merged_sha, after_id):
    """Primer deploy de Pages posterior a `after_id` cuyo commit contiene `merged_sha` (cualquier evento) y que
    de verdad publica: uno terminado en success sin job deploy no cuenta."""
    # Ventana a propósito: un deploy posterior más reciente que contenga el merge vale igual.
    runs = gh_listas.ultimas(gh, 'run', 'list', '--workflow', 'deploy-pages.yml', '--branch', 'main',
                             '--json', 'databaseId,headSha,status,conclusion', n=50)
    for item in sorted((r for r in runs if r['databaseId'] > after_id), key=lambda r: r['databaseId']):
        if item['headSha'] == merged_sha or comparar(repo, merged_sha, item['headSha'], jq='.status') in ('ahead', 'identical'):
            if item['status'] == 'completed' and item['conclusion'] == 'cancelled':
                continue
            if item['status'] == 'completed' and item['conclusion'] == 'success' and not deploy_publico(repo, item['databaseId']):
                continue
            return item
    return None


# La carga nocturna lleva su propia PR por ~75 min de CI: cada avance de main se la repite (2026-11-09: el radar
# fusionó #1239 a las 02:12 UTC en mitad de la carga). Un publicador automático que no es la carga cede el paso:
# espera a que no haya carga en curso antes de fusionar; si main avanza mientras, el StaleMerge de siempre regenera.
# Los jobs Precios Amazon y Autores pendientes (18/12) publican por el mismo camino y con la misma PR de datos:
# también se les cede el paso.
CARGA = ('reading-catalogue-sync.yml', 'reading-prices-sync.yml', 'reading-authors-sync.yml')


def entrada_de_builders(path):
    """Ruta que alimenta (o es) lo generado: si main la cambió, los artefactos de la PR ya no la reflejan."""
    return materializar.entrada(path)


def main_cambio_entradas(repo, sha, hasta='main'):
    """Entradas de los builders que `hasta` (main, o la cabeza ya puesta al día) cambió desde `sha`; vacío si nada.

    main no exige ramas al día (strict desactivado: reiniciaba la CI de todas las PR abiertas), así que GitHub
    fusiona sin conflicto artefactos construidos con datos viejos (#1312, CodeRabbit). Solo cuentan las entradas
    de los builders: una instantánea de redes que entra a diario no obliga a regenerar.

    Tras el corte (ADR 0002) la PR no lleva nada generado: no hay artefactos que se queden viejos y nunca hay
    StaleMerge por entradas (el despliegue reconstruye desde main).
    """
    if not materializar.versionado():
        return []
    data = comparar(repo, sha, hasta)
    if not data.get('ahead_by'):
        return []
    # Un renombrado cuenta por los dos nombres: retirar una página generada (index.html -> .bak) también la cambia.
    files = [name for item in data.get('files', []) for name in (item['filename'], item.get('previous_filename')) if name]
    if len(data.get('files', [])) >= 300 and not data.get('completo'):  # la API trunca la lista: no se puede descartar nada
        return files[:5] + ['…']
    return [f for f in files if entrada_de_builders(f)]


def limite_del_job(entorno=None, ahora=None, reloj=None):
    """Instante (time.monotonic) en que hay que soltar antes de que GitHub cancele el job, o None.

    Clase de fallo (atlas-directory-sync, 09/11 y 16/11): el reintento en bash tras un exit 75 vuelve a llamar al
    publicador con un presupuesto nuevo de 90 min, y esperar a la carga o a la CI acaba más allá del timeout del
    job. GitHub lo cancela sin informe ni PR anotada. El job fija PUBLICAR_HASTA (epoch) al empezar y todas las
    esperas se recortan a ese límite común, sea cual sea el intento.
    """
    hasta = (os.environ if entorno is None else entorno).get('PUBLICAR_HASTA', '').strip()
    if not hasta:
        return None
    ahora = time.time() if ahora is None else ahora
    reloj = time.monotonic() if reloj is None else reloj
    return reloj + (float(hasta) - ahora)


def recortar_al_job(deadline, entorno=None):
    limite = limite_del_job(entorno)
    return deadline if limite is None else min(deadline, limite)


ESPERA_CARGA = 6 * 3600  # segundos: más que la carga más larga medida con su despliegue


def plazo_de_carga(deadline, entorno=None):
    """En el PC no hay límite de job: la PR ya en verde aguarda a que acabe la carga, no lo que quede de su CI."""
    return deadline if limite_del_job(entorno) is not None else max(deadline, time.monotonic() + ESPERA_CARGA)


def esperar_escritores(ceder_a, deadline, poll=60, datos=False):
    # Tras el corte (ADR 0002) la PR no lleva páginas generadas: fusionarla en mitad de la carga no le repite nada,
    # salvo que lleve datos de libros (`datos`), que siguen en git y los reescribe la carga. 29/12: la #3401 y la
    # #3408, de textos, entraron en plena carga y dejaron la #3403 en conflicto.
    if not datos and not materializar.versionado():
        return
    propio = os.environ.get('GITHUB_RUN_ID', '')
    while True:
        try:
            activos = [f"{wf}#{item['databaseId']}" for wf in ceder_a
                       for item in gh_listas.lista(gh, 'run', 'list', '--workflow', wf, '--status', 'in_progress',
                                                   '--json', 'databaseId', tope=100)
                       if str(item['databaseId']) != propio]
        except (subprocess.SubprocessError, OSError) as error:  # sin saberlo no se fusiona: se vuelve a preguntar
            activos = [f'sin respuesta de GitHub: {type(error).__name__}']
        if not activos:
            return
        if time.monotonic() >= deadline:
            raise PrAbierta(f'La carga sigue en curso ({", ".join(activos)}); PR abierta, la fusiona el siguiente cron')
        print(f'ESPERA: carga en curso ({", ".join(activos)}); no se fusiona hasta que termine', flush=True)
        time.sleep(poll)


# Código que decide un veredicto de CI: si main lo cambia tras abrirse la PR, repetir la CI sobre el mismo commit
# vuelve a usar el código viejo. 15/11: #1333 y #1336 fallaron con pruebas ya arregladas en main (#1332, #1335).
QA_CODE_PREFIXES = ('qa/', 'tests/', 'scripts/', '.github/', 'package.json', 'package-lock.json')
QA_REFRESHES = 2
MIN_REFRESH_BUDGET = 1800  # segundos; con menos no cabe otra vuelta completa de CI
# Cada cuánto se mira si main cambió entradas de lo generado mientras corre la CI. 29/11, carga 46194398024: #1609
# entró en main a las 23:53 y el publicador no lo vio hasta las 02:13, al acabar la CI completa de #1647 sobre una
# base ya vieja; la regeneración empezó sin tiempo y GitHub canceló el job. La CI de una cabeza que ya no se puede
# fusionar no sirve: se suelta en cuanto se ve (una comparación barata), no al final.
VIGILAR_MAIN = 600


GENERATED_BRANCH = re.compile(r'automation/[a-zA-Z0-9][a-zA-Z0-9._-]*')


def main_cambio_qa(repo, sha):
    """Ficheros de código de CI que main tiene y la cabeza de la PR no (vacío si no hay)."""
    data = comparar(repo, sha, 'main')
    if not data.get('ahead_by'):
        return []
    files = data.get('files', [])
    if len(files) >= 300 and not data.get('completo'):  # la API trunca la lista: el arreglo de QA puede estar fuera; se cuenta como cambio
        return [item['filename'] for item in files[:5]] + ['…']
    return [item['filename'] for item in files if item['filename'].startswith(QA_CODE_PREFIXES)]


DETERMINISTA = re.compile(r'^\S*\s*FALLA:? tests/\S+', re.M)


def registro_job(repo, job_id):
    """Registro de un job de Actions. Los registros llevan colores ANSI y `gh api` (>= 2.8x) se niega a sacarlos sin
    `--allow-escape-sequences`: sin la opción, fallo_determinista daba siempre False y cada fallo determinista de la
    puerta se repetía entero (~22 min, noche del 24/11). Un gh antiguo que no conozca la opción falla con ella: se lee
    entonces sin ella, sin mirar el texto del error (cambia con la versión y el idioma); si también falla, sube."""
    ruta = f'repos/{repo}/actions/jobs/{job_id}/logs'
    try:
        return gh('api', '--allow-escape-sequences', ruta)
    except subprocess.CalledProcessError:
        return gh('api', ruta)


def firmas_deterministas(repo, run_id):
    """Los `tests/...` que la ejecución fallida marca con `FALLA:`, ordenados y sin repetir; [] si no hay o no se pueden
    leer los registros (entonces se reintenta como siempre). Un registro ilegible no borra las firmas de los demás."""
    firmas = set()
    try:
        jobs = gh_listas.rest_todas(lambda ruta: json.loads(gh('api', ruta)), f'repos/{repo}/actions/runs/{run_id}/jobs', 'jobs')
    except Exception:  # noqa: BLE001 - sin lista de jobs, el reintento de siempre
        return []
    for job in jobs:
        if job.get('conclusion') != 'failure':
            continue
        try:
            lineas = DETERMINISTA.findall(registro_job(repo, job['id']))
        except Exception:  # noqa: BLE001 - este registro no se lee; se conservan las firmas ya leídas
            continue
        for linea in lineas:
            firmas.add(linea[linea.index('tests/'):])
    return sorted(firmas)


def pasos_fallidos(repo, run_id):
    """«job: paso» de cada paso fallido de la ejecución, por la lista de jobs (sin leer registros, que cambian de
    formato con la versión de gh). El fallo de content-index-check caía varias noches sin que el registro local dijera
    qué paso lo tumbaba; [] si no se puede consultar."""
    try:
        jobs = gh_listas.rest_todas(lambda ruta: json.loads(gh('api', ruta)), f'repos/{repo}/actions/runs/{run_id}/jobs', 'jobs')
    except Exception:  # noqa: BLE001 - diagnóstico: nunca cambia el resultado
        return []
    return [f'{job.get("name")}: {paso.get("name")}' for job in jobs for paso in job.get('steps') or []
            if paso.get('conclusion') == 'failure']


def anotar_fallo(firmas, entorno=None):
    """Deja la firma del fallo determinista en $RUNNER_TEMP/carga-fallo.json para el libro de la noche
    (scripts/noche.py: con el mismo código ni el reintento ni los relojes repiten la carga). Sin RUNNER_TEMP (local)
    no hace nada; un fallo al escribir no cambia el resultado de la carga."""
    entorno = os.environ if entorno is None else entorno
    if not entorno.get('RUNNER_TEMP') or not firmas:
        return
    try:
        Path(entorno['RUNNER_TEMP'], 'carga-fallo.json').write_text(
            json.dumps({'clase': 'determinista', 'firma': ', '.join(firmas)}, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def fallo_determinista(repo, run_id):
    """True si la ejecución fallida trae un `FALLA: tests/...` (un test concreto que falló sobre los datos de la
    PR): repetir el mismo commit da el mismo fallo y cuesta otra puerta entera (~22 min). Un job cancelado, un corte de
    red o un runner caído no escriben esa línea, y esos sí se reintentan. Si no se pueden leer los registros, se
    reintenta como siempre."""
    return bool(firmas_deterministas(repo, run_id))


# La API de ficheros de una PR devuelve como mucho 3000 (documentado) sin avisar, y una carga del catálogo cambia
# ~11 000 (10 954 en #1567-#1578): la guarda de rutas permitidas solo veía la primera cuarta parte (caso 22 de la
# ronda 2 GPT, 25/11). Con el tope alcanzado, la lista sale de git, que no corta.
TOPE_FICHEROS_PR = 3000


def _git_salida(*args, cwd=None):
    return proceso.git(['git', *args], cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=600).stdout


def _ficheros_git(git, base, head):
    """Ficheros cambiados de `base` a `head` con el formato de la API ({'filename', 'previous_filename'?})."""
    campos = git('diff', '--name-status', '-z', '--no-color', '-M', base, head).split('\0')
    completos, i = [], 0
    while i < len(campos) and campos[i]:
        if campos[i][:1] in 'RC':
            completos.append({'filename': campos[i + 2], 'previous_filename': campos[i + 1]})
            i += 3
        else:
            completos.append({'filename': campos[i + 1]})
            i += 2
    return completos


def comparar(repo, base, head, *, jq=None, gh_=None, git=_git_salida):
    """`gh api repos/{repo}/compare/{base}...{head}` (con `--jq` opcional) que no cae si la API no puede comparar.

    Clase de fallo (27/11, carga 46054825375): con 10 419 libros la API responde HTTP 422 «this diff is taking too
    long to generate» y resume_pending tumbaba la carga entera. Si la API falla, status/ahead_by/behind_by/files
    salen de git (lo mismo que calcula la API, sin tope de 300 ficheros: `completo` lo indica). Si git tampoco
    puede, falla: un estado inventado no sirve para decidir qué se fusiona.
    jq solo admite '.status' (el único filtro que usan los llamadores)."""
    if jq not in (None, '.status'):
        raise ValueError(f'comparar: filtro no soportado {jq!r}')
    try:
        salida = (gh_ or gh)('api', f'repos/{repo}/compare/{base}...{head}', *(('--jq', jq) if jq else ()))
        return salida if jq else json.loads(salida)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as error:
        print(f'compare {base}...{head} sin API ({error}); se calcula con git.', flush=True)
    git('fetch', '--quiet', '--no-tags', 'origin', *dict.fromkeys(('main', base, head)))
    local = lambda ref: 'origin/main' if ref == 'main' else ref
    b, h = local(base), local(head)
    detras, delante = (int(n) for n in git('rev-list', '--left-right', '--count', f'{b}...{h}').split())
    status = ('identical' if not (delante or detras) else 'ahead' if not detras else
              'behind' if not delante else 'diverged')
    if jq:
        return status
    return {'status': status, 'ahead_by': delante, 'behind_by': detras, 'completo': True,
            'files': _ficheros_git(git, git('merge-base', b, h).strip(), h)}


def ficheros_pr(repo, pr, *, gh_=None, git=_git_salida, tope=TOPE_FICHEROS_PR):
    """Ficheros de la PR como los da la API ({'filename', 'previous_filename'?}), completos aunque pasen del tope.

    Por encima del tope compara en local la cabeza de la PR con su base común con main (lo mismo que enseña la PR).
    Si la API no puede dar la lista (27/11, carga 46028944813: HTTP 422 «this diff is taking too long to generate»
    con 10 419 libros, o un 5xx) también sale de git: la API es un atajo, no la fuente.
    Si git no puede, falla: una lista incompleta no sirve para decidir que todo está permitido."""
    try:
        pages = json.loads((gh_ or gh)('api', '--paginate', '--slurp', f'repos/{repo}/pulls/{pr["number"]}/files?per_page=100'))
        items = [item for page in pages for item in page]
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as error:
        print(f'Ficheros de la PR #{pr["number"]} sin API ({error}); se listan con git.', flush=True)
        items = []
    else:
        if len(items) < tope:
            return items
    head = pr['headRefOid']
    git('fetch', '--quiet', '--no-tags', 'origin', 'main', head)
    base = git('merge-base', 'origin/main', head).strip()
    completos = _ficheros_git(git, base, head)
    if len(completos) < len(items):
        raise ValueError(f'git ve {len(completos)} ficheros y la API {len(items)}: la lista de la PR no cuadra')
    return completos


def cancelar_si_sigue(run_id):
    """Cancela una ejecución obsoleta; si terminó entre el listado y la cancelación, no es un error."""
    try:
        gh('run', 'cancel', str(run_id))
    except subprocess.CalledProcessError:
        if json.loads(gh('run', 'view', str(run_id), '--json', 'status'))['status'] != 'completed':
            raise


def admite_inputs(workflow):
    """El flujo se puede despachar en otro modo (`workflow_dispatch: inputs:`)."""
    ruta = Path(__file__).resolve().parents[1] / '.github/workflows' / workflow
    lineas = ruta.read_text(encoding='utf-8').splitlines() if ruta.is_file() else []
    lineas = [limpia for limpia in map(str.strip, lineas) if limpia and not limpia.startswith('#')]
    return any(linea.startswith('workflow_dispatch:') and siguiente.startswith('inputs:')
               for linea, siguiente in zip(lineas, lineas[1:]))


def estado_rama(repo, branch, number):
    """'existe' | 'fusionada' | 'cerrada': qué fue de la rama de datos antes de despachar CI sobre ella.

    15/12 (carga 49428211342): el lote 2 vio la PR #2281 abierta, esperó la CI de pull_request y, al despachar
    broken-links.yml, la rama ya no existía (la PR se fusionó a los 10 s y su rama se borró): HTTP 422 «No ref found»
    tumbó el lote entero. Despachar sobre una rama que ya no existe nunca es un fallo de la carga.
    """
    try:
        gh('api', f'repos/{repo}/git/ref/heads/{branch}')
        return 'existe'
    except subprocess.CalledProcessError as exc:
        # Solo «no existe» cuenta como rama desaparecida; un 5xx o un permiso se propagan.
        if not any(m in (exc.stderr or '') for m in ('Not Found', 'HTTP 404', 'No ref found')):
            raise
    return 'fusionada' if json.loads(gh('pr', 'view', str(number), '--json', 'state'))['state'] == 'MERGED' else 'cerrada'


def rama_desaparecida(repo, branch, number, workflow):
    """La rama de datos se fusionó (sus datos ya están en main) o se cerró: no se despacha nada más sobre ella.

    Fusionada: la carga sigue, sin error. Cerrada sin fusionar: StaleMerge, el flujo regenera desde main."""
    estado = estado_rama(repo, branch, number)
    print(f'::warning::La rama {branch} ya no existe ({estado}, PR #{number}); no se despacha {workflow} ni se espera su CI.',
          flush=True)
    if estado == 'cerrada':
        raise StaleMerge(f'La PR #{number} se cerró sin fusionar y su rama desapareció; se regenera desde main')


def publish_generated(branch, allowed_path, workflows, **opciones):
    """Valida la PR generada con sus workflows y la fusiona (ver _publish_generated). Si sale sin veredicto
    (excepción, plazo, rama desaparecida, SIGTERM de un job cancelado), cierra sus `pending` con `error`
    INTERRUMPIDA. Un SIGKILL no pasa por aquí: lo recoge cerrar_pendientes_viejos en la siguiente publicación."""
    abiertos = {}
    instalado = threading.current_thread() is threading.main_thread()
    if instalado:
        def terminar(signum, _frame):
            raise SystemExit(128 + signum)
        previo = signal.signal(signal.SIGTERM, terminar)
    try:
        return _publish_generated(branch, allowed_path, workflows, abiertos=abiertos, **opciones)
    finally:
        cerrar_interrumpidos(abiertos)
        if instalado:
            signal.signal(signal.SIGTERM, signal.SIG_DFL if previo is None else previo)


def _publish_generated(branch, allowed_path, workflows, *, timeout=5400, deploy_before=False, pr_wait=120,
                       ceder_a=(), ceder_datos=False, qa_refreshes=QA_REFRESHES, tras_fusion=(), abiertos):
    # La rama acaba como argumento de `gh`: solo ramas generadas, sin espacios ni opciones.
    if not GENERATED_BRANCH.fullmatch(branch):
        raise ValueError(f'Rama no generada: {branch!r}')
    started = time.monotonic()
    repo = gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
    pr = json.loads(gh('pr', 'view', branch, '--json', 'number,headRefOid,baseRefName,baseRefOid,state'))
    if pr['baseRefName'] != 'main' or pr['state'] != 'OPEN':
        raise ValueError('Expected an open PR targeting main')
    sha = pr['headRefOid']

    def informar(context, state, url):  # anota los pending abiertos: publish_generated los cierra si sale sin veredicto
        report_job(repo, sha, context, state, url)
        if state == 'pending':
            abiertos[(repo, sha, context)] = url
        else:
            abiertos.pop((repo, sha, context), None)

    comprobar_ruleset(repo, workflows)
    paths = ficheros_pr(repo, pr)
    if not paths or any(not allowed_path(item['filename']) or (item.get('previous_filename') and not allowed_path(item['previous_filename'])) for item in paths):
        raise ValueError('PR contains a path outside the generated-artifact policy')
    def runs_on_sha(workflow, event, exclude=frozenset()):
        runs = gh_listas.lista(gh, 'run', 'list', '--workflow', workflow, '--branch', branch, '--commit', sha,
                               '--event', event, '--json', 'databaseId,headSha,status,conclusion,attempt', tope=100)
        return [item for item in runs if item['databaseId'] not in exclude and item['headSha'] == sha]

    # A PR opened with a user token already starts its pull_request CI on this exact commit; dispatching the same
    # workflows again doubled the queue (20 concurrent jobs on the free plan). Reuse those runs and dispatch only
    # what is missing. A PR opened with GITHUB_TOKEN starts nothing, so after a short wait everything is dispatched.
    # Only runs that actually execute: one waiting for approval or cancelled would leave the poll waiting until timeout.
    def runnable(item):
        return item['status'] in {'queued', 'in_progress', 'completed'} and item['conclusion'] not in {
            'action_required', 'cancelled', 'stale', 'skipped', 'startup_failure'}

    source, pinned = {}, {}
    for attempt in range(pr_wait // 30 + 1):
        for workflow in workflows:
            usable = [item for item in runs_on_sha(workflow, 'pull_request') if runnable(item)]
            if workflow not in source and usable:
                # The chosen run is pinned: polling never drifts to another run of the same commit.
                source[workflow], pinned[workflow] = ('pull_request', frozenset()), usable[0]['databaseId']
        if len(source) == len(workflows) or attempt == pr_wait // 30:
            break
        time.sleep(30)
    # Un despacho anterior de este mismo commit (la carga que soltó la PR por tiempo) vale igual que una ejecución
    # pull_request: repetirlo volvía a la cola y agotaba otro plazo (30/11, #1666). Si alguno falló, se despacha de nuevo.
    # Un flujo con `inputs` no se reutiliza: el listado no dice con cuáles corrió (Codex #1668: una captura de bases de
    # visual-regression acaba verde sin comparar nada).
    def despachada(workflow):
        if admite_inputs(workflow):
            return None
        runs = [item for item in runs_on_sha(workflow, 'workflow_dispatch') if runnable(item)]
        if any(item['status'] == 'completed' and item['conclusion'] != 'success' for item in runs):
            return None
        verdes = [item for item in runs if item['status'] == 'completed']
        return (verdes or runs or [{}])[0].get('databaseId')

    for workflow in workflows:
        if workflow in source:
            # Una ejecución pull_request ya publica su comprobación en la PR: un estado a mano la duplicaría (r4 F6).
            print(f'REUSE pull_request run {pinned[workflow]} of {workflow} @ {sha}', flush=True)
            continue
        for context in REQUIRED_JOBS.get(workflow, ()):
            informar(context, 'pending', f'https://github.com/{repo}/pull/{pr["number"]}')
        previa = despachada(workflow)
        if previa is not None:
            print(f'REUSE workflow_dispatch run {previa} of {workflow} @ {sha}', flush=True)
        # Se fija por su id: el sondeo nunca salta a otra ejecución del mismo commit.
        source[workflow] = ('workflow_dispatch', frozenset())
        if previa is None:
            try:
                if estado_rama(repo, branch, pr['number']) == 'existe':
                    pinned[workflow] = despachar(repo, workflow, branch)
                    continue
            except subprocess.CalledProcessError as exc:
                # La rama pudo desaparecer entre la comprobación y el POST: se vuelve a mirar antes de fallar.
                if 'No ref found' not in (exc.stderr or '') or estado_rama(repo, branch, pr['number']) == 'existe':
                    raise
            return rama_desaparecida(repo, branch, pr['number'], workflow)
        pinned[workflow] = previa

    deadline = recortar_al_job(time.monotonic() + timeout)
    if deadline <= time.monotonic():
        raise PrAbierta('No queda tiempo del job para la CI; PR abierta, la fusiona el siguiente cron')
    pending = set(workflows)
    retried = set()
    # Intento de la ejecución al relanzarla: tras `run rerun` el listado puede devolver aún el intento viejo
    # (completed, failure) unos segundos; contarlo como el resultado del reintento paraba la carga sin haberlo
    # esperado (caso 15 de la revisión GPT, 25/11). Sin campo `attempt` (gh antiguo) se mira como antes.
    relanzado = {}
    vigilar_en = time.monotonic() + VIGILAR_MAIN
    while pending:
        if time.monotonic() >= deadline:
            raise PrAbierta(f'CI timed out; PR left open: {sorted(pending)}')
        if time.monotonic() >= vigilar_en:
            vigilar_en = time.monotonic() + VIGILAR_MAIN
            # Otra carga pudo fusionar la PR mientras se esperaba su CI: sin rama no hay nada que esperar.
            if estado_rama(repo, branch, pr['number']) != 'existe':
                return rama_desaparecida(repo, branch, pr['number'], 'la CI en curso')
            try:
                entradas = main_cambio_entradas(repo, sha)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as error:
                entradas = []  # sin comparación no se decide nada aquí: la comprobación final sigue antes de fusionar
                print(f'No se pudo comparar con main durante la CI ({error}); se sigue esperando', flush=True)
            if entradas:
                for other in pending:  # la cabeza vieja ya no se fusiona: libera la cola, sin frenar la regeneración
                    try:
                        for item in runs_on_sha(other, *source[other]):
                            if item['status'] != 'completed':
                                try:
                                    cancelar_si_sigue(item['databaseId'])
                                except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                                    print(f'No se pudo cancelar {item["databaseId"]} ({error})', flush=True)
                    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as error:
                        print(f'No se pudo listar {other} para cancelarla ({error})', flush=True)
                raise StaleMerge(f'main cambió entradas de lo generado ({", ".join(entradas[:5])}) durante la CI '
                                 f'de #{pr["number"]}; se regenera desde main sin esperar al final de la CI')
        for workflow in sorted(pending):
            current = [item for item in runs_on_sha(workflow, *source[workflow])
                       if workflow not in pinned or item['databaseId'] == pinned[workflow]]
            if not current:
                continue
            result = current[0]
            if result['status'] != 'completed':
                continue
            if relanzado.get(workflow) is not None and result.get('attempt') is not None \
                    and result['attempt'] <= relanzado[workflow]:
                continue  # el reintento aún no figura: es el intento que ya falló
            url = f'https://github.com/{repo}/actions/runs/{result["databaseId"]}'
            contexts = REQUIRED_JOBS.get(workflow, ())
            # Solo las ejecuciones despachadas necesitan su estado a mano; las pull_request ya figuran en la PR.
            manual = source[workflow][0] == 'workflow_dispatch'
            if result['conclusion'] != 'success':
                # Browser jobs fail sporadically (one in four bot PRs lost its day this way);
                # a single rerun of the failed jobs on the same commit still needs real green.
                # main cambió entradas de lo generado (datos, html, plantillas) aunque no tocara código de QA: repetir
                # el mismo commit, o traer main con update-branch, deja lo generado desfasado frente al main actual
                # (un simple merge de dos regeneraciones no es una regeneración real). Se regenera desde main siempre,
                # haya o no cambiado también el código de QA (16/11: PR #1328 se quedó 3 noches reintentando lo mismo).
                entradas = main_cambio_entradas(repo, sha)
                if entradas:
                    raise StaleMerge(f'main cambió entradas de lo generado ({", ".join(entradas[:5])}) durante la CI '
                                     f'de #{pr["number"]}; se regenera desde main')
                # Si main cambió el código de CI desde esta cabeza (un arreglo de pruebas a mitad de carga), repetir el
                # mismo commit da el mismo fallo: se trae main a la rama y se valida la cabeza nueva desde cero.
                remaining = timeout - (time.monotonic() - started)
                puede_refrescar = qa_refreshes > 0 and remaining > MIN_REFRESH_BUDGET
                cambios = main_cambio_qa(repo, sha)
                if cambios and not puede_refrescar:
                    # Sin refrescos (o sin tiempo) repetir el commit daría el mismo fallo contra el código viejo: la
                    # PR de textos cayó así dos noches (#2087: refresco gastado, main trajo el arreglo después, y el
                    # reintento volvió a fallar con el mismo commit). Se regenera desde main, no se repite.
                    raise StaleMerge(f'{workflow} falló y main cambió {", ".join(cambios[:5])} desde esta cabeza; '
                                     f'ya no se puede poner al día #{pr["number"]}: se regenera desde main')
                if cambios:
                    print(f'REFRESH {workflow} ({result["databaseId"]}) falló y main cambió {", ".join(cambios[:5])}; '
                          'actualizo la rama con main y repito la CI', flush=True)
                    try:
                        gh('api', '--method', 'PUT', f'repos/{repo}/pulls/{pr["number"]}/update-branch',
                           '-f', f'expected_head_sha={sha}')
                    except subprocess.CalledProcessError:
                        raise StaleMerge(f'#{pr["number"]} no se puede poner al día con main; se regenera') from None
                    for _ in range(20):  # la API responde 202 antes de mover la cabeza
                        nueva = json.loads(gh('pr', 'view', branch, '--json', 'headRefOid'))['headRefOid']
                        if nueva != sha:
                            break
                        time.sleep(15)
                    else:
                        raise RuntimeError(f'update-branch de #{pr["number"]} no movió la cabeza; PR left open')
                    # update-branch fusiona la main de ese instante, no la comparada arriba: si entre medias entraron
                    # entradas de builders, ya están en la cabeza nueva y solo se ven comparando las dos cabezas.
                    entradas = main_cambio_entradas(repo, sha, nueva)
                    if entradas:
                        raise StaleMerge(f'la puesta al día de #{pr["number"]} trajo entradas de lo generado '
                                         f'({", ".join(entradas[:5])}); se regenera desde main')
                    if manual:
                        for context in contexts:
                            informar(context, 'failure', url)
                    for other in pending - {workflow}:  # la cabeza vieja ya no se fusiona: libera la cola
                        for item in runs_on_sha(other, *source[other]):
                            if item['status'] != 'completed':
                                cancelar_si_sigue(item['databaseId'])
                    remaining = timeout - (time.monotonic() - started)  # descontar la actualización y los sondeos
                    return publish_generated(branch, allowed_path, workflows, timeout=int(remaining),
                                             deploy_before=deploy_before, pr_wait=pr_wait, ceder_a=ceder_a,
                                             qa_refreshes=qa_refreshes - 1, tras_fusion=tras_fusion)
                firmas = firmas_deterministas(repo, result['databaseId'])
                if firmas:  # también tras un reintento: la carga cae por esto y el libro de la noche lo anota
                    anotar_fallo(firmas)
                if workflow not in retried and firmas:
                    retried.add(workflow)  # el reintento daría el mismo fallo: se para ya, sin gastar otra puerta
                    print(f'SIN RETRY {workflow} ({result["databaseId"]}): fallo de un test concreto: {", ".join(firmas)}', flush=True)
                if workflow not in retried:
                    retried.add(workflow)
                    relanzado[workflow] = result.get('attempt')
                    gh('run', 'rerun', str(result['databaseId']), '--failed')
                    print(f'RETRY {workflow} ({result["databaseId"]})', flush=True)
                    continue
                if manual:
                    for context in contexts:
                        informar(context, 'failure', url)
                pasos = pasos_fallidos(repo, result['databaseId'])
                raise RuntimeError(f'{workflow} failed ({result["databaseId"]}); PR left open'
                                   + (f' [pasos: {"; ".join(pasos[:6])}]' if pasos else ''))
            if contexts:
                # Una matriz (reflow 8 shards, más reintentos) pasa de la página de 30: el job buscado quedaba fuera.
                jobs = gh_listas.rest_todas(lambda ruta: json.loads(gh('api', ruta)),
                                            f'repos/{repo}/actions/runs/{result["databaseId"]}/jobs', 'jobs')
                por_contexto = {context: [job for job in jobs if job['name'] == context] for context in contexts}
                # GitHub can report the run as completed while its job record still reads in_progress
                # (lighthouse 42011162941: every step green, job closed minutes later). Keep polling
                # until the job itself closes; the deadline still bounds the wait.
                if any(len(m) == 1 and m[0].get('status') != 'completed' for m in por_contexto.values()):
                    continue
                malos = [context for context, m in por_contexto.items()
                         if len(m) != 1 or not (m[0]['conclusion'] == 'success' or saltado_por_plan(jobs, m[0]))]
                if malos:
                    if manual:
                        for context in contexts:
                            informar(context, 'failure', url)
                    raise RuntimeError(f'{workflow}: required job missing, skipped or unsuccessful: {", ".join(malos)}')
                if manual:
                    for context, m in por_contexto.items():
                        informar(context, 'success', m[0]['html_url'])
            pending.remove(workflow)
            print(f'PASS {workflow} @ {sha}', flush=True)
        if pending:
            time.sleep(30)

    esperar_escritores(ceder_a, plazo_de_carga(deadline) if ceder_datos else deadline, datos=ceder_datos)
    movidas = main_cambio_entradas(repo, sha)
    if movidas:
        raise StaleMerge(f'main cambió entradas de lo generado durante la CI de #{pr["number"]} '
                         f'({", ".join(movidas[:5])}); se regenera desde main')
    # A concurrent edit or newer main must pass normal branch rules too.
    # No --admin or bypass; every reported success above has real job evidence.
    try:
        gh('pr', 'merge', str(pr['number']), '--squash', '--match-head-commit', sha,
           '--subject', f'Actualizar artefactos generados (#{pr["number"]})',
           '--body', 'Actualización automática validada por los workflows y las reglas de main.')
    except subprocess.CalledProcessError:
        state = json.loads(gh('pr', 'view', str(pr['number']), '--json', 'mergeable,mergeStateStatus'))
        if state.get('mergeable') == 'CONFLICTING' or state.get('mergeStateStatus') in {'DIRTY', 'BEHIND'}:
            raise StaleMerge(f'main avanzó durante la CI de #{pr["number"]}; se regenera desde main') from None
        raise
    merged = json.loads(gh('pr', 'view', str(pr['number']), '--json', 'state,mergeCommit'))
    if merged['state'] != 'MERGED':
        raise RuntimeError('PR was not merged; refusing to deploy')
    # A GITHUB_TOKEN merge does not fire push CI/Pages either. Dispatch Pages
    # explicitly; its workflow_run starts the existing live production audits.
    propio = despachar(repo, 'deploy-pages.yml', 'main', **({'before_sha': pr['baseRefOid']} if deploy_before else {}))
    merged_sha = merged['mergeCommit']['oid']
    print(f'Dispatched Pages after validated merge {merged_sha}', flush=True)
    for workflow in tras_fusion:  # la QA de lo publicado corre en main y no frena: su rojo lo recoge el pulso
        try:
            despachar(repo, workflow, 'main')
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, RuntimeError, ValueError, KeyError) as error:
            print(f'::warning::No se pudo lanzar {workflow} en main tras la fusión ({error})', flush=True)
    if deploy_before:
        deadline = recortar_al_job(time.monotonic() + 1800)
        followed = None  # deploy posterior que contiene merged_sha, tras cancelarse el nuestro por concurrencia
        redespachado = False
        current = None
        while time.monotonic() < deadline:
            if followed is None:
                # Nuestro deploy, por su id. `ref main` despacha desde la punta: si main avanzó tras la fusión su
                # commit es posterior y debe contener el merge (#1312); si no lo contiene, no valida nada.
                current = ejecucion(repo, propio, hasta=deadline)
                if current['headSha'] != merged_sha and comparar(
                        repo, merged_sha, current['headSha'], jq='.status') not in ('ahead', 'identical'):
                    raise RuntimeError(f'Pages {propio} @ {current["headSha"]} no contiene el merge {merged_sha}')
            else:
                current = superseding_pages(repo, merged_sha, followed)
            if current and current['status'] == 'completed':
                if current['conclusion'] == 'cancelled':
                    # deploy-pages tiene concurrency cancel-in-progress: un push posterior a main cancela este deploy
                    # y publica también nuestro commit. 2026-11-04: la ingesta 41906759739 fallaba por eso tras mergear.
                    nxt = superseding_pages(repo, merged_sha, current['databaseId'])
                    if nxt:
                        print(f'Pages {current["databaseId"]} cancelled; following {nxt["databaseId"]} @ {nxt["headSha"]}', flush=True)
                        followed = current['databaseId']
                    time.sleep(30)
                    continue
                if current['conclusion'] != 'success':
                    # Los datos ya están en main: un deploy fallido se reintenta una vez (fallo pasajero de Pages)
                    # antes de dar la carga por fallida.
                    if not redespachado:
                        redespachado = True
                        print(f'::warning::Pages {current["databaseId"]} falló para {merged_sha}; se despacha otra vez', flush=True)
                        propio, followed, current = despachar(repo, 'deploy-pages.yml', 'main', before_sha=pr['baseRefOid']), None, None
                        continue
                    raise RuntimeError(f'Pages failed for {merged_sha}: {current["databaseId"]}')
                print(f'PASS Pages and production smoke @ {merged_sha}: {current["databaseId"]} @ {current["headSha"]}', flush=True)
                return
            if time.monotonic() + 30 >= deadline:
                break  # decide con esta observación, no con una vieja tras la última pausa (CodeRabbit #1597)
            time.sleep(30)
        if current and current['status'] != 'completed':
            # 26/11 (carga 45776893030): Pages tardó 32 min y la espera, recortada al job, tumbó una carga ya fusionada.
            # El deploy sigue en marcha con el merge dentro; la auditoría post-deploy verifica producción.
            print(f'::warning::Pages {current["databaseId"]} sigue en curso con {merged_sha} al agotar la espera; '
                  'la verificación queda para la auditoría post-deploy', flush=True)
            return
        raise TimeoutError(f'Pages did not complete for exact merged commit {merged_sha}')


def run(branch: str, timeout: int = 5400):
    if not re.fullmatch(r'automation/radar-clock-[a-zA-Z0-9-]+', branch):
        raise ValueError('Only generated radar-clock branches are accepted')
    allowed = {'convocatorias-escritores/index.html', 'convocatorias-escritores/opportunities.json',
               'convocatorias-escritores/deadlines.ics', 'data/radar-opportunities.json', '.lycheeignore'}
    # pagefind/ ya no se versiona (lo construye el deploy): el radar no lo publica.
    publish_generated(branch, lambda p: p in allowed or (p.startswith('editoriales/') and p.endswith('.html')),
                      WORKFLOWS, timeout=timeout, ceder_a=CARGA)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--branch', required=True)
    args = parser.parse_args()
    try:
        run(args.branch)
    except StaleMerge as exc:
        # El workflow lo ve por el código y se relanza ya, sin esperar al siguiente cron (04/12: entre crons pasaban
        # horas y la carga de la noche fallaba entera por radar caducado).
        print(f'::warning::{exc}', flush=True)
        sys.exit(STALE_EXIT_CODE)
