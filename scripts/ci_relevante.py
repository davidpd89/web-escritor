"""¿La PR toca lo que mide esta prueba? Escribe relevant=true|false en $GITHUB_OUTPUT (o en stdout).

Falla abierto: si git no puede calcular el diff (SHA base ausente en un clon superficial, rebase forzado...),
la prueba corre. Antes era `git diff ... | grep -q`, y sin pipefail un diff fallido dejaba grep sin entrada:
relevant=false y la prueba se saltaba en silencio (P0 del plan de CI por bloques, 06/12).

Uso: python scripts/ci_relevante.py BASE HEAD SUITE   (pa11y | lighthouse | visual)

El patrón sale de ci_plan.RELEVANT, el mismo que usa el plan por job: antes cada workflow llevaba su copia de la
regex y una divergencia arrancaba un runner que no medía nada o saltaba una suite que debía correr (Codex #1885).
"""
import os
import re
import subprocess
import sys
from pathlib import Path


def patron_de(suite):
    """Regex de la suite según ci_plan; None si no se puede saber (y entonces se audita)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ci_plan
        return ci_plan.RELEVANT[suite].pattern
    except Exception as exc:  # noqa: BLE001 - cualquier fallo al cargar el plan = auditar
        print(f'no se pudo leer el patrón de {suite!r}: {exc}', file=sys.stderr)
        return None


def relevante(base, head, patron, run=subprocess.run):
    """(relevante, motivo). Cualquier duda (sin SHA, error de git, regex inválida) da True."""
    if not base or not head:
        return True, 'sin SHA base/head'
    try:
        regex = re.compile(patron)
    except re.error as exc:
        return True, f'regex inválida: {exc}'
    try:
        # Tres puntos: lo que aporta la PR, no lo que avanzó main desde que se abrió (head es la cabeza de la PR).
        r = run(['git', 'diff', '--no-renames', '--name-only', '-z', f'{base}...{head}'], capture_output=True,
                timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        return True, f'git diff no se pudo ejecutar: {exc}'
    if r.returncode != 0:
        return True, f'git diff salió con {r.returncode}: {r.stderr.decode("utf-8", "replace").strip()[:300]}'
    rutas = [p for p in r.stdout.decode('utf-8', 'surrogateescape').split('\0') if p]
    tocadas = [p for p in rutas if regex.search(p)]
    if tocadas:
        return True, f'{len(tocadas)} de {len(rutas)} rutas cambiadas coinciden (p. ej. {tocadas[0]})'
    return False, f'ninguna de {len(rutas)} rutas cambiadas coincide'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    patron = patron_de(argv[2]) if len(argv) == 3 else None
    if len(argv) != 3:
        print('uso: ci_relevante.py BASE HEAD SUITE', file=sys.stderr)
        es, motivo = True, 'argumentos incompletos'
    elif patron is None:
        es, motivo = True, f'suite sin patrón: {argv[2]!r}'
    else:
        es, motivo = relevante(argv[0], argv[1], patron)
    linea = f'relevant={"true" if es else "false"}'
    salida = os.environ.get('GITHUB_OUTPUT')
    if salida:
        with open(salida, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    print(f'{linea} ({motivo})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
