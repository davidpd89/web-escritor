#!/usr/bin/env python3
"""Single writer for free, bounded publisher intake and generated-only PRs."""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import traceback
import urllib.request
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import git_estado
import gravedad_contratos
import reparar_en_origen
import modulos_propios
import push_rama
import gh_listas
from ci import proceso  # git con plazo en red y árbol entero
import reading_cover_store as cover_store
import reading_quarantine
import biseccion_carga
import catalogo_estado as estado
import presupuesto_sitio as presupuesto
import recursos_almacen
import sinopsis_almacen
import editoriales_logos
import fotos_personas
import palmares_premios
import audiolibros_idioma
import materializar_generados as materializar
from reading_intake_pipeline import ingest, sinopsis_de_respaldo, tidy_prose
from reading_intake_fetch import read_json, write_if_changed
from carga_avance import anotar
from reading_ratings_refresh import refresh as refresh_ratings, google_response, hardcover_response, write_changed
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TEXTS_PREFIX = 'automation/reading-catalogue-textos-'
# Datos consultados y aún sin PR: la siguiente ejecución los publica sin volver a consultar las fuentes.
CHECKPOINT_PREFIX = 'automation/reading-datos-'
spec = importlib.util.spec_from_file_location('reading_publication', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)
spec = importlib.util.spec_from_file_location('reading_authors_enrich', ROOT / 'scripts/enrich-reading-authors.py')
authors_enrich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(authors_enrich)
spec = importlib.util.spec_from_file_location('reading_author_photos', ROOT / 'scripts/enrich-author-photos.py')
author_photos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(author_photos)


# Lo que la ingesta consulta fuera (fichas, pendientes, valoraciones, precios, portadas, audio). Todo lo demás
# (fichas HTML, pagefind, mapas, registro) se reconstruye con el código actual y nunca se arrastra.
SOURCE_PATHS = ('data/reading-catalogue.json', 'data/reading-catalogue', 'assets/reading-market.json', 'data/reading-authors.json',
                'data/reading-publishers.json', 'data/reading-intake-state.json', 'data/reading-quarantine.json', 'data/reading-covers-store.json', 'assets/reading-covers', 'assets/reading-audio',
                'data/reading-authors-wikidata.json', 'data/reading-personas-fotos.json', 'data/reading-publisher-logos.json', 'data/reading-premios.json', 'data/reading-premios-palmares.json', 'data/reading-author-links.json', 'data/reading-works.json', 'data/reading-audiolibros.json')


def command(*args):
    subprocess.run(args, cwd=ROOT, check=True)


PUSH_TIMEOUT = 900   # un push de ~2.000 ficheros tarda minutos; más de 15 es un push parado, no uno lento
PUSH_ATTEMPTS = 3


def push(*refspec, root=ROOT, timeout=PUSH_TIMEOUT, attempts=PUSH_ATTEMPTS):
    """`git push` que nunca se queda colgado: 22/11 la carga 44966182798 estuvo ~1 h en un push sin límite y hubo que
    cancelarla a mano. Corta la conexión si no avanza (LOW_SPEED), mata todo el grupo de procesos al agotar el tiempo
    y repite: un push repetido de la misma referencia es idempotente, así que un intento que sí llegó no hace daño."""
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GIT_HTTP_LOW_SPEED_LIMIT': '1000', 'GIT_HTTP_LOW_SPEED_TIME': '120'}
    last = None
    for attempt in range(1, attempts + 1):
        proc = subprocess.Popen(['git', 'push', '--quiet', 'origin', *refspec], cwd=root, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=(os.name != 'nt'))
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name != 'nt':
                os.killpg(proc.pid, 9)
            else:
                proc.kill()
            try:
                proc.communicate(timeout=10)  # un hijo huérfano podría retener las tuberías
            except subprocess.TimeoutExpired:
                pass
            last = f'sin terminar tras {timeout}s'
        else:
            if proc.returncode == 0:
                return
            last = (err or out).decode(errors='replace').strip()[-600:]
        print(f'::warning::git push {refspec[0][:60]} intento {attempt}/{attempts} falló: {last}', flush=True)
        if push_rama.rechazo_por_workflow(last or ''):
            break  # repetir el mismo commit da el mismo rechazo
        if attempt < attempts:
            time.sleep(15 * attempt)
    raise RuntimeError(f'git push {refspec[0][:60]} falló tras {attempts} intentos: {last}')


RED = ('fetch', 'ls-remote')   # órdenes que hablan con GitHub; el push tiene su propio bucle (push())
RED_INTENTOS = 4
RED_PLAZO = 300   # un fetch del catálogo tarda segundos; 5 min es una conexión colgada (r29, 02/12)


def git(*args, root=ROOT, data=None):
    """git con el resultado en bytes. fetch y ls-remote se repiten con espera ante un error (502, corte de red).

    follow_main() hace un fetch justo antes de save_checkpoint, tras ~80 min de ingesta: un 502 suelto ahí tiraba
    todo lo consultado sin guardarlo (S01 de la revisión GPT, 25/11). Las órdenes locales no se repiten."""
    red = bool(args) and args[0] in RED
    intentos = RED_INTENTOS if red else 1
    # En red, sin plazo un fetch colgado dejaba el job parado hasta el límite de 6 h, con todo lo consultado sin
    # guardar (r29). LOW_SPEED corta la conexión que no avanza; el plazo cubre lo demás. Ambos se repiten.
    extra = {'timeout': RED_PLAZO, 'env': {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GIT_HTTP_LOW_SPEED_LIMIT': '1000',
                                            'GIT_HTTP_LOW_SPEED_TIME': '60'}} if red else {}
    for intento in range(1, intentos + 1):
        try:
            return proceso.git(['git', *args], cwd=root, check=True, capture_output=True, input=data, **extra).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            if intento == intentos:
                raise
            causa = (exc.stderr or b'').decode(errors='replace').strip()[-200:] or f'sin terminar tras {RED_PLAZO}s'
            print(f'::warning::git {args[0]} falló (intento {intento}/{intentos}): {causa}', flush=True)
            time.sleep(10 * intento)


def replay(patch, onto, root=ROOT):
    """Checkout limpio en `onto` con `patch` aplicado a tres vías. Si choca, deja `onto` limpio y devuelve False."""
    git('reset', '--quiet', '--hard', root=root)
    git('clean', '--quiet', '-fd', root=root)
    git('switch', '--quiet', '--detach', onto, root=root)
    if not patch:
        return True
    if subprocess.run(['git', 'apply', '--3way', '--binary', '--whitespace=nowarn', '-'], cwd=root, input=patch,
                      capture_output=True).returncode == 0:
        return True
    git('reset', '--quiet', '--hard', root=root)
    git('clean', '--quiet', '-fd', root=root)
    return False


def catalogue_ids(raw):
    return {book['id'] for book in json.loads(raw)['libros']}


def follow_main(root=ROOT):
    """Lleva lo recién consultado al main más reciente antes de abrir la PR.

    La ingesta tarda ~25 min; lo que otro escritor fusiona en ese rato ya no deja la PR en conflicto al nacer.
    Si main cambió los mismos datos, la PR sale de la base de la ingesta y la CI de main decide.
    """
    git('fetch', '--quiet', 'origin', 'main', root=root)
    head, latest = (git('rev-parse', ref, root=root).decode().strip() for ref in ('HEAD', 'origin/main'))
    if head == latest:
        return head
    git('add', '--all', root=root)
    patch = git('diff', '--cached', '--binary', 'HEAD', root=root)
    if replay(patch, latest, root):
        print(f'Ingesta trasladada al main actual {latest[:12]}', flush=True)
        return latest
    if not replay(patch, head, root):
        raise RuntimeError('No se pudo restaurar la ingesta sobre su base')
    print('main cambió los mismos datos fuente: la PR sale de la base de la ingesta', flush=True)
    return head


def carry(branch, root=ROOT, skipped=None):
    """Datos fuente de una PR verde pero obsoleta, sobre el main actual y sin volver a consultar las fuentes.

    Devuelve las altas recuperadas frente a main, o None si ya están publicadas. Si los JSON chocan,
    conserva las altas con su procedencia sin rebobinar main. Los datos fuente viajan sin HTML viejo.
    """
    git('fetch', '--quiet', 'origin', 'main', f'+refs/heads/{branch}:refs/remotes/origin/{branch}', root=root)
    head, latest = (git('rev-parse', ref, root=root).decode().strip() for ref in ('origin/' + branch, 'origin/main'))
    base = git('merge-base', latest, head, root=root).decode().strip()
    patch = git('diff', '--binary', base, head, '--', *SOURCE_PATHS, root=root)
    before = catalogue_store.ids(catalogue_store.from_git(root, latest) or {'libros': []})
    if not patch:
        return None
    if not replay(patch, latest, root):
        from reading_source_recovery import recover
        return recover(root, head, base, latest, skipped)
    added = sorted(catalogue_store.ids(catalogue_store.load(root / 'data/reading-catalogue.json')) - before)
    # Un punto de guardado ya publicado no provoca otra publicación vacía ni rebobina la siguiente noche.
    if not added and not git('diff', 'HEAD', '--', *SOURCE_PATHS, root=root).strip():
        return None
    return added


def bot_identity(root=ROOT):
    git('config', 'user.name', 'github-actions[bot]', root=root)
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com', root=root)


def arbol_de_fuentes(root=ROOT):
    """Árbol git de HEAD con los datos fuente que hay ahora en disco. Usa un índice temporal: ni HEAD ni el índice
    real cambian."""
    # Todas las fuentes, también las que ya no están en disco: `preparar` omite las que nunca existieron y
    # registra el borrado de las versionadas (GPT r25-08: filtrar por `exists()` dejaba viva la versión borrada).
    index = root / git('rev-parse', '--git-path', 'checkpoint-index', root=root).decode().strip()
    env = {**os.environ, 'GIT_INDEX_FILE': str(index)}
    try:
        subprocess.run(['git', 'read-tree', 'HEAD'], cwd=root, check=True, capture_output=True, env=env)
        git_estado.preparar(root, list(SOURCE_PATHS), env=env)
        return subprocess.run(['git', 'write-tree'], cwd=root, check=True, capture_output=True, text=True, env=env).stdout.strip()
    finally:
        index.unlink(missing_ok=True)


def sumar(branch, root=ROOT, skipped=None):
    """Añade otro punto de guardado a los datos que ya hay en el árbol, sin perder ninguno.

    Lo acumulado hace el papel de main: si los dos traen el mismo libro, gana el que ya estaba. Devuelve las altas que
    aporta, o None si no aporta nada (todo está ya en main o en lo acumulado)."""
    from reading_source_recovery import recover
    git('fetch', '--quiet', 'origin', f'+refs/heads/{branch}:refs/remotes/origin/{branch}', root=root)
    head = git('rev-parse', 'origin/' + branch, root=root).decode().strip()
    base = git('merge-base', 'HEAD', head, root=root).decode().strip()
    bot_identity(root)
    acumulado = git('commit-tree', arbol_de_fuentes(root), '-p', 'HEAD', '-m', 'Datos acumulados', root=root).decode().strip()
    return recover(root, head, base, acumulado, skipped)


class SinTiempo(Exception):
    """No cabe trasladar ningún punto de guardado en lo que queda de job."""


def reunir_guardados(day, root=ROOT):
    """Todos los puntos de guardado en una sola carga: (altas, rama que los contiene) o None si no queda ninguno.

    Hasta el 25/12 cada carga recogía uno y las comprobaciones de todo el catálogo (más de una hora) cuestan lo mismo
    con 60 libros que con 700: ese día había 735 libros preparados esperando en diez ramas. Del más nuevo al más
    antiguo, para que de un libro repetido quede el dato más reciente. Un punto que no se puede trasladar se aparta con
    su issue y no se lleva lo de los demás; las ramas solo se borran cuando su contenido está a salvo en otra."""
    altas, usados = [], []
    for saved in reversed(checkpoints(root=root)):
        if sin_tiempo_para_trasladar(saved):
            if not usados:
                raise SinTiempo(saved)
            break  # lo reunido sigue adelante; el resto conserva su rama para la siguiente carga
        antes = git_estado.foto(root, *SOURCE_PATHS) if usados else None
        skipped = []
        try:
            nuevas = (sumar if usados else carry)(saved, root=root, skipped=skipped)
        except Exception as exc:  # noqa: BLE001
            report_stuck(saved, exc, root=root)  # deja el árbol en HEAD
            if usados:
                git_estado.restaurar(root, antes, *SOURCE_PATHS)
            continue
        if skipped and report_skipped(saved, skipped, root=root) is None:
            # Sin copia de las apartadas no se publica (eso borraría el punto de guardado): se reintenta mañana.
            if usados:
                git_estado.restaurar(root, antes, *SOURCE_PATHS)
            else:
                git('reset', '--quiet', '--hard', root=root)
                git('clean', '--quiet', '-fd', root=root)
            continue
        if nuevas is None:
            print(f'{saved}: ya está en main o en un punto más reciente; se descarta', flush=True)
            if usados:
                usados.append(saved)  # puede estar solo en lo reunido: se borra cuando eso esté guardado
            else:
                drop_checkpoint(saved, root=root)
            continue
        print(f'Datos de {saved} recuperados sin nueva consulta: {len(nuevas)} libros nuevos', flush=True)
        altas += [b for b in nuevas if b not in altas]
        usados.append(saved)
    if not usados:
        return None
    destino = usados[0]
    if len(usados) == 1:
        return altas, destino
    # Se reescribe el más nuevo con todo: si la carga se corta después, la siguiente parte de una sola rama.
    try:
        cover_store.reconcile_local(root)
        save_checkpoint(day, root=root, branch=destino)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f'::warning::Los {len(usados)} puntos de guardado siguen en sus ramas ({type(exc).__name__}: {exc})', flush=True)
        return altas, destino
    for saved in usados[1:]:
        drop_checkpoint(saved, root=root)
    print(f'{len(usados)} puntos de guardado reunidos en {destino}: {len(altas)} libros nuevos', flush=True)
    return altas, destino


def save_checkpoint(day, root=ROOT, branch=None):
    """Sube a una rama propia los datos fuente recién consultados, antes de construir páginas y de las pruebas.

    Si algo falla después (una prueba, un generador, el límite de tiempo del job), la siguiente ejecución los
    publica con `carry` sin repetir la ingesta. Usa un índice temporal: ni HEAD ni el índice real cambian.

    `branch`: punto de guardado propio que se reescribe con lo que hay ahora en el árbol, en vez de crear otro.
    """
    # El punto de guardado registra portadas del almacén externo: sus bytes se suben antes, o una ejecución
    # posterior podría publicar el catálogo con portadas que no existen (Codex #1495). Sin almacén: no-op.
    cover_store.flush('Portadas de la carga ' + day, root)
    tree = arbol_de_fuentes(root)
    if tree == git('rev-parse', 'HEAD^{tree}', root=root).decode().strip():
        return None
    bot_identity(root)
    commit = git('commit-tree', tree, '-p', 'HEAD', '-m', 'Datos consultados de la carga ' + day, root=root).decode().strip()
    forzar = '+' if branch else ''
    branch = branch or publisher.publication.fresh_branch(CHECKPOINT_PREFIX + day + '-', cwd=root)
    try:
        push(f'{forzar}{commit}:refs/heads/{branch}', root=root)
    except RuntimeError as exc:
        if not push_rama.rechazo_por_workflow(str(exc)):
            raise
        # 26/12 (run 51970588339): main cambió un workflow a mitad de la carga, GitHub rechazó la rama y se perdieron 80 min.
        print('::notice::main cambió un workflow durante la carga: los datos se reaplican sobre el main de ahora', flush=True)
        push(f'+{sobre_main(commit, root)}:refs/heads/{branch}', root=root)
    print('Datos guardados en ' + branch, flush=True)
    return branch


def sobre_main(commit, root=ROOT):
    """El mismo cambio de datos con el main de ahora como padre, sin tocar ni HEAD ni el árbol de trabajo."""
    git('fetch', '--quiet', 'origin', '+refs/heads/main:refs/remotes/origin/main', root=root)
    tree = git('merge-tree', '--write-tree', '--merge-base=' + commit + '^', 'origin/main', commit, root=root).decode().split()[0]
    mensaje = git('log', '-1', '--format=%B', commit, root=root).decode().strip()
    return git('commit-tree', tree, '-p', 'origin/main', '-m', mensaje, root=root).decode().strip()


def guardar_apartados(checkpoint):
    """Reescribe el punto de guardado con los libros ya apartados: si el montaje se aplaza o GitHub cancela el job, la
    siguiente carga no repite las vueltas que los encontraron (CodeRabbit #1663). Solo puntos de guardado, nunca la
    rama de una PR. Mejor esfuerzo: si falla, el punto anterior sigue valiendo."""
    if not (checkpoint or '').startswith(CHECKPOINT_PREFIX):
        return
    try:
        save_checkpoint(datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat(), branch=checkpoint)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f'::warning::Los apartados no se guardaron en {checkpoint}: {type(exc).__name__}: {exc}', flush=True)


def checkpoints(root=ROOT):
    out = git('ls-remote', '--heads', 'origin', CHECKPOINT_PREFIX + '*', root=root).decode()
    return sorted(line.split('refs/heads/', 1)[1] for line in out.splitlines() if 'refs/heads/' in line)


def drop_checkpoint(branch, root=ROOT):
    """Borra un punto de guardado. Mejor esfuerzo y con plazo (r29): antes era un push sin límite; uno colgado
    paraba el job entero, y un borrado fallido solo deja una rama que la siguiente carga descarta."""
    if not branch:
        return
    try:
        push(':refs/heads/' + branch, root=root, timeout=RED_PLAZO, attempts=2)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f'::warning::No se borró el punto de guardado {branch}: {exc}', flush=True)


def radar_isbns(config):
    """Novedades y próximos lanzamientos de Amazon que faltan en el catálogo, más nuevos primero.

    De Amazon solo se usa el ISBN, en esta misma ejecución (su licencia no permite guardar más);
    la ficha la lee la ingesta en todostuslibros. El informe va a la CI solo con cifras agregadas.
    """
    amazon_id = os.getenv('AMAZON_CREATORS_CLIENT_ID', '').strip()
    amazon_secret = os.getenv('AMAZON_CREATORS_CLIENT_SECRET', '').strip()
    if not (config.get('amazon_radar', {}).get('enabled') and amazon_id and amazon_secret):
        return []
    from reading_amazon_market import CreatorsPrices
    from reading_amazon_radar import run as amazon_radar
    isbns, tag = [], config['amazon_partner_tag']
    try:
        radar = amazon_radar(CreatorsPrices(amazon_id, amazon_secret, tag), catalogue_store.load(ROOT / 'data/reading-catalogue.json'),
                             config.get('publisher_aliases', []), tag, pages=int(config['amazon_radar'].get('pages', 10)), collect=isbns,
                             max_requests=int(config['amazon_radar'].get('max_requests', 10)),
                             max_depth=int(config['amazon_radar'].get('max_depth', 0)))
    except (RuntimeError, ValueError, OSError) as exc:  # sin radar, la ingesta sigue con las editoriales
        radar = {'error': str(exc)[:300]}
    write_if_changed(ROOT / '.ci/reading-intake/amazon-radar.json', {**radar, 'isbn_a_ingesta': len(isbns)})
    print('Radar Amazon: ' + json.dumps({**radar, 'isbn_a_ingesta': len(isbns)}, ensure_ascii=True), flush=True)
    return isbns


# Rama de una carga del propio escritor: 'automation/reading-catalogue-' + día + '-' (ver fresh_branch más abajo).
OWN_BATCH = re.compile(r'automation/reading-catalogue-\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+')


def pending_batches(opened):
    """Cargas del propio escritor, reconocidas por su forma de rama y no por exclusión.

    Otros bucles comparten el prefijo (textos, auditoría de Amazon) y gestionan sus propias PR. Excluirlos uno a uno
    dejó pasar la auditoría de Amazon: la PR #1268, firmada con la identidad local, se tomó como carga pendiente y
    resume_pending abortó las cuatro ejecuciones de la noche del 11/11 sin cargar nada.
    """
    return [p['headRefName'] for p in opened if OWN_BATCH.fullmatch(p['headRefName'])]


def reconcile_pending(pending, root=ROOT):
    """Varias cargas abiertas no paran la noche (Fable F8): se queda la más nueva y las demás pasan a puntos de guardado.

    Antes, dos PR abiertas abortaban cada ejecución con «Hay varias cargas pendientes» hasta que alguien cerraba una.
    Crear antes de destruir: la cabeza de cada PR vieja se copia a una rama `reading-datos-*` y solo después se cierra
    la PR (su rama se conserva). Las ejecuciones siguientes la publican con `carry`, sin volver a consultar las fuentes.
    """
    if len(pending) == 1:
        return pending[0]
    gh = publisher.publication.gh
    numbered = sorted((json.loads(gh('pr', 'view', branch, '--json', 'number'))['number'], branch) for branch in pending)
    *older, (_, newest) = numbered
    for number, branch in older:
        git('fetch', '--quiet', 'origin', f'+refs/heads/{branch}:refs/remotes/origin/{branch}', root=root)
        day = re.search(r'\d{4}-\d{2}-\d{2}', branch).group(0)
        saved = publisher.publication.fresh_branch(CHECKPOINT_PREFIX + day + '-', cwd=root)
        push(f'refs/remotes/origin/{branch}:refs/heads/{saved}', root=root)
        publisher.close_proposal(number, f'Había varias cargas abiertas: se queda la más nueva. Sus datos pasan a `{saved}` '
                                 f'y se publican sin nueva consulta en las siguientes ejecuciones. Se conserva la rama `{branch}`.')
    return newest


def pr_en_rojo(branch):
    """¿Falló la PR sus propias pruebas? Solo entonces su traslado paga la pasada amplia, que busca el libro culpable.

    25/12 (run 51810439755): la PR #3119 no había fallado, main se le adelantó; trasladarla pagó 44 min de pasada amplia
    sobre libros que ya habían pasado los contratos. Ante la duda (red, API) se corre."""
    gh = publisher.publication.gh
    try:
        repo = gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner')
        return bool(publisher.failed_checks(repo, json.loads(gh('pr', 'view', branch, '--json', 'headRefOid'))['headRefOid']))
    except Exception:  # noqa: BLE001
        return True


STUCK_PREFIX = 'automation/reading-atascado-'


def reconcile_deploy(root=ROOT):
    """Una muerte entre fusionar y desplegar no deja main sin publicar (Fable R4-6, F3).

    Una fusión con GITHUB_TOKEN no dispara el despliegue por push: lo lanza el publicador justo después. Si la
    ejecución muere entre los dos pasos, nadie despliega. Al empezar, si la punta de main no tiene un despliegue
    en curso ni terminado en verde, se lanza uno. Devuelve True si lo lanzó.
    """
    gh = publisher.publication.gh
    git('fetch', '--quiet', 'origin', 'main', root=root)
    sha = git('rev-parse', 'origin/main', root=root).decode().strip()
    repo = gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner').strip()
    runs = json.loads(gh('api', f'repos/{repo}/actions/workflows/deploy-pages.yml/runs?head_sha={sha}'))['workflow_runs']
    if any(r.get('status') != 'completed' for r in runs):
        return False

    def deployed(run):
        # Un run en verde puede no haber desplegado: el disparo horario descartado (`seguir=false`) salta `deploy`.
        jobs = json.loads(gh('api', f'repos/{repo}/actions/runs/{run["id"]}/jobs'))['jobs']
        return any(j.get('name') == 'deploy' and j.get('conclusion') == 'success' for j in jobs)
    if any(r.get('conclusion') == 'success' and deployed(r) for r in runs):
        return False
    print(f'::warning::main {sha[:12]} sin despliegue en verde ni en curso; se despliega ahora', flush=True)
    gh('workflow', 'run', 'deploy-pages.yml', '--ref', 'main')
    return True


def keep_copy(source, root=ROOT):
    """Copia un punto de guardado a `reading-atascado-*`. Devuelve la copia, o None si no se pudo crear."""
    keep = STUCK_PREFIX + source[len(CHECKPOINT_PREFIX):]
    try:
        # La referencia remota puede no existir en este checkout si `carry` falló antes de descargarla.
        git('fetch', '--quiet', 'origin', f'+refs/heads/{source}:refs/remotes/origin/{source}', root=root)
        push(f'refs/remotes/origin/{source}:refs/heads/{keep}', root=root)
    except Exception as exc:  # noqa: BLE001
        print(f'::error::No se pudo copiar {source} a {keep} ({exc}); se conserva el original', flush=True)
        return None
    return keep


def open_stuck_issue(keep, body):
    try:
        publisher.publication.gh('issue', 'create', '--title', f'Carga: datos sin trasladar en {keep}', '--body', body)
    except Exception as issue_exc:  # noqa: BLE001
        print(f'::error::No se pudo abrir la issue ({issue_exc}); los datos siguen en {keep}', flush=True)


def report_skipped(source, skipped, root=ROOT):
    """Altas apartadas por falta de procedencia: el resto se publica; ellas quedan en una copia con su issue."""
    if not skipped:
        return None
    keep = keep_copy(source, root) if source.startswith(CHECKPOINT_PREFIX) else source
    print(f'::warning::{len(skipped)} altas sin procedencia o con datos defectuosos apartadas de {source}: {", ".join(skipped[:20])}', flush=True)
    if keep:
        open_stuck_issue(keep, f'Altas sin procedencia publicada o con datos defectuosos, apartadas al trasladar `{source}`: '
                         f'{", ".join(skipped[:100])}.\n\nEl resto del lote se publicó. Sus datos siguen en `{keep}`.')
    return keep


def report_stuck(source, exc, *, number=None, root=ROOT):
    """Unos datos que no se pueden trasladar no paran la noche ni se pierden (Fable R4-6, F3).

    Antes, un `carry` que lanzaba (procedencia ausente, blob que falta) tumbaba cada ejecución en el mismo punto
    de guardado o en la misma PR. Crear antes de destruir: un punto de guardado pasa a `reading-atascado-*` antes
    de borrarse; una PR se cierra conservando su rama. En los dos casos queda una issue con la causa.
    """
    git('reset', '--quiet', '--hard', root=root)
    git('clean', '--quiet', '-fd', root=root)
    keep = keep_copy(source, root) if source.startswith(CHECKPOINT_PREFIX) else source
    cause = f'{type(exc).__name__}: {exc}'[:1500]
    if keep is None:
        # Sin copia no se destruye nada: el punto de guardado sigue y la noche continúa con una consulta nueva.
        print(f'::error::{source} no se puede trasladar ({cause}); se conserva el original', flush=True)
        return source
    print(f'::error::{source} no se puede trasladar ({cause}); se conserva en {keep}', flush=True)
    open_stuck_issue(keep, f'`carry` falló con `{cause}`.\n\nLos datos siguen en la rama `{keep}`. La noche siguió '
                     'con una consulta nueva; nada se ha descartado. Hay que revisar la causa y trasladarlos a mano o '
                     'arreglar la recuperación.')
    if number is not None:
        publisher.close_proposal(number, f'Sus datos no se pueden trasladar al main actual ({cause[:300]}). Se conserva la '
                                 'rama y queda una issue; el escritor vuelve a consultar las fuentes.')
    else:
        drop_checkpoint(source, root=root)
    return keep


def chain_report(accepted, consumed=None, **extra):
    """Lo que lee la cadena nocturna (reading-catalogue-sync.yml): sigue si hubo altas o quedan puntos de guardado.

    Una carga recuperada o reanudada también encadena mientras queden datos guardados: con varios checkpoints, una
    noche sin altas nuevas los vaciaba de uno en uno solo con el cron (F8)."""
    # Un lote recuperado o trasladado no consultó las fuentes: la noche aún debe su consulta, aunque el lote no
    # trajera altas (21/11, carga 44843220015: un punto de guardado ya publicado gastó el turno y entraron 0 libros).
    # Una carga reanudada tampoco consultó: `resume_pending` → `run` solo vuelve tras fusionar (si no, lanza), así que
    # su PR ya no está abierta y la siguiente carga consulta (25/11, caso 8 de la revisión GPT: antes la cadena
    # paraba ahí y la noche se quedaba sin consulta).
    # Un traslado aplazado por tiempo (sin_tiempo_para_trasladar) tampoco consultó: la siguiente carga lo hace.
    pending = int(bool(extra.get('recuperado_de') or extra.get('trasladada_de') or extra.get('reanudada')
                       or extra.get('traslado_aplazado')))
    write_if_changed(ROOT / '.ci/reading-intake/publisher-report.json',
                     {**extra, 'stats': {'accepted': accepted, 'checkpoints_restantes': len(set(checkpoints()) - {consumed}),
                                         'consulta_pendiente': pending}})


# Lo que tarda trasladar unos datos y regenerar páginas e índices hasta abrir la PR (29/11, carga 46194398024: ~26 min
# con las comprobaciones), con margen. Con menos tiempo hasta PUBLICAR_HASTA, empezar solo acaba en una cancelación de
# GitHub a mitad de la regeneración: se aplaza y la siguiente carga lo traslada al empezar, con el job entero.
MIN_TRASLADO = int(os.environ.get('READING_MIN_TRASLADO', 45 * 60))


def sin_tiempo_para_trasladar(origen):
    """True (y deja la cadena encargada) si no cabe un traslado antes del límite del job; la PR o el punto de
    guardado siguen intactos para la siguiente carga, que los encuentra al empezar."""
    limite = publisher.publication.limite_del_job()
    if limite is None:
        return False
    restante = limite - time.monotonic()
    if restante >= MIN_TRASLADO:
        return False
    print(f'::warning::{origen}: quedan {int(restante // 60)} min del job y trasladar necesita {MIN_TRASLADO // 60}; '
          'se aplaza a la siguiente carga (los datos siguen guardados)', flush=True)
    chain_report(0, traslado_aplazado=origen)
    return True


class ReglaRota(ValueError, RuntimeError):
    """Una invariante propia del montaje no se cumple (contratos que no nombran libro o no se resuelven apartando,
    cambios fuera de lo permitido). Con el mismo código y el mismo punto de guardado da lo mismo: 2/12, tres cargas
    de ~1,5 h repitieron «Cambios fuera de los artefactos permitidos: []» con firma vacía hasta agotar la noche.
    `main` la anota como fallo determinista para que el libro de la noche no la reintente con el mismo código."""

    def __init__(self, firma, detalle):
        super().__init__(detalle)
        self.firma = firma


class MontajeAplazado(publisher.publication.PrAbierta):
    """El montaje no cabe en lo que queda de job. No hay PR nueva: los datos siguen en `origen` (punto de guardado o
    PR anterior) y la siguiente carga los traslada con el job entero."""

    def __init__(self, origen, restante, necesita):
        super().__init__(f'{origen}: quedan {int(restante // 60)} min del job y montar necesita {int(necesita // 60)}')
        self.origen = origen


class CodigoRelevado(MontajeAplazado):
    """main cambió las reglas de reparación bajo este proceso. Los datos siguen en `origen`: los monta la siguiente carga."""

    def __init__(self, origen, modulos):
        publisher.publication.PrAbierta.__init__(self, f'{origen}: main cambió {", ".join(modulos)} durante la carga')
        self.origen = origen


def exigir_reglas_al_dia(origen):
    """Los contratos corren con el código de main y la cuarentena con el que este proceso cargó al arrancar. El 26/12
    (run 51870081469) la regla de sinopsis cortada entró 19 min después de arrancar: el contrato nuevo señaló libros que
    el reparador viejo no sabía arreglar, apartó 281 ya publicados y gastó dos horas. Sin `origen` no hay relevo posible."""
    if origen and (modulos := modulos_propios.cambiados('reading_quarantine')):
        raise CodigoRelevado(origen, modulos)


def exigir_tiempo(origen, vuelta=0.0):
    """Suelta antes de empezar una vuelta de montaje que no cabe (29/11: solo lo miraban los traslados, así que un
    montaje largo tras una consulta nueva, o una vuelta más de contratos, podía acabar cancelado por GitHub).

    `vuelta`: lo que tardó la anterior, en segundos. Sin `origen` no hay datos a salvo: se sigue hasta el final."""
    limite = publisher.publication.limite_del_job()
    if limite is None or not origen:
        return
    restante, necesita = limite - time.monotonic(), max(MIN_TRASLADO, vuelta)
    if restante < necesita:
        raise MontajeAplazado(origen, restante, necesita)


def ahora_utc():
    """Instante de la carga (ISO, UTC), con el reloj con que refresh_offers fecha los puestos de ventas."""
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def ultimo_barrido(root=ROOT):
    """Instante (ISO) del último barrido de precios que lleva el árbol: el `actualizado_en` más reciente de los puestos
    de ventas de assets/reading-market.json, que solo escribe refresh_offers con los grupos guardados. No sirve la mayor
    `precios_amazon_revision`: las altas de cada carga la fechan hoy (catalogo_amazon) y el barrido parecería al día."""
    market = read_json(root / 'assets/reading-market.json', {})
    return max((str(e.get('actualizado_en') or '') for e in market.get('sales_ranks', []) if isinstance(e, dict)), default='')


def _instante(texto):
    valor = datetime.fromisoformat(texto.replace('Z', '+00:00'))
    return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)


# El barrido tiene su job (Precios Amazon, reading-prices-sync.yml, cada noche): si su último barrido tiene más de
# esto, el job no corrió o no guardó nada y la carga hace el barrido de respaldo.
BARRIDO_RESPALDO_HORAS = 24
BARRIDO_AVISO_HORAS = 48   # aplazado tanto tiempo ya no es un turno perdido: se avisa


def barrido_vencido(ultimo, ahora):
    """¿Debe la carga consultar Amazon (barrido de precios y portadas de respaldo), aunque reanude datos guardados?

    El barrido de cada noche lo hace el job Precios Amazon, fuera del camino crítico de la carga (18/12, run
    50182197198: dentro de la carga se comió el job y se perdió todo). La carga solo lo hace si el último barrido
    tiene más de BARRIDO_RESPALDO_HORAS o no hay ninguno. Reanudar con un barrido así de viejo tampoco basta: del 13 al
    17/12 cada PR de datos salió roja, la carga siguiente la trasladó «sin nueva consulta» y main se quedó sin precios."""
    if not ultimo:
        return True
    return _instante(ahora) - _instante(ultimo) > timedelta(hours=BARRIDO_RESPALDO_HORAS)


def anunciar_barrido_vencido(origen):
    print(f'::notice::Los datos de {origen} traen el barrido de precios de {ultimo_barrido() or "ningún día"}, de hace '
          f'más de {BARRIDO_RESPALDO_HORAS} h ({ahora_utc()}): se trasladan y además se consulta Amazon (altas y barrido '
          'de respaldo de precios y portadas).', flush=True)


def motivo_para_consultar(origen, altas, ahora):
    """¿Por qué una carga que reanuda datos guardados debe consultar igualmente las fuentes? None = no hace falta.

    Reanudar sin consultar solo ahorra repetir el trabajo de la misma noche. Del 14 al 19/12/2026 cada carga de
    respaldo recuperó un punto de guardado del día anterior con 0 libros nuevos, lo publicó «sin nueva consulta» y
    la noche terminó sin altas: seis días sin novedades en un portal de novedades. Se consulta si el barrido de
    precios está vencido, si lo reanudado no trae altas o si es de otro día (Madrid) que el de la carga."""
    if barrido_vencido(ultimo_barrido(), ahora):
        return 'barrido de precios vencido'
    if not altas:
        return 'sin altas'
    dia = re.search(r'\d{4}-\d{2}-\d{2}', origen or '')
    hoy = _instante(ahora).astimezone(ZoneInfo('Europe/Madrid')).date().isoformat()
    if not dia or dia.group(0) != hoy:
        return f'de otro día ({dia.group(0) if dia else "sin fecha"}, hoy {hoy})'
    return None


def anunciar_consulta(origen, motivo):
    if motivo == 'barrido de precios vencido':
        return anunciar_barrido_vencido(origen)
    print(f'::notice::Los datos de {origen} se reanudan y además se consultan las fuentes: {motivo}.', flush=True)


def unir_heredado(report, heredado):
    """Informe de una carga que consulta sobre datos reanudados: sus altas se suman a las de la consulta."""
    heredadas = list(heredado['new_books'])
    stats = {**report['stats'], 'reanudada_con_barrido_vencido': True}
    stats['accepted'] = int(stats.get('accepted', 0)) + len(heredadas)
    return {**report, 'new_books': heredadas + [b for b in report['new_books'] if b not in heredadas], 'stats': stats}


def exigir_arbol_limpio():
    if subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=ROOT, text=True).strip():
        cambios = git_estado.rutas(ROOT)  # con las rutas: el 27/12 el error no decía cuáles eran
        raise ValueError(f'La publicación automática exige un checkout limpio: {len(cambios)} ruta(s), {", ".join(cambios[:10])}')


def refresh(*, publish=False):
    config = read_json(ROOT / 'data/reading-intake-config.json')
    if publish:
        exigir_arbol_limpio()
    if publish and not config.get('autopublish'):
        raise ValueError('Autopublicación desactivada en la configuración')
    if publish:
        reconcile_deploy()
    # A failed previous batch stays inspectable; never pile up duplicate writers.
    opened = gh_listas.lista(publisher.publication.gh, 'pr', 'list', '--state', 'open', '--base', 'main', '--json', 'headRefName')
    pending = pending_batches(opened)
    heredado = None  # datos reanudados (traslado o punto de guardado) con el barrido de precios vencido: siguen a la consulta
    if pending:
        current = reconcile_pending(pending) if publish else pending[-1]
        action = publisher.resume_pending(current) if publish else 'resumed'
        if action == 'resumed':
            print('Carga pendiente conservada: ' + current)
            if publish:
                chain_report(0, reanudada=current)
            return
        if action == 'esperar_main':
            # Rojo de CÓDIGO en main (no de datos): no se cierra, traslada ni regenera nada y no se consultan las
            # fuentes; los datos quedan como están hasta que main-contratos vuelva a verde.
            print(f'::warning title=Rojo de código en main::{current} está en rojo por un contrato que también falla en main: '
                  'no es un fallo de datos. Los datos no se tocan; la carga espera a que main vuelva a verde.', flush=True)
            if publish:
                chain_report(0, rojo_de_codigo_en_main=current, clase_rojo='codigo')
            return
        if action == 'carry':
            if sin_tiempo_para_trasladar(current):
                return
            replaced = json.loads(publisher.publication.gh('pr', 'view', current, '--json', 'number'))['number']
            skipped, roja = [], pr_en_rojo(current)
            try:
                carried = carry(current, skipped=skipped)
            except Exception as exc:  # noqa: BLE001
                report_stuck(current, exc, number=replaced)
                carried = replaced = None
            report_skipped(current, skipped)
            if carried is not None:
                print(f'Datos de #{replaced} trasladados a main sin nueva consulta: {len(carried)} libros nuevos', flush=True)
                motivo = motivo_para_consultar(current, carried, ahora_utc())
                if not motivo:
                    chain_report(len(carried), trasladada_de=current, new_books=carried)
                    return publicar_recuperado({'new_books': carried, 'updated_books': [], 'stats': {}},
                                               replaced=replaced, source=current, amplia=roja)
                # Reanudar evita repetir trabajo del mismo día, no dejar los precios en el de ayer (13→17/12).
                heredado = {'new_books': carried, 'replaced': replaced, 'source': current, 'amplia': roja}
                anunciar_consulta(current, motivo)
            elif replaced is not None:
                publisher.close_proposal(replaced, 'Sus datos fuente ya están en main (o main ganó en los mismos libros). Se conserva '
                                         'esta propuesta y su rama como referencia; el escritor vuelve a consultar las fuentes.')
    if publish and not heredado:
        # Una ejecución anterior consultó y no llegó a abrir PR: se publica eso, sin consultar de nuevo.
        try:
            reunido = reunir_guardados(datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat())
        except SinTiempo:
            return  # sin_tiempo_para_trasladar ya dejó la cadena encargada
        if reunido:
            carried, saved = reunido
            motivo = motivo_para_consultar(saved, carried, ahora_utc())
            if not motivo:
                # La cadena nocturna lee el informe: un lote recuperado también encadena el siguiente.
                chain_report(len(carried), consumed=saved, recuperado_de=saved, new_books=carried)
                return publicar_recuperado({'new_books': carried, 'updated_books': [], 'stats': {}}, checkpoint=saved)
            heredado = {'new_books': carried, 'consumed': saved}
            anunciar_consulta(saved, motivo)
    # Con datos recuperados de otra carga, sinopsis, autores y sellos reservan una vuelta de montaje más: con la reserva
    # de una sola, la segunda vuelta no cabía y la carga se aplazaba noche tras noche (21→23/12, 7 ramas sin montar).
    RESERVA['extra'] = CICLO_CI_PR if heredado else 0
    if heredado:
        # 24/12 (run 51485895680): los datos trasladados traían 14 portadas con otra huella en el manifiesto. assemble()
        # lo reconcilia, pero las altas y los sellos validan antes: una sola portada (isbn-9788430629770) tiraba todas.
        cover_store.reconcile_local(ROOT)
    if publish:
        # Ningún libro defectuoso para a los demás (David, 24/12: tres días sin publicar por dos libros). La cuarentena
        # solo corría al montar, pero las altas y los sellos validan el catálogo entero antes: un libro que ya venía mal,
        # por la causa que sea, tiraba la hora de altas completa. Aquí sale (o vuelve a su versión publicada) primero.
        apartados = reading_quarantine.apply(ROOT)
        print(f'Cuarentena antes de las altas: {len(apartados)} libros apartados', flush=True)
    amazon = config.get('amazon_catalogo', {}).get('enabled')
    failure = None
    if amazon and publish:
        # Un fallo de las altas no puede dejar la noche sin precios ni portadas (09/11: un ISBN repetido tumbó
        # refresh() antes de market_refresh). Se deshacen sus escrituras, siguen precios y portadas y la noche acaba
        # degradada (issue por causa), no en rojo: un rojo cortaba la cadena y lanzaba un reintento inútil (R2-07).
        # SystemExit también: catalogo_amazon sale así sin credenciales o con una respuesta ilegible (R2-04 GPT, 26/11).
        antes_altas = git_estado.foto(ROOT, *SOURCE_PATHS) if heredado else None
        try:
            anotar('Altas')
            report = amazon_intake(config, publish)
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            failure = exc
            print(f'::error::Altas de Amazon fallidas ({type(exc).__name__}: {exc}); se descartan y siguen precios y portadas',
                  flush=True)
            if heredado:  # discard_intake_writes volvería a HEAD y se llevaría los datos reanudados
                git_estado.restaurar(ROOT, antes_altas, *SOURCE_PATHS)
            else:
                discard_intake_writes()
            report = {'new_books': [], 'updated_books': [], 'stats': {'accepted': 0, 'fuente': 'amazon_catalogo',
                                                                      'error': f'{type(exc).__name__}: {exc}'}}
    elif amazon:
        report = amazon_intake(config, publish)
    else:
        report = ingest(config, ROOT, ROOT / '.ci/reading-editorial-cache', apply=publish, isbns=radar_isbns(config))
    if heredado:
        report = unir_heredado(report, heredado)
    write_if_changed(ROOT / '.ci/reading-intake/publisher-report.json', report)
    print(json.dumps(report['stats'], ensure_ascii=True), flush=True)
    # Con libros esperando (de otro día o de las altas de hoy), primero se publican: ningún repaso va por delante
    # (portadas y precios, sinopsis, autores y sellos: 47 min en la carga del 24/12, run 51485895680, con 932 altas
    # esperando). Tienen su propio job: Precios Amazon (precios_job) y Autores pendientes (autores_job, también sinopsis).
    urgente = bool(report.get('new_books'))
    if not publish:
        if amazon:
            sinopsis_refresh(config, publish=False)
        return
    if amazon and urgente:
        sinopsis_guardadas()
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    # Las altas, a salvo antes de precios y sinopsis (r29): esas fases tardan y, si el runner muere o el job agota su
    # tiempo en medio, antes se perdía la noche entera. Mejor esfuerzo: el guardado final, tras ellas, es el que cuenta.
    temprano = None
    if report.get('new_books') or report.get('updated_books'):
        try:
            temprano = save_checkpoint(day)
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            print(f'::warning::Guardado previo a precios fallido ({type(exc).__name__}: {exc}); se guarda al final',
                  flush=True)
    # Un fallo de precios o portadas (API caída, respuesta rara de un libro) no puede llevarse las altas: antes
    # tumbaba la carga antes de save_checkpoint y la noche se perdía. Se deshace solo lo escrito por el mercado.
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    market_failure = None
    MARKET_STATUS.clear()
    # El barrido de precios y portadas de Amazon (~2 h 38 min) va en su job, Precios Amazon (precios_job): aquí solo
    # de respaldo, si ese job lleva más de un día sin barrer. Así no vuelve al camino crítico de la carga (18/12).
    if urgente:
        print('::notice::Hay libros sin publicar: primero se publican; sin repaso de precios, portadas, sinopsis, autores '
              'ni sellos (van en sus jobs)', flush=True)
    respaldo = not urgente and barrido_vencido(ultimo_barrido(), ahora_utc())
    print(f'Barrido de precios: {"de respaldo en la carga" if respaldo else "lo hace el job Precios Amazon"} '
          f'(último: {ultimo_barrido() or "ninguno"})', flush=True)
    anotar('Precios y formatos' + (' (barrido de respaldo)' if respaldo else ''))
    try:
        # Con libros esperando, sin barrido (respaldo es False): solo valoraciones y formatos, que no tienen otro job;
        # el repaso de portadas y precios (26,5 min el 24/12) queda para Precios Amazon.
        changed = market_refresh(config, barrido=respaldo)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        market_failure = exc
        print(f'::error::Precios y portadas fallidos ({type(exc).__name__}: {exc}); se deshacen y siguen las altas',
              flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
        changed = False
    if market_failure is None and MARKET_STATUS.get('precios') in PROVIDER_DOWN:
        # refresh_offers no lanza si el proveedor cae: devuelve el estado. Cuenta como fase fallida (los grupos ya
        # guardados se quedan, no se deshacen), para que ningún aviso diga que se publicaron los precios (CodeRabbit #1595).
        market_failure = RuntimeError(f"proveedor de precios: {MARKET_STATUS['precios']}")
    # Las altas de Amazon llegan sin sinopsis y `ingest` (que las completaba) no corre en esta ruta: fase propia, con
    # la misma regla que el mercado (si falla, se deshace solo lo suyo). Entre el 17/11 y el 29/11 no corrió ninguna noche.
    synopsis_failure = None
    if amazon and not urgente:
        antes = git_estado.foto(ROOT, *SOURCE_PATHS)
        anotar('Sinopsis')
        try:
            changed = sinopsis_refresh(config, publish=True) or changed
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            synopsis_failure = exc
            print(f'::error::Sinopsis fallidas ({type(exc).__name__}: {exc}); se deshacen y sigue la carga', flush=True)
            git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
    # Fotos, vida e identificadores de los autores (Wikidata y Commons). Hasta el 03/12 era un script a mano que no
    # corría ninguna noche: 166 autores nunca se miraron y 129 casados seguían sin foto. Misma regla que las sinopsis.
    authors_failure = None
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    if not urgente:
        anotar('Autores')
    try:
        changed = (not urgente and autores_refresh()) or changed
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        authors_failure = exc
        print(f'::error::Autores fallidos ({type(exc).__name__}: {exc}); se deshacen y sigue la carga', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
    # Fichas de sello: la cola de sellos sin ficha la consumía solo un lote a mano (6,8 mil libros sin enlace, 16/12).
    # Cada noche enlaza con las fichas existentes y crea las de los sellos que todostuslibros confirma, por nº de libros.
    publishers_failure = None
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    if not urgente:
        anotar('Sellos')
    try:
        changed = (not urgente and sellos_refresh()) or changed
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        publishers_failure = exc
        print(f'::error::Fichas de sello fallidas ({type(exc).__name__}: {exc}); se deshacen y sigue la carga', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
    # Primero a salvo y luego a main: si follow_main no puede ni restaurar la ingesta sobre su base, lo consultado
    # ya está en la rama de datos y la siguiente ejecución lo recupera con carry (r25-03). Reescribe el guardado
    # previo, si lo hubo, en vez de dejar dos ramas con la misma noche.
    saved = save_checkpoint(day, branch=temprano)
    if saved is None and temprano:
        drop_checkpoint(temprano)  # nada que guardar ya: que carry no recupere una foto vieja
    consumido = (heredado or {}).get('consumed')
    if saved and consumido and consumido != saved:
        # El guardado nuevo ya lleva lo recuperado: si el montaje se aplaza, la siguiente carga parte de él y no
        # vuelve a la rama más antigua (21→23/12 cada carga recuperaba la del 21 y guardaba otra más).
        drop_checkpoint(consumido)
        heredado = {k: v for k, v in heredado.items() if k != 'consumed'}
    follow_main()
    health_report(config)
    if amazon and not failure:
        # Solo ahora: los libros ya están a salvo en la rama de datos (o no había nada), así que la cola de
        # semillas puede avanzar sin perder ninguno si después falla la PR.
        estado.guardar(f'Estado de la ingesta {day}: {len(report["new_books"])} altas')
    aplazada = None
    try:
        result = assemble(report, changed=changed, checkpoint=saved, **{k: v for k, v in (heredado or {}).items()
                                                                         if k in ('replaced', 'source', 'amplia')})
        drop_checkpoint((heredado or {}).get('consumed'))  # sus datos ya viajan en este lote
    except publisher.publication.PrAbierta as exc:
        # La PR queda para la siguiente carga, pero los avisos de fallo y el rojo con las dos fases caídas siguen
        # (CodeRabbit #1597): el reintento nocturno depende de ellos.
        aplazada, result = exc, None
    # R3-12 GPT (26/11): si fallan las dos, ninguna frase puede decir que la otra sí se publicó.
    both = failure is not None and market_failure is not None
    # Aplazada, nada está publicado todavía: los datos esperan en su rama o en la PR (CodeRabbit #1663).
    degrade('altas de Amazon', failure, 'tampoco se renovaron precios' if both else 'precios y portadas '
            + ('siguen guardados, pendientes de publicar' if aplazada else 'sí se publicaron'))
    degrade('precios y portadas', market_failure, 'tampoco hubo altas' if both else 'las altas '
            + ('siguen guardadas, pendientes de publicar' if aplazada else 'sí se publicaron'))
    degrade('sinopsis', synopsis_failure, 'el resto de la carga siguió')
    degrade('fichas de autor', authors_failure, 'el resto de la carga siguió')
    degrade('fichas de sello', publishers_failure, 'el resto de la carga siguió')
    if both:
        raise failure  # nada se publicó: en rojo para que entre el reintento (puede ser la red o el proveedor)
    if aplazada:
        raise aplazada
    return result


def sin_altas_por_espacio(day, motivo='espacio'):
    """0 altas por el freno de espacio no es un fallo de código (no despierta al reparador), pero tampoco puede
    pasar en silencio: del 27/11 al 02/12 la carga corrió noches enteras sin dar altas y nadie lo vio.
    Anotación roja en el run, línea en el resumen e issue `aviso-carga` (una, con un comentario por noche).
    `motivo='sin-medida'`: no hay medida del último despliegue (no se sabe si cabe); el aviso lo dice así."""
    if motivo == 'sin-medida':
        text = (f'Carga sin altas el {day}: no hay medida del último despliegue (artefacto presupuesto-sitio) y sin '
                'ella no se dan altas (clase presupuesto). Siguen precios y fechas. Salida: que deploy-pages.yml '
                'vuelva a terminar y suba la medida.')
        titulo = 'Carga sin altas: falta la medida del sitio'
    else:
        text = (f'Carga sin altas el {day}: el sitio pasa del freno de {presupuesto.FRENO_MB} MB de GitHub Pages '
                '(clase presupuesto). Siguen precios y fechas. Salida: corte del apex a Workers '
                '(docs/CLOUDFLARE-WORKERS-REPARTO.md), que quita el freno con un cambio de config/workers-reparto.json y el DNS.')
        titulo = 'Carga sin altas: sitio lleno (freno de espacio de Pages)'
    print(f'::error::{text}', flush=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(text + '\n')
    open_issue(titulo, text, label='aviso-carga')


def degrade(phase, exc, kept):
    """Una fase que falló sin llevarse la otra: issue `fallo` por causa (una, no una por noche) y aviso en el job.

    La carga sale en verde para que la cadena siga y el reintento no repita lo ya publicado."""
    if exc is None:
        return
    anotar_fase(phase)
    cause = f'{type(exc).__name__}: {exc}'[:300]
    text = f'Carga degradada: fallaron las {phase} ({cause}); {kept}.'
    print(f'::error::{text}', flush=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(text + '\n')
    run = publisher.publication.run_url()
    trace = ''.join(traceback.format_exception(exc))[-3000:]
    try:
        open_issue(f'Carga degradada: {phase} ({type(exc).__name__})',
                   f'{text}\n\nRun: {run}\n\n```\n{trace}\n```')
    except Exception as issue_exc:  # noqa: BLE001 - R3-09 GPT (26/11): sin issue, el aviso queda en el log y el resumen
        print(f'::warning::No se pudo abrir la issue de carga degradada: {type(issue_exc).__name__}: {issue_exc}', flush=True)


def fichas_de_autor_y_sello():
    """Autores y sellos para un lote recuperado o trasladado sin nueva consulta. Esas rutas publicaban con `assemble`
    sin pasar por estas fases: del 15/12 al 18/12 la noche acabó en recuperaciones y ningún autor nuevo se buscó en
    Wikidata (2.522 sin mirar). Misma regla que en la carga normal: si una falla, se deshace solo lo suyo.
    Devuelve las fases caídas, para avisar con `degrade` tras publicar."""
    caidas = []
    for fase, paso in (('fichas de autor', autores_refresh), ('fichas de sello', sellos_refresh)):
        antes = git_estado.foto(ROOT, *SOURCE_PATHS)
        try:
            paso()
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            caidas.append((fase, exc))
            print(f'::error::{fase} fallidas ({type(exc).__name__}: {exc}); se deshacen y sigue la carga', flush=True)
            git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
    return caidas


def altas_de_autor():
    """Ficha mínima para los autores que estrena el lote: solo datos nuestros, sin red ni búsquedas. Sin ella, un autor
    nuevo con dos libros incumple el contrato en cada vuelta de montaje (52030764875, 27/12: «72 Kilos»)."""
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    try:
        path = ROOT / AUTORES_DATOS[0]
        payload = json.loads(path.read_text(encoding='utf-8'))
        hechas = authors_enrich.altas(payload, ROOT, datetime.now(ZoneInfo('Europe/Madrid')).date())
        if any(hechas.values()):
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')
            reading_quarantine.build.load_author_records(path)
        print('Autores del lote: ' + json.dumps(hechas), flush=True)
    except Exception as exc:  # noqa: BLE001 - el contrato sigue ahí para lo que no se haya podido dar de alta
        print(f'::warning::Altas de autor fallidas ({type(exc).__name__}: {exc}); se deshacen y sigue la carga', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)


def publicar_recuperado(report, **kwargs):
    """`assemble` de un lote recuperado, con sus fases de autor y sello antes y su aviso de fase caída después.

    Con libros esperando, ningún repaso va por delante de publicarlos (24/12): autores y sellos quedan para su job."""
    if report.get('new_books'):
        sinopsis_guardadas()
        altas_de_autor()
        caidas = []
    else:
        caidas = fichas_de_autor_y_sello()
    result = assemble(report, changed=True, **kwargs)
    for fase, exc in caidas:
        degrade(fase, exc, 'el resto de la carga siguió')
    return result


def anotar_fase(phase):
    """Apunta la fase caída en $RUNNER_TEMP/carga-degradada.json: el libro de la noche (noche.py cerrar) la cierra
    `degradado` en vez de `publicado` y vuelve a cargar si faltó algo esencial. Fuera de Actions no hace nada."""
    temp = os.environ.get('RUNNER_TEMP')
    if not temp:
        return
    ruta = Path(temp, 'carga-degradada.json')
    try:
        fases = json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        fases = []
    if phase not in fases:
        ruta.write_text(json.dumps([*fases, phase], ensure_ascii=False), encoding='utf-8')


INTAKE_PATHS = ('data', 'assets/reading-covers')


def discard_intake_writes(root=ROOT):
    """Deshace lo que una ingesta a medias dejó en el catálogo y las portadas (seguidos y nuevos)."""
    tracked = [p for p in INTAKE_PATHS if subprocess.run(['git', 'ls-files', '--', p], cwd=root, check=True,
                                                         capture_output=True, text=True).stdout.strip()]
    if tracked:
        subprocess.run(['git', 'checkout', 'HEAD', '--', *tracked], cwd=root, check=True)   # argv-acotado: subconjunto de INTAKE_PATHS
    subprocess.run(['git', 'clean', '-fdq', '--', *INTAKE_PATHS], cwd=root, check=True)


def health_report(config):
    """Salud del catálogo (scripts/catalogue-health-report.py): solo informa y nunca para la carga.

    Va antes de estado.guardar para que su copia (.local/catalogo/salud.json) viaje en la rama catalogo-estado y la
    noche siguiente compare con esta."""
    budget = str(int(config.get('salud_catalogo', {}).get('consultas_amazon', 20)))
    try:
        subprocess.run([sys.executable, 'scripts/catalogue-health-report.py', '--amazon', budget], cwd=ROOT,
                       check=False, timeout=900)
    except Exception as exc:  # noqa: BLE001 - un informe roto no puede tumbar la publicación
        print(f'Informe de salud no generado: {exc}', flush=True)


def amazon_intake(config, publish):
    """Altas de scripts/catalogo_amazon.py (semillas por ISBN + sellos) con el estado de la rama catalogo-estado.

    Mismo informe que la ingesta editorial: `new_books` y `stats.accepted` encadenan el siguiente lote nocturno.
    En prueba (sin --publish) no se toca el catálogo ni se guarda el estado."""
    settings = config['amazon_catalogo']
    estado.restaurar()
    catalogue_path = ROOT / 'data/reading-catalogue.json'
    before = catalogue_store.ids(catalogue_store.load(catalogue_path))
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    altas = int(settings.get('altas', 1000))
    if pausa := settings.get('altas_en_pausa'):
        # Pausa pedida, no un fallo: sin issue ni noche degradada. Sinopsis, precios, portadas y autores de los libros
        # publicados siguen, con el tiempo que gastaban las altas.
        print(f'::notice::Altas en pausa ({pausa})', flush=True)
        return {'new_books': [], 'updated_books': [], 'stats': {'accepted': 0, 'fuente': 'amazon_catalogo', 'altas_en_pausa': True}}
    if publish:
        # R5-1: Pages admite 1 GB. Sin sitio (o sin medida) no hay altas; precios y fechas siguen. No es un fallo:
        # la noche acaba degradada y no despierta al reparador. `--altas 0` no sirve: catalogo_amazon lo toma por 1000.
        libros_ahora = presupuesto.publicados(catalogue_store.load(catalogue_path))
        altas = min(altas, presupuesto.cupo_de_hoy(estado.WORK, day, libros_ahora))
        if altas <= 0:
            motivo = presupuesto.motivo_sin_cupo(estado.WORK, day, libros_ahora)
            if motivo == 'tope':
                # Tope diario propio ya alcanzado: no es sitio lleno ni pide migrar.
                print(f'::notice::Sin altas el {day}: tope diario READING_TOPE_ALTAS_DIA alcanzado.', flush=True)
            else:
                sin_altas_por_espacio(day, motivo)
            return {'new_books': [], 'updated_books': [], 'stats': {'accepted': 0, 'fuente': 'amazon_catalogo',
                                                                   'degradada': 'tope' if motivo == 'tope' else 'presupuesto'}}
    # La prueba solo comprueba credenciales y fuentes con unas pocas peticiones: ni transforma ni gasta cuota.
    phase, requests = ('todo', int(settings.get('peticiones', 600))) if publish else ('descargar', 20)
    import catalogo_amazon
    code = catalogo_amazon.main([phase, '--dia', day, '--peticiones', str(requests), '--altas', str(altas)])
    new = sorted(catalogue_store.ids(catalogue_store.load(catalogue_path)) - before)
    if publish:
        # Guardadas (cupo) y, aparte, las que llegaron a main: del 22 al 24/12 contaba 353 y 978 que no llegaron.
        presupuesto.anotar(estado.WORK, day, len(new), presupuesto.publicadas_en_main())
    summary = read_json(catalogo_amazon.WORK / f'informe-{day}.json', {})
    if code:
        # Libros vaciados o desaparecidos respecto a la foto anterior. No lo causa la ingesta (solo añade y enlaza);
        # abortar dejaría la foto vieja en catalogo-estado y bloquearía todas las noches siguientes. Se avisa.
        print('::warning::Revisión del catálogo: campos vaciados o libros desaparecidos respecto a la foto anterior; '
              'ver .ci/reading-intake/amazon-catalogo.json', flush=True)
    write_if_changed(ROOT / '.ci/reading-intake/amazon-catalogo.json', summary)
    return {'new_books': new, 'updated_books': [], 'stats': {'accepted': len(new), 'fuente': 'amazon_catalogo',
                                                               'regresion': bool(code)}}


CATALOGO_MAXIMO = 90 * 1024 * 1024   # GitHub rechaza ficheros de 100 MB; las sinopsis no pueden dejar la carga sin push
# Un ciclo de CI de la PR de datos con su publicación (~75 min, reading-catalogue-sync.yml).
CICLO_CI_PR = 75 * 60
# Lo que necesita lo que viene tras una fase de consulta (sinopsis, autores, sellos, precios del job propio): montar
# la PR (MIN_TRASLADO) y un ciclo de su CI. Una sola definición (18/12): había otra de 75 min más abajo que, por ser
# la última, valía también para estas fases desde #1795 y les dejaba 45 min de montaje sin reservar.
RESERVA_PUBLICAR = MIN_TRASLADO + CICLO_CI_PR
SINOPSIS_ENSAYO = 5
SINOPSIS_MINIMO = 10 * 60           # una publicación previa no consume también todo el tiempo de esta fase


AUTORES_DATOS = ('data/reading-authors.json', 'data/reading-authors-wikidata.json', 'data/reading-premios.json', 'data/reading-premios-palmares.json', 'data/reading-author-links.json',
                 'data/reading-personas-fotos.json', 'data/reading-publisher-logos.json')
# La fase va la última y precios agota el plazo antes: del 08/12 al 11/12 salió «plazo agotado tras 0/2627» y ningún
# autor nuevo tuvo foto. Tiene siempre este rato, aunque el plazo común ya haya vencido: sobra para las altas de un día.
AUTORES_MINIMO = 10 * 60
# La identidad por lotes (100 autores por consulta) tiene este rato en el job Autores pendientes aunque haya una carga
# esperando. El 26/12 cedió el turno antes del primer lote: miró 0 de 23.136, y 21.620 autores no se habían buscado nunca.
# Acabado el atraso son unos segundos. 0 = sin rato propio (dentro de la carga, que tiene sus libros por publicar).
LOTES_AUTORES = {'garantizado': 0}
LOTES_AUTORES_JOB = 25 * 60


def autores_refresh():
    """Una pasada de enriquecimiento de autores dentro del plazo del job, con la comprobación de sus webs oficiales
    (nuevas o caducadas). Devuelve si cambió cualquiera de sus datos: también el informe de Wikidata (búsquedas fallidas,
    versión de la búsqueda de fotos) o el de enlaces, que sin publicarse se repetirían cada noche (Codex #1753)."""
    paths = [ROOT / p for p in AUTORES_DATOS]
    before = [p.read_bytes() if p.exists() else None for p in paths]
    limite = publisher.publication.limite_del_job()
    inicio = time.monotonic()
    plazo = lambda: CEDER['si']() or (limite is not None and time.monotonic() - inicio >= AUTORES_MINIMO  # noqa: E731
                                      and limite - time.monotonic() < RESERVA_PUBLICAR + RESERVA['extra'])
    # Primero las fotos de Amazon (las localizó el lector de páginas de autor): son unas decenas de descargas de
    # segundos. Al final llegaban con el plazo ya agotado por Wikidata y no entraba ninguna (22/12: 56 candidatos,
    # 0 fotos, sin errores). 25/12: ahora son miles; van primero y con el mismo plazo, que les garantiza AUTORES_MINIMO.
    # Wikidata no pisa una foto puesta; con 1810 autores pendientes allí, esperar era no tenerla.
    try:
        fotos_amazon = author_photos.amazon_run(ROOT, stop=plazo, log=lambda m: print(m, flush=True))
    except Exception as exc:  # catalogo-estado ilegible no frena el resto de la pasada
        fotos_amazon = {'error': type(exc).__name__}
        print(f'::warning::Fotos de Amazon fallidas: {type(exc).__name__}: {exc}', flush=True)
    garantia, inicio_wikidata = LOTES_AUTORES['garantizado'], time.monotonic()
    propio = {'stop_lotes': lambda: plazo() and time.monotonic() - inicio_wikidata >= garantia} if garantia else {}
    stats = authors_enrich.run(ROOT, stop=plazo, log=lambda m: print(m, flush=True), **propio)
    stats['fotos_amazon'] = fotos_amazon
    try:  # los que Wikidata no casó: foto de cabecera de su Wikipedia, con el mismo plazo
        stats['fotos_wikipedia'] = author_photos.run(ROOT, stop=plazo, log=lambda m: print(m, flush=True))
    except Exception as exc:  # Wikipedia caída no deshace lo casado en Wikidata
        print(f'::warning::Fotos por Wikipedia fallidas: {type(exc).__name__}: {exc}', flush=True)
    try:  # quienes actúan, dirigen o ponen música en las películas de los libros
        stats['fotos_personas'] = fotos_personas.run(ROOT, stop=plazo, log=lambda m: print(m, flush=True))
    except Exception as exc:  # Wikidata caída: se repite en la próxima pasada
        print(f'::warning::Fotos de personas fallidas: {type(exc).__name__}: {exc}', flush=True)
    try:  # quienes traducen, ilustran o narran, con nombre poco corriente y ese oficio en Wikidata
        publicados = [b for b in catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado', 'publicado') == 'publicado']
        stats['fotos_oficios'] = fotos_personas.run_oficios(publicados, ROOT, stop=plazo, log=lambda m: print(m, flush=True))
    except Exception as exc:
        print(f'::warning::Fotos de traductores, ilustradores y voces fallidas: {type(exc).__name__}: {exc}', flush=True)
    try:
        stats['logos_editoriales'] = editoriales_logos.run(ROOT, maximo=60, log=lambda m: print(m, flush=True))
    except Exception as exc:  # sin red: se repite en la próxima pasada
        print(f'::warning::Logos de editoriales fallidos: {type(exc).__name__}: {exc}', flush=True)
    try:
        stats['palmares'] = palmares_premios.refrescar(ROOT, log=lambda m: print(m, flush=True))
    except Exception as exc:  # Wikidata caída: queda el palmarés anterior y se repite en la próxima pasada
        print(f'::warning::Palmarés de premios fallido: {type(exc).__name__}: {exc}', flush=True)
    print('Autores: ' + json.dumps(stats, ensure_ascii=True), flush=True)
    write_if_changed(ROOT / '.ci/reading-intake/autores-report.json', stats)
    try:
        print('Enlaces de terceros: ' + json.dumps(authors_enrich.third_party_links.check(ROOT), ensure_ascii=True), flush=True)
    except Exception as exc:  # un fallo de red en las webs no tumba la fase de autores
        print(f'::warning::Comprobación de webs de autores fallida: {exc}', flush=True)
    after = [p.read_bytes() if p.exists() else None for p in paths]
    if after[0] != before[0]:
        # El contrato del builder, aquí y no en assemble: el 05/12 un campo nuevo (wikidata_descripcion) pasó la fase y
        # tumbó la carga entera horas después, con los precios de toda la noche. Si falla, la fase se deshace y sigue.
        reading_quarantine.build.load_author_records(paths[0])
    return after != before


RESERVA = {'extra': 0}    # tiempo de más que guardan autores y sellos (una vuelta de montaje si hay datos recuperados)
SELLOS_SIN_PLAZO = 30      # claves de sello probadas sin plazo de job (ensayos locales)
SELLOS_MINIMO = 3 * 60     # rato garantizado aunque el plazo común ya haya vencido


def sellos_refresh():
    """Una pasada de `editoriales_desde_libros.procesar` sobre el catálogo del job: devuelve si cambió algún dato
    publicado (libros enlazados o fichas de sello nuevas). Un sello que la fuente no confirma se anota en la memoria de
    intentos del estado y no se repite en 30 días: la cola avanza cada noche en vez de pedir los mismos nombres."""
    from editoriales_desde_libros import procesar
    from reading_ttl_source import consulta_ttl
    limite = publisher.publication.limite_del_job()
    inicio = time.monotonic()
    plazo = lambda: CEDER['si']() or (limite is not None and time.monotonic() - inicio >= SELLOS_MINIMO  # noqa: E731
                                      and limite - time.monotonic() < RESERVA_PUBLICAR + RESERVA['extra'])
    # Con plazo de job no hay cupo propio: el tope de 30 por noche dejaba 859 sellos en cola (18/12, 26 altas por
    # noche). Corta el plazo, que reserva lo de publicar, o el 429/403 de la fuente.
    tope = None if limite is not None else SELLOS_SIN_PLAZO
    stats, changed = procesar(ROOT, max_sellos=tope, consulta=consulta_ttl(), escribir=True, stop=plazo,
                              today=datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat())
    print('Sellos: ' + json.dumps(dict(stats), ensure_ascii=True), flush=True)
    write_if_changed(ROOT / '.ci/reading-intake/sellos-report.json', dict(stats))
    return changed


def sinopsis_guardadas():
    """Coloca las sinopsis ya recogidas por «Sinopsis pendientes» en los libros que no la tienen: sin red, en segundos.

    25/12: con libros esperando la carga no busca sinopsis, y las recogidas (5.058 ese día) quedaban para otro job con su
    propia ronda de comprobaciones de más de una hora. Las que traen los libros nuevos también sirven ya a los textos.
    Si falla, se deshace solo lo suyo y la carga sigue. Devuelve cuántas puso."""
    path = ROOT / 'data/reading-catalogue.json'
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    try:
        if catalogue_store.largest_file_bytes(path) >= CATALOGO_MAXIMO:
            return 0
        books = catalogue_store.load(path)
        sin = [b for b in books['libros'] if not b.get('sinopsis_breve')]
        puestas = sinopsis_almacen.aplicar(books, sinopsis_almacen.abrir())
        if puestas:
            ordenar_prosa(sin)
        recursos = recursos_guardados(books)
        if puestas or recursos:
            catalogue_store.save(path, books)
        print(f'Sinopsis ya recogidas colocadas en la carga: {puestas}', flush=True)
        return puestas + recursos
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f'::warning::Sinopsis recogidas sin colocar ({type(exc).__name__}: {exc}); la carga sigue', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
        return 0


def recursos_guardados(books):
    """Los enlaces oficiales ya comprobados por «Recursos oficiales» (ficha editorial, primer capítulo…), sin red. Si su
    fichero no se lee, los libros se quedan como están."""
    try:
        cambiados = recursos_almacen.aplicar(books, recursos_almacen.abrir())
    except Exception as exc:  # noqa: BLE001 - estado ilegible: no para nada
        print(f'::warning::Recursos oficiales sin leer: {type(exc).__name__}: {exc}', flush=True)
        return 0
    print(f'Recursos oficiales colocados: {cambiados}', flush=True)
    return cambiados


def ordenar_prosa(sin):
    """Solo las recién puestas: no se toca el texto ya publicado de ningún otro libro."""
    for book in sin:
        for field in ('sinopsis_breve', 'sinopsis_completa'):
            if book.get(field):
                book[field] = tidy_prose(book[field])


def sinopsis_refresh(config, *, publish):
    """Sinopsis de las fichas que no la tienen (todostuslibros y Google Books). Devuelve si cambió algún libro o el
    registro de intentos. En prueba consulta unas pocas y no escribe: el ensayo comprueba la fase de verdad."""
    path, state_path = ROOT / 'data/reading-catalogue.json', ROOT / 'data/reading-intake-state.json'
    stats = {}
    if catalogue_store.largest_file_bytes(path) >= CATALOGO_MAXIMO:
        print('::warning::El catálogo roza el límite de GitHub por fichero: sin sinopsis nuevas', flush=True)
        return False
    books = catalogue_store.load(path)
    state = read_json(state_path, {'schema_version': 1, 'items': {}})
    sin = [b for b in books['libros'] if not b.get('sinopsis_breve')]
    try:  # las ya recogidas por «Sinopsis pendientes», de golpe y sin red (scripts/sinopsis_almacen.py)
        stats['synopses_almacen'] = sinopsis_almacen.aplicar(books, sinopsis_almacen.abrir()) if publish else 0
    except Exception as exc:  # noqa: BLE001 - estado ilegible: siguen las fuentes de siempre
        print(f'::warning::Sinopsis recogidas sin leer: {type(exc).__name__}: {exc}', flush=True)
    stats['recursos_oficiales'] = recursos_guardados(books) if publish else 0
    limite = publisher.publication.limite_del_job()
    inicio = time.monotonic()
    if not publish:
        config = {**config, 'max_ttl_synopsis': SINOPSIS_ENSAYO, 'max_google_synopsis': SINOPSIS_ENSAYO}
    sinopsis_de_respaldo(books, state, config, datetime.now(ZoneInfo('Europe/Madrid')).date(), stats,
                         parar=lambda: CEDER['si']() or limite is not None and (
                             limite - time.monotonic() < MIN_TRASLADO
                             or (time.monotonic() - inicio >= SINOPSIS_MINIMO
                                 and limite - time.monotonic() < RESERVA_PUBLICAR + RESERVA['extra'])))
    ordenar_prosa(sin)
    print('Sinopsis: ' + json.dumps(stats, ensure_ascii=True), flush=True)
    write_if_changed(ROOT / '.ci/reading-intake/sinopsis-report.json', stats)
    if not publish:
        return False
    changed = catalogue_store.save(path, books)
    return write_changed(state_path, state) or changed


# Los jobs de precios y de autores comparten turno con la carga (un solo escritor) y pueden durar 5 h; el 25/12 la carga
# de la noche esperó más de 3 h detrás de los precios. Con una carga esperando y este rato ya trabajado, dejan de
# consultar y publican lo hecho: lo que falta vuelve en su próxima pasada, que empieza por lo más antiguo.
CESION_MINIMO = 15 * 60
CESION_CADA = 5 * 60
CARGA_FLUJO = 'reading-catalogue-sync.yml'


def carga_esperando():
    """True si hay una carga parada en el turno (GitHub la deja `pending` o `queued`). Sin respuesta, False."""
    try:
        runs = gh_listas.ultimas(publisher.publication.gh, 'run', 'list', '--workflow', CARGA_FLUJO, '--json', 'status', n=20)
    except Exception as exc:  # noqa: BLE001 - gh caído: se sigue hasta el plazo del job, como antes
        print(f'::warning::Sin estado de la carga para cederle el turno ({type(exc).__name__})', flush=True)
        return False
    return any(r.get('status') in {'pending', 'queued', 'waiting'} for r in runs)


class Cesion:
    """`cesion()` pasa a True cuando toca ceder el turno a una carga, y ya no vuelve atrás."""

    def __init__(self, esperando=carga_esperando, reloj=time.monotonic):
        self.esperando, self.reloj = esperando, reloj
        self.inicio, self.mirado, self.cedido = reloj(), None, False

    def __call__(self):
        ahora = self.reloj()
        if self.cedido or ahora - self.inicio < CESION_MINIMO:
            return self.cedido
        if self.mirado is None or ahora - self.mirado >= CESION_CADA:
            self.mirado = ahora
            self.cedido = self.esperando()
            if self.cedido:
                print('::notice title=Turno cedido::Hay una carga de libros esperando: se deja de consultar y se guarda lo hecho.', flush=True)
        return self.cedido


CEDER = {'si': lambda: False}  # precios_job y autores_job ponen una Cesion; dentro de la propia carga no se cede


PROVIDER_DOWN = ('provider_unavailable', 'pending_amazon_eligibility')
# Barrido de respaldo dentro de la carga: lo que viene tras él son los ratos mínimos de sinopsis, autores y sellos
# (corren aunque el plazo común haya vencido) más RESERVA_PUBLICAR. Medido (carga 50182197198, 18/12): sin plazo, el
# barrido (8640 peticiones a 1,1 s, ~2 h 38 min) empezó a los 85 min y GitHub canceló el job a los 240 sin guardar
# un solo precio. Por eso el barrido tiene ahora su propio job (precios_job, reading-prices-sync.yml).
RESERVA_TRAS_PRECIOS = int(os.environ.get(
    'READING_RESERVA_PRECIOS', SINOPSIS_MINIMO + AUTORES_MINIMO + SELLOS_MINIMO + RESERVA_PUBLICAR))


def plazo_de_precios(reserva=None):
    """Instante (time.monotonic) en que el barrido de precios y el repaso de portadas dejan de pedir, o None sin
    PUBLICAR_HASTA (local o ensayo: sin plazo)."""
    limite = publisher.publication.limite_del_job()
    return None if limite is None else limite - (RESERVA_TRAS_PRECIOS if reserva is None else reserva)
MARKET_STATUS = {}  # estado del barrido de precios de la última market_refresh (refresh_offers no lanza)


def market_refresh(config, barrido=True):
    """Valoraciones, formatos, portadas y precios: devuelve si cambió algún dato publicado.

    `barrido=False`: sin el repaso de portadas ni el barrido de precios de Amazon (barrido_amazon), que tienen su
    propio job (precios_job); la carga solo los hace de respaldo (barrido_vencido)."""
    MARKET_STATUS.clear()
    # This runs DAILY, even when publishers have no new ISBNs.
    # Single writer and ONE generated PR for publisher + rating changes.
    market_path = ROOT / 'assets/reading-market.json'
    market = read_json(market_path)
    ratings_config = config.get('ratings_refresh', {})
    ratings_stats = {}
    changed_ratings = False
    if ratings_config.get('enabled', False):
        books = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        now = datetime.now(timezone.utc)
        google_key = os.getenv('GOOGLE_BOOKS_API_KEY', '').strip()
        hardcover_key = os.getenv('HARDCOVER_API_KEY', '').strip()
        providers = [
            ('google_books', google_key, google_response, int(ratings_config.get('google_books_requests_per_day', 25))),
            ('hardcover', hardcover_key, hardcover_response, int(ratings_config.get('hardcover_requests_per_day', 0))),
        ]
        from reading_goodreads import GoodreadsPublic
        goodreads = GoodreadsPublic()
        providers.insert(0, ('goodreads', 'public', lambda isbn, unused: goodreads(isbn), int(ratings_config.get('goodreads_requests_per_day', 40))))
        for source, secret, query, budget in providers:
            if not secret or not budget:
                ratings_stats[source] = {'status': 'sin_credencial_o_deshabilitado'}
                continue
            # A failing provider must not prevent the publisher intake or corrupt
            # existing ratings. Failures remain in the CI report.
            def provider(isbn, query=query, secret=secret):
                return query(isbn, secret)
            market, stats = refresh_ratings(books, market, provider, now=now,
                                            budget=budget, source=source)
            ratings_stats[source] = stats
        changed_ratings = write_changed(market_path, market)
    if ratings_stats:
        write_if_changed(ROOT / '.ci/reading-intake/ratings-report.json', ratings_stats)
        print('Valoraciones: ' + json.dumps(ratings_stats, ensure_ascii=True), flush=True)
    # Recheck existing free API access once each day. While Amazon refuses
    # eligibility the provider stops at its first error and prices stay absent.
    amazon_config=config.get('amazon_price_refresh',{})
    if amazon_config.get('page_formats_per_run',0):
        # Audible and many Kindle/hardcover editions never show up in Creators search: the format
        # selector of the book's own Amazon page lists them. The API sweep below prices them.
        from reading_amazon_market import discover_page_formats, fetch_amazon_page
        books=catalogue_store.load(ROOT/'data/reading-catalogue.json')
        format_stats=discover_page_formats(books,fetch_amazon_page,config['amazon_partner_tag'],
                                           datetime.now(timezone.utc),limit=int(amazon_config['page_formats_per_run']))
        print('Formatos Amazon (ficha): '+json.dumps(format_stats,ensure_ascii=True),flush=True)
        changed_ratings=catalogue_store.save(ROOT/'data/reading-catalogue.json',books) or changed_ratings
    if amazon_config.get('real_covers_per_run'):
        from reading_amazon_market import discover_real_covers, fetch_amazon_image, fetch_amazon_page
        from reading_intake_pipeline import amazon_cover_bytes as cover_bytes
        books=catalogue_store.load(ROOT/'data/reading-catalogue.json')
        cover_stats=discover_real_covers(books,ROOT,fetch_amazon_page,fetch_amazon_image,cover_bytes,
                                         datetime.now(timezone.utc),limit=int(amazon_config['real_covers_per_run']))
        print('Portadas Amazon: '+json.dumps(cover_stats,ensure_ascii=True),flush=True)
        changed_ratings=catalogue_store.save(ROOT/'data/reading-catalogue.json',books) or changed_ratings
    if barrido:
        changed_ratings=barrido_amazon(config,market) or changed_ratings
    return changed_ratings


def barrido_amazon(config, market=None, reserva=None, solo_portadas=False):
    """Repaso de portadas tipográficas y barrido de precios de Amazon (Creators API), con plazo desde PUBLICAR_HASTA
    menos `reserva` (por defecto RESERVA_TRAS_PRECIOS, la de la carga). Guarda lo hecho aunque se corte y devuelve si
    cambió el catálogo o el mercado. El estado del barrido queda en MARKET_STATUS['precios'].

    `solo_portadas`: solo el repaso de portadas (repaso_de_portadas_aparte); ni precios ni mercado, así que
    ultimo_barrido no cambia y la carga sigue sabiendo que el barrido de precios está pendiente."""
    market_path=ROOT/'assets/reading-market.json'
    market=read_json(market_path) if market is None else market
    amazon_config=config.get('amazon_price_refresh',{})
    amazon_id=os.getenv('AMAZON_CREATORS_CLIENT_ID','').strip()
    amazon_secret=os.getenv('AMAZON_CREATORS_CLIENT_SECRET','').strip()
    changed=False
    if amazon_config.get('enabled') and amazon_id and amazon_secret:
        from reading_amazon_market import CreatorsPrices, fetch_amazon_image, refresh_offers, swap_cover
        from reading_intake_pipeline import amazon_cover_bytes as cover_bytes
        books=catalogue_store.load(ROOT/'data/reading-catalogue.json')
        tag=config['amazon_partner_tag']
        now=datetime.now(timezone.utc)
        provider=CreatorsPrices(amazon_id,amazon_secret,tag)
        reserva=RESERVA_TRAS_PRECIOS if reserva is None else reserva
        plazo=plazo_de_precios(reserva)
        if plazo is not None:
            print(f'Precios Amazon: plazo en {int((plazo-time.monotonic())//60)} min '
                  f'(reserva {reserva//60} min para lo que sigue)',flush=True)
        if amazon_config.get('cover_recheck_requests',600):
            # Portadas aparte del barrido de precios: cada noche se repasan todas las tipográficas.
            from reading_amazon_market import recheck_generated_covers
            with cover_store.lote(ROOT):
                cover_stats=recheck_generated_covers(books,ROOT,provider,fetch_amazon_image,cover_bytes,now,fetch_json=fetch_cover_json,
                                                     max_requests=int(amazon_config.get('cover_recheck_requests',600)),
                                                     deadline=plazo,stop=CEDER['si'])
            print('Portadas (repaso): '+json.dumps(cover_stats,ensure_ascii=True),flush=True)
        if solo_portadas:
            return catalogue_store.save(ROOT/'data/reading-catalogue.json',books)
        # Nightly sweep: prices are written into formatos_compra and the pages are
        # rebuilt below; prices stay published until a newer one replaces them. The same answer
        # brings the edition's cover: a book still on its typographic cover gets the real one.
        with cover_store.lote(ROOT):
            market,price_stats=refresh_offers(books,market,provider,tag,
                                             now,sweep_days=int(amazon_config.get('sweep_days',7)),deadline=plazo,stop=CEDER['si'],
                                             cover=lambda book,url:swap_cover(book,ROOT,url,fetch_amazon_image,cover_bytes,now.date().isoformat()))
        MARKET_STATUS['precios']=price_stats.get('status')
        write_if_changed(ROOT/'.ci/reading-intake/prices-report.json',price_stats)
        print('Precios Amazon: '+json.dumps(price_stats,ensure_ascii=True),flush=True)
        changed=catalogue_store.save(ROOT/'data/reading-catalogue.json',books)
        # Puestos de «más vendidos»: dato de mercado con caducidad, fuera de la ficha del libro.
        changed=write_changed(market_path,market) or changed
    return changed


def fetch_cover_json(url):
    """JSON de Google Books para buscar cubiertas por ISBN; con GOOGLE_BOOKS_API_KEY no comparte la cuota anónima."""
    key=os.getenv('GOOGLE_BOOKS_API_KEY','').strip()
    request=urllib.request.Request(url+(f'&key={key}' if key else ''),headers={'User-Agent':'web-escritor-portadas/1.0'})
    with urllib.request.urlopen(request,timeout=20) as response:
        return json.loads(response.read(2_000_000))


def quarantine_summary(quarantined, released):
    """Cuarentena agrupada por causa (la unidad de corrección) y libros que una regla corregida ha liberado."""
    groups = {}
    for h in quarantined:
        groups.setdefault(h.get('causa') or reading_quarantine.cause(h['motivo']), []).append(h['libro']['id'])
    lines = [f"- En cuarentena ({len(ids)}): {why} — " + ', '.join(f'`{i}`' for i in ids[:8]) + (' …' if len(ids) > 8 else '') + '\n'
             for why, ids in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
    if released:
        lines.append('- Liberados de la cuarentena: ' + ', '.join(f'`{i}`' for i in sorted(released)) + '\n')
    return ''.join(lines) + ('\n' if lines else '')


def quarantine_alert_note():
    if not reading_quarantine.LAST['alert']:
        return ''
    return '**Alerta de cuarentena:** más del 5 % de las altas apartadas; se publica lo válido y queda una issue `fallo` por causa.\n\n'


ESTANCADO_INTENTOS = 3   # cargas seguidas en cuarentena: el dato no se arregla solo, pasa al turno de issues


def _marcar_alerta(report):
    """La alerta de tasa se añade al informe guardado, no lo sustituye: un lote recuperado guarda ahí stats.accepted y
    recuperado_de, y la cadena nocturna lee stats.accepted. Un fallo al escribirlo no tumba la publicación de lo válido."""
    report['quarantine_rate_alert'] = True
    path = ROOT / '.ci/reading-intake/publisher-report.json'
    try:
        saved = read_json(path) if path.exists() else {}
        write_if_changed(path, {**report, **saved, 'quarantine_rate_alert': True})
    except (OSError, ValueError) as exc:
        print(f'::warning::No se pudo marcar la alerta en publisher-report.json: {exc}', flush=True)


def _causas(apartados):
    groups = {}
    for h in apartados:
        groups.setdefault(h.get('causa') or reading_quarantine.cause(h['motivo']), []).append(h['libro']['id'])
    return groups


def _abrir_issues_cuarentena(groups, alerta):
    if not os.getenv('GITHUB_ACTIONS') or os.getenv('DRY_RUN') == 'true':  # el ensayo no abre issues reales
        return
    dia = f'{datetime.now(ZoneInfo("Europe/Madrid")):%Y-%m-%d}'
    nota = '' if alerta else f' (llevan {ESTANCADO_INTENTOS} cargas o más)'
    for why, ids in groups.items():
        open_issue('Cuarentena: ' + why[:120], f'{len(ids)} libros apartados en la carga del {dia}{nota}: '
                   + ', '.join(f'`{i}`' for i in ids[:30]) + (' …' if len(ids) > 30 else ''))


def quarantine_alert(report, quarantined):
    """Libros apartados que piden arreglo: una issue `fallo` por causa, que consume el turno de issues de la reparadora.

    Dos entradas (ronda GPT de la carga, 05/12): muchas altas apartadas en una carga (alerta de tasa: la carga no es
    limpia) o un libro que lleva ESTANCADO_INTENTOS cargas apartado. Sin la segunda, un apartado por debajo del 5 %
    se reintentaba cada noche sin que nadie lo corrigiera: la cola de errores sin consumidor."""
    alerta = reading_quarantine.LAST['alert']
    estancados = [h for h in quarantined if int(h.get('intentos') or 1) >= ESTANCADO_INTENTOS]
    if not alerta and not estancados:
        return
    if alerta:
        _marcar_alerta(report)
    avisados = quarantined if alerta else estancados
    groups = _causas(avisados)
    que = 'Cuarentena alta' if alerta else f'Cuarentena estancada (≥{ESTANCADO_INTENTOS} cargas)'
    print(f'::warning::{que}: {len(avisados)} libros apartados en {len(groups)} causas; se publica lo válido', flush=True)
    summary = os.getenv('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(f'**{que}** (una issue `fallo` por causa):\n\n' + quarantine_summary(avisados, set()))
    _abrir_issues_cuarentena(groups, alerta)


def open_issue(title, body, label='fallo'):
    """Abre la issue `fallo` (o `label`) con ese título, o comenta en la abierta: una por causa, no una por noche.

    Un fallo al crearla no tumba la carga (ya se publicó lo válido); queda el aviso en el log."""
    def gh(*args):
        return subprocess.run([shutil.which('gh') or 'gh', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout
    try:
        descripcion = 'Fallo detectado por un empleado automático' if label == 'fallo' else 'Aviso de la carga: pide una decisión'
        gh('label', 'create', label, '--color', 'B60205' if label == 'fallo' else 'FBCA04', '--description', descripcion, '--force')
        query = title.replace('"', ' ')  # unas comillas en la causa romperían la búsqueda literal
        found = gh_listas.lista(gh, 'issue', 'list', '--state', 'open', '--label', label,
                                '--search', f'"{query}" in:title', '--json', 'number,title', tope=1000)
        same = [i for i in found if i['title'] == title]
        if same:
            seen = json.loads(gh('issue', 'view', str(same[0]['number']), '--json', 'body,comments'))
            # Un reintento de la misma carga (código 75) repite el mismo texto: no se comenta dos veces.
            if body != seen.get('body') and all(c.get('body') != body for c in seen.get('comments', [])):
                gh('issue', 'comment', str(same[0]['number']), '--body', body)
        else:
            gh('issue', 'create', '--title', title, '--label', label, '--body', body)
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        print(f'::warning::No se pudo abrir la issue «{title}»: {exc}', flush=True)


# Contratos que ya fallan en main sin los libros de esta carga: no dicen nada de ellos. Entran por main-rojo.json (lo
# que main_verde.py repitió sobre este HEAD: ficheros tests/...) y por la bisección (ids que fallan aun retirando toda
# la carga). 24/12: cuatro cargas seguidas se perdieron por contratos rotos en main por PR de código.
AJENOS = set()


def contratos_ajenos():
    """AJENOS más la lista de main_verde.py; sin lista legible, solo AJENOS."""
    try:
        lista = json.loads(Path(os.environ['RUNNER_TEMP'], 'main-rojo.json').read_text(encoding='utf-8'))
    except (KeyError, OSError, ValueError):
        lista = []
    return AJENOS | {f for f in lista if isinstance(f, str)}


def sin_ajenos(failures):
    """Los fallos que no estaban ya en main. Los ajenos se avisan: quedan por arreglar en main, no aquí."""
    ajenos = contratos_ajenos()
    if not ajenos:
        return failures
    propios, fuera = [], []
    for f in failures:
        ids = biseccion_carga.ids_solo([f])
        es_ajeno = any(i in ajenos or f'tests/{i.split(".")[0]}.py' in ajenos for i in ids)
        (fuera if es_ajeno else propios).append(f)
    if fuera:
        print('::warning title=Contratos ya rotos en main::No se atribuyen a los libros de esta carga: '
              + '; '.join(f['test'] for f in fuera)[:600], flush=True)
    return propios


def data_contract_failures(*extra):
    """Corre los contratos de datos; devuelve los fallos graves ([{test, texto}], vacío si no hay), sin los que ya estaban en
    main (sin_ajenos). Los leves no paran nada: se guardan en LEVES y los publica marcar_pendientes."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'fallos.json'
        code = subprocess.run([sys.executable, 'scripts/check-reading-data.py', *extra, '--fallos', str(out)], cwd=ROOT,
                              env={**os.environ, gravedad_contratos.SIN_TOLERAR: '1'}).returncode
        failures = json.loads(out.read_text(encoding='utf-8')) if out.exists() else []
    if code and not failures:
        raise RuntimeError(f'check-reading-data salió con {code} sin fallos de contrato (error de carga de los tests)')
    graves, leves = gravedad_contratos.separar(failures)
    if '--solo' not in extra:  # las pasadas parciales (repetir lo que falló, sondas de bisección) no dicen qué está pendiente
        fase = extra[0] if extra else 'todo'
        if fase == 'todo':
            LEVES.clear()
        LEVES[fase] = leves
        if leves:
            print(f'::warning title=Contratos leves::{len(leves)} no paran la carga (sus libros salen y quedan marcados): '
                  + '; '.join(f['test'] for f in leves)[:600], flush=True)
    return sin_ajenos(graves)


LEVES = {}  # {pasada completa: sus fallos leves}, los de la última vez que corrió


def avisar_issue(title, body):
    """open_issue solo en una carga de verdad: ni en este equipo ni en un ensayo."""
    if os.getenv('GITHUB_ACTIONS') and os.getenv('DRY_RUN') != 'true':
        open_issue(title, body)


def marcar_pendientes(quarantined):
    """Lo leve que queda en lo que se publica: en data/reading-pendientes.json por libro, en el registro de reglas por
    reparar y, si la regla no tiene reparador, en una issue por regla. Nada de esto para la carga."""
    data = catalogue_store.load(ROOT / reading_quarantine.CATALOGUE)
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    marcados, sin_libro = gravedad_contratos.marcar(ROOT, [f for leves in LEVES.values() for f in leves], data, hoy)
    if not marcados and not sin_libro:
        return marcados
    print(f'::warning title=Pendientes de corregir::{len(marcados)} avisos leves en libros publicados; '
          f'{len(sin_libro)} contratos leves sin libro: ' + '; '.join(f['test'] for f in sin_libro)[:400], flush=True)
    libros = {b['id']: b for b in data['libros']}
    leves = [{'libro': libros[p['libro']], 'motivo': p['motivo'], 'causa': p['motivo']} for p in marcados]
    nuevas = reparar_en_origen.registrar_reglas_nuevas(ROOT, [*quarantined, *leves], hoy)
    propias = reparar_en_origen.reglas_nuevas(leves)
    for regla in nuevas:
        if regla['regla'] in propias:
            avisar_issue('Regla por reparar: ' + regla['regla'][:120],
                         'Hay libros publicados que incumplen esta regla y ningún reparador la corrige. Falta uno en '
                         '`scripts/reparar_en_origen.py`, que se pasa a todo el catálogo en cada carga.\n\n'
                         f"Ejemplo: {regla['ejemplo']}\n\nTodos los libros: `{gravedad_contratos.PENDIENTES}`.")
    for f in sin_libro:
        avisar_issue('Contrato leve sin libro: ' + f['test'][:120], 'La carga salió igual. Falla sin nombrar ningún libro:\n\n'
                     f"```\n{f['texto'][-1500:]}\n```")
    return marcados


def code_contract_failures(only=None):
    """Pasada amplia: tests de código que leen el catálogo real (check-reading-data.py --amplia). Con `only`, solo
    esos ids (lo que falló en la vuelta anterior)."""
    return data_contract_failures(*(['--solo', ','.join(only)] if only else ['--amplia']))


# Comprobadores del artefacto (release-readiness) que la pasada amplia corre desde el 07/12: su id es su comando
# (`scripts/x.py ...`). Recorren el sitio entero: si fallan sin nombrar un libro no es un dato de esta noche y no
# se bisecan (cada sonda reconstruiría las páginas); se avisa y la QA de la PR decide, como el código de main.
ARTEFACTO_PREFIJO = 'scripts/'


def sin_libro_del_artefacto(unattributed):
    """(fallos del artefacto sin libro, el resto)."""
    suyos = [f for f in unattributed if f['test'].startswith(ARTEFACTO_PREFIJO)]
    return suyos, [f for f in unattributed if not f['test'].startswith(ARTEFACTO_PREFIJO)]



def paginas_nuevas():
    """Páginas generadas que HEAD no tiene (las de las altas de esta noche y sus derivadas: autores, sellos,
    continuaciones), estén sin seguimiento, ignoradas o registradas con `git add -N`.

    Las ignoradas cuentan: desde que lo generado salió de git (07/12) son todas, y con `--exclude-standard` la lista
    salía vacía. La sonda sin los libros de la carga no podía construir («fichas existentes fuera de los datos») y el
    25/12 un contrato que ya estaba roto en main tumbó una carga de cuatro horas."""
    dirs = list(materializar.RUTAS_NUEVAS)
    sueltas = subprocess.run(['git', 'ls-files', '-z', '--others', '--', *dirs],  # argv-acotado
                            cwd=ROOT, capture_output=True, text=True, check=True, encoding='utf-8').stdout.split('\0')
    altas = subprocess.run(['git', 'diff', '--no-renames', '--name-only', '-z', '--diff-filter=A', 'HEAD', '--', *dirs],  # argv-acotado
                           cwd=ROOT, capture_output=True, text=True, check=True, encoding='utf-8').stdout.split('\0')
    return sorted({r for r in sueltas + altas if r.endswith('.html')})


class PaginasDeSonda:
    """Páginas coherentes con el catálogo de cada sonda (Codex P1 en #1634). Un contrato que lee las páginas
    generadas (p. ej. el Open Graph de recomendaciones/libros/*/index.html) seguiría fallando aunque la sonda
    retire el libro del catálogo, porque su página seguiría en disco: la bisección no hallaría a nadie y la carga
    entera caería. En modo páginas, cada sonda aparta las páginas nuevas (las guarda la primera vez y descarta las
    de sondas anteriores) y reconstruye con el catálogo de la sonda; `restaurar` las devuelve tal cual y reconstruye
    con el catálogo completo, sin dejar en el índice rutas de sonda que ya no existen."""

    def __init__(self, reconstruir):
        self.reconstruir = reconstruir
        self.guarda = None
        self.originales = set()
        self.indice = None
        self.indice_original = None

    def preparar(self):
        if self.guarda is None:
            self.guarda = Path(tempfile.mkdtemp(prefix='sonda-paginas-'))
            self.originales = set(paginas_nuevas())
            # El índice tal cual (altas con `git add -N` o preparadas): `restaurar` lo devuelve byte a byte.
            ruta = subprocess.run(['git', 'rev-parse', '--git-path', 'index'], cwd=ROOT, capture_output=True,
                                  text=True, check=True, encoding='utf-8').stdout.strip()
            self.indice = Path(ruta) if Path(ruta).is_absolute() else ROOT / ruta
            self.indice_original = self.indice.read_bytes() if self.indice.exists() else None
        quitadas = []
        for rel in paginas_nuevas():
            src, dst = ROOT / rel, self.guarda / rel
            if rel in self.originales and not dst.exists() and src.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
            else:
                src.unlink(missing_ok=True)
            quitadas.append(rel)
        # Fuera también del índice (Codex P1 en #1634): build-site-shell lee cada HTML de `git ls-files` sin mirar
        # si existe, y una página retirada pero registrada tumbaba la reconstrucción con FileNotFoundError.
        if quitadas:
            subprocess.run(['git', 'update-index', '-z', '--force-remove', '--stdin'], cwd=ROOT, check=True,
                           input=''.join(r + '\0' for r in quitadas).encode('utf-8'), capture_output=True)
        self.reconstruir()

    def restaurar(self):
        if self.guarda is None:
            return
        for rel in paginas_nuevas():
            if rel not in self.originales:
                (ROOT / rel).unlink(missing_ok=True)
        for src in self.guarda.rglob('*'):
            if src.is_file():
                dst = ROOT / src.relative_to(self.guarda)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
        shutil.rmtree(self.guarda, ignore_errors=True)
        self.guarda = None
        if self.indice_original is not None:
            self.indice.write_bytes(self.indice_original)
        self.reconstruir()


def bisect_unattributed(unattributed, reconstruir=None, con_paginas=True):
    """{id: motivo} de los libros de esta carga sin los que pasan los contratos que fallan sin nombrar ninguno
    (scripts/biseccion_carga.py); {} si ni retirándolos todos pasan o no queda plazo. Cada sonda reescribe el
    catálogo y repite esos contratos; si ni retirando todos los candidatos del catálogo pasan, el contrato lee las
    páginas generadas y la búsqueda se repite reconstruyéndolas en cada sonda (PaginasDeSonda). Catálogo y páginas
    vuelven siempre a como estaban. `con_paginas=False`: antes de construir; cada sonda son segundos y no hay páginas que
    rehacer."""
    bis = biseccion_carga
    ids = bis.ids_solo(unattributed)
    path = ROOT / reading_quarantine.CATALOGUE
    # El catálogo va troceado (#1702): se lee y escribe por el almacén y se restaura fichero a fichero; leer
    # data/reading-catalogue.json directamente tumbaba la bisección (FileNotFoundError, ensayo del 05/12).
    original = catalogue_store.snapshot(path)
    data = catalogue_store.load(path)
    published = reading_quarantine.committed(ROOT)
    cands = bis.candidatos(data, published)
    hasta = os.environ.get('PUBLICAR_HASTA', '').strip()
    hasta = int(hasta) - CICLO_CI_PR if hasta.isdigit() else None  # la PR, su CI y la publicación tras abrirla
    sondas = []
    paginas = PaginasDeSonda(reconstruir or (lambda: materializar.construir(ROOT, indexan=SIN_BUSCADOR)))
    modo = {'paginas': False}

    def falla(quitar):
        if hasta is not None and time.time() >= hasta:
            raise bis.SinTiempo(f'bisección sin terminar tras {len(sondas)} sondas')
        sondas.append(len(quitar))
        catalogue_store.save(path, bis.retirar(data, published, quitar))
        try:
            if modo['paginas']:
                paginas.preparar()
            got = data_contract_failures(*([] if con_paginas else ['--sin-paginas']), '--solo', ','.join(ids))
        except subprocess.CalledProcessError as exc:  # un builder falló con el catálogo de la sonda
            raise bis.SinResolver(f'bisección abandonada: no se pudieron reconstruir las páginas ({exc})') from exc
        except RuntimeError as exc:  # la puerta no cargó: ni pasa ni falla
            raise bis.SinResolver(f'bisección abandonada: la sonda no se pudo evaluar ({exc})') from exc
        finally:
            catalogue_store.restore(path, original)
        colgados = bis.sin_terminar(got)
        if colgados:
            raise bis.SinResolver(f'bisección abandonada: sonda sin terminar en {", ".join(colgados)[:200]}')
        if bis.no_cargo(got):
            raise bis.SinResolver(f'bisección abandonada: módulo sin cargar en {", ".join(bis.no_cargo(got))[:200]}')
        return bool(got)
    print(f'Bisección: {len(cands)} libros de la carga contra {len(ids)} contratos sin libro', flush=True)
    try:
        found = bis.culpables(cands, falla, hasta=hasta, reloj=time.time)
        if found is None and con_paginas and cands and falla(cands):
            # Ni sin ningún alta pasa con solo el catálogo: si el contrato lee páginas, con ellas reconstruidas sí.
            modo['paginas'] = True
            print('Bisección: el contrato lee las páginas generadas; se reconstruyen en cada sonda', flush=True)
            found = bis.culpables(cands, falla, hasta=hasta, reloj=time.time)
        if found is None and falla(cands):
            # Sin ningún libro de la carga, y con sus páginas reconstruidas, sigue fallando: ya estaba en main.
            AJENOS.update(ids)
    except (bis.SinTiempo, bis.SinResolver) as exc:
        print(f'::warning::{exc}', flush=True)
        found = None
    finally:
        catalogue_store.restore(path, original)
        try:
            paginas.restaurar()
        except (OSError, subprocess.CalledProcessError) as exc:
            # Sin las páginas como estaban no se sigue (nunca se publica con las de una sonda); no es determinista: se reintenta.
            raise RuntimeError(f'no se pudieron restaurar las páginas tras la bisección: {exc}') from exc
    print(f'Bisección: {len(sondas)} sondas; culpables: {found or "ninguno"}', flush=True)
    why = '; '.join(ids)[:200]
    return {i: f'contrato sin libro {why}: falla con este libro y pasa sin él (bisección)' for i in found or ()}


def entradas(quarantined, ids):
    """Lo que la cuarentena dice de esos libros, comparable entre vueltas del bucle de assemble().

    Sin los contadores: apply() suma un intento cada vez que la llama, también dentro de la misma noche."""
    ids, contadores = set(ids), {'intentos', 'ultimo_intento'}
    return sorted(json.dumps({k: v for k, v in h.items() if k not in contadores}, sort_keys=True, ensure_ascii=False,
                             default=str) for h in quarantined if h['libro']['id'] in ids)


def altas_citadas(named, flagged):
    """{id: motivo} de los libros de esta carga que citan los motivos de otros que ya no se pueden apartar más.

    Un contrato entre dos libros señala al que recomienda, que puede estar ya publicado y sin cambios: revertirlo no hace
    nada y lo que sobra es el recién llegado al que apunta (52030764875, 27/12: tres vueltas iguales y 1.302 altas sin
    publicar por dos ediciones de «Nacidos de la bruma»)."""
    citas = {i: f'contrato de datos: lo cita {origen}, ya publicado y sin cambios ({motivo[:160]})'
             for origen, motivo in named.items() for i in re.findall(r'isbn-\d{13}', motivo) if i not in flagged and i not in named}
    if not citas:
        return {}
    publicados = {b['id'] for b in (reading_quarantine.committed(ROOT) or {}).get('libros', [])}
    nuevas = {b['id'] for b in catalogue_store.load(ROOT / reading_quarantine.CATALOGUE)['libros']} - publicados
    return {i: motivo for i, motivo in citas.items() if i in nuevas}


# El buscador no se versiona ni lo mira ningún contrato de datos: lo construyen la PR y el despliegue. Montarlo aquí eran
# 13 minutos por vuelta, y con 40.236 libros el runner se quedó sin responder en el segundo (28/12, 52194225492).
SIN_BUSCADOR = tuple(b for b in materializar.INDEXAN if b[0] != materializar.BUSCADOR)
APLAZADOS = ROOT / '.local/contratos-aplazados.json'  # los que en la pasada previa pidieron páginas


def drop_orphan_pages():
    """Quita las páginas generadas antes de pintar: el builder no borra y para si encuentra una que ya no sale de los datos.

    Van todas las de recomendaciones/ que git no versiona; el montaje las reescribe (~40 s para 78.000 archivos).
    Con listas siempre faltaba algún caso: la ficha de un libro que otra edición absorbió (27/12, 52093405049: 5.926 altas),
    las del primer intento del mismo job, que `git clean` respeta por estar ignoradas (25/12, 51823511051: 1.103), y una de
    «parecidos» (27/12, 52105111456: 5.927). A git se le pregunta una vez por todas: con dos órdenes por página eran ~9 min
    por vuelta (52030764875, 27/12)."""
    paginas = {path.relative_to(ROOT).as_posix() for path in (ROOT / 'recomendaciones').rglob('index.html')}
    if not paginas:
        return

    def rutas(*orden):
        salida = subprocess.run(['git', *orden, '--', 'recomendaciones'], cwd=ROOT, check=True, capture_output=True).stdout
        return {r.decode('utf-8') for r in salida.split(b'\0') if r}

    sobran = paginas - rutas('ls-tree', '-r', '-z', '--name-only', 'HEAD')
    en_indice = sobran & rutas('ls-files', '-z')
    if en_indice:
        subprocess.run(['git', 'update-index', '--force-remove', '-z', '--stdin'], cwd=ROOT, check=True,
                       input=b''.join(r.encode('utf-8') + b'\0' for r in sorted(en_indice)))
    for page in sobran:
        (ROOT / page).unlink(missing_ok=True)


_shrink_spec = importlib.util.spec_from_file_location('check_catalogue_shrink', ROOT / 'scripts/check-catalogue-shrink.py')
assert _shrink_spec and _shrink_spec.loader, 'falta scripts/check-catalogue-shrink.py'
shrink_guard = importlib.util.module_from_spec(_shrink_spec)
_shrink_spec.loader.exec_module(shrink_guard)


def conservar_publicados(report, root=None):
    """Un libro publicado que la ingesta pierde vuelve a su versión publicada (HEAD) en vez de tumbar la carga.

    03/12: la puerta de desaparición masiva (scripts/check-catalogue-shrink.py) tumbaba la carga entera por un fallo
    de datos; lo anómalo se conserva y el resto publica. Devuelve los ids devueltos y los anota en el informe."""
    # ROOT se resuelve al llamar, no al importar: un valor por defecto lo congelaba y los tests leían el repo real.
    root = root or ROOT
    path = root / reading_quarantine.CATALOGUE
    if not catalogue_store.exists(path):  # troceado (#1702) o único: con is_file() la guarda no actuaba nunca
        return []
    publicado = reading_quarantine.committed(root)
    if not publicado:
        return []
    data = catalogue_store.load(path)
    devueltos = shrink_guard.restore(publicado, data)
    if devueltos:
        catalogue_store.save(path, data)
        report.setdefault('stats', {})['conservados'] = len(devueltos)
        print(f'::warning::La ingesta perdía {len(devueltos)} libros publicados; se conservan como estaban: '
              f'{", ".join(devueltos[:20])}', flush=True)
    return devueltos


CATALOGO_RUTAS = ('data/reading-catalogue.json', 'data/reading-catalogue', 'data/reading-quarantine.json')


def huella_catalogo():
    """Huella de las fichas y la cuarentena tal como están ahora (lo cambiado frente a HEAD)."""
    import hashlib
    h = hashlib.sha256()
    for ruta, contenido in sorted(git_estado.foto(ROOT, *CATALOGO_RUTAS).items()):
        h.update(ruta.encode() + b'\0' + (contenido if contenido is not None else b'<borrado>') + b'\0')
    return h.hexdigest()


def contratos_antes_de_construir(quarantined):
    """Todos los contratos que no necesitan páginas (check-reading-data.py --sin-paginas), antes de pintar 40.000: un libro
    que falla se aparta aquí en minutos y los demás siguen. Devuelve (cuarentena, huella del catálogo con el que pasaron).

    Lo que no nombra libros, o vuelve a nombrar los mismos, se busca por bisección solo con datos: o sale el culpable, o
    se demuestra que ya fallaba sin la carga y no cuenta. Si ni así, se para ya, no tres horas después."""
    flagged, repetir = {}, []
    APLAZADOS.parent.mkdir(parents=True, exist_ok=True)
    while True:
        inicio = time.monotonic()
        # Tras apartar, primero solo lo que falló (segundos); si pasa, todos, porque el catálogo ha cambiado.
        failures = data_contract_failures('--sin-paginas', '--solo', ','.join(repetir)) if repetir else []
        if not failures:
            failures = data_contract_failures('--sin-paginas', '--aplazados', str(APLAZADOS))
        print(f'Contratos de datos antes de construir: {len(failures)} fallos en {time.monotonic() - inicio:.0f} s', flush=True)
        if not failures:
            return quarantined, huella_catalogo()
        repetir = biseccion_carga.ids_solo(failures)
        named, sin_libro = reading_quarantine.split_flagged(failures, catalogue_store.load(ROOT / reading_quarantine.CATALOGUE))
        if named:
            antes, repetidos = entradas(quarantined, named), set(named) <= set(flagged)
            flagged.update(named)
            quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
            if repetidos and entradas(quarantined, named) == antes:
                named, sin_libro = altas_citadas(named, flagged), failures
                if named:
                    flagged.update(named)
                    quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
        if not named:
            named = {i: why for i, why in bisect_unattributed(sin_libro, con_paginas=False).items() if i not in flagged}
            if named:
                flagged.update(named)
                quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
            elif sin_ajenos(sin_libro):
                raise ReglaRota('regla: contratos sin resolver', 'check-reading-data falló antes de construir y no se resuelve apartando '
                                'libros: ' + '; '.join(f['test'] for f in sin_libro)[:600])
            else:
                repetir = []
                continue
        print(f'::warning::{len(named)} libros apartados antes de construir: '
              + '; '.join(f'{i}: {why}' for i, why in list(named.items())[:10])[:600], flush=True)


def construir_paginas(quarantined):
    """Pinta el catálogo; los libros que no se pueden pintar se apartan y se repite. Devuelve la cuarentena vigente.

    Para solo si el generador no nombra ningún libro o vuelve a nombrar los mismos: entonces no es un dato."""
    flagged = {}
    with tempfile.TemporaryDirectory() as tmp:
        fallos = Path(tmp) / 'fallos.json'
        while True:
            fallos.unlink(missing_ok=True)
            os.environ[reading_quarantine.build.FALLOS_ENV] = str(fallos)
            try:
                command(sys.executable, 'scripts/build-reading-catalogue.py')
                return quarantined
            except subprocess.CalledProcessError:
                named = read_json(fallos) if fallos.exists() else {}
                antes = entradas(quarantined, named)
                if not named:
                    raise
                repeated = set(named) <= set(flagged)
                flagged.update(named)
                quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
                if repeated and entradas(quarantined, named) == antes:
                    raise
                print(f'::warning::{len(named)} libros que no se pueden pintar, apartados: '
                      + '; '.join(f'{i}: {why}' for i, why in list(named.items())[:10])[:600], flush=True)
            finally:
                os.environ.pop(reading_quarantine.build.FALLOS_ENV, None)


def calentar_paginas():
    """Lee cada página una vez para todos los contratos (scripts/html_eventos.py), como run-python-contracts.sh.

    25/12: aquí faltaba y cada contrato volvía a leer las ~30.000 páginas (1.507 s por vuelta). La clave es el contenido:
    en la vuelta siguiente solo se leen las que cambiaron."""
    if not os.environ.get('HTML_EVENTOS_DIR'):
        if not os.environ.get('RUNNER_TEMP'):
            return
        os.environ['HTML_EVENTOS_DIR'] = str(Path(os.environ['RUNNER_TEMP']) / 'html-eventos')
    if subprocess.run([sys.executable, 'scripts/html_eventos.py', '--calentar', '-j', '4'], cwd=ROOT).returncode:
        print('::warning::html_eventos: sin caché previa; cada contrato lee las páginas', flush=True)


def assemble(report, *, changed, replaced=None, source=None, checkpoint=None, amplia=False):
    """Reconstruye todo lo derivado sobre el checkout actual, abre la PR y la publica por main protegido.

    `amplia`: correr también los tests de código y los comprobadores del artefacto que leen el catálogo (21 a 44 min). Solo
    para el lote cuya PR salió en rojo (`pr_en_rojo`), para apartar los libros culpables; a los demás los comprueba
    main-contratos tras fusionar."""
    changed_ratings = changed
    guardado = checkpoint or source
    exigir_tiempo(guardado)
    exigir_reglas_al_dia(guardado)
    anotar(f'Montaje: {len(report["new_books"])} altas, {len(report["updated_books"])} actualizados')
    # Un libro que incumple el contrato sale del lote (o vuelve a su versión publicada) en vez de pararlo.
    held_path = ROOT / reading_quarantine.QUARANTINE
    held_before = {h['libro']['id'] for h in read_json(held_path)['libros']} if held_path.exists() else set()
    cover_store.reconcile_local(ROOT)
    conservar_publicados(report)
    if guardado:
        # La recuperación no pasa por aplicar: reparar antes de validar y reconstruir.
        from catalogo_amazon import reparar_local
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        repairs = reparar_local(catalogue, ROOT)
        catalogue_store.save(ROOT / 'data/reading-catalogue.json', catalogue)
        report['stats'].update(repairs)
        print(json.dumps(repairs), flush=True)
    quarantined = reading_quarantine.apply(ROOT)
    # Una regla corregida libera libros apartados: eso también se publica, aunque no haya novedades.
    released = held_before - {h['libro']['id'] for h in quarantined}
    # Una persona por autor también en los libros ya publicados: una ficha nueva de esta noche cambia la grafía
    # canónica de libros de otras noches («Adolfo Garcia Ortega» -> «Adolfo García Ortega», run 47962134295) y
    # el contrato fallaba sin que apartar libros nuevos pudiera arreglarlo (ReglaRota «contratos sin resolver»).
    command(sys.executable, 'scripts/normalize-reading-authors.py')
    # Ediciones de una misma obra: el registro guarda ids estables, así que va antes del builder que los publica.
    command(sys.executable, 'scripts/reading-works.py')
    previos = None
    if report['new_books'] or report['updated_books']:  # los libros defectuosos llegan con las altas
        quarantined, previos = contratos_antes_de_construir(quarantined)
    # A scheduled RSS item can become due without a new book or rating. Build
    # current pages first, then advance feeds inside this SAME daily writer.
    drop_orphan_pages()
    quarantined = construir_paginas(quarantined)
    released = held_before - {h['libro']['id'] for h in quarantined}
    rss_config=read_json(ROOT / 'data/reading-pinterest-boards.json')
    command(sys.executable, 'scripts/build-reading-pinterest-rss.py', *(['--assign'] if rss_config.get('rss_enabled') else []))
    rss_changed=bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=all','--','assets/pinterest/feeds','data/reading-pinterest-state.json'],cwd=ROOT,text=True).strip())
    # Una reparación de la cuarentena (clasificación, retirada de no-libros) también se publica sin novedades.
    repaired = bool(subprocess.check_output(['git', 'status', '--porcelain', '--', reading_quarantine.CATALOGUE, 'recomendaciones/libros'], cwd=ROOT, text=True).strip())
    if not (report['new_books'] or report['updated_books'] or released or changed_ratings or report['stats'].get('author_profiles_updated') or rss_changed or repaired):
        drop_checkpoint(checkpoint)
        return
    # Un contrato de datos que nombra libros (p. ej. una sinopsis que empieza gritando) los aparta y se reconstruye;
    # si un fallo no nombra ningún libro, o vuelve a señalar los mismos, es una regla rota y la carga para (10/11).
    # La cuarentena solo existe si alguna vez apartó un libro: git add falla con una ruta que no existe.
    staged = ('assets/page-order.generated.js', 'assets/reading-market.json', *catalogue_store.add_pathspecs(ROOT), 'data/reading-authors.json', 'data/reading-author-retirements.json', 'data/reading-authors-wikidata.json', 'data/reading-personas-fotos.json', 'data/reading-publisher-logos.json', 'data/reading-premios.json', 'data/reading-premios-palmares.json', 'data/reading-author-texts', 'data/reading-publishers.json', 'data/reading-intake-state.json',
              'data/reading-quarantine.json', 'data/reading-works.json', 'data/content-registry.json', 'assets/reading-covers', 'assets/reading-audio', 'recomendaciones', 'editoriales', 'editoriales-sitemap.xml', 'mapa-del-sitio/index.html')
    # Register new routes before builders that deliberately consume git ls-files.
    def registrar(_root):
        git_estado.preparar(ROOT, [*staged, 'assets/pinterest/feeds'])
    flagged = {}
    wide = None if amplia else []  # pasada amplia: None = entera; lista = repetir esos ids; [] = ya pasó o la hace la PR
    # Sin tope de rondas: cada vuelta o pasa, o para (no nombra libros nuevos ni la cuarentena hace nada con los ya
    # nombrados), o avanza; con 1000 altas por tanda caben más de 3 tandas de problemas encadenados, y el catálogo
    # es finito. Un libro repetido no es automáticamente «la regla rota»: 16/11, isbn-9791388205675 volvía a
    # nombrarse en la segunda ronda porque la primera solo pudo revertirlo (había cambiado un dato ajeno al
    # contrato, como la fecha del barrido de precios) sin arreglar el motivo; revertirlo lo deja idéntico a su
    # versión publicada, y esa segunda ronda es la que la cuarentena por fin puede apartar de verdad (isolate()
    # la retira). Solo para si, además de repetirse, la cuarentena no mueve nada (como hacía antes de verificar).
    vuelta = 0.0
    # construir_paginas acaba de pintar el catálogo: la primera vuelta no lo repite (15 min y ningún archivo cambiado, 28/12).
    crean = materializar.CREAN_RUTAS[1:]
    repetir = []  # contratos de datos que fallaron en la vuelta anterior
    ajenos = set()  # tests de código que siguen fallando igual tras apartar los libros que nombran: no son un dato

    def de_codigo(ids):
        return [f for f in code_contract_failures(ids) if f['test'] not in ajenos]
    while True:
        exigir_tiempo(guardado, vuelta)  # también en la primera: construir las páginas y los feeds ya gastó tiempo
        inicio = time.monotonic()
        # Misma cadena que rebase-regenerando y merge-main (scripts/materializar_generados.py).
        anotar('Páginas')
        materializar.construir(ROOT, antes_de_indexar=registrar, crean=crean, indexan=materializar.INDEXAN if amplia else SIN_BUSCADOR)
        crean = materializar.CREAN_RUTAS
        calentar_paginas()
        anotar('Contratos')
        # Solo los contratos de datos: el código ya lo probó la batería completa del Required merge gate en main.
        # Los de solo datos ya pasaron antes de construir: si el catálogo no cambió desde entonces, no se repiten.
        # Tras apartar libros, primero solo los contratos que fallaron (segundos): si siguen fallando, la vuelta se
        # resuelve sin pagar la pasada entera (12 a 22 min en el run 51485895680); si pasan, va la entera, porque
        # apartar libros cambia el catálogo. Ningún contrato se salta.
        # 25/12 (run 51782841457): una prueba de código rota en main citaba dos ISBN de ejemplo; por ella la carga apartó
        # esos libros y repitió tres veces los 301 contratos de datos (19 min cada vez) antes de volver a mirarla, que son
        # segundos. Lo de código que falló se mira lo primero.
        failures, stage = (de_codigo(wide) if wide else []), 'código'
        datos_en_verde = False  # en esta vuelta: sin eso no se da el lote por bueno
        if failures:
            wide = biseccion_carga.ids_solo(failures)
        else:
            failures, stage = (data_contract_failures('--solo', ','.join(repetir)) if repetir else []), 'datos'
            if not failures:
                failures = data_contract_failures(*(['--con-paginas', str(APLAZADOS)] if previos and huella_catalogo() == previos else []))
            previos = None
            repetir = [f['test'] for f in failures]
            datos_en_verde = not failures
            if not failures and wide != []:
                # Con los datos en verde, los tests de código que leen el catálogo real (28/11: usaban el primer libro como
                # ejemplo y la PR salía roja sin nombrar ninguno). Entera también tras apartar libros: el catálogo cambia
                # (otro «primer libro») y lo que falló ya pasa (CodeRabbit en #1634).
                failures, stage = de_codigo(None), 'código'
                wide = biseccion_carga.ids_solo(failures)
        vuelta = time.monotonic() - inicio
        anotar(f'Vuelta de montaje en {vuelta / 60:.0f} min: ' + ('sin fallos' if not failures else
               f'{len(failures)} fallos de {stage}: ' + '; '.join(f['test'] for f in failures)[:400]))
        if not failures:
            break
        named, unattributed = reading_quarantine.split_flagged(failures, catalogue_store.load(ROOT / reading_quarantine.CATALOGUE))
        del_artefacto, unattributed = sin_libro_del_artefacto(unattributed)
        if del_artefacto:
            print('::warning::Comprobaciones del artefacto que fallan sin nombrar libros (las decide la QA de la PR): '
                  + '; '.join(f['test'] for f in del_artefacto)[:600], flush=True)
            if not named and not unattributed:
                if datos_en_verde:
                    break
                ajenos.update(f['test'] for f in del_artefacto)
                wide = None
                continue
        if not named:
            # Sin libro nombrado: se busca por bisección entre los libros de esta noche el que lo provoca.
            named = bisect_unattributed(unattributed)
            unattributed = [] if named else unattributed
        if not named and stage == 'código':
            # Ni sin los libros de esta noche pasa: es código de main, no un dato. No se pierde el lote por ello; la
            # QA de la PR decide con la batería completa (antes de esta pasada era igual).
            print('::warning::Tests de código que fallan también sin los libros de la carga: '
                  + '; '.join(f['test'] for f in unattributed)[:600], flush=True)
            if datos_en_verde:
                break
            ajenos.update(f['test'] for f in unattributed)
            wide = None
            continue
        if not named and not sin_ajenos(unattributed):
            continue  # la bisección ha probado que fallan sin los libros de la carga: otra vuelta sin contarlos
        if not named:
            raise ReglaRota('regla: contratos sin libro', 'check-reading-data falló en contratos que no nombran ningún libro: '
                               + '; '.join(f['test'] for f in unattributed)[:600])
        if unattributed:
            # Se apartan primero los nombrados y se repite: el fallo sin libro suele ser consecuencia de ellos.
            print('Contratos sin libro (se reintentan tras apartar los nombrados): '
                  + '; '.join(f['test'] for f in unattributed)[:600], flush=True)
        repeated = set(named) <= set(flagged)
        flagged.update(named)
        antes = entradas(quarantined, named)
        quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
        # No basta con que la cuarentena mueva algo: puede estar moviendo libros de noches anteriores sin
        # relación con los que se repiten aquí. Ni basta con que los repetidos estén en ella: si ya lo estaban
        # igual en la vuelta anterior, nada cambió y la siguiente vuelta sería idéntica hasta el timeout del job
        # (R3-08 GPT, 25/11). Solo es avance que cambie la entrada de algún repetido (revertido → retirado, 16/11).
        citadas = altas_citadas(named, flagged) if repeated and entradas(quarantined, named) == antes else {}
        if citadas:
            print('Se apartan las altas que citan: ' + ', '.join(citadas), flush=True)
            flagged.update(citadas)
            quarantined = reading_quarantine.apply(ROOT, flagged=flagged)
        elif repeated and entradas(quarantined, named) == antes:
            if stage == 'código':
                # Apartar los libros que cita no lo arregla: el fallo está en el código de main. Lo decide la QA de la PR.
                ajenos.update(f['test'] for f in failures)
                wide = None
                print('::warning::Tests de código que fallan igual sin los libros que nombran: '
                      + '; '.join(sorted(ajenos))[:600], flush=True)
                continue
            raise ReglaRota('regla: contratos sin resolver', 'check-reading-data falló en contratos que no se resuelven apartando libros: '
                               + '; '.join(f['test'] for f in failures)[:600])
        released = held_before - {h['libro']['id'] for h in quarantined}
        drop_orphan_pages()
        guardar_apartados(checkpoint)
    # La comprobación de lo generado (cada builder con --check: ~9 min por vuelta en el run 51485895680) solo mira que
    # repetir el montaje dé lo mismo y no nombra libros: una vez, sobre lo que se publica, no en cada vuelta.
    try:
        materializar.comprobar(ROOT, assets=False, sin=() if amplia else (materializar.BUSCADOR, materializar.CREAN_RUTAS[0][0]))
    except subprocess.CalledProcessError as exc:
        # Lo generado no se sube: el despliegue lo vuelve a montar desde los datos. No se pierden horas de carga por esto.
        print(f'::warning title=Montaje no repetible::{exc}'[:600], flush=True)
        avisar_issue('Carga: repetir el montaje no da lo mismo', f'{exc}'[:600])
    try:
        marcar_pendientes(quarantined)
    except Exception as exc:  # noqa: BLE001 -- apuntar lo leve no puede costar la carga; la siguiente lo vuelve a contar
        print(f'::warning title=Pendientes sin apuntar::{type(exc).__name__}: {exc}'[:600], flush=True)
        avisar_issue('Carga: no se apuntan los pendientes', f'{type(exc).__name__}: {exc}'[:600])
    quarantine_alert(report, quarantined)
    paths = git_estado.rutas(ROOT)
    outside = [p for p in paths if not publisher.allowed_path(p)]
    if outside:
        # Un fichero que nadie apuntó no entra en la PR, pero tampoco se lleva por delante los libros. El atlas y las
        # convocatorias los rehace el propio montaje y salían en el aviso en cada carga (#3362): solo se avisa del resto.
        perdidos = [p for p in outside if not materializar.rehecho(p)]
        if perdidos:
            print(f'::warning title=Ficheros que no se suben::{perdidos}'[:900], flush=True)
            avisar_issue('Carga: escribe ficheros sin permiso para publicarse',
                         'No se han subido: ' + ', '.join(f'`{p}`' for p in perdidos[:40]))
        paths = [p for p in paths if publisher.allowed_path(p)]
        git_estado.soltar(ROOT, outside)
    if not paths:
        # 2/12 (run 46766376883): un punto de guardado recuperado con 0 libros nuevos (todo ya en main o apartado)
        # llegaba aquí sin diferencias y caía con «Cambios fuera de los artefactos permitidos: []»; la noche quedaba
        # en rojo y el punto de guardado se recuperaba otra vez cada noche. Sin diferencias no hay nada que publicar.
        print('Sin cambios frente a main tras reconstruir: no se abre PR' + (f'; se descarta {checkpoint}' if checkpoint else ''),
              flush=True)
        if replaced:
            publisher.close_proposal(replaced, 'Reconstruida sobre el main actual no cambia nada: sus datos ya están en main. '
                                     f'Se conserva la rama `{source}`.')
        drop_checkpoint(checkpoint)
        return
    git_estado.preparar(ROOT, paths)
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    branch = publisher.publication.fresh_branch('automation/reading-catalogue-' + day + '-', cwd=ROOT)
    bot_identity()
    command('git', 'switch', '-c', branch)
    command('git', 'commit', '-m', 'Actualizar catálogo de lectura ' + day)
    # Las portadas nuevas deben estar en el almacén antes de que la PR pueda fusionarse (sin almacén activo: no-op).
    print(f'Portadas subidas al almacén: {cover_store.flush("Portadas de la carga " + day)}', flush=True)
    push('HEAD:refs/heads/' + branch)
    anotar(f'Datos listos en {branch}: PR, sus pruebas y fusión')
    if replaced:
        # Antes de abrir la nueva: nunca quedan dos cargas abiertas. Si algo falla después, las dos ramas siguen en origin.
        publisher.close_proposal(replaced, f'main avanzó durante su CI. Sus datos fuente (libros, pendientes, precios y cuarentena) '
                                 f'pasan sin nueva consulta a `{branch}`, reconstruida sobre el main actual. Se conserva la rama `{source}`.')
    body = ROOT / '.ci/reading-intake/pr-body.md'
    body.parent.mkdir(parents=True, exist_ok=True)
    body.write_text((f'Sustituye a #{replaced}: mismos datos consultados, trasladados al main actual y con páginas e índices regenerados.\n\n'
                     if replaced else '')
                    + ('Barrido de precios y portadas de Amazon (job Precios Amazon, reading-prices-sync.yml).\n\n'
                       if report['stats'].get('fuente') == PRECIOS_FUENTE else '')
                    + ('Fichas de autor (Wikidata, fotos) y de sello pendientes (job Autores pendientes, reading-authors-sync.yml).\n\n'
                       if report['stats'].get('fuente') == AUTORES_FUENTE else '')
                    + 'Incorpora ' + str(len(report['new_books'])) + ' ediciones verificadas en sus fichas editoriales oficiales.\n\n'
                    'Carga sin LLM ni API de pago; portadas optimizadas, ISBN comprobados, autores y enlaces internos generados. '
                    'No importa precios ni valoraciones sin un proveedor autorizado. Los candidatos incompletos quedan pendientes.\n\n'
                    + quarantine_alert_note()
                    + quarantine_summary(quarantined, released) +
                    'Se ejecutan las pruebas reales del commit y las reglas de main antes de fusionar. Después se despliega y se comprueba producción.\n', encoding='utf-8')
    publisher.publication.gh('pr', 'create', '--base', 'main', '--head', branch,
                             '--title', 'Actualizar catálogo de lectura ' + day, '--body-file', str(body))
    # La PR puede cerrarse por CI rojo: conservar la copia hasta comprobar publicación y Pages.
    publisher.run(branch)
    drop_checkpoint(checkpoint)


def firma_validacion(exc):
    """Firma estructurada de un fallo de validación para el libro de la noche: regla y libro, nunca el texto."""
    return f'validación: {getattr(exc, "regla", None) or "regla sin nombre"} · {getattr(exc, "libro", None) or "sin libro"}'


# Fallos del propio código, no del entorno: OSError, timeouts y CalledProcessError (red, git, gh) siguen reintentándose.
ERRORES_DE_CODIGO = (TypeError, AttributeError, NameError, LookupError, AssertionError, ImportError, SyntaxError,
                     ZeroDivisionError, RecursionError)


def firma_codigo(exc):
    """`código: TypeError en scripts/x.py:123` — el marco más profundo del repositorio, estable entre reintentos."""
    lugar = 'sin lugar'
    for marco in traceback.extract_tb(exc.__traceback__):
        ruta = Path(marco.filename).resolve()
        try:
            lugar = f'{ruta.relative_to(ROOT).as_posix()}:{marco.lineno}'
        except ValueError:
            continue
    return f'código: {type(exc).__name__} en {lugar}'


PRECIOS_FUENTE = 'precios_amazon'
AUTORES_FUENTE = 'autores_pendientes'


def puede_publicar_aparte(job, config, *, publish, vuelve):
    """Guarda común de los jobs que publican aparte de la carga (precios, autores): checkout limpio y autopublicación
    al publicar, y nunca otra PR de datos encima de una abierta.

    Un punto de guardado sin PR no cuenta: la carga siguiente lo traslada sobre el main que haya (`carry`, sin
    rebobinarlo). Contaba, y del 20 al 24/12/2026 el barrido de precios y portadas se saltó cinco noches en verde
    porque cada carga caída dejaba uno: las preventas seguían ocultas a la espera de su cubierta."""
    if publish:
        exigir_arbol_limpio()
    if publish and not config.get('autopublish'):
        raise ValueError('Autopublicación desactivada en la configuración')
    opened = gh_listas.lista(publisher.publication.gh, 'pr', 'list', '--state', 'open', '--base', 'main', '--json', 'headRefName')
    en_vuelo = pending_batches(opened)
    if en_vuelo:
        print(f'::notice::{job}: la carga tiene datos en vuelo ({", ".join(en_vuelo)}); no se abre otra PR de '
              f'datos encima. {vuelve}', flush=True)
        return False
    return True


def repaso_de_portadas_aparte(config):
    """Repaso de portadas con una PR de datos abierta: se busca igual y se guarda en un punto de guardado propio, sin PR.

    Del 22 al 25/12/2026 el barrido de precios se saltó entero por «la carga tiene datos en vuelo» (run 51586894993) y
    con él el repaso nocturno de portadas: ningún libro con portada provisional se repasó después del 23/12 y las
    preventas seguían ocultas a la espera de su cubierta. La PR abierta no se toca: la carga traslada el punto de
    guardado con `carry` sobre el main que haya cuando quede libre, como cualquier lote suyo. Devuelve la rama o None."""
    CEDER['si'] = Cesion()
    if not barrido_amazon(config, reserva=RESERVA_PUBLICAR, solo_portadas=True):
        print('Portadas (repaso aparte): nada cambió; no hay punto de guardado', flush=True)
        return None
    saved = save_checkpoint(datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat())
    print(f'::notice::Portadas (repaso aparte): guardadas en {saved}, sin PR encima de la carga en vuelo; '
          'la carga siguiente las traslada.', flush=True)
    return saved


def precios_job(*, publish=False):
    """Job Precios Amazon (reading-prices-sync.yml): el barrido de precios y portadas de Amazon con su propio
    presupuesto de tiempo, fuera del camino crítico de la carga de datos (18/12, run 50182197198).

    Publica por el mismo camino que la carga: punto de guardado (automation/reading-datos-*), `assemble` y PR de datos
    automation/reading-catalogue-* con la identidad del bot y la publicación protegida. Si la PR no llega a fusionarse,
    la carga siguiente la reanuda o la traslada como cualquier lote suyo. Comparte el grupo de concurrencia con la
    carga, así que nunca escriben a la vez; si hay una PR de datos abierta, no se abre
    otra encima: el barrido espera a mañana y, si pasa un día, la carga lo hace de respaldo."""
    config = read_json(ROOT / 'data/reading-intake-config.json')
    if not config.get('amazon_price_refresh', {}).get('enabled'):
        print('Precios Amazon: barrido desactivado en la configuración (amazon_price_refresh.enabled)', flush=True)
        return None
    if not puede_publicar_aparte('Precios Amazon', config, publish=publish,
                                 vuelve='El barrido vuelve mañana (o lo hace la carga de respaldo si pasa un día).'):
        ultimo = ultimo_barrido()
        if publish and (not ultimo or _instante(ahora_utc()) - _instante(ultimo) > timedelta(hours=BARRIDO_AVISO_HORAS)):
            degrade('precios y portadas', RuntimeError('barrido aplazado con una PR de datos abierta'),
                    f'el último barrido es de {ultimo or "ningún día"}; hay que fusionar o cerrar esa PR')
        if publish:
            repaso_de_portadas_aparte(config)
        return None
    if not publish:
        print(f'Precios Amazon (ensayo): se barrería con reserva de {RESERVA_PUBLICAR // 60} min para publicar; '
              f'último barrido: {ultimo_barrido() or "ninguno"}', flush=True)
        return None
    MARKET_STATUS.clear()
    CEDER['si'] = Cesion()
    changed = barrido_amazon(config, reserva=RESERVA_PUBLICAR)
    if MARKET_STATUS.get('precios') in PROVIDER_DOWN:
        degrade('precios y portadas', RuntimeError(f"proveedor de precios: {MARKET_STATUS['precios']}"),
                'lo guardado se publica; si pasa un día sin barrido, la carga lo hace de respaldo')
    if not changed:
        print('Precios Amazon: nada cambió; no hay PR', flush=True)
        return None
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    # A salvo antes de construir: si el montaje o la CI fallan, la carga siguiente lo recupera con carry.
    saved = save_checkpoint(day)
    if CEDER['si']():
        return guardado_para_la_carga('Precios Amazon', saved)
    follow_main()
    return assemble({'new_books': [], 'updated_books': [], 'stats': {'accepted': 0, 'fuente': PRECIOS_FUENTE}},
                    changed=True, checkpoint=saved)


def sinopsis_del_job(config):
    """Sinopsis de las fichas que no la tienen, en el job Autores pendientes: la carga ya no las busca antes de publicar
    cuando hay libros esperando (24/12). Si falla, se deshace solo lo suyo. Devuelve las fases caídas."""
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    try:
        sinopsis_refresh(config, publish=True)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f'::error::Sinopsis fallidas ({type(exc).__name__}: {exc}); se deshacen y sigue el job', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
        return [('sinopsis', exc)]
    return []


def audiolibros_del_job():
    """Lengua y acento de los audiolibros nuevos (28/12: 65 fichas en español ofrecían la grabación inglesa o italiana).
    Diez minutos al día; si falla, se deshace solo lo suyo."""
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    try:
        audiolibros_idioma.repasar(catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros'],
                                   ROOT / audiolibros_idioma.DATOS)
    except Exception as exc:  # noqa: BLE001
        print(f'::error::Idioma de audiolibros ({type(exc).__name__}: {exc}); se deshace y sigue el job', flush=True)
        git_estado.restaurar(ROOT, antes, *SOURCE_PATHS)
        return [('idioma de audiolibros', exc)]
    return []


def guardado_para_la_carga(job, saved):
    """Con una carga de libros esperando el turno no se monta ni se publica aquí: montar, probar y abrir la PR ocupa
    más de una hora (25/12/2026, run 51734572705: cedió a las 07:48 y soltó el turno a las 08:54). Los datos ya están
    en su punto de guardado y la carga los traslada, como cualquier lote suyo."""
    print(f'::notice title=Turno cedido::{job}: datos en {saved}, sin PR; los traslada la carga que espera.', flush=True)
    return saved


def autores_job(*, publish=False):
    """Job Autores pendientes (reading-authors-sync.yml): fichas de autor (Wikidata, fotos, webs) y de sello con
    presupuesto propio, de día. La carga solo les garantiza AUTORES_MINIMO y SELLOS_MINIMO por noche: con ~30 s por
    autor (Wikidata, Commons y Wikipedia en serie), el 18/12 quedaban 2.522 autores sin buscar, meses al ritmo de la noche.

    Mismo camino de publicación que la carga y el barrido de precios (punto de guardado, `assemble`, PR de datos con la
    identidad del bot) y el mismo grupo de concurrencia, así que nunca escriben a la vez. Una fase que falla se deshace
    sola (fichas_de_autor_y_sello) y se avisa con `degrade`; lo de la otra se publica."""
    config = read_json(ROOT / 'data/reading-intake-config.json')
    if not puede_publicar_aparte('Autores pendientes', config, publish=publish, vuelve='Los autores vuelven mañana.'):
        return None
    if not publish:
        print(f'Autores pendientes (ensayo): se buscaría hasta {RESERVA_PUBLICAR // 60} min antes del límite del job', flush=True)
        return None
    antes = git_estado.foto(ROOT, *SOURCE_PATHS)
    CEDER['si'] = Cesion()
    LOTES_AUTORES['garantizado'] = LOTES_AUTORES_JOB
    # Las sinopsis, primero: iban las últimas y el 25/12 se quedaron en cero por falta de tiempo.
    caidas = audiolibros_del_job() + sinopsis_del_job(config) + fichas_de_autor_y_sello()
    for fase, exc in caidas:
        degrade(fase, exc, 'lo de la otra fase se publica')
    if git_estado.foto(ROOT, *SOURCE_PATHS) == antes:
        print('Autores pendientes: nada cambió; no hay PR', flush=True)
        return None
    day = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    saved = save_checkpoint(day)
    if CEDER['si']():
        return guardado_para_la_carga('Autores pendientes', saved)
    follow_main()
    return assemble({'new_books': [], 'updated_books': [], 'stats': {'accepted': 0, 'fuente': AUTORES_FUENTE}},
                    changed=True, checkpoint=saved)


def main(publish, precios=False, autores=False):
    modulos_propios.cargar(__file__)  # antes de que follow_main cambie los ficheros bajo este proceso
    try:
        if precios:
            precios_job(publish=publish)
        elif autores:
            autores_job(publish=publish)
        else:
            refresh(publish=publish)
    except publisher.publication.StaleMerge as exc:
        # The stale bot PR is closed and regenerated by the next invocation.
        print(exc, flush=True)
        sys.exit(publisher.publication.STALE_EXIT_CODE)
    except MontajeAplazado as exc:
        print(f'::warning::{exc}; se aplaza a la siguiente carga (los datos siguen guardados)', flush=True)
        chain_report(0, traslado_aplazado=exc.origen)
    except publisher.publication.PrAbierta as exc:
        # La PR de datos sigue abierta con su CI en marcha: la reanuda la siguiente carga. Se conserva el punto de
        # guardado, así la cadena nocturna sigue (checkpoints_restantes) y la reanudación fusiona sin volver a consultar.
        print(f'::warning::{exc}; la siguiente carga reanuda la PR', flush=True)
        chain_report(0, pr_abierta=str(exc))
    except reading_quarantine.build.ValidationError as exc:
        # Una regla del catálogo que llega hasta aquí no se arregla repitiendo la carga: con el mismo código y el mismo
        # punto de guardado da lo mismo (1/12: tres cargas seguidas en 7 min con `portada corrupta`, noche agotada con
        # MAX_FALLIDOS y 900 libros sin publicar). La firma sale de los atributos del error, no de su texto.
        publisher.publication.anotar_fallo([firma_validacion(exc)])
        raise
    except ReglaRota as exc:
        publisher.publication.anotar_fallo([exc.firma])
        raise
    except ERRORES_DE_CODIGO as exc:
        # Un error de programación (TypeError, KeyError…) da lo mismo con el mismo código y el mismo punto de guardado:
        # sin firma, la noche lo reintentaba a ciegas hasta MAX_FALLIDOS. Se firma por tipo y lugar, no por texto, y el
        # job rojo queda para la autorreparación; un arreglo en main cambia la huella y vuelve a cargar.
        publisher.publication.anotar_fallo([firma_codigo(exc)])
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--precios', action='store_true',
                        help='solo el barrido de precios y portadas de Amazon (job Precios Amazon, reading-prices-sync.yml)')
    parser.add_argument('--autores', action='store_true',
                        help='solo las fichas de autor y sello pendientes (job Autores pendientes, reading-authors-sync.yml)')
    args = parser.parse_args()
    main(args.publish, precios=args.precios, autores=args.autores)
