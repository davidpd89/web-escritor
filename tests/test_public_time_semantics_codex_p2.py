"""check-public-time-semantics: hallazgos P2 de Codex (#2575 y #2547).

- dateModified con hora anterior a datePublished el mismo día ya no pasa (antes se recortaba a la fecha).
- Una fuente pública del registro que no está en el árbol es error (antes se saltaba en silencio y, sin materializar
  lo generado, la auditoría pasaba sin mirar ~32 000 páginas).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / 'scripts/check-public-time-semantics.py'


def correr(tmp: Path, paginas: dict[str, str], registro: list[str]) -> subprocess.CompletedProcess:
    (tmp / 'scripts').mkdir(exist_ok=True)
    (tmp / 'data').mkdir(exist_ok=True)
    # Se fija el reloj sustituyendo la única línea `TODAY = ...` (sea date.today() o el día de Madrid).
    checker, n = re.subn(r'^TODAY = .*$', 'TODAY = date(2026, 10, 23)', CHECKER.read_text(encoding='utf-8'),
                         flags=re.M)
    assert n == 1
    (tmp / 'scripts/check-public-time-semantics.py').write_text(checker, encoding='utf-8')
    for nombre, html in paginas.items():
        (tmp / nombre).write_text(html, encoding='utf-8')
    (tmp / 'data/content-registry.json').write_text(json.dumps(
        {'defaults': {}, 'entries': [{'sourceFile': s, 'status': 'public'} for s in registro]}), encoding='utf-8')
    return subprocess.run([sys.executable, str(tmp / 'scripts/check-public-time-semantics.py')], cwd=tmp,
                          capture_output=True, text=True, check=False)


def articulo(publicado: str, modificado: str) -> str:
    datos = {'@context': 'https://schema.org', '@type': 'Article', 'datePublished': publicado,
             'dateModified': modificado}
    return f'<!doctype html><script type="application/ld+json">{json.dumps(datos)}</script>'


def test_modificacion_con_hora_anterior_a_la_publicacion_el_mismo_dia(tmp_path):
    r = correr(tmp_path, {'a.html': articulo('2026-06-10T19:00:00+02:00', '2026-06-10T18:00:00+02:00')}, ['a.html'])
    assert r.returncode == 1 and 'dateModified' in r.stdout and 'precedes datePublished' in r.stdout, r.stdout


def test_precision_reducida_que_se_solapa_sigue_siendo_ambigua(tmp_path):
    paginas = {'a.html': articulo('2026-06-10T19:00:00+02:00', '2026-06-10'),
               'b.html': articulo('2026-06-10T18:00:00+02:00', '2026-06-10T19:00:00+02:00')}
    r = correr(tmp_path, paginas, ['a.html', 'b.html'])
    assert r.returncode == 0, r.stdout


def test_fuente_publica_ausente_es_error(tmp_path):
    r = correr(tmp_path, {'a.html': articulo('2026-06-10', '2026-06-11')}, ['a.html', 'recomendaciones/x.html'])
    assert r.returncode == 1 and '1 public HTML source(s) missing' in r.stdout, r.stdout
    assert 'recomendaciones/x.html' in r.stdout


def test_el_catalogo_no_declara_paginas_de_perfil():
    """ProfilePage es para personas del propio sitio y exige hora: con solo fecha, las 2.778 páginas de actores, traductores…
    dejaron main en rojo (28/12). Las del catálogo son CollectionPage, como las de autor."""
    constructor = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
    assert 'ProfilePage' not in constructor
