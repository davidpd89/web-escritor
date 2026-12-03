#!/usr/bin/env python3
"""Congela main mientras una carga de libros o un refresco del radar están en marcha (check de PR «Espera a la carga»).

Cada avance de main durante la PR de datos repite su CI (~75 min) y la ingesta sale con código 75 (StaleMerge); el
24/11 una fusión durante el refresco del radar lo dejó sin regenerar y dos cargas salieron rojas. Hasta ahora era una
norma («consultar carga_en_curso.py antes de fusionar»); este check la hace vinculante: una PR ajena a la carga que se
abre o actualiza con una carga o un refresco del radar en marcha pasa a borrador (no se puede fusionar) y la puerta sigue
sin esperar; el segador la devuelve cuando no queda ninguna. Hasta el 03/12 esperaba aquí con un runner ocupado
(hasta 5 h), y esas esperas llenaban la cola que necesitaba la propia CI del radar.

No bloquea: las PR de la propia carga (automation/…), la etiqueta `sin-congelar` (emergencias) ni cuando no se puede
mirar (abre en vez de cerrar: un fallo de gh no debe parar el repositorio). Si no consigue pasarla a borrador, la
puerta sale roja (mejor que verde y fusionable en plena carga).

    python scripts/congelar_main.py aparcar    # check de la PR: lee PR_NUMBER, HEAD_REF, ETIQUETAS y AUTO_MERGE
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


def _gh(*args):
    return subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=True, timeout=120).stdout


def gh_runs(flujo):
    # Una ventana a propósito: las 20 ejecuciones más recientes del flujo; una en curso siempre está entre ellas.
    return gh_listas.ultimas(_gh, 'run', 'list', '-w', flujo, '--json', 'databaseId,status,createdAt,event,displayTitle', n=20)


def activas(consulta=gh_runs, flujos=FLUJOS):
    """[(flujo, id, estado, desde)] de las ejecuciones sin terminar. Propaga el error si no se puede mirar."""
    return [(f, r['databaseId'], r['status'], r['createdAt']) for f in flujos for r in consulta(f)
            if r.get('status') in ACTIVOS and not (f == CARGA and r.get('displayTitle') == ENSAYO)]


def exenta(head_ref, etiquetas):
    return head_ref.startswith(EXENTAS) or ETIQUETA in [e.strip() for e in etiquetas.split(',')]


def aparcar(numero, head_ref='', etiquetas='', con_auto=False, consulta=gh_runs, gh=None, dormir=time.sleep,
            imprimir=print):
    """0 = la puerta sigue (libre, exenta, aparcada en borrador o no se pudo mirar); 1 = no se pudo aparcar.

    Antes esperaba aquí hasta 5 h con un runner ocupado: el 02/12 las PR que esperaban al radar llenaban la cola que
    el propio radar necesitaba para la CI de su PR, y el radar caía por plazo (bloqueo circular). Ahora, con carga o
    radar en marcha, la PR pasa a borrador con la etiqueta de la carga (como hace `congelar` al empezar la carga) y el
    segador la devuelve cuando no queda ninguna; la puerta sigue probando sin esperar, y su resultado vale al soltarla."""
    if exenta(head_ref, etiquetas):
        imprimir(f'Exenta de la congelación ({head_ref or "sin rama"}; etiquetas: {etiquetas or "ninguna"}).')
        return 0
    ocupadas = None
    for intento in range(1, ERRORES + 1):
        try:
            ocupadas = activas(consulta)
            break
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            if intento == ERRORES:
                imprimir(f'::warning::No se pudo mirar si hay carga ({type(exc).__name__}, {intento} veces); no se congela.')
                return 0
            dormir(REINTENTO_S)
    if not ocupadas:
        imprimir('Main libre: no hay carga ni refresco del radar en marcha.')
        return 0
    for flujo, ident, estado, desde in ocupadas:
        imprimir(f'Main congelado: {flujo} {ident} {estado} (desde {desde}).')
    gh = gh or _gh
    for nombre in (ETIQUETA_CARGA, ETIQUETA_AUTO):
        try:
            gh('label', 'create', nombre, '--force', '--color', 'BFD4F2', '--description', 'scripts/congelar_main.py')
        except (subprocess.SubprocessError, OSError):
            pass  # si ya existe y falla al recrearla, el `pr edit` lo dirá
    if _congelar_una(gh, {'number': numero}, con_auto, imprimir, ERRORES, dormir):
        imprimir(f'PR #{numero} aparcada en borrador: vuelve sola cuando acabe (segador, cada hora).')
        return 0
    # Sin borrador se podría fusionar en plena carga: mejor roja (se relanza al acabar) que verde y suelta.
    imprimir(f'::error::No se pudo aparcar la PR #{numero}; relanza la puerta cuando acabe la carga.')
    return 1


def _abiertas(gh=_gh):
    return gh_listas.lista(gh, 'pr', 'list', '--base', 'main', '--state', 'open',
                           '--json', 'number,headRefName,isDraft,labels,autoMergeRequest')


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


def descongelar(gh=_gh, consulta=gh_runs, imprimir=print, dormir=time.sleep, pausa_s=CONFIRMAR_S):
    """Devuelve a «lista para revisar» las PR que congeló la carga, si no queda ninguna carga activa ni en cola.

    Con auto-merge anotado al congelar, lo vuelve a activar. Las etiquetas solo se quitan si todo salió bien: una PR a
    medias la retoma el final de la siguiente carga."""
    try:
        # La lista va antes de mirar si hay carga: lo que congele una carga que arranque después no está en ella.
        prs = [pr for pr in _abiertas(gh) if ETIQUETA_CARGA in _nombres(pr)]
        quedan = activas(consulta)
        if not quedan and prs and pausa_s:
            dormir(pausa_s)
            quedan = activas(consulta)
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
    return hechas


def main(argv=None):
    accion = (argv if argv is not None else sys.argv[1:])[:1]
    if accion == ['congelar']:
        congelar()
        return 0
    if accion == ['descongelar']:
        descongelar()
        return 0
    if accion == ['aparcar']:
        return aparcar(os.environ['PR_NUMBER'], os.environ.get('HEAD_REF', ''), os.environ.get('ETIQUETAS', ''),
                       os.environ.get('AUTO_MERGE', '') == 'true')
    print('Uso: congelar_main.py aparcar|congelar|descongelar', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
