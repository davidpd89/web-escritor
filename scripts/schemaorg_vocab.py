#!/usr/bin/env python3
"""Vocabulario de schema.org en copia compacta (23/12/2026).

`data/schemaorg-vocab.json` guarda, del vocabulario oficial (https://schema.org/version/latest/schemaorg-current-https.jsonld):
  - `tipos`: clase -> superclases directas (incluye tipos de datos y enumeraciones),
  - `propiedades`: propiedad -> clases de `domainIncludes`,
  - `miembros`: miembros de enumeraciones (InStock, Hardcover, EBook...).
Así el contrato `tests/test-published-jsonld-integrity.py` valida tipos y propiedades sin red.

Regenerar (al cambiar de versión de schema.org):
    curl -o /tmp/vocab.jsonld https://schema.org/version/latest/schemaorg-current-https.jsonld
    python scripts/schemaorg_vocab.py --actualizar /tmp/vocab.jsonld
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / 'data' / 'schemaorg-vocab.json'


def _ids(value) -> list[str]:
    items = value if isinstance(value, list) else [value] if value else []
    return [x['@id'].split(':', 1)[1] for x in items if isinstance(x, dict) and str(x.get('@id', '')).startswith('schema:')]


def compactar(vocab: dict) -> dict:
    tipos, props, miembros = {}, {}, set()
    for node in vocab.get('@graph', []):
        nid = str(node.get('@id', ''))
        if not nid.startswith('schema:'):
            continue
        name = nid.split(':', 1)[1]
        types = node.get('@type')
        types = types if isinstance(types, list) else [types]
        if 'rdfs:Class' in types:
            tipos[name] = sorted(_ids(node.get('rdfs:subClassOf')))
        elif 'rdf:Property' in types:
            props[name] = sorted(_ids(node.get('schema:domainIncludes')))
        elif any(str(t).startswith('schema:') for t in types):
            miembros.add(name)
    return {'fuente': 'https://schema.org/version/latest/schemaorg-current-https.jsonld',
            'tipos': dict(sorted(tipos.items())), 'propiedades': dict(sorted(props.items())), 'miembros': sorted(miembros)}


@lru_cache(maxsize=1)
def cargar() -> dict:
    return json.loads(SNAPSHOT.read_text(encoding='utf-8'))


def ancestros(tipo: str) -> set[str]:
    tipos = cargar()['tipos']
    vistos, pila = set(), [tipo]
    while pila:
        t = pila.pop()
        if t in vistos:
            continue
        vistos.add(t)
        pila.extend(tipos.get(t, []))
    return vistos


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != '--actualizar':
        print(__doc__)
        return 2
    vocab = json.loads(Path(argv[2]).read_text(encoding='utf-8'))
    data = compactar(vocab)
    SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f"{SNAPSHOT.relative_to(ROOT)}: {len(data['tipos'])} tipos, {len(data['propiedades'])} propiedades, {len(data['miembros'])} miembros")
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
