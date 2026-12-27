"""Un lanzamiento que Amazon retrasa o adelanta se corrige; la fecha de otra edición, nunca."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('auditoria_fechas', ROOT / 'scripts/reading-amazon-audit.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ISBN = '9788466391177'


@pytest.mark.parametrize('antes, ahora, isbn, cambia', [
    ('2026-12-27', '2027-01-14', ISBN, True),    # se retrasa («El palacio del agua», bolsillo)
    ('2027-02-18', '2027-02-11', ISBN, True),    # se adelanta
    ('2026-12-27', '2025-01-09', ISBN, False),   # salto de casi dos años: otra edición u otro dato
    ('2026-12-27', '2027-01-14', '9788401036620', False),  # la ficha leída es la de tapa dura
    ('2026-12-27', '2027-01-14', None, False),
    ('2020-03-01', '2020-04-01', ISBN, False),   # antiguo: no se toca
    ('2026-12-27', '2026-12-27', ISBN, False),
    ('2026-12-27', 'enero', ISBN, False),
])
def test_solo_la_misma_edicion_y_por_poco(antes, ahora, isbn, cambia):
    book = {'id': 'isbn-' + ISBN, 'isbn13': ISBN, 'titulo': 'El palacio del agua', 'fecha_publicacion': antes, 'anio_publicacion': int(antes[:4])}
    record = {'estado': 'ok', 'asin': '8466391177', 'fecha': '2026-12-26', 'ficha': {'fecha_publicacion': ahora, **({'isbn13': isbn} if isbn else {})}}
    puestos = m.apply_ficha(book, record, {})
    assert ('fecha_movida' in puestos) is cambia
    assert book['fecha_publicacion'] == (ahora if cambia else antes)
    assert book['anio_publicacion'] == int(book['fecha_publicacion'][:4])


@pytest.mark.parametrize('fecha, isbn, esperadas', [('2027-01-13', ISBN, 624), ('2019-01-13', ISBN, 512), ('2027-01-13', '9788401036620', 512)])
def test_las_paginas_anunciadas_se_ponen_al_dia(fecha, isbn, esperadas):
    book = {'id': 'x', 'isbn13': ISBN, 'titulo': 'Uno', 'fecha_publicacion': fecha, 'numero_paginas': 512}
    m.apply_ficha(book, {'estado': 'ok', 'asin': '8466391177', 'fecha': '2026-12-26', 'ficha': {'paginas': 624, 'isbn13': isbn}}, {})
    assert book['numero_paginas'] == esperadas
