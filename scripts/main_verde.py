#!/usr/bin/env python3
"""Antes de consultar las fuentes, la carga comprueba que main pasa sus contratos (caso 2 de la revisión GPT, 25/11).

La PR de datos corre en la puerta todos los contratos del repositorio. Si dos PR de código verdes por separado dejaron
main en rojo (24/11: #1564 + #1395), la carga gastaba ~2 h en consultar, validar y abrir la PR para caer en la puerta
con un test que ya fallaba en main, y el reintento repetía lo mismo. main-contratos.yml corre esos contratos tras cada
fusión de código; aquí la carga:

  1. espera (hasta ESPERA_MIN) si main-contratos está en curso o en cola: una reparación puede estar comprobándose;
  2. si la última comprobación terminada (sin contar las canceladas por una fusión posterior) es verde, sigue;
  3. si es roja, repite sobre su propio HEAD solo los `FALLA: tests/...` de esa ejecución (confirmar_fallos). Si
     siguen fallando, los apunta en $RUNNER_TEMP/main-rojo.json, avisa y la carga SIGUE. Hasta el 24/12 paraba aquí
     porque la PR de datos caería en la puerta; desde el 23/12 las PR ya no pasan esos contratos, y el 24/12 se
     perdieron cuatro cargas seguidas por rojos de código ajenos a los libros. refresh-reading-catalogue.py lee la
     lista y no culpa a los libros de la noche de un contrato que ya fallaba en main.

Falla abierto: sin el flujo, sin registros legibles o con gh caído, la carga sigue como antes.

CI-026 (auditoría GPT, 06/12): «fallar abierto» dejaba empezar una carga de hasta 240 min sobre un main sin comprobar
(main-contratos en curso, sin registros, gh caído o la última cancelada sin sustituta). Ahora, si a esta noche le queda
otro reloj (RELOJ_CON_SIGUIENTE), la carga se DIFIERE: no consulta las fuentes, deja $RUNNER_TEMP/carga-diferida.json
y el libro de la noche la apunta `aplazado` (no cuenta como fallida), así que el reloj siguiente vuelve a decidir con
main ya comprobado. El job `contratos` tampoco espera los 45 min: espera ESPERA_CON_SIGUIENTE_MIN. Solo el último reloj,
el respaldo y los despachos (cadena, reintento, manual) conservan la espera larga y el fallo abierto con aviso: si no,
una noche con main-contratos colgado no cargaría nunca.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confirmar_fallos  # noqa: E402
import gh_listas  # noqa: E402
import git_estado  # noqa: E402

FLUJO = 'main-contratos.yml'
ACTIVOS = ('in_progress', 'queued', 'waiting', 'pending', 'requested')
# 15 y no 45 (25/12): un rojo ya no para la carga, así que esperar más solo la retrasaba (con fusiones seguidas siempre
# hay una comprobación en curso). Agotada la espera se decide con la última terminada. 3 desde el 28/12: main-contratos tarda
# más de una hora, así que 15 min casi nunca bastaban para verlo acabar y se perdían enteros en cada carga.
ESPERA_MIN = 3
CADA_S = 60
# 28/12: con 14 contratos rojos en main, repetirlos sobre este HEAD costó 48 y 51 min a dos cargas seguidas (algunos
# reconstruyen la web entera). La repetición solo sirve para no apuntar uno que ya se arregló: tope para todos juntos.
# Lo que no dé tiempo a repetir se apunta como rojo de main, que es lo último que se sabe de él.
REPETIR_MIN = 5
# Relojes (cron de reading-catalogue-sync.yml) tras los que esta noche queda otro -> hora UTC (h, m) de ese otro.
# El último no difiere nunca. tests/test_main_verde.py comprueba que son todos los crons del workflow menos el último
# y que cada valor es el cron siguiente.
RELOJ_CON_SIGUIENTE = {'17 22 * * *': (23, 47), '47 23 * * *': (1, 17)}
ESPERA_CON_SIGUIENTE_MIN = 3
DIFERIDA = 'carga-diferida.json'     # en $RUNNER_TEMP; noche.py cerrar la apunta `aplazado`


def queda_otro_reloj(entorno, ahora=None):
    """True si esta ejecución es un cron con otro reloj detrás esta noche (EVENTO/RELOJ del workflow).

    El cron con el que arrancó no basta: Actions arranca los schedule con retraso (horas, a veces; ver
    workers/intake-dispatch.mjs), y un 00:17 que empieza a las 03:30 ya no tiene detrás el 03:17. Solo queda otro si
    su hora UTC aún no ha pasado; si ya pasó, esta es la última oportunidad y falla abierto como antes.
    """
    if entorno.get('EVENTO') != 'schedule':
        return False
    siguiente = RELOJ_CON_SIGUIENTE.get(entorno.get('RELOJ', '').strip())
    if siguiente is None:
        return False
    ahora = ahora or datetime.now(timezone.utc)
    return minuto_de_noche(ahora.hour, ahora.minute) < minuto_de_noche(*siguiente)


def minuto_de_noche(hora, minuto):
    """Minutos UTC en el orden de la noche: la carga empieza a las 22:17 UTC (21/12) y cruza la medianoche, así que
    las 01:17 van después de las 23:47 y no antes."""
    return ((hora + 24) if hora < 12 else hora) * 60 + minuto


def diferir(motivo, entorno, imprimir):
    """Deja la marca para el libro y la salida `diferida=true` para el workflow. True si la carga queda diferida."""
    if not entorno.get('RUNNER_TEMP'):
        return False
    try:
        Path(entorno['RUNNER_TEMP'], DIFERIDA).write_text(json.dumps({'motivo': motivo}, ensure_ascii=False),
                                                          encoding='utf-8')
        if entorno.get('GITHUB_OUTPUT'):
            with open(entorno['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
                fh.write('diferida=true\n')
    except OSError:
        # Sin la salida, el workflow sigue con la carga: una marca a medias la anotaría como aplazada (CodeRabbit #1900).
        Path(entorno['RUNNER_TEMP'], DIFERIDA).unlink(missing_ok=True)
        return False
    imprimir(f'::notice title=Carga diferida::{motivo}: main no está comprobado y esta noche queda otro reloj, '
             'que la carga con main ya comprobado. No cuenta como fallida.')
    return True


def _gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=60).stdout


def gh_runs():
    # Una ventana a propósito: solo importa la última ejecución de main-contratos.
    return gh_listas.ultimas(_gh, 'run', 'list', '--workflow', FLUJO, '--branch', 'main',
                             '--json', 'databaseId,status,conclusion,headSha,createdAt', n=20)


def gh_firmas(run_id):
    ruta = Path(__file__).resolve().parent / 'publish-radar-refresh.py'
    spec = importlib.util.spec_from_file_location('publicador_firmas', ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.firmas_deterministas(os.environ.get('GH_REPO') or os.environ.get('GITHUB_REPOSITORY', ''), run_id)


def estado(runs):
    """('en_curso'|'verde'|'rojo'|'desconocido', run). Las canceladas las sustituyó una fusión posterior."""
    runs = sorted(runs, key=lambda r: r.get('createdAt') or '', reverse=True)
    if any(r.get('status') in ACTIVOS for r in runs):
        return 'en_curso', next(r for r in runs if r.get('status') in ACTIVOS)
    for r in runs:
        if r.get('conclusion') in ('cancelled', 'skipped', None, ''):
            continue
        return ('verde' if r['conclusion'] == 'success' else 'rojo'), r
    return 'desconocido', None


def modo_de(fichero):
    nombre = Path(fichero).name
    if nombre.endswith('.mjs'):
        return 'node'
    return 'unittest' if nombre.startswith('test_') else 'script'


ROJOS = 'main-rojo.json'     # en $RUNNER_TEMP; la lee refresh-reading-catalogue.contratos_ajenos


def anotar(rojos, entorno, imprimir=print):
    """Deja la lista de contratos (tests/...) que ya fallan en main, para que la carga no los atribuya a sus libros."""
    if not entorno.get('RUNNER_TEMP'):
        return
    try:
        Path(entorno['RUNNER_TEMP'], ROJOS).write_text(json.dumps(rojos, ensure_ascii=False), encoding='utf-8')
    except OSError as exc:
        imprimir(f'::warning::No pude apuntar los contratos rojos de main ({exc}).')


# 24/12: desde el 23/12 main-contratos ya no corre tras cada fusión, solo a las 21:20 y 10:20 UTC. El 23/12 el cron de
# las 21:20 no saltó (Actions descarta schedule con carga, como en intake-dispatch.mjs): la última comprobación era la
# de las 17:10, verde, y la carga de las 22:17 la dio por buena con dos contratos rotos por fusiones posteriores
# (#2811, #2796); cayó en la puerta tras 4 h (51399611620). Una comprobación verde de otro commit y más vieja que esto
# no vale: el job `contratos` la relanza sobre main y la espera (o la carga difiere al reloj siguiente).
REFRESCO_H = 3


def refrescar(runs, cabeza, despachar, imprimir=print, ahora=None):
    """Despacha main-contratos si la última comprobación terminada es de otro commit y tiene más de REFRESCO_H horas.

    True si despachó. Sin ejecución en curso: si hay una, esperar() ya la espera."""
    if not cabeza or any(r.get('status') in ACTIVOS for r in runs):
        return False
    terminadas = [r for r in runs if r.get('conclusion') not in ('cancelled', 'skipped', None, '')]
    ultima = max(terminadas, key=lambda r: r.get('createdAt') or '', default=None)
    ahora = ahora or datetime.now(timezone.utc)
    if ultima is not None:
        if ultima.get('headSha') == cabeza:
            return False
        try:
            creada = datetime.fromisoformat(ultima['createdAt'].replace('Z', '+00:00'))
        except (KeyError, ValueError):
            creada = None
        if creada is not None and (ahora - creada).total_seconds() < REFRESCO_H * 3600:
            return False
    try:
        despachar()
    except Exception as exc:  # noqa: BLE001 - sin permiso o gh caído: se decide con lo que hay, como antes
        imprimir(f'::warning::No pude relanzar {FLUJO} ({exc}): se decide con la última comprobación.')
        return False
    imprimir(f'::notice title=Main sin comprobar::La última {FLUJO} terminada es de otro commit y de hace más de '
             f'{REFRESCO_H} h: la relanzo sobre main ({cabeza[:10]}) y la espero.')
    return True


def gh_despachar():
    _gh('workflow', 'run', FLUJO, '--ref', 'main')


cancelada_sin_sustituta = [False]  # lo fija esperar(): la última ejecución acabó cancelada y nada la sustituyó
ultimas_vistas = [[]]  # lo fija esperar(): las ejecuciones de la última consulta


def ultima_terminada(runs):
    """La última ejecución terminada (sin contar canceladas ni saltadas), o None."""
    terminadas = [r for r in runs if r.get('status') not in ACTIVOS and r.get('conclusion') not in
                  ('cancelled', 'skipped', None, '')]
    return max(terminadas, key=lambda r: r.get('createdAt') or '', default=None)


def esperar(consulta=gh_runs, dormir=time.sleep, reloj=time.monotonic, imprimir=print, espera_min=ESPERA_MIN):
    """('en_curso' si se agota espera_min, o el estado final, run). None si no hay forma de saberlo."""
    cancelada_sin_sustituta[0] = False
    limite = reloj() + espera_min * 60
    while True:
        try:
            runs = consulta()
            situacion, run = estado(runs)
            ultimas_vistas[0] = runs
        except Exception as exc:  # noqa: BLE001 - gh caído o sin el flujo: como antes
            imprimir(f'::warning::Sin estado de {FLUJO} ({exc}): la carga sigue.')
            return None
        if situacion != 'en_curso':
            ultima = max(runs, key=lambda r: r.get('createdAt') or '', default={})
            cancelada_sin_sustituta[0] = ultima.get('conclusion') == 'cancelled'
            if cancelada_sin_sustituta[0]:  # nada la sustituyó: límite del job agotado o parada a mano
                imprimir(f'::warning::{FLUJO} {ultima.get("databaseId")} acabó cancelada sin otra posterior: '
                         f'{str(ultima.get("headSha", ""))[:10]} está sin comprobar.')
            return situacion, run
        if reloj() >= limite:
            imprimir(f'::warning::{FLUJO} sigue en curso tras {espera_min} min (run {run.get("databaseId")}): la carga sigue.')
            return situacion, run
        imprimir(f'{FLUJO} en curso (run {run.get("databaseId")}): espero {CADA_S}s.')
        dormir(CADA_S)


def comprobar(consulta=gh_runs, firmas=gh_firmas, ejecutar=confirmar_fallos.ejecutar, dormir=time.sleep,
              reloj=time.monotonic, imprimir=print, entorno=None, existe=None, ahora=None):
    """Siempre 0: la carga sigue. Los contratos que fallan de verdad en este HEAD quedan apuntados (anotar)."""
    entorno = os.environ if entorno is None else entorno
    existe = existe or (lambda f: Path(f).is_file())
    # r29 (02/12): el job `contratos` ya esperó hasta ESPERA_MIN fuera del presupuesto; esperar otra vez aquí restaba
    # hasta 45 min más a la carga. Con esa espera hecha, una sola consulta: si sigue en curso, la carga sigue.
    ya_esperado = entorno.get('MAIN_VERDE_YA_ESPERADO') == 'true'
    final = esperar(consulta, dormir, reloj, imprimir, espera_min=0 if ya_esperado else ESPERA_MIN)
    if final is not None and final[0] == 'en_curso':
        # Carga 51485895680 (24/12): tras 27 min esperando una comprobación que acabó roja, salió otra en curso y la
        # carga siguió sin mirar el rojo. Con una en curso manda la última terminada: roja, se repite sobre este HEAD;
        # verde, la carga sigue. Tampoco se difiere: con fusiones seguidas nunca hay un main sin nada en curso (25/12).
        previa = ultima_terminada(ultimas_vistas[0])
        if previa is not None:
            verde = previa.get('conclusion') == 'success'
            imprimir(f'{FLUJO} en curso (run {final[1].get("databaseId")}) y la anterior terminada en '
                     f'{"verde" if verde else "rojo"} (run {previa.get("databaseId")})'
                     + ('.' if verde else ': repito sus contratos.'))
            final = ('verde' if verde else 'rojo', previa)
    sin_comprobar = ('sin estado legible de ' + FLUJO if final is None
                     else f'{FLUJO} sigue en curso' if final[0] == 'en_curso'
                     else f'{FLUJO} sin ejecuciones terminadas' if final[0] == 'desconocido'
                     else f'la última {FLUJO} acabó cancelada sin otra posterior' if cancelada_sin_sustituta[0]
                     else None)
    if sin_comprobar and queda_otro_reloj(entorno, ahora) and diferir(sin_comprobar, entorno, imprimir):
        return 0
    if final is None or final[0] == 'en_curso':
        return 0
    situacion, run = final
    if situacion != 'rojo':
        imprimir(f'main: {situacion} en {FLUJO}' + (f' (run {run["databaseId"]}).' if run else '.'))
        return 0
    try:
        fallidos = list(firmas(run['databaseId']))
    except Exception:  # noqa: BLE001
        fallidos = []
    if not fallidos:
        imprimir(f'::warning::{FLUJO} en rojo (run {run["databaseId"]}) sin `FALLA: tests/...` legible: la carga sigue.')
        return 0
    # Caso 8 de la ronda 2 GPT (25/11): un contrato rojo renombrado o borrado después no existe en este HEAD; repetirlo
    # daba «No such file» (script, node) y paraba la carga con un main correcto. No se puede repetir aquí: aviso y
    # fuera; la puerta de la PR de datos pasa los contratos reales.
    desaparecidos = [f for f in fallidos if not existe(f)]
    if desaparecidos:
        imprimir(f'::warning::Contratos rojos que ya no existen en este HEAD: {", ".join(desaparecidos)}; no se repiten.')
        fallidos = [f for f in fallidos if f not in desaparecidos]
        if not fallidos:
            return 0
    imprimir(f'{FLUJO} en rojo (run {run["databaseId"]}, {run.get("headSha", "")[:10]}): repito {len(fallidos)} '
             'contrato(s) sobre este HEAD.')
    limite = reloj() + REPETIR_MIN * 60

    def con_tope(cmd):
        queda = limite - reloj()
        return ejecutar(cmd, queda) if queda > 1 else (124, f'sin repetir: agotados los {REPETIR_MIN} min')
    siguen, vencidos = [], []
    for modo in ('script', 'unittest', 'node'):
        grupo = [f for f in fallidos if modo_de(f) == modo]
        if grupo:
            siguen += confirmar_fallos.confirmar(modo, grupo, con_tope, imprimir, timeouts=vencidos)[0]
    # 24/12 (carga 51485990753): test-ci-content-lane.py fallaba en main por contenido y, repetido en la carga, se quedó
    # sin tiempo al materializar el catálogo entero (688 s de 900). Entonces apuntarlo paraba la carga; ya no: solo evita
    # culpar a los libros de esta noche. Sin repetición completa vale lo último que se sabe de él: rojo en main.
    if vencidos:
        imprimir(f'::warning title=Contrato sin terminar::{", ".join(vencidos)} no terminó al repetirlo: queda apuntado '
                 f'con el rojo de {FLUJO} y no para la carga.')
    if not siguen:
        imprimir('::warning::Los contratos rojos de main ya pasan sobre este HEAD: la carga sigue.')
        return 0
    anotar(siguen, entorno, imprimir)
    imprimir(f'::warning title=Main en rojo::{", ".join(siguen)} ya falla en main sin los libros de esta carga: hay '
             'que arreglarlo en main, pero la carga sigue y no se lo atribuye a sus libros.')
    return 0


def limpiar_arbol(raiz, imprimir=print):
    """Deja el checkout como estaba antes de repetir los contratos. Alguno reconstruye la web en el propio árbol y, si se
    corta por tiempo, deja sus restos: la carga manual del 27/12 (run 52085200966) murió justo después con «exige un
    checkout limpio», sin consultar nada. Lo ignorado por git se queda. Devuelve las rutas que había cambiadas."""
    rutas = git_estado.rutas(raiz, untracked='normal')
    if rutas:
        imprimir(f'::notice::Los contratos repetidos dejaron {len(rutas)} ruta(s) cambiadas ({", ".join(rutas[:8])}): '
                 'se restaura el checkout.')
        subprocess.run(['git', 'reset', '--quiet', '--hard', 'HEAD'], cwd=raiz, check=True, timeout=300)
        subprocess.run(['git', 'clean', '--quiet', '-fd'], cwd=raiz, check=True, timeout=300)
    return rutas


if __name__ == '__main__':
    if '--esperar' in sys.argv[1:]:  # job aparte: solo espera, no decide (reading-catalogue-sync.yml)
        try:
            if refrescar(gh_runs(), os.environ.get('GITHUB_SHA', ''), gh_despachar):
                time.sleep(20)  # que la ejecución despachada aparezca en la lista antes de esperarla
        except Exception as exc:  # noqa: BLE001 - gh caído: esperar() avisa y la carga sigue como antes
            print(f'::warning::Sin estado de {FLUJO} para refrescarlo ({exc}).')
        # Con otro reloj detrás no se esperan 45 min: si main no se comprueba en ESPERA_CON_SIGUIENTE_MIN, intake difiere.
        esperar(espera_min=ESPERA_CON_SIGUIENTE_MIN if queda_otro_reloj(os.environ) else ESPERA_MIN)
        sys.exit(0)
    codigo = comprobar()
    if os.environ.get('GITHUB_ACTIONS') == 'true':  # en local, nunca: borraría cambios sin guardar
        limpiar_arbol(Path(__file__).resolve().parents[1])
    sys.exit(codigo)
