"""Repaso de temporadas sobre los libros ya publicados.

Las fichas marcan `clasificacion.temporadas` desde #2614, pero los ~28 000 libros publicados antes no las tienen
y la cola de fichas está vacía: sin este repaso las páginas de temporada (Navidad, Halloween, Día del Libro...)
solo ven los libros que nombran la fiesta en el título o la colección.

Método: un prefiltro amplio de palabras sobre título, colección y sinopsis deja ~1 700 candidatos; un portal de
chat (los mismos carriles de textos, cuando no tienen fichas) los juzga por lotes con los criterios de
reading_taxonomy.SEASON_CRITERIA y devuelve {id: [temporadas]}. Se guarda `temporadas_gpt` en
out/clasificacion.opiniones (la misma salida que publica reading-texts), copiando el registro publicado del libro
para que la publicación, que sustituye cada registro entero, no pierda su opinión de género. `[]` también se guarda:
es «juzgado y sin temporada» y no vuelve a la cola.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_taxonomy  # noqa: E402
from meta_control import file_lock, atomic_json  # noqa: E402

OPINIONES = 'clasificacion.opiniones'
LOTE = 40
# Amplio a propósito: lo fino lo decide la ficha con SEASON_CRITERIA. Sin acentos (normalize_text).
PREFILTRO = re.compile(
    r'navid|papa noel|santa claus|nochebuena|adviento|\bbelen\b|reyes magos|san valent|enamorad|dia del padre|'
    r'dia de la madre|para papa|para mama|sant jordi|dia del libro|bibliotec|librer|comunion|verano|vacaciones|'
    r'colegio|\bcole\b|halloween|difuntos|fantasm|monstru|vampir|terror|semana santa|cuaresma')
GIST = 320


def texto(book: dict) -> str:
    return ' '.join(str(book.get(k) or '') for k in ('titulo', 'coleccion', 'sinopsis_breve', 'sinopsis_completa', 'descripcion_breve'))


def candidatos(books, opinions: dict) -> list[dict]:
    """Publicados que pasan el prefiltro y cuya opinión (publicada o local) aún no trae temporadas_gpt."""
    return [b for b in books
            if b.get('estado') == 'publicado' and 'temporadas_gpt' not in (opinions.get(b['id']) or {})
            and PREFILTRO.search(reading_taxonomy.normalize_text(texto(b)))]


def resumen(book: dict) -> str:
    gist = ' '.join(str(book.get('sinopsis_breve') or book.get('sinopsis_completa') or book.get('descripcion_breve') or '').split())
    return gist[:GIST] + ('…' if len(gist) > GIST else '')


def pregunta(lote) -> str:
    filas = '\n'.join(
        ' | '.join([b['id'], b.get('titulo') or '', ', '.join(b.get('autores') or []), b.get('coleccion') or '', resumen(b)])
        for b in lote)
    return (
        'Clasifica estos libros por temporadas de regalo y lectura. Marca una temporada solo si el libro TRATA de '
        'ella o está hecho para regalar en ella, con estos criterios (id: criterio):\n'
        f'{reading_taxonomy.season_prompt()}\n\n'
        f'Como mucho {reading_taxonomy.SEASON_MAX} por libro; la mayoría no tendrá ninguna: entonces [].\n'
        'Responde solo con un bloque JSON {"fichas": [{"id": "<id>", "temporadas": ["<id de temporada>"]}, ...]} con '
        'todos los ids, sin texto aparte.\n\nLibros (id | título | autores | colección | resumen):\n' + filas)


def leer(answer: str, ids) -> dict[str, list[str]]:
    """{id: temporadas válidas} de los ids pedidos que vienen en la respuesta; los que faltan se repreguntan otro día."""
    wanted = set(ids)
    fenced = re.findall(r'```(?:json)?\s*(\{.*?\})\s*```', answer or '', re.S)
    for chunk in fenced[::-1] + [(answer or '')[(answer or '').find('{'):(answer or '').rfind('}') + 1]]:
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        rows = value.get('fichas') if isinstance(value, dict) else None
        if not isinstance(rows, list):
            continue
        out = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            valid = reading_taxonomy.opinion_seasons(row.get('temporadas'))
            if row.get('id') in wanted and valid is not None:
                out[row['id']] = valid
        if out:
            return out
    return {}


def guardar(out: Path, marcadas: dict, publicadas: dict) -> int:
    """Funde temporadas_gpt en out/clasificacion.opiniones sin tocar el resto de cada registro."""
    path = Path(out) / OPINIONES
    with file_lock(path.with_name(path.name + '.lock')):
        local = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        for ident, seasons in marcadas.items():
            local[ident] = {**(publicadas.get(ident) or {}), **(local.get(ident) or {}), 'temporadas_gpt': seasons}
        atomic_json(path, local)
    return len(marcadas)


def opiniones(out: Path, publicadas: dict) -> dict:
    path = Path(out) / OPINIONES
    local = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    return {**publicadas, **local}


def un_lote(send, port, wait_min, out, books, publicadas, size=LOTE):
    """Un lote del repaso con `send(pregunta, port, wait_min, follow_up)`. None si no queda nada que repasar;
    si no, cuántos libros quedaron marcados (0 = respuesta sin JSON útil)."""
    lote = candidatos(books, opiniones(out, publicadas))[:size]
    if not lote:
        return None
    seen = []  # reading-texts.chat no devuelve la respuesta: la entrega a follow_up
    answer = send(pregunta(lote), port, wait_min, lambda a, _n: seen.append(a))
    return guardar(out, leer(answer if isinstance(answer, str) else (seen[-1] if seen else ''), [b['id'] for b in lote]), publicadas)


def desde_git(ref='origin/main'):
    """Libros y opiniones publicados en `ref`: sirve también desde un worktree ligero sin data/."""
    import reading_catalogue_store as store
    data = store.from_git(ROOT, ref) or {'libros': []}
    shown = subprocess.run(['git', 'show', f'{ref}:data/reading-classification-gpt.json'], cwd=ROOT, capture_output=True)
    return data['libros'], (json.loads(shown.stdout) if shown.returncode == 0 else {})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', type=Path, default=ROOT / '.local/reading-texts/out')
    ap.add_argument('--port', type=int, default=9263)
    ap.add_argument('--wait-min', type=int, default=8)
    ap.add_argument('--lote', type=int, default=LOTE)
    ap.add_argument('--lotes', type=int, default=1, help='cuántos lotes seguidos (0 = hasta acabar)')
    ap.add_argument('--contar', action='store_true', help='solo dice cuántos candidatos quedan')
    args = ap.parse_args(argv)
    books, publicadas = desde_git()
    if args.contar:
        print(len(candidatos(books, opiniones(args.out, publicadas))))
        return 0
    import importlib.util
    spec = importlib.util.spec_from_file_location('reading_texts', ROOT / 'scripts/reading-texts.py')
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    n = vacios = 0
    while (args.lotes == 0 or n < args.lotes) and vacios < 3:  # tres respuestas inútiles seguidas: el portal no sirve hoy
        done = un_lote(rt.chat, args.port, args.wait_min, args.out, books, publicadas, args.lote)
        if done is None:
            break
        n += 1
        vacios = 0 if done else vacios + 1
        print(f'lote {n}: {done} marcados', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
