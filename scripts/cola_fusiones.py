"""Cola de fusiones en serie (sustituye a los `.ci/cola.sh` + `.ci/cola_estado.py` locales, que no estaban versionados).

Lee la primera PR de `.ci/cola.txt`, la pone al día con main (una PR cada vez: update-branch en serie), espera a que
los checks requeridos del ruleset estén presentes y terminados, fusiona y la quita
de la lista. Si una PR no sale en verde o no se puede fusionar, pasa a `.ci/cola-rojas.txt` y sigue. Log en
`.ci/cola.log`.

  python scripts/cola_fusiones.py            # procesa la cola hasta vaciarla
  python scripts/cola_fusiones.py --estado N # imprime pendiente / verde / roja <detalle> para la PR N
  echo N >> .ci/cola.txt                     # añadir una PR

Sin espera a la carga (07/12, tras el corte del HTML, ADR 0002): la regla de «main quieto» de 18/11 existía porque
cada avance de main con entradas de lo generado tumbaba la PR de la carga en StaleMerge y repetía su CI (~75 min).
Con lo generado fuera de git, `main_cambio_entradas` ya no devuelve nada y la PR de la carga solo toca data/: con
strict=false se fusiona aunque main avance. Esperar a la ventana de carga (hasta 6 h) era freno sin riesgo detrás.
Una PR que sí choque con data/ queda DIRTY y la cola la difiere (abajo), igual que cualquier otra.

Sin rama vieja (CI-023, 06/12): el ruleset no exige rama al día (strict=false), así que la cola es quien lo
garantiza. Tras update-branch se vuelve a leer cabeza, main y mergeStateStatus; solo se fusiona si la PR está CLEAN,
su cabeza es la que pasó los checks, main no se ha movido desde la puesta al día y con --match-head-commit. Si algo
no cuadra (update-branch falla y sigue BEHIND, DIRTY, BLOCKED, UNKNOWN, main avanza, la cabeza cambia, el plazo
de espera vence) la PR queda DIFERIDA: sigue la primera de la cola y el proceso sale con código 3 para reanudar
después. Nunca se convierte en fusión ni en roja por salir de un bucle.
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks_vigentes import vigentes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPO = 'davidpd89/web-escritor'
LISTA, ROJAS, LOG = ROOT / '.ci/cola.txt', ROOT / '.ci/cola-rojas.txt', ROOT / '.ci/cola.log'
VALIDOS = ('SUCCESS', 'SKIPPED', 'NEUTRAL')
GH_TIMEOUT = 120            # s por llamada a gh: un gh colgado no deja la cola esperando para siempre
DIFERIDA = 3                # código de salida: la primera PR sigue en la cola, reanudar más tarde


class Diferida(Exception):
    """La PR no se puede fusionar con seguridad ahora; se conserva en la cola."""


def estado_checks(rollup, requeridos):
    """`pendiente <faltan>`, `verde` o `roja <malos>`. Un requerido ausente cuenta como pendiente (16/11: pa11y y
    reflow corren por shards y publican el agregado al final; `gh pr checks --required` no los lista hasta entonces)."""
    estado = {}
    # Un check relanzado aparece varias veces: manda el último que empezó.
    # Un rojo de un run ya sustituido por otro del mismo workflow no cuenta (scripts/checks_vigentes.py).
    for c in sorted(vigentes(rollup), key=lambda c: c.get('startedAt') or c.get('createdAt') or ''):
        nombre = c.get('name') or c.get('context')
        valor = (c.get('conclusion') or c.get('state') or '').upper()
        if c.get('status') and c['status'].upper() != 'COMPLETED':
            valor = 'PENDING'
        estado[nombre] = valor
    faltan = sorted(n for n in requeridos if estado.get(n, 'PENDING') in ('PENDING', 'EXPECTED', ''))
    if faltan:
        return 'pendiente ' + ','.join(faltan)
    malos = [f'{n}={estado[n]}' for n in sorted(requeridos) if estado[n] not in VALIDOS]
    return 'roja ' + ','.join(malos) if malos else 'verde'


def gh(*args, check=True):
    try:
        r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', cwd=ROOT,
                           timeout=GH_TIMEOUT)
    except subprocess.TimeoutExpired as err:
        raise RuntimeError(f'gh {" ".join(args)}: sin respuesta en {GH_TIMEOUT} s') from err
    if check and r.returncode:
        raise RuntimeError(f'gh {" ".join(args)}: {r.stderr.strip()}')
    return r


def requeridos():
    nombres = set()
    for rs in json.loads(gh('api', f'repos/{REPO}/rulesets').stdout):
        for regla in json.loads(gh('api', f'repos/{REPO}/rulesets/{rs["id"]}').stdout).get('rules', []):
            if regla['type'] == 'required_status_checks':
                nombres |= {c['context'] for c in regla['parameters']['required_status_checks']}
    return nombres


def estado_pr(numero):
    rollup = json.loads(gh('pr', 'view', str(numero), '--json', 'statusCheckRollup').stdout)['statusCheckRollup']
    return estado_checks(rollup, requeridos())


def say(msg):
    with LOG.open('a', encoding='utf-8') as f:
        f.write(f'{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} {msg}\n')


def foto(numero):
    """Cabeza, base y mergeStateStatus de la PR y SHA actual de main (todo leído ahora, no recordado)."""
    datos = json.loads(gh('pr', 'view', str(numero), '--json', 'headRefOid,mergeStateStatus,baseRefName').stdout)
    main = gh('api', f'repos/{REPO}/commits/{datos["baseRefName"]}', '-q', '.sha').stdout.strip()
    # Sin strict, GitHub puede decir CLEAN con la rama atrasada: se mide con compare, no con mergeStateStatus.
    atras = gh('api', f'repos/{REPO}/compare/{main}...{datos["headRefOid"]}', '-q', '.behind_by').stdout.strip()
    return {'head': datos['headRefOid'], 'estado': (datos.get('mergeStateStatus') or '').upper(), 'main': main,
            'atras': int(atras) if atras.isdigit() else None}


def motivo_para_no_fusionar(validada, ahora):
    """None si se puede fusionar; si no, por qué se difiere. `validada` es la foto tras la puesta al día, cuyos
    checks salieron en verde; `ahora` la de justo antes de fusionar."""
    if ahora['head'] != validada['head']:
        return f'la cabeza cambió ({validada["head"][:9]} -> {ahora["head"][:9]}) tras los checks'
    if ahora['main'] != validada['main']:
        return f'main avanzó ({validada["main"][:9]} -> {ahora["main"][:9]}) tras la puesta al día'
    if ahora['atras'] != 0:
        return f'la rama va {ahora["atras"] if ahora["atras"] is not None else "?"} commits por detrás de main'
    if ahora['estado'] != 'CLEAN':
        return f'mergeStateStatus={ahora["estado"] or "?"}'
    return None


def quitar(numero):
    lineas = LISTA.read_text(encoding='utf-8').splitlines()
    if str(numero) in lineas:
        lineas.remove(str(numero))
    LISTA.write_text(''.join(f'{l}\n' for l in lineas), encoding='utf-8')


def apartar(numero, motivo):
    say(f'#{numero} {motivo}: apartada')
    with ROJAS.open('a', encoding='utf-8') as f:
        f.write(f'{numero}\n')


def procesar(numero):
    """'fusionada' o 'apartada' (roja: sale de la cola). Lanza Diferida si no es seguro seguir (se conserva)."""
    puesta = gh('pr', 'update-branch', str(numero), check=False)
    validada = foto(numero)
    if puesta.returncode:
        if validada['atras'] != 0 or validada['estado'] in ('BEHIND', 'DIRTY', 'UNKNOWN', ''):
            raise Diferida(f'update-branch falló y no consta al día ({validada["estado"]}, atrás '
                           f'{validada["atras"]}): {puesta.stderr.strip()[:200]}')
        say(f'#{numero}: update-branch falló pero la rama ya estaba al día ({validada["estado"]})')
    else:
        say(f'#{numero}: puesta al día con main')
    say(f'#{numero}: espero checks de {validada["head"][:9]}')
    time.sleep(90)
    e = 'pendiente'
    for _ in range(120):
        try:
            e = estado_pr(numero)
        except RuntimeError as err:
            e = f'pendiente ({err})'
        if not e.startswith('pendiente'):
            break
        time.sleep(120)
    if e.startswith('pendiente'):
        raise Diferida(f'checks sin terminar ({e})')
    # Los checks leídos deben ser los de la cabeza puesta al día: si cambió mientras, no valen.
    if foto(numero)['head'] != validada['head']:
        raise Diferida('la cabeza cambió mientras corrían los checks')
    if e != 'verde':
        apartar(numero, f'no está en verde ({e})')
        return 'apartada'
    motivo = 'sin leer'
    for _ in range(10):
        motivo = motivo_para_no_fusionar(validada, foto(numero))
        # BLOCKED/UNKNOWN pueden ser transitorios justo tras acabar los checks; lo demás no se arregla esperando.
        if motivo is None or not motivo.startswith('mergeStateStatus=') or motivo.split('=')[1] not in (
                'BLOCKED', 'UNKNOWN'):
            break
        time.sleep(60)
    if motivo:
        raise Diferida(motivo)
    if gh('pr', 'merge', str(numero), '--squash', '--match-head-commit', validada['head'], check=False).returncode:
        raise Diferida('gh pr merge falló')
    say(f'#{numero} fusionada')
    return 'fusionada'


def bucle():
    while True:
        pendientes = [l for l in LISTA.read_text(encoding='utf-8').split() if l.isdigit()] if LISTA.exists() else []
        if not pendientes:
            say('cola vacía')
            return 0
        try:
            procesar(int(pendientes[0]))
        except (Diferida, RuntimeError) as err:
            say(f'#{pendientes[0]} DIFERIDA: {err}; sigue en la cola')
            return DIFERIDA
        quitar(int(pendientes[0]))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--estado', type=int, metavar='N')
    a = p.parse_args()
    if a.estado:
        print(estado_pr(a.estado))
        sys.exit(0)
    sys.exit(bucle())
