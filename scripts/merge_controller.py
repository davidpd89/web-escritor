"""Controlador de fusión en serie (ADR 0008, fase F1): una sola autoridad de fusión.

Cada ejecución vuelve a leer el estado real en GitHub (nada recordado), elige la PR candidata más antigua (la de la
carga nocturna primero), y da UNA acción para ella:

  actualizar  la rama va por detrás de main: update-branch con merge (no rebase: no reescribe commits del bot)
  esperar     faltan checks obligatorios de la cabeza actual
  fusionar    verde, al día, CLEAN: `gh pr merge --squash --match-head-commit <sha>` (nunca saltándose el ruleset)
  apartar     roja o con conflicto: se quita la etiqueta y se pasa a la siguiente
  ceder       la cabeza lleva más que el plazo de la CI (p90) sin avanzar: cede el turno a la siguiente que pueda
              avanzar y lo deja escrito; recupera el turno en cuanto cambia su SHA o su estado (no toca la PR)

Huérfanas (19/12, #2516): PR de datos del bot (automation/reading-*) abiertas más de una hora sin auto-merge ni
etiqueta. Nadie las iba a fusionar: en verde se les pone el auto-merge, en rojo se regeneran una vez por cabeza y,
si siguen en rojo, se avisa con un comentario una vez por cabeza.

Pausa por carga (28/12, #3331: el atlas entró con auto-merge en mitad de la carga, le movió los datos y sus 6.000
libros no se publicaron): con una carga en curso, a las PR que tocan los mismos datos se les quita el auto-merge y se
les pone `espera-carga`; al acabar se les devuelve. Las de código siguen fusionándose: la carga no choca con ellas.

Candidatas: PR no borrador con la etiqueta `ready-to-merge`. En modo sombra cuentan también las que tienen el
auto-merge nativo puesto, para comparar la decisión del controlador con lo que hace GitHub mientras conviven.

Modos (variable de repo MERGE_CONTROLLER_MODO):
  sombra (por defecto)  decide y lo escribe en el resumen del job y en stdout (una línea JSON); no toca nada
  real                  ejecuta la acción. Necesita un token de App: lo que fusiona GITHUB_TOKEN no dispara los
                        workflows de push a main (despliegue).

Se detiene sin fusionar si los checks obligatorios del ruleset no son los de config/ruleset-esperado.json (CI08):
alguien cambió las reglas y la cola no sabe ya qué significa «verde». Un fallo de la API nunca cuenta como verde.

  python scripts/merge_controller.py              # una pasada, modo según MERGE_CONTROLLER_MODO
  python scripts/merge_controller.py --real       # forzar modo real
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = os.environ.get('GITHUB_REPOSITORY', 'davidpd89/web-escritor')
ETIQUETA = 'ready-to-merge'
EXCLUIDA = 'no-fusionar'  # veto manual: gana siempre sobre ready-to-merge y sobre el auto-merge en sombra
ESPERADO = ROOT / 'config' / 'ruleset-esperado.json'
PREFIJO_NOCTURNA = 'automation/reading-catalogue-'
# La PR de la propia carga lleva la fecha tras el prefijo; `-textos-`, `-resenas-` y `-amazon-` son otras tandas que
# tocan los mismos datos y sí esperan (la #3401, de textos, entró en plena carga y dejó la #3403 en conflicto).
RAMA_DE_LA_CARGA = re.compile(PREFIJO_NOCTURNA + '[0-9]{4}-[0-9]{2}-[0-9]{2}-')
PAUSADA = 'espera-carga'
CARGA = 'reading-catalogue-sync.yml'
# Lo que una carga reescribe y versiona: dos ramas que lo tocan acaban en conflicto.
DATOS_CARGA = ('data/', 'recomendaciones/', 'editoriales/', 'assets/reading-', 'assets/pinterest/', 'pagefind/',
               'sitemap')

_spec = importlib.util.spec_from_file_location('cola_fusiones', ROOT / 'scripts' / 'cola_fusiones.py')
cola = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cola)
estado_checks = cola.estado_checks
sys.path.insert(0, str(ROOT / 'scripts'))
import gh_listas  # noqa: E402


# ---------------------------------------------------------------- decisión (pura, sin red)

def es_candidata(pr: dict, sombra: bool) -> str | None:
    """Origen de la petición de fusión ('etiqueta' / 'auto-merge') o None."""
    if pr.get('isDraft') or (pr.get('state') or 'OPEN') != 'OPEN':
        return None
    if EXCLUIDA in {l.get('name') for l in pr.get('labels') or []}:
        return None
    if ETIQUETA in {l.get('name') for l in pr.get('labels') or []}:
        return 'etiqueta'
    if sombra and pr.get('autoMergeRequest'):
        return 'auto-merge'
    return None


def orden(pr: dict) -> tuple:
    """Nocturna primero; después la más antigua."""
    return (0 if (pr.get('headRefName') or '').startswith(PREFIJO_NOCTURNA) else 1, pr.get('createdAt') or '',
            pr.get('number') or 0)


def decidir_pr(pr: dict, requeridos: set[str]) -> dict:
    """Acción para una PR candidata. `pr` trae además `behind` (commits por detrás de main; None = desconocido)."""
    n, cabeza = pr['number'], pr.get('headRefOid') or ''
    estado = (pr.get('mergeStateStatus') or '').upper()
    if estado == 'DIRTY':
        return {'accion': 'apartar', 'pr': n, 'motivo': 'conflicto con main'}
    checks = estado_checks(pr.get('statusCheckRollup') or [], requeridos)
    behind = pr.get('behind')
    if checks.startswith('roja'):
        # Revalidar una base vieja antes de atribuir el fallo a la PR. Si sigue roja al día, se aparta.
        if behind is not None and behind > 0:
            return {'accion': 'actualizar', 'pr': n, 'motivo': 'rojo sobre base vieja: revalidar', 'sha': cabeza}
        return {'accion': 'apartar', 'pr': n, 'motivo': checks}
    if behind is None or estado in ('', 'UNKNOWN'):
        return {'accion': 'esperar', 'pr': n, 'motivo': f'estado sin calcular ({estado or "?"}, atrás {behind})'}
    if behind > 0:
        # Antes que esperar checks pendientes: los de una cabeza vieja no valen y no tiene sentido esperarlos.
        return {'accion': 'actualizar', 'pr': n, 'motivo': f'{behind} commits por detrás de main', 'sha': cabeza}
    if checks.startswith('pendiente'):
        return {'accion': 'esperar', 'pr': n, 'motivo': checks}
    if estado != 'CLEAN':
        return {'accion': 'esperar', 'pr': n, 'motivo': f'verde pero mergeStateStatus={estado}'}
    return {'accion': 'fusionar', 'pr': n, 'motivo': 'verde, al día y CLEAN', 'sha': cabeza}


PREFIJO_BOT = 'automation/reading-'
REGENERAR = 'regenerar-pr.yml'
HUERFANA_TRAS = dt.timedelta(minutes=60)
MARCA_AVISO = '<!-- huerfana-aviso:{sha} -->'
MARCA_REGENERADA = '<!-- huerfana-regenerada:{sha} -->'


def es_huerfana(pr: dict, ahora: dt.datetime) -> bool:
    """PR de datos del bot abierta que nadie va a fusionar (19/12, #2516: la regeneración cayó, el auto-merge no se
    puso y la PR esperó horas a que alguien se acordara). Sin auto-merge, sin etiqueta y con más de una hora."""
    if pr.get('isDraft') or (pr.get('state') or 'OPEN') != 'OPEN' or pr.get('autoMergeRequest'):
        return False
    if not (pr.get('headRefName') or '').startswith(PREFIJO_BOT):
        return False
    if {ETIQUETA, EXCLUIDA} & {l.get('name') for l in pr.get('labels') or []}:
        return False
    creada = _fecha(pr.get('createdAt'))
    return creada is not None and ahora - creada >= HUERFANA_TRAS


def decidir_huerfana(pr: dict, requeridos: set[str], regeneraciones: list[dict], avisada: bool,
                     regenerada: bool = False) -> dict:
    """Acción para una PR huérfana. `regeneraciones`: ejecuciones de regenerar-pr.yml para ella, recientes primero;
    `pr['commitFecha']`: fecha del commit de la cabeza. En verde se le pone el auto-merge (lo mismo que hace quien
    la abre al terminar bien); en rojo se regenera una vez por cabeza; si ni así, se avisa una vez por cabeza.
    `regenerada`: la PR guarda la marca de que ya se pidió regenerar ESTA cabeza (Codex P2 #2547: la ventana de las
    últimas 40 ejecuciones del repo no prueba que no hubo intento; la marca persiste aunque el run salga de ella)."""
    n = pr['number']
    if any((r.get('status') or '').lower() != 'completed' for r in regeneraciones):
        return {'accion': 'esperar', 'pr': n, 'motivo': 'huérfana: regeneración en curso'}
    checks = estado_checks(pr.get('statusCheckRollup') or [], requeridos)
    if checks == 'verde':
        return {'accion': 'adoptar', 'pr': n, 'motivo': 'huérfana en verde: auto-merge', 'sha': pr.get('headRefOid')}
    if checks.startswith('pendiente'):
        return {'accion': 'esperar', 'pr': n, 'motivo': f'huérfana: {checks}'}
    cabeza = _fecha(pr.get('commitFecha'))
    ultima = _fecha(regeneraciones[0].get('createdAt')) if regeneraciones else None
    intentada = regenerada or avisada or (ultima is not None and (cabeza is None or ultima >= cabeza))
    if not intentada:
        return {'accion': 'regenerar', 'pr': n, 'sha': pr.get('headRefOid'),
                'motivo': f'huérfana en rojo ({checks}): regenerar'}
    if avisada:
        return {'accion': 'esperar', 'pr': n, 'motivo': f'huérfana en rojo tras regenerar, ya avisada ({checks})'}
    return {'accion': 'avisar', 'pr': n, 'sha': pr.get('headRefOid'),
            'motivo': f'huérfana en rojo tras regenerar ({checks}): necesita a alguien'}


def diferencia_ruleset(real: dict, esperado: dict) -> str:
    """'' si el ruleset efectivo es el esperado; si no, qué cambió (CI08)."""
    cambios = []
    sobran, faltan = real['checks'] - esperado['checks'], esperado['checks'] - real['checks']
    if sobran:
        cambios.append(f'checks nuevos {sorted(sobran)}')
    if faltan:
        cambios.append(f'checks quitados {sorted(faltan)}')
    if bool(real['strict']) != bool(esperado['strict']):
        cambios.append(f'strict {esperado["strict"]} -> {real["strict"]}')
    return '; '.join(cambios)


def _fecha(texto) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(texto).replace('Z', '+00:00')) if texto else None
    except ValueError:
        return None


def plazo_ci(prs: list[dict], requeridos: set[str]) -> dt.timedelta | None:
    """Plazo de la CI = p90 de lo que ha tardado en las PR abiertas cuyos obligatorios terminaron en verde (primer
    inicio a última terminación). Sale de lo que GitHub ya dice, sin tope inventado; sin muestras, None (no hay
    plazo que vencer y nadie cede el turno)."""
    duraciones = []
    for p in prs:
        roll = [c for c in p.get('statusCheckRollup') or [] if (c.get('name') or c.get('context')) in requeridos]
        if estado_checks(p.get('statusCheckRollup') or [], requeridos) != 'verde':
            continue
        ini = [_fecha(c.get('startedAt')) for c in roll]
        fin = [_fecha(c.get('completedAt')) for c in roll]
        if ini and None not in ini and None not in fin:
            duraciones.append((max(fin) - min(ini)).total_seconds())
    if not duraciones:
        return None
    duraciones.sort()
    return dt.timedelta(seconds=duraciones[min(len(duraciones) - 1, round(0.9 * (len(duraciones) - 1)))])


def ultima_actividad(pr: dict) -> dt.datetime | None:
    """Último cambio visible de la cabeza: su commit (`commitFecha`: un SHA nuevo) o el último check que empezó o
    terminó (un estado nuevo). None si no hay ninguna fecha: sin datos no se prueba que esté parada."""
    fechas = [_fecha(pr.get('commitFecha'))]
    for c in pr.get('statusCheckRollup') or []:
        fechas += [_fecha(c.get('startedAt')), _fecha(c.get('completedAt'))]
    fechas = [f for f in fechas if f]
    return max(fechas) if fechas else None


def estancada(pr: dict, plazo: dt.timedelta | None, ahora: dt.datetime) -> dt.timedelta | None:
    """Tiempo sin avanzar si la cabeza lleva más que el plazo de la CI sin commit nuevo ni check que cambie; si no, None."""
    ultima = ultima_actividad(pr)
    if plazo is None or ultima is None or ahora - ultima <= plazo:
        return None
    return ahora - ultima


def _min(td: dt.timedelta) -> int:
    return round(td.total_seconds() / 60)


def decidir(prs: list[dict], ruleset: dict, esperado: dict, sombra: bool, ahora: dt.datetime | None = None,
            frenada=lambda pr: None) -> list[dict]:
    """Acciones de esta pasada: las `apartar` de las candidatas rojas por delante y UNA acción de avance (en serie:
    nunca se actualiza ni fusiona más de una PR por pasada).

    Contra la inanición (ADR 0008): una cabeza que solo espera o se actualiza sin efecto, y que lleva más que el plazo
    de la CI (p90, `plazo_ci`) sin SHA nuevo ni check que cambie, `cede` el turno a la siguiente que SÍ puede avanzar
    (actualizar o fusionar). Vuelve a ir la primera en cuanto cambia su SHA o su estado, porque la actividad se lee de
    nuevo en cada pasada. Sin ninguna que pueda avanzar, o con una sola PR, la decisión es la de siempre.

    `frenada(pr)`: por qué hoy no puede entrar (choca con la carga), o None. Una frenada espera sin ocupar el
    turno: avanza la siguiente de la cola (Codex P2 #3407)."""
    cambio = diferencia_ruleset(ruleset, esperado)
    if cambio:
        return [{'accion': 'detenido', 'motivo': f'el ruleset no es el de config/ruleset-esperado.json: {cambio}'}]
    requeridos = ruleset['checks']
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    plazo = plazo_ci(prs, requeridos)
    acciones, paradas = [], []  # paradas: (decisión original, minutos sin avanzar) de las cabezas que esperan
    for pr in sorted((p for p in prs if es_candidata(p, sombra)), key=orden):
        a = decidir_pr(pr, requeridos)
        a['origen'] = es_candidata(pr, sombra)
        if a['accion'] == 'apartar':
            acciones.append(a)
            continue
        if motivo := frenada(pr):
            acciones.append({**a, 'accion': 'esperar', 'motivo': motivo})
            continue
        parada = estancada(pr, plazo, ahora) if a['accion'] in ('esperar', 'actualizar') else None
        if parada:
            paradas.append((a, parada))
            continue
        if paradas and a['accion'] == 'esperar':
            # Codex P2 (#2547/#2613): con una cabeza estancada delante, una que solo espera no corta la búsqueda;
            # se sigue hasta una que pueda actualizar o fusionar. Si no la hay, el `else` devuelve la de la cabeza.
            continue
        if paradas:
            acciones += [{'accion': 'ceder', 'pr': p['pr'], 'origen': p['origen'],
                          'motivo': f'sin avanzar desde hace {_min(t)} min (plazo de la CI, p90: {_min(plazo)} min; '
                                    f'{p["accion"]}: {p["motivo"]}): cede el turno a #{a["pr"]}'} for p, t in paradas]
        acciones.append(a)
        break
    else:
        if paradas:  # nadie más puede avanzar: la cabeza sigue como estaba
            acciones.append(paradas[0][0])
    acciones = acciones or [{'accion': 'nada', 'motivo': 'sin PR candidatas'}]
    for pr in sorted(prs, key=lambda p: p['number']):  # solo informativo, tras la decisión real
        etiquetas = {l.get('name') for l in pr.get('labels') or []}
        if EXCLUIDA in etiquetas and not pr.get('isDraft') and (pr.get('state') or 'OPEN') == 'OPEN'                 and (ETIQUETA in etiquetas or (sombra and pr.get('autoMergeRequest'))):
            acciones.append({'accion': 'excluir', 'pr': pr['number'],
                             'motivo': f'lleva la etiqueta `{EXCLUIDA}`: no es candidata aunque pida fusión'})
    return acciones


def choque_con_carga(pr: dict, ficheros) -> str | None:
    """Por qué esta PR no puede entrar con una carga en marcha, o None. Única regla para las tres vías de fusión
    (auto-merge, adopción de huérfanas y etiqueta). `ficheros()` = rutas, solo si hacen falta; None = no se sabe, y
    entonces choca (perder una carga cuesta tres horas; esperar, nada)."""
    if RAMA_DE_LA_CARGA.match(pr.get('headRefName') or ''):
        return None
    rutas = ficheros()
    choca = next((r for r in rutas if r.startswith(DATOS_CARGA)), None) if rutas is not None else 'ficheros sin leer'
    return f'carga en curso y toca sus datos ({choca})' if choca else None


def frenar_por_carga(acciones: list[dict], prs: list[dict], cargando: bool, ficheros) -> list[dict]:
    """`fusionar` y `adoptar` pasan a `esperar` si la PR choca con la carga en marcha. `ficheros(n)` = sus rutas."""
    if not cargando:
        return acciones
    por_numero = {p['number']: p for p in prs}
    salida = []
    for a in acciones:
        motivo = a['accion'] in ('fusionar', 'adoptar') and choque_con_carga(
            por_numero[a['pr']], lambda n=a['pr']: ficheros(n))
        salida.append({**a, 'accion': 'esperar', 'motivo': motivo} if motivo else a)
    return salida


def decidir_pausa(pr: dict, cargando: bool, ficheros) -> dict | None:
    """'pausar', 'reanudar' o None. `ficheros()`: rutas de la PR (ver choque_con_carga)."""
    etiquetas = {l.get('name') for l in pr.get('labels') or []}
    n, sha = pr['number'], pr.get('headRefOid')
    if not cargando:
        if PAUSADA in etiquetas and EXCLUIDA not in etiquetas:
            return {'accion': 'reanudar', 'pr': n, 'sha': sha, 'motivo': 'la carga acabó: vuelve su auto-merge'}
        return None
    motivo = choque_con_carga(pr, ficheros) if pr.get('autoMergeRequest') else None
    return {'accion': 'pausar', 'pr': n, 'sha': sha, 'motivo': motivo} if motivo else None


# ---------------------------------------------------------------- GitHub

CAMPOS = 'number,title,isDraft,state,labels,createdAt,headRefName,headRefOid,mergeStateStatus,autoMergeRequest,' \
         'statusCheckRollup,baseRefName'


def leer_prs() -> list[dict]:
    # Lista completa o error (gh_listas.Truncada es RuntimeError): una PR que no se ve no puede ir por delante.
    prs = gh_listas.lista(lambda *a: cola.gh(*a).stdout, 'pr', 'list', '--repo', REPO, '--state', 'open', '--base',
                          'main', '--json', CAMPOS)
    main = cola.gh('api', f'repos/{REPO}/commits/main', '-q', '.sha').stdout.strip()
    for pr in prs:
        pr['behind'] = None
        if es_candidata(pr, sombra=True):
            pr['commitFecha'] = cola.gh('api', f'repos/{REPO}/commits/{pr["headRefOid"]}', '-q',
                                        '.commit.committer.date', check=False).stdout.strip() or None
            atras = cola.gh('api', f'repos/{REPO}/compare/{main}...{pr["headRefOid"]}', '-q', '.behind_by',
                            check=False).stdout.strip()
            pr['behind'] = int(atras) if atras.isdigit() else None
    return prs


def hay_carga() -> bool:
    return bool(gh_listas.lista(lambda *a: cola.gh(*a).stdout, 'run', 'list', '--repo', REPO, '--workflow', CARGA,
                                '--status', 'in_progress', '--json', 'databaseId', tope=100))


def leer_ficheros(n: int) -> list[str] | None:
    r = cola.gh('api', '--paginate', f'repos/{REPO}/pulls/{n}/files?per_page=100', '-q', '.[].filename', check=False)
    return r.stdout.splitlines() if r.returncode == 0 else None


def acciones_pausa(prs: list[dict], cargando: bool) -> list[dict]:
    return [a for p in prs if (a := decidir_pausa(p, cargando, lambda n=p['number']: leer_ficheros(n)))]


def acciones_huerfanas(prs: list[dict], requeridos: set[str], ahora: dt.datetime) -> list[dict]:
    """Lee lo que falta (fecha de la cabeza, regeneraciones, aviso previo) solo para las huérfanas y decide."""
    huerfanas = [p for p in prs if es_huerfana(p, ahora)]
    if not huerfanas:
        return []
    runs = gh_listas.ultimas(lambda *a: cola.gh(*a).stdout, 'run', 'list', '--repo', REPO, '-w', REGENERAR, '-e',
                             'workflow_dispatch', '--json', 'displayTitle,status,conclusion,createdAt', n=40)
    acciones = []
    for pr in huerfanas:
        n, sha = pr['number'], pr.get('headRefOid') or ''
        pr['commitFecha'] = cola.gh('api', f'repos/{REPO}/commits/{sha}', '-q', '.commit.committer.date',
                                    check=False).stdout.strip() or None
        regens = [r for r in runs if r.get('displayTitle') == f'Regenerar PR #{n}']
        cuerpos = cola.gh('api', f'repos/{REPO}/issues/{n}/comments', '--paginate', '-q', '.[].body',
                          check=False).stdout
        acciones.append(decidir_huerfana(pr, requeridos, regens, MARCA_AVISO.format(sha=sha) in cuerpos,
                                         MARCA_REGENERADA.format(sha=sha) in cuerpos))
    return acciones


def leer_esperado() -> dict:
    d = json.loads(ESPERADO.read_text(encoding='utf-8'))
    return {'checks': set(d['required_status_checks']), 'strict': d['strict_required_status_checks_policy']}


def leer_ruleset() -> dict:
    """Checks y strict de las reglas activas aplicables a main, incluidas las heredadas."""
    checks, strict = set(), False
    for regla in json.loads(cola.gh('api', f'repos/{REPO}/rules/branches/main').stdout):
        if regla['type'] == 'required_status_checks':
            checks |= {c['context'] for c in regla['parameters']['required_status_checks']}
            strict = strict or bool(regla['parameters'].get('strict_required_status_checks_policy'))
    return {'checks': checks, 'strict': strict}


def ejecutar(a: dict) -> str:
    n = str(a.get('pr', ''))
    if a['accion'] == 'actualizar':
        r = cola.gh('api', '-X', 'PUT', f'repos/{REPO}/pulls/{n}/update-branch', '-f',
                    f'expected_head_sha={a["sha"]}', check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'fusionar':
        # Codex P1 (#2613): con strict=false, si otra PR entró en main después de leer_prs() se fusionaría sobre
        # una base que la PR nunca validó. Se vuelve a medir contra el main de ahora; la pasada siguiente la actualiza.
        atras = cola.gh('api', f'repos/{REPO}/compare/main...{a["sha"]}', '-q', '.behind_by',
                        check=False).stdout.strip()
        if atras != '0':
            return f'aplazada: main avanzó desde la lectura (atrás {atras or "?"})'
        r = cola.gh('pr', 'merge', n, '--repo', REPO, '--squash', '--match-head-commit', a['sha'], check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'pausar':
        # Primero la etiqueta: si se quitara el auto-merge sin ella, nadie sabría devolvérselo.
        cola.gh('label', 'create', PAUSADA, '--repo', REPO, '--force', '--color', 'FBCA04', '--description',
                'Vuelve a fusionarse sola cuando acabe la carga de libros', check=False)
        r = cola.gh('pr', 'edit', n, '--repo', REPO, '--add-label', PAUSADA, check=False)
        if r.returncode == 0:
            r = cola.gh('pr', 'merge', n, '--repo', REPO, '--disable-auto', check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'reanudar':
        r = cola.gh('pr', 'merge', n, '--repo', REPO, '--auto', '--squash', '--match-head-commit', a['sha'],
                    check=False)
        if r.returncode == 0:
            r = cola.gh('pr', 'edit', n, '--repo', REPO, '--remove-label', PAUSADA, check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'adoptar':
        r = cola.gh('pr', 'merge', n, '--repo', REPO, '--auto', '--squash', '--match-head-commit', a['sha'],
                    check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'regenerar':
        r = cola.gh('workflow', 'run', REGENERAR, '--repo', REPO, '--ref', 'main', '-f', f'pr={n}', check=False)
        if r.returncode != 0:
            return f'falló: {r.stderr.strip()[:200]}'
        # Marca persistente del intento para esta cabeza (ver decidir_huerfana).
        cola.gh('pr', 'comment', n, '--repo', REPO, '--body',
                f'Controlador de fusión: PR de datos huérfana en rojo; se pide regenerarla una vez para esta cabeza. '
                f'{MARCA_REGENERADA.format(sha=a.get("sha") or "")}', check=False)
        return 'ok'
    if a['accion'] == 'avisar':
        r = cola.gh('pr', 'comment', n, '--repo', REPO, '--body',
                    f'Controlador de fusión: PR de datos sin auto-merge y en rojo aun después de regenerarla '
                    f'({a["motivo"]}). Necesita revisión. {MARCA_AVISO.format(sha=a["sha"])}', check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    if a['accion'] == 'apartar' and a.get('origen') == 'etiqueta':
        cola.gh('pr', 'edit', n, '--repo', REPO, '--remove-label', ETIQUETA, check=False)
        r = cola.gh('pr', 'comment', n, '--repo', REPO, '--body',
                    f'Controlador de fusión: apartada ({a["motivo"]}). Arreglar y volver a poner `{ETIQUETA}`.',
                    check=False)
        return 'ok' if r.returncode == 0 else f'falló: {r.stderr.strip()[:200]}'
    return 'sin acción'


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--real', action='store_true', help='ejecutar las acciones (por defecto, según la variable)')
    args = p.parse_args()
    sombra = not (args.real or os.environ.get('MERGE_CONTROLLER_MODO', 'sombra') == 'real')
    try:
        prs, ruleset = leer_prs(), leer_ruleset()
        cargando = hay_carga()
        acciones = decidir(prs, ruleset, leer_esperado(), sombra, frenada=lambda p: choque_con_carga(
            p, lambda: leer_ficheros(p['number'])) if cargando else None)
        if acciones[0]['accion'] != 'detenido':
            pausas = acciones_pausa(prs, cargando)
            tocadas = {a['pr'] for a in pausas} | {p['number'] for p in prs if PAUSADA in {
                l.get('name') for l in p.get('labels') or []}}  # una pausada no es huérfana
            acciones += pausas + acciones_huerfanas([p for p in prs if p['number'] not in tocadas], ruleset['checks'],
                                                    dt.datetime.now(dt.timezone.utc))
            acciones = frenar_por_carga(acciones, prs, cargando, leer_ficheros)
    except (RuntimeError, ValueError, KeyError) as err:  # la API falló: nunca se decide con datos a medias
        acciones = [{'accion': 'error', 'motivo': str(err)[:300]}]
    ahora = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    resumen = [f'## Controlador de fusión ({"sombra" if sombra else "real"}) {ahora}', '']
    for a in acciones:
        if not sombra:
            a['resultado'] = ejecutar(a)
        a.update(modo='sombra' if sombra else 'real', hora=ahora)
        print(json.dumps(a, ensure_ascii=False))
        resumen.append(f'- **{a["accion"]}** #{a.get("pr", "-")}: {a["motivo"]}'
                       + (f' → {a["resultado"]}' if 'resultado' in a else ''))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write('\n'.join(resumen) + '\n')
    return 1 if acciones[0]['accion'] in ('error', 'detenido') else 0


if __name__ == '__main__':
    sys.exit(main())
