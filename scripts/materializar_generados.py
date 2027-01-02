"""Única fuente de la cadena de builders que materializa lo generado (fichas, editoriales, orden, shell, sitemap, Pagefind).

Antes cada llamador (carga, rebase-regenerando, merge-main) copiaba la lista y el orden; una copia olvidó registrar
las fichas nuevas antes de los builders que leen `git ls-files` (site-shell, Pagefind) y las dejaba fuera del índice.

    python scripts/materializar_generados.py            # construye y comprueba
    python scripts/materializar_generados.py --check    # solo comprueba que lo versionado está al día
    python scripts/materializar_generados.py --solo-construir   # CI (.github/actions/materializar): sin comprobar
    python scripts/materializar_generados.py --asegurar   # antes de una suite: construye solo si hace falta
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # importable con importlib desde tests/
import git_estado  # noqa: E402
from cerrojo_build_pesado import cerrojo  # noqa: E402  (un solo build pesado a la vez entre worktrees)

ROOT = Path(__file__).resolve().parents[1]

# Salidas de los builders. Los datos (data/**, assets/reading-covers/**) NO están aquí: un conflicto en ellos es real.
GENERADOS = (
    'pagefind/*', 'recomendaciones/*.html', 'editoriales/*.html', 'editoriales-sitemap.xml', 'sitemap*.xml',
    'assets/page-order.generated.js', 'recomendaciones/page-order/*', 'editoriales/editoriales-data.json', 'recomendaciones/llms.txt', 'recomendaciones/llms/*',
    'recomendaciones/ofertas.json', 'recomendaciones/ofertas-estado.json', 'recomendaciones/indice-catalogo.json', 'recomendaciones/indice-catalogo-vista.json', 'recomendaciones/indice-catalogo-resto.json', 'recomendaciones/indice-textos.json', 'recomendaciones/indice-autores.json', 'recomendaciones/indice-autores-textos.json', 'recomendaciones/indice-editoriales.json', 'recomendaciones/indice-editoriales-textos.json', 'recomendaciones/indice-sagas.json', 'recomendaciones/indice-sagas-textos.json', 'recomendaciones/indice-traductores.json', 'recomendaciones/indice-traductores-textos.json', 'recomendaciones/indice-ilustradores.json', 'recomendaciones/indice-ilustradores-textos.json', 'recomendaciones/indice-narradores.json', 'recomendaciones/indice-narradores-textos.json', 'recomendaciones/indice-actores.json', 'recomendaciones/indice-actores-textos.json', 'recomendaciones/indice-directores.json', 'recomendaciones/indice-directores-textos.json', 'recomendaciones/indice-musicos.json', 'recomendaciones/indice-musicos-textos.json', 'recomendaciones/indice-pantalla.json', 'recomendaciones/indice-pantalla-textos.json', 'recomendaciones/tarjetas/*.json', 'recomendaciones/bot-books.json', 'recomendaciones/menu.json', 'recomendaciones/bot-books/*', 'recomendaciones/proximos-lanzamientos.ics', 'recomendaciones/*.xml',
)
# Hasta aquí se crean rutas nuevas; los siguientes leen `git ls-files` y necesitan verlas registradas.
CREAN_RUTAS = (
    ('build-reading-catalogue.py',),
    ('build-bot-index.py',),
    ('build-editoriales.py', '--data', 'data/editoriales.json', '--output', '.'),
    # El radar depende del día (plazos): sin esto el despliegue de las 00:05 de Madrid publicaba el JSON/ICS/HTML
    # del commit y una convocatoria que vencía ayer seguía publicada hasta que radar-clock-refresh fusionaba (17/12:
    # Post-deploy deep audit rojo, «diversidad-entre-piratas-2026: expired»). Sin --today manda site_today()/CATALOGO_HOY.
    ('build-radar-opportunities.py', '--data', 'data/radar-opportunities.json', '--out', 'convocatorias-escritores'),
    # El Atlas enlaza libros y autores del catálogo: sin esto seguía enlazando los retirados tras cada carga (27/12: 25 enlaces rotos).
    ('build-atlas-pages.py', '--data', 'data/atlas/catalogue.json', '--root', '.'),
    ('build-page-order.py',),
)
INDEXAN = (
    ('build-site-shell.py',),
    ('build-sitemap.py',),
    ('build-pagefind-index.py',),
)
BUILDERS = CREAN_RUTAS + INDEXAN
BUSCADOR = 'build-pagefind-index.py'
CHECKS = ('build-reading-catalogue.py', 'build-bot-index.py', 'build-page-order.py', 'build-site-shell.py', 'build-sitemap.py',
          'build-pagefind-index.py')
RUTAS_NUEVAS = ('recomendaciones', 'editoriales', 'mapa-del-sitio')
# Entradas de los builders: la misma lista que la clave de caché de .github/actions/materializar (lo comprueba un test).
# Es el cierre exacto de imports de BUILDERS, no un glob ancho: con 'scripts/reading*.py', tocar reading-texts.py (que
# solo escribe data/) contaba como «main cambió entradas» y el radar abortaba con StaleMerge tras 75 min de CI.
# tests/test_materializar_generados.py recalcula el cierre y falla si un builder importa algo que no está aquí.
FUENTES = ('data/**', 'scripts/build-*.py', 'scripts/materializar_generados.py', 'scripts/arbol_publicado.py', 'scripts/campos_ficha_amazon.py', 'scripts/check-copy-tildes.py',
           'scripts/genre_families.py', 'scripts/generos_jerarquia.py', 'config/generos-jerarquia.json', 'config/generos-a-amazon.json', 'config/categorias-amazon-seo.json', 'scripts/git_estado.py', 'scripts/portada_provisional.py', 'scripts/autopublicados-con-pagina.json', 'scripts/reading_autopublicado.py', 'scripts/orden_sagas.py', 'scripts/coherencia_sagas.py', 'scripts/huella_assets.py', 'scripts/precarga_letras.py', 'scripts/minificar_assets.py', 'scripts/reading_author_links.py', 'scripts/idiomas_libro.py',
           'scripts/reading_catalogue_store.py', 'scripts/reading_cover_store.py',
           'scripts/reading_catalogue_publishers.py', 'scripts/author_names.py', 'scripts/cerrojo_build_pesado.py','scripts/fecha_es.py', 'scripts/idiomas_libro.py', 'scripts/panel_catalogo.py', 'scripts/registro_contenido.py', 'scripts/miles_es.py', 'scripts/reading_intake_core.py', 'scripts/reading_publisher_links.py',
           'scripts/editoriales_wikidata.py', 'scripts/editoriales_logos.py', 'scripts/mercado_edicion.py', 'scripts/entrevistas.py', 'scripts/entrevista_cuestionario.py', 'scripts/entrevista_paginas.py', 'scripts/lugares_libro.py', 'scripts/tarjetas_compartir.py', 'scripts/recursos_oficiales.py', 'scripts/reparto.py', 'scripts/reading_grupo_sello.py', 'scripts/texto_sin_puestos.py', 'scripts/texto_fuentes.py', 'scripts/reading_taxonomy.py', 'scripts/edicion_especial.py', 'scripts/amazon_rutas_catalogo.py', 'scripts/canales_comunidad.py', 'scripts/coherencia_clasificacion.py', 'scripts/pruebas_amazon.py', 'scripts/extras_amazon.py', 'scripts/obras_pantalla.py', 'scripts/oficios_libro.py', 'scripts/premios_libros.py', 'config/premios-literarios.json', 'scripts/reading_titles.py', 'scripts/reading_evidence.py', 'scripts/seo_grupos.py', 'scripts/site_clock.py', 'scripts/site_shell.py', 'scripts/sitemap_urls.py', 'scripts/precarga_letras.py',
           'scripts/templates/**', 'assets/reading-market.json',  # puestos de venta: portada de cada género (P10-3)
           '**/*.html.tmpl', '**/*.html')
TESTIGO = 'assets/page-order.generated.js'   # si está versionado, lo generado sigue en git (antes del corte)
HUELLA = Path('.local') / 'materializado.huella'
# Huella del árbol DESPUÉS de construir. La cadena reescribe ficheros versionados que también son fuente (las
# convocatorias del día, ver DEL_DIA): con la caché restaurada el árbol ya no tiene la huella con la que se construyó.
HUELLA_DESPUES = Path('.local') / 'materializado.despues.huella'


# Páginas escritas a mano dentro de carpetas generadas: son fuente y se versionan (.gitignore las niega con `!`).
# Una página nueva a mano en recomendaciones/ o editoriales/ va aquí y en .gitignore; si no, `git add` la rechaza.
A_MANO = (
    'recomendaciones/magia-con-coste/index.html', 'recomendaciones/politica-de-recomendaciones/index.html',
    'recomendaciones/portal-fantasy-espanol/index.html',
)
# Versionados pero reescritos en parte por los builders sobre lo escrito a mano: el catálogo rehace las entradas
# reading-* del registro (atlas y soporte añaden las suyas) y el bloque de fichas del mapa del sitio. Se versionan,
# pero un conflicto en ellos se resuelve con main y se regenera.
REGENERADOS_VERSIONADOS = ('data/content-registry.json', 'mapa-del-sitio/index.html')
# Páginas versionadas que un builder secundario reescribe enteras (rebase-regenerando.SECUNDARIOS las rehace tras el
# rebase). 25/12, #3055: la PR diaria del directorio del Atlas chocaba con main en atlas-literario/index.html (nuevo
# ?v= del CSS) y regenerar-pr abortaba con «Conflictos que no son generados», sin nada que mirar a mano.
REGENERADAS_POR_SECUNDARIOS = ('atlas-literario/index.html', 'atlas-literario/*/index.html')
# Las convocatorias dependen del día y build-radar-opportunities.py las reescribe en cada montaje (también al desplegar).
DEL_DIA = ('convocatorias-escritores/index.html', 'convocatorias-escritores/opportunities.json',
           'convocatorias-escritores/deadlines.ics')


def generado(path: str) -> bool:
    """Salida de un builder que no se versiona (.gitignore dice lo mismo)."""
    return path not in A_MANO and any(fnmatch.fnmatch(path, patron) for patron in GENERADOS)


def regenerable(path: str) -> bool:
    """Un conflicto aquí se resuelve con la versión de main y se reconstruye, no lo mira una persona."""
    return (generado(path) or path in REGENERADOS_VERSIONADOS
            or any(fnmatch.fnmatch(path, patron) for patron in REGENERADAS_POR_SECUNDARIOS))


def rehecho(path: str) -> bool:
    """Lo reescribe cada montaje, también el del despliegue: que una carga no lo suba no pierde nada."""
    return regenerable(path) or path in DEL_DIA


def entrada(path: str) -> bool:
    """Ruta que alimenta (o es) lo generado: si cambia, los artefactos que publica la carga ya no la reflejan."""
    return generado(path) or any(fnmatch.fnmatch(path, patron) or fnmatch.fnmatch(path, patron.replace('**/', ''))
                                 for patron in FUENTES)


def _stderr_propio():
    """stderr de este proceso, explícito. Con el heredado por defecto, en Windows el error del builder se perdía cuando
    quien nos lanzó captura stderr (el refresco social: 17/12, tres días de «materializar falló» sin causa). Sin fileno()
    (pytest con captura en memoria) se hereda como antes."""
    try:
        sys.stderr.fileno()
    except (AttributeError, ValueError, OSError):
        return None
    return sys.stderr


AVISO_GIB = 10


def _medida(inicio: float) -> str:
    """Duración del paso y, en Linux, la memoria máxima de los hijos hasta ahora.

    El 29/12 la máquina de CI murió a media construcción en tres PR y un job cortado no deja registro: la única forma
    de saber si va justa de memoria es apuntarlo en las construcciones que sí acaban."""
    texto = f'{time.monotonic() - inicio:.0f} s'
    try:
        import resource
    except ImportError:  # Windows
        return texto
    gib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024 ** 2
    if gib > AVISO_GIB:  # anotación visible en la PR antes de que una carga deje la máquina sin memoria
        print(f'::warning title=Construcción justa de memoria::{gib:.1f} GiB (aviso a partir de {AVISO_GIB}; '
              'la máquina tiene 16)', flush=True)
    return f'{texto}, memoria máxima {gib:.1f} GiB'


def _py(root: Path, script: str, *args: str) -> None:
    inicio = time.monotonic()
    print('  ' + ' '.join((script, *args)), flush=True)
    sys.stderr.flush()
    subprocess.run([sys.executable, 'scripts/' + script, *args], cwd=root, check=True, stderr=_stderr_propio())
    print(f'    {script}: {_medida(inicio)}', flush=True)


def registrar_rutas_nuevas(root: Path = ROOT) -> list[str]:
    """`git add -N` de las páginas nuevas: ls-files las ve sin meter su contenido en el índice."""
    # -z: sin él git entrecomilla las rutas con tildes («"recomendaciones/ni\303\261o.html"») y no acaban en .html.
    nuevas = subprocess.run(['git', 'ls-files', '-z', '--others', '--exclude-standard', '--', *RUTAS_NUEVAS],
                            cwd=root, capture_output=True, text=True, check=True, encoding='utf-8').stdout.split('\0')
    nuevas = [p for p in nuevas if p.endswith('.html')]
    if nuevas:
        git_estado.registrar_intencion(root, nuevas)   # por stdin: decenas de miles de rutas no dan E2BIG
    return nuevas


def asegurar_dependencias(root: Path = ROOT) -> None:
    """La cadena importa Pillow (build-reading-catalogue.py). Tras el corte, cualquier job que lea el árbol publicado
    construye, también los que no instalan requirements: se instala aquí, en un solo sitio, con los mismos hashes que el
    despliegue. PIP_BREAK_SYSTEM_PACKAGES: el python3 del sistema del runner es «externally managed» (PEP 668)."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        print('  pip install scripts/requirements.txt (falta Pillow)', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--only-binary', ':all:', '--require-hashes',
                        '--requirement', 'scripts/requirements.txt'], cwd=root, check=True,
                       env={**os.environ, 'PIP_BREAK_SYSTEM_PACKAGES': '1'})
    # La cadena termina en build-pagefind-index.py, que usa el binario de npm (npx --no-install). 07/12: check-links y
    # check-asset-versions se materializan solos vía arbol_publicado sin npm ci y caían en Pagefind. Mismo criterio que
    # Pillow: lo instala la cadena, no cada job.
    binario = root / 'node_modules' / '.bin' / ('pagefind.cmd' if os.name == 'nt' else 'pagefind')
    if not binario.exists() and (root / 'package-lock.json').exists():
        print('  npm ci (falta el binario de Pagefind)', flush=True)
        subprocess.run(['npm.cmd' if os.name == 'nt' else 'npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund'],
                       cwd=root, check=True)


def construir(root: Path = ROOT, antes_de_indexar=None, indexan=INDEXAN, crean=CREAN_RUTAS) -> None:
    asegurar_dependencias(root)
    for script, *args in crean:
        _py(root, script, *args)
    (antes_de_indexar or registrar_rutas_nuevas)(root)
    for script, *args in indexan:
        _py(root, script, *args)


def _git(root: Path, *args: str) -> str:
    # check=True: si git falla, la huella saldría de un conjunto vacío (siempre la misma) y lo generado se daría
    # por al día sin estarlo. Mejor fallar que adivinar, como `versionado`.
    return subprocess.run(['git', *args], cwd=root, capture_output=True, text=True, encoding='utf-8',
                          check=True).stdout


def huella(root: Path = ROOT) -> str:
    """Hash del día de Madrid y de las fuentes versionadas (ruta + contenido). Lo generado no entra aunque viva en data/.

    El día entra porque los builders lo leen (novedades, próximos lanzamientos): lo de ayer no está al día hoy.
    """
    import hashlib
    import site_clock
    h = hashlib.sha256(site_clock.site_today().isoformat().encode() + b'\0')
    for path in sorted(p for p in _git(root, 'ls-files', '-z', '--', *(':(glob)' + f for f in FUENTES)).split('\0')
                       if p and not regenerable(p)):
        h.update(path.encode() + b'\0' + (root / path).read_bytes() + b'\0')
    return h.hexdigest()


def versionado(root: Path = ROOT) -> bool:
    """¿Sigue lo generado en git (antes del corte)? Si git no responde, lanza: mejor fallar que adivinar."""
    salida = subprocess.run(['git', 'ls-files', '-z', '--', TESTIGO], cwd=root, capture_output=True, text=True,
                            encoding='utf-8', check=True).stdout
    return bool(salida.strip())


def _a_github_output(clave: str, valor: bool) -> None:
    salida = os.environ.get('GITHUB_OUTPUT')
    if salida:
        with open(salida, 'a', encoding='utf-8') as f:
            f.write(f"{clave}={'true' if valor else 'false'}" + chr(10))


def asegurar(root: Path = ROOT) -> bool:
    """Deja lo generado al día antes de una suite que lo lee; devuelve si construyó.

    Mientras lo generado esté versionado (antes del corte) no hace nada: el checkout ya lo trae. Tras el corte,
    construye solo si cambiaron las fuentes desde la última vez (huella en .local/), así los tests no tienen que
    construir cada uno en un directorio temporal: se materializa una vez, igual que en CI con la acción.
    """
    if versionado(root):
        return False
    actual, marca = huella(root), root / HUELLA
    despues = root / HUELLA_DESPUES
    if (root / TESTIGO).exists() and any(m.exists() and m.read_text(encoding='utf-8') == actual for m in (marca, despues)):
        return False
    print('Materializando lo generado (cambiaron las fuentes)…', flush=True)
    construir(root)
    marca.parent.mkdir(parents=True, exist_ok=True)
    marca.write_text(actual, encoding='utf-8')
    # 31/12: cada despliegue entre medianoche y el refresco del radar restauraba la caché buena y lo rehacía todo (22 min).
    despues.write_text(huella(root), encoding='utf-8')
    return True


def comprobar(root: Path = ROOT, assets: bool = True, sin: tuple = ()) -> None:
    for script in CHECKS:
        if script not in sin:
            _py(root, script, '--check')
    if assets:
        _py(root, 'check-asset-versions.py')


def main(argv: list[str]) -> int:
    if '--versionado' in argv:
        # La acción materializar no restaura la caché si el checkout ya trae lo generado (CI-017: ocho restauraciones
        # inútiles, ~97 s de runner por PR en #1881).
        v = versionado()
        print(f"versionado={'true' if v else 'false'}")
        _a_github_output('versionado', v)
        return 0
    if '--huella' in argv:
        # Clave de la caché de la acción materializar: la misma huella que usa asegurar(), estable entre jobs.
        h = huella()
        print(f'huella={h}')
        salida = os.environ.get('GITHUB_OUTPUT')
        if salida:
            with open(salida, 'a', encoding='utf-8') as f:
                f.write(f'huella={h}' + chr(10))
        return 0
    with cerrojo('materializar_generados ' + ' '.join(argv)):   # RAM: 1,5 GB catálogo + 1,7 GB pagefind
        if '--asegurar' in argv:
            _a_github_output('construido', asegurar())   # la acción solo guarda caché si de verdad construyó
            return 0
        if '--check' not in argv:
            construir()
        if '--solo-construir' not in argv:
            comprobar()
        return 0


def cli(argv: list[str]) -> int:
    """main() para la línea de órdenes: un subproceso que falla acaba en UNA línea («FALLO build-x.py rc=N»), sin el
    traceback de este script. Quien captura stderr y se queda con la cola (refresh.log guarda 400 caracteres) vería
    solo ese traceback («.run(...check=True)») y no el error del builder, que va justo antes (17/12: tres días sin causa).
    """
    try:
        return main(argv)
    except subprocess.CalledProcessError as exc:
        cmd = [str(c) for c in exc.cmd] if isinstance(exc.cmd, (list, tuple)) else [str(exc.cmd)]
        paso = Path(cmd[1]).name if len(cmd) > 1 and cmd[1].endswith('.py') else ' '.join(cmd[:2])
        print(f'FALLO {paso} rc={exc.returncode}', file=sys.stderr, flush=True)
        return exc.returncode or 1


if __name__ == '__main__':
    sys.exit(cli(sys.argv[1:]))
