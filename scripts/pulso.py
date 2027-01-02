"""Pulso de los procesos: avisa al móvil cuando algo deja de correr, se cuelga o corre sin avanzar.

La autorreparación solo veía éxito o fallo de lo que terminaba. Lo que no arrancaba o no avanzaba pasaba días sin que
nadie lo supiera: el auditor de Amazon no corrió del 18/11 al 03/12 (checkout abortado cada hora), los expertos del
01/12 al 03/12 (sin playwright en el worktree) y el clasificador 3 días con 0 aceptados. Aquí se mide el trabajo útil,
no el código de salida:

- `tarea`: tarea programada de Windows con último resultado distinto de 0, o sin correr en `max_horas`.
- `log`: el número de líneas de progreso (`patron`) no crece en `max_horas`, o el registro no se escribe.
- `local`: JSON de `estado_local` (publicaciones locales) en marcha demasiado tiempo, fallido sin reintento en `max_fallida_h`
  (12) horas, o viejo.
- `workflow`: workflow de Actions sin un run con éxito en `max_horas` (o, con `desde_hora`, sin éxito hoy en Madrid
  pasada esa hora: el envío diario de Telegram avisaba a las 30 h y el 05/12 nadie se enteró hasta la tarde).
- `main_rojo`: el último veredicto de algún workflow en main es un fallo (cancelados y saltados no cuentan; `ignorar`
  excluye por nombre). Los QA que solo corren tras fusionar dejaron main en rojo horas sin aviso (09/12).
- `racha_main`: un workflow con `minimo` (2) o más fallos seguidos en main por push o schedule (16 rojos de
  recommendations-browser-qa y 37 de reading-failure-resilience pasaron sin aviso: el último veredicto ya lo daba
  `main_rojo`, pero nadie contaba la racha).
- `veredicto_main`: el último veredicto en main (cualquier evento) de cada workflow de la lista es un fallo. Pide los
  runs de ese workflow (`gh run list -w`), no la ventana común: con ~2.000 runs al día, los 300 de `racha_main` son
  4-5 h y no llegan al run anterior de un flujo que corre cada 12 h. El 25/12 cinco contratos de
  run-python-contracts.sh (main-contratos.yml y la batería nocturna de required-merge-gate.yml) llevaron horas
  rojos en main sin aviso; solo se vieron cuando una PR de Atlas usó la comprobación amplia (#3009).
- `pr_dirty`: PR abierta (no borrador, ni «NO FUSIONAR», ni de dependabot) en DIRTY en dos vueltas seguidas del pulso: se avisa con número y rama.
- `pr_atascada`: PR abierta con auto-merge activado desde hace más de `max_min` (60) minutos y en DIRTY o BLOCKED.
- `bugs_web`: la cola de issues `bug-web` abiertas crece `dias` (3) días seguidos (scripts/bugs_web.py, jefe16).
- `frescura`: libros publicados con un campo de fecha (`precios_amazon_revision`) más viejo que `max_dias`: el job de
  precios terminaba con éxito sin barrer si la carga tenía datos en vuelo, y nadie lo veía (21/12).
- `relanzar_despliegue`: main va por delante del último despliegue con éxito, que tiene más de `max_min` (45) min, y
  no hay ningún run del workflow en cola o en marcha: el pulso lo despacha (`gh workflow run ... --ref main`) y avisa
  lo apunta en el registro (sin aviso: relanzar ya es el arreglo), como mucho una vez cada `cada_min` (60). El 23/12 el cron */30 de Deploy
  Pages no saltó de 11:30 a 13:40 y lo fusionado no llegó a producción hasta un despacho a mano. Con `--sin-avisos`
  solo dice que lo relanzaría. No va en `--actions`: el estado del último relanzamiento vive en este PC.
- `relanzar_construccion`: PR abierta cuyo job «Construir generados» murió por su tope de tiempo en el primer
  intento: se relanza una vez. El 29/12 la máquina dejó de responder en tres PR (dos de datos) y se quedaron en rojo.
- `carga_publicada`: horas desde la última PR de carga (automation/reading-catalogue-AAAA-MM-DD-*) FUSIONADA en main.
  Con más de `max_horas` (30) actúa antes de avisar: relanza la carga con motivo=manual (sin carga en curso ni PR de
  carga abierta ni main-contratos en rojo; una cada `cada_h`, nunca con la misma firma y huella de código), la
  relanza al volver main a verde si paró por main rojo, y encarga el arreglo a la cola si el fallo se repite. Al
  móvil de David solo con `aviso_david_h` (48) sin publicar y la corrección ya fallada, una vez al día. Del 22 al
  24/12 las cargas guardaron datos sin abrir PR y una salió «success» con «aplazado»: nadie lo vio en 3 días.
- `hueco_novedades`: libros de la web de los próximos `dias` (14) frente a los españoles de amazon-listados.json, por
  fecha; el umbral sale de la cobertura mediana de la ventana (31/12: 28 en Amazon, 3 en la web).
- `disco`: GB libres de la unidad por debajo de `minimo_gb` (10): el disco C: lleno paró tareas el 15/12.
- `cupo_workers`: invocaciones de Workers de hoy (UTC, GraphQL) por encima de `umbral` × `cupo_workers`. Al pasar el
  cupo (100.000 en el plan Free) Cloudflare responde 1027 en todo el host hasta las 00:00 UTC: el 06/12 producción
  cayó así sin aviso. Credenciales: CLOUDFLARE_ANALYTICS_TOKEN o la sesión OAuth de wrangler (`wrangler login`).

Avisa por ntfy al caer y repite cada `RECORDATORIO_H` mientras siga mal; la configuración permite silenciar
comprobaciones internas (`avisar: false`) y recuperaciones (`avisos.recuperaciones: false`), conservando el estado,
para no acostumbrar a ignorarlo. Si existe `HEALTHCHECKS_PULSO_URL` hace ping al acabar: es el aviso externo de que el
propio pulso (o el PC) dejó de correr. Lo lanza `night-autorepair.cmd` cada hora, aparte de la autorreparación, y,
desde el 17/12, también `empleados-latido.yml` cada hora con `--actions`: solo las comprobaciones que ven GitHub
(workflow, main_rojo, racha_main, pr_atascada), sin LLM ni cuota de Claude. El pulso dejó de correr el 11/12 al
desactivarse la tarea de Windows de la autorreparación, de la que colgaba su lanzador.

Uso: python scripts/pulso.py [--sin-avisos]. Lee pulso.json junto al script (copia de night-autorepair.cmd) o, si no,
config/pulso.json del repo: la ruta no viene de argumentos, porque de ella salen rutas de registros y patrones (Sonar).
"""
from __future__ import annotations

import argparse, datetime as dt, glob, itertools, json, os, re, shutil, subprocess, sys, tempfile, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ESTADO_DIR = Path(os.environ.get('AUTOREPAIR_ESTADO_DIR') or
                  Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'web-escritor-autorepair')
RECORDATORIO_H = 24
# Comprobaciones que solo necesitan gh: las que corre `--actions` en empleados-latido.yml (sin PC, sin cuota de Claude).
# relanzar_despliegue también en Actions (23/12): GitHub descarta casi todos los schedules del repo y el pulso de
# Windows es una sola máquina; con las dos redes el cron perdido se relanza aunque una falle (en_vuelo evita el doble).
CLAVES_ACTIONS = ('workflow', 'main_rojo', 'racha_main', 'veredicto_main', 'pr_atascada', 'pr_dirty', 'frescura',
                  'relanzar_despliegue', 'relanzar_construccion')
PUERTA, JOB_CONSTRUIR = 'required-merge-gate.yml', 'Construir generados'
DEDUP_H = 3  # conserva la causa aunque se recupere entre dos pasadas
_JUNTO = Path(__file__).resolve().with_name('pulso.json')
CONFIG = _JUNTO if _JUNTO.is_file() else ROOT / 'config/pulso.json'
# Get-ScheduledTaskInfo: 0 bien, 267009 en marcha, 267011 aún no ha corrido, 267014 parada por el usuario.
RESULTADOS_BIEN = {0, 267009, 267011}
# 0x80070420: el disparo no arrancó porque la vuelta anterior sigue en marcha (IgnoreNew). Solo es bien si de verdad sigue.
YA_EN_MARCHA = 2147946720
# Patrones de los registros. La configuración solo los nombra (`patron`, `pausa`): un regex leído de un fichero es una
# entrada de ReDoS para Sonar (S2631, 03/12) y aquí no hace falta que lo sea.
PATRONES = {
    'clasificador': r'r\d+: [1-9]\d*/\d+ válidos',
    # «N guardados» por lote de libros; los carriles web con --agrupar-autor escriben «autor guardado» por ficha.
    'textos': r'[1-9]\d* guardados|^\s+autor guardado',
    'fichas': r'^\s+guardado',
    'expertos': r'fin \(0\)',
    # Fichas que lee el lector Edge del bucle de reading-amazon-audit.py: las del catálogo («ok amazon=») y las que
    # tienen prioridad sobre ellas (libros nuevos del maestro, autores, impresos B0). 25/12: con solo la primera, el
    # pulso avisó de «7 h sin progreso» mientras el lector leía cientos de libros nuevos.
    'amazon': r'^\S+: ok amazon=|^Nuevo \d+ \([^)]*\): leido|^Autor \S+: leido|^Impreso B0 \S+: (?:isbn|sin_isbn)',
    'listados': r'^Listado.* p\d+: (partido|sigue|fin)',  # segundo Edge, solo listados (--sin-fichas)
    'barrido': r'^\d\d:\d\d:\d\d páginas \d+ vuelta',  # barrido rápido continuo: solo escribe esta línea si avanza
    # importar_barrido dentro del bucle (cada 3 h y antes de la carga): solo cuenta si leyó tarjetas nuevas
    'importar_barrido': r'^Barrido rápido importado: \{"lineas": [1-9]',
}
PAUSAS = {
    # Guardia de scraping del bucle de Amazon: sale con 1 cada hora a propósito; no es una caída.
    'run-desactivado': r'^run desactivado:.*',
    # 25/12 (avisos lote 2239): con las altas en pausa, reading-amazon-audit.py apaga a propósito el barrido rápido,
    # los listados y su importación; el pulso avisaba cada hora de «1 h sin progreso» del barrido.
    'altas-en-pausa': r'^Altas en pausa:.*',
    # 02/01/2027: el barrido da una vuelta al día y, terminada, espera a mañana (y no hay nada nuevo que importar). Solo
    # para el barrido: los listados siguen vigilados. El aviso se repite cada hora y caduca: sin él, se vuelve a avisar.
    'vuelta-del-dia': r'^(?:Altas en pausa:|\d\d:\d\d:\d\d vuelta de hoy terminada \((?P<cuando>[0-9T:-]+)\)).*',
}
# Cada vuelta del bucle empieza con «--- <fecha> arranque»: una pausa anunciada antes del último arranque ya no vale
# (si al levantarla el bucle no vuelve a avanzar, se avisa en vez de quedar callado para siempre).
ARRANQUE = r'^--- .* arranque\s*$'
VIGENCIA_PAUSA_H = 2  # una pausa con fecha que no se repite en este tiempo ya no excusa nada
# Los registros vigilados viven en los repos de C:/GIT o en temporales; nada fuera (Sonar S2083/S6549, 03/12).
RAICES_LOG = tuple(os.path.realpath(r) for r in (Path(ROOT.anchor) / 'GIT', ROOT, tempfile.gettempdir()))


def ahora():
    """Hora actual con zona horaria."""
    return dt.datetime.now(dt.timezone.utc)


def _fecha(s):
    """Convierte una fecha ISO (o vacío) en datetime con zona."""
    if not s:
        return None
    d = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return d if d.tzinfo else d.astimezone()


def horas(desde, hasta):
    """Horas transcurridas entre dos fechas."""
    return (hasta - desde).total_seconds() / 3600


# --- Comprobaciones: cada una devuelve (bien, texto) ------------------------------------------------------------

def tarea_info(nombre):
    """Último resultado y última ejecución de una tarea programada (PowerShell; vacío si no existe)."""
    ps = (f"$t=Get-ScheduledTask -TaskName '{nombre}' -ErrorAction Stop; $i=$t|Get-ScheduledTaskInfo;"
          "[pscustomobject]@{estado=[string]$t.State;resultado=$i.LastTaskResult;"
          "ultima=$i.LastRunTime.ToUniversalTime().ToString('o')}|ConvertTo-Json -Compress")
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def chequear_tarea(c, t, info=tarea_info):
    """Comprueba una tarea programada de Windows: (bien, texto)."""
    i = info(c['tarea'])
    if not i:
        return False, f"la tarea {c['tarea']} no existe"
    if i.get('estado') == 'Disabled':
        return True, 'desactivada'
    res, ultima = i.get('resultado'), _fecha(i.get('ultima'))
    if res not in RESULTADOS_BIEN and not (res == YA_EN_MARCHA and i.get('estado') == 'Running'):
        return False, f'último resultado {res} (no es 0)'
    if ultima and ultima.year > 2000 and horas(ultima, t) > c.get('max_horas', 26):
        return False, f'sin correr desde hace {horas(ultima, t):.0f} h'
    return True, f'resultado {res}'


def chequear_log(c, t, previo, info=tarea_info):
    """Cuenta líneas de progreso. El estado guarda la cuenta y desde cuándo no crece; si baja, el log rotó."""
    # 24/12: «progreso expertos» avisaba de 51 h sin escribir con su tarea web-escritor-expertos desactivada a propósito
    # (la comprobación de la tarea ya la daba por buena). Con «de_tarea», el registro de una tarea desactivada no avisa.
    if c.get('de_tarea'):
        i = info(c['de_tarea'])
        if i and i.get('estado') == 'Disabled':
            return True, f"parada deliberada: tarea {c['de_tarea']} desactivada", previo
    patron, pausa = PATRONES.get(c['patron']), PAUSAS.get(c['pausa']) if c.get('pausa') else None
    if patron is None or (c.get('pausa') and pausa is None):
        return False, f"patrón desconocido: {c['patron']!r}/{c.get('pausa')!r} (ver PATRONES y PAUSAS)", previo
    # La ruta viene de config/pulso.json: solo registros bajo RAICES_LOG (Sonar S2083/S6549 la ve en la misma función).
    real = os.path.realpath(os.path.expandvars(c['ruta']))
    if not any(real.startswith(raiz.rstrip(os.sep) + os.sep) for raiz in RAICES_LOG):
        return False, f"ruta fuera de las raíces permitidas: {c['ruta']}", previo
    # 25/12 (avisos lote 2239): las fichas IA escriben un registro por IA (carril-<ia>.log, textos_carril_unico.py) y
    # el pulso solo miraba carril.log, donde ya solo hay «lanzado»: «4 h sin progreso» con las cuatro IA guardando.
    # Con «*» en la ruta se suman todos los registros que casan y cuenta el escrito más reciente.
    reales = sorted(glob.glob(real)) if '*' in real else ([real] if os.path.exists(real) else [])
    if not reales:
        return False, f'no existe {real}', previo
    textos = []
    for ruta in reales:
        with open(ruta, encoding='utf-8', errors='replace') as fh:
            textos.append(fh.read())
    texto = textos[-1] if len(textos) == 1 else '\n'.join(textos)
    progresos = list(re.finditer(patron, texto, re.M))
    cuenta = len(progresos)
    antes, desde = previo.get('cuenta'), _fecha(previo.get('desde')) or t
    if antes is None or cuenta != antes:
        desde = t  # crece (o rotó): hay progreso desde ahora
    nuevo = {'cuenta': cuenta, 'desde': desde.isoformat()}
    # Parada deliberada (p. ej. guardia «run desactivado» del bucle de Amazon): si lo último que dice el registro es
    # la pausa, no es una caída. Vuelve a vigilarse en cuanto aparezca progreso después de la pausa.
    pausas = list(re.finditer(pausa, texto, re.M)) if pausa else []
    arranques = list(re.finditer(ARRANQUE, texto, re.M)) if pausas else []
    if pausas and (cuando := pausas[-1].groupdict().get('cuando')) and horas(_fecha(cuando), t) > VIGENCIA_PAUSA_H:
        pausas = []
    if (pausas and (not progresos or pausas[-1].start() > progresos[-1].start())
            and (not arranques or pausas[-1].start() > arranques[-1].start())):
        return True, f'parada deliberada: {pausas[-1].group(0)[:80]}', nuevo
    escrito = dt.datetime.fromtimestamp(max(os.path.getmtime(r) for r in reales), dt.timezone.utc)
    max_h = c.get('max_horas', 26)
    if horas(escrito, t) > max_h:
        return False, f'el registro no se escribe desde hace {horas(escrito, t):.0f} h', nuevo
    if horas(desde, t) > max_h:
        return False, f'{horas(desde, t):.0f} h sin progreso ({cuenta} líneas «{patron}»)', nuevo
    return True, f'{cuenta} líneas de progreso', nuevo


def chequear_local(c, t, carpeta=None):
    """Comprueba el JSON de estado de una publicación local: (bien, texto)."""
    ruta = (carpeta or ESTADO_DIR / 'locales') / f"{c['local']}.json"
    try:
        d = json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False, f'sin estado en {ruta.name}'
    inicio = _fecha(d.get('createdAt'))
    if d.get('status') == 'in_progress' and inicio and horas(inicio, t) > c.get('max_en_marcha', 6):
        return False, f'en marcha desde hace {horas(inicio, t):.0f} h (colgada)'
    # Una publicación fallida deja su PR abierta y la siguiente la adopta: del 24 al 28/12 avisó 8 veces de fallos de
    # GitHub (GraphQL 5xx, gh caído, CI agotada) que la pasada siguiente arregló sola. Solo se avisa si nadie la ha
    # reintentado en `max_fallida_h` horas (la siguiente pasada pone el estado en marcha).
    if d.get('conclusion') == 'failure':
        if inicio and horas(inicio, t) <= c.get('max_fallida_h', 12):
            return True, 'última publicación fallida; la reintenta la siguiente pasada'
        return False, 'última publicación fallida y sin reintento'
    if inicio and horas(inicio, t) > c.get('max_horas', 30):
        return False, f'sin publicar desde hace {horas(inicio, t):.0f} h'
    return True, d.get('conclusion') or d.get('status') or '?'


def _gh(*args):
    """Ejecuta gh y devuelve su salida; RuntimeError si falla."""
    r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def ultimo_exito(workflow, repo):
    """Fecha del último run con éxito de un workflow, o None."""
    ultimos = gh_listas.ultimas(_gh, 'run', 'list', '-R', repo, '-w', workflow, '-s', 'success',
                                '--json', 'createdAt', n=1)
    return _fecha(ultimos[0]['createdAt']) if ultimos else None


def ultimo_ciclo(workflow, repo, paso, gh=None):
    """Fecha del último run con éxito que además ejecutó el paso `paso` (ciclo completado), o None."""
    gh = gh or _gh
    runs = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', workflow, '-s', 'success',
                             '--json', 'databaseId,createdAt', n=20)
    for run in runs:
        jobs = json.loads(gh('run', 'view', str(run['databaseId']), '-R', repo, '--json', 'jobs'))['jobs']
        if any(p.get('name') == paso and p.get('conclusion') == 'success'
               for job in jobs for p in job.get('steps') or []):
            return _fecha(run['createdAt'])
    return None


VEREDICTOS = {'success', 'failure', 'timed_out', 'startup_failure'}  # cancelado/saltado no dice nada del código


def runs_main(repo, n):
    """Los `n` runs terminados más recientes en main, de todos los workflows."""
    return gh_listas.ultimas(_gh, 'run', 'list', '-R', repo, '-b', 'main', '-s', 'completed',
                             '--json', 'workflowName,conclusion,createdAt,url,event', n=n)


def chequear_main_rojo(c, t, runs=None):
    """Avisa si el último veredicto de algún workflow en main es un fallo: (bien, texto).

    Los QA que solo corren tras fusionar (ADR 0003) dejaron main en rojo horas sin aviso (#1992 rompió
    catalogue-mobile-discovery a 320 px, 09/12): el pulso por workflow solo mira si hubo un éxito reciente.
    """
    try:
        lista = (runs or runs_main)(c.get('repo', 'davidpd89/web-escritor'), c.get('ventana', 200))
    except RuntimeError as e:
        return None, f'gh no responde: {e}'
    ultimo = {}
    for run in sorted(lista, key=lambda r: r['createdAt'], reverse=True):
        if run.get('conclusion') in VEREDICTOS:
            ultimo.setdefault(run['workflowName'], run)
    ignorar = set(c.get('ignorar', []))
    rojos = sorted(n for n, r in ultimo.items() if r['conclusion'] != 'success' and n not in ignorar)
    if rojos:
        return False, f'{len(rojos)} en rojo: ' + ', '.join(f"{n} ({ultimo[n]['url']})" for n in rojos)
    return True, f'{len(ultimo)} workflows con último veredicto verde'


def chequear_racha_main(c, t, runs=None):
    """Avisa si algún workflow lleva `minimo` fallos seguidos en main (por push o schedule): (bien, texto)."""
    try:
        lista = (runs or runs_main)(c.get('repo', 'davidpd89/web-escritor'), c.get('ventana', 300))
    except RuntimeError as e:
        return None, f'gh no responde: {e}'
    eventos = set(c.get('eventos', ['push', 'schedule']))
    por = {}
    for run in sorted(lista, key=lambda r: r['createdAt'], reverse=True):
        if run.get('conclusion') in VEREDICTOS and run.get('event', 'push') in eventos:
            por.setdefault(run['workflowName'], []).append(run)
    ignorar, rachas = set(c.get('ignorar', [])), {}
    for nombre, runs_wf in por.items():
        seguidos = []
        for run in runs_wf:  # de más reciente a más antiguo: la racha acaba en el primer éxito
            if run['conclusion'] == 'success':
                break
            seguidos.append(run)
        if len(seguidos) >= c.get('minimo', 2) and nombre not in ignorar:
            rachas[nombre] = seguidos
    if rachas:
        mayores = sorted(rachas.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        return False, f'{len(rachas)} con racha roja: ' + ', '.join(
            f'{n} ({len(rs)} seguidos, runs {_ids_runs(rs)})' for n, rs in mayores)
    return True, f'ninguno con {c.get("minimo", 2)} rojos seguidos en main'


def runs_workflow_main(workflow, repo, n=10):
    """Los `n` runs terminados más recientes de un workflow en main."""
    return gh_listas.ultimas(_gh, 'run', 'list', '-R', repo, '-w', workflow, '-b', 'main', '-s', 'completed',
                             '--json', 'conclusion,createdAt,url,event', n=n)


def chequear_veredicto_main(c, t, runs=runs_workflow_main):
    """Avisa si el último veredicto en main de algún workflow de `veredicto_main` es un fallo: (bien, texto).

    Un solo rojo basta: estos flujos corren pocas veces al día y cada rojo deja main sin validar horas.
    """
    repo = c.get('repo', 'davidpd89/web-escritor')
    rojos, verdes = [], 0
    for wf in c['veredicto_main']:
        try:
            lista = runs(wf, repo, c.get('ventana', 10))
        except RuntimeError as e:
            return None, f'gh no responde: {e}'
        ultimo = next((r for r in sorted(lista, key=lambda r: r['createdAt'], reverse=True)
                       if r.get('conclusion') in VEREDICTOS), None)
        if ultimo is None:
            continue
        if ultimo['conclusion'] == 'success':
            verdes += 1
        else:
            rojos.append(f"{wf} ({ultimo.get('event', '?')} {ultimo['createdAt']}, {ultimo['url']})")
    if rojos:
        return False, f'{len(rojos)} en rojo en main: ' + ', '.join(rojos)
    return True, f'{verdes} con último veredicto verde en main'


def _ids_runs(runs, tope=3):
    """Ids de run (último tramo de la URL) de los más recientes, para localizarlos sin abrir Actions."""
    ids = [r['url'].rstrip('/').rsplit('/', 1)[-1] for r in runs[:tope]]
    return ', '.join(ids) + (', …' if len(runs) > tope else '')


def prs_abiertas(repo):
    """PR abiertas con su estado de fusión y el auto-merge."""
    return gh_listas.lista(_gh, 'pr', 'list', '-R', repo, '-s', 'open',
                           '--json', 'number,url,isDraft,mergeStateStatus,autoMergeRequest,headRefName,body')


def chequear_pr_atascadas(c, t, prs=None):
    """Avisa de PR con auto-merge activo desde hace más de `max_min` minutos y en DIRTY o BLOCKED: (bien, texto)."""
    try:
        lista = (prs or prs_abiertas)(c.get('repo', 'davidpd89/web-escritor'))
    except RuntimeError as e:  # incluye Truncada
        return None, f'gh no responde: {e}'
    atascadas = []
    for pr in lista:
        auto = pr.get('autoMergeRequest') or {}
        desde = _fecha(auto.get('enabledAt'))
        if pr.get('isDraft') or not desde or pr.get('mergeStateStatus') not in c.get('estados', ['DIRTY', 'BLOCKED']):
            continue
        minutos = horas(desde, t) * 60
        if minutos > c.get('max_min', 60):
            atascadas.append((pr['number'], pr['mergeStateStatus'], minutos, pr['url']))
    if atascadas:
        return False, f'{len(atascadas)} PR atascadas: ' + ', '.join(
            f'#{n} {e} {m:.0f} min ({u})' for n, e, m, u in sorted(atascadas))
    return True, f'ninguna PR con auto-merge atascada más de {c.get("max_min", 60)} min'


def chequear_pr_dirty(c, t, previo, prs=None):
    """Avisa de PR abiertas (no borrador) en DIRTY en dos vueltas seguidas del pulso: (bien, texto, estado nuevo).

    Una PR recién actualizada pasa por DIRTY un momento: solo se avisa si ya lo estaba en la vuelta anterior.
    El texto no lleva minutos, para que no cambie entre vueltas y el aviso no se repita sin cambios.
    Una PR retenida a propósito («NO FUSIONAR: <motivo>» en el cuerpo) no avisa: su conflicto se resuelve
    cuando se desbloquee, y el aviso no pedía nada mientras tanto (27/12, lote 0519: #3268 esperando a David).
    Tampoco las de dependabot (rama `dependabot/...`): dependabot las rebasa o las cierra y abre otra él solo
    (02/01, lote 0824: #3680 cerrada y sustituida por #3710 ya fusionada; el aviso no pedía nada).
    """
    try:
        lista = (prs or prs_abiertas)(c.get('repo', 'davidpd89/web-escritor'))
    except RuntimeError as e:  # incluye Truncada
        return None, f'gh no responde: {e}', previo
    vistas = {str(pr['number']): pr for pr in lista if not pr.get('isDraft') and pr.get('mergeStateStatus') == 'DIRTY'
              and 'NO FUSIONAR' not in (pr.get('body') or '').upper()
              and not (pr.get('headRefName') or '').startswith('dependabot/')}
    antes = previo.get('dirty', {})
    nuevo = {'dirty': {n: antes.get(n) or t.isoformat() for n in vistas}}
    paradas = sorted((int(n), vistas[n].get('headRefName', '?')) for n in vistas if n in antes)
    if paradas:
        return False, f'{len(paradas)} PR en conflicto (DIRTY) paradas: ' + ', '.join(
            f'#{n} ({r})' for n, r in paradas), nuevo
    return True, 'ninguna PR abierta en DIRTY durante más de una vuelta', nuevo


def issues_bug_web(repo):
    """Issues `bug-web` (abiertas y cerradas) con fecha de alta y cierre."""
    return gh_listas.lista(_gh, 'issue', 'list', '-R', repo, '--label', 'bug-web', '--state', 'all',
                           '--json', 'createdAt,closedAt', tope=2000)


def abiertas_por_dia(issues, hoy, dias):
    """Bugs abiertos al final de cada uno de los últimos `dias`+1 días (UTC), del más viejo al de hoy.

    Se deduce de las fechas de alta y cierre de las issues: no hace falta guardar ninguna serie aparte."""
    serie = []
    for k in range(dias, -1, -1):
        corte = dt.datetime.combine(hoy - dt.timedelta(days=k), dt.time.max, tzinfo=dt.timezone.utc)
        serie.append(sum(1 for i in issues if _fecha(i['createdAt']) <= corte
                         and (not i.get('closedAt') or _fecha(i['closedAt']) > corte)))
    return serie


def chequear_bugs_web(c, t, issues=None):
    """Avisa si la cola de bug-web crece `dias` días seguidos (3 por defecto): (bien, texto).

    El bucle cerrado (scripts/bugs_web.py) solo sirve si se arregla más de lo que aparece."""
    dias = c.get('dias', 3)
    try:
        lista = (issues or issues_bug_web)(c.get('repo', 'davidpd89/web-escritor'))
    except RuntimeError as e:
        return None, f'gh no responde: {e}'
    serie = abiertas_por_dia(lista, t.astimezone(dt.timezone.utc).date(), dias)
    texto = f"bug-web abiertos, últimos {dias + 1} días: " + ' → '.join(map(str, serie))
    if all(b > a for a, b in zip(serie, serie[1:])):
        return False, f'la cola crece {dias} días seguidos. ' + texto
    return True, texto


def chequear_slo_ci(c, t, hist, medir=None, sin_valor=None):
    """SLO de la CI (ADR 0009): PR pequeña de creación a fusión con p50/p90 por debajo de `p50_min`/`p90_min`.

    Mide una vez al día (scripts/ci_valor_checks.py) y guarda el historial; falla si se incumple dos días seguidos.
    Avisa también de los checks que corren tras fusionar y llevan `sin_valor_dias` sin cazar nada, para revisarlos.
    Devuelve (bien, texto, historial).
    """
    dia = t.astimezone(ZoneInfo('Europe/Madrid')).date().isoformat()
    dias = dict(hist.get('dias', {}))
    if dia not in dias:
        try:
            if medir is None:
                import ci_valor_checks
                medir = lambda: ci_valor_checks.slo_creacion_a_fusion(c.get('repo', 'davidpd89/web-escritor'), c['dias'])  # noqa: E731
            m = medir()
        except Exception as e:  # gh o la red caídos no son un incumplimiento del SLO
            return None, f'no se pudo medir el SLO: {type(e).__name__}: {e}', hist
        dias[dia] = {'p50': m['p50_min'], 'p90': m['p90_min'], 'n': m['prs_pequenas'],
                     'viola': m['p50_min'] is None or m['p50_min'] > c['p50_min'] or m['p90_min'] > c['p90_min']}
    dias = dict(sorted(dias.items())[-14:])
    ultimos = list(dias.items())[-2:]
    texto = ' | '.join(f"{d}: p50 {v['p50']} p90 {v['p90']} min ({v['n']} PR)" for d, v in ultimos)
    seguidos = (len(ultimos) == 2 and all(v['viola'] for _, v in ultimos)
                and (dt.date.fromisoformat(ultimos[1][0]) - dt.date.fromisoformat(ultimos[0][0])).days == 1)
    if seguidos:
        return False, f"SLO incumplido dos días seguidos (p50 <= {c['p50_min']}, p90 <= {c['p90_min']}): {texto}", {'dias': dias}
    muertos = []
    if dias[dia].get('muertos') is None and c.get('postmerge'):
        try:
            if sin_valor is None:
                import ci_valor_checks
                sin_valor = lambda: ci_valor_checks.postmerge_sin_valor(  # noqa: E731
                    c.get('repo', 'davidpd89/web-escritor'), c['postmerge'], c.get('sin_valor_dias', 30))
            dias[dia]['muertos'] = sin_valor()
        except Exception:  # la revisión de valor es secundaria: no tumba el SLO
            dias[dia]['muertos'] = []
    muertos = dias[dia].get('muertos') or []
    if muertos:
        return False, f"sin cazar nada en {c.get('sin_valor_dias', 30)} d, revisar: {', '.join(muertos)}", {'dias': dias}
    return True, texto, {'dias': dias}


def workflow_creado(workflow, repo):
    """Fecha en que se añadió el workflow al repo, o None si no se sabe."""
    return _fecha(json.loads(_gh('api', f'repos/{repo}/actions/workflows/{workflow}')).get('created_at'))


def workflow_pausado(workflow, repo):
    """True si el workflow está desactivado a mano (pausa deliberada). gh caído o cualquier otro estado: False.

    30/12: la carga se pausó a mano el 29/12 y el pulso avisaba «último éxito hace 30 h» en cada pasada, un aviso
    que no pide hacer nada. Desactivado por inactividad (disabled_inactivity) sí se avisa: nadie lo pidió.
    """
    try:
        estado = _gh('api', f'repos/{repo}/actions/workflows/{workflow}', '-q', '.state').strip()
    except Exception:
        return False
    return estado == 'disabled_manually'


def chequear_workflow(c, t, exito=ultimo_exito, ciclo=ultimo_ciclo, creado=None, pausa=None):
    """Comprueba que un workflow tenga éxito reciente (y hoy, si hay desde_hora): (bien, texto).

    Un workflow recién añadido (menos de `max_horas`) aún no ha tenido ocasión de terminar bien: no se avisa
    por él (30/12: «recursos oficiales» avisó con su primer run, de hasta 330 min, en curso).
    """
    try:
        repo = c.get('repo', 'davidpd89/web-escritor')
        # Con `paso`, la señal es el último run que completó su ciclo: un arranque que llega tarde acaba en «closed»
        # con éxito sin hacer nada, y un día sin libros que enviar no escribe checkpoint pero sí está bien.
        f = ciclo(c['workflow'], repo, c['paso']) if 'paso' in c else exito(c['workflow'], repo)
    except RuntimeError as e:  # gh caído no es el workflow parado: no se avisa por esto
        return None, f'gh no responde: {e}'
    if not f:
        try:
            nacido = (creado or workflow_creado)(c['workflow'], repo)
        except Exception:  # sin la fecha de alta se avisa como siempre
            nacido = None
        if nacido and horas(nacido, t) < c.get('max_horas', 30):
            return True, f'workflow nuevo (hace {horas(nacido, t):.0f} h): aún sin run con éxito'
        return False, 'ningún run con éxito'
    if horas(f, t) > c.get('max_horas', 30):
        if pausa and pausa(c['workflow'], repo):
            return True, f'pausado a mano; último éxito hace {horas(f, t):.0f} h'
        return False, f'último éxito hace {horas(f, t):.0f} h'
    if 'desde_hora' in c:
        madrid = ZoneInfo('Europe/Madrid')
        en_madrid = t.astimezone(madrid)
        if en_madrid.hour >= c['desde_hora'] and f.astimezone(madrid).date() < en_madrid.date():
            return False, f'sin éxito hoy a las {en_madrid:%H:%M}; último hace {horas(f, t):.0f} h'
    return True, f'éxito hace {horas(f, t):.0f} h'


EN_VUELO = {'queued', 'in_progress', 'waiting', 'pending', 'requested'}


def estado_despliegue(workflow, repo, gh=None):
    """(sha de main en GitHub, último run con éxito en main {headSha, createdAt} o None, hay un run en cola o en marcha)."""
    gh = gh or _gh
    sha = gh('api', f'repos/{repo}/commits/main', '--jq', '.sha').strip()
    exitos = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', workflow, '-b', 'main', '-s', 'success',
                               '--json', 'headSha,createdAt', n=1)
    recientes = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', workflow, '--json', 'status', n=20)
    return sha, (exitos[0] if exitos else None), any(r.get('status') in EN_VUELO for r in recientes)


def chequear_despliegue(c, t, previo, actuar=True, gh=None):
    """Relanza el despliegue si su cron se perdió (main por delante, éxito viejo, nada en vuelo): (bien, texto, estado).

    Sin `actuar` (--sin-avisos) solo lo dice. Un relanzamiento con éxito ya es el arreglo: queda en el registro y no
    va a la bandeja de avisos (24/12: «cron de despliegue perdido, relanzado» llegaba al lote sin nada que hacer).
    Solo un `gh workflow run` fallido queda en MAL y avisa por `decidir_avisos`."""
    gh = gh or _gh
    repo, wf = c.get('repo', 'davidpd89/web-escritor'), c['relanzar_despliegue']
    try:
        sha, exito, en_vuelo = estado_despliegue(wf, repo, gh)
    except (RuntimeError, ValueError, KeyError) as e:  # gh caído no es el cron perdido
        return None, f'gh no responde: {e}', previo
    if not sha:
        return None, 'gh no da el sha de main', previo
    if exito and exito.get('headSha') == sha:
        return True, f'main {sha[:7]} desplegado', previo
    if en_vuelo:
        return True, f'main {sha[:7]} con despliegue en cola o en marcha', previo
    edad = horas(_fecha(exito['createdAt']), t) * 60 if exito else None
    if edad is not None and edad <= c.get('max_min', 45):
        return True, f'main {sha[:7]} pendiente; último despliegue hace {edad:.0f} min', previo
    desde = f'último despliegue con éxito hace {edad:.0f} min' if edad is not None else 'ningún despliegue con éxito'
    ultimo = _fecha(previo.get('relanzado'))
    if ultimo and horas(ultimo, t) * 60 < c.get('cada_min', 60):
        return True, f'main {sha[:7]} sin desplegar ({desde}); ya relanzado hace {horas(ultimo, t) * 60:.0f} min', previo
    if not actuar:
        return False, f'main {sha[:7]} sin desplegar ({desde}): se relanzaría {wf}', previo
    try:
        gh('workflow', 'run', wf, '-R', repo, '--ref', 'main')
    except RuntimeError as e:
        return False, f'main {sha[:7]} sin desplegar ({desde}) y no se pudo relanzar: {e}', previo
    texto = f'cron de despliegue perdido, relanzado: main {sha[:7]} sin desplegar ({desde})'
    return True, texto, {**previo, 'relanzado': t.isoformat(), 'sha': sha}


CORTADO = ('cancelled', 'timed_out')  # lo que GitHub pone, según el caso, a un job que agota su tope


def construcciones_cortadas(repo, minutos, gh=None):
    """[(PR, id del run)] cuya construcción de generados murió por su tope de tiempo en el primer intento.

    Solo el último run de la cabeza actual de cada PR abierta: un push nuevo también deja un `cancelled`, pero de otra
    cabeza. Y solo si el job duró al menos `minutos`: una cancelación a mano o del grupo corta antes."""
    gh = gh or _gh
    prs = {p['headRefOid']: p['number'] for p in gh_listas.lista(
        gh, 'pr', 'list', '-R', repo, '-s', 'open', '--json', 'number,headRefOid')}
    runs = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', PUERTA, '-e', 'pull_request',
                             '--json', 'databaseId,headSha,attempt,status,conclusion', n=100)
    vistas, cortadas = set(), []
    for r in runs:  # de nueva a antigua
        sha = r['headSha']
        if sha not in prs or sha in vistas:
            continue
        vistas.add(sha)
        if r['status'] != 'completed' or r['conclusion'] not in (*CORTADO, 'failure') or r['attempt'] != 1:
            continue
        for j in json.loads(gh('run', 'view', str(r['databaseId']), '-R', repo, '--json', 'jobs'))['jobs']:
            if j['name'] != JOB_CONSTRUIR or j['conclusion'] not in CORTADO:
                continue
            if horas(_fecha(j['startedAt']), _fecha(j['completedAt'])) * 60 >= minutos:
                cortadas.append((prs[sha], r['databaseId']))
    return cortadas


def chequear_construccion(c, actuar=True, gh=None):
    """Relanza una sola vez la construcción que se quedó sin máquina hasta su tope: (bien, texto).

    Sin estado propio: el segundo intento ya no es `attempt` 1, así que ni el PC ni Actions lo repiten."""
    gh = gh or _gh
    repo = c.get('repo', 'davidpd89/web-escritor')
    try:
        cortadas = construcciones_cortadas(repo, c['relanzar_construccion'], gh)
    except (RuntimeError, ValueError, KeyError) as e:  # gh caído no es una construcción cortada
        return None, f'gh no responde: {e}'
    if not cortadas:
        return True, 'ninguna PR con la construcción cortada por tiempo'
    lista = ', '.join(f'#{n} (run {i})' for n, i in cortadas)
    if not actuar:
        return False, f'construcción cortada por tiempo, se relanzaría: {lista}'
    fallos = []
    for n, i in cortadas:
        try:
            gh('run', 'rerun', str(i), '-R', repo, '--failed')
        except RuntimeError as e:
            fallos.append(f'#{n}: {e}')
    if fallos:
        return False, 'construcción cortada por tiempo y no se pudo relanzar: ' + '; '.join(fallos)
    return True, f'construcción cortada por tiempo, relanzada: {lista}'


GRAPHQL_CF = 'https://api.cloudflare.com/client/v4/graphql'
Q_INVOCACIONES = ('query($a:String!,$d:Date!){viewer{accounts(filter:{accountTag:$a}){'
                  'w:workersInvocationsAdaptive(limit:1000,filter:{date:$d}){sum{requests} dimensions{scriptName}}}}}')
WRANGLER_TOML = Path(os.environ.get('APPDATA') or Path.home()) / 'xdg.config/.wrangler/config/default.toml'


def _env_local(clave):
    """Valor de `clave` en el entorno o en .env.local del repo; vacío si no está.

    night-autorepair.cmd copia pulso.py fuera del repo: ROOT no es el repo y el .env.local está en AUTOREPAIR_REPO."""
    if os.environ.get(clave):
        return os.environ[clave]
    repos = [ROOT] + ([Path(os.environ['AUTOREPAIR_REPO'])] if os.environ.get('AUTOREPAIR_REPO') else [])
    for repo in repos:
        try:
            lineas = (repo / '.env.local').read_text(encoding='utf-8').splitlines()
        except OSError:
            continue
        for linea in lineas:
            k, _, v = linea.partition('=')
            if k.strip() == clave:
                return v.strip().strip('"\'')
    return ''


def token_cloudflare(toml=None, refrescar=None):
    """Token para GraphQL: CLOUDFLARE_ANALYTICS_TOKEN o el OAuth de wrangler (refrescado si caducó); vacío si no hay."""
    if _env_local('CLOUDFLARE_ANALYTICS_TOKEN'):
        return _env_local('CLOUDFLARE_ANALYTICS_TOKEN')
    toml = toml or WRANGLER_TOML

    def leer():
        try:
            texto = toml.read_text(encoding='utf-8')
        except OSError:
            return '', None
        tok = re.search(r'^oauth_token = "([^"]+)"', texto, re.M)
        cad = re.search(r'^expiration_time = "([^"]+)"', texto, re.M)
        return (tok.group(1) if tok else ''), (_fecha(cad.group(1)) if cad else None)
    tok, caduca = leer()
    if tok and (caduca is None or caduca - ahora() < dt.timedelta(minutes=5)):
        # wrangler renueva el token con su refresh_token al usarse; whoami es lo más barato que lo hace.
        (refrescar or (lambda: subprocess.run('npx --yes wrangler whoami', shell=True, capture_output=True,
                                              timeout=180, check=False)))()
        tok, _ = leer()
    return tok


def invocaciones_workers(dia, token=None, cuenta=None, abrir=urllib.request.urlopen):
    """{script: invocaciones} del día UTC `dia` (AAAA-MM-DD); RuntimeError si no se puede medir."""
    token = token if token is not None else token_cloudflare()
    cuenta = cuenta or _env_local('CLOUDFLARE_ACCOUNT_ID')
    if not token or not cuenta:
        raise RuntimeError('sin token de Cloudflare o sin CLOUDFLARE_ACCOUNT_ID')
    cuerpo = json.dumps({'query': Q_INVOCACIONES, 'variables': {'a': cuenta, 'd': dia}}).encode()
    req = urllib.request.Request(GRAPHQL_CF, data=cuerpo, headers={
        'Authorization': f'Bearer {token}', 'Content-Type': 'application/json', 'User-Agent': 'pulso'})
    try:
        with abrir(req, timeout=60) as r:  # skipcq: BAN-B310 (URL https fija de Cloudflare)
            datos = json.load(r)
    except (OSError, ValueError) as e:
        raise RuntimeError(f'GraphQL de Cloudflare: {e}') from e
    if datos.get('errors') or not (datos.get('data') or {}).get('viewer'):
        raise RuntimeError(f"GraphQL de Cloudflare: {[e.get('message') for e in datos.get('errors') or []]}")
    por = {}
    for cuenta_ in datos['data']['viewer']['accounts']:
        for fila in cuenta_['w']:
            k = fila['dimensions']['scriptName']
            por[k] = por.get(k, 0) + fila['sum']['requests']
    return por


def chequear_cupo_workers(c, t, medir=None):
    """Invocaciones de Workers de hoy frente al cupo diario: (bien, texto); None si no se puede medir."""
    try:
        por = (medir or invocaciones_workers)(t.astimezone(dt.timezone.utc).strftime('%Y-%m-%d'))
    except RuntimeError as e:  # sin credenciales o API caída no es el cupo agotado
        return None, str(e)
    total, cupo = sum(por.values()), c['cupo_workers']
    mayor = max(por.items(), key=lambda kv: kv[1], default=('-', 0))
    texto = f'{total} de {cupo} invocaciones hoy (UTC, {100 * total / cupo:.0f} %); la que más: {mayor[0]} ({mayor[1]})'
    return total < c.get('umbral', 0.8) * cupo, texto


def chequear_disco(c, t, libre=None):
    """GB libres del disco por encima del mínimo. El 15/12 el disco C: se llenó (paró samuel57) y la limpieza solo
    dejaba una línea en su registro: nadie lo supo hasta que fallaron las tareas."""
    ruta = c.get('disco') or ROOT.anchor
    gb = (libre or (lambda r: shutil.disk_usage(r).free))(ruta) / 1e9
    return gb >= c.get('minimo_gb', 10), f'{gb:.1f} GB libres en {ruta} (aviso por debajo de {c.get("minimo_gb", 10)} GB)'


def chequear_tamano(c, t, repo=None):
    """GitHub rechaza un fichero de 100 MB y la publicación entera con él: ninguno de main puede acercarse
    (data/reading-amazon-audit.json iba por 61 MB el 02/01/2027, ~1,2 KB por libro). Y el .git local, que llegó a
    26 GB sin mantenimiento automático."""
    repo = repo or os.environ.get('AUTOREPAIR_REPO') or ROOT  # la tarea ejecuta una copia en %LOCALAPPDATA%
    def git(*args):
        return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, encoding='utf-8',
                              check=True, timeout=300).stdout
    if 'max_repo_gb' in c:
        campos = dict(l.split(': ', 1) for l in git('count-objects', '-v').splitlines() if ': ' in l)
        gb = (int(campos.get('size-pack', 0)) + int(campos.get('size', 0))) * 1024 / 1e9
        return gb < c['max_repo_gb'], f'.git ocupa {gb:.0f} GB (aviso desde {c["max_repo_gb"]} GB: reempaquetar)'
    ficheros = []
    for linea in git('ls-tree', '-r', '-l', c.get('ref', 'origin/main')).splitlines():
        datos, ruta = linea.split('\t', 1)
        tam = datos.split()[-1]
        if tam.isdigit():
            ficheros.append((int(tam) / 1e6, ruta))
    mb, ruta = max(ficheros, default=(0, ''))
    return mb < c['max_mb'], f'fichero mayor de main: {ruta} {mb:.0f} MB (aviso desde {c["max_mb"]} MB; GitHub corta en 100)'


def chequear_frescura(c, t, raiz=None):
    """Frescura de un campo de fecha en los libros publicados del catálogo (data/reading-catalogue/libros/).

    El workflow de precios acababa «con éxito» sin barrer cuando la carga tenía datos en vuelo (20/12), y la auditoría
    de Amazon llevaba desde el 15/11 sin publicar: `workflow` mira que algo corra, esto mira el dato que debía dejar.
    Avisa si más de `max_libros` (0) publicados tienen `frescura` vacío o más viejo que `max_dias`."""
    carpeta = Path(raiz or ROOT) / 'data/reading-catalogue/libros'
    trozos = sorted(carpeta.glob('*.json')) if carpeta.is_dir() else []
    if not trozos:
        return None, 'sin catálogo en este checkout'
    campo, max_dias = c['frescura'], c.get('max_dias', 9)
    limite = (t - dt.timedelta(days=max_dias)).date().isoformat()
    viejos, mas_viejo, publicados = 0, None, 0
    for trozo in trozos:
        for libro in json.loads(trozo.read_text(encoding='utf-8')):
            if libro.get('estado') != 'publicado':
                continue
            publicados += 1
            fecha = str(libro.get(campo) or '')[:10]
            if fecha < limite:  # vacío también cuenta: nunca revisado
                viejos += 1
            if mas_viejo is None or fecha < mas_viejo:
                mas_viejo = fecha
    texto = f'{viejos} de {publicados} publicados con {campo} de hace más de {max_dias} días (más viejo: {mas_viejo or "nunca"})'
    return viejos <= c.get('max_libros', 0), texto


# --- carga publicada (24/12) ----------------------------------------------------------------------------------------
# Las cargas del 22, 23 y 24/12 guardaron sus datos en automation/reading-datos-* sin abrir PR; la 51485895680 salió
# en «success» con resultado «aplazado» y nadie se enteró hasta que el jefe miró main: la última carga fusionada era
# la #2591 (21/12 09:24). Aquí la señal es lo que llegó a main, no el color del run.
LOTE_CARGA = re.compile(r'automation/reading-catalogue-(\d{4}-\d{2}-\d{2})-[A-Za-z0-9-]+')  # = OWN_BATCH
FLUJO_MAIN = 'main-contratos.yml'
RUIDO_NOCHE = ('.ci', 'redes-sociales', 'pagefind', 'docs')  # = noche.RUIDO: misma huella que anota `cerrar`
COLA = Path(os.environ.get('IA_COLA') or Path.home() / 'ia' / 'cola')
CARPETAS_COLA = ('pendientes', 'en-curso', 'espera', 'retenidas')
INCORPORA = re.compile(r'Incorpora (\d+) ediciones')
AVISO_DAVID = 'Llevamos {dias} días sin publicar libros nuevos. Estoy en ello; no tienes que hacer nada.'


def prs_carga(repo, estado, gh=None, n=30):
    """PR de lote propio de la carga (no textos ni amazon) en `estado` (merged|open) contra main."""
    gh = gh or _gh
    prs = gh_listas.ultimas(gh, 'pr', 'list', '-R', repo, '--state', estado, '--base', 'main', '--search',
                            'head:automation/reading-catalogue-', '--json', 'number,headRefName,mergedAt,body', n=n)
    return [p for p in prs if LOTE_CARGA.fullmatch(p.get('headRefName') or '')]


def publicadas_por_dia(prs):
    """Altas que llegaron a main por día de la carga (la fecha de la rama): suma «Incorpora N ediciones» de cada PR."""
    dias = {}
    for p in prs:
        m, n = LOTE_CARGA.fullmatch(p.get('headRefName') or ''), INCORPORA.search(p.get('body') or '')
        if m:
            dias[m.group(1)] = dias.get(m.group(1), 0) + (int(n.group(1)) if n else 0)
    return dias


def altas_guardadas(repo, gh=None):
    """Altas guardadas por día (altas-por-dia.json de catalogo-estado): las que la carga sumó, lleguen o no a main."""
    import base64
    gh = gh or _gh
    datos = json.loads(gh('api', f'repos/{repo}/contents/altas-por-dia.json?ref=catalogo-estado'))
    ledger = json.loads(base64.b64decode(datos['content']).decode('utf-8'))
    return {d: n for d, n in ledger.items() if isinstance(n, int) and not isinstance(n, bool)}


def huella_main(repo, gh=None):
    """La huella de noche._codigo() calculada desde la API (git ls-tree HEAD de main sin RUIDO)."""
    import hashlib
    gh = gh or _gh
    arbol = json.loads(gh('api', f'repos/{repo}/git/trees/main'))['tree']
    texto = ''.join(f"{e['mode']} {e['type']} {e['sha']}\t{e['path']}\n" for e in arbol
                    if e['path'] not in RUIDO_NOCHE)
    return hashlib.sha1(texto.encode()).hexdigest() if texto.strip() else None


def libro_noche(repo, gh=None):
    """noche.json de la rama catalogo-estado; {} si no se lee."""
    import base64
    gh = gh or _gh
    try:
        datos = json.loads(gh('api', f'repos/{repo}/contents/noche.json?ref=catalogo-estado'))
        return json.loads(base64.b64decode(datos['content']).decode('utf-8'))
    except (RuntimeError, ValueError, KeyError):
        return {}


def ultima_cerrada(libro):
    """El último intento cerrado del libro que dice algo del código (un corte no), o None."""
    cerrados = [i for i in (libro or {}).get('intentos', [])
                if i.get('resultado') in ('publicado', 'aplazado', 'degradado', 'fallido', 'cancelado')
                and i.get('clase') != 'corte']
    cerrados.sort(key=lambda i: (i.get('fin') or i.get('inicio') or '', i.get('run') or 0))
    return cerrados[-1] if cerrados else None


def main_contratos(repo, gh=None):
    """Último veredicto de main-contratos en main: (conclusion, createdAt) o (None, None)."""
    gh = gh or _gh
    runs = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', FLUJO_MAIN, '-b', 'main', '-s', 'completed',
                             '--json', 'conclusion,createdAt', n=10)
    for r in runs:
        if r.get('conclusion') in VEREDICTOS:
            return r['conclusion'], r.get('createdAt')
    return None, None


def _slug(texto, tope=60):
    return re.sub(r'[^a-z0-9]+', '-', (texto or '').lower()).strip('-')[:tope].strip('-') or 'sin-firma'


def encargar_arreglo(firma, run, cola=None):
    """Un encargo por firma en la cola de trabajadores; False si ya hay uno (en cola, en curso o en espera)."""
    cola = Path(cola or COLA)
    nombre = f'cualquiera__a1-carga-{_slug(firma)}.txt'
    if not (cola / 'pendientes').is_dir():
        return False
    if any((cola / d).is_dir() and any((cola / d).glob(f'*a1-carga-{_slug(firma)}*')) for d in CARPETAS_COLA):
        return False
    (cola / 'pendientes' / nombre).write_text(
        'MODELO: opus\nESFUERZO: medium\n\n'
        f'Tarea (pulso, {dt.date.today():%d/%m}): la carga del catálogo cae siempre en el mismo fallo y no publica. '
        'Repo davidpd89/web-escritor.\n\n'
        'Lee C:\\Users\\pblac\\ia\\norma-corta.md. Parte de origin/main.\n\n'
        f'Firma del fallo (noche.json, rama catalogo-estado): {firma}\nÚltimo run: {run}\n\n'
        'Pasos: reproduce el fallo en local (gh run view <run> --log-failed), arréglalo en origen con su test y '
        'deja la carga en condiciones de publicar. El pulso la relanza sola cuando cambie la huella del código.\n'
        'Informe breve en .ci/ y última línea con el número de PR.\n', encoding='utf-8')
    return True


def chequear_carga(c, t, previo, actuar=True, gh=None, avisar=None, avisar_david=None, cola=None, pausa=None):
    """Horas desde la última PR de carga fusionada en main; con más de `max_horas` actúa: (bien, texto, estado).

    Relanza reading-catalogue-sync.yml con motivo=manual (las de reloj no cargan de día) si no hay carga en curso ni
    PR de carga abierta y la última carga no cayó en un fallo determinista con esta
    misma huella de código. Como mucho una vez cada `cada_h` (6), salvo que la última parase por main rojo y main ya
    esté verde: esa se relanza en cuanto vuelve el verde, también de día. Un fallo repetido con la misma firma deja un
    encargo en la cola (uno por firma). Al móvil de David solo con `aviso_david_h` (48) sin publicar y la corrección
    automática ya fallada, una vez al día; el resto va a la bandeja (`ntfy`). Sin `actuar` (--sin-avisos) solo lo dice."""
    gh, avisar, avisar_david = gh or _gh, avisar or ntfy, avisar_david or ntfy_david
    repo, wf = c.get('repo', 'davidpd89/web-escritor'), c['carga_publicada']
    try:
        fusionadas = prs_carga(repo, 'merged', gh)
    except (RuntimeError, ValueError) as e:
        return None, f'gh no responde: {e}', previo
    ultima = max((p for p in fusionadas if p.get('mergedAt')), key=lambda p: p['mergedAt'], default=None)
    edad = horas(_fecha(ultima['mergedAt']), t) if ultima else None
    desde = (f"última carga publicada #{ultima['number']} hace {edad:.0f} h" if ultima
             else 'ninguna carga publicada en las últimas PR')
    if edad is not None and edad <= c.get('max_horas', 30):
        return True, desde, {k: v for k, v in previo.items() if k in ('encargos',)}
    if pausa and pausa(wf, repo):  # pausa deliberada: ni relanzar (daría HTTP 422) ni avisar a nadie
        return True, f'{desde}; cargas pausadas a mano ({wf} desactivado)', previo
    nuevo = dict(previo)
    try:
        abiertas = prs_carga(repo, 'open', gh)
        runs = gh_listas.ultimas(gh, 'run', 'list', '-R', repo, '-w', wf,
                                 '--json', 'databaseId,status,conclusion,createdAt,event', n=20)
        contratos, contratos_t = main_contratos(repo, gh)
        libro = libro_noche(repo, gh)
        huella = huella_main(repo, gh)
    except (RuntimeError, ValueError, KeyError) as e:
        return None, f'{desde}; gh no responde: {e}', previo
    try:
        guardadas = altas_guardadas(repo, gh)
    except (RuntimeError, ValueError, KeyError):  # sin el registro, el aviso sigue sin el desglose
        guardadas = {}
    publicadas = publicadas_por_dia(fusionadas)
    dias_altas = sorted(set(guardadas) | set(publicadas))[-3:]
    if dias_altas:
        desde += '; altas guardadas/publicadas: ' + ', '.join(
            f'{d[8:10]}/{d[5:7]} {guardadas.get(d, 0)}/{publicadas.get(d, 0)}' for d in dias_altas)
    cerrada = ultima_cerrada(libro)
    firma = (cerrada or {}).get('firma') if (cerrada or {}).get('resultado') == 'fallido' else None
    por_main_rojo = bool(firma and firma.startswith('main rojo'))
    repetiria = bool(firma and cerrada.get('clase') == 'determinista' and cerrada.get('codigo') == huella)
    en_vuelo = [r for r in runs if r.get('status') in EN_VUELO]
    ultimo_lanzado = _fecha(previo.get('relanzado'))
    ya_fallo = bool(ultimo_lanzado and not en_vuelo)  # se relanzó, acabó y seguimos sin publicar

    def david():
        hoy = t.astimezone(ZoneInfo('Europe/Madrid')).date().isoformat()
        if not actuar or edad is not None and edad < c.get('aviso_david_h', 48) or not ya_fallo:
            return
        if nuevo.get('david') == hoy:
            return
        dias = max(2, int((edad or 48) // 24))
        if avisar_david('Libros sin publicar', AVISO_DAVID.format(dias=dias)):
            nuevo['david'] = hoy

    if en_vuelo:
        texto = f'{desde}; carga {en_vuelo[0]["databaseId"]} en curso'
    elif abiertas:
        texto = f"{desde}; PR de carga #{abiertas[0]['number']} abierta: la reanuda la siguiente carga"
    elif repetiria:
        texto = f"{desde}; la última carga ({cerrada.get('run')}) cayó en «{firma}» con este mismo código"
        if actuar and firma not in nuevo.get('encargos', []) and encargar_arreglo(firma, cerrada.get('run'), cola):
            nuevo['encargos'] = [*nuevo.get('encargos', []), firma][-20:]
            avisar('Pulso: carga sin publicar, encargado el arreglo', f'{texto}; encargo a1-carga-{_slug(firma)}')
            texto += '; arreglo encargado'
    else:
        verde_tras_parada = (por_main_rojo and contratos == 'success' and contratos_t
                             and _fecha(contratos_t) > _fecha(cerrada.get('fin') or cerrada.get('inicio')))
        reciente = [r for r in runs if horas(_fecha(r['createdAt']), t) < c.get('cada_h', 6)]
        if (reciente or ultimo_lanzado and horas(ultimo_lanzado, t) < c.get('cada_h', 6)) and not (
                verde_tras_parada and previo.get('reanudada') != cerrada.get('run')):
            texto = f'{desde}; ya hubo una carga hace menos de {c.get("cada_h", 6)} h'
        elif not actuar:
            texto = f'{desde}: se relanzaría {wf} (motivo=manual)'
        else:
            try:
                gh('workflow', 'run', wf, '-R', repo, '--ref', 'main', '-f', 'motivo=manual')
            except RuntimeError as e:
                david()
                return False, f'{desde} y no se pudo relanzar: {e}', nuevo
            nuevo.update(relanzado=t.isoformat(), firma=firma, codigo=huella)
            if verde_tras_parada:
                nuevo['reanudada'] = cerrada.get('run')
            texto = f'{desde}: carga relanzada (motivo=manual)' + (' tras volver main a verde' if verde_tras_parada else '')
            avisar('Pulso: carga sin publicar, relanzada', texto)
    david()
    return False, texto, nuevo


def _es_espanol(isbn, fila):
    """Edición española: el idioma de la fila si lo trae; si no (copia de la rama, solo fecha), el prefijo 978-84."""
    idioma = str((fila or {}).get('idioma') or '').lower()
    return idioma.startswith(('es', 'cast', 'spa')) if idioma else str(isbn).startswith('97884')


def huecos_novedades(listados, libros, hoy, dias=14, minimo=5, apartados=None):
    """Días de los próximos `dias` en que la web trae muchas menos novedades españolas que Amazon.

    El umbral sale de los propios datos: la cobertura web/Amazon mediana de la ventana. Un día cae si Amazon trae al
    menos `minimo` y la web cubre menos de la mitad de esa mediana (31/12 medido el 24/12: 28 en Amazon y 3 en la web).
    Un festivo sin lanzamientos (Amazon 0) no es un fallo. Devuelve (umbral, [(día, amazon, web, [(isbn, motivo)])])."""
    fin = (dt.date.fromisoformat(hoy) + dt.timedelta(days=dias)).isoformat()
    estado = {str(l.get('isbn13')): l.get('estado') for l in libros if l.get('isbn13')}
    publicados = {i for i, e in estado.items() if e == 'publicado'}
    por_dia = {}
    for isbn, fila in (listados or {}).items():
        fecha = str((fila or {}).get('fecha') or '')[:10]
        if hoy <= fecha <= fin and _es_espanol(isbn, fila):
            por_dia.setdefault(fecha, []).append(str(isbn))
    cobertura = sorted(sum(i in publicados for i in isbns) / len(isbns)
                       for isbns in por_dia.values() if len(isbns) >= minimo)
    if not cobertura:
        return None, []
    umbral = cobertura[len(cobertura) // 2] / 2
    apartados = apartados or {}
    malos = []
    for fecha in sorted(por_dia):
        isbns = por_dia[fecha]
        web = sum(i in publicados for i in isbns)
        if len(isbns) >= minimo and web / len(isbns) < umbral:
            faltan = [(i, apartados.get(i) or (f'en el catálogo como {estado[i]}' if estado.get(i)
                                               else 'sin alta todavía'))
                      for i in sorted(isbns) if i not in publicados]
            malos.append((fecha, len(isbns), web, faltan))
    return umbral, malos


def _leer_json(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defecto


CATALOGO_LIBROS = 'data/reading-catalogue/libros'
APARTADOS = ('data/reading-vetados.json', 'data/reading-quarantine.json')
# 26/12: la tarea web-escritor-pulso corre una copia de los scripts en %LOCALAPPDATA%\web-escritor-pulso, sin catálogo ni
# .local. «hueco novedades» dio «??» en todas sus pasadas desde que existe (41 de 41) y no va en --actions: no lo miraba
# nadie. Sin catálogo junto al script se lee de origin/main de este repo (lo actualiza el fetch de la propia tarea) y los
# listados de donde los guarda el lector de Amazon (scripts/install-amazon-edge-task.ps1).
REPO_GIT = Path(os.environ.get('PULSO_REPO_GIT') or r'C:\GIT\web-escritor')
REF_GIT = 'refs/remotes/origin/main'
LISTADOS_ESTADO = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'amazon-listados-estado/amazon-listados.json'


def _leer_git(repo, ref, rutas):
    """(ruta, bytes|None) de cada fichero de `ref`, sin checkout y de uno en uno (un solo `git cat-file --batch`)."""
    p = subprocess.Popen(['git', '-C', str(repo), 'cat-file', '--batch'], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        for ruta in rutas:
            p.stdin.write(f'{ref}:{ruta}\n'.encode('utf-8'))
            p.stdin.flush()
            cabecera = p.stdout.readline().split()
            if len(cabecera) != 3:  # «<nombre> missing»
                yield ruta, None
                continue
            datos = p.stdout.read(int(cabecera[2]))
            p.stdout.read(1)
            yield ruta, datos
    finally:
        p.stdin.close()
        p.stdout.close()
        p.wait(timeout=60)


def _trozos_git(repo, ref=REF_GIT):
    """Rutas de los trozos del catálogo en `ref`; [] si el repo o la referencia no están."""
    try:
        r = subprocess.run(['git', '-C', str(repo), 'ls-tree', '-z', '--name-only', f'{ref}:{CATALOGO_LIBROS}'],
                           capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return []
    nombres = r.stdout.decode('utf-8', 'surrogateescape').split('\0') if r.returncode == 0 else []
    return [f'{CATALOGO_LIBROS}/{n}' for n in sorted(nombres) if n.endswith('.json')]


def _datos_hueco(raiz, repo=None):
    """(libros, {ruta: json} de APARTADOS) del checkout o, si no lo tiene, de origin/main de `repo`.

    De cada libro solo se guardan isbn13 y estado, trozo a trozo: los 64 trozos son 126 MB de JSON; enteros daban 294 MB
    de pico y así 78 MB (medido el 26/12 con 31.240 libros), cada hora. (None, {}) si no hay catálogo en ninguno."""
    def lectura(texto):
        try:
            return json.loads(texto)
        except (TypeError, ValueError):
            return None
    carpeta = raiz / CATALOGO_LIBROS
    if carpeta.is_dir():
        apartados_locales = [(rel, (raiz / rel).read_bytes() if (raiz / rel).is_file() else None) for rel in APARTADOS]
        fuentes = itertools.chain(apartados_locales, ((f'{CATALOGO_LIBROS}/{p.name}', p.read_bytes())
                                                      for p in sorted(carpeta.glob('*.json'))))
    else:
        trozos = _trozos_git(Path(repo or REPO_GIT))
        if not trozos:
            return None, {}
        fuentes = _leer_git(Path(repo or REPO_GIT), REF_GIT, [*APARTADOS, *trozos])
    libros, apartados = [], {}
    for rel, texto in fuentes:
        filas = lectura(texto)
        if rel in APARTADOS:
            apartados[rel] = filas
            continue
        libros.extend({'isbn13': l.get('isbn13'), 'estado': l.get('estado')}
                      for l in filas or [] if isinstance(l, dict))
    return libros, apartados


def chequear_hueco(c, t, raiz=None):
    """Hueco de novedades: compara por fecha los libros de la web de los próximos `dias` (14) con los españoles de
    amazon-listados.json (el listado del lector de Amazon). Lista los ISBN que faltan con su motivo."""
    raiz = Path(raiz or os.environ.get('AUTOREPAIR_REPO') or ROOT)
    listados = _leer_json(raiz / c.get('listados', '.local/amazon-listados/amazon-listados.json'), None)
    if not isinstance(listados, dict):
        listados = _leer_json(LISTADOS_ESTADO, None)
    if not isinstance(listados, dict):
        return None, f'sin amazon-listados.json (ni en este checkout ni en {LISTADOS_ESTADO})'
    libros, extra = _datos_hueco(raiz, c.get('repo_git'))
    if libros is None:
        return None, f'sin catálogo (ni en este checkout ni en {REF_GIT} de {c.get("repo_git") or REPO_GIT})'
    apartados = {str(i): 'vetado' for i in (extra.get(APARTADOS[0]) or {}).get('isbn13') or []}
    for fila in (extra.get(APARTADOS[1]) or {}).get('libros') or []:
        if isinstance(fila, dict) and fila.get('isbn'):
            apartados[str(fila['isbn'])] = f"en cuarentena: {str(fila.get('causa') or '')[:80]}"
    hoy = t.astimezone(ZoneInfo('Europe/Madrid')).date().isoformat()
    umbral, malos = huecos_novedades(listados, libros, hoy, c.get('dias', 14), c.get('minimo', 5), apartados)
    if umbral is None:
        return True, f'sin días con {c.get("minimo", 5)} o más novedades españolas en Amazon en {c.get("dias", 14)} días'
    if not malos:
        return True, f'novedades de {c.get("dias", 14)} días cubiertas (umbral {umbral:.0%} de lo de Amazon)'
    tope = c.get('max_isbn', 40)
    faltan = [f'{i} ({m})' for _, _, _, fs in malos for i, m in fs]
    texto = ('; '.join(f'{d}: {a} en Amazon, {w} en la web' for d, a, w, _ in malos)
             + f' (umbral {umbral:.0%}). Faltan: ' + ', '.join(faltan[:tope])
             + (f' y {len(faltan) - tope} más' if len(faltan) > tope else ''))
    return False, texto


# --- Avisos -------------------------------------------------------------------------------------------------------

def tema_ntfy():
    """Tema de ntfy desde el entorno o el .env de RRSS; vacío si no hay."""
    if os.environ.get('PULSO_NTFY_TOPIC') or os.environ.get('RRSS_NTFY_TOPIC'):
        return os.environ.get('PULSO_NTFY_TOPIC') or os.environ['RRSS_NTFY_TOPIC']
    env = Path(os.environ.get('PULSO_ENV_RRSS', r'C:\GIT\RRSS_DavidPorto\.env'))
    try:
        for linea in env.read_text(encoding='utf-8').splitlines():
            k, _, v = linea.partition('=')
            if k.strip() == 'RRSS_NTFY_TOPIC':
                return v.strip().strip('"\'')
    except OSError:  # .env.local ilegible = sin tema: el aviso queda solo en el registro
        return ''
    return ''


BANDEJA = Path(os.environ.get('IA_AVISOS') or Path.home() / 'ia' / 'avisos')


def ntfy(titulo, texto, prioridad='high'):
    """Aviso que David no tiene que atender: a la bandeja que revisa y arregla un trabajador (cola.ps1), no al móvil.

    24/12: llegaban unos 50 avisos al día al móvil («cron relanzado», «proceso parado»…), ninguno con algo que él pudiera
    hacer, y acabó ignorándolos todos. Al móvil solo va `ntfy_david`. Sin bandeja (Actions, otro PC), queda en el registro."""
    print(f'{titulo}: {texto}')
    if not BANDEJA.parent.is_dir():
        return True
    fila = {'fecha': dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'origen': 'pulso', 'titulo': titulo, 'texto': texto}
    try:
        BANDEJA.mkdir(exist_ok=True)
        with (BANDEJA / 'bandeja.jsonl').open('a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(fila, ensure_ascii=False) + '\n')
        return True
    except OSError as e:
        print(f'bandeja de avisos no escrita: {e}', file=sys.stderr)
        return False


def ntfy_david(titulo, texto, prioridad='high'):
    """Envía al móvil lo que solo puede hacer David (iniciar sesión, PingID, captcha); sin tema queda en el registro."""
    tema = tema_ntfy()
    if not tema:
        print('sin tema de ntfy: aviso solo en el registro', file=sys.stderr)
        return False
    req = urllib.request.Request(f'https://ntfy.sh/{tema}', data=texto.encode('utf-8'), method='POST',
                                 headers={'Title': titulo.encode('utf-8').decode('latin-1', 'replace'),
                                          'Priority': prioridad, 'Tags': 'rotating_light'})
    try:
        urllib.request.urlopen(req, timeout=20).close()  # skipcq: BAN-B310 (URL https fija de ntfy)
        return True
    except OSError as e:
        print(f'ntfy falló: {e}', file=sys.stderr)
        return False


def decidir_avisos(resultados, estado, t, silenciosos=()):
    """Qué avisar: cambios de estado y recordatorios. Devuelve (caídos, recuperados, estado nuevo)."""
    caidos, recuperados, nuevo = [], [], {}
    for nombre, (bien, texto) in resultados.items():
        prev = estado.get(nombre, {})
        if bien is None:  # no se pudo comprobar: se conserva lo anterior
            nuevo[nombre] = prev
            continue
        e = {**prev, 'bien': bien, 'texto': texto}
        if prev.get('avisado'):
            e.setdefault('ultimo_aviso', prev['avisado'])
        if not bien:
            ultimo = _fecha(prev.get('avisado'))
            ultimo_envio = _fecha(prev.get('ultimo_aviso') or prev.get('avisado'))
            repetido = ultimo_envio is not None and horas(ultimo_envio, t) < DEDUP_H
            if nombre not in silenciosos and not repetido and (prev.get('bien', True) or not ultimo or horas(ultimo, t) >= RECORDATORIO_H):
                caidos.append((nombre, texto))
                e['avisado'] = t.isoformat()
                e['ultimo_aviso'] = t.isoformat()
            e.setdefault('caido_desde', t.isoformat())
        else:
            if nombre not in silenciosos and prev.get('bien') is False:
                recuperados.append((nombre, texto))
            e.pop('avisado', None); e.pop('caido_desde', None)
        nuevo[nombre] = e
    return caidos, recuperados, nuevo


def comprobar(config, estado, t, tarea=None, exito=None, locales=None, cupo=None, actuar=False):
    """Ejecuta una comprobación de la configuración y devuelve (bien, texto)."""
    tarea, exito = tarea or tarea_info, exito or ultimo_exito  # se resuelven al llamar: los tests los sustituyen
    resultados, logs = {}, estado.get('_logs', {})
    for c in config['comprobaciones']:
        n = c['nombre']
        try:
            if 'tarea' in c:
                resultados[n] = chequear_tarea(c, t, tarea)
            elif 'patron' in c:
                bien, texto, logs[n] = chequear_log(c, t, logs.get(n, {}), tarea)
                resultados[n] = (bien, texto)
            elif 'local' in c:
                resultados[n] = chequear_local(c, t, locales)
            elif 'workflow' in c:
                resultados[n] = chequear_workflow(c, t, exito, pausa=workflow_pausado)
            elif 'relanzar_despliegue' in c:
                bien, texto, logs[n] = chequear_despliegue(c, t, logs.get(n, {}), actuar)
                resultados[n] = (bien, texto)
            elif 'relanzar_construccion' in c:
                resultados[n] = chequear_construccion(c, actuar)
            elif 'main_rojo' in c:
                resultados[n] = chequear_main_rojo(c, t)
            elif 'racha_main' in c:
                resultados[n] = chequear_racha_main(c, t)
            elif 'veredicto_main' in c:
                resultados[n] = chequear_veredicto_main(c, t)
            elif 'pr_atascada' in c:
                resultados[n] = chequear_pr_atascadas(c, t)
            elif 'pr_dirty' in c:
                bien, texto, logs[n] = chequear_pr_dirty(c, t, logs.get(n, {}))
                resultados[n] = (bien, texto)
            elif 'bugs_web' in c:
                resultados[n] = chequear_bugs_web(c, t)
            elif 'slo_ci' in c:
                bien, texto, logs[n] = chequear_slo_ci(c, t, logs.get(n, {}))
                resultados[n] = (bien, texto)
            elif 'disco' in c:
                resultados[n] = chequear_disco(c, t)
            elif 'max_mb' in c or 'max_repo_gb' in c:
                resultados[n] = chequear_tamano(c, t)
            elif 'frescura' in c:
                resultados[n] = chequear_frescura(c, t)
            elif 'carga_publicada' in c:
                bien, texto, logs[n] = chequear_carga(c, t, logs.get(n, {}), actuar, pausa=workflow_pausado)
                resultados[n] = (bien, texto)
            elif 'hueco_novedades' in c:
                resultados[n] = chequear_hueco(c, t)
            elif 'cupo_workers' in c:
                resultados[n] = chequear_cupo_workers(c, t, cupo)
        except Exception as e:  # una comprobación rota se avisa como tal, no tumba las demás
            resultados[n] = (False, f'la comprobación falló: {type(e).__name__}: {e}')
    return resultados, logs


def main(argv=None):
    """Recorre todas las comprobaciones, avisa por ntfy al cambiar de estado y hace ping a healthchecks."""
    # 23/12: la tarea de Windows escribe en cp1252 y un «→» en un texto tumbaba el pulso antes de relanzar el
    # despliegue. Ningún carácter de un mensaje puede parar las comprobaciones.
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, 'reconfigure'):
            flujo.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--sin-avisos', action='store_true', help='solo muestra el estado')
    p.add_argument('--actions', action='store_true',
                   help='solo las comprobaciones que ven GitHub (para Actions); no falla el job aunque haya avisos')
    a = p.parse_args(argv)
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if a.actions:
        config['comprobaciones'] = [c for c in config['comprobaciones'] if any(k in c for k in CLAVES_ACTIONS)]
    ruta_estado = ESTADO_DIR / 'pulso-estado.json'
    try:
        estado = json.loads(ruta_estado.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        estado = {}
    t = ahora()
    resultados, logs = comprobar(config, estado, t, actuar=not a.sin_avisos)
    for n, (bien, texto) in resultados.items():
        print(f"{'OK ' if bien else ('?? ' if bien is None else 'MAL')} {n}: {texto}")
    # Salida 1 si algo está parado: quien lo lance (o el Programador de tareas) lo ve sin leer el registro.
    mal = sum(1 for b, _ in resultados.values() if b is False)
    if a.sin_avisos:
        return int(bool(mal) and not a.actions)
    silenciosos = {c['nombre'] for c in config['comprobaciones'] if c.get('avisar') is False}
    caidos, recuperados, nuevo = decidir_avisos(
        resultados, {k: v for k, v in estado.items() if k != '_logs'}, t, silenciosos)
    if caidos:
        enviado = ntfy(f'Pulso: {len(caidos)} proceso(s) parados', '\n'.join(f'• {n}: {x}' for n, x in caidos))
        if enviado is False:  # no dar por entregado un fallo de red: reintentar en la siguiente pasada
            for nombre, _ in caidos:
                if estado.get(nombre, {}).get('ultimo_aviso'):
                    nuevo[nombre]['ultimo_aviso'] = estado[nombre]['ultimo_aviso']
                else:
                    nuevo[nombre].pop('ultimo_aviso', None)
                if estado.get(nombre, {}).get('avisado'):
                    nuevo[nombre]['avisado'] = estado[nombre]['avisado']
                else:
                    nuevo[nombre].pop('avisado', None)
    if recuperados and config.get('avisos', {}).get('recuperaciones', True):
        ntfy('Pulso: recuperado', '\n'.join(f'• {n}: {x}' for n, x in recuperados), prioridad='default')
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = ruta_estado.with_suffix('.tmp')
    tmp.write_text(json.dumps({**nuevo, '_logs': logs}, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(ruta_estado)
    url = os.environ.get('HEALTHCHECKS_PULSO_URL')
    if url and not url.startswith('https://'):  # DeepSource: urlopen también abre file:// y ftp://
        print('HEALTHCHECKS_PULSO_URL no es https://: se ignora', file=sys.stderr)
        url = None
    if url:  # dead man's switch externo: si deja de llegar, healthchecks.io avisa (PC apagado o pulso roto)
        try:
            urllib.request.urlopen(url.rstrip('/') + ('/fail' if mal else ''), timeout=20).close()  # skipcq: BAN-B310 (URL https de healthchecks.io definida por el usuario)
        except OSError as e:
            print(f'healthchecks falló: {e}', file=sys.stderr)
    return int(bool(mal) and not a.actions)


if __name__ == '__main__':
    sys.exit(main())
