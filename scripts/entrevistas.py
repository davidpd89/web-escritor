#!/usr/bin/env python3
"""Datos de las entrevistas (data/entrevistas/<slug>.json) para /recomendaciones/entrevistas/.

Formato: data/entrevistas/README.md. La página la pinta build-reading-catalogue.py con la plantilla del catálogo.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

BASE = '/recomendaciones/entrevistas/'
MAX_FRASE = 15
OFICIOS = ('Escritura', 'Traducción', 'Ilustración', 'Narración')
REQUIRED = ('slug', 'nombre', 'oficio', 'profesion', 'libro', 'frase', 'foto', 'fecha')


class InterviewError(ValueError):
    pass


def load(root: Path) -> list[dict]:
    """Entrevistas aprobadas, de la más reciente a la más antigua. Una mal formada para la generación."""
    out = []
    for path in sorted((root / 'data' / 'entrevistas').glob('*.json')):
        item = json.loads(path.read_text(encoding='utf-8'))
        missing = [k for k in REQUIRED if not str(item.get(k) or '').strip()]
        if missing:
            raise InterviewError(f'{path.name}: faltan {", ".join(missing)}')
        if item['slug'] != path.stem or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', item['slug']):
            raise InterviewError(f'{path.name}: el slug debe ser el nombre del fichero, en minúsculas y con guiones')
        if item['oficio'] not in OFICIOS:
            raise InterviewError(f'{path.name}: oficio debe ser uno de {", ".join(OFICIOS)}')
        if len(item['frase'].split()) > MAX_FRASE:
            raise InterviewError(f'{path.name}: la frase pasa de {MAX_FRASE} palabras')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', item['fecha']):
            raise InterviewError(f'{path.name}: fecha AAAA-MM-DD')
        if not item['foto'].startswith('/assets/entrevistas/') or not (root / item['foto'][1:]).is_file():
            raise InterviewError(f'{path.name}: la foto debe existir en assets/entrevistas/')
        if item.get('aprobada') is True:          # sin su permiso por escrito no se enseña
            out.append(item)
    return sorted(out, key=lambda x: (x['fecha'], x['slug']), reverse=True)
