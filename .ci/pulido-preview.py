"""Vista local del builder real: portada del catálogo, página 2 y casos pedidos."""
import importlib.util
import json
import sys
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store
spec = importlib.util.spec_from_file_location('pulido_builder', ROOT / os.environ.get('PULIDO_BUILDER_SOURCE', 'scripts/build-reading-catalogue.py'))
b = importlib.util.module_from_spec(spec)
if os.environ.get('PULIDO_BUILDER_SOURCE'):
    # Los imports de recursos del builder deben resolver como en scripts/, también al probar un commit anterior.
    b.__file__ = str(ROOT / 'scripts/build-reading-catalogue.py')
    exec(compile(Path(spec.origin).read_text(encoding='utf-8'), b.__file__, 'exec'), b.__dict__)
else:
    spec.loader.exec_module(b)
data = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')
b.HOY = '2026-12-12'
b.index_categories(data)
books = b.published_books(data)
template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
out = ROOT / '.local/pulido-preview'
def write(rel, text):
    target = out / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')
ctx = b.hub_context(data, books)
for n in (1, 2):
    write(b.catalogue_page_url(n).lstrip('/') + 'index.html', b.render_hub(data, books, template, n, ctx))
cases = [x for x in books if b.normalize(x['titulo']) in ('el ultimo pago', 'cada noche te escribo')] if hasattr(b, 'normalize') else []
if not cases:
    import unicodedata
    def norm(s):
        return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')
    cases = [x for x in books if any(norm(x['titulo']).startswith(t) for t in ('el ultimo pago', 'cada noche te escribo'))]
write('casos/index.html', b.render_hub(data, cases + [x for x in ctx['books'][:6] if x not in cases], template))
detail = cases[0] if cases else ctx['books'][0]
write(b.url(detail).lstrip('/') + 'index.html', b.render_book(data, detail, template))
write('manifest.json', json.dumps({'books':len(books),'cases':[x['titulo'] for x in cases], 'detail':b.url(detail)}, ensure_ascii=False))
import reading_cover_store
print('Portadas reescritas:', reading_cover_store.apply_to_dist(out, ROOT))
print((out / 'manifest.json').read_text(encoding='utf-8'))
