"""Emociones del catálogo (D5): lo que comparten quien las calcula (scripts/reading-mood-verdicts.py) y quien las
publica (scripts/build-reading-catalogue.py).

La huella de un libro resume lo que se le preguntó a GPT (sinopsis, categorías, público y versiones del prompt y de
las reglas). data/reading-mood-verdicts.json guarda la de cada veredicto y en `meta` las versiones con que se
calculó: la web solo enseña la emoción de un libro si su huella actual coincide. Si la sinopsis o las categorías de
un libro cambian después, esa emoción deja de publicarse hasta la siguiente ejecución, en vez de quedar desfasada.
"""
from __future__ import annotations

import hashlib
import json
import re

MAX_SINOPSIS = 700
TIPOS_REALES = {'extracto_editorial', 'resumen_propio'}
PREFIJO = 'emocion-'   # valor de la faceta y de data-categories: no choca con los ids de categoría


def sinopsis(b: dict) -> str:
    """La sinopsis real tal como se le enseña a GPT ('' si el libro solo tiene la descripción de plantilla)."""
    if b.get('sinopsis_tipo') not in TIPOS_REALES:
        return ''
    t = b.get('sinopsis_completa') or b.get('sinopsis_breve') or ''
    return re.sub(r'\s+', ' ', t).strip()[:MAX_SINOPSIS]


def tiene_sinopsis(b: dict) -> bool:
    return bool(sinopsis(b))


def categorias_por_libro(data: dict) -> dict[str, set]:
    out: dict[str, set] = {}
    for r in data['libro_categorias']:
        out.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    return out


def publico(cats: set | None):
    """'i', 'j', 'a' o None si no hay ningún dato de público (sin categorías: nunca se da por adulto)."""
    if not cats:
        return None
    if 'infantil' in cats:
        return 'i'
    if 'juvenil' in cats or 'narrativa-juvenil' in cats:
        return 'j'
    return 'a'


def huella_con(b: dict, cats: set | None, version_prompt: str, version_reglas: str) -> str:
    """Lo que decide las emociones de un libro. Si cambia algo, sus lecturas dejan de valer."""
    campos = (sinopsis(b), sorted(cats or ()), publico(cats), version_prompt, version_reglas)
    return hashlib.sha256(json.dumps(campos, ensure_ascii=False).encode()).hexdigest()[:12]


def publicadas(data: dict, veredictos: dict | None, emociones: dict) -> dict[str, list[str]]:
    """{libro_id: [emoción, …]} que la web puede enseñar: emoción habilitada y conocida, y huella vigente."""
    if not veredictos:
        return {}
    meta = veredictos.get('meta') or {}
    vp, vr = meta.get('prompt'), meta.get('reglas_v')
    validas = set(meta.get('habilitadas') or ()) & set(emociones)
    if not (vp and vr and validas):
        return {}
    cats = categorias_por_libro(data)
    out = {}
    for b in data['libros']:
        v = (veredictos.get('libros') or {}).get(b['id'])
        if not v or v.get('h') != huella_con(b, cats.get(b['id']), vp, vr):
            continue
        moods = [m for m in v.get('moods') or () if m in validas]
        if publico(cats.get(b['id'])) != 'a' and 'miedo' in moods:
            moods.remove('miedo')
        if moods:
            out[b['id']] = moods
    return out
