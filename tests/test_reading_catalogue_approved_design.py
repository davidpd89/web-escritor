"""Contratos del catálogo aprobado: navegación y componentes compartidos, sin red ni portadas."""
import importlib.util
import json
import html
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
    builder.index_categories(data, reparto=False)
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


def test_views_are_in_results_bar_and_channels_keep_real_invitations():
    page = hub()
    assert 'catalogue-view-row' not in page
    row = ''
    assert 'data-catalogue-view=' not in re.search(r'<header class="catalogue-heading">(.*?)</header>', page).group(1)
    bar = page.split('<div class="catalogue-results-head">', 1)[1].split('<ul class="catalogue-grid">', 1)[0]
    # 20/12: la barra es el conmutador «Incluir próximamente» (role=switch) más Kindle y Audiolibros.
    assert re.findall('data-catalogue-view="([^"]+)"', bar) == ['todos']
    assert re.search(r'<a [^>]*role="switch" aria-checked="false"[^>]*data-catalogue-toggle', bar)
    assert 'Incluir próximamente' in bar
    assert 'href="/recomendaciones/kindle/"' in bar and 'href="/recomendaciones/audiolibros/"' in bar
    nav = re.search(r'<nav class="catalogue-views"[^>]*>(.*?)</nav>', bar, re.S).group(1)
    for gone in ('>Ya publicados<', '>Novedades<', '>Próximamente<', '>Todos<'):
        assert gone not in nav
    assert 'data-catalogue-count' in bar
    assert 'Más recientes' in bar
    heading = re.search(r'<header class="catalogue-heading">(.*?)</header>', page).group(1)
    assert 'Resumen de la semana' in heading
    assert 'Sigue las novedades' not in heading
    for url in builder.catalogue_channels().values():
        assert url in heading
    assert 'data-catalogue-daily hidden' in page
    assert 'hidden aria-label="Vista del catálogo"' in page


def test_price_and_discount_live_above_the_formats_in_one_group():
    page = hub()
    assert 'data-facet="edad"' not in page
    assert page.count('data-facet-group="formato"') == 1
    assert '<select hidden aria-label="Formato del precio" name="precio_formato"' in page
    # David, 24/12: un solo grupo «Formato y precio», con el precio arriba y los formatos debajo.
    assert 'data-panel-section="precio"' not in page
    price = re.search(r'data-facet-group="formato".*?</details>', page).group(0)
    assert '<summary>Formato y precio ' in price
    assert price.index('name="precio_min"') < price.index('name="precio_max"') < price.index('data-facet="formato"')
    assert 'type="checkbox" name="descuento" value="1"' in price
    assert 'Solo con descuento' in price
    assert 'data-panel-section="paginas"' in page
    assert 'data-panel-section="fechas"' in page


def test_author_and_publisher_filters_use_the_same_panel_and_valid_form_ownership():
    data = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    builder.index_categories(data, reparto=False)
    authors = builder.render_author_filters(data, [], {})
    publishers = builder.render_hub_filters(data, [], {}, builder.publisher_hub_spec())
    for markup, form_id in [(authors, 'catalogue-search-form'), (publishers, 'catalogue-search-form')]:
        assert f'input form="{form_id}"' in markup
        assert f'form id="{form_id}"' in markup
        assert '<div class="catalogue-refine"' in markup
        assert '<dialog open' not in markup  # El lateral de escritorio no es un modal.
        assert 'data-catalogue-fold' in markup
        assert 'data-catalogue-refine-toggle' in markup
        assert 'data-catalogue-apply' in markup
        assert 'data-facet="edad"' not in markup


def test_popup_uses_community_configuration_in_generated_pages():
    page = hub()
    raw = re.search(r'<meta name="reading-channels" content="([^"]+)"',page).group(1)
    assert json.loads(html.unescape(raw)) == builder.catalogue_channels()
    assert '{{reading_channels}}' not in page


def test_static_pagination_has_real_routes_and_bounded_jump_for_every_consumer():
    for base in ['/recomendaciones/', '/recomendaciones/autores/']:
        first = builder.catalogue_pager(1,4,base)
        last = builder.catalogue_pager(4,4,base)
        assert f'href="{base}pagina/2/"' in first
        assert f'href="{base}pagina/3/"' in last
        assert 'aria-disabled="true">← Anterior' in first
        assert 'aria-disabled="true">Siguiente →' in last
        assert 'min="1" max="4"' in first
        assert '<span>de 4</span>' in first
