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
