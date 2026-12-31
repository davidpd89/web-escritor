"""Genera solo las páginas del hub del catálogo (y su índice si existe) en un directorio, sin las 25.000 fichas.

uso: python qa/generar-hub-catalogo.py <repo> <salida>   (alimenta a qa/medir-filtro-movil.py)"""
import importlib.util, sys, time
from pathlib import Path

repo, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(repo / 'scripts'))
spec = importlib.util.spec_from_file_location('b', repo / 'scripts/build-reading-catalogue.py')
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
t = time.time()
b.HOY = b.dia_del_despliegue(None, {})
data = b.catalogue_store.load(repo / 'data/reading-catalogue.json')
books = b.validate(data, repo)
b.OWN_TEXTS.update(b.load_own_texts(repo)); b.AUTHOR_TEXTS.update(b.load_author_texts(repo)); b.PUBLISHER_TEXTS.update(b.load_publisher_texts(repo))
editions, work_of = b.load_works(repo, books)
b.WORK_EDITIONS.update(editions); b.WORK_OF.update(work_of)
b.index_categories(data)
b.EN_SAGA.clear(); b.EN_SAGA.update({i: f'{nombre}|{puesto:04d}' for i, (nombre, _, puesto) in b.saga_index(data).items()})
template = (repo / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
ctx = b.hub_context(data, books)
hubs = b.render_hub_pages(data, books, template, ctx) if 'ctx' in b.render_hub_pages.__code__.co_varnames else b.render_hub_pages(data, books, template)
outs = {'recomendaciones/index.html': hubs[0]}
for n, page in enumerate(hubs[1:], start=2):
    outs[b.catalogue_page_url(n).lstrip('/') + 'index.html'] = page
if hasattr(b, 'catalogue_index_files'):
    outs.update(b.catalogue_index_files(data, ctx))
if hasattr(b, 'catalogue_card_files'):
    outs.update(b.catalogue_card_files(ctx, hubs))
if hasattr(b, 'catalogue_first_tap_files'):
    outs.update(b.catalogue_first_tap_files(ctx, hubs))
if hasattr(b, 'catalogue_search_files'):
    outs.update(b.catalogue_search_files(data, ctx))
for rel, text in outs.items():
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding='utf-8', newline='\n')
print(len(books), 'libros', len(hubs), 'paginas', round(time.time() - t, 1), 's')
