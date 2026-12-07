"""Completa una copia de scripts/ de main con el resto del árbol de la rama, por enlaces simbólicos.

regenerar-pr.yml ejecuta las herramientas de main (copiadas con `git archive ... scripts` a $RUNNER_TEMP/herramientas)
sobre el checkout de la rama. Muchos módulos calculan sus rutas desde su propia ubicación
(`Path(__file__).resolve().parents[1] / 'data' / ...`): en la copia esas rutas no existen o no son las de la rama, y el
módulo lee vacío o los datos de main sin avisar. El 06/12 la PR de textos #1902 se rederivó sin sus 9104 veredictos
nuevos (reading_taxonomy.VERDICTS_FILE) y quedó en rojo toda la noche.

En vez de pasar la raíz a cada módulo, la copia se convierte en un árbol completo: cada entrada de la rama salvo
scripts/ y .git se enlaza dentro de la copia. Así toda ruta relativa al módulo cae en la rama, también las de módulos
que aún no existen. Los enlaces siguen al árbol vivo: el rebase posterior de la rama se ve sin volver a enlazar.

Uso: python arbol_de_la_rama.py <copia> <rama>
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROPIAS = frozenset({'scripts', '.git'})


def enlazar(copia: Path, rama: Path) -> list[str]:
    """Enlaza en `copia` cada entrada de primer nivel de `rama` salvo scripts/ y .git. Devuelve los nombres enlazados.

    Una entrada que ya existe en la copia y no es el enlace esperado es un error: la copia no la sobrescribe."""
    copia, rama = Path(copia), Path(rama).resolve()
    if not (copia / 'scripts').is_dir():
        raise SystemExit(f'{copia} no tiene scripts/: no es una copia de herramientas')
    hechos = []
    for entrada in sorted(rama.iterdir(), key=lambda p: p.name):
        if entrada.name in PROPIAS:
            continue
        destino = copia / entrada.name
        if destino.is_symlink() and Path(os.readlink(destino)) == entrada:
            hechos.append(entrada.name)
            continue
        if destino.exists() or destino.is_symlink():
            raise SystemExit(f'{destino} ya existe y no apunta a {entrada}')
        destino.symlink_to(entrada, target_is_directory=entrada.is_dir())
        hechos.append(entrada.name)
    return hechos


def _bajo(arg: str, raices, propia_vale: bool) -> Path | None:
    """`arg` resuelto si cae dentro de alguna raíz (o es ella, con `propia_vale`); si no, None (SonarCloud S8707)."""
    ruta = Path(arg).resolve()
    for r in (Path(x).resolve() for x in raices if x):
        if ruta.is_relative_to(r) and (propia_vale or ruta != r):
            return ruta
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    temporales = (os.environ.get('RUNNER_TEMP'), tempfile.gettempdir())
    copia = _bajo(argv[0], temporales, propia_vale=False)  # se escriben enlaces: solo en un temporal
    rama = _bajo(argv[1], (os.environ.get('GITHUB_WORKSPACE'), os.getcwd(), *temporales), propia_vale=True)
    if copia is None or rama is None:
        print(f'::error::copia fuera del temporal o rama fuera del workspace: {argv!r}', file=sys.stderr)
        return 2
    hechos = enlazar(copia, rama)
    print(f'herramientas sobre el árbol de la rama: {len(hechos)} entradas enlazadas')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
