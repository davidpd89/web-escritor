"""«También te puede interesar»: entre libros igual de parecidos, una novedad sin valoraciones no va siempre la última."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('constructor_novedades', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('fecha, suelo', [('2026-12-20', 3), ('2027-01-15', 3), ('2026-10-01', 2), ('2026-05-01', 0), ('2027-05-01', 0), ('', 0), (None, 0)])
def test_suelo_por_fecha(fecha, suelo):
    assert m.suelo_novedad({'fecha_publicacion': fecha}, '2026-12-27') == suelo


def test_la_novedad_adelanta_a_los_poco_leidos_y_no_al_superventas(monkeypatch):
    votos = {'viejo': (4.0, 12), 'superventas': (4.6, 25000), 'nuevo': (0, 0)}
    fechas = {'viejo': '2020-01-01', 'superventas': '2015-01-01', 'nuevo': '2026-12-20'}
    libros = [{'id': i, 'titulo': i, 'autores': [i], 'fecha_publicacion': fechas[i], 'fecha_actualizacion': '2026-12-27', 'estado': 'publicado'} for i in fechas]
    monkeypatch.setattr(m, 'audit_ratings', lambda: votos)
    monkeypatch.setattr(m, 'data_anchor', lambda books: '2026-12-27')
    monkeypatch.setattr(m.portada_provisional, 'en_la_web', lambda x: True)
    monkeypatch.setattr(m, 'CATEGORY_INDEX', None)
    pool = m.related_pool({'libros': libros, 'categorias': [], 'libro_categorias': []})
    orden = [libros[n]['id'] for n in sorted(range(3), key=lambda n: pool['ties'][n])]
    assert orden == ['superventas', 'nuevo', 'viejo']
