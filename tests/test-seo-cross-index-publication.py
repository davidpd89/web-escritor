import json
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / 'pagefind/eligible-manifest.json').read_text(encoding='utf-8'))
assert isinstance(manifest.get('eligible_pages'), list) or isinstance(manifest.get('pages'), list), 'Manifiesto Pagefind sin listado reconocible'
pages = set(manifest.get('eligible_pages', manifest.get('pages', [])))
assert pages, 'Manifiesto de búsqueda vacío'

paths = [urlsplit(loc).path for loc in sitemap_urls.locs(ROOT)]
assert len(paths) == len(set(paths)), 'Sitemap con destinos duplicados'
indexed = set(paths)

contract = {
    'libros/index.html': '/libros/',
    'cuaderno/index.html': '/cuaderno/',
    'editoriales/index.html': '/editoriales/',
    'herramientas/index.html': '/herramientas/',
    'eventos.html': '/eventos.html',
}
for source, route in contract.items():
    assert (ROOT / source).is_file(), source
    assert source in pages, f'{source}: ausente del manifiesto Pagefind'
    assert route in indexed, f'{source}: ausente del sitemap ({route})'

print('PASS cross-index publication for main families')
