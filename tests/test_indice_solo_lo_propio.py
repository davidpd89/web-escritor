"""El índice del buscador no vuelve a tragarse las tarjetas de otros libros ni publica su manifiesto interno."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre.replace('-', '_') + '_solo_propio', ROOT / f'scripts/{nombre}.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_los_relacionados_no_se_indexan():
    selectores = cargar('build-pagefind-index').EXCLUDE_SELECTORS.split(', ')
    assert {'.catalogue-related', '.catalogue-community__panel', '.catalogue-formats'} <= set(selectores)


FICHA = (
    '<html lang="es"><head><title>Un libro · Ana</title></head><body><header>menú</header><main><h1>Un libro</h1>'
    '<p class="catalogue-author"><a href="/a/">Ana</a></p><ul class="catalogue-tags"><li>Poesía</li></ul>'
    '<div class="catalogue-synopsis" data-x><p>De un faro.</p></div><section class="catalogue-formats">9 €</section>'
    '<section class="catalogue-related">Otro libro</section><section class="bk-caja catalogue-edition-data">'
    '<dl><div><dt>ISBN</dt><dd>9788400000000</dd></div></dl></section></main></body></html>'
)


def test_de_la_ficha_solo_se_indexa_lo_que_la_identifica():
    reducida = cargar('build-pagefind-index').documento_minimo(FICHA)
    for propio in ('<title>Un libro · Ana</title>', '<h1>Un libro</h1>', 'Ana', 'Poesía', 'De un faro.', '9788400000000'):
        assert propio in reducida
    for ajeno in ('menú', '9 €', 'Otro libro'):
        assert ajeno not in reducida


def test_una_pagina_que_no_parece_ficha_se_indexa_entera():
    pagina = '<html><head><title>x</title></head><body><p>sin encabezado</p></body></html>'
    assert cargar('build-pagefind-index').documento_minimo(pagina) is pagina


def test_de_un_listado_solo_se_indexa_su_encabezado_y_descripcion():
    indice = cargar('build-pagefind-index')
    pagina = ('<html><head><title>Ana: libros</title><meta name="description" content="Libros de Ana."></head>'
              '<body><main><h1>Ana</h1><ul><li>Un libro ajeno</li></ul></main></body></html>')
    reducida = indice.documento_listado(pagina)
    assert 'Ana: libros' in reducida and '<h1>Ana</h1>' in reducida and 'Libros de Ana.' in reducida
    assert 'ajeno' not in reducida
    sin_descripcion = pagina.replace('name="description"', 'name="otra"')
    assert indice.documento_listado(sin_descripcion) is sin_descripcion


def test_el_generador_sigue_usando_las_clases_que_lee_el_indexador():
    generador = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
    for clase in ('catalogue-author', 'catalogue-tags', 'catalogue-synopsis', 'catalogue-edition-data', 'catalogue-grid'):
        assert clase in generador, clase


def test_el_manifiesto_del_buscador_no_se_publica():
    dist = cargar('build-public-dist')
    assert dist.forbidden_reason('pagefind/eligible-manifest.json')
    assert dist.forbidden_reason('pagefind/pagefind.js') is None
