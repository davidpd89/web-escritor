"""Enlaces de terceros de las fichas de autor (web oficial de Wikidata, fuentes del texto GPT): solo se enlaza lo
que respondió.

Wikidata y los textos traen webs que caducan (dominios vencidos, TLS roto) y que el control de enlaces de la CI
tumba en cada PR. Este módulo guarda el estado de cada URL en `data/reading-author-links.json` y el constructor
pregunta `alive(url)`: una URL sin comprobar o caída no se enlaza (la fuente queda como texto). La comprobación usa
el mismo agente y los mismos códigos aceptados que Lychee en `broken-links.yml`, para que «vivo» aquí sea «pasa» allí.

Uso: python scripts/reading_author_links.py check [--todas]   (por defecto, solo las nuevas y las de más de 30 días)
"""
from __future__ import annotations

import argparse
import glob
import json
import ssl
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_clock import site_today  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATE = 'data/reading-author-links.json'
# Igual que `--user-agent` y `--accept` de Lychee en .github/workflows/broken-links.yml.
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'
RECHECK_DAYS = 30
# Nuestras propias páginas no se sondean por red (renombrar una ficha dejaba la URL propia sin comprobar, #2641,
# olga-m-yuste): se enlazan solo si esta compilación las publica (own_pages).
OWN_SITE = 'https://davidportodiaz.com/'
GENERATED_PREFIXES = ('recomendaciones/libros/', 'recomendaciones/autores/', 'recomendaciones/editoriales/')
_cache: dict[Path, dict] = {}


def load(root: Path = ROOT) -> dict:
    path = root / STATE
    if path not in _cache:
        _cache[path] = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    return _cache[path]


def ok(status) -> bool:
    return isinstance(status, int) and (200 <= status < 300 or status == 429)


def own_pages(root: Path = ROOT) -> set[str]:
    """Rutas propias que esta compilación publica: fichas de libro publicadas, de autor y de editorial (la paginación /pagina/N/ cambia y no cuenta). Una fuente GPT con una
    URL propia inventada o de una ficha renombrada daba 404 y tumbaba content-indexes (22/12, fornax en #2641)."""
    key = root / '__own_pages__'
    if key not in _cache:
        import portada_provisional
        import reading_catalogue_store
        paths = set()
        try:
            data = reading_catalogue_store.load(root / 'data/reading-catalogue.json')
        except (FileNotFoundError, ValueError):
            data = {}
        # Como el builder (portada_provisional.en_la_web, active_authors): ficha de libro si está en la web, y de
        # autor si firma alguno de esos libros; la ficha de un autor solo con libros sin portada no se genera.
        web = [b for b in data.get('libros', []) if portada_provisional.en_la_web(b)]
        paths |= {f"recomendaciones/libros/{b['slug']}/" for b in web if b.get('slug')}
        firmantes = {n for b in web for n in b.get('autores') or []}
        authors = root / 'data/reading-authors.json'
        if authors.is_file():
            paths |= {f"recomendaciones/autores/{a['slug']}/"
                      for a in json.loads(authors.read_text(encoding='utf-8')).get('autores', [])
                      if a.get('slug') and a.get('nombre') in firmantes}
        # Editoriales: las del catálogo (reading-publishers.json) y las del directorio publicado (editoriales.json).
        for name, field, keep in (('reading-publishers.json', 'editoriales', lambda e: True),
                                  ('editoriales.json', 'publishers', lambda e: e.get('publish') is True)):
            source = root / 'data' / name
            if source.is_file():
                paths |= {f"recomendaciones/editoriales/{e['slug']}/"
                          for e in json.loads(source.read_text(encoding='utf-8')).get(field, []) if e.get('slug') and keep(e)}
        _cache[key] = paths
    return _cache[key]


def alive(url: str, root: Path = ROOT) -> bool:
    if url.startswith(OWN_SITE):
        path = url[len(OWN_SITE):].split('#', 1)[0].split('?', 1)[0]
        if path in own_pages(root):
            return True
        if path.startswith(GENERATED_PREFIXES):
            # Fichas que genera el builder: solo cuenta esta compilación. El HTML de la anterior sigue en disco
            # hasta la limpieza y enlazaba autores cuyos libros salieron de la web (46 rotos en #2703, 23/12).
            return False
        # Lo que pinta el catálogo (recomendaciones/) se decide solo por lo que publica esta compilación, nunca por
        # el disco: una fuente que citaba /recomendaciones/pagina/203/ salía sin enlace en el build (la página aún no
        # existía) y con enlace en --check (ya escrita) → «Catálogo desactualizado» y carga caída (22/12, run
        # 51129597785). La paginación cambia de contenido con cada carga: no se enlaza nunca.
        if not path.startswith('recomendaciones/') and ((root / path / 'index.html').is_file() or (root / path).is_file()):
            return True
    entry = load(root).get(url)
    return bool(entry) and ok(entry.get('estado'))


def dead(url: str, root: Path = ROOT) -> bool:
    """Comprobada y caída. La nota biográfica de la editorial se enlaza mientras no se sepa caída (22/12: una
    fuente de Penguin con Timeout se pintaba igual y tumbaba test_every_rendered_author_link_was_checked)."""
    entry = load(root).get(url)
    return bool(entry) and not ok(entry.get('estado'))


def urls(root: Path = ROOT) -> list[str]:
    """Las URL de terceros que pinta una ficha de autor o de sello (web, nota biográfica, web oficial del sello y fuentes de sus textos)."""
    found = []
    for author in json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8')).get('autores', []):
        if web := author.get('identificadores', {}).get('web'):
            found.append(web)
        if bio := author.get('biografia_fuente_url'):
            found.append(bio)
    sellos = root / 'data/editoriales-wikidata.json'  # web oficial (P856) de las editoriales emparejadas
    if sellos.is_file():
        found += [e['web'] for e in json.loads(sellos.read_text(encoding='utf-8')).get('editoriales', {}).values() if e.get('web')]
    textos = glob.glob(str(root / 'data/reading-author-texts/*.json')) + glob.glob(str(root / 'data/reading-publisher-texts/*.json')) \
        + glob.glob(str(root / 'data/reading-screen-texts/*.json')) + glob.glob(str(root / 'data/reading-saga-texts/*.json'))
    for path in sorted(textos):
        found += [s['url'] for s in json.loads(Path(path).read_text(encoding='utf-8')).get('fuentes', []) if s.get('url')]
    return sorted({url for url in found if not url.startswith(OWN_SITE)})


def probe(url: str, timeout: int = 20):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'text/html,*/*;q=0.8'})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError, ValueError) as exc:  # DNS, TLS, conexión: caído
        return f'error: {type(getattr(exc, "reason", exc)).__name__}'


def check(root: Path = ROOT, everything: bool = False, today: date | None = None, fetch=probe) -> dict:
    today = today or site_today()
    state = load(root)
    limit = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    wanted = urls(root)
    todo = [u for u in wanted if everything or u not in state or state[u].get('fecha', '') < limit]
    with ThreadPoolExecutor(8) as pool:
        for url, status in zip(todo, pool.map(fetch, todo)):
            state[url] = {'estado': status, 'fecha': today.isoformat()}
    for url in set(state) - set(wanted):  # las que ya no pinta nadie no se guardan
        del state[url]
    (root / STATE).write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')
    return {'comprobadas': len(todo), 'vivas': sum(ok(v['estado']) for v in state.values()), 'total': len(state)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('accion', choices=['check'])
    parser.add_argument('--todas', action='store_true')
    print(check(everything=parser.parse_args().todas))
    sys.exit(0)
