#!/usr/bin/env python3
"""Foto libre para los autores que Wikidata no resolvió: la imagen de cabecera de su artículo en Wikipedia (es, luego en).

Solo se acepta si el artículo se llama igual que el autor (tras redirecciones, sin tildes), su descripción lo da como
escritor/ilustrador/etc., menciona alguno de sus libros del catálogo (un homónimo no) y el fichero está en Wikimedia Commons con licencia libre (la misma comprobación y el mismo
guardado que `enrich-reading-authors.py`: 320 px en WebP, en el almacén externo, con crédito y licencia en la ficha).

Solo mira autores que Wikidata ya buscó sin casar (entrada sin `qid` en `data/reading-authors-wikidata.json`): los
casados ya prueban P18 y la cabecera de su Wikipedia en `enrich-reading-authors.py`. El intento se anota en esa misma
entrada (`wikipedia_foto`: fecha) y se repite pasados RECHECK_DAYS, como la búsqueda en Wikidata; nunca en la ficha
del autor, cuyo contrato no admite campos de proceso (08/12: `foto_wikipedia_probada` tumbaba el builder).
La carga nocturna lo llama tras la pasada de Wikidata, con el mismo plazo (`run(stop=...)`).

Uso: python scripts/enrich-author-photos.py [--contar] [--limite N] [--solo slug,slug]
  --contar  no descarga ni escribe (no necesita el almacén). Sin --limite ni --solo solo cuenta los autores pendientes
            (instantáneo, sin red); con ellos sondea esos autores y dice cuáles tendrían foto.
Requiere READING_COVERS_STORE_DIR (copia local de web-escritor-portadas) salvo con --contar.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('enrich_reading_authors', ROOT / 'scripts' / 'enrich-reading-authors.py')
base = importlib.util.module_from_spec(spec)
sys.modules['enrich_reading_authors'] = base
spec.loader.exec_module(base)

WIKIS = ('es', 'en')
WRITER = re.compile(r'escritor|novelist|poet|ilustrador|dibujant|historiador|periodista|ensayist|guionist|dramaturg|traductor|'
                    r'writer|author|illustrator|journalist|historian|essayist|playwright|screenwriter|cartoonist|translator|'
                    r'academic|filósof|philosopher|psicólog|psycholog|científic|scientist|médic|physician', re.I)
# La imagen de cabecera del artículo no siempre es un retrato (08/12: «Signature_of_Ana_Huang.svg»). Solo formatos de
# foto y nunca un fichero que se nombra como firma, logo, portada, escudo, mapa, cartel, tumba, estatua o placa.
PHOTO_EXT = re.compile(r'\.(jpe?g|png|webp|tiff?)$', re.I)
NOT_PORTRAIT = re.compile(r'signat|firma|autogra|logo|cover|portada|book|libro|map|escudo|coat.of.arms|poster|cartel|'
                          r'grave|tumba|statue|estatua|plaque|placa|monument', re.I)


def is_portrait_file(file: str) -> bool:
    return bool(PHOTO_EXT.search(file)) and not NOT_PORTRAIT.search(file)


def names_author(file: str, name: str) -> bool:
    """Codex P2 (#2547/#2613): la imagen de cabecera se promueve luego a P18 sintético, y `base.photo()` confía en P18
    sin mirar quién sale. Aquí se le pide lo mismo que a la cabecera en `enrich-reading-authors.py`: que el fichero
    nombre el apellido del autor (una librería, «Kinokuniya_Shinjuku_2008.jpg», no pasa)."""
    return base.names_author(file, {'labels': {'es': {'value': name}}})


def candidate(name: str, titles=()) -> str | None:
    """Nombre del fichero de Commons de la imagen del artículo, o None."""
    wanted, keys = base.norm(name), base.title_keys(titles)
    if not keys:
        return None
    for lang in WIKIS:
        data = base.get_json(f'https://{lang}.wikipedia.org/w/api.php', {
            'action': 'query', 'titles': name, 'redirects': 1, 'prop': 'pageimages|description', 'piprop': 'name'})
        time.sleep(base.PAUSE)
        for page in data.get('query', {}).get('pages', []):
            if page.get('missing') or base.norm(page.get('title', '')) != wanted:
                continue
            if page.get('pageimage') and is_portrait_file(page['pageimage']) and WRITER.search(page.get('description', '')) and base.mentions(lang, page['title'], keys)                     and names_author(page['pageimage'], name):
                return page['pageimage']
    return None


def due(author: dict, entry: dict | None, today: dt.date) -> bool:
    """Autor sin foto que Wikidata buscó sin casar y cuya búsqueda en Wikipedia falta o caducó."""
    if author.get('foto') or author['nombre'] in base.COLLECTIVE or not entry or entry.get('qid'):
        return False
    return entry.get('wikipedia_foto', '') < (today - dt.timedelta(days=base.RECHECK_DAYS)).isoformat()


def run(root: Path = ROOT, *, limit: int = 0, only: set[str] | frozenset = frozenset(), count: bool = False,
        stop=lambda: False, today: dt.date | None = None, log=print) -> dict:
    """Una pasada. `stop()` se consulta antes de cada autor; lo hecho se guarda cada 25 autores y al final."""
    today = today or dt.date.today()
    stats = {'pendientes': 0, 'probados': 0, 'fotos': 0, 'errores': 0}
    if not count and base.cover_store.store_dir() is None:
        log('Fotos por Wikipedia: sin almacén de portadas, no se descarga nada')
        return stats
    authors_path, report_path = root / base.AUTHORS.relative_to(ROOT), root / base.REPORT.relative_to(ROOT)
    data = json.loads(authors_path.read_text(encoding='utf-8'))
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else {}
    todo = [a for a in data['autores'] if (a['slug'] in only if only else due(a, report.get(a['slug']), today))]
    stats['pendientes'] = len(todo := todo[:limit] if limit else todo)
    if count and not limit and not only:  # contar los pendientes no necesita red (08/12: sondear los ~3000 no respondía)
        log(f"Fotos por Wikipedia: {stats['pendientes']} autores pendientes de probar")
        return stats
    titles = base.titles_by_author(root)
    for a in todo:
        if stop():
            log(f"Fotos por Wikipedia: plazo agotado tras {stats['probados']}/{len(todo)}; el resto, en la próxima pasada")
            break
        stats['probados'] += 1
        try:
            file = candidate(a['nombre'], titles.get(base.norm(a['nombre']), []))
            if file and count:
                log(f"candidata {a['nombre']} {file}")
                stats['fotos'] += 1
            elif file:
                entity = {'claims': {'P18': [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': file}}}]}}
                if found := base.photo(entity, a['slug'], root):
                    a['foto'] = found
                    stats['fotos'] += 1
            if not count and a['slug'] in report:
                report[a['slug']]['wikipedia_foto'] = today.isoformat()
        except Exception as exc:  # un fallo de red no anota el intento: se repite en la próxima pasada
            stats['errores'] += 1
            log(f"Fotos por Wikipedia: error {a['nombre']}: {type(exc).__name__}: {exc}")
            time.sleep(5)
        if not count and stats['probados'] % 25 == 0:
            base.save(data, report, root)
            log(f"Fotos por Wikipedia: {stats['probados']}/{len(todo)}, con foto {stats['fotos']}")
    if not count and stats['probados']:
        base.save(data, report, root)
    return stats


FOTOS_A_LA_VEZ = 8
AMAZON_CREDITO = {'autor': 'Amazon', 'licencia': 'Página de autor en Amazon'}


def amazon_photos(leer=None) -> dict:
    """{amazon_autor_id: URL de la foto} que publicó el lector de páginas de autor (scripts/amazon_autores.py)."""
    import amazon_autores
    if leer is None:
        import catalogo_estado
        leer = catalogo_estado.leer
    return amazon_autores.fotos(leer(amazon_autores.NOMBRE))


def amazon_run(root: Path = ROOT, *, stop=lambda: False, log=print, leer=None, get_bytes=None) -> dict:
    """Último recurso para los autores que siguen sin foto tras Wikidata y Wikipedia: la de su página de autor en
    Amazon, con el mismo guardado (320 px WebP en el almacén) y el crédito a esa página. Sin red propia hacia Amazon:
    solo baja la imagen ya localizada por el lector."""
    stats = {'candidatos': 0, 'fotos': 0, 'errores': 0}
    if base.cover_store.store_dir() is None:
        return stats
    urls = amazon_photos(leer)
    if not urls:
        return stats
    get_bytes = get_bytes or base.get_bytes
    authors_path, report_path = root / base.AUTHORS.relative_to(ROOT), root / base.REPORT.relative_to(ROOT)
    data = json.loads(authors_path.read_text(encoding='utf-8'))
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else {}
    todo = [a for a in data['autores'] if not a.get('foto') and urls.get(a.get('amazon_autor_id') or '')]
    stats['candidatos'] = len(todo)

    def bajar(a):
        try:
            return a, get_bytes(urls[a['amazon_autor_id']])
        except Exception as exc:  # noqa: BLE001 - se cuenta abajo, con su autor
            return a, exc
    # De una en una valían para las decenas de antes; desde el 25/12 cada autor con libro tiene ficha y son miles. Se
    # bajan a la vez y se guardan en orden (el almacén y su manifiesto no admiten dos escrituras juntas).
    with ThreadPoolExecutor(FOTOS_A_LA_VEZ) as hilos:
        for i in range(0, len(todo), 4 * FOTOS_A_LA_VEZ):
            if stop():
                log(f"Fotos de Amazon: plazo agotado tras {stats['fotos']}/{len(todo)}; el resto, en la próxima pasada")
                break
            for a, imagen in hilos.map(bajar, todo[i:i + 4 * FOTOS_A_LA_VEZ]):
                try:
                    if isinstance(imagen, Exception):
                        raise imagen
                    a['foto'] = {**base.store_photo(imagen, a['slug'], root), **AMAZON_CREDITO,
                                 'fuente_url': f"https://www.amazon.es/stores/author/{a['amazon_autor_id']}"}
                    stats['fotos'] += 1
                except Exception as exc:  # una imagen caída no frena las demás; se reintenta en la próxima pasada
                    stats['errores'] += 1
                    log(f"Fotos de Amazon: error {a['nombre']}: {type(exc).__name__}: {exc}")
    if stats['fotos']:
        base.save(data, report, root)
    log(f"Fotos de Amazon: {stats['fotos']}/{stats['candidatos']} autores con foto nueva")
    return stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--contar', action='store_true')
    parser.add_argument('--limite', type=int, default=0)
    parser.add_argument('--solo', default='')
    args = parser.parse_args()
    if not args.contar and base.cover_store.store_dir() is None:
        sys.exit(f'Falta {base.cover_store.STORE_DIR_ENV} (copia local de web-escritor-portadas).')
    stats = run(limit=args.limite, only=set(filter(None, args.solo.split(','))), count=args.contar,
                log=lambda m: print(m, flush=True))
    print('Hecho: ' + json.dumps(stats, ensure_ascii=True))


if __name__ == '__main__':
    main()
