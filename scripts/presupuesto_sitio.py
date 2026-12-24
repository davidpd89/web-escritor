"""Presupuesto del sitio publicado (R5-1, .ci/fable-direccion-2026-11-18.md §2.0).

GitHub Pages admite 1 GB por sitio y cada libro añade su ficha. El despliegue mide el artefacto construido y no sube
uno de más de 900 MB; publica la medida como artefacto de Actions «presupuesto-sitio». La carga nocturna la descarga
y solo da de alta los libros que caben por debajo de 850 MB (los de fecha más cercana: los elige
`catalogo_amazon.priorizar`). Sin medida no hay altas: se falla cerrado.

El tope de 250 altas por día (18/11) racionaba el espacio cuando las portadas iban en el artefacto (~100 KB por libro).
Con las portadas en el almacén el freno que importa es el espacio medido: un tope fijo dejaba 9.600 libros ya
encontrados esperando mientras sobraban 400 MB (27/11). Queda como opción: READING_TOPE_ALTAS_DIA=N; vacío o 0 = sin
tope.

Tras el corte del apex (docs/CLOUDFLARE-WORKERS-REPARTO.md) el dominio lo sirven los Workers, que no tienen tope de
tamaño total: el límite es de ficheros por Worker y lo reparte `reparto_workers.py`. Entonces ni el despliegue falla
por pasar de 900 MB ni la carga frena por espacio (02/12: con 881 MB la carga llevaba noches con cupo 0 sin fallar).
El corte lo marca el propio plan (`host` igual a `zona` y `bloqueante`), así basta un cambio de configuración.
Para el presupuesto, además, el apex no puede seguir en Pages: si el primer despliegue tras el cambio falla y
repone el DNS, el plan dice «primario» pero Pages sirve el dominio, y la carga tiene que seguir frenando
(`primario_efectivo`).

    python scripts/presupuesto_sitio.py medir --dist .preview-dist --out presupuesto-sitio.json
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import gh_listas  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MB = 1024 * 1024
MAX_MB = 900        # el despliegue falla por encima
FRENO_MB = 850      # la carga deja de dar altas por encima
LEDGER = 'altas-por-dia.json'  # en el estado de la carga (catalogo_estado.FILES)
ARTEFACTO = 'presupuesto-sitio'
PLAN_WORKERS = ROOT / 'config' / 'workers-reparto.json'
SIN_FRENO = 10 ** 9  # cupo cuando el espacio no limita (Workers primario)


def workers_primario(plan_path=PLAN_WORKERS):
    """True si el dominio propio lo sirven los Workers (corte del apex hecho). Un plan ilegible = Pages manda."""
    try:
        plan = json.loads(Path(plan_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return (isinstance(plan, dict) and bool(plan.get('host')) and plan.get('host') == plan.get('zona')
            and plan.get('bloqueante') is True)


DOMINIO = 'davidportodiaz.com'
_HOST = re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*davidportodiaz\.com')


def host_propio(host):
    """Solo se consulta el dominio propio o un subdominio suyo (Sonar S5144: el host sale de un fichero)."""
    return isinstance(host, str) and _HOST.fullmatch(host) is not None


_SONDAS = {DOMINIO: f'https://{DOMINIO}/version.json', f'www.{DOMINIO}': f'https://www.{DOMINIO}/version.json'}


def sirve_pages(host, abrir=urllib.request.urlopen):
    """True si GitHub Pages contesta por `host` (cabecera x-github-request-id o server GitHub.com). Solo una respuesta
    correcta sin cabeceras de GitHub prueba el corte: sin respuesta o con error HTTP (un 502 de Cloudflare no lleva
    cabeceras de GitHub, CodeRabbit en #1825) es inconcluso y devuelve True, el freno de espacio sigue (fallar
    cerrado). Un host ajeno no se consulta y también frena."""
    url = _SONDAS.get(host) if host_propio(host) else None  # URL constante: nunca se arma con el host (S5144)
    if url is None:
        return True
    try:
        with abrir(urllib.request.Request(url, method='HEAD',
                                          headers={'User-Agent': 'presupuesto-sitio'}), timeout=20) as r:
            cab = {k.lower(): v for k, v in r.headers.items()}
    except (OSError, ValueError):  # URLError y HTTPError son OSError: inconcluso
        return True
    return 'x-github-request-id' in cab or cab.get('server', '').lower().startswith('github')


def primario_efectivo(plan_path=PLAN_WORKERS, abrir=urllib.request.urlopen):
    """Workers primario según el plan y además el apex ya no lo sirve Pages. Es lo que decide el freno de la carga."""
    if not workers_primario(plan_path):
        return False
    host = json.loads(Path(plan_path).read_text(encoding='utf-8'))['host']
    if sirve_pages(host, abrir):
        print(f'::warning::El plan dice Workers primario pero {host} lo sigue sirviendo Pages (corte sin completar): '
              'se aplica el freno de espacio.', flush=True)
        return False
    return True


def publicados(catalogo):
    return sum(1 for libro in catalogo.get('libros', []) if libro.get('estado') == 'publicado')


def medir(dist, catalogo):
    dist = Path(dist)
    por_carpeta, total, ficheros = {}, 0, 0
    for path in dist.rglob('*'):
        if not path.is_file():
            continue
        size = path.stat().st_size
        rel = path.relative_to(dist).parts
        carpeta = rel[0] if len(rel) > 1 else '.'
        por_carpeta[carpeta] = por_carpeta.get(carpeta, 0) + size
        total += size
        ficheros += 1
    libros = publicados(catalogo)
    return {'bytes': total, 'ficheros': ficheros,
            'por_carpeta': dict(sorted(por_carpeta.items(), key=lambda kv: -kv[1])),
            'libros': libros, 'coste_por_libro': total // libros if libros else 0}


def comprobar(medida, max_mb=MAX_MB):
    if medida['bytes'] > max_mb * MB:
        return [f"El sitio ocupa {medida['bytes'] / MB:.0f} MB (> {max_mb} MB): Pages admite 1 GB"]
    return []


def tope_dia(env=None):
    """Tope opcional de altas por día (READING_TOPE_ALTAS_DIA). None = sin tope; un valor raro también."""
    valor = (os.environ if env is None else env).get('READING_TOPE_ALTAS_DIA', '').strip()
    try:
        n = int(valor)
    except ValueError:
        return None
    return n if n > 0 else None


def por_espacio(medida, libros_ahora, freno_mb=FRENO_MB):
    """Libros que caben por debajo del freno. Los publicados desde la medida cuentan a su coste medio."""
    if not medida or not medida.get('coste_por_libro'):
        return 0
    coste = medida['coste_por_libro']
    estimado = medida['bytes'] + max(0, libros_ahora - medida['libros']) * coste
    return max(0, freno_mb * MB - estimado) // coste


def altas_max(medida, libros_ahora, hechas_hoy, tope=None, freno_mb=FRENO_MB):
    """Libros nuevos que caben hoy: el espacio manda; `tope` (por día, opcional) solo si se pide."""
    libres = por_espacio(medida, libros_ahora, freno_mb)
    return libres if tope is None else max(0, min(tope - hechas_hoy, libres))


CLAVES = ('bytes', 'libros', 'coste_por_libro')


def valida(medida):
    """La medida si trae sus cifras como enteros no negativos; si no, None (sin medida no hay altas)."""
    if not isinstance(medida, dict):
        return None
    for clave in CLAVES:
        valor = medida.get(clave)
        if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
            return None
    return medida


def leer_medida(path):
    try:
        return valida(json.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return None


def ultima_medida(runs=5):
    """La medida del último despliegue terminado que la trae (gh); None si no hay ninguna legible.

    Cuenta también un despliegue fallido: el que no subió por pasar de 900 MB es justo la medida que frena las altas."""
    gh_exe = shutil.which('gh')  # ruta completa: sin búsqueda en PATH al lanzar
    if not gh_exe:
        return None
    try:
        def gh(*args):
            return subprocess.run([gh_exe, *args], cwd=ROOT, capture_output=True, text=True, check=True, timeout=60).stdout
        ids = [str(r['databaseId']) for r in gh_listas.ultimas(  # ventana a propósito: los últimos `runs` despliegues
            gh, 'run', 'list', '--workflow', 'deploy-pages.yml', '--status', 'completed', '--json', 'databaseId', n=runs)]
    except (OSError, subprocess.SubprocessError):
        return None
    for run in ids:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                got = subprocess.run([gh_exe, 'run', 'download', run, '-n', ARTEFACTO, '-D', tmp],
                                     cwd=ROOT, capture_output=True, text=True, check=False, timeout=120)
            except (OSError, subprocess.SubprocessError):
                continue
            path = Path(tmp) / f'{ARTEFACTO}.json'
            medida = leer_medida(path) if got.returncode == 0 else None
            if medida:
                return medida
    return None


def _ledger(work):
    """Altas por día. Un fichero ilegible o con cifras raras no tumba la carga: se queda lo válido."""
    try:
        datos = json.loads((Path(work) / LEDGER).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(datos, dict):
        return {}
    return {dia: n for dia, n in datos.items() if isinstance(n, int) and not isinstance(n, bool) and n >= 0}


def cupo_de_hoy(work, day, libros_ahora, primario=None):
    if primario_efectivo() if primario is None else primario:
        tope, hechas = tope_dia(), _ledger(work).get(day, 0)
        cupo = SIN_FRENO if tope is None else max(0, tope - hechas)
        print(f'Presupuesto del sitio: Workers primario, sin freno de espacio ({"sin tope" if tope is None else f"tope {tope}, hechas hoy {hechas}"})',
              flush=True)
        return cupo
    medida = ultima_medida()
    tope, hechas = tope_dia(), _ledger(work).get(day, 0)
    libres = por_espacio(medida, libros_ahora)
    cupo = altas_max(medida, libros_ahora, hechas, tope)
    if not medida:
        causa = 'sin medida del último despliegue'
    elif cupo < libres:
        causa = f'tope READING_TOPE_ALTAS_DIA={tope}, hechas hoy {hechas}'
    else:
        causa = f'espacio: {libres} libros caben bajo {FRENO_MB} MB'
    print(f'Presupuesto del sitio: {cupo} altas posibles hoy ({causa})', flush=True)
    return cupo


def motivo_sin_cupo(work, day, _libros_ahora=None, primario=None):
    """Por qué hoy no caben altas: 'tope' (READING_TOPE_ALTAS_DIA alcanzado, decisión propia, no es sitio lleno),
    'sin-medida' o 'espacio'. Solo 'espacio' y 'sin-medida' piden el corte a Workers."""
    tope, hechas = tope_dia(), _ledger(work).get(day, 0)
    if tope is not None and hechas >= tope:
        return 'tope'
    if primario_efectivo() if primario is None else primario:
        return 'tope'
    return 'espacio' if ultima_medida() else 'sin-medida'


PUBLICADAS = '_publicadas'  # {día: altas que llegaron a main}; _ledger lo salta (no es un entero)
LOTE_CARGA = re.compile(r'automation/reading-catalogue-(\d{4}-\d{2}-\d{2})-[A-Za-z0-9-]+')  # = OWN_BATCH
INCORPORA = re.compile(r'Incorpora (\d+) ediciones')


def _crudo(work):
    try:
        datos = json.loads((Path(work) / LEDGER).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def publicadas(work):
    """Altas que llegaron a main por día de carga (lo que vio la última `anotar`); {} si no consta."""
    datos = _crudo(work).get(PUBLICADAS)
    return {d: n for d, n in datos.items() if isinstance(n, int) and not isinstance(n, bool)} if isinstance(datos, dict) else {}


def publicadas_en_main(gh=None):
    """{día: altas} de las PR de carga fusionadas en main (fecha de la rama, «Incorpora N ediciones» del cuerpo).

    24/12: altas-por-dia contaba 353 y 978 altas del 22 y 23/12 que nunca llegaron a main: guardadas no es publicadas.
    None si gh no responde: se conserva lo anterior."""
    def _gh(*args):
        return subprocess.run(['gh', *args], capture_output=True, text=True, check=True, timeout=120).stdout
    try:
        prs = json.loads((gh or _gh)('pr', 'list', '--state', 'merged', '--base', 'main', '--search',
                                     'head:automation/reading-catalogue-', '--json', 'headRefName,body',
                                     '-L', '40') or '[]')
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    dias = {}
    for pr in prs:
        lote, n = LOTE_CARGA.fullmatch(pr.get('headRefName') or ''), INCORPORA.search(pr.get('body') or '')
        if lote:
            dias[lote.group(1)] = dias.get(lote.group(1), 0) + (int(n.group(1)) if n else 0)
    return dias


def anotar(work, day, altas, publicadas_main=None):
    """Suma las altas GUARDADAS de la noche (las que cuenta el cupo); guarda solo los últimos 14 días.

    Las publicadas (lo que llegó a main) van aparte, en `_publicadas`, con `publicadas_main` si se pudo leer.
    Se escribe aparte y se sustituye de una vez: un corte a mitad no deja un registro truncado que mañana valdría
    como vacío y doblaría el cupo de la noche."""
    ledger = _ledger(work)
    ledger[day] = ledger.get(day, 0) + altas
    ledger = dict(sorted(ledger.items())[-14:])
    previas = publicadas(work) if publicadas_main is None else publicadas_main
    import datetime
    limite = (datetime.date.fromisoformat(max(ledger)) - datetime.timedelta(days=13)).isoformat()
    previas = {d: n for d, n in previas.items() if d >= limite}  # los mismos 14 días por fecha
    if previas:
        ledger[PUBLICADAS] = dict(sorted(previas.items()))
    Path(work).mkdir(parents=True, exist_ok=True)
    destino = Path(work) / LEDGER
    tmp = destino.with_name(destino.name + '.tmp')
    tmp.write_text(json.dumps(ledger, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, destino)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Presupuesto del sitio publicado')
    sub = parser.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('medir')
    m.add_argument('--dist', default='.preview-dist')
    m.add_argument('--catalogo', default=str(ROOT / 'data/reading-catalogue.json'))
    m.add_argument('--out', default=f'{ARTEFACTO}.json')
    m.add_argument('--max-mb', type=int, default=MAX_MB)
    args = parser.parse_args(argv)
    medida = medir(args.dist, catalogue_store.load(args.catalogo))
    Path(args.out).write_text(json.dumps(medida, indent=2) + '\n', encoding='utf-8')
    print(f"Sitio: {medida['bytes'] / MB:.1f} MB, {medida['ficheros']} ficheros, {medida['libros']} libros, "
          f"{medida['coste_por_libro'] / 1024:.1f} KB por libro")
    if workers_primario():
        print('Workers primario: el tope de 1 GB de Pages ya no limita el sitio (solo ficheros por Worker)')
        return 0
    errores = comprobar(medida, args.max_mb)
    for error in errores:
        print(f'::error::{error}')
    return 1 if errores else 0


if __name__ == '__main__':
    sys.exit(main())
