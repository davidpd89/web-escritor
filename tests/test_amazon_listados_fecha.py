"""Un lanzamiento que Amazon mueve llega por el listado, sin reabrir la ficha (02/01/2027)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_listados_aplicar as aplicar  # noqa: E402
from reading_amazon_market import isbn10  # noqa: E402

ISBN = '9788427248424'
LIBRO = {'id': 'x', 'isbn13': ISBN}


def fila(asin=None, fecha='2027-02-14', visto='2027-01-02'):
    return {'asin': asin or isbn10(ISBN), 'visto': visto, 'fecha': fecha, 'formato': 'Tapa blanda', 'precio_centimos': 1990,
            'fecha_propia': 1}


def ficha(isbn=ISBN):
    return {'x': {'estado': 'ok', 'asin': isbn10(ISBN), 'fecha': '2026-12-20T00:00:00',
                  'ficha': {'isbn13': isbn, 'fecha_publicacion': '2027-01-14'}}}


def leida(fichas, f):
    return aplicar.combinar(fichas, {ISBN: f}, [LIBRO])['x']['ficha']


def test_el_listado_mas_reciente_mueve_la_fecha():
    assert leida(ficha(), fila())['fecha_publicacion'] == '2027-02-14'
    assert leida({}, fila())['fecha_publicacion'] == '2027-02-14'


def test_otro_formato_otra_edicion_o_una_tarjeta_vieja_no_la_tocan():
    assert leida(ficha(), fila(asin='B0ABCDEFGH'))['fecha_publicacion'] == '2027-01-14'
    assert leida(ficha('9788400000004'), fila())['fecha_publicacion'] == '2027-01-14'
    assert leida(ficha(), fila(visto='2026-12-01'))['fecha_publicacion'] == '2027-01-14'


def test_sin_marca_de_fecha_propia_o_de_relleno_no_se_toca():
    sin_marca = {k: v for k, v in fila().items() if k != 'fecha_propia'}
    assert leida(ficha(), sin_marca)['fecha_publicacion'] == '2027-01-14'
    assert leida(ficha(), fila(fecha='1900-01-01'))['fecha_publicacion'] == '2027-01-14'


def test_la_tarjeta_kindle_no_presta_su_fecha_al_papel():
    import amazon_listados
    tarjeta = {'asin': 'B0ABCDEFGH', 'titulo': 'Libro', 'fecha': '2027-03-01',
               'formatos': [{'asin': isbn10(ISBN), 'nombre': 'Tapa blanda'}]}
    filas = amazon_listados.libros({'tarjetas': [tarjeta]}, '1', '2027-01-02')
    assert filas[0] and not any(f.get('fecha_propia') for f in filas[0].values())
