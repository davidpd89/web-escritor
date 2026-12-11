#!/usr/bin/env python3
"""Autorreparación de los flujos programados (David, 09/11/2026).

Se ejecuta cada hora desde el Programador de tareas de Windows del equipo de David (no en Actions: necesita las sesiones
de los CLI). Para cada flujo vigilado mira la última ejecución en main:

1. Falla por primera vez → la relanza una vez sobre main (`gh workflow run`): lo pasajero o ya arreglado se cura solo.
   La carga del catálogo no: su publicador ya reintenta los jobs fallidos, así que relanzarla sin código nuevo en main
   repite el mismo fallo (15/11: tres relanzamientos idénticos). Se relanza solo si main cambió código; si no, se repara.
2. Vuelve a fallar → crea un worktree limpio desde origin/main, le da el registro del fallo a una IA y le pide la causa
   raíz con su prueba. Rotación: Claude (cuenta del sistema) → Claude cuenta 2 (CLAUDE_CONFIG_DIR) → Codex; si una
   responde que no le queda cuota pasa a la siguiente, y si una no deja cambios válidos también.
3. Con cambios: puerta local dirigida (los pasos que fallaron y las pruebas tocadas), commit, PR con auto-merge; la
   batería completa la corre la CI de la PR antes de entrar. Con la carga en marcha la PR se abre sin auto-merge y se
   activa en la primera pasada sin carga.
4. Cuando la PR entra en main, relanza el flujo y deja de vigilar ese fallo cuando sale verde.

Por método (11/11: dos arreglos seguidos sobre una hipótesis falsa, tres noches de textos sin publicar y nadie se enteró):
- Cada intento queda en un historial que recibe el siguiente agente: si un arreglo ya entró en main y el fallo se repite,
  se le dice que la premisa era falsa. También recibe el estado real (PR abiertas con su rama y autor, últimas
  ejecuciones, últimos commits de main): sin gh no podía verlo y adivinaba.
- Las publicaciones locales (textos, auditoría de Amazon) se vigilan igual que los workflows (scripts/estado_local.py).
- Una PR de reparación que no puede entrar (CI rojo) se cierra y cuenta como intento fallido, en vez de esperar siempre.
- Al agotar los intentos del día se abre (o se comenta) una issue y salta un aviso en el escritorio.

Excepción explícita a «no mergear de 00:00 a 06:00»: David pidió reparar y relanzar la nocturna sin esperar. Sí respeta
«no mergear durante la ingesta»: si la carga del catálogo está en marcha, la PR espera a la siguiente pasada.

Vigía de la carga (`--vigia-carga`, tarea aparte cada 15 min): solo lanza la carga si a la 01:00 UTC no ha salido. Va
aparte porque una reparación larga (hasta 3 agentes × 90 min) bloqueaba la pasada horaria y el Programador de tareas no
arranca otra instancia mientras tanto (IgnoreNew): el 15/11 la de las 00:20 duró hasta las 02:13 y nadie vigiló la carga.

Uso: python scripts/night-autorepair.py [--dry-run] [--solo FLUJO.yml] [--vigia-carga]
Tarea: scripts/night-autorepair.cmd, cada hora (schtasks /Create /TN web-escritor-autorepair /SC HOURLY /TR <ruta .cmd> /IT).
"""
from __future__ import annotations

import argparse, datetime as dt, json, os, re, shutil, subprocess, sys, time, types
from pathlib import Path

import yaml  # PyYAML, declarado en scripts/requirements.in (antes un except lo tragaba y la CI no lo tenía)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estado_local  # noqa: E402
import git_estado  # noqa: E402
import ci_checks  # noqa: E402
import gh_listas  # noqa: E402
import turno_issues  # noqa: E402

# El Programador de tareas ejecuta la copia de origin/main (ver night-autorepair.cmd); el repo vivo se indica aparte.
REPO = Path(os.environ.get('AUTOREPAIR_REPO') or Path(__file__).resolve().parents[1])
GH_REPO = 'davidpd89/web-escritor'
# Ref completa: el 05/12 una rama local llamada «origin/main» volvió ambiguo «origin/main» y tumbó cada worktree add.
MAIN_REF = 'refs/remotes/origin/main'
ESTADO_DIR = estado_local.ESTADO_DIR   # %LOCALAPPDATA%/web-escritor-autorepair
WT_BASE = Path(os.environ.get('AUTOREPAIR_WT_BASE') or REPO.parent)
VIGILADOS = (
    'reading-catalogue-sync.yml', 'atlas-directory-sync.yml', 'reading-telegram-publish.yml', 'postdeploy-deep-audit.yml',
    'radar-clock-refresh.yml', 'radar-source-monitor.yml', 'production-smoke-monitor.yml', 'broken-links.yml', 'weekly-full-audit.yml',
    'npm-supply-chain-watch.yml', 'main-contratos.yml',
)
INGESTA = 'reading-catalogue-sync.yml'
# ADR 0003: los QA no obligatorios se comprueban en main tras fusionar; sus rojos se reparan como los de VIGILADOS.
MARCA_QA_MAIN = 'ADR 0003: en la PR solo si cambia su propio test'
LOCAL = 'local:'         # flujos que corren en este equipo; su estado lo deja scripts/estado_local.py
PR_BLOQUEADA_MIN = 30    # todas las comprobaciones acabadas en rojo durante 30 min: la PR no va a entrar
PR_CADUCA_H = 4          # una PR de reparación que no entra en 4 h no va a entrar
HISTORIAL_MAX = 10
# run-name de las ejecuciones que no publican; test_night_autorepair exige que todo flujo vigilado con modo ensayo lo use.
ENSAYO = re.compile(r'Ensayo\b')
VENTANA_ENSAYOS = 15   # ejecuciones que se miran para saltar los ensayos seguidos
VENTANA_H = 36           # fallos más viejos no se tocan: otra ejecución posterior ya habrá dicho algo
MAX_INTENTOS_DIA = 3     # reparaciones con IA por flujo y día; cada una sabe qué falló en las anteriores
LIMITE = re.compile(r"usage limit|hit your limit|limit reached|rate.?limit|out of (extra )?usage|credit balance|quota|\b429\b", re.I)
# Un «arreglo» que solo apaga el síntoma no vale: se rechaza el diff y se prueba con la siguiente IA.
PROHIBIDO = re.compile(r"^\+.*(continue-on-error:\s*true|\|\|\s*true\b|@pytest\.mark\.skip|\.skip\(|test\.skip|xfail)", re.M)
TRAILER_CLAUDE = 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'
PIE_PR = '🤖 Generated with [Claude Code](https://claude.com/claude-code)'
SIN_VENTANA = 0x08000000 if os.name == 'nt' else 0


def agentes(cuenta2: Path | None = None):
    """Orden de rotación. Cada agente: (nombre, argv sin el prompt, entorno extra, trailer)."""
    cuenta2 = cuenta2 or Path.home() / '.claude-cuenta2'
    claude = ['claude', '-p', '--permission-mode', 'bypassPermissions', '--output-format', 'text', '--max-turns', '200']
    lista = [('claude', claude, {}, TRAILER_CLAUDE)]
    if cuenta2.is_dir():
        lista.append(('claude-cuenta2', claude, {'CLAUDE_CONFIG_DIR': str(cuenta2)}, TRAILER_CLAUDE))
    lista.append(('codex', ['codex', 'exec', '--dangerously-bypass-approvals-and-sandbox', '--ephemeral'], {}, ''))
    return lista


def decidir(run: dict | None, previo: dict | None, ahora: dt.datetime, intentos_hoy: int, infra: bool = False) -> str:
    """Qué hacer con la última ejecución de un flujo. Pura, para poder probarla.

    `infra`: el fallo es de GitHub (caída de Actions, ejecución sin trabajos), no del código. Eso nunca se
    «repara» con IA: se reintenta cada hora hasta que GitHub vuelva.

    Devuelve: 'nada', 'olvidar' (salió verde: se borra el estado), 'relanzar', 'reparar', 'esperar_pr', 'agotado'."""
    if not run or run.get('status') != 'completed':
        return 'nada'
    if run.get('conclusion') in ('success', 'skipped'):
        return 'olvidar' if previo else 'nada'
    if run.get('conclusion') not in ('failure', 'timed_out', 'startup_failure'):
        return 'nada'   # cancelled: alguien lo paró a propósito
    creado = dt.datetime.fromisoformat(run['createdAt'].replace('Z', '+00:00'))
    if ahora - creado > dt.timedelta(hours=VENTANA_H):
        return 'nada'
    previo = previo or {}
    if infra:
        relanzado = previo.get('relanzado')
        if relanzado and ahora - dt.datetime.fromisoformat(relanzado) < dt.timedelta(minutes=50):
            return 'nada'
        return 'relanzar'
    if previo.get('pr') and not previo.get('pr_cerrada'):
        return 'esperar_pr'
    # Se relanza con un dispatch nuevo sobre main (no `rerun`, que repite el commit viejo y volvería a fallar por
    # algo que quizá ya está arreglado). Hasta que aparece esa ejecución nueva, se espera.
    relanzado = previo.get('relanzado')
    if not relanzado:
        return 'relanzar'
    if creado <= dt.datetime.fromisoformat(relanzado):
        return 'relanzar' if ahora - dt.datetime.fromisoformat(relanzado) > dt.timedelta(hours=3) else 'nada'
    if intentos_hoy >= MAX_INTENTOS_DIA:
        return 'agotado'
    return 'reparar'


VIGIA_HORAS_UTC = range(1, 5)  # 01:00-04:59 UTC: después del cron (00:17) y del reloj externo (00:20)


def vigia_carga(dry=False, ahora=None):
    """Pide un respaldo de la carga una vez por hora entre la 01:00 y las 05:00 UTC (Fable R3-5).

    El vigía ya no decide si la carga se perdió: antes miraba solo si había alguna ejecución de hoy, y una ejecución
    cuyo job `intake` no corrió (un reloj que decidió «no cargar», un ensayo, una carga cancelada) lo dejaba callado.
    Ahora lanza `respaldo=true` y decide `scripts/ci_intake_backup.py`, el mismo criterio que los crons y el reloj
    externo: con una carga en verde esta noche, el respaldo no carga.

    Cerrojo y marca por hora compartidos con la pasada horaria (Codex/CodeRabbit en #1339): nunca dos respaldos en
    la misma hora. Los errores se registran; sin marca, el siguiente intento lo repite."""
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    if ahora.hour not in VIGIA_HORAS_UTC:
        return False
    hora = f'{ahora:%Y-%m-%dT%H}'
    marca = ESTADO_DIR / 'carga-lanzada.txt'
    cerrojo = tomar_cerrojo(ESTADO_DIR / 'lock-vigia')
    if cerrojo is None:
        return False  # el otro camino lo está comprobando ahora mismo
    try:
        if marca.exists() and marca.read_text(encoding='utf-8').strip() == hora:
            return False
        if actions_caido():
            return False
        log(f"{'[dry] ' if dry else ''}{INGESTA}: respaldo de las {ahora:%H:%M} UTC (vigía); decide ci_intake_backup.py")
        if not dry:
            sh(['gh', 'workflow', 'run', INGESTA, '--ref', 'main', '--repo', GH_REPO, '-f', 'respaldo=true'],
               check=True)
            marca.write_text(hora, encoding='utf-8')
        return True
    except Exception as exc:
        log(f"{INGESTA}: el vigía no pudo comprobar o lanzar la carga: {exc}")
        return False
    finally:
        cerrojo.close()


def sin_cuota(salida: str) -> bool:
    return bool(LIMITE.search(salida or ''))


def diff_valido(diff: str) -> tuple[bool, str]:
    if not diff.strip():
        return False, 'sin cambios'
    m = PROHIBIDO.search(diff)
    if m:
        return False, 'apaga el síntoma en vez de arreglarlo: ' + m.group(0)[:120]
    return True, ''


def es_local(flujo: str) -> bool:
    return flujo.startswith(LOCAL)


def describir(flujo: str, run: dict) -> str:
    if es_local(flujo):
        comando = ' '.join(Path(a).name if i < 3 else a for i, a in enumerate(run.get('argv') or []))
        return (f"La publicación local `{flujo.removeprefix(LOCAL)}` (corre en el equipo de David: `{comando}`; "
                f"registro en {run.get('url')})")
    return f"El flujo programado `.github/workflows/{flujo}` (ejecución {run.get('url')})"


def historial_texto(historial: list[dict] | None) -> str:
    """Lo que ya se intentó con este mismo fallo, para que el siguiente agente no repita una hipótesis falsa."""
    if not historial:
        return ''
    lineas = []
    for h in historial[-6:]:
        pr = f"PR #{h['pr']} «{h.get('titulo', '')}»" if h.get('pr') else h.get('titulo', '')
        lineas.append(f"- {h.get('fecha', '')[:16]} {h.get('agente', '?')}: {pr} → {h.get('resultado', '')}")
    aviso = ''
    if any(h.get('resultado', '').startswith('mergeada') for h in historial):
        aviso = ("\nUn arreglo anterior YA ESTÁ EN MAIN y el fallo se repitió: su hipótesis era falsa o incompleta. "
                 "No la repitas ni la refuerces. Vuelve a la premisa: contrasta el registro con el estado real de abajo "
                 "(PR abiertas, ramas, autores, commits) y busca qué otra cosa produce exactamente este error.")
    if any(h.get('resultado', '').startswith('CI rojo') for h in historial):
        aviso += "\nUn arreglo anterior no pasó el CI de su PR: el tuyo tiene que pasar también esas comprobaciones."
    return "\n\n## Intentos anteriores de este mismo fallo\n" + '\n'.join(lineas) + aviso


def prompt_reparacion(flujo: str, run: dict, registro: str, historial: list[dict] | None = None, estado: str = '') -> str:
    return f"""Eres el turno de noche del repositorio web-escritor (sitio estático de David Porto, desplegado desde main).
{describir(flujo, run)} ha fallado dos veces seguidas con el código de main (la segunda tras relanzarlo).

Últimas líneas del registro del fallo:
```
{registro}
```

{historial_texto(historial)}{estado}

Tarea: encuentra la causa raíz y arréglala de forma definitiva en este worktree (rama nueva desde origin/main).
- Arregla la clase de fallo, no el caso: si el error viene de una suposición (un prefijo de rama, un formato de dato, un
  límite de longitud), corrige la suposición para todos los casos parecidos, no solo para el que salió hoy.
- Reproduce el fallo en local y añade o ajusta una prueba en tests/ o qa/ que falle sin tu arreglo y pase con él.
- Ejecuta las comprobaciones relacionadas con lo que toques y confirma que pasan.
- Prohibido: desactivar o saltar pruebas, `continue-on-error`, `|| true`, subir umbrales para que pase, tocar secretos,
  borrar datos del catálogo para esquivar el error. Un reintento solo vale si el fallo es de red y ya hay prueba de ello.
- Si de verdad no hay arreglo en el código (caída de un servicio externo, credencial caducada), NO cambies nada y escribe
  el motivo en AUTOREPAIR_NOFIX.md.
- No hagas commit ni push: el turno de noche lo hace tras pasar la puerta local.
- Al terminar escribe AUTOREPAIR_SUMMARY.md: primera línea = título corto del commit en español; después causa, arreglo y
  comprobaciones hechas (comandos y resultado).
Responde siempre en español."""


def prompt_continuar(prompt: str, agente: str, puerta: str) -> str:
    base = prompt.split('\n\n## Intento anterior')[0]
    return base + f"""

## Intento anterior ({agente})
Su arreglo sigue en el worktree (mira `git diff`). La puerta local lo rechazó con esto:
```
{puerta[-2500:]}
```
Parte de ese arreglo: corrígelo o complétalo; no lo rehagas desde cero salvo que esté mal. Si los fallos no tienen que ver
con lo cambiado (puertos, servidores, entorno), explícalo en AUTOREPAIR_SUMMARY.md con la prueba de que también fallan en main."""


# --- efectos (gh, git, CLIs) ---------------------------------------------------------------------------------------

def matar_arbol(pid):
    """El proceso y todos sus descendientes (servidores, navegadores, Lighthouse que lanzó un agente)."""
    if os.name == 'nt':
        taskkill = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe')
        # check=False a propósito: si el árbol ya terminó, taskkill sale con 128 y no hay nada que hacer.
        subprocess.run([taskkill, '/T', '/F', '/PID', str(pid)], capture_output=True, creationflags=SIN_VENTANA, check=False)
    else:
        try:
            os.killpg(pid, 9)
        except OSError:
            pass   # el grupo ya terminó: no queda nada que matar


def sh(args, cwd=REPO, timeout=600, env=None, check=False, entrada=None):
    """subprocess.run con plazo que mata el árbol entero al agotarse.

    15/11: un agente agotó sus 90 min y `subprocess.run` mató solo al hijo directo; sus nietos (Lighthouse, servidor)
    siguieron vivos 10 h y, con las tuberías abiertas, la espera de la salida podía no acabar nunca: la pasada horaria
    se quedaba colgada y el Programador de tareas no arrancaba otra (IgnoreNew)."""
    p = subprocess.Popen(args, cwd=str(cwd), stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                         env={**os.environ, **(env or {})}, creationflags=SIN_VENTANA,
                         start_new_session=os.name != 'nt')
    try:
        out, err = p.communicate(entrada, timeout=timeout)
    except subprocess.TimeoutExpired:
        matar_arbol(p.pid)
        try:
            p.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            log(f"{args[0]}: tras matar el árbol las tuberías siguen abiertas; se abandonan")   # nada más que hacer
        raise
    r = subprocess.CompletedProcess(args, p.returncode, out, err)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(map(str, args[:4]))}… → {r.returncode}: {(r.stderr or r.stdout)[-400:]}")
    return r


def exe(nombre):
    return shutil.which(nombre + '.cmd') or shutil.which(nombre) or nombre


def gh_json(*args):
    # `gh api` no admite --repo («unknown flag»): ahí el repo va en la ruta (repos/{GH_REPO}/…).
    r = sh(['gh', *args] + ([] if args[0] == 'api' else ['--repo', GH_REPO]), check=True)
    return json.loads(r.stdout or 'null')


def flujos_locales(carpeta: Path | None = None) -> list[str]:
    carpeta = carpeta or estado_local.LOCALES
    return sorted(LOCAL + p.stem for p in carpeta.glob('*.json')) if carpeta.is_dir() else []


def flujos_qa_main() -> list[str]:
    """Workflows con la marca del ADR 0003 en origin/main (lo ya fusionado, no la rama local)."""
    r = sh(['git', 'grep', '-l', '-F', MARCA_QA_MAIN, MAIN_REF, '--', '.github/workflows/'])
    return sorted({linea.rsplit('/', 1)[-1] for linea in r.stdout.splitlines() if linea.endswith('.yml')} - set(VIGILADOS))


def ultima_ejecucion(flujo):
    """Última ejecución real del flujo en main. Los ensayos (run-name «Ensayo…»: dry_run, ASIN de prueba) no dicen
    nada del estado: uno verde tras un fallo hacía «olvidar» ese fallo y la carga se quedaba sin reparar (GPT, 05/12)."""
    if es_local(flujo):
        return estado_local.leer(flujo.removeprefix(LOCAL))
    runs = gh_listas.ultimas(gh_json, 'run', 'list', '--workflow', flujo, '--branch', 'main',
                            '--json', 'databaseId,status,conclusion,attempt,url,createdAt,event,headSha,displayTitle',
                            n=VENTANA_ENSAYOS)
    return next((r for r in runs if not es_ensayo(r)), None)


def es_ensayo(run: dict) -> bool:
    return bool(ENSAYO.match(run.get('displayTitle') or ''))


def actions_caido():
    """Descripción de la incidencia si GitHub Actions no está operativo; None si va bien o no se puede saber."""
    import urllib.request
    try:
        with urllib.request.urlopen('https://www.githubstatus.com/api/v2/summary.json', timeout=20) as r:  # skipcq: BAN-B310 (URL fija https)
            datos = json.load(r)
    except Exception:
        return None
    for c in datos.get('components', []):
        if c.get('name') == 'Actions' and c.get('status') not in ('operational', None):
            return c['status']
    return None


def id_ejecucion(run_id) -> str:
    """El id de una ejecución como texto solo de dígitos: viene del estado local y de registros, así que nada más
    llega a `gh` (Sonar S6350; `int()` no le basta como saneado). ValueError si no lo es."""
    valido = re.fullmatch(r'\d{1,20}', str(run_id))
    if not valido:
        raise ValueError(f'id de ejecución no válido: {run_id!r}')
    return valido.group()


def fallo_de_infraestructura(run_id) -> bool:
    """Una ejecución fallida sin trabajos, o cuyos trabajos fallaron sin llegar a ejecutar ningún paso, es GitHub
    (caída, «workflow file issue» durante incidencias, runner perdido), no el código."""
    try:
        jobs = gh_json('run', 'view', id_ejecucion(run_id), '--json', 'jobs')['jobs']
    except Exception:
        return False
    fallidos = [j for j in jobs if j.get('conclusion') in ('failure', 'timed_out', 'startup_failure', None)]
    if not jobs:
        return True
    return bool(fallidos) and all(not any(s.get('conclusion') == 'failure' for s in j.get('steps', [])) for j in fallidos)


def ingesta_en_marcha():
    # Por estado y completa: una carga en curso más antigua que las 3 últimas también cuenta. Los estados van en el
    # orden en que avanza una ejecución (requested -> ... -> in_progress): una que avanza entre dos consultas aparece
    # en la siguiente. Un único listado sin --status no sirve: las completadas llenan cualquier tope.
    return any(gh_listas.lista(gh_json, 'run', 'list', '--workflow', INGESTA, '--status', estado, '--json', 'status', tope=50)
               for estado in ESTADOS_EN_MARCHA)


ESTADOS_EN_MARCHA = ('requested', 'pending', 'waiting', 'queued', 'in_progress')


CODIGO_CI = ('qa/', 'tests/', 'scripts/', '.github/', 'package.json', 'package-lock.json')
RAMA_DATOS = re.compile(r'automation/reading-catalogue-[\w-]+')


def main_cambio_codigo(sha) -> list[str] | None:
    """Código (pruebas, scripts, workflows) que main tiene y `sha` no: si no hay, relanzar repite el mismo resultado.

    None si no se puede saber (API caída, SHA borrado por un force-push): entonces se relanza, como antes. Solo se
    repara sin relanzar cuando la comparación confirma que main no trae código nuevo."""
    if not re.fullmatch(r'[0-9a-f]{7,40}', sha or ''):   # viene del estado local: solo un SHA llega a `gh api`
        log(f"SHA no válido ({sha!r}); se relanza")
        return None
    sha = re.fullmatch(r'[0-9a-f]{7,40}', sha).group()
    return codigo_nuevo_en_main(sha)


def codigo_nuevo_en_main(sha, base=MAIN_REF, repo=None) -> list[str] | None:
    """`git diff --name-only sha...base` en local, filtrado a CODIGO_CI.

    No la API de compare: devuelve como mucho 300 ficheros de toda la comparación y, tras una fusión de datos con
    miles de HTML, el código quedaba fuera de la lista (Fable C2, ronda 3). None si git no puede compararlos."""
    repo = repo or REPO
    # MAIN_REF es la ref completa (refs/remotes/origin/main): con solo `origin/` se saltaba el fetch (Codex, #1845).
    remota = re.sub(r'^(refs/remotes/)?origin/', '', base) if re.match(r'^(refs/remotes/)?origin/', base) else None
    if remota:
        sh(['git', 'fetch', '-q', 'origin', f'+refs/heads/{remota}:refs/remotes/origin/{remota}'], cwd=repo, timeout=300)
        sh(['git', 'fetch', '-q', 'origin', sha], cwd=repo, timeout=300)   # un SHA de rama de datos puede no estar
    r = sh(['git', 'diff', '-z', '--no-renames', '--name-only', f'{sha}...{base}', '--', *CODIGO_CI], cwd=repo,
           timeout=300)
    if r.returncode != 0:
        log(f"no pude comparar {sha[:9]} con {base}; se relanza")
        return None
    return git_estado.partir(r.stdout or '')


# Sin «.» en la clase: «[\w.-]+\.yml» retrocedía de forma superlineal (Sonar #1339).
RE_QA_HIJO = re.compile(r'\b([\w-]+\.yml) failed \((\d+)\)')


def registro_qa_hijo(texto, lineas=150, total=27000) -> str:
    """Un orquestador (la carga, la auditoría nocturna) solo dice «<workflow>.yml failed (ID)»: el fallo real está en
    esa ejecución. `total` se reparte entre las hijas para que el recorte del prompt no se coma las primeras."""
    hijas = list(dict.fromkeys(RE_QA_HIJO.findall(texto)))
    partes = []
    for flujo, run_id in hijas:
        hijo = registro_fallo(run_id, lineas)[-(total // len(hijas) - 100):]
        partes.append(f"\n--- fallo en {flujo} (ejecución hija {run_id}) ---\n{hijo}")
    return ''.join(partes)


def registro_fallo(run_id, lineas=250, run=None):
    if run is not None and 'registro' in run:   # publicación local: la cola de su publish.log y la traza
        return '\n'.join(l for l in run['registro'].splitlines() if l.strip())[-24000:]
    r = sh(['gh', 'run', 'view', id_ejecucion(run_id), '--log-failed', '--repo', GH_REPO], timeout=300)
    texto = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout or r.stderr or '')
    # Fuera fechas y ruido de setup: lo que importa está al final.
    utiles = [re.sub(r'^\S+\t\S+\t\S+Z ', '', l) for l in texto.splitlines() if l.strip()]
    return '\n'.join(utiles[-lineas:])[-24000:]


def log(msg):
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    linea = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(linea, flush=True)
    with (ESTADO_DIR / 'autorepair.log').open('a', encoding='utf-8') as f:
        f.write(linea + '\n')


def cargar_estado():
    try:
        return json.loads((ESTADO_DIR / 'state.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def guardar_estado(estado):
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO_DIR / 'state.json.tmp'
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(ESTADO_DIR / 'state.json')


def ident(texto) -> str:
    """Apto para nombre de rama y carpeta: los flujos locales llevan «:» y su id es una fecha ISO."""
    return re.sub(r'[^A-Za-z0-9._-]+', '-', str(texto)).strip('-')


def preparar_worktree(flujo, run_id):
    rama = f"autorepair/{ident(flujo.removesuffix('.yml'))}-{ident(run_id)}"
    wt = WT_BASE / f"wt-autorepair-{ident(run_id)}"
    sh(['git', 'fetch', '-q', 'origin', 'main'], check=True, timeout=300)
    quitar_worktree(wt)
    if wt.exists():   # algo la sigue teniendo abierta: otra ruta antes que perder la reparación
        wt = wt.with_name(f'{wt.name}-{int(time.time())}')
    sh(['git', 'branch', '-D', rama])
    sh(['git', 'worktree', 'add', '-q', '-b', rama, str(wt), MAIN_REF], check=True, timeout=600)
    nm = REPO / 'node_modules'
    if nm.is_dir() and not (wt / 'node_modules').exists():
        sh(['cmd', '/c', 'mklink', '/J', str(wt / 'node_modules'), str(nm)] if os.name == 'nt' else ['ln', '-s', str(nm), str(wt / 'node_modules')])
    return wt, rama


def quitar_worktree(wt):
    """Deja la ruta libre para `git worktree add`, quede como quede la pasada anterior.

    10/11: un `worktree remove` a medias (ficheros abiertos al cortar la pasada) dejó la carpeta con solo el enlace a
    node_modules y sin registro en git; `remove` ya no la reconocía y atlas falló cada hora con «already exists».
    """
    matar_procesos_en(wt)
    nm = wt / 'node_modules'
    if os.path.lexists(nm):
        # Primero el enlace, sin seguirlo: borrar su contenido sería borrar el node_modules del repo vivo.
        if os.name == 'nt':
            sh(['cmd', '/c', 'rmdir', str(nm)])
        else:
            nm.unlink()
    sh(['git', 'worktree', 'remove', '--force', str(wt)])
    sh(['git', 'worktree', 'prune'])
    if wt.exists() and not os.path.lexists(nm):
        shutil.rmtree(wt, ignore_errors=True)
    sh(['git', 'worktree', 'prune'])


def patron_worktree(wt) -> str:
    """La ruta del worktree seguida de separador, comilla, espacio o fin (Fable C5).

    Con `Contains` a pelo, `…-123` casaba también con `…-1234` y la limpieza mataba los procesos del otro árbol.
    Expresión válida igual en Python y en .NET (`-match`, sin distinguir mayúsculas como las rutas de Windows)."""
    return re.escape(str(wt)) + r'(?=[\\/"\'\s]|$)'


def matar_procesos_en(wt):
    """Procesos que siguen vivos con el worktree en su línea de órdenes: impiden borrarlo y gastan la máquina."""
    if os.name != 'nt':
        return
    patron = patron_worktree(wt).replace("'", "''")
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match '" + patron + "' "
          "-and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
    try:
        sh(['powershell', '-NoProfile', '-Command', ps], timeout=120)
    except subprocess.TimeoutExpired:
        pass   # sh ya mató el árbol de PowerShell; quitar_worktree sigue con lo que pueda borrar


def limpiar_worktree(wt):
    quitar_worktree(wt)


def deshacer(wt):
    # reset --hard vacía también el índice: un fichero que el agente dejó en stage no sobrevive al descarte.
    sh(['git', 'reset', '-q', '--hard', 'HEAD'], cwd=wt)
    sh(['git', 'clean', '-fdq', '-e', 'node_modules'], cwd=wt)


def pasos_fallidos(registro):
    """Los comandos que fallaron en el workflow, para que la puerta los repita sobre el arreglo.

    Reconoce el `CalledProcessError: Command '(python, scripts/x.py, …)'` de los scripts de carga y los
    `FAIL: test_x (test_modulo.Clase.test_x)` de unittest."""
    pasos = []
    for m in re.finditer(r"Command '\('[^']*python[^']*', ((?:'[^']*'(?:, )?)+)\)'", registro):
        args = re.findall(r"'([^']*)'", m.group(1))
        if args and re.fullmatch(r'scripts/[\w.-]+\.py', args[0]):
            pasos.append('python ' + ' '.join(args))
    for modulo in re.findall(r'^.*?(?:FAIL|ERROR): \w+ \((test_\w+)\.', registro, re.M):
        pasos.append(f'python -m unittest discover -s tests -p {modulo}.py')
    return list(dict.fromkeys(pasos))


def dejar_como_el_indice(wt):
    """Los pasos de la puerta construyen (`build-public-dist`, `build-reading-pinterest-rss --assign`) y escriben en el
    árbol. El arreglo del agente está en el índice (`git add -A` antes de la puerta): se vuelve a él, para que lo escrito
    por la puerta no acabe en el commit ni en el diff del siguiente agente."""
    sh(['git', 'checkout', '-q', '--', '.'], cwd=wt)
    sh(['git', 'clean', '-fdq', '--', '.', ':!node_modules'], cwd=wt)


ORDEN_CI = re.compile(r'((?:\w+=[^\s\'"]+ )*)(python3?|node) ((?:qa|tests|scripts)/[\w./-]+(?: [^|&;<>`$()\'"]*)?)')


def pasos_del_workflow(wt, fichero, nombres) -> list[str]:
    """Las órdenes de los pasos `nombres` de `.github/workflows/<fichero>` del worktree (con el arreglo aplicado).

    Solo órdenes simples `[VAR=v ...] python|node qa|tests|scripts/...`: tuberías, redirecciones o sustituciones no se
    repiten aquí (las decide la CI de la PR). El env sin expresiones `${{ }}` del workflow, trabajo y paso va delante."""
    try:
        wf = yaml.safe_load((wt / '.github/workflows' / fichero).read_text(encoding='utf-8')) or {}
    except (OSError, yaml.YAMLError) as exc:  # fichero ilegible o YAML roto: decide la CI de la PR
        log(f"puerta: no pude leer el workflow {fichero} ({exc})")
        return []
    pasos = []
    for job in (wf.get('jobs') or {}).values():
        for paso in (job or {}).get('steps') or []:
            run = (paso or {}).get('run')
            if run and (paso.get('name') or 'Run ' + run.strip().splitlines()[0]) in nombres:
                pasos += ordenes_del_paso(run, {**(wf.get('env') or {}), **(job.get('env') or {}), **(paso.get('env') or {})})
    return pasos


def _texto_env(valor) -> str:
    return str(valor).lower() if isinstance(valor, bool) else str(valor)


def ordenes_del_paso(run: str, env: dict) -> list[str]:
    """Las órdenes simples de un `run:` con el env literal delante (sin `${{ }}` ni valores con espacios o comillas)."""
    prefijo = ''.join(f'{k}={_texto_env(v)} ' for k, v in env.items()
                      if '${{' not in _texto_env(v) and re.fullmatch(r'[^\s\'"]+', _texto_env(v)))
    ordenes = []
    for linea in re.sub(r'\\\n\s*', ' ', run).splitlines():
        m = ORDEN_CI.fullmatch(linea.strip())
        if m:
            ordenes.append(f"{prefijo}{m.group(1)}{'python' if m.group(2).startswith('python') else 'node'} {m.group(3).strip()}")
    return ordenes


def pasos_de_las_ejecuciones(flujo, run, registro, wt) -> list[str]:
    """Las órdenes de los pasos que fallaron, por los metadatos de la ejecución (trabajos y pasos con conclusión
    «failure») y el YAML del workflow, no por el texto del registro.

    15/11 (Codex en #1339): el registro solo dejaba ver `CalledProcessError` de scripts y `FAIL:` de unittest; los pasos
    de navegador (`node qa/...`) que tumbaron la carga nunca llegaban a la puerta y un arreglo sin verificar pasaba.
    Un orquestador (la carga, la auditoría nocturna) publica «<workflow>.yml failed (<id>)» de cada ejecución hija
    que falló: se siguen también esas. Los flujos locales no tienen metadatos: ahí sigue el registro."""
    if es_local(flujo):
        return pasos_fallidos(registro)
    ejecuciones = [(flujo, run['databaseId']), *dict.fromkeys(RE_QA_HIJO.findall(registro))]
    pasos = []
    for fichero, run_id in ejecuciones:
        try:
            jobs = gh_json('run', 'view', id_ejecucion(run_id), '--json', 'jobs')['jobs']
        except Exception as exc:
            log(f"puerta: sin metadatos de {fichero} ({run_id}): {exc}")
            continue
        nombres = {s.get('name') for j in jobs for s in j.get('steps') or [] if s.get('conclusion') == 'failure'}
        pasos += pasos_del_workflow(wt, fichero, nombres)
    return list(dict.fromkeys(pasos)) or pasos_fallidos(registro)


def paso_de_prueba(wt, fichero) -> str:
    """unittest descubre todas las clases del módulo; ejecutarlo directo salta las definidas tras `unittest.main()`."""
    try:
        usa_unittest = 'unittest' in (wt / fichero).read_text(encoding='utf-8', errors='replace')
    except OSError:
        usa_unittest = False
    if usa_unittest and fichero.count('/') == 1:
        return f'python -m unittest discover -s tests -p {fichero.split("/")[1]}'
    return f'python {fichero}'


def pasos_de_la_puerta(wt, registro='', pasos_ci=None):
    """Los pasos que fallaron en la CI (por metadatos si los hay) más las pruebas de tests/ que el arreglo crea o cambia."""
    pasos = list(pasos_ci) if pasos_ci is not None else pasos_fallidos(registro)
    cambiados = git_estado.partir(sh(['git', 'diff', '-z', '--no-renames', '--cached', '--name-only'], cwd=wt).stdout or '')
    pasos += [paso_de_prueba(wt, f) for f in cambiados
              if re.fullmatch(r'tests/test[-_][\w.-]*\.py', f) and (wt / f).exists()]
    return list(dict.fromkeys(pasos))


ENTORNO_VETADO = {'PATH', 'PATHEXT', 'COMSPEC', 'NODE_OPTIONS', 'NODE_PATH', 'PYTHONPATH', 'PYTHONHOME',
                  'PYTHONSTARTUP', 'PYTHONINSPECT'}


def entorno_vetado(clave) -> bool:
    """Variables que cambian qué código carga el intérprete (Fable C6): una orden que las fija no se ejecuta en local."""
    clave = clave.upper()
    return clave in ENTORNO_VETADO or clave.startswith(('LD_', 'DYLD_'))


def preparar_orden(paso):
    """`VAR=v python x.py a` → (argv, env): sin shell, el prefijo de entorno del YAML va al entorno del proceso.

    Con una variable vetada devuelve argv vacío: `orden_segura` la rechaza y la puerta la deja a la CI."""
    args, env = paso.split(), {}
    while args and re.fullmatch(r'\w+=\S*', args[0]):
        clave, valor = args.pop(0).split('=', 1)
        if entorno_vetado(clave):
            return [], {}
        env[clave] = valor
    if args and args[0] == 'python':
        args[0] = sys.executable
    elif args and args[0] == 'node':
        args[0] = exe('node')
    return args, env


ARG_SEGURO = re.compile(r'[\w./=:,-]+')


def orden_segura(args, wt) -> bool:
    """Solo se ejecutan órdenes con intérprete fijo y un script versionado del propio repo (Sonar S6350).

    Las órdenes salen del YAML del worktree: aunque sea del repo, no se lanza nada que no sea `python|node` sobre un
    fichero de qa/, tests/ o scripts/ que git conoce, ni `python -m unittest`, ni argumentos con caracteres raros."""
    if len(args) < 2 or args[0] not in (sys.executable, exe('node')):
        return False
    if not all(ARG_SEGURO.fullmatch(a) for a in args[1:]):
        return False
    if args[1] == '-m':
        return args[0] == sys.executable and args[2:3] == ['unittest']
    if not re.fullmatch(r'(?:qa|tests|scripts)/[\w./-]+', args[1]) or '..' in args[1]:
        return False
    # cat-file sobre el índice (`:ruta`, como ls-files) y no ls-files: el trinquete de tests/test_arbol_publicado.py prohíbe listar el árbol a pelo.
    return sh(['git', 'cat-file', '-e', f':{args[1]}'], cwd=wt).returncode == 0


def servidor_listo(servidor, puerto=4173, plazo=20.0) -> bool:
    """True cuando el servidor que acabamos de lanzar acepta conexiones; False si muere o no responde a tiempo."""
    import socket
    limite = time.monotonic() + plazo
    while time.monotonic() < limite:
        if servidor.poll() is not None:
            return False
        try:
            with socket.create_connection(('127.0.0.1', puerto), timeout=1):
                pass
            # Con el puerto ya ocupado responde otro servidor (otro árbol) y el nuestro muere al poco: se comprueba.
            time.sleep(0.5)
            return servidor.poll() is None
        except OSError:
            time.sleep(0.3)
    return False


def puerta_local(wt, registro='', pasos_ci=None):
    """Puerta dirigida: solo lo que falló y lo tocado; la batería completa la corre la CI de la PR antes del auto-merge.

    15/11: la puerta anterior (`local-ci.py --baseline`, toda la batería por impacto) rechazó cada arreglo de la noche por
    fallos ajenos al cambio y al entorno («83 ya fallaban en main», un píxel de la portada en móvil): ninguna reparación
    llegó a PR y todo lo arregló una persona. local-ci dejó de mantenerse el 14/11.
    Las pruebas de navegador de la CI sirven el sitio en 127.0.0.1:4173: si hay alguna, se levanta aquí igual."""
    salida, fallos, hechos = [], [], 0
    pasos = pasos_de_la_puerta(wt, registro, pasos_ci)
    total = len(pasos)
    servidor = None
    if any(preparar_orden(p)[0][:1] == [exe('node')] for p in pasos):
        servidor = subprocess.Popen([sys.executable, '-m', 'http.server', '4173', '--bind', '127.0.0.1'], cwd=str(wt),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SIN_VENTANA,
                                    start_new_session=os.name != 'nt')
        if not servidor_listo(servidor):
            # Puerto ocupado o arranque fallido: las pruebas de navegador fallarían por el entorno, no por el arreglo.
            log("puerta: el servidor 127.0.0.1:4173 no arrancó; los pasos de navegador los decide la CI de la PR")
            matar_arbol(servidor.pid)
            servidor = None
            pasos = [p for p in pasos if preparar_orden(p)[0][:1] != [exe('node')]]
    try:
        for paso in pasos:
            args, env = preparar_orden(paso)
            if not orden_segura(args, wt):
                salida.append(f'omitido (orden no permitida, la decide la CI de la PR): {paso}')
                continue
            hechos += 1
            try:
                r = sh(args, cwd=wt, timeout=30 * 60, env=env)
                codigo, texto = r.returncode, (r.stdout or '') + (r.stderr or '')
            except subprocess.TimeoutExpired:
                codigo, texto = 124, 'agotó 30 min'
            if codigo:
                fallos.append(paso)
                salida.append(f'## {paso}  (código {codigo})\n' + '\n'.join(texto.strip().splitlines()[-40:]))
            else:
                salida.append(f'ok {paso}')
    finally:
        if servidor is not None:
            matar_arbol(servidor.pid)
    dejar_como_el_indice(wt)
    if not salida:
        salida.append('sin pasos locales que repetir: decide la CI de la PR')
    # La última línea sobrevive al recorte de 3000 caracteres: de ella sale el «Comprobado» de la PR (Fable C4).
    texto = '\n'.join(salida + [f'{hechos} ejecutados, {total - hechos} omitidos, {len(fallos)} fallos'])
    guardar_puerta(wt, texto)
    return not fallos, texto[-3000:]


def guardar_puerta(wt, salida, conservar=30):
    """La salida entera de cada puerta, con el detalle de cada fallo: el log solo lleva un resumen de 3000 caracteres.

    10/11: tres arreglos rechazados con 81–91 «ya fallaban en main» y nada que permitiera saber por qué."""
    carpeta = ESTADO_DIR / 'puertas'
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{dt.datetime.now():%Y%m%dT%H%M%S}-{wt.name}.log").write_text(salida, encoding='utf-8')
    for viejo in sorted(carpeta.glob('*.log'))[:-conservar]:
        viejo.unlink(missing_ok=True)


def veredicto_puerta(codigo, salida, pasos=()):
    """Decide por el código de salida de local-ci, no por el texto: 0 pasa, 1 (fallos nuevos) no pasa.

    2 = algo agotó el tiempo y quedó sin verificar: pasa solo si no es uno de los pasos que fallaron en el workflow
    (esos tienen que verificarse aquí); el resto lo corre el CI obligatorio de GitHub antes del merge.
    """
    lentos = re.findall(r'sin verificar \(agotó [^)]*\): (.+)', salida)
    pasa = codigo == 0 or (codigo == 2 and not any(p in l or l in p for p in pasos for l in lentos))
    # Lo útil son las secciones «## comando» de cada fallo nuevo y el recuento final; la cola cruda las cortaba.
    fallos = re.findall(r'^## .*\n.*', salida, re.M)
    resumen = '\n'.join(fallos + [f'sin verificar: {l}' for l in lentos] + salida.strip().splitlines()[-1:])
    return pasa, resumen[-3000:]


def instantanea(flujo) -> str:
    """Estado real que el agente no puede consultar (va sin credenciales de gh): lo pone el turno de noche en el prompt.

    11/11: dos agentes «arreglaron» el reconocimiento de la propuesta del bot cuando lo que bloqueaba la carga era otra
    PR abierta (la de Amazon, con el mismo prefijo de rama). Con la lista de PR abiertas delante se veía a la primera."""
    partes = []
    try:
        prs = gh_listas.lista(gh_json, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName,author,createdAt,title')
        partes.append('PR abiertas (número, rama, autor, creada, título):\n' + ('\n'.join(
            f"#{p['number']} {p['headRefName']} {(p.get('author') or {}).get('login', '?')} {p['createdAt'][:16]} {p['title'][:90]}"
            for p in prs) or '(ninguna)'))
    except Exception as exc:
        partes.append(f'PR abiertas: no disponibles ({exc})')
    if not es_local(flujo):
        try:
            runs = gh_listas.ultimas(gh_json, 'run', 'list', '--workflow', flujo,
                                   '--json', 'createdAt,event,headBranch,headSha,status,conclusion', n=8)
            partes.append(f'Últimas ejecuciones de {flujo} (fecha, evento, rama, commit, resultado):\n' + '\n'.join(
                f"{r['createdAt'][:16]} {r['event']} {r['headBranch']} {r['headSha'][:10]} {r['conclusion'] or r['status']}"
                for r in runs))
        except Exception as exc:
            partes.append(f'Ejecuciones: no disponibles ({exc})')
    try:
        commits = sh(['git', 'log', '--format=%h %ad %s', '--date=format:%m-%d %H:%M', '-15', MAIN_REF]).stdout.strip()
    except Exception:
        commits = ''
    partes.append('Últimos commits de main:\n' + (commits or '(no disponibles)'))
    return ("\n\n## Estado real ahora (lo consulta el turno de noche; tú no tienes gh)\n```\n"
            + '\n\n'.join(partes)[-8000:] + "\n```")


def rama_de_datos(wt, rama, flujo) -> str:
    """El agente va sin credenciales: el orquestador le deja la rama de datos para reproducir con el catálogo real."""
    try:
        r = sh(['git', 'fetch', '-q', 'origin', f'{rama}:refs/remotes/origin/{rama}'], cwd=wt, timeout=600)
    except subprocess.TimeoutExpired:
        log(f"{flujo}: no pude traer {rama} (agotó 10 min); el agente reproduce con los datos de main")
        return ''
    if r.returncode:
        log(f"{flujo}: no pude traer {rama} ({(r.stderr or '').strip()[-200:]}); el agente reproduce con los datos de main")
        return ''
    return (f"\n\nLa rama de datos que falló está en `origin/{rama}`. Para reproducir con el catálogo real: "
            f"`git worktree add --detach ../datos-repro origin/{rama}`, copia ahí qa/ y tests/ de tu worktree, "
            "sirve con `python -m http.server 4173 --bind 127.0.0.1` y ejecuta la prueba que falló; "
            "al acabar para el servidor y borra ese worktree.")


def reparar(flujo, run, dry, historial=None, auto=True):  # skipcq: PY-R1000 (orden P2-1: refactor pendiente)
    completo = registro_fallo(run['databaseId'], run=run if es_local(flujo) else None)
    completo += registro_qa_hijo(completo)
    # Rama de datos y ejecuciones hijas se buscan en el registro entero; solo el prompt lleva el recorte (CodeRabbit #1339).
    registro = completo[-30000:]
    if dry:
        log(f"[dry] {flujo}: repararía con {[a[0] for a in agentes()]}; registro {len(registro)} caracteres; "
            f"{len(historial or [])} intentos anteriores")
        return None
    wt, rama = preparar_worktree(flujo, run['databaseId'])
    prompt = prompt_reparacion(flujo, run, registro, historial, instantanea(flujo))
    datos = list(dict.fromkeys(RAMA_DATOS.findall(completo)))
    try:
        if datos:
            prompt += rama_de_datos(wt, datos[-1], flujo)
        for nombre, argv, env, trailer in agentes():
            log(f"{flujo}: probando {nombre}")
            args = [exe(argv[0]), *argv[1:]] + (['-C', str(wt), '-'] if nombre == 'codex' else [])
            try:
                r = sh(args, cwd=wt, timeout=90 * 60, env={**sin_escritura(ESTADO_DIR / 'gh-sin-credenciales'), **env},
                       entrada=prompt)
                salida = (r.stdout or '') + (r.stderr or '')
            except subprocess.TimeoutExpired:
                log(f"{flujo}: {nombre} superó 90 min"); deshacer(wt); continue
            if sin_cuota(salida) and r.returncode:
                log(f"{flujo}: {nombre} sin cuota → siguiente"); deshacer(wt); continue
            if (wt / 'AUTOREPAIR_NOFIX.md').exists():
                motivo = (wt / 'AUTOREPAIR_NOFIX.md').read_text(encoding='utf-8', errors='replace')[:1500]
                log(f"{flujo}: {nombre} dice que no hay arreglo en código: {motivo[:300]!r}")
                return {'sin_arreglo': motivo, 'agente': nombre}
            resumen_f = wt / 'AUTOREPAIR_SUMMARY.md'
            resumen = resumen_f.read_text(encoding='utf-8', errors='replace').strip() if resumen_f.exists() else ''
            resumen_f.unlink(missing_ok=True)
            sh(['git', 'add', '-A', '--', '.', ':!node_modules'], cwd=wt)
            diff = sh(['git', 'diff', '--cached'], cwd=wt).stdout
            ok, motivo = diff_valido(diff)
            if not ok:
                log(f"{flujo}: {nombre} rechazado ({motivo})"); sh(['git', 'reset', '-q'], cwd=wt); deshacer(wt); continue
            # Tras cada arreglo: si el agente cambió el comando de un paso en el YAML, la puerta corre el nuevo.
            pasos_ci = pasos_de_las_ejecuciones(flujo, run, completo, wt)
            pasa, salida_puerta = puerta_local(wt, registro, pasos_ci)
            if not pasa:
                # No se tira el arreglo: el siguiente agente parte de él y de lo que dijo la puerta (10/11: tres
                # arreglos correctos rehechos desde cero, uno tras otro).
                log(f"{flujo}: {nombre} no pasa la puerta local:\n{salida_puerta[-1500:]}"); sh(['git', 'reset', '-q'], cwd=wt)
                prompt = prompt_continuar(prompt, nombre, salida_puerta); continue
            if (otra := pr_que_ya_lo_arregla(diff)):
                log(f"{flujo}: el arreglo de {nombre} ya está en la PR abierta #{otra}; no abro otra y espero a esa")
                return {'pr': otra, 'agente': nombre, 'titulo': f'ya lo arregla #{otra}', 'duplicada': True}
            return publicar_arreglo(flujo, run, wt, rama, nombre, resumen, trailer, auto, salida_puerta)
        log(f"{flujo}: ninguna IA dejó un arreglo válido")
        return {'fallido': True}
    finally:
        limpiar_worktree(wt)


COMENTARIO = ('#', '//', '/*', '<!--')


def lineas_de_codigo(diff: str) -> dict[str, set[str]]:
    """Líneas añadidas por fichero, recortadas, sin vacías ni comentarios: lo que de verdad cambia la conducta."""
    por_fichero: dict[str, set[str]] = {}
    actual = None
    for linea in diff.splitlines():
        if linea.startswith('+++ '):
            ruta = linea[4:].strip()
            actual = None if ruta == '/dev/null' else ruta.removeprefix('b/')
            continue
        if actual is None or not linea.startswith('+') or linea.startswith('+++'):
            continue
        texto = linea[1:].strip()
        if texto and not texto.startswith(COMENTARIO):
            por_fichero.setdefault(actual, set()).add(texto)
    return por_fichero


def es_duplicado(propio: dict[str, set[str]], otro: dict[str, set[str]]) -> bool:
    """Otro diff ya contiene este arreglo: toca todos sus ficheros y trae al menos la mitad de sus líneas de código.

    10/12: la autorreparación abrió #2058 con la misma línea que #2050 (abierta, de otra sesión), y la noche anterior
    cuatro PR en 30 min repetían arreglos de #2049 y #2054. El agente ve la lista de PR abiertas en el prompt, pero
    no sus diffs: el candado tiene que ser determinista y estar al publicar."""
    if not propio or not set(propio) <= set(otro):
        return False
    lineas = [(f, t) for f, ts in propio.items() for t in ts]
    comunes = sum(1 for f, t in lineas if t in otro[f])
    return comunes * 2 >= len(lineas)


def pr_que_ya_lo_arregla(diff: str) -> int | None:
    """Número de una PR abierta (de quien sea) que ya trae este arreglo, o None. Si gh falla, no bloquea: publica."""
    propio = lineas_de_codigo(diff)
    if not propio:
        return None
    try:
        prs = gh_listas.lista(gh_json, 'pr', 'list', '--repo', GH_REPO, '--state', 'open', '--json', 'number,files')
    except Exception as exc:
        log(f"candado de duplicadas: no pude listar las PR abiertas ({exc}); se publica")
        return None
    for pr in prs:
        if not set(propio) <= {f.get('path') for f in pr.get('files') or []}:
            continue
        r = sh(['gh', 'pr', 'diff', str(pr['number']), '--repo', GH_REPO])
        if r.returncode == 0 and es_duplicado(propio, lineas_de_codigo(r.stdout)):
            return pr['number']
    return None


def linea_comprobado(puerta: str) -> str:
    """Lo que la puerta hizo de verdad (Fable C4): sin pasos ejecutados no se dice «en verde»."""
    m = re.search(r'(\d+) ejecutados, (\d+) omitidos, (\d+) fallos\s*$', puerta or '')
    if not m or m.group(1) == '0':
        omitidos = f" ({m.group(2)} pasos omitidos)" if m and m.group(2) != '0' else ''
        return f"- Sin verificación local{omitidos}: decide la CI de esta PR."
    texto = f"- Puerta local dirigida: {m.group(1)} pasos ejecutados en verde"
    if m.group(2) != '0':
        texto += f", {m.group(2)} omitidos (los decide la CI)"
    return texto + ". La batería completa la corre esta PR."


def publicar_arreglo(flujo, run, wt, rama, nombre, resumen, trailer, auto, puerta=''):
    """Commit, push y PR del arreglo que pasó la puerta; auto-merge ya o, con la carga en marcha, en la primera pasada sin ella."""
    titulo = (resumen.splitlines() or [f'Reparar {flujo}'])[0].lstrip('# ').strip()[:90] or f'Reparar {flujo}'
    cuerpo = '\n'.join(resumen.splitlines()[1:]).strip()
    mensaje = f"{titulo}\n\nReparación automática del turno de noche ({nombre}) tras dos fallos de {flujo}.\n{run['url']}\n\n{cuerpo}".strip()
    if trailer:
        mensaje += '\n\n' + trailer
    sh(['git', 'commit', '-q', '-F', '-'], cwd=wt, entrada=mensaje, check=True)
    sh(['git', 'push', '-q', '-u', 'origin', rama], cwd=wt, check=True, timeout=600)
    body = (f"## Qué falló\n`{flujo}` falló dos veces seguidas en main: {run['url']}\n\n## Arreglo ({nombre})\n{cuerpo or titulo}\n\n"
            f"## Comprobado\n{linea_comprobado(puerta)}\n- Al entrar en main, el turno de noche relanza `{flujo}`.\n\n{PIE_PR}")
    url = sh(['gh', 'pr', 'create', '--repo', GH_REPO, '--base', 'main', '--head', rama, '--title', titulo, '--body-file', '-'],
             cwd=wt, entrada=body, check=True).stdout.strip().splitlines()[-1]
    numero = int(url.rstrip('/').rsplit('/', 1)[-1])
    # Los agentes y la puerta pueden durar horas: se vuelve a mirar si arrancó una carga antes de activar el auto-merge.
    auto = auto and (flujo == INGESTA or not ingesta_en_marcha())
    if not auto:
        log(f"{flujo}: PR {url} ({nombre}); la carga está en marcha: auto-merge en la primera pasada sin carga")
        return {'pr': numero, 'agente': nombre, 'titulo': titulo, 'auto_pendiente': True}
    sh(['gh', 'pr', 'merge', str(numero), '--repo', GH_REPO, '--auto', '--squash'])
    log(f"{flujo}: PR {url} con auto-merge ({nombre})")
    return {'pr': numero, 'agente': nombre, 'titulo': titulo}


def pasada(dry=False, solo=None, ahora=None):  # skipcq: PY-R1000 (orden P2-1: refactor pendiente)
    estado = cargar_estado()
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    hoy = ahora.date().isoformat()
    caida = actions_caido()
    if caida:
        log(f"GitHub Actions en incidencia ({caida}): no relanzo ni reparo nada; reintento en la siguiente pasada")
    if (not solo or solo == INGESTA) and not caida:
        vigia_carga(dry, ahora)
    for flujo in [solo] if solo else [*VIGILADOS, *flujos_qa_main(), *flujos_locales()]:
        try:
            run = ultima_ejecucion(flujo)
            previo = estado.get(flujo)
            if previo and previo.get('pr') and not previo.get('pr_cerrada'):
                pr = gh_json('pr', 'view', str(previo['pr']), '--json', 'state,createdAt,statusCheckRollup')
                if pr['state'] == 'MERGED':
                    log(f"{flujo}: PR #{previo['pr']} en main → relanzo el flujo")
                    if not dry:
                        relanzar(flujo, run)
                    previo.update(pr_cerrada=True, relanzado=ahora.isoformat())
                    anotar(previo, 'mergeada; se relanza el flujo para comprobarla')
                    continue
                if pr['state'] == 'CLOSED':
                    previo['pr_cerrada'] = True
                    anotar(previo, 'PR cerrada sin entrar')
                elif previo.get('auto_pendiente') and not ingesta_en_marcha():
                    log(f"{flujo}: la carga terminó; activo el auto-merge de la PR #{previo['pr']}")
                    # check=True: si falla (API caída), la marca se queda y la siguiente pasada lo reintenta.
                    if not dry:
                        sh(['gh', 'pr', 'merge', str(previo['pr']), '--repo', GH_REPO, '--auto', '--squash'], check=True)
                    previo.pop('auto_pendiente', None)
                elif (motivo := pr_atascada(pr, ahora)) and previo.get('duplicada'):
                    # La PR es de otro (otra sesión o David): no se cierra; se deja de esperarla y se vuelve a intentar.
                    log(f"{flujo}: la PR #{previo['pr']} que ya traía el arreglo no entra ({motivo}); dejo de esperarla")
                    previo['pr_cerrada'] = True
                    anotar(previo, f'la PR ajena no entra: {motivo}')
                elif motivo:
                    log(f"{flujo}: PR #{previo['pr']} no puede entrar ({motivo}); la cierro y cuento el intento como fallido")
                    if not dry:
                        sh(['gh', 'pr', 'close', str(previo['pr']), '--repo', GH_REPO, '--delete-branch', '--comment',
                            f'Cerrada por el turno de noche: {motivo}. El siguiente intento parte de este historial.'])
                    previo['pr_cerrada'] = True
                    anotar(previo, motivo)
            intentos = sum(1 for x in (previo or {}).get('intentos', []) if x.startswith(hoy))
            fallido = run and run.get('status') == 'completed' and run.get('conclusion') in ('failure', 'timed_out', 'startup_failure')
            infra = bool(fallido) and not es_local(flujo) and fallo_de_infraestructura(run['databaseId'])
            accion = decidir(run, previo, ahora, intentos, infra)
            if (accion == 'relanzar' and flujo == INGESTA and not infra and not (previo or {}).get('sin_arreglo')
                    and run.get('headSha') and main_cambio_codigo(run['headSha']) == []):
                log(f"{flujo}: falló y main no trae código nuevo desde {run['headSha'][:9]}: relanzar repetiría el fallo; reparo")
                accion = 'reparar' if intentos < MAX_INTENTOS_DIA else 'agotado'
            if caida and accion in ('relanzar', 'reparar'):
                continue
            if infra and accion == 'relanzar':
                log(f"{'[dry] ' if dry else ''}{flujo}: fallo de GitHub, no del código; relanzo {run['url']}")
                if not dry:
                    relanzar(flujo, run)
                estado.setdefault(flujo, {})['relanzado'] = ahora.isoformat()
                continue
            if accion == 'nada':
                continue
            if accion == 'olvidar':
                log(f"{flujo}: verde de nuevo"); estado.pop(flujo, None); continue
            if accion == 'esperar_pr':
                continue
            if accion == 'agotado':
                if (previo or {}).get('avisado') != hoy:
                    log(f"{flujo}: {MAX_INTENTOS_DIA} reparaciones hoy sin éxito; aviso a David ({run['url']})")
                    e = estado.setdefault(flujo, {})
                    e['avisado'] = hoy
                    if not dry:
                        e['issue'] = avisar(flujo, run, e.get('historial'), e.get('issue'))
                continue
            if accion == 'relanzar':
                log(f"{'[dry] ' if dry else ''}{flujo}: primer fallo, relanzo {run['url']}")
                if not dry:
                    relanzar(flujo, run)
                estado.setdefault(flujo, {})['relanzado'] = ahora.isoformat()
                continue
            # Con la carga en marcha se repara igual (antes se aplazaba, y la carga ocupa casi toda la noche: el 15/11 no
            # se reparó nada); solo se retrasa el auto-merge.
            try:
                res = reparar(flujo, run, dry, (previo or {}).get('historial'),
                              auto=flujo == INGESTA or not ingesta_en_marcha())
            except Exception as exc:
                # También cuenta si falla commit/push/PR: de otro modo se repite cada hora sin límite ni aviso.
                log(f"{flujo}: error durante la reparación: {exc}")
                res = {'fallido': True, 'error': str(exc)[:500]} if not dry else None
            if res is not None:
                registrar_intento(estado.setdefault(flujo, {}), res, run, ahora)
        except Exception as exc:   # un flujo roto no puede parar la vigilancia de los demás
            log(f"{flujo}: error del turno de noche: {exc}")
        finally:
            dry or guardar_estado(estado)
    if not solo and not caida:
        # Turno de issues (15/11): con el mismo cerrojo, consume las issues `fallo` y `experto` de una en una.
        try:
            turno_issues.pasada_issues(types.SimpleNamespace(**globals()), estado, ahora, dry)
        except Exception as exc:
            log(f"turno de issues: error: {exc}")
        finally:
            dry or guardar_estado(estado)


def registrar_intento(e: dict, res: dict, run: dict, ahora: dt.datetime):
    e.setdefault('intentos', []).append(ahora.isoformat())
    for k in ('sin_arreglo', 'fallido', 'pr', 'agente', 'titulo', 'error', 'auto_pendiente', 'duplicada'):
        e.pop(k, None)
    e.update(res, run=run['databaseId'], pr_cerrada=not res.get('pr'))
    if res.get('duplicada'):
        resultado = f"arreglo igual al de la PR abierta #{res['pr']}: no se abre otra; se espera a esa"
    elif res.get('pr'):
        resultado = 'PR abierta con auto-merge'
    elif res.get('error'):
        resultado = 'error durante la reparación: ' + str(res['error'])
    elif res.get('sin_arreglo'):
        resultado = 'sin arreglo en código: ' + str(res['sin_arreglo'])[:200]
    else:
        resultado = 'ninguna IA dejó un arreglo que pasara la puerta local'
    e.setdefault('historial', []).append({'fecha': ahora.isoformat(), 'agente': res.get('agente', '-'), 'pr': res.get('pr'),
                                          'titulo': res.get('titulo', ''), 'run': run.get('url'), 'resultado': resultado})
    del e['historial'][:-HISTORIAL_MAX]


def anotar(previo: dict, resultado: str):
    """Completa el último intento del historial con lo que pasó después con su PR."""
    if previo.get('historial'):
        previo['historial'][-1]['resultado'] = resultado


def pr_atascada(pr: dict, ahora: dt.datetime) -> str:
    """Motivo para dar por perdida una PR de reparación abierta, o '' si aún puede entrar.

    Antes se esperaba sin límite: una PR con el CI rojo dejaba el flujo en «esperar_pr» para siempre, sin más intentos."""
    edad = ahora - dt.datetime.fromisoformat(pr['createdAt'].replace('Z', '+00:00'))
    # Solo la CI propia: un revisor externo en rojo (DeepSource, SonarCloud…) no da la PR por perdida.
    checks = pr.get('statusCheckRollup') or []
    pendientes = ci_checks.pendientes(checks)
    rojos = ci_checks.rojos(checks)
    if rojos and not pendientes and edad > dt.timedelta(minutes=PR_BLOQUEADA_MIN):
        return 'CI rojo en la PR: ' + ', '.join(rojos)[:300]
    if edad > dt.timedelta(hours=PR_CADUCA_H):
        return f'CI rojo o atascado: {PR_CADUCA_H} h sin entrar' + (' (' + ', '.join(rojos)[:200] + ')' if rojos else '')
    return ''


def relanzar(flujo, run):
    """Workflow: dispatch nuevo sobre main. Local: el mismo comando con el código de main (el bucle solo actualiza su
    copia al arrancar, una vez al día: sin esto, un arreglo ya mergeado no se probaba hasta el día siguiente)."""
    if flujo == 'reading-telegram-publish.yml':
        # El dispatch manual exige test_asin. Reintentar el fallo conserva el evento diario
        # y su historial de entregas; el checkout del workflow obtiene el código actual de main.
        sh(['gh', 'run', 'rerun', id_ejecucion(run['databaseId']), '--failed', '--repo', GH_REPO], check=True)
        return
    if not es_local(flujo):
        sh(['gh', 'workflow', 'run', flujo, '--ref', 'main', '--repo', GH_REPO], check=True)
        return
    cwd = Path(run['cwd'])
    sh(['git', 'fetch', '-q', 'origin', 'main'], cwd=cwd, timeout=300)
    sh(['git', 'checkout', '-q', '--detach', MAIN_REF], cwd=cwd)
    with open(run['registro_ruta'], 'a', encoding='utf-8') as salida:
        salida.write(f"--- {dt.datetime.now():%Y-%m-%d %H:%M} relanzada por la autorreparación\n")
        salida.flush()
        # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, como lo lanza el bucle. Con DETACHED_PROCESS (sin consola) cada
        # nieto de consola abría una propia; las dos publicaciones de textos relanzadas (02/12, 05/12) murieron sin salida.
        banderas = (0x08000000 | 0x00000200) if os.name == 'nt' else 0
        subprocess.Popen(run['argv'], cwd=cwd, stdout=salida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=banderas, start_new_session=os.name != 'nt')


def avisar(flujo, run, historial, issue=None):
    """Intentos agotados: issue en GitHub (visible y persistente) y aviso en el escritorio de este equipo.
    Antes solo se escribía «queda para David» en un log que nadie leía."""
    titulo = f'Autorreparación agotada: {flujo}'
    cuerpo = (f"{describir(flujo, run)} sigue fallando tras {MAX_INTENTOS_DIA} reparaciones automáticas hoy."
              f"{historial_texto(historial)}\n\nEstado y registros en este equipo: `%LOCALAPPDATA%/web-escritor-autorepair` "
              f"(autorepair.log, puertas/). El turno de noche lo vuelve a intentar mañana.\n\n{PIE_PR}")
    numero = issue
    try:
        if issue and gh_json('issue', 'view', str(issue), '--json', 'state')['state'] == 'OPEN':
            sh(['gh', 'issue', 'comment', str(issue), '--repo', GH_REPO, '--body-file', '-'], entrada=cuerpo, check=True)
        else:
            url = sh(['gh', 'issue', 'create', '--repo', GH_REPO, '--title', titulo, '--body-file', '-'],
                     entrada=cuerpo, check=True).stdout.strip().splitlines()[-1]
            numero = int(url.rstrip('/').rsplit('/', 1)[-1])
        log(f"{flujo}: aviso en la issue #{numero}")
    except Exception as exc:
        log(f"{flujo}: no pude abrir la issue de aviso: {exc}")
    aviso_escritorio(titulo, f'Issue #{numero}' if numero else 'Mira autorepair.log')
    return numero


def aviso_escritorio(titulo, texto):
    if os.name != 'nt':
        return
    def limpio(t):
        """Deja solo caracteres seguros para incrustar el texto en el script de PowerShell."""
        return re.sub(r"[^\w .:#()/-]", '', t)

    ps = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
          "$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
          "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);$t=$x.GetElementsByTagName('text');"
          f"$t.Item(0).InnerText='{limpio(titulo)}';$t.Item(1).InnerText='{limpio(texto)}';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Windows PowerShell')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        sh(['powershell', '-NoProfile', '-Command', ps], timeout=60)
    except Exception:
        pass


def sin_escritura(vacio):
    """Entorno del agente sin credenciales de escritura: ni push ni gh autenticado.

    El agente solo edita el worktree; el push, la PR y el auto-merge los hace el orquestador tras la puerta local.
    Antes heredaba el gh y el git de la máquina y podía empujar o mergear saltándose la puerta.
    """
    vacio.mkdir(parents=True, exist_ok=True)
    return {'GH_CONFIG_DIR': str(vacio), 'GH_TOKEN': '', 'GITHUB_TOKEN': '', 'GH_ENTERPRISE_TOKEN': '',
            'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never',
            'GIT_CONFIG_COUNT': '2',
            'GIT_CONFIG_KEY_0': 'remote.origin.pushurl', 'GIT_CONFIG_VALUE_0': 'sin-push://lo-hace-el-orquestador',
            'GIT_CONFIG_KEY_1': 'credential.helper', 'GIT_CONFIG_VALUE_1': ''}


def tomar_cerrojo(ruta):
    """Cerrojo del sistema sobre el fichero: lo suelta el sistema al morir el proceso, sin caducidad.

    Antes valía la antigüedad del fichero (6 h): una pasada viva más de 6 h dejaba entrar otra a la vez, y una que
    moría sin borrar el fichero bloqueaba las siguientes hasta que caducaba. Devuelve el fichero abierto (cerrarlo lo
    suelta) o None si otro proceso lo tiene.
    """
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    f = open(ruta, 'a+')  # skipcq: PTC-W0010, PTC-W6004 (se devuelve abierto: el cerrojo vive con el fichero)
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    return f


def main():
    # La tarea redirige la salida a salida.log con la página de códigos de Windows: un «→» tumbaba la pasada
    # ('charmap' codec, 2026-11-09/10, en cada intento con Telegram).
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--solo')
    ap.add_argument('--vigia-carga', action='store_true')
    a = ap.parse_args()
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    if a.vigia_carga:
        vigia_carga(a.dry_run)   # toma él mismo lock-vigia: la pasada horaria lo llama también
        return
    cerrojo = tomar_cerrojo(ESTADO_DIR / 'lock')
    if cerrojo is None:
        print('Otra pasada sigue en marcha'); return
    try:
        pasada(a.dry_run, a.solo)
    finally:
        cerrojo.close()


if __name__ == '__main__':
    main()
