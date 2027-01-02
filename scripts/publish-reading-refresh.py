#!/usr/bin/env python3
"""Publish generated book updates through real CI, protected main and Pages."""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('publication', ROOT / 'scripts/publish-radar-refresh.py')
if spec is None or spec.loader is None:
    raise ImportError('no se puede cargar scripts/publish-radar-refresh.py')
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)
proceso = publication.proceso
import merge_controller  # noqa: E402 - la misma regla que el controlador: qué rama es la de la carga

EXACT = {'assets/page-order.generated.js', 'assets/reading-market.json', 'data/reading-catalogue.json', 'data/reading-classification-gpt.json', 'data/reading-classification-verdicts.json', 'data/reading-authors.json', 'data/reading-premios.json', 'data/reading-premios-palmares.json', 'data/reading-authors-wikidata.json', 'data/reading-publishers.json', 'data/reading-intake-state.json', 'data/reading-covers-store.json', 'data/reading-author-links.json', 'data/reading-amazon-audit.json', 'data/reading-pinterest-state.json', 'data/reading-quarantine.json', 'data/reading-works.json', 'data/reading-audiolibros.json',
         # reparar_en_origen.REGISTRO: la carga lo escribe al apartar un libro por una regla sin reparador (#2263).
         'data/reading-reglas-por-reparar.json',
         'data/reading-pendientes.json',  # lo leve de cada libro publicado (scripts/gravedad_contratos.py)
         # normalize-reading-authors.RETIREMENTS: fichas de autor retiradas al unificar grafías (run 50567045622, 20/12).
         'data/reading-author-retirements.json',
         'data/reading-publisher-logos.json',  # logos de las editoriales (scripts/editoriales_logos.py)
         'data/reading-personas-fotos.json',  # retratos de reparto, dirección y música (scripts/fotos_personas.py)
         'data/reading-pantalla.json',  # películas, series y bandas sonoras (scripts/libros_en_pantalla.py)
         'data/content-registry.json', 'recomendaciones/index.html', 'recomendaciones/autores/index.html',
         'recomendaciones/editoriales/index.html', 'recomendaciones/novedades-de-la-semana/index.html', 'recomendaciones/kindle/index.html', 'recomendaciones/audiolibros/index.html', 'recomendaciones/peliculas/index.html', 'recomendaciones/musica/index.html', 'recomendaciones/novedades.xml', 'recomendaciones/proximos-lanzamientos.ics', 'recomendaciones/ofertas.json', 'recomendaciones/ofertas-estado.json', 'recomendaciones/indice-catalogo.json', 'recomendaciones/indice-catalogo-vista.json', 'recomendaciones/indice-catalogo-resto.json', 'recomendaciones/indice-textos.json', 'recomendaciones/indice-autores.json', 'recomendaciones/indice-autores-textos.json', 'recomendaciones/indice-editoriales.json', 'recomendaciones/indice-editoriales-textos.json', 'recomendaciones/indice-sagas.json', 'recomendaciones/indice-sagas-textos.json', 'recomendaciones/indice-traductores.json', 'recomendaciones/indice-traductores-textos.json', 'recomendaciones/indice-ilustradores.json', 'recomendaciones/indice-ilustradores-textos.json', 'recomendaciones/indice-narradores.json', 'recomendaciones/indice-narradores-textos.json', 'recomendaciones/indice-actores.json', 'recomendaciones/indice-actores-textos.json', 'recomendaciones/indice-directores.json', 'recomendaciones/indice-directores-textos.json', 'recomendaciones/indice-musicos.json', 'recomendaciones/indice-musicos-textos.json', 'recomendaciones/indice-pantalla.json', 'recomendaciones/indice-pantalla-textos.json', 'recomendaciones/bot-books.json', 'recomendaciones/llms.txt', 'mapa-del-sitio/index.html',
         'sitemap.xml', 'editoriales-sitemap.xml', 'editoriales/index.html', 'editoriales/editoriales-data.json', 'metodologia-editorial/index.html',
         # Cifras de la web (nº de libros, autores…): build-human-site-stats.py las deriva del catálogo y las inyecta
         # en autor.html; cualquier PR que cambie el catálogo cambia estas cifras al regenerarse (#1980).
         'recomendaciones/menu.json',  # desplegables de la barra (menu_libros)
         'autor.html', 'data/site-human-stats.generated.html', 'data/site-human-stats.generated.json',
         'data/atlas-routes-manifest.json'}


def allowed_path(path):
    return path in EXACT or bool(re.fullmatch(
        r'(?:data/reading-catalogue/(?:meta|libro-categorias|libros/[0-9]{2})\.json|'
        r'recomendaciones/(?:libros|autores|editoriales|sagas|parecidos|en-pantalla|traductores|ilustradores|narradores|actores|directores|musicos|premios|proximos-lanzamientos|audiolibros|entrevistas)/(?:[a-z0-9-]+/)?index\.html|'
        r'recomendaciones/(?:(?:autores|editoriales|sagas|en-pantalla|traductores|ilustradores|narradores|actores|directores|musicos)/|(?:autores|editoriales)/[a-z0-9-]+/)?pagina/[0-9]+/index\.html|'
        r'recomendaciones/categorias/(?:[a-z0-9-]+/){0,2}index\.html|'
        r'recomendaciones/llms/[a-z0-9-]+\.txt|'
        r'recomendaciones/tarjetas/(?:(?:(?:autores|editoriales|sagas|pantalla|traductores|ilustradores|narradores|actores|directores|musicos)-)?[0-9]+|inicio-[a-z0-9-]+|buscar-[a-z0-9]{3})\.json|'  # las de autores y sellos, por orden del índice; inicio-*, la primera pulsación; buscar-*, la primera búsqueda
        r'recomendaciones/bot-books/[0-9]{2}\.json|'  # trozos del índice de bots (scripts/build-bot-index.py)
        r'editoriales/[a-z0-9-]+/index\.html|'
        r'assets/reading-covers/isbn-97[89][0-9]{10}(?:-(?:ebook|audiolibro))?(?:-v[0-9a-f]{8})?(?:-320)?\.webp|'  # formato (format_cover_path) y -vHASH (fresh_name)
        r'assets/reading-audio/[a-z0-9-]+-[a-f0-9]{12}\.mp3|'
        r'assets/pinterest/feeds/[a-z0-9-]+\.xml|'
        r'data/reading-texts/(?:isbn-97[89][0-9]{10}|lib-[0-9]{4})\.json|'
        r'data/reading-author-texts/[a-z0-9]+(?:-[a-z0-9]+)*\.json|'
        r'sitemap-[a-z0-9]+(?:-[a-z0-9]+)*\.xml|'  # hijos del índice sitemap.xml (sitemap_urls.CHILD_NAME)
        r'data/reading-publisher-texts/[a-z0-9]+(?:-[a-z0-9]+)*\.json|'
        r'data/reading-saga-texts/[a-z0-9]+(?:-[a-z0-9]+)*\.json|'
        r'data/reading-screen-texts/(?:de-)?q[0-9]+\.json|'
        # El Atlas enlaza libros: regenerar-pr.yml rehace sus páginas y la tanda de textos caía aquí (#3509, 30/12).
        r'atlas-literario/(?:[a-z0-9-]+/)?index\.html|'
        r'data/atlas/(?:libros-lugares|ciudades|ciudades-libros|ciudades-wikidata)\.json|'
        r'pagefind/[A-Za-z0-9_./-]+)', path)) and '..' not in path.split('/')


def is_worktree_root(tree):
    """True si git, ejecutado en tree, actúa sobre tree y no sobre un repositorio que lo contenga.

    El 20/11 .local/reading-texts/main se quedó sin su .git: el directorio existía, así que el reset y el clean
    cayeron sobre el repositorio padre y los textos no se publicaron hasta el 29/11.
    """
    tree = Path(tree)
    if not (tree / '.git').exists():
        return False
    # Un .git que apunta a un registro ya podado también hace fallar a git: el árbol se recrea.
    result = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=tree, capture_output=True, text=True,  # skipcq: BAN-B607 - git del PATH
                            encoding='utf-8', check=False)
    return result.returncode == 0 and Path(result.stdout.strip()).resolve() == tree.resolve()


def set_aside_lost_tree(tree):
    """Deja libre la ruta de un árbol perdido sin borrar contenido: quita el enlace a node_modules y aparta el resto."""
    tree = Path(tree)
    if not tree.exists():
        return
    link = tree / 'node_modules'
    if link.is_symlink():
        link.unlink()
    elif os.path.lexists(link) and link.resolve() != tree.resolve() / 'node_modules':
        os.rmdir(link)  # unión de Windows: se quita el enlace, nunca su destino
    if any(tree.iterdir()):
        tree.rename(tree.with_name(f'{tree.name}.perdido-{time.time_ns()}'))
    else:
        tree.rmdir()


def clean_main_tree(root, tree):
    """Árbol de origin/main limpio para publicar desde este equipo, con las dependencias de Node del checkout principal.

    git clean no toca node_modules (está ignorado) y un worktree nuevo no lo trae: sin él Pagefind no corre y la
    publicación se para. Así se paró la auditoría de Amazon del 07/11 con 603 formatos y 116 portadas ya aplicados.
    """
    def git(*args, cwd=root):
        subprocess.run(['git', *args], cwd=cwd, check=True)  # skipcq: BAN-B607 - git del PATH del runner
    # Con plazo: el 24/12 un fetch se quedó parado y la publicación de los textos esperó 77 min sin decir nada.
    # Y con reintento: el 30/12 dos fallos sueltos (128 y plazo vencido) perdieron dos publicaciones; a mano, 3 s.
    proceso.red(['git', 'fetch', '-q', 'origin', 'main'], timeout=300, intentos=3, cwd=root, check=True)
    if not is_worktree_root(tree):
        set_aside_lost_tree(tree)
        # -f: un worktree borrado a mano sigue registrado y git se niega a recrearlo en la misma ruta.
        git('worktree', 'add', '-f', '--detach', str(tree), 'origin/main')
    git('reset', '-q', '--hard', 'origin/main', cwd=tree)
    git('clean', '-qfd', cwd=tree)
    link_node_modules(tree)
    return tree


def node_modules_satisfies_lock(modules, lock):
    """True si node_modules tiene instalado todo lo que declara su lockfile, en la versión del lockfile.

    Compara el lockfile con la copia que npm deja en node_modules/.package-lock.json tras instalar. Un
    directorio node_modules que existe pero está vacío o a medias (un `npm ci` interrumpido dejó
    C:/GIT/web-escritor/node_modules como carpeta vacía) no tiene esa copia y no satisface nada. Los binarios
    de otra plataforma del lockfile son `optional` y solo se instala el del equipo, así que no se exigen.
    """
    marker = modules / '.package-lock.json'
    if not modules.is_dir() or not marker.exists():
        return False
    try:
        installed = json.loads(marker.read_text(encoding='utf-8')).get('packages', {})
        declared = json.loads(lock.read_text(encoding='utf-8')).get('packages', {})
    except (OSError, ValueError):
        return False
    for name, meta in declared.items():
        if not name or 'version' not in meta or meta.get('optional') or meta.get('extraneous'):  # npm ci no instala los sobrantes
            continue
        if installed.get(name, {}).get('version') != meta['version']:
            return False
        # La copia de npm no basta: un paquete borrado después dejaba npx sin pagefind (#1312, CodeRabbit).
        if name.startswith('node_modules/') and not (modules.parent / name / 'package.json').is_file():
            return False
    return True


def shared_node_modules(tree, checkout):
    """La instalación compartida de la versión del lockfile de `tree` (scripts/worktrees.py); nunca se reinstala encima.

    26/12/2026: se instalaba con `npm ci` en el checkout principal, cuyo lockfile viejo declaraba paquetes sobrantes y
    nunca «cuadraba»: cada publicación borraba node_modules, a veces con otra publicación usándolo (textos y Amazon,
    08:00 y 08:07), y dejaba la versión vieja (452 paquetes de los 520 de main).
    """
    import worktrees
    store = checkout / worktrees.ALMACEN_NODE / worktrees.huella_node(tree)
    modules = store / 'node_modules'
    if modules.is_dir() and not node_modules_satisfies_lock(modules, tree / 'package-lock.json'):
        try:
            store.rename(store.with_name(f'{store.name}.rota-{os.getpid()}'))
        except OSError as exc:  # en uso por otro proceso: no se le quita
            print(f'Dependencias compartidas incompletas y en uso ({store.name}): {exc}', flush=True)
    return modules if modules.is_dir() else worktrees.instalar_almacen(Path(tree), store)


def link_node_modules(tree):
    """Enlaza tree/node_modules a la instalación compartida de su lockfile (no la copia); sin lockfile, a la del principal."""
    tree = Path(tree)
    common = subprocess.check_output(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                                     cwd=tree, text=True).strip()
    checkout, link = Path(common).parent, tree / 'node_modules'
    source = shared_node_modules(tree, checkout) if (tree / 'package-lock.json').is_file() else checkout / 'node_modules'
    if not source.is_dir():
        return
    if os.path.lexists(link):
        try:
            os.readlink(link)
        except OSError:  # carpeta de verdad, no un enlace: no se toca
            return
        if link.exists() and os.path.samefile(link, source):
            return
        if os.name == 'nt':  # quita solo el enlace, nunca su destino
            os.rmdir(link)
        else:
            link.unlink()
    if os.name == 'nt':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(source)], check=True, stdout=subprocess.DEVNULL)
    else:
        link.symlink_to(source, target_is_directory=True)


def resume_pending(branch):
    """Resume current generated work; otherwise say how to rebuild it from main.

    Returns 'resumed' (published as is), 'carry' (green but behind main: the caller moves its source data onto
    current main and rebuilds pages and indices, without querying the sources again; the PR stays open until the
    replacement exists; also red but behind main: the fix may already be in main, so its data is rebuilt with the
    new code instead of being queried again, 06/11: one failed test discarded 181 accepted books) or 'regenerate'
    (red after its rerun and already on current main: closed, the caller runs the full intake) or 'esperar_main'
    (red, already on current main AND main-contratos is red: the failure may be code in main, not this data; nothing
    is closed or regenerated. As soon as main advances, its data is carried onto the new code).
    Old HTML/indices may conflict with a newer renderer or lack new workflows, so stale output is never merged.
    Never close a human PR or a proposal containing non-generated changes (generated_by_bot lo decide por los
    commits, no por quién abrió la PR).
    """
    if not re.fullmatch(r'automation/reading-catalogue-[a-zA-Z0-9-]+', branch):
        raise ValueError('Only generated reading-catalogue branches are accepted')
    repo = publication.gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
    pr = json.loads(publication.gh('pr', 'view', branch, '--json',
                                  'number,headRefOid,baseRefName,state,mergeable'))
    if pr['state'] != 'OPEN' or pr['baseRefName'] != 'main':
        raise ValueError('Expected an open PR targeting main')
    comparison = publication.comparar(repo, 'main', pr['headRefOid'])
    # A commit that already failed after the publisher's rerun fails again: regenerate it from main
    # (newer code and data) instead of blocking every later batch on the same red commit.
    failed = failed_checks(repo, pr['headRefOid'])
    if not comparison['behind_by'] and not failed:
        run(branch)
        return 'resumed'
    if not generated_by_bot(repo, pr['number']):
        raise ValueError('Refusing to replace a stale proposal not authored by the catalogue bot')
    paths = publication.ficheros_pr(repo, pr)
    if not paths or any(not allowed_path(item['filename']) or
                       (item.get('previous_filename') and not allowed_path(item['previous_filename']))
                       for item in paths):
        raise ValueError('Stale PR contains changes outside the generated-artifact policy')
    current = json.loads(publication.gh('pr', 'view', branch, '--json', 'headRefOid'))
    if current['headRefOid'] != pr['headRefOid']:
        raise ValueError('Pending proposal changed during validation')
    # Solo si ya está al día con main; por detrás se traslada. Las PR no pasan los contratos de main-contratos desde el
    # 23/12: su rojo ya no explica por sí solo una PR roja, y esperar el verde retenía los libros sin motivo (24/12).
    if failed and not comparison['behind_by'] and main_en_rojo():
        # 14/12: una PR de datos roja por un contrato que también falla en main se cerraba y se regeneraba (otra
        # consulta a las fuentes) para caer en la misma puerta. Un rojo de código no se arregla con datos nuevos.
        return 'esperar_main'
    if not failed and al_dia_con_update_branch(pr, paths):
        # Tras el corte del HTML (ADR 0002) la PR solo lleva datos y portadas: ir por detrás de main no deja nada
        # obsoleto (el despliegue materializa desde main fusionado). run() hace update-branch y sigue su CI.
        # Trasladarla igual hacía que, con decenas de fusiones al día en main y horas de CI, cada lote rehiciera
        # el anterior: ninguna PR de datos se fusionó del 12/12 al 14/12 (#2208 → #2215 → #2247 → #2253).
        run(branch)
        return 'resumed'
    if not failed or comparison['behind_by']:
        return 'carry'
    close_proposal(pr['number'], 'Falló la verificación (' + ', '.join(failed) + ') tras su reintento. Se conserva esta propuesta y su rama '
                   'como referencia; el escritor diario vuelve a consultar las fuentes y regenera los artefactos con el código actual. '
                   'No se fusionan páginas ni índices obsoletos.')
    return 'regenerate'


def main_en_rojo():
    """True si main-contratos acabó en rojo en main (rojo de CÓDIGO: lo mismo caería en la puerta de cualquier PR de
    datos). Abierto ante cualquier duda: sin flujo, sin gh o sin ejecuciones terminadas es «no sé» = False, y la PR
    sigue el camino de siempre. Misma regla que main_verde (la que decide antes de consultar las fuentes)."""
    try:
        import sys
        sys.path.insert(0, str(ROOT / 'scripts'))
        import main_verde
        from gh_listas import ultimas
        runs = ultimas(publication.gh, 'run', 'list', '--workflow', main_verde.FLUJO, '--branch', 'main',
                       '--json', 'databaseId,status,conclusion,headSha,createdAt', n=20)
        return main_verde.estado(runs)[0] == 'rojo'
    except Exception:  # noqa: BLE001 - falla abierto
        return False


def al_dia_con_update_branch(pr, paths, *, versionado=None):
    """¿Basta poner la PR al día con main (update-branch) en vez de trasladar sus datos y reconstruirla?

    Sí tras el corte (lo generado fuera de git) si GitHub la da por fusionable y no lleva ninguna salida de builder:
    solo esas se quedan viejas cuando main avanza (lo mismo que decide main_cambio_entradas). Un estado UNKNOWN o
    CONFLICTING sigue el traslado de siempre: run() lanzaría StaleMerge y la siguiente carga repetiría lo mismo.
    """
    versionado = publication.materializar.versionado if versionado is None else versionado
    if pr.get('mergeable') != 'MERGEABLE' or versionado():
        return False
    return not any(publication.materializar.generado(name) for item in paths
                   for name in (item['filename'], item.get('previous_filename')) if name)


# bot_identity (refresh-reading-catalogue.py) firma cada commit de la carga con esta identidad, sea cual sea el
# token que abra la PR. Es la seña invariante de que la propuesta es trabajo generado, no humano.
BOT_COMMIT_EMAIL = '41898282+github-actions[bot]@users.noreply.github.com'


def generated_by_bot(repo, number):
    """True si ningún commit de la PR introduce trabajo humano.

    El autor de la PR (quien ejecutó `gh pr create`) depende del token: en la CI nocturna es github-actions,
    pero una publicación lanzada en local con credencial de usuario abre la MISMA propuesta generada bajo otro
    login, y comprobar ese login dejaba la carga encallada cada noche (run 42945302882). Lo que no cambia es el
    autor de los commits de contenido, fijado por bot_identity; un PR con algún commit humano no es trabajo
    generado.

    El único commit de la propuesta que no firma la carga es el merge que GitHub crea al actualizar la rama con
    main: cuando la PR queda BEHIND, `run()` llama a update-branch y GitHub añade un «Merge branch 'main'…»
    firmado por su propia cuenta, no por bot_identity. Ese merge es maquinaria del reintento, no trabajo humano;
    exigir que TODOS los commits fueran del bot dejaba la carga encallada en cuanto se había actualizado la rama
    (run 42958539544). Por eso solo los commits que aportan cambios propios (sin segundo padre) han de llevar la
    identidad de la carga; un merge de GitHub no cuenta. La política de artefactos (allowed_path sobre los
    ficheros de la PR, en resume_pending) sigue siendo la red que impide colar ficheros no generados.
    """
    pages = json.loads(publication.gh('api', '--paginate', '--slurp',
        f'repos/{repo}/pulls/{number}/commits?per_page=100'))
    commits = [item for page in pages for item in page]
    return bool(commits) and all(len(c['parents']) > 1 or c['commit']['author']['email'] == BOT_COMMIT_EMAIL
                                 for c in commits)


def close_proposal(number, comment):
    """Close a bot proposal, keeping its branch: it is the evidence and the source of a later carry."""
    publication.gh('pr', 'close', str(number), '--comment', comment)
    print(f'Closed stale bot proposal #{number}', flush=True)


# QA propia de los datos de lectura: en main, después de fusionar (una fusión con GITHUB_TOKEN no lanza los `push`).
TRAS_FUSION = ('content-index-check.yml', 'recommendations-browser-qa.yml', 'reading-pinterest-rss-qa.yml')


def own_contexts():
    """Estados que escribe el propio publicador: los únicos que dicen si un lote falló."""
    return {*publication.required_contexts(), 'reading-catalogue-publication'}


def failed_checks(repo, sha):
    """Required jobs the publisher already reported as failed on this exact commit.

    Solo cuentan los estados del publicador. Los revisores externos (DeepSource, CodeRabbit, SonarCloud…) también
    escriben estados en el commit; uno rojo por un aviso de estilo hacía que un lote verde se cerrara y se
    regenerara desde cero (14/11, DeepSource: Python «Blocking issues» en una PR sin cambios de Python)."""
    # El estado combinado trae 30 contextos por página por defecto (r22, 02/12): con revisores externos y jobs
    # propios un fallo del publicador podía quedar en la segunda página y no verse. Se pagina entero.
    pages = json.loads(publication.gh('api', '--paginate', '--slurp', f'repos/{repo}/commits/{sha}/status?per_page=100'))
    own = own_contexts()
    # Un `error` «publicación interrumpida» (publish_generated salió sin veredicto) no es un rojo de la CI: la PR se
    # reanuda y se valida de nuevo, no se cierra ni se regenera.
    return sorted({s['context'] for page in pages for s in page.get('statuses', [])
                   if s['state'] in ('failure', 'error') and s['context'] in own
                   and s.get('description') != publication.INTERRUMPIDA})


def plazo_ci():
    """Lo que queda de job: tras la CI la carga no hace nada más, y soltar antes solo repite la espera en otra
    carga (30/11, #1666: 90 min agotados en cola con 2 h de job por delante). Sin límite de job, 90 min."""
    limite = publication.limite_del_job()
    return 5400 if limite is None else limite - time.monotonic()


def esperar_cabeza_nueva(branch, vieja, espera=120, pausa=5):
    """update-branch responde 202 y mueve la cabeza después: hasta que la PR no muestra otro commit, la CI y los
    estados irían al viejo y la fusión fallaría o validaría lo que no es (r25-05)."""
    limite = time.monotonic() + espera
    while True:
        cabeza = json.loads(publication.gh('pr', 'view', branch, '--json', 'headRefOid'))['headRefOid']
        if cabeza != vieja:
            return cabeza
        if time.monotonic() >= limite:
            raise RuntimeError(f'update-branch no movió {branch} de {vieja[:12]} en {espera} s')
        time.sleep(pausa)


def cede_a_la_carga(branch):
    """Las tandas de textos, reseñas y Amazon tocan los datos que la carga reescribe; su propia PR no se espera."""
    return () if merge_controller.RAMA_DE_LA_CARGA.match(branch) else (merge_controller.CARGA,)


def run(branch, timeout=None):
    timeout = plazo_ci() if timeout is None else timeout
    if not re.fullmatch(r'automation/reading-catalogue-[a-zA-Z0-9-]+', branch):
        raise ValueError('Only generated reading-catalogue branches are accepted')
    pr = json.loads(publication.gh('pr', 'view', branch, '--json', 'number,headRefOid,mergeStateStatus,mergeable'))
    if pr.get('mergeable') == 'CONFLICTING' or pr.get('mergeStateStatus') == 'DIRTY':
        raise publication.StaleMerge(f'main adelantó la propuesta #{pr["number"]}; reconstruir antes de iniciar CI')
    if pr.get('mergeStateStatus') == 'BEHIND':
        repo = publication.gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
        publication.gh('api', '--method', 'PUT', f'repos/{repo}/pulls/{pr["number"]}/update-branch',
                       '-f', f'expected_head_sha={pr["headRefOid"]}')
        esperar_cabeza_nueva(branch, pr['headRefOid'])
    try:
        publication.publish_generated(branch, allowed_path, publication.WORKFLOWS, timeout=timeout, deploy_before=True,
                                      ceder_a=cede_a_la_carga(branch), ceder_datos=bool(cede_a_la_carga(branch)),
                                      tras_fusion=TRAS_FUSION)
    except publication.StaleMerge:
        raise
    except RuntimeError as exc:
        # Leave the failure on the commit so the next batch regenerates instead of retesting it.
        # update-branch mueve la cabeza: el fallo va también en la que validó publish_generated, o el siguiente
        # resume_pending no lo ve y repite la misma CI en vez de regenerar (#1312, CodeRabbit).
        repo = publication.gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
        heads = [pr['headRefOid']]
        try:
            heads.append(json.loads(publication.gh('pr', 'view', branch, '--json', 'headRefOid'))['headRefOid'])
        except (subprocess.CalledProcessError, ValueError, KeyError, TypeError):
            pass
        for head in dict.fromkeys(heads):
            publication.report_job(repo, head, 'reading-catalogue-publication', 'failure',
                                   f'https://github.com/{repo}/pull/{pr["number"]}')
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--branch', required=True)
    args = parser.parse_args()
    run(args.branch)
