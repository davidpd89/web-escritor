#!/usr/bin/env python3
"""Puerta previa local: corre, antes del push, los contratos que la PR puede romper.

Por qué (07/12/2026): en una semana la puerta obligatoria de las PR dio 231 verdes, 142 rojas y 316 cancelaciones.
Gran parte de los rojos eran contratos que nadie corrió en local porque la norma era «solo lo tocado»: un workflow
nuevo sin departamento en data/expertos.json (test_empleados_registro) o un test que pasaba como script y fallaba en
pytest (#1924). Cada uno costaba una vuelta de CI de ~30 min. Los revisores (CodeRabbit, Sonar, DeepSource) leen el
diff, pero no ejecutan los contratos.

Qué elige, a partir del diff con origin/main (más lo no confirmado):
  1. los contratos tocados (tests/test-*.py, tests/test_*.py);
  2. los contratos que nombran un fichero tocado: su ruta, su nombre o, si es un módulo Python, su nombre de módulo;
  3. una vuelta más: los contratos que importan un script de scripts/ que a su vez nombra lo tocado. Así un workflow
     nuevo alcanza a test_empleados_registro a través de empleados_latido.py, que recorre .github/workflows;
  4. si cambia un workflow, también los contratos que recorren la carpeta de workflows;
  5. los verificadores de todo el repo que, por el ADR 0003, la PR ya no corre y solo se comprueban tras fusionar
     (VERIFICADORES_TRAS_FUSIONAR). Si no se corren aquí, el fallo se ve en main o en la PR siguiente que toque su
     workflow: un evento de analítica nuevo sin registrar rompió así la carcasa de #1996 (09/12);
  6. si cambia un trozo del catálogo (data/reading-catalogue/libros/*.json), los contratos de las reglas que comparan
     cada libro con el resto (CONTRATOS_DE_LOTE): #3218 dejó así sinopsis de otra obra en main (26/12).

Corre cada uno igual que scripts/run-python-contracts.sh (guion con python, subrayado con
run-unittest-contract.py, que usa pytest para los de estilo pytest), sin red y en paralelo.

  python scripts/puerta_previa.py             # elegir y correr
Si la selección supera el umbral calculado (ver PRESUPUESTO_S), corre solo lo tocado directamente y ANTES DE CADA PUSH,
imprime «RESTO DELEGADO A ACTIONS (N contratos)» y no espera al resto.

  python scripts/puerta_previa.py --completa  # forzar todos los contratos elegidos, sin delegar
  python scripts/puerta_previa.py --lista     # solo decir qué correría y por qué
  python scripts/puerta_previa.py --instalar  # gancho pre-push en este clon (todos sus worktrees)
  python scripts/puerta_previa.py --contra-base   # lo que ya falla en la base avisa y no cuenta (job contratos-tocados)

26/12: la PR ya no corre los contratos (van de noche) y #3198 dejó en rojo uno que nombraba el script que cambiaba. Esta
selección corre también en la puerta de la PR, en paralelo a la construcción, con el presupuesto de siempre.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import git_estado  # noqa: E402  lector único de rutas de git (CI-027)


def raiz_actual() -> Path:
    """La raíz del worktree desde el que se lanza (el gancho y las pruebas corren en otros worktrees)."""
    r = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True, check=False)
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else RAIZ
PATRON_CONTRATO = re.compile(r'^tests/test[-_][^/]*\.py$')
# Un contrato que recorre la carpeta de workflows la nombra así: '.github/workflows' o ROOT / '.github' / 'workflows'.
RECORRE_WORKFLOWS = re.compile(r"\.github/workflows|['\"]workflows['\"]")
# Un fichero nuevo (o, fuera de scripts/ y tests/, tocado) en una carpeta de primer nivel lo ven los contratos que la
# recorren entera (registros, imports, qa/*.mjs: #2381 17/12 perdio una vuelta por test_salida_qa_js.py).
def carpetas_versionadas() -> list[str]:
    r = subprocess.run(['git', 'ls-tree', '-d', '-z', '--name-only', 'HEAD'], cwd=RAIZ, capture_output=True,
                       check=False)
    nombres = [n for n in git_estado.partir(r.stdout) if re.fullmatch(r'[A-Za-z][\w-]*', n)]
    return sorted(set(nombres) | {'scripts', 'tests', 'qa', 'assets', 'data', 'config'})


def patron_recorre(c: str) -> re.Pattern:
    e = re.escape(c)
    return re.compile(rf"['\"/]{e}['\"]?\s*\)?\s*\.(?:r?glob|iterdir|walk)\(|(?<![\w.-]){e}/\*")


RECORRE_CARPETA = {c: patron_recorre(c) for c in carpetas_versionadas()}
# Un fichero tocado cuenta si es .py (cualquier carpeta) o cualquiera en estas (qa/*.mjs, assets/x.js). No docs/ ni
# el resto: tocar un .md elegiria cientos de contratos que solo listan docs/.
CUALQUIER_FICHERO = ('qa', 'assets', 'data', 'config')
# Verificador (orden con sus argumentos) -> ficheros que lo pueden romper. Son los pasos de
# carcasa-publica-qa.yml que leen todo el repo y que en la PR solo corren si cambia su propio workflow.
_JS_PUBLICO = r'assets/[^/]+\.js|script\.js'
VERIFICADORES_TRAS_FUSIONAR = {
    'scripts/check-analytics-taxonomy.py --check --solo-versionados': re.compile(
        rf'^(?:{_JS_PUBLICO}|data/analytics-events\.json|scripts/check-analytics-taxonomy\.py)$'),
    'scripts/check-runtime-scoping.py': re.compile(rf'^(?:{_JS_PUBLICO}|scripts/check-runtime-scoping\.py)$'),
    # 21/12: variable sin declarar en reading-catalogue.js (#2599) rompió la búsqueda sin que lo viera ningún contrato.
    'scripts/check-js-lint.py': re.compile(r'^(?:assets/[^/]+\.js|qa/.+\.mjs|eslint\.config\.mjs|scripts/check-js-lint\.py)$'),
}
# 26/12: #3218 (código y 256 sinopsis recuperadas con un script suelto) entró con la PR en verde y dejó «Contratos del
# catálogo» en rojo en main (runs 51957648038, 51960952558, 51965738923): 15 libros con la sinopsis de otra obra de
# otro autor, como la de «Hirayasumi 10» en «La nobleza de las flores 21». Las reglas que comparan cada libro con el
# resto (reparar_en_origen.reparar_de_lote) solo las pasa quien escribe por la carga o por la publicación de Amazon.
# Sus contratos nombran data/reading-catalogue.json, no los trozos de libros/, y la selección no los elegía. Tardan
# ~10 s cada uno: con un trozo tocado se corren siempre, también por encima del umbral.
TROZO_DEL_CATALOGO = re.compile(r'^data/reading-catalogue/libros/[^/]+\.json$')
CONTRATOS_DE_LOTE = ('tests/test_sinopsis_repetida_smoke.py', 'tests/test_editorial_grafia_unica.py')
MOTIVO_DE_LOTE = 'regla de lote de los datos (reparar_en_origen.reparar_de_lote)'
PIDE_RECOMENDACIONES = re.compile(r'No such file or directory: .{0,200}recomendaciones')
# Tras el corte (ADR 0002) lo generado local (recomendaciones/, editoriales/, pagefind/) puede ir por detrás de
# main: un contrato que falla sobre ello avisa y lo decide la CI, que materializa lo de main (07/12: Pagefind
# desfasado tumbó la puerta dos veces sin relación con el cambio).
LEE_GENERADO = re.compile(r'recomendaciones/|editoriales/|pagefind', re.I)
# La puerta da respuesta rápida; un contrato lento lo corre igual la CI. 900 s por contrato la hacía de >10 min.
PLAZO_S = int(os.environ.get('CONTRATO_TIMEOUT_S', '300'))
# Tope de toda la tanda (0 = sin tope): lo que no haya empezado al agotarse se da por no comprobado, no por fallido.
TOPE_S = int(os.environ.get('PUERTA_TOPE_S', '0'))
# Umbral de delegación (17/12, pp1): #2425 listó 239 contratos y la puerta tardó >10 min; los trabajadores se quedaban
# esperando y no hacían push (h7c, h8b, b5). Criterio, calculado y no fijo: la puerta debe caber en PRESUPUESTO_S.
#   umbral = PRESUPUESTO_S * trabajos_en_paralelo / duración_media_por_contrato
# La duración media sale de las ejecuciones anteriores (media móvil en .local/puerta_duraciones.json, que escribe la
# propia puerta); sin datos se usa DURACION_DEFECTO_S, medida en #2425 (>600 s con 239 contratos y ~8 hilos ≈ 20-30 s).
# Con 8 hilos y la media por defecto: 480 * 8 / 30 = 128 contratos. Por encima, solo se corre lo tocado directamente
# (contratos tocados y verificadores tras fusionar) y ANTES DE CADA PUSH; el resto lo cubre Actions. --completa fuerza todo.
PRESUPUESTO_S = int(os.environ.get('PUERTA_PRESUPUESTO_S', '480'))
DURACION_DEFECTO_S = 30.0
UMBRAL_MINIMO = 10
DURACIONES = RAIZ / '.local' / 'puerta_duraciones.json'
# ANTES DE CADA PUSH (norma-corta): vigilantes rápidos que siempre se corren, también con la selección delegada.
ANTES_DE_PUSH = ('tests/test_reparar_en_origen.py', 'tests/test_check_reading_data_cobertura.py',
                 'tests/test_gh_listas.py', 'tests/test_git_rutas_nul.py',
                 # 26/12: registros que se miran enteros en 5 s; los dos llegaron rojos a main con su PR en verde.
                 'tests/test_salida_qa_js.py', 'tests/test_gpt_modo.py',
                 # 01/01: cuatro módulos que cargan los builders faltaban en FUENTES (clave de la caché de la web) desde
                 # el 31/12. El contrato no nombra el módulo nuevo y la selección no lo elegía: 7 s, se corre siempre.
                 'tests/test_materializar_generados.py',
                 # 01/01: cuatro portadas sin AVIF (#3610, #3611) pusieron en rojo main con su PR en verde, porque el
                 # comprobador completo solo corre tras fusionar.
                 'tests/test_escalera_avif_html.py')
GANCHO = r"""#!/bin/sh
# Instalado por scripts/puerta_previa.py --instalar. Corre en TODOS los worktrees del clon al hacer push.
# Se salta en ramas de automatizacion y en main. Para saltarlo a mano: SKIP_PREPUSH=1 git push
[ -n "$SKIP_PREPUSH" ] && exit 0
rama=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
case "$rama" in automation/*|main) exit 0;; esac
raiz=$(git rev-parse --show-toplevel) || exit 0
# 16/12: un merge dejo <<<<<<< en v1-shell.js (#2314) y solo lo vio la regresion visual 40 min despues.
if git diff origin/main...HEAD 2>/dev/null | grep -qE '^\+(<<<<<<< |>>>>>>> )'; then
  git diff origin/main...HEAD | grep -nE '^\+(<<<<<<< |>>>>>>> )' | head -5
  echo "[pre-push] FALLA: marcadores de conflicto en el diff contra main. Resuelve el merge antes de empujar."
  exit 1
fi
cambios=$(git diff --name-only origin/main...HEAD 2>/dev/null | grep -E '\.(py|json|js|mjs|css|tmpl|html)$' | head -1)
[ -z "$cambios" ] && exit 0
cd "$raiz" || exit 0
# 16/12: un solo comando (base + tocados + builders + Sonar); no repite lo que ya paso para este commit y esta base.
if [ -f scripts/antes_de_push.py ]; then
  exec python scripts/antes_de_push.py --desde-gancho
fi
[ -f scripts/puerta_previa.py ] && exec python scripts/puerta_previa.py --desde-gancho
exit 0
"""


def git(*args: str, cwd: Path = RAIZ) -> str:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', check=True).stdout


def sin_seguir(cwd: Path) -> list[str]:
    """Ficheros nuevos aún sin añadir (estado `??` de git status -z; ni ls-files a pelo ni rutas entrecomilladas)."""
    return [ruta for estado, ruta in git_estado.entradas(cwd) if estado == '??']


def tocados(base: str = 'origin/main', cwd: Path = RAIZ) -> tuple[list[str], list[str]]:
    """(cambiados, añadidos) respecto a la base común con `base`, confirmados o no (los nuevos sin añadir incluidos)."""
    desde = git('merge-base', 'HEAD', base, cwd=cwd).strip()
    rutas = set(git_estado.nombres(cwd, 'diff', '--name-only', desde))
    sueltos = set(sin_seguir(cwd))
    nuevos = set(git_estado.nombres(cwd, 'diff', '--name-only', '--diff-filter=A', desde)) | sueltos
    return sorted(r for r in rutas | sueltos if r), sorted(r for r in nuevos if r)


def claves(ruta: str) -> list[str]:
    """Cómo puede nombrar un contrato a este fichero: ruta, nombre y, en módulos Python, nombre de módulo."""
    p = Path(ruta)
    # «index.html» a secas lo nombra medio repo: #3262 (27/12) tocó convocatorias-escritores/index.html, eligió 587
    # contratos y agotó la máquina dos veces. Una página se nombra por su ruta o por su carpeta.
    if p.name == 'index.html' and p.parent.parts:
        return [ruta, p.parent.as_posix()]
    if p.suffix != '.py':
        return [ruta, p.name]
    # Un módulo se nombra por su ruta de import. En un paquete (scripts/agente/guarda.py) el nombre suelto
    # («guarda», «inicio») es una palabra corriente y elegía cientos de contratos sin relación.
    partes = p.with_suffix('').parts
    if partes[0] in ('scripts', 'tests'):
        partes = partes[1:]
    salida = [ruta, '.'.join(partes)]
    if len(partes) > 1:
        salida.append(f'from {".".join(partes[:-1])} import {partes[-1]}')
    elif len(p.stem) >= 4:
        salida.append(p.stem)
    return salida


def _nombra(texto: str, clave: str) -> bool:
    if '/' in clave or ' ' in clave:
        return clave in texto
    return re.search(rf'(?<![\w-]){re.escape(clave)}(?![\w-])', texto) is not None


def elegir(rutas: list[str], raiz: Path = RAIZ, nuevos: tuple[str, ...] = ()) -> dict[str, str]:
    """{contrato: motivo} de los contratos que pueden romperse con estos cambios (`nuevos`: los ficheros añadidos)."""
    nuevos_en = sorted({n.split('/', 1)[0] for n in nuevos} & set(RECORRE_CARPETA))
    # Los trinquetes barren toda la carpeta: un .py modificado también puede romperlos (#2000, `git ls-files` suelto).
    py_en = sorted({r.split('/', 1)[0] for r in rutas if r.endswith('.py') or r.split('/', 1)[0] in CUALQUIER_FICHERO}
                   & set(RECORRE_CARPETA) - set(nuevos_en))
    contratos = {f'tests/{f.name}': f.read_text(encoding='utf-8', errors='replace')
                 for f in sorted((raiz / 'tests').glob('test[-_]*.py'))}
    scripts = {f'scripts/{f.name}': f.read_text(encoding='utf-8', errors='replace')
               for f in sorted((raiz / 'scripts').glob('*.py'))}
    elegidos: dict[str, str] = {}
    for r in rutas:
        if PATRON_CONTRATO.match(r) and r in contratos:
            elegidos.setdefault(r, 'tocado')

    buscadas: dict[str, str] = {}          # clave -> fichero tocado del que sale
    for r in rutas:
        if PATRON_CONTRATO.match(r):
            continue
        for c in claves(r):
            buscadas.setdefault(c, r)
    cambia_workflow = any(r.startswith('.github/workflows/') for r in rutas)
    # Un contrato que recorre la carpeta de un fichero tocado (docs/decisiones/*.md, 10/12: el ADR 0005 sin sus
    # secciones solo se vio en CI) la nombra como 'docs/decisiones' o 'docs' / 'decisiones'. Solo carpetas de dos
    # niveles o más: «docs» o «data» a secas elegirían cientos de contratos.
    carpetas = {}
    for r in rutas:
        partes = Path(r).parent.parts
        if len(partes) >= 2 and not r.startswith('.github/workflows/'):
            for k in range(2, len(partes) + 1):
                d = partes[:k]
                patron = re.compile(re.escape('/'.join(d)) + r"(?![\w.-])|"
                                    + r"\s*/\s*".join(re.escape(f"'{x}'") for x in d))
                carpetas.setdefault('/'.join(d), patron)

    # Vuelta indirecta: scripts que nombran lo tocado (o recorren los workflows) y que los contratos importan.
    intermedios: dict[str, str] = {}
    for ruta_s, texto in scripts.items():
        if ruta_s in rutas:
            continue
        origen = next((o for c, o in buscadas.items() if _nombra(texto, c)), None)
        if origen is None and cambia_workflow and RECORRE_WORKFLOWS.search(texto):
            origen = '.github/workflows/'
        if origen is not None and len(Path(ruta_s).stem) >= 4:
            intermedios[Path(ruta_s).stem] = f'{ruta_s} (que nombra {origen})'

    for ruta_t, texto in contratos.items():
        if ruta_t in elegidos:
            continue
        motivo = next((f'nombra {o}' for c, o in buscadas.items() if _nombra(texto, c)), None)
        if motivo is None and cambia_workflow and RECORRE_WORKFLOWS.search(texto):
            motivo = 'recorre los workflows'
        if motivo is None:
            motivo = next((f'recorre {d}/' for d, patron in carpetas.items() if patron.search(texto)), None)
        if motivo is None:
            motivo = next((f'recorre {c}/ y hay ficheros nuevos' for c in nuevos_en
                           if RECORRE_CARPETA[c].search(texto)), None)
        if motivo is None:
            motivo = next((f'recorre {c}/ y cambia un fichero suyo' for c in py_en
                           if RECORRE_CARPETA[c].search(texto)), None)
        if motivo is None:
            motivo = next((f'importa {m}' for s, m in intermedios.items() if _nombra(texto, s)), None)
        if motivo:
            elegidos[ruta_t] = motivo
    for orden, patron in VERIFICADORES_TRAS_FUSIONAR.items():
        origen = next((r for r in rutas if patron.match(r)), None)
        if origen:
            elegidos[orden] = f'verificador tras fusionar (ADR 0003), toca {origen}'
    trozo = next((r for r in rutas if TROZO_DEL_CATALOGO.match(r)), None)
    for contrato in CONTRATOS_DE_LOTE if trozo else ():
        if contrato in contratos and elegidos.get(contrato) != 'tocado':
            elegidos[contrato] = f'{MOTIVO_DE_LOTE}, toca {trozo}'
    return dict(sorted(elegidos.items()))


def duracion_media(fichero: Path = DURACIONES) -> float:
    """Segundos medios por contrato de las ejecuciones anteriores; sin datos (o ilegibles), DURACION_DEFECTO_S."""
    try:
        media = float(json.loads(fichero.read_text(encoding='utf-8'))['media'])
    except (OSError, ValueError, KeyError, TypeError):
        return DURACION_DEFECTO_S
    return media if media > 0 else DURACION_DEFECTO_S


MEMORIA_POR_CONTRATO_GB = 0.6  # medido el 24/12: 330-560 MB cada uno con el catálogo cargado
MEMORIA_LIBRE_MINIMA_GB = 1.5


def memoria_libre_gb() -> float | None:
    """GB de RAM libres (Windows y Linux); None si no se puede saber."""
    try:
        if os.name == 'nt':
            import ctypes

            class Estado(ctypes.Structure):
                _fields_ = [('largo', ctypes.c_ulong), ('carga', ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ('total', 'libre', 'pag_total', 'pag_libre', 'virt_total', 'virt_libre', 'extra')]
            estado = Estado(largo=ctypes.sizeof(Estado))
            return estado.libre / 2 ** 30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)) else None
        for linea in Path('/proc/meminfo').read_text(encoding='ascii').splitlines():
            if linea.startswith('MemAvailable:'):
                return int(linea.split()[1]) / 2 ** 20
    except (OSError, ValueError, AttributeError):
        pass
    return None


def hilos_que_caben(nucleos: int, libre_gb: float | None) -> int:
    """Contratos a la vez sin agotar la memoria. 24/12: un trabajador lanzaba 12 (uno por núcleo) y dejaba el equipo con
    0,6 GB libres: todo iba más lento, también esos contratos, y la cola no podía lanzar a nadie más."""
    if libre_gb is None:
        return max(1, nucleos)
    return max(1, min(nucleos, int((libre_gb - MEMORIA_LIBRE_MINIMA_GB) / MEMORIA_POR_CONTRATO_GB)))


def umbral(hilos: int, media: float | None = None) -> int:
    """Cuántos contratos caben en PRESUPUESTO_S con `hilos` en paralelo (mínimo UMBRAL_MINIMO)."""
    media = media if media and media > 0 else DURACION_DEFECTO_S
    return max(UMBRAL_MINIMO, int(PRESUPUESTO_S * max(1, hilos) / media))


NORMA_WORKFLOWS = 'tests/test_workflow_policy.py'


def _es_suya(contrato: str, motivo: str) -> bool:
    """¿Lleva el contrato el nombre del fichero que nombra? scripts/reading-texts.py -> tests/test_reading_texts_*.py"""
    if not motivo.startswith('nombra '):
        return False
    modulo = Path(motivo.removeprefix('nombra ')).stem.replace('-', '_')
    prueba = Path(contrato).stem.replace('-', '_').removeprefix('test_')
    return prueba == modulo or prueba.startswith(modulo + '_')


def recortar(elegidos: dict[str, str], raiz: Path, limite: int = 0) -> tuple[dict[str, str], int]:
    """(lo que se corre en local, contratos delegados a Actions): lo tocado directamente (contratos tocados y
    verificadores tras fusionar) más ANTES_DE_PUSH y, hasta `limite`, los más cercanos al cambio: los que recorren
    los workflows o la carpeta de lo tocado y los que nombran un fichero tocado. #2461 perdió una vuelta de CI (18/12) porque se delegaron
    test_workflow_policy (añadía un workflow) y el contrato que nombraba el script tocado; en local tardaban 40 s.
    Entre los que nombran, primero los de un fichero que nombran pocos: con reading-amazon-audit.py (40 contratos) por
    delante en orden alfabético, los de un módulo pequeño no entraban nunca. Los que recorren la carpeta de un fichero
    tocado entran en el mismo reparto: #3216 (26/12) añadió un servidor en qa/ sin el resolutor común y su contrato, que
    recorre qa/, se dejaba fuera siempre; main quedó en rojo tres veces. El cupo se reparte por turnos entre los motivos:
    #3467 (29/12) tocó un workflow y el JS del catálogo, los contratos de workflows lo llenaron y main quedó en rojo
    por test_catalogue_index. Antes que nadie, las pruebas que llevan el nombre del fichero tocado: #3600 (31/12) cambió
    reading-texts.py y test_reading_texts_relevo se delegó entre 445. El resto de lo elegido es lo delegado."""
    propios = {c: m for c, m in elegidos.items()
               if m == 'tocado' or m.startswith(('verificador tras fusionar', MOTIVO_DE_LOTE))}
    for c in ANTES_DE_PUSH:
        if (raiz / c).is_file():
            propios.setdefault(c, 'ANTES DE CADA PUSH')
    # Fuera del reparto: con el cupo lleno de contratos tocados, un workflow cambiado salía sin su norma (29/12).
    if NORMA_WORKFLOWS in elegidos:
        propios.setdefault(NORMA_WORKFLOWS, elegidos[NORMA_WORKFLOWS])
    veces = collections.Counter(elegidos.values())
    cercanos = sorted((c for c, m in elegidos.items() if c not in propios
                       and m.startswith(('recorre ', 'nombra '))),
                      key=lambda c: (veces[elegidos[c]], elegidos[c], c))
    turno: collections.Counter = collections.Counter()
    puesto = {}
    for c in cercanos:
        if _es_suya(c, elegidos[c]):            # la prueba del propio fichero tocado no espera turno
            puesto[c] = -1
            continue
        puesto[c] = turno[elegidos[c]]
        turno[elegidos[c]] += 1
    cercanos.sort(key=puesto.__getitem__)       # estable: en cada turno, antes el motivo que nombran pocos
    for c in cercanos[:max(0, limite - len(propios))]:
        propios[c] = elegidos[c]
    return dict(sorted(propios.items())), len(set(elegidos) - set(propios))


def anotar_duraciones(segundos: list[float], fichero: Path = DURACIONES) -> None:
    """Media móvil (peso 1/2 a lo anterior) de la duración por contrato; es la base del umbral siguiente."""
    if not segundos:
        return
    media = sum(segundos) / len(segundos)
    previa = duracion_media(fichero) if fichero.is_file() else media
    try:
        fichero.parent.mkdir(parents=True, exist_ok=True)
        fichero.write_text(json.dumps({'media': round((previa + media) / 2, 2), 'contratos': len(segundos)}),
                           encoding='utf-8')
    except OSError:
        pass                                  # solo afina el umbral; no puede tumbar la puerta


def pruebas_rotas(salida: str) -> set[str]:
    """Nombres de las pruebas que fallan según la salida de unittest o de pytest (vacío si no los dice)."""
    return set(re.findall(r'^(?:ERROR|FAIL|FAILED):? (\S+(?: \([^)\n]+\))?)', salida, re.M))


def solo_falta_lo_generado(salida: str) -> bool:
    """Todos los fallos de la salida de unittest nombran lo generado. Un contrato con una prueba que lo pide y otra
    rota de verdad salía entero como aviso."""
    bloques = re.split(r'^={70}\n(?=(?:ERROR|FAIL): )', salida, flags=re.M)[1:]
    if not bloques:
        return bool(LEE_GENERADO.search(salida))
    # El recuento final de una prueba con subTest («No se revisó ninguna autoría») no nombra la ruta, pero es el eco de
    # sus subpruebas: se perdona si alguna pide lo generado y ninguna falla por otra cosa (30/12, rojo falso en #3528).
    piden, resto = [], []
    for bloque in bloques:
        (piden if LEE_GENERADO.search(bloque) else resto).append(bloque.split('\n', 1)[0].strip())
    return all(any(p.startswith(f'{r} (') for p in piden) for r in resto)


def ya_fallaban(fallos: list[tuple[str, str]], raiz: Path, base: str, temporal: Path) -> list[str]:
    """De los contratos que fallan, los que fallan igual en `base`: no los rompe esta PR y no deben pararla.
    Igual es con las mismas pruebas: un contrato ya rojo no tapa una prueba que rompe la PR."""
    destino = temporal / 'base'
    git('worktree', 'add', '--no-checkout', '--detach', str(destino), base, cwd=raiz)
    try:
        git('sparse-checkout', 'set', '--no-cone', '/*', '!/recomendaciones/', '!/pagefind/', '!/assets/no usadas/',
            cwd=destino)
        git('checkout', cwd=destino)
        heredados = []
        for c, salida in fallos:
            if not (destino / c.split()[0]).is_file():
                continue
            _, rc, _, en_base = correr_uno(c, destino, temporal / 'pytest-base')
            if rc not in (0, 124) and pruebas_rotas(salida) <= pruebas_rotas(en_base):
                heredados.append(c)
        return heredados
    finally:
        git('worktree', 'remove', '--force', str(destino), cwd=raiz)


def arbol_de_prueba(raiz: Path, destino: Path) -> Path:
    """Copia de trabajo temporal como la de la CI (todo menos recomendaciones/ y pagefind/) con los cambios sin
    confirmar del worktree. Los worktrees ligeros no traen data/ ni assets/, y muchos contratos los leen."""
    git('worktree', 'add', '--no-checkout', '--detach', str(destino), 'HEAD', cwd=raiz)
    git('sparse-checkout', 'set', '--no-cone', '/*', '!/recomendaciones/', '!/pagefind/', '!/assets/no usadas/',
        cwd=destino)
    git('checkout', cwd=destino)
    for args in (('diff', '--cached', '--binary', 'HEAD'), ('diff', '--binary')):
        parche = subprocess.run(['git', *args], cwd=raiz, capture_output=True, check=True).stdout
        if parche:
            subprocess.run(['git', 'apply', '--whitespace=nowarn'], cwd=destino, input=parche, check=True)
    for nuevo in sin_seguir(raiz):
        if nuevo:
            (destino / nuevo).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(raiz / nuevo, destino / nuevo)
    return destino


def matar_grupo(p: subprocess.Popen) -> None:
    """Termina un proceso lanzado con grupo propio y todo lo que haya lanzado."""
    if os.name == 'nt':
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True, check=False)
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(p.pid, signal.SIGKILL)


def correr_uno(contrato: str, raiz: Path, temporal: Path) -> tuple[str, int, float, str]:
    entorno = dict(os.environ, CONTRATO_ACTUAL=contrato, CONTRATOS_SIN_RED=os.environ.get('CONTRATOS_SIN_RED', '1'))
    entorno['PYTHONPATH'] = os.pathsep.join(p for p in (str(raiz / 'tests' / 'sin_red'), entorno.get('PYTHONPATH')) if p)
    # Un basetemp por contrato: en paralelo compartirían el de pytest, y en Windows el de por defecto da PermissionError.
    base = temporal / Path(contrato).stem
    # pytest parte PYTEST_ADDOPTS como un shell: con barras invertidas la ruta acababa dentro del repo.
    entorno['PYTEST_ADDOPTS'] = f'--basetemp={base.as_posix()}'
    # La CI corre en Linux (UTF-8); en Windows un print de «→» con la salida capturada daba UnicodeEncodeError
    # cp1252 y un rojo local que la CI nunca ve (test_regenerar_pr, 07/12).
    entorno['PYTHONUTF8'] = '1'
    entorno['PYTHONIOENCODING'] = 'utf-8'
    if contrato in VERIFICADORES_TRAS_FUSIONAR:
        orden = [sys.executable, *contrato.split()]
    elif Path(contrato).name.startswith('test-'):
        orden = [sys.executable, contrato]
    else:
        orden = [sys.executable, 'scripts/run-unittest-contract.py', contrato]
    t = time.monotonic()
    # Grupo propio: al agotar el plazo se corta también lo que el contrato haya lanzado. Matar solo al hijo dejaba vivas
    # las construcciones de la web, que se sumaban hasta agotar la memoria (27/12: máquina colgada 25 min).
    with subprocess.Popen(orden, cwd=raiz, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding='utf-8', errors='replace', start_new_session=os.name != 'nt') as p:
        try:
            fuera, error = p.communicate(timeout=PLAZO_S)
            rc, salida = p.returncode, fuera + error
        except subprocess.TimeoutExpired:
            matar_grupo(p)
            p.communicate()
            rc, salida = 124, f'sin terminar en {PLAZO_S} s'
    return contrato, rc, time.monotonic() - t, salida


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--base', default='origin/main')
    ap.add_argument('--lista', action='store_true', help='solo mostrar qué correría y por qué')
    ap.add_argument('--instalar', action='store_true', help='instalar el gancho pre-push en este clon')
    ap.add_argument('--completa', action='store_true', help='correr todos los contratos elegidos, sin delegar en Actions')
    ap.add_argument('--contra-base', action='store_true', help='lo que ya falla en la base avisa y no cuenta')
    ap.add_argument('--desde-gancho', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('-j', type=int, default=0, help='contratos a la vez (0 = los que quepan en la memoria libre)')
    a = ap.parse_args(argv)
    a.j = a.j or hilos_que_caben(os.cpu_count() or 4, memoria_libre_gb())
    os.environ.setdefault('WEB_ESCRITOR_LLAMANTE', 'puerta_previa')   # cerrojo_build_pesado: delega en Actions al agotar el tope
    for flujo in (sys.stdout, sys.stderr):      # la consola de Windows no es UTF-8 y la salida de los tests sí
        flujo.reconfigure(encoding='utf-8', errors='replace')

    if a.instalar:
        ganchos = Path(git('rev-parse', '--path-format=absolute', '--git-common-dir').strip()) / 'hooks'
        ganchos.mkdir(exist_ok=True)
        destino = ganchos / 'pre-push'
        previo = destino.read_text(encoding='utf-8', errors='replace') if destino.exists() else ''
        if previo and not re.search(r'puerta_previa\.py|Puerta local automatica|antes_de_push\.py', previo):
            print(f'ya hay un pre-push que no es este: {destino}; no lo piso', file=sys.stderr)
            return 1
        destino.write_text(GANCHO, encoding='utf-8', newline='\n')
        destino.chmod(0o755)
        print(f'gancho instalado: {destino}')
        return 0

    raiz = raiz_actual()
    rutas, nuevos = tocados(a.base, raiz)
    elegidos = elegir(rutas, raiz, tuple(nuevos))
    print(f'puerta previa: {len(rutas)} ficheros cambiados, {len(elegidos)} contratos afectados')
    limite = umbral(a.j, duracion_media())
    if not a.completa and len(elegidos) > limite:
        print(f'más de {limite} contratos (umbral: {PRESUPUESTO_S} s x {a.j} hilos / {duracion_media():.0f} s por '
              'contrato); en local lo tocado, ANTES DE CADA PUSH y lo que nombra lo tocado hasta el umbral (--completa para todo)')
        elegidos, delegados = recortar(elegidos, raiz, limite)
        print(f'RESTO DELEGADO A ACTIONS ({delegados} contratos)')
    for c, motivo in elegidos.items():
        print(f'  {c}  ({motivo})')
    if a.lista or not elegidos:
        return 0

    fallos, sin_recomendaciones, lentos, duraciones, heredados = [], [], [], [], []
    limite_s = time.monotonic() + TOPE_S if TOPE_S else None

    def correr(contrato: str) -> tuple[str, int, float, str]:
        if limite_s and time.monotonic() > limite_s:
            return contrato, 124, 0.0, f'sin empezar: agotados los {TOPE_S} s de la tanda'
        return correr_uno(contrato, arbol, Path(tmp) / 'pytest')

    with tempfile.TemporaryDirectory(prefix='puerta-previa-', ignore_cleanup_errors=True) as tmp:
        (Path(tmp) / 'pytest').mkdir()
        arbol = raiz
        if not (raiz / 'data').is_dir() or not (raiz / 'assets').is_dir():
            t = time.monotonic()
            # Fuera del temporal, como un checkout normal: hay contratos que comprueban que el repo no está en TEMP.
            comun = Path(git('rev-parse', '--path-format=absolute', '--git-common-dir', cwd=raiz).strip())
            arbol = arbol_de_prueba(raiz, comun.parent / '.worktrees' / f'puerta-previa-{os.getpid()}')
            print(f'worktree ligero: árbol de prueba con data/ y assets/ montado en {time.monotonic() - t:.0f} s')
        try:
            with cf.ThreadPoolExecutor(max_workers=max(1, a.j)) as pool:
                for contrato, rc, segundos, salida in pool.map(correr, elegidos):
                    print(f'{"ok " if rc == 0 else "FALLA"} {segundos:5.0f} s  {contrato}')
                    if rc != 124:
                        duraciones.append(segundos)
                    if rc == 124:
                        lentos.append(contrato)
                    elif rc and (arbol != raiz and PIDE_RECOMENDACIONES.search(salida)
                                 or (solo_falta_lo_generado(salida) if a.contra_base
                                     else LEE_GENERADO.search(salida))):
                        sin_recomendaciones.append((contrato, salida))
                    elif rc:
                        fallos.append((contrato, salida))
            if fallos and a.contra_base:
                (Path(tmp) / 'pytest-base').mkdir()
                heredados = ya_fallaban(fallos, raiz, a.base, Path(tmp))
                fallos = [f for f in fallos if f[0] not in heredados]
        finally:
            if arbol != raiz:
                git('worktree', 'remove', '--force', str(arbol), cwd=raiz)
    if len(duraciones) >= 5:                  # con pocos contratos la media no dice nada del resto
        anotar_duraciones(duraciones)
    for contrato, salida in fallos:
        print(f'\n===== {contrato} =====\n{salida[-4000:]}')
    if heredados:
        print(f'\n::warning::{len(heredados)} contrato(s) ya fallan en {a.base} y no los rompe esta PR: {", ".join(heredados)}')
    if sin_recomendaciones:
        print(f'\naviso: {len(sin_recomendaciones)} contrato(s) leen lo generado, que en local puede ir por detrás '
              f'de main; los comprobará la CI: {", ".join(c for c, _ in sin_recomendaciones)}')
        for contrato, salida in sin_recomendaciones:      # con el motivo: sin él, un fallo de la PR pasa por «lo generado»
            print(f'\n----- {contrato} (aviso) -----\n{salida[-1500:]}')
    if lentos:
        print(f'\naviso: {len(lentos)} contrato(s) sin terminar en {PLAZO_S} s; los comprobará la CI: '
              f'{", ".join(lentos)}')
    if fallos:
        print(f'\npuerta previa: {len(fallos)} contrato(s) fallan; arréglalos antes del push '
              '(la CI los correrá igual y la vuelta cuesta ~30 min).', file=sys.stderr)
        return 1
    print('puerta previa: todo en verde')
    return 0


if __name__ == '__main__':
    sys.exit(main())
