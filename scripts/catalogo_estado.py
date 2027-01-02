#!/usr/bin/env python3
"""Estado persistente de la ingesta Amazon (scripts/catalogo_amazon.py) entre ejecuciones de Actions.

Vive en la rama `catalogo-estado` (sin reglas, fuera de main): cola de semillas, pendientes, sellos
aprendidos, pendientes de creación, descartes y la última foto de revisión. Solo los ficheros pequeños;
los crudos del día se regeneran. Cada guardado es un commit nuevo encima del anterior (historial auditable,
nunca --force). La ingesta guarda el estado solo después de dejar los libros a salvo en una rama de datos,
de modo que un fallo intermedio nunca da por consumidas semillas cuyos libros no llegaron a ninguna parte.

  python scripts/catalogo_estado.py restaurar
  python scripts/catalogo_estado.py guardar --mensaje "..."
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
import proceso  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.local/catalogo'
BRANCH = 'catalogo-estado'
FILES = ('semillas.json', 'pendientes.json', 'sellos.json', 'rendimiento-sellos.json', 'recorrido-sellos.json',
         'pendientes-creacion.json', 'intentos-sellos.json', 'descartados.jsonl', 'rechazados.json', 'salud.json',
         'altas-por-dia.json', 'mas-vendidos.json')
# Escritos por otros procesos en la misma rama: guardar() los conserva tal como están en el remoto.
AJENOS = ('noche.json', 'amazon-listados.json', 'amazon-categorias.json', 'amazon-autores.json', 'amazon-fichas.json',
          'sinopsis.json', 'sinopsis-revision.json',  # amazon-*: el Edge lector; sinopsis-*: scripts/sinopsis_*.py
          'recursos.json',  # scripts/recursos_almacen.py
          'visibilidad.json')  # histórico semanal de scripts/visibilidad.py
# Commit de la rama del que sale el estado local (restaurar o el último guardar). No viaja a la rama.
BASE = '.base-estado'
FOTOS = 'revision/foto-*.json'


class EstadoDesfasado(RuntimeError):
    """Otro proceso cambió ficheros de estado en la rama desde que se restauró: guardar los pisaría."""


GIT_PLAZO = 600  # 22/12: un fetch sin tope dejó parado el bucle de fichas; al vencer cae el árbol y red() reintenta


def git(*args, env=None, data=None, check=True):
    try:
        return proceso.run(['git', *args], cwd=ROOT, check=check, capture_output=True, input=data,
                           env={**os.environ, **(env or {})}, timeout=GIT_PLAZO)
    except subprocess.TimeoutExpired as exc:
        raise subprocess.CalledProcessError(124, exc.cmd, b'', f'sin terminar en {GIT_PLAZO} s'.encode()) from exc


RED_INTENTOS = 4


def red(*args):
    """Orden git que habla con GitHub (ls-remote, fetch): un 502 o un corte de unos segundos se repite con espera.

    Sin esto, un error de red suelto tumbaba restaurar() al empezar la carga y guardar() justo después del punto de
    guardado (R5 de la revisión GPT, 25/11). Las órdenes locales (show, ls-tree...) no pasan por aquí: su error es real."""
    for intento in range(1, RED_INTENTOS + 1):
        try:
            return git(*args)
        except subprocess.CalledProcessError as exc:
            if intento == RED_INTENTOS:
                raise
            causa = (exc.stderr or b'').decode(errors='replace').strip()[-200:]
            print(f'::warning::git {args[0]} falló (intento {intento}/{RED_INTENTOS}): {causa}', flush=True)
            time.sleep(5 * intento)


def remote_head():
    out = red('ls-remote', '--heads', 'origin', BRANCH).stdout.decode().split()
    return out[0] if out else None


def gestionado(name):
    """Fichero que pertenece al estado de la ingesta (lo sube guardar), frente a crudos y el libro de la noche."""
    return name in FILES or Path(name).match(FOTOS)


def locales():
    """Ficheros de estado presentes en WORK, como nombres relativos con barra."""
    if not WORK.exists():
        return []
    return [p.relative_to(WORK).as_posix() for p in WORK.rglob('*')
            if p.is_file() and gestionado(p.relative_to(WORK).as_posix())]


def _fijar_base(commit):
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / BASE).write_text(commit or '', encoding='ascii')


def _base():
    """Commit del que sale el estado local; None si se partió de cero (sin rama o sin restaurar)."""
    marca = WORK / BASE
    return (marca.read_text(encoding='ascii').strip() or None) if marca.exists() else None


def restaurar():
    """Trae el último estado. Sin rama (primera vez) no hay nada que traer y la ingesta empieza de cero."""
    head = remote_head()
    if not head:
        # Tampoco lo de un intento anterior en el mismo runner: partir de cero es partir de cero.
        for name in locales():
            (WORK / name).unlink(missing_ok=True)
        _fijar_base(None)
        print('Estado: sin rama ' + BRANCH + ', se empieza de cero', flush=True)
        return 0
    red('fetch', '--quiet', '--no-tags', 'origin', f'+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}')
    names = [n for n in git('ls-tree', '-z', '-r', '--name-only', head).stdout.decode('utf-8').split('\0') if n]
    for name in names:
        target = WORK / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git('show', f'{head}:{name}').stdout)
    # Un fichero de estado que el remoto ya no tiene no puede sobrevivir en local de un intento anterior del mismo
    # runner (segundo ciclo tras el código 75; git clean no toca .local): guardar() lo resucitaría (R3-07 de GPT).
    # Vale para todo lo gestionado, fotos de revisión incluidas (#1369); crudos y demás ficheros locales, intactos.
    for name in set(locales()) - set(names):
        (WORK / name).unlink(missing_ok=True)
    _fijar_base(head)
    print(f'Estado restaurado de {BRANCH}@{head[:12]}: {len(names)} ficheros', flush=True)
    return len(names)


def leer(name):
    """Contenido de un fichero de la rama tal como está en el remoto ahora, o None si no existe."""
    head = remote_head()
    if not head:
        return None
    red('fetch', '--quiet', '--no-tags', 'origin', f'+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}')
    shown = git('show', f'{head}:{name}', check=False)
    return shown.stdout if shown.returncode == 0 else None


def _desfase(base, parent):
    """Ficheros de estado que cambiaron en la rama entre `base` (de donde salió el estado local) y `parent`."""
    if not parent or parent == base:
        return []
    if base:
        diff = git('diff-tree', '-r', '--name-only', '-z', '--no-renames', base, parent, check=False)
        if diff.returncode != 0:  # la base no se puede comparar: no se sabe qué hay encima, no se pisa
            return [f'(base {base[:12]} ilegible)']
        nombres = diff.stdout
    else:
        nombres = git('ls-tree', '-r', '--name-only', '-z', parent).stdout
    return [n for n in nombres.decode('utf-8', 'surrogateescape').split('\0') if n and gestionado(n)]


def _commit(entries, message, keep_parent, rehacer=None, base=False):
    """Commit encima de la cabeza de la rama con `entries` (nombre -> bytes). Con `keep_parent` se parte del árbol
    anterior y solo se sustituyen esos nombres; sin él, el árbol es exactamente `entries` más los ficheros AJENOS
    del anterior (los escribe otro proceso y no se pueden perder). Reintenta si otro movió la rama.

    `rehacer` (nombre -> función(bytes|None) -> bytes) recalcula ese fichero sobre su contenido en la cabeza de cada
    intento: sin él, un reintento volvía a subir bytes calculados sobre una lectura vieja y pisaba lo que el otro
    proceso acababa de escribir (caso 13 de la revisión GPT, 25/11: el segador y el abrir de la siguiente carga).

    `base` (commit restaurado, o None si se partió de cero) ata el árbol completo al estado del que salió: si la rama
    avanzó con cambios en ficheros de estado, subirlo encima los borraría aunque el push sea fast-forward (#1369).
    Entonces se detiene sin publicar. Los cambios en AJENOS no cuentan: se conservan del remoto."""
    rehacer = rehacer or {}
    for attempt in range(RED_INTENTOS):
        parent = remote_head()
        if parent:
            red('fetch', '--quiet', '--no-tags', 'origin', f'+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}')
        if base is not False:
            pisados = _desfase(base, parent)
            if pisados:
                raise EstadoDesfasado(f'{BRANCH} avanzó desde {(base or "cero")[:12]} con cambios en '
                                      f'{", ".join(sorted(pisados))}: no se publica un estado viejo encima')
        with tempfile.TemporaryDirectory() as tmp:
            env = {'GIT_INDEX_FILE': str(Path(tmp) / 'index')}
            if parent and keep_parent:
                git('read-tree', parent, env=env)
            elif parent:
                for name in AJENOS:
                    if name not in entries:
                        line = git('ls-tree', parent, '--', name).stdout.decode().split()
                        if line:
                            git('update-index', '--add', '--cacheinfo', f'100644,{line[2]},{name}', env=env)
            for name, cambio in rehacer.items():
                anterior = git('show', f'{parent}:{name}', check=False) if parent else None
                entries[name] = cambio(anterior.stdout if anterior is not None and anterior.returncode == 0 else None)
            for name, data in entries.items():
                blob = git('hash-object', '-w', '--stdin', data=data).stdout.decode().strip()
                git('update-index', '--add', '--cacheinfo', f'100644,{blob},{name}', env=env)
            tree = git('write-tree', env=env).stdout.decode().strip()
        if parent and git('rev-parse', parent + '^{tree}').stdout.decode().strip() == tree:
            print('Estado sin cambios', flush=True)
            if base is not False:
                _fijar_base(parent)
            return parent
        identity = {'GIT_AUTHOR_NAME': 'github-actions[bot]', 'GIT_COMMITTER_NAME': 'github-actions[bot]',
                    'GIT_AUTHOR_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com',
                    'GIT_COMMITTER_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com'}
        commit = git('commit-tree', tree, *(['-p', parent] if parent else []), '-m', message,
                     env=identity).stdout.decode().strip()
        if git('push', '--quiet', 'origin', f'{commit}:refs/heads/{BRANCH}', check=False).returncode == 0:
            print(f'Estado guardado en {BRANCH}@{commit[:12]}', flush=True)
            if base is not False:
                _fijar_base(commit)  # el siguiente guardar sale de aquí
            return commit
        # Rechazado porque otro movió la rama, o un error de red: se rehace sobre la cabeza nueva, con espera (un
        # corte de unos segundos ya no gasta todos los intentos seguidos).
        print(f'Estado: el push no entró (intento {attempt + 1}/{RED_INTENTOS}); se rehace sobre la cabeza actual', flush=True)
        if attempt + 1 < RED_INTENTOS:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError('No se pudo guardar el estado en ' + BRANCH)


def escribir(name, data, message, rehacer=None):
    """Sustituye un solo fichero de la rama y conserva el resto (el libro de la noche, scripts/noche.py). Con
    `rehacer`, `data` se recalcula sobre el contenido remoto en cada intento (compare-and-swap)."""
    return _commit({name: data}, message, keep_parent=True, rehacer={name: rehacer} if rehacer else None)


def latest_photo():
    photos = sorted((WORK / 'revision').glob('foto-*.json'))
    return photos[-1:] if photos else []


def guardar(message):
    """Commit con los ficheros de estado encima del último de la rama; si otro lo movió entretanto, reintenta.
    Los ficheros AJENOS (el libro de la noche) se toman del remoto, nunca de la copia local restaurada. Si otro proceso
    cambió el estado en la rama desde el restaurar, lanza EstadoDesfasado en vez de pisarlo."""
    paths = [WORK / name for name in FILES if (WORK / name).exists()] + latest_photo()
    if not paths:
        print('Estado: nada que guardar', flush=True)
        return None
    return _commit({path.relative_to(WORK).as_posix(): path.read_bytes() for path in paths}, message,
                   keep_parent=False, base=_base())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('accion', choices=['restaurar', 'guardar'])
    parser.add_argument('--mensaje', default='Estado de la ingesta')
    args = parser.parse_args(argv)
    if args.accion == 'restaurar':
        restaurar()
    else:
        guardar(args.mensaje)
    return 0


if __name__ == '__main__':
    sys.exit(main())
