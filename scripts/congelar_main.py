#!/usr/bin/env python3
"""Congela main mientras una carga de libros o un refresco del radar están en marcha (check de PR «Espera a la carga»).

Cada avance de main durante la PR de datos repite su CI (~75 min) y la ingesta sale con código 75 (StaleMerge); el
24/11 una fusión durante el refresco del radar lo dejó sin regenerar y dos cargas salieron rojas. Hasta ahora era una
norma («consultar carga_en_curso.py antes de fusionar»); este check la hace vinculante: una PR ajena a la carga
espera aquí, sin gastar CI, hasta que no quede ninguna ejecución de los flujos que escriben en main, y solo entonces
se puede fusionar.

No bloquea: las PR de la propia carga (automation/…), la etiqueta `sin-congelar` (emergencias) ni cuando no se puede
mirar (abre en vez de cerrar: un fallo de gh no debe parar el repositorio).

Falla rápido (02/12): esperar dentro del check ocupaba un runner hasta 330 min por PR; con 15 PR abiertas, 15 de los
20 huecos de Actions quedaban parados durante toda la carga. Ahora, con carga en marcha, el check cae en segundos y el
segador (`descongelar`, al acabar la carga y cada hora) relanza las puertas que cayeron así (`relanzar_esperas`).

    python scripts/congelar_main.py            # lee HEAD_REF y ETIQUETAS del entorno (las pone el workflow)
    python scripts/congelar_main.py congelar   # al empezar una carga: las PR abiertas ajenas pasan a borrador
    python scripts/congelar_main.py descongelar  # al acabar una carga (segador): vuelven, si no queda otra

El check solo corre al abrir o actualizar la PR: una PR que ya estaba verde antes de la carga se podía fusionar en
mitad de ella (caso 6 de la revisión GPT, 25/11; el 23/11 se fusionaron dos con una carga en marcha). Al empezar,
la carga pasa a borrador las PR abiertas que no son de la carga, con la etiqueta ETIQUETA_CARGA (un borrador no
se fusiona, ni a mano ni con auto-merge, y no gasta runners esperando); al acabar la última carga de la cola
vuelven a «lista para revisar» solo las que llevan esa etiqueta (los borradores del autor siguen siéndolo). Pasar a
borrador y volver no dispara la CI (los flujos no escuchan converted_to_draft ni ready_for_review).
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import gh_listas  # noqa: E402

FLUJOS = ('reading-catalogue-sync.yml', 'radar-clock-refresh.yml')
ACTIVOS = ('in_progress', 'queued', 'waiting', 'pending', 'requested')
EXENTAS = ('automation/', 'revision/')  # la carga y su refresco publican por aquí; las de revisión no se fusionan
ETIQUETA = 'sin-congelar'
TOPE_MIN = 0  # minutos de espera dentro del check antes de fallar: 0 = falla al primer vistazo (relanza el segador)
CADA_S = 120
ETIQUETA_CARGA = 'congelada-por-carga'
# Pasar a borrador desactiva el auto-merge y volver a «lista» no lo reactiva: sin anotarlo, una reparación que iba a
# entrar sola se quedaba abierta tras la noche (caso 1 de la ronda 2 GPT, 25/11).
ETIQUETA_AUTO = 'congelada-con-auto-merge'
# El listado de Actions puede tardar en mostrar la carga que la anterior acaba de despachar (caso 2 de la ronda 2):
# el segador mira dos veces, con esta pausa, antes de devolver las PR.
CONFIRMAR_S = 90
REINTENTO_S = 5  # entre intentos de devolver a borrador una PR soltada justo antes de una carga
CARGA = 'reading-catalogue-sync.yml'
# El run-name de un dry_run. No escribe en main, y esperarlo lo alarga: el 30/11 las PR que lo esperaban ocupaban los
# runners que el ensayo necesitaba (46432990464, 21 min en cola).
ENSAYO = 'Ensayo sin publicar'
ERRORES = 3  # consultas fallidas seguidas antes de abrir: un 502 suelto de gh no abre main en plena carga
PUERTA = 'required-merge-gate.yml'
JOB_ESPERA = 'Espera a la carga'
# El job de espera también comprueba el lock (CI-021): solo una caída en ESTE paso es congelación y se relanza.
PASO_ESPERA = 'Esperar a que acabe la carga'
MAX_INTENTOS = 20  # GitHub admite 50 reintentos por run; más de 20 noches seguidas cayendo es otra cosa
# GitHub no lista más ficheros de una PR: con 3.000 no se sabe si alguno de detrás es entrada de la carga.
MAX_FICHEROS = 3000


def _gh(*args):
    return subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=True, timeout=120).stdout


def gh_runs(flujo):
    # Una ventana a propósito: las 20 ejecuciones más recientes del flujo; una en curso siempre está entre ellas.
    return gh_listas.ultimas(_gh, 'run', 'list', '-w', flujo, '--json', 'databaseId,status,createdAt,event,displayTitle', n=20)


# 03/12: la espera ocupa un runner mientras mira. Contaba también las ejecuciones en cola: con Actions saturado, el
# refresco del radar 47102839699 llevaba 1,5 h en cola y varias «Espera a la carga» ocupaban runners esperándolo, que
# eran justo los que necesitaba para arrancar. Una ejecución en cola aún no escribe en main y, si es una carga, al
# arrancar pasa a borrador las PR abiertas (congelar). Para la espera solo bloquea lo que ya corre; el segador sigue
# contando las de cola (una carga en cola mantiene congeladas las PR).
CORRIENDO = ('in_progress',)


def activas(consulta=gh_runs, flujos=FLUJOS, estados=ACTIVOS):
    """[(flujo, id, estado, desde)] de las ejecuciones sin terminar. Propaga el error si no se puede mirar.

    CARGA_PROPIA es el id de la carga que llama al acabar: sigue «en curso» mientras corre su último paso y, sin
    descontarla, nunca se descongelaría a sí misma."""
    propia = os.environ.get('CARGA_PROPIA', '').strip()
    return [(f, r['databaseId'], r['status'], r['createdAt']) for f in flujos for r in consulta(f)
            if r.get('status') in estados and not (f == CARGA and r.get('displayTitle') == ENSAYO)
            and not (f == CARGA and propia and str(r['databaseId']) == propia)]


def exenta(head_ref, etiquetas):
    return head_ref.startswith(EXENTAS) or ETIQUETA in [e.strip() for e in etiquetas.split(',')]


def toca_la_carga(numero, gh=_gh):
    """True si la PR cambia alguna entrada de los builders (materializar_generados.entrada) o no se puede saber.

    07/12: congelar todas las PR durante la carga paró 3 h el flujo. El publicador solo invalida la PR de datos si
    main cambió entradas de los builders (StaleMerge, publish-radar-refresh.main_cambio_entradas) y el ruleset no
    exige rama al día: una PR que no toca ninguna puede fusionarse en plena carga sin dañarla. Ante la duda (sin
    número, error de gh, 3.000 ficheros o más) se trata como si la tocara."""
    if not str(numero or '').strip().isdigit():
        return True
    try:
        import materializar_generados as materializar
        ficheros = [f for f in gh('api', '--paginate', f'repos/{{owner}}/{{repo}}/pulls/{int(numero)}/files',
                                  '--jq', '.[].filename').splitlines() if f.strip()]
    except (subprocess.SubprocessError, OSError, ValueError, ImportError):
        return True
    return not ficheros or len(ficheros) >= MAX_FICHEROS or any(materializar.entrada(f) for f in ficheros)


def esperar(head_ref='', etiquetas='', consulta=gh_runs, dormir=time.sleep, ahora=time.monotonic,
            tope_s=TOPE_MIN * 60, cada_s=CADA_S, imprimir=print, numero='', gh=_gh):
    """0 = se puede fusionar (libre, exenta, ajena a la carga o no se pudo mirar); 1 = carga en marcha pasado el tope (la relanza el segador)."""
    if exenta(head_ref, etiquetas):
        imprimir(f'Exenta de la congelación ({head_ref or "sin rama"}; etiquetas: {etiquetas or "ninguna"}).')
        return 0
    if numero and not toca_la_carga(numero, gh):
        imprimir(f'PR #{numero}: no toca entradas de la carga (datos, builders, plantillas, HTML); no espera.')
        return 0
    inicio = ahora()
    avisadas = None
    errores = 0
    while True:
        try:
            ocupadas = activas(consulta, estados=CORRIENDO)
            errores = 0
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            errores += 1
            if errores >= ERRORES:
                imprimir(f'::warning::No se pudo mirar si hay carga ({type(exc).__name__}, {errores} veces); no se congela.')
                return 0
            imprimir(f'No se pudo mirar si hay carga ({type(exc).__name__}); reintento en {cada_s} s.')
            dormir(cada_s)
            continue
        if not ocupadas:
            imprimir('Main libre: no hay carga ni refresco del radar en marcha.')
            return 0
        ids = sorted(o[1] for o in ocupadas)
        if ids != avisadas:
            avisadas = ids
            for flujo, ident, estado, desde in ocupadas:
                imprimir(f'Main congelado: {flujo} {ident} {estado} (desde {desde}).')
        if ahora() - inicio >= tope_s:
            imprimir('::error::Main congelado por la carga. Este check falla ya en vez de ocupar un runner horas; '
                     'el segador (reading-catalogue-reaper.yml) lo relanza solo cuando acabe la carga.')
            return 1
        dormir(cada_s)


def _abiertas(gh=_gh):
    return gh_listas.lista(gh, 'pr', 'list', '--base', 'main', '--state', 'open',
                           '--json', 'number,headRefName,headRefOid,isDraft,labels,autoMergeRequest')


def _nombres(pr):
    return [e.get('name', '') for e in pr.get('labels') or []]


def congelar(gh=_gh, imprimir=print):
    """Pasa a borrador las PR abiertas ajenas a la carga. Falla abierto: un error deja la PR como estaba."""
    hechas = []
    try:
        prs = _abiertas(gh)
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada) as exc:
        imprimir(f'::warning::No se pudieron listar las PR para congelarlas ({type(exc).__name__}).')
        return hechas
    # `gh pr edit --add-label` falla si la etiqueta no existe: sin esto no se congelaba ninguna PR (25/11).
    for nombre in (ETIQUETA_CARGA, ETIQUETA_AUTO):
        try:
            gh('label', 'create', nombre, '--force', '--color', 'BFD4F2', '--description', 'scripts/congelar_main.py')
        except (subprocess.SubprocessError, OSError) as exc:
            imprimir(f'::warning::No se pudo asegurar la etiqueta {nombre} ({type(exc).__name__}).')
    for pr in prs:
        if pr.get('isDraft') or exenta(pr.get('headRefName', ''), ','.join(_nombres(pr))):
            continue
        if not toca_la_carga(pr.get('number'), gh):
            continue
        if _congelar_una(gh, pr, pr.get('autoMergeRequest'), imprimir):
            hechas.append(pr['number'])
    imprimir(f'Congeladas durante la carga: {hechas or "ninguna"}.')
    return hechas


def _congelar_una(gh, pr, con_auto, imprimir, intentos=1, dormir=time.sleep):
    numero = str(pr['number'])
    for intento in range(1, intentos + 1):
        try:  # la etiqueta primero: si falla el borrador, descongelar la vuelve a dejar como estaba
            gh('pr', 'edit', numero, '--add-label', ETIQUETA_CARGA + (',' + ETIQUETA_AUTO if con_auto else ''))
            gh('pr', 'ready', numero, '--undo')
            return True
        except (subprocess.SubprocessError, OSError) as exc:
            if intento < intentos:
                dormir(REINTENTO_S)
            else:
                nivel = 'error' if intentos > 1 else 'warning'
                imprimir(f'::{nivel}::PR #{numero} sin congelar ({type(exc).__name__}).')
    return False


def _arranco(consulta, dormir, pausa_s):
    """¿Hay carga tras descongelar? Esa carga se saltó las PR que aún vio en borrador (CodeRabbit #1671). Si no se
    puede saber, se da por arrancada: el repaso por reloj las vuelve a soltar."""
    try:
        if pausa_s:
            dormir(pausa_s)
        return bool(activas(consulta, (CARGA,)))
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada):
        return True


def _recongelar(gh, prs, imprimir, dormir):
    imprimir('Arrancó una carga mientras se descongelaba: vuelven a borrador.')
    # También las que fallaron a medias: pueden haber quedado listas.
    for pr in prs:
        if not exenta(pr.get('headRefName', ''), ','.join(_nombres(pr))):
            auto = ETIQUETA_AUTO in _nombres(pr) or pr.get('autoMergeRequest')
            _congelar_una(gh, pr, auto, imprimir, ERRORES, dormir)


def _gh_relanzar(*args):
    """gh con TOKEN_RELANZAR (GITHUB_TOKEN con actions: write) si lo hay: el token de la App no tiene por qué poder
    relanzar runs."""
    env = dict(os.environ)
    if env.get('TOKEN_RELANZAR'):
        env['GH_TOKEN'] = env['TOKEN_RELANZAR']
    return subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=True, timeout=120,
                          env=env).stdout


def relanzar_esperas(gh=_gh, relanzar=_gh_relanzar, imprimir=print):
    """Relanza (solo lo fallido) la última puerta de cada PR abierta cuyo job de espera cayó: con la congelación
    rápida, eso es una puerta que se probó en plena carga. Se llama con main libre; falla abierto.

    La última puerta se busca por el commit de cada PR (no en una ventana global de runs: con muchas PR, la de una
    PR quieta salía de la ventana y no se relanzaba nunca). Las exentas también se relanzan: una PR a la que se pone
    `sin-congelar` después de caer no tiene otro evento que repita su puerta (Codex, #1732)."""
    try:
        prs = _abiertas(gh)
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada) as exc:
        imprimir(f'::warning::No se pudieron mirar las puertas por relanzar ({type(exc).__name__}).')
        return []
    hechas = []
    for pr in prs:
        try:
            runs = gh_listas.ultimas(gh, 'run', 'list', '-w', PUERTA, '--event', 'pull_request', '--commit',
                                     str(pr.get('headRefOid') or ''),
                                     '--json', 'databaseId,headSha,status,conclusion,attempt', n=1)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            imprimir(f'::warning::PR #{pr["number"]}: no se pudo mirar su puerta ({type(exc).__name__}).')
            continue
        run = runs[0] if runs else None
        if (not pr.get('headRefOid') or not run or run.get('status') != 'completed'
                or run.get('conclusion') != 'failure' or int(run.get('attempt') or 1) >= MAX_INTENTOS):
            continue
        ident = str(int(run['databaseId']))
        try:
            espera = gh('api', f'repos/{{owner}}/{{repo}}/actions/runs/{ident}/jobs', '--jq',
                        f'.jobs[] | select(.name == "{JOB_ESPERA}") | .steps[] '
                        f'| select(.name == "{PASO_ESPERA}") | .conclusion').split()
            if 'failure' not in espera:
                continue  # cayó la batería o el lock (el paso queda skipped), no la espera: relanzar no lo arregla
            relanzar('run', 'rerun', ident, '--failed')
            hechas.append(pr['number'])
        except (subprocess.SubprocessError, OSError) as exc:
            imprimir(f'::warning::PR #{pr["number"]}: no se pudo relanzar su puerta ({type(exc).__name__}).')
    imprimir(f'Puertas relanzadas tras la carga: {hechas or "ninguna"}.')
    return hechas


def descongelar(gh=_gh, consulta=gh_runs, imprimir=print, dormir=time.sleep, pausa_s=CONFIRMAR_S, relanzar=None):
    """Devuelve a «lista para revisar» las PR que congeló la carga, si no queda ninguna carga activa ni en cola.

    Con auto-merge anotado al congelar, lo vuelve a activar. Las etiquetas solo se quitan si todo salió bien: una PR a
    medias la retoma el final de la siguiente carga."""
    try:
        # La lista va antes de mirar si hay carga: lo que congele una carga que arranque después no está en ella.
        prs = [pr for pr in _abiertas(gh) if ETIQUETA_CARGA in _nombres(pr)]
        quedan = activas(consulta, (CARGA,))
        if not quedan and prs and pausa_s:
            dormir(pausa_s)
            quedan = activas(consulta, (CARGA,))
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada) as exc:
        imprimir(f'::warning::No se pudo descongelar ({type(exc).__name__}); lo hará el final de la próxima carga.')
        return []
    if quedan:
        imprimir(f'Queda carga activa ({[q[1] for q in quedan]}): siguen congeladas {[p["number"] for p in prs]}.')
        return []
    for pr in prs:
        if pr.get('isDraft'):
            try:
                gh('pr', 'ready', str(pr['number']))
            except (subprocess.SubprocessError, OSError) as exc:
                imprimir(f'::warning::PR #{pr["number"]} sigue congelada ({type(exc).__name__}).')
    # El auto-merge y las etiquetas esperan a esta comprobación: si arrancó una carga, la PR sigue marcada aunque
    # falle volver a borrador, y no ha podido entrar sola (CodeRabbit #1671).
    if prs and _arranco(consulta, dormir, pausa_s):
        _recongelar(gh, prs, imprimir, dormir)
        return []
    hechas = []
    sueltas = {pr['number'] for pr in prs}
    try:
        # Estado de ahora: una carga que empezó y acabó durante la pausa pudo volver a dejarlas en borrador.
        prs = [pr for pr in _abiertas(gh) if pr['number'] in sueltas and ETIQUETA_CARGA in _nombres(pr)] if prs else []
    except (subprocess.SubprocessError, OSError, ValueError, gh_listas.Truncada) as exc:
        imprimir(f'::warning::No se pudo releer lo soltado ({type(exc).__name__}); lo retoma la siguiente pasada.')
        return []
    tocadas = []
    for pr in prs:
        if pr.get('isDraft'):
            imprimir(f'PR #{pr["number"]} sigue en borrador: conserva la etiqueta para la siguiente pasada.')
            continue
        numero = str(pr['number'])
        tocadas.append(pr)
        try:
            if ETIQUETA_AUTO in _nombres(pr) and not pr.get('autoMergeRequest'):
                gh('pr', 'merge', numero, '--auto', '--squash')
            gh('pr', 'edit', numero, '--remove-label',
               ETIQUETA_CARGA + (',' + ETIQUETA_AUTO if ETIQUETA_AUTO in _nombres(pr) else ''))
            hechas.append(pr['number'])
        except (subprocess.SubprocessError, OSError) as exc:
            imprimir(f'::warning::PR #{numero} sigue congelada ({type(exc).__name__}).')
    if tocadas and _arranco(consulta, dormir, 0):
        _recongelar(gh, tocadas, imprimir, dormir)
        return []
    imprimir(f'Descongeladas: {hechas or "ninguna"}.')
    if relanzar:
        relanzar_esperas(gh, relanzar, imprimir)
    return hechas


def main(argv=None):
    accion = (argv if argv is not None else sys.argv[1:])[:1]
    if accion == ['congelar']:
        congelar()
        return 0
    if accion == ['descongelar']:
        descongelar(relanzar=_gh_relanzar)
        return 0
    return esperar(os.environ.get('HEAD_REF', ''), os.environ.get('ETIQUETAS', ''), numero=os.environ.get('PR_NUMBER', ''))


if __name__ == '__main__':
    sys.exit(main())
