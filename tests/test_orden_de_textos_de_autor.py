"""Con miles de autores sin texto, el carril escribe antes los que más se buscan: novedad, valoraciones y número de libros."""
import importlib.util
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('textos_de_autor_orden', ROOT / 'scripts/reading-author-texts.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_orden(monkeypatch, tmp_path):
    def libro(i, autor, fecha):
        return {'id': i, 'titulo': i, 'autores': [autor], 'fecha_publicacion': fecha, 'estado': 'publicado'}
    books = [libro('l1', 'Abel Antiguo', '2019-01-01'), libro('l2', 'Berta Muy Leída', '2019-01-01'), libro('l3', 'Zoe Novedad', '2026-12-01'),
             libro('l4', 'Carla Pronto', '2027-01-20'), libro('l5', 'Marca Sin Identificar', '2026-12-10')]
    authors = [{'nombre': n, 'slug': n.lower().replace(' ', '-'), **({} if 'Marca' in n else {'wikidata': 'Q1'})}
               for n in ('Abel Antiguo', 'Berta Muy Leída', 'Carla Pronto', 'Marca Sin Identificar', 'Zoe Novedad')]
    monkeypatch.setattr(m.catalogue, 'audit_ratings', lambda: {'l2': (4.5, 9000), 'l3': (4.5, 80)})
    orden = [a['nombre'] for a in m.pending({'libros': books}, books, authors, {}, tmp_path, date(2026, 12, 27))]
    assert orden == ['Zoe Novedad', 'Carla Pronto', 'Berta Muy Leída', 'Abel Antiguo', 'Marca Sin Identificar']


def test_novedad_con_biografia_de_su_editorial_no_espera_al_final(monkeypatch, tmp_path):
    books = [{'id': i, 'titulo': i, 'autores': [autor], 'fecha_publicacion': fecha, 'estado': 'publicado'} for i, autor, fecha in
             (('l1', 'Abel Antiguo', '2019-01-01'), ('l2', 'Leonardo Padura', '2026-12-01'), ('l3', 'Marca Sin Identificar', '2026-12-10'))]
    authors = [{'nombre': 'Abel Antiguo', 'slug': 'abel-antiguo', 'wikidata': 'Q1'}, {'nombre': 'Leonardo Padura', 'slug': 'leonardo-padura'},
               {'nombre': 'Marca Sin Identificar', 'slug': 'marca-sin-identificar'}]
    leidos = []
    monkeypatch.setattr(m, '_CON_BIOGRAFIA', {})
    monkeypatch.setattr(m, 'biografia_editorial', lambda a, mine: leidos.append(a['slug']) or ('Nació en La Habana' if 'padura' in a['slug'] else ''))
    monkeypatch.setattr(m.catalogue, 'audit_ratings', dict)
    for _ in range(2):
        orden = [a['nombre'] for a in m.pending({'libros': books}, books, authors, {}, tmp_path, date(2026, 12, 27))]
        assert orden == ['Leonardo Padura', 'Abel Antiguo', 'Marca Sin Identificar']
    assert sorted(leidos) == ['leonardo-padura', 'marca-sin-identificar']  # una vez cada uno


def test_a_igualdad_primero_la_novedad_mas_proxima(monkeypatch, tmp_path):
    fechas = {'Ana': '2026-10-05', 'Bea': '2026-12-24', 'Zoe': '2026-12-26'}
    books = [{'id': n, 'titulo': n, 'autores': [n + ' Ruiz'], 'fecha_publicacion': f, 'estado': 'publicado'} for n, f in fechas.items()]
    authors = [{'nombre': n + ' Ruiz', 'slug': n.lower() + '-ruiz', 'wikidata': 'Q1'} for n in fechas]
    monkeypatch.setattr(m.catalogue, 'audit_ratings', dict)
    orden = [a['slug'] for a in m.pending({'libros': books}, books, authors, {}, tmp_path, date(2026, 12, 27))]
    assert orden == ['bea-ruiz', 'zoe-ruiz', 'ana-ruiz']
