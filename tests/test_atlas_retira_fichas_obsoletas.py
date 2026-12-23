"""build-atlas-literario: una ficha retirada no sigue servida en su URL (Codex P2, #2575)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('atlas_builder_retira', ROOT / 'scripts' / 'build-atlas-literario.py')
atlas = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = atlas
_spec.loader.exec_module(atlas)


def datos(status: str, slug: str = 'biblioteca-joanina-coimbra') -> dict:
    publicado = status == 'published'
    return {'updated': '2026-08-22', 'items': [{
        'status': status, 'slug': slug, 'title': 'Biblioteca Joanina', 'category': 'bibliotecas',
        'summary': 'Resumen', 'country': 'Portugal', 'relationship': 'library', 'query_intent': [],
        'source_urls': ['https://visit.uc.pt/'], 'verified_date': '2026-08-20' if publicado else '',
        'image': {'src': '/a.webp', 'alt': 'Interior', 'credit': 'A', 'license': 'CC BY-SA',
                  'source_url': 'https://example.com/a'} if publicado else {}}]}


CATS = {'bibliotecas': 'Bibliotecas'}


def test_despublicar_o_renombrar_quita_la_ficha_vieja_y_respeta_lo_ajeno(tmp_path):
    out = tmp_path / 'atlas'
    assert atlas.build(datos('published'), CATS, out) == 1
    assert (out / 'biblioteca-joanina-coimbra' / 'index.html').is_file()
    # Lo que no generó el builder no se toca, aunque su carpeta parezca un slug.
    (out / 'ajena').mkdir()
    (out / 'ajena' / 'index.html').write_text('<!doctype html><p>otra cosa</p>', encoding='utf-8')
    (out / 'notas.txt').write_text('x', encoding='utf-8')

    assert atlas.build(datos('published', slug='joanina'), CATS, out) == 1
    assert not (out / 'biblioteca-joanina-coimbra').exists()
    assert (out / 'joanina' / 'index.html').is_file()

    assert atlas.build(datos('planned', slug='joanina'), CATS, out) == 0
    assert not (out / 'joanina').exists()
    assert (out / 'ajena' / 'index.html').is_file() and (out / 'notas.txt').is_file()
    assert (out / 'index.html').is_file() and (out / 'atlas-literario-public.json').is_file()
