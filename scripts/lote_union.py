"""Comprueba que un lote de PR conserva todas las dependencias que añade cada PR original.

Lección `lote-pierde-dependencia` (lote del 04/12): una PR regeneró requirements y el lote perdió lo que había
añadido otra. Para cada fichero de dependencias, cada línea que una PR añade respecto a su base con main debe
seguir en el fichero del lote. Sale con 1 y lista lo perdido si falta algo.

Uso (desde un worktree con la rama del lote):
  python scripts/lote_union.py 1913 1917 1918          # lote = HEAD, PR por número (refs/pull/N/head)
  python scripts/lote_union.py --lote lote/x 1913 1917
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci import proceso  # noqa: E402  (git con plazo en red y árbol entero)

# requirements*.txt / *.in (con o sin hashes de pip-compile) y package.json, estén donde estén.
ES_DEPENDENCIAS = re.compile(r'(^|/)(requirements[^/]*\.(txt|in)|package\.json)$')


def normalizar(linea):
    """La dependencia que declara la línea, o '' si no declara ninguna.

    Sin comentarios, opciones (`--hash=…`, `-r …`), barra de continuación ni coma final: el lote puede pasar de
    `pytest==9.0.3` a `pytest==9.0.3 \\` con hashes (pip-compile) y sigue conservando la dependencia."""
    linea = linea.split(' #', 1)[0].strip()
    if not linea or linea.startswith(('#', '-')):
        return ''
    linea = linea.rstrip('\\').strip().rstrip(',').strip()
    if linea in ('{', '}', '[', ']', '},', '],'):
        return ''
    return linea.lower() if not linea.startswith('"') else linea


def anadidas(diff):
    """Dependencias añadidas en un diff unificado."""
    salida = set()
    for linea in diff.splitlines():
        if linea.startswith('+') and not linea.startswith('+++'):
            n = normalizar(linea[1:])
            if n:
                salida.add(n)
    return salida


def perdidas(anadidas_por_pr, ficheros_lote):
    """{pr: {fichero: {líneas}}} y {fichero: texto del lote} -> [(pr, fichero, línea)] que faltan en el lote."""
    salida = []
    for pr, por_fichero in sorted(anadidas_por_pr.items()):
        for fichero, lineas in sorted(por_fichero.items()):
            presentes = {normalizar(l) for l in (ficheros_lote.get(fichero) or '').splitlines()}
            salida.extend((pr, fichero, l) for l in sorted(lineas) if l not in presentes)
    return salida


DATO_GIT = re.compile(r'[A-Za-z0-9_+][A-Za-z0-9_+:/.~^@{}=-]*')
ORDENES = {'fetch', 'show', 'merge-base', 'diff', 'for-each-ref', 'grep'}
OPCIONES = {'-q', '--name-only', '--format=%(refname:short)', '-l', '-F'}


def _git(orden, *datos, opciones=(), rutas=()):
    """git con orden y opciones de una lista cerrada y datos (refs, rutas) que no pueden empezar por guion.

    Los datos van tras `--end-of-options` y las rutas tras `--`: aunque una ref o un fichero lleguen de fuera, git
    nunca los lee como opción (Sonar S8705: inyección de argumentos)."""
    if orden not in ORDENES or not set(opciones) <= OPCIONES:
        raise ValueError(f'orden u opción de git no permitida: {orden!r} {opciones!r}')
    malos = [d for d in (*datos, *rutas) if not DATO_GIT.fullmatch(d) or d.startswith('-')]
    if malos:
        raise ValueError(f'argumento de git no válido: {malos!r}')
    comando = ['git', orden, *opciones, '--end-of-options', *datos]
    if rutas:
        comando += ['--', *rutas]
    return proceso.git(comando, check=True, capture_output=True, text=True, encoding='utf-8').stdout


def _mostrar(ref, fichero):
    try:
        return _git('show', f'{ref}:{fichero}')
    except subprocess.CalledProcessError:
        return ''


REF_VALIDA = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_./~^@{}-]*')


def ref_git(valor):
    """Una referencia de git sin opciones colgadas: nada que empiece por guion ni caracteres ajenos a una rama."""
    if not REF_VALIDA.fullmatch(valor) or '..' in valor:
        raise argparse.ArgumentTypeError(f'referencia de git no válida: {valor!r}')
    return valor


def ref_conocida(valor, listar=None):
    """La ref del repositorio que coincide con `valor`, tomada de la lista de git (HEAD o for-each-ref).

    A git solo llega un valor salido de git, nunca el texto de la línea de órdenes: el análisis de flujo de Sonar
    (S8705) no da por buena una validación con expresión regular."""
    refs = ['HEAD', *(listar() if listar else _git('for-each-ref', opciones=('--format=%(refname:short)',))
                      .splitlines())]
    for ref in refs:
        if ref == valor:
            return ref
    raise SystemExit(f'ref desconocida en este repositorio: {valor!r}')


def versiones_desfasadas(declaradas, regex, paginas):
    """{asset: versión} declaradas, REF_RE y {ruta: html} -> [(ruta, asset, versión, esperada)] con ?v= distinto.

    Lote del 08/12 (#1942): una PR subió reading-catalogue.css a 47 sobre una base vieja y otra página escrita a
    mano siguió en 46; git no lo ve como conflicto y content-indexes lo cazó tras 30 min de CI."""
    salida = []
    for ruta, texto in sorted(paginas.items()):
        for m in regex.finditer(texto):
            asset, version = m.group(1), m.group(3)
            if version and version != declaradas.get(asset, version):
                salida.append((ruta, asset, version, declaradas[asset]))
    return salida


def declaradas_en(texto):
    """TRACKED_ASSETS de un check-asset-versions.py leído de una ref (literal, sin ejecutarlo)."""
    import ast
    for nodo in ast.parse(texto).body:
        objetivo = nodo.target if isinstance(nodo, ast.AnnAssign) else (nodo.targets[0] if isinstance(nodo, ast.Assign) else None)
        if isinstance(objetivo, ast.Name) and objetivo.id == 'TRACKED_ASSETS':
            return ast.literal_eval(nodo.value)
    return {}


def _check_versiones():
    import importlib.util
    from pathlib import Path
    ruta = Path(__file__).resolve().parent / 'check-asset-versions.py'
    spec = importlib.util.spec_from_file_location('check_asset_versions', ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.TRACKED_ASSETS, mod.REF_RE


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('prs', nargs='+', type=int)
    p.add_argument('--lote', default='HEAD', type=ref_git)
    p.add_argument('--main', default='origin/main', type=ref_git)
    a = p.parse_args(argv)
    _git('fetch', 'origin', *[f'+refs/pull/{n}/head:refs/remotes/origin/pr/{n}' for n in a.prs], opciones=('-q',))
    a.lote, a.main = ref_conocida(a.lote), ref_conocida(a.main)
    por_pr, ficheros = {}, set()
    for n in a.prs:
        ref = f'origin/pr/{n}'
        base = _git('merge-base', a.main, ref).strip()
        nombres = _git('diff', base, ref, opciones=('--name-only',)).splitlines()
        tocados = [f for f in nombres if ES_DEPENDENCIAS.search(f)]
        por_pr[n] = {f: anadidas(_git('diff', base, ref, rutas=(f,))) for f in tocados}
        por_pr[n] = {f: ls for f, ls in por_pr[n].items() if ls}
        ficheros.update(por_pr[n])
    faltan = perdidas(por_pr, {f: _mostrar(a.lote, f) for f in ficheros})
    for pr, fichero, linea in faltan:
        print(f'#{pr} {fichero}: falta «{linea}» en el lote')
    if not faltan:
        print(f'ok: el lote conserva las dependencias de {len(a.prs)} PR')
    # Versiones de assets en el HTML que está en git (páginas a mano): se leen de la ref, sin materializar.
    _, regex = _check_versiones()
    declaradas = declaradas_en(_mostrar(a.lote, 'scripts/check-asset-versions.py') or 'x = 0')
    try:
        con_version = _git('grep', 'v=', a.lote, opciones=('-l', '-F')).splitlines()
    except subprocess.CalledProcessError:  # git grep sale con 1 si no hay coincidencias
        con_version = []
    rutas = [r.split(':', 1)[1] for r in con_version if r.endswith('.html')]
    paginas = {r: _mostrar(a.lote, r) for r in rutas}
    viejas = versiones_desfasadas(declaradas, regex, paginas)
    for ruta, asset, version, esperada in viejas:
        print(f'{ruta}: {asset}?v={version} (declarada {esperada}); python scripts/check-asset-versions.py --sync-refs')
    return 1 if faltan or viejas else 0


if __name__ == '__main__':
    sys.exit(main())
