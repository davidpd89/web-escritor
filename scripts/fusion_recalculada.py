"""Herramienta de DIAGNÓSTICO (ADR 0010, «Estado 17/12»): recalcula la fusión de una PR contra el origin/main ACTUAL y
corre solo los tests que tocó cualquiera de los dos lados.

No es un paso de la puerta: la garantía la da el controlador en serie con strict (ADR 0008). Sirve para saber, ante un
rojo en main o una duda, si una PR «verde con base vieja» rompe al fusionarse con el main de ahora (caso #2396).

Uso:  python scripts/fusion_recalculada.py <PR> [--main origin/main] [--tope 300]
Sale con 0 (pasa), 1 (algún test falla) o 2 (conflicto de fusión o error de uso). Imprime un resumen corto y, solo si
falla, la cola de la salida del test.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado
sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
import proceso  # noqa: E402  (git de red con plazo: al vencer cae el árbol entero)

RAIZ = Path(__file__).resolve().parents[1]
ES_TEST_PY = re.compile(r'^tests/(?:.*/)?test_[^/]*\.py$')
ES_TEST_NODE = re.compile(r'^tests/(?:.*/)?[^/]*\.test\.m?js$')
RE_REF_SEGURA = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./~^@:+,=-]*$')  # ramas, refs y SHA; nunca empieza por «-»


def ref_segura(valor, que='referencia'):
    """Devuelve `valor` si es una ref/rama/SHA con forma estricta; si no, RuntimeError (error controlado)."""
    if not isinstance(valor, str) or not RE_REF_SEGURA.match(valor):
        raise RuntimeError(f'{que} no válida: {str(valor)[:60]!r}')
    return valor


def numero_pr(valor):
    """Número de PR como entero positivo; cualquier otra cosa es un error controlado."""
    texto = str(valor).strip()
    if not re.fullmatch(r'[0-9]{1,9}', texto) or int(texto) < 1:
        raise RuntimeError(f'número de PR no válido: {str(valor)[:60]!r}')
    return int(texto)


def git(repo, *args, check=True):
    r = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, encoding='utf-8')
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def tests_cambiados(repo, desde, hasta):
    """Ficheros de test que existen en `hasta` y cambiaron entre `desde` y `hasta` (los borrados no se ejecutan)."""
    rutas = git_estado.nombres(repo, 'diff', '--name-only', '--diff-filter=d',
                               f'{desde}..{hasta}', '--', 'tests', timeout=600)
    return [f for f in rutas if ES_TEST_PY.match(f) or ES_TEST_NODE.match(f)]


def elegir_tests(repo, cabeza, base_congelada, main):
    """Tests del lado de la PR (merge-base..cabeza) primero, y los de main desde la base congelada después."""
    base_pr = git(repo, 'merge-base', main, cabeza)
    lado_pr = tests_cambiados(repo, base_pr, cabeza)
    lado_main = [t for t in tests_cambiados(repo, base_congelada, main) if t not in lado_pr]
    return lado_pr, lado_main


def correr(directorio, tests, tope):
    """Ejecuta los tests en `directorio`. Devuelve (ok, cola_de_salida)."""
    py = [t for t in tests if ES_TEST_PY.match(t)]
    nodo = [t for t in tests if ES_TEST_NODE.match(t)]
    ordenes = []
    if py:
        ordenes.append([sys.executable, '-m', 'pytest', '-q', '-x', '--no-header', '-p', 'no:cacheprovider', *py])
    if nodo:
        ordenes.append(['node', '--test', *nodo])
    for orden in ordenes:
        try:
            r = subprocess.run(orden, cwd=directorio, capture_output=True, text=True, encoding='utf-8', timeout=tope)
        except subprocess.TimeoutExpired:
            return False, f'tope de {tope} s superado en: {" ".join(orden[:4])}'
        if r.returncode:
            return False, '\n'.join((r.stdout + r.stderr).strip().splitlines()[-25:])
    return True, ''


def fusion_recalculada(repo, cabeza, base_congelada, main, tope=300):
    """Fusiona `cabeza` sobre `main` en un worktree temporal y corre los tests tocados. Devuelve un dict resumen."""
    repo = Path(repo)
    cabeza, base_congelada, main = ref_segura(cabeza, 'cabeza'), ref_segura(base_congelada, 'base'), ref_segura(main, 'main')
    lado_pr, lado_main = elegir_tests(repo, cabeza, base_congelada, main)
    tests = lado_pr + lado_main
    resumen = {'tests_pr': lado_pr, 'tests_main': lado_main, 'main_avanzo': git(repo, 'rev-parse', main) != base_congelada}
    tmp = Path(tempfile.mkdtemp(prefix='fusion-recalculada-'))
    wt = tmp / 'wt'
    try:
        git(repo, 'worktree', 'add', '--detach', '-q', '--', str(wt), main)
        fusion = subprocess.run(['git', '-C', str(wt), '-c', 'user.name=diag', '-c', 'user.email=diag@localhost',
                                 'merge', '--no-commit', '--no-ff', cabeza, '--'], capture_output=True, text=True, encoding='utf-8')
        if fusion.returncode:
            resumen.update(estado='conflicto', detalle='la fusión con main actual tiene conflictos: actualiza la rama')
            return resumen
        if not tests:
            resumen.update(estado='sin-tests', detalle='ni la PR ni main tocaron tests desde la base congelada')
            return resumen
        ok, cola = correr(wt, tests, tope)
        resumen.update(estado='pasa' if ok else 'falla', detalle=cola)
        return resumen
    finally:
        git(repo, 'worktree', 'remove', '--force', str(wt), check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def _resolver_pr(repo, numero, main):
    """Trae la cabeza y la fusión congelada de la PR; devuelve (cabeza, base_congelada)."""
    numero = numero_pr(numero)
    main = ref_segura(main, 'main')
    if '/' not in main:
        raise RuntimeError(f'main debe ser remoto/rama: {main!r}')
    git(repo, 'fetch', '-q', '--', main.split('/')[0], main.split('/', 1)[1])
    git(repo, 'fetch', '-q', '--', 'origin', f'refs/pull/{numero}/head:refs/diag/pr-{numero}-head')
    cabeza = f'refs/diag/pr-{numero}-head'
    r = proceso.git_red(['git', '-C', str(repo), 'fetch', '-q', '--', 'origin', f'refs/pull/{numero}/merge:refs/diag/pr-{numero}-merge'],
                       capture_output=True, text=True)
    if r.returncode == 0:
        return cabeza, git(repo, 'rev-parse', f'refs/diag/pr-{numero}-merge^1')
    return cabeza, git(repo, 'merge-base', main, cabeza)  # PR ya fusionada/cerrada: sin fusión congelada


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('pr')
    ap.add_argument('--main', default='origin/main')
    ap.add_argument('--tope', type=int, default=300, help='segundos por tanda de tests')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    try:
        a.pr = numero_pr(a.pr)
        cabeza, base = _resolver_pr(RAIZ, a.pr, a.main)
        res = fusion_recalculada(RAIZ, cabeza, base, a.main, a.tope)
    except RuntimeError as e:
        print(f'error: {e}')
        return 2
    print(f"PR #{a.pr}: {res['estado']} | main avanzó: {'sí' if res['main_avanzo'] else 'no'} | "
          f"tests PR: {len(res['tests_pr'])}, tests main: {len(res['tests_main'])}")
    if res['estado'] in ('falla', 'conflicto'):
        print(res['detalle'])
    return {'pasa': 0, 'sin-tests': 0, 'falla': 1, 'conflicto': 2}[res['estado']]


if __name__ == '__main__':
    sys.exit(main_cli())
