"""Contratos del catálogo aprobado: navegación y componentes compartidos, sin red ni portadas."""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store

spec = importlib.util.spec_from_file_location('approved_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def hub():
    data = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    builder.index_categories(data)
    books = builder.published_books(data)[:8]
    return builder.render_hub(data, books, (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8'))


def test_header_keeps_breadcrumb_schema_and_moves_intro_below_catalogue():
    page = hub()
    assert '<h1>Catálogo</h1>' in page
    assert 'class="book-breadcrumb"' not in page
    schemas = [json.loads(s) for s in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    assert any(s.get('@type') == 'BreadcrumbList' for s in schemas)
    assert page.index('catalogue-intro') > page.index('<ul class="catalogue-grid">')
    for removed in ('<h2>El catálogo</h2>', '<label>Mostrar', 'class="catalogue-quiz"', 'Encuentra tu próxima lectura</legend>'):
        assert removed not in page


def test_views_and_channels_share_row_with_real_invitations():
    page = hub()
    row = re.search(r'<div class="catalogue-view-row">(.*?)</div></div>', page).group(1)
    assert re.findall('data-catalogue-view="([^"]+)"', row) == ['publicados', 'novedades', 'proximos', 'todos']
    assert 'Resumen de la semana' in row
    assert 'Sigue las novedades' not in row
    for url in builder.catalogue_channels().values():
        assert url in row
    assert 'data-catalogue-daily hidden' in page
    assert 'hidden aria-label="Vista del catálogo"' in page
