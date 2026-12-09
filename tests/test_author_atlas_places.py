"""Enlace inverso ficha de autor -> Atlas literario (build-reading-catalogue.author_atlas_places)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = 'build_reading_catalogue_atlas_test'
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / 'build-reading-catalogue.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_autor_con_lugares_enlaza_al_atlas():
    html = _load().author_atlas_places({'nombre': 'Franz Kafka'})
    assert 'Lugares vinculados a Franz Kafka' in html
    assert 'href="/atlas-literario/praga/"' in html
    assert html.count('<li>') >= 2


def test_autor_sin_lugares_no_deja_seccion_vacia():
    assert _load().author_atlas_places({'nombre': 'Autor Que No Existe'}) == ''


def test_escapa_y_es_determinista():
    module = _load()
    first = module.author_atlas_places({'nombre': 'James Joyce'})
    assert first == module.author_atlas_places({'nombre': 'James Joyce'})
    assert "Davy Byrne&#x27;s" in first
    assert "Byrne's" not in first


def test_simetria_con_el_atlas():
    module = _load()
    atlas_module, atlas = module._atlas()
    for author in atlas.authors.values() if isinstance(atlas.authors, dict) else atlas.authors:
        name = author['name'] if isinstance(author, dict) else author.name
        places = atlas_module.places_for_author(atlas, name)
        html = module.author_atlas_places({'nombre': name})
        assert bool(places) == bool(html)
        for place in places:
            assert 'href="' + place['href'] + '"' in html
