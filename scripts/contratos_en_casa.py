"""Los contratos de datos en este PC, antes de enviar nada a GitHub (publicación de Amazon y de los textos).

28/12 (David): un libro con una tilde rota llegaba a Actions y allí costaba horas. Aquí corren los mismos contratos que la
carga corre antes de construir (check-reading-data.py --sin-paginas), con el código y los datos del árbol que se va a
enviar; lo que nombran vuelve a su versión de main y el resto sale.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gravedad_contratos  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

PLAZO_S = 45 * 60  # con poca memoria libre corren de uno en uno; pasado esto decide la CI de la PR


def fallos(tree, correr=subprocess.run):
    """[fallos] de los contratos sobre `tree`; [] si pasan o si no se pudieron correr (se avisa y decide la CI)."""
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / 'fallos.json'
        try:
            hecho = correr([sys.executable, 'scripts/check-reading-data.py', '--sin-paginas', '--fallos', str(salida)], cwd=tree,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=PLAZO_S,
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.SubprocessError) as exc:
            print(f'::warning::Contratos de datos sin correr en este equipo ({type(exc).__name__}): decide la CI de la PR', flush=True)
            return []
        if not salida.is_file():
            print(f'::warning::Contratos de datos sin resultado (salida {hecho.returncode}): ' + (hecho.stdout + hecho.stderr)[-600:], flush=True)
            return []
        return json.loads(salida.read_text(encoding='utf-8'))


def libros_que_fallan(tree, correr=subprocess.run):
    """{id: motivo} de los libros que nombran los contratos. Lo que no nombra ninguno se avisa y lo decide la CI."""
    import reading_quarantine
    encontrados, leves = gravedad_contratos.separar(fallos(tree, correr))
    if leves:
        print('::warning::Contratos leves (los libros salen; la carga los marca): ' + '; '.join(f['test'] for f in leves)[:600], flush=True)
    if not encontrados:
        return {}
    nombrados, sin_libro = reading_quarantine.split_flagged(encontrados, catalogue_store.load(Path(tree) / 'data/reading-catalogue.json'))
    if sin_libro:
        print('::warning::Contratos que fallan sin nombrar un libro (decide la CI): ' + '; '.join(f['test'] for f in sin_libro)[:600], flush=True)
    return nombrados
