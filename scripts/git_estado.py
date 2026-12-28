"""Rutas cambiadas del árbol de trabajo, leídas de forma robusta.

`git status --porcelain` sin más da «origen -> destino» cuando el índice tiene un renombrado (un libro retirado y
otro nuevo con HTML parecido) y entrecomilla rutas con espacios o tildes: cortar `línea[3:]` deja rutas que no
existen y tumba la publicación. Aquí: `-z` (sin comillas) y `--no-renames` (cada lado del renombrado por separado).
"""
import os
import subprocess


LOTE_ARGV = 500   # rutas por llamada cuando git no las acepta por stdin


def entradas(cwd, *pathspec, untracked='all'):
    """[(estado XY, ruta)] del árbol `cwd`; un renombrado aparece como borrado + alta."""
    out = subprocess.run(['git', 'status', '--porcelain=v1', '-z', '--no-renames', f'--untracked-files={untracked}',
                          *(['--', *pathspec] if pathspec else [])],
                         cwd=cwd, capture_output=True, check=True).stdout
    # surrogateescape: un nombre que no es UTF-8 no tumba la carga y vuelve intacto a `preparar` (#1312, CodeRabbit).
    out = out.decode('utf-8', 'surrogateescape')
    return [(item[:2], item[3:]) for item in out.split('\0') if item]


def rutas(cwd, *pathspec, untracked='all'):
    return [path for _, path in entradas(cwd, *pathspec, untracked=untracked)]


# Subórdenes que detectan renombrados: con ellos `--name-only` da solo el destino, y una página publicada movida a
# docs/ parecería un cambio de solo documentación (CI-027).
CON_RENOMBRADOS = frozenset({'diff', 'log', 'show', 'diff-tree', 'whatchanged'})


def partir(salida):
    """Rutas de una salida `-z` de git (bytes o str). Un nombre que no es UTF-8 vuelve intacto (surrogateescape)."""
    if isinstance(salida, bytes):
        salida = salida.decode('utf-8', 'surrogateescape')
    return [p for p in salida.split('\0') if p]


def nombres(cwd, sub, *args, check=True, timeout=None, env=None):
    """Lector único de listas de rutas de git (CI-027): `git <sub> -z [--no-renames] *args` partido por NUL.

    Sin `-z`, git entrecomilla y escapa las rutas con tildes, espacios, tabuladores o saltos de línea, y `splitlines()`
    las parte o las deja con comillas; sin `--no-renames`, un renombrado solo enseña el destino. Con check=False
    devuelve None si git falla (en vez de CalledProcessError). Para el árbol publicado: arbol_publicado.listar()."""
    extra = ['-z', *(['--no-renames'] if sub in CON_RENOMBRADOS else [])]
    r = subprocess.run(['git', sub, *extra, *args], cwd=cwd, capture_output=True, check=check, timeout=timeout,
                       env=env)
    return partir(r.stdout) if r.returncode == 0 else None


FICHERO_MAXIMO = 80 * 1024 * 1024   # GitHub rechaza el push con un fichero de 100 MB: margen para la noche
FICHERO_AVISO = 50 * 1024 * 1024     # a partir de aquí GitHub avisa en el push: hora de trocear


class FicheroDemasiadoGrande(ValueError):
    """Un fichero a publicar se acerca al límite de GitHub; el push fallaría tras horas de carga (r22, 02/12)."""


def comprobar_tamano(cwd, paths):
    """Contrato de tamaño por fichero versionado, antes de prepararlo: falla aquí con su nombre en vez de en el push.

    Solo mira ficheros regulares; una carpeta pasada entera (fichas HTML) son miles de ficheros pequeños."""
    import sys
    from pathlib import Path
    grandes = []
    for ruta in paths:
        f = Path(cwd) / ruta
        if f.is_file() and not f.is_symlink():
            tam = f.stat().st_size
            if tam >= FICHERO_MAXIMO:
                grandes.append(f'{ruta} ({tam / 1048576:.1f} MiB)')
            elif tam >= FICHERO_AVISO:
                print(f'::warning::{ruta} pesa {tam / 1048576:.1f} MiB; GitHub corta a 100 MB: trocearlo',
                      file=sys.stderr)
    if grandes:
        raise FicheroDemasiadoGrande('ficheros por encima de 80 MiB, el push fallaría: ' + ', '.join(grandes))


def en_indice(cwd, *pathspec):
    """Rutas que el índice sigue (conflictos incluidos, sin repetir etapas). Pregunta al índice, no al árbol publicado:
    en mitad de un merge es lo único que sabe qué está en juego; materializar ahí sería lento y ajeno."""
    args = ['git', 'ls-files', '-z', '--', *pathspec]  # argv-acotado: prefijos fijos, no fichas
    out = subprocess.run(args, cwd=cwd, capture_output=True, check=True).stdout
    return sorted(set(filter(None, out.decode('utf-8', 'surrogateescape').split('\0'))))


def preparar(cwd, paths, env=None):
    """`git add -A` de `paths` sin fallar por una ruta cuyo borrado ya está en el índice.

    14/11 (#43579987645): `registrar` añade la carpeta `recomendaciones` entera (borrados incluidos) y luego
    `git add -- <ruta borrada>` daba «pathspec did not match any files»: ya no está ni en disco ni en el índice.
    Esas rutas ya están preparadas; se omiten. Todo publicador prepara rutas por aquí, nunca con `add -- *rutas`.
    Las rutas van por stdin (`--pathspec-from-file`), literales: miles de fichas no caben en la línea de órdenes
    de Windows (32 767 caracteres, WinError 206), y un `*` o `[` en un nombre no se expande como patrón.
    """
    from pathlib import Path
    paths = list(dict.fromkeys(paths))
    if not paths:
        return []
    out = subprocess.run(['git', 'ls-files', '-z', '--cached'], cwd=cwd, capture_output=True, check=True,
                         env=env).stdout.decode('utf-8', 'surrogateescape')
    known, dirs = set(), set()
    for tracked in filter(None, out.split('\0')):
        known.add(tracked)
        parts = tracked.split('/')
        dirs.update('/'.join(parts[:i]) for i in range(1, len(parts)))
    # lexists: un enlace simbólico colgante existe para git aunque su destino no (Codex, #1315).
    keep = [p for p in paths if os.path.lexists(Path(cwd) / p) or p.rstrip('/') in known or p.rstrip('/') in dirs]
    # Una ruta ignorada y sin seguimiento (pagefind/ desde que no se versiona) hace fallar `git add` aunque exista:
    # no hay nada que preparar, se omite. Lo seguido nunca sale de check-ignore.
    if keep:
        ign = subprocess.run(['git', 'check-ignore', '-z', '--stdin'], cwd=cwd, capture_output=True, env=env,
                             input='\0'.join(p.rstrip('/') for p in keep).encode('utf-8', 'surrogateescape'))
        if ign.returncode not in (0, 1):
            raise subprocess.CalledProcessError(ign.returncode, ign.args, ign.stdout, ign.stderr)
        ignoradas = set(filter(None, ign.stdout.decode('utf-8', 'surrogateescape').split('\0')))
        keep = [p for p in keep if p.rstrip('/') not in ignoradas or p.rstrip('/') in known or p.rstrip('/') in dirs]
    comprobar_tamano(cwd, keep)
    if keep:
        subprocess.run(['git', 'add', '-A', '--pathspec-from-file=-', '--pathspec-file-nul'], cwd=cwd, check=True,
                       input='\0'.join(keep).encode('utf-8', 'surrogateescape'),
                       env={**(env or os.environ), 'GIT_LITERAL_PATHSPECS': '1'})
    return keep


def soltar(cwd, paths):
    """Saca `paths` de lo preparado sin tocar el disco. `registrar` prepara carpetas enteras: lo que se decide no publicar
    seguía en el índice y `git commit` se lo llevaba (Codex y CodeRabbit, #3351)."""
    import os
    fuera = set(paths)
    out = subprocess.run(['git', 'diff', '--cached', '--name-only', '--no-renames', '-z'], cwd=cwd, capture_output=True,
                         check=True).stdout.decode('utf-8', 'surrogateescape')
    preparadas = [p for p in out.split('\0') if p in fuera]
    if preparadas:
        subprocess.run(['git', 'restore', '--staged', '--pathspec-from-file=-', '--pathspec-file-nul'], cwd=cwd, check=True,
                       input='\0'.join(preparadas).encode('utf-8', 'surrogateescape'),
                       env={**os.environ, 'GIT_LITERAL_PATHSPECS': '1'})
    return preparadas


def foto(cwd, *pathspec):
    """{ruta: bytes, o None si está borrada} de lo cambiado frente a HEAD: el punto al que vuelve `restaurar`."""
    from pathlib import Path
    salida = {}
    for path in rutas(cwd, *pathspec):
        f = Path(cwd) / path
        salida[path] = f.read_bytes() if f.is_file() else None
    return salida


def restaurar(cwd, antes, *pathspec):
    """Deshace lo escrito desde `foto(cwd, *pathspec)` sin tocar lo que ya había: un paso que falla a medias
    (precios, portadas) no se lleva por delante lo que dejó el paso anterior (las altas de la noche)."""
    import os
    from pathlib import Path
    ahora = rutas(cwd, *pathspec)
    volver = [p for p in ahora if p not in antes]
    if volver:
        arbol = subprocess.run(['git', 'ls-tree', '-r', '-z', '--name-only', 'HEAD'], cwd=cwd, capture_output=True,
                               check=True).stdout.decode('utf-8', 'surrogateescape')
        en_head = set(filter(None, arbol.split('\0')))
        for path in (p for p in volver if p not in en_head):
            (Path(cwd) / path).unlink(missing_ok=True)
        desde_head = [p for p in volver if p in en_head]
        if desde_head:
            subprocess.run(['git', 'checkout', 'HEAD', '--pathspec-from-file=-', '--pathspec-file-nul'], cwd=cwd,
                           check=True, input='\0'.join(desde_head).encode('utf-8', 'surrogateescape'),
                           env={**os.environ, 'GIT_LITERAL_PATHSPECS': '1'})
    for path, contenido in antes.items():
        f = Path(cwd) / path
        if contenido is None:
            f.unlink(missing_ok=True)
        elif not f.is_file() or f.read_bytes() != contenido:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(contenido)


def en_commit(cwd, commit, paths):
    """Las rutas de `paths` que existen en `commit` (ls-tree -z: sin comillas ni cortes de columna)."""
    if not paths:
        return []
    dentro = set()
    # ls-tree no admite --pathspec-from-file: lotes acotados para no rozar el límite de argumentos (E2BIG, r22).
    for i in range(0, len(paths), LOTE_ARGV):
        lote = paths[i:i + LOTE_ARGV]
        out = subprocess.run(['git', 'ls-tree', '-r', '-z', '--name-only', commit, '--', *lote], cwd=cwd,  # argv-acotado
                             capture_output=True, check=True, env={**os.environ, 'GIT_LITERAL_PATHSPECS': '1'}
                             ).stdout.decode('utf-8', 'surrogateescape')
        dentro.update(p for p in out.split('\0') if p)
    return [p for p in paths if p in dentro]


def quitar_del_indice(cwd, paths, env=None):
    """`git rm --cached` de rutas literales por stdin; no falla si alguna ya no está en el índice."""
    if paths:
        subprocess.run(['git', 'rm', '-q', '--cached', '-f', '--ignore-unmatch', '--pathspec-from-file=-',
                        '--pathspec-file-nul'], cwd=cwd, check=True, capture_output=True,
                       input='\0'.join(paths).encode('utf-8', 'surrogateescape'),
                       env={**os.environ, **(env or {}), 'GIT_LITERAL_PATHSPECS': '1'})


def registrar_intencion(cwd, paths, env=None):
    """`git add --intent-to-add` de rutas literales por stdin: con decenas de miles de fichas nuevas, pasarlas como
    argumentos da E2BIG en Linux (y antes en Windows). Mismo patrón que `preparar` y `quitar_del_indice`."""
    if paths:
        subprocess.run(['git', 'add', '--intent-to-add', '--pathspec-from-file=-', '--pathspec-file-nul'], cwd=cwd,
                       check=True, input='\0'.join(paths).encode('utf-8', 'surrogateescape'),
                       env={**os.environ, **(env or {}), 'GIT_LITERAL_PATHSPECS': '1'})
