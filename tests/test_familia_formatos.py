"""Dos ediciones que Amazon reúne en una ficha enseñan los mismos formatos con precio."""
import copy
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_amazon_market import completar_familia  # noqa: E402


def oferta(formato, asin, precio=None, dia='2026-12-27'):
    return {'formato': formato, 'url': f'https://www.amazon.es/dp/{asin}?tag=x-21', 'fuente_url': f'https://www.amazon.es/dp/{asin}',
            'fecha_verificacion': dia, **({'precio_centimos': precio} if precio else {})}


def libro(isbn, *ofertas, **k):
    return {'id': 'isbn-' + isbn, 'isbn13': isbn, 'estado': 'publicado', 'idioma': 'es', 'formatos_compra': list(ofertas), **k}


BOLSILLO = libro('9788466391177', oferta('tapa-dura', '8401036623', 2175), oferta('bolsillo', '8466391177', 1135),
                 oferta('ebook', 'B0G2T3FCD8', 949), oferta('audiolibro', 'B0GCP44VNN'))
DURA = libro('9788401036620', oferta('tapa-dura', '8401036623', 2175))


def formatos(b):
    return [o['formato'] for o in b['formatos_compra']]


def test_la_otra_edicion_recibe_los_formatos_con_precio():
    b, d = copy.deepcopy([BOLSILLO, DURA])
    assert completar_familia([b, d]) == 2
    assert set(formatos(d)) == {'tapa-dura', 'bolsillo', 'ebook'}  # el audiolibro sin precio no se copia
    assert completar_familia([b, d]) == 0


def test_la_revision_de_precios_sube_con_el_precio_copiado():
    # 28/12: seis libros con la revisión del 26 recibieron ofertas del 27 y main se quedó rojo en la cronología.
    from datetime import date
    from reparar_en_origen import precio_incumple
    b, d = copy.deepcopy([BOLSILLO, DURA])
    d['precios_amazon_revision'] = '2026-12-26'
    assert completar_familia([b, d]) == 2
    assert d['precios_amazon_revision'] == '2026-12-27'
    assert all(precio_incumple(d, o, date(2026, 12, 28)) is None for o in d['formatos_compra'])


def test_no_se_mezclan_idiomas_ni_ajenos_ni_borradores():
    for cambio in ({'idioma': 'ca'}, {'estado': 'borrador'}, {'asin_ajenos': ['B0G2T3FCD8', '8466391177']},
                   {'formatos_solo_terceros': {'formatos': ['ebook', 'bolsillo']}}):
        b, d = copy.deepcopy([BOLSILLO, DURA])
        d.update(cambio)
        assert completar_familia([b, d]) == 0, cambio


def test_ni_precios_disparatados_ni_la_misma_edicion_con_otro_nombre():
    b, d = copy.deepcopy([BOLSILLO, DURA])
    b['formatos_compra'] = [oferta('tapa-dura', '8401036623', 2175), oferta('tapa-blanda', '8437010000', 31800), oferta('bolsillo', '8401036623', 2175)]
    assert completar_familia([b, d]) == 0


def test_mismo_titulo_sin_ficha_comun_no_es_familia():
    otra = libro('9788408253006', oferta('tapa-dura', '8408253000', 1900))
    b = copy.deepcopy(BOLSILLO)
    assert completar_familia([b, otra]) == 0


def test_la_ficha_no_repite_la_tapa_sin_precio():
    raiz = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('builder_familia', raiz / 'scripts/build-reading-catalogue.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    b = {**copy.deepcopy(BOLSILLO), 'titulo': 'El palacio del agua', 'autores': ['Laura Portas'], 'formato_edicion': 'tapa-blanda',
         'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788466391177&tag=x-21'}
    caja = m.format_box(b, trial=False)
    assert 'Ver precio' not in caja.replace('Audiolibro</span> <strong>Ver precio', '') and '11,35' in caja
    solo = {**b, 'formatos_compra': []}
    assert 'Tapa blanda' in m.format_box(solo, trial=False)


def test_el_libro_no_se_queda_con_una_revision_anterior_al_precio_que_recibe():
    b, d = copy.deepcopy([BOLSILLO, DURA])
    d['precios_amazon_revision'] = '2026-12-20'
    completar_familia([b, d])
    assert d['precios_amazon_revision'] == '2026-12-27'
    assert 'precios_amazon_revision' not in b
    d['precios_amazon_revision'] = '2026-12-20'  # ya guardado mal: sin formatos nuevos que añadir también se cura
    assert completar_familia([b, d]) == 0
    assert d['precios_amazon_revision'] == '2026-12-27'


def test_el_reparador_sube_la_revision_en_vez_de_bajar_la_fecha_del_precio():
    import reparar_en_origen
    from datetime import date
    d = copy.deepcopy(DURA)
    d['precios_amazon_revision'] = '2026-12-20'
    fechas = [o['fecha_verificacion'] for o in d['formatos_compra']]
    assert reparar_en_origen.repara_precios(d, None, date(2026, 12, 28))
    assert [o['fecha_verificacion'] for o in d['formatos_compra']] == fechas and d['precios_amazon_revision'] == max(fechas)
    assert reparar_en_origen.detecta_precios(d, date(2026, 12, 28)) is None


def test_una_fecha_nula_no_para_el_lote():
    from reading_amazon_market import revision_al_dia
    d = copy.deepcopy(DURA)
    d['precios_amazon_revision'] = '2026-12-20'
    d['formatos_compra'].append({**d['formatos_compra'][0], 'fecha_verificacion': None})
    assert revision_al_dia([d]) == 1 and d['precios_amazon_revision'] == '2026-12-27'
