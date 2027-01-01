"""Sellos visibles con nombre o grupo de mala forma: genérico, razón social, dominio, cifra suelta o rótulo que repite
el nombre (27/12). Solo lee datos; «visible» es `portada_provisional.en_la_web`.

Cuenta los sellos con ficha (data/reading-publishers.json) y, aparte, los nombres sin ficha que salen en texto.

Uso: python scripts/auditar_nombres_sello.py [--raiz .] [--json salida.json]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import portada_provisional  # noqa: E402
import reading_autopublicado  # noqa: E402
from reading_catalogue_publishers import LEGAL_FORM, publisher_key  # noqa: E402

DOMINIO = re.compile(r'(?:^\s*www\.)|(?:\w\.(?:com|es|net|org|eu|cat|info)\b)', re.I)
CIFRA_SUELTA = re.compile(r'(?:[^\W\d_]{2}|\.)0$')  # «Bernal0», «S.A.0»: el registro pega un cero
ROTULO = re.compile(r'^mi\s?editorial\b|normativa de seguridad|seguridad (?:del|de) producto|contacta con|'
                    r'(?:experiencia|atenci[oó]n|servicio) (?:del|al) cliente', re.I)


def motivos(nombre, campo):
    found = []
    if not nombre:
        return found
    if not publisher_key(nombre):
        found.append(f'{campo}: genérico')
    if LEGAL_FORM.search(nombre):
        found.append(f'{campo}: razón social')
    if DOMINIO.search(nombre):
        found.append(f'{campo}: dominio')
    if CIFRA_SUELTA.search(nombre):
        found.append(f'{campo}: cifra suelta')
    if ROTULO.search(nombre):
        found.append(f'{campo}: rótulo')
    return found


def auditar(root):
    libros = [b for f in sorted((root / 'data/reading-catalogue/libros').glob('*.json'))
              for b in json.loads(f.read_text(encoding='utf-8'))]
    fichas = {p['slug']: p for p in json.loads((root / 'data/reading-publishers.json').read_text(encoding='utf-8'))['editoriales']}
    visibles = collections.defaultdict(list)
    for b in libros:
        if portada_provisional.en_la_web(b) and not reading_autopublicado.sin_sello(b):
            visibles[b.get('editorial_catalogo_slug') or b.get('editorial_slug') or 'texto:' + (b.get('editorial') or '')].append(b)
    con_ficha, sin_ficha = [], []
    for clave, bs in visibles.items():
        ficha = fichas.get(clave)
        if ficha:
            m = motivos(ficha['nombre'], 'nombre') + motivos(ficha['grupo'], 'grupo')
            if m:
                con_ficha.append({'slug': clave, 'nombre': ficha['nombre'], 'grupo': ficha['grupo'], 'libros': len(bs), 'motivos': m})
        elif clave.startswith('texto:'):
            m = motivos(clave[6:], 'nombre')
            if m:
                sin_ficha.append({'nombre': clave[6:], 'libros': len(bs), 'motivos': m,
                                  'isbn': [b.get('isbn13') for b in bs[:3]]})
    orden = lambda f: (-f['libros'], f.get('slug') or f['nombre'])  # noqa: E731
    return sorted(con_ficha, key=orden), sorted(sin_ficha, key=orden)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--raiz', type=Path, default=ROOT)
    parser.add_argument('--json', type=Path)
    args = parser.parse_args(argv)
    con_ficha, sin_ficha = auditar(args.raiz.resolve())
    for f in con_ficha:
        print(f"{f['libros']:4} | {f['nombre']} | {f['grupo']} | {', '.join(f['motivos'])}")
    print(f"Con ficha: {len(con_ficha)} sellos, {sum(f['libros'] for f in con_ficha)} libros visibles")
    print(f"Sin ficha (nombre en texto): {len(sin_ficha)} nombres, {sum(f['libros'] for f in sin_ficha)} libros visibles")
    if args.json:
        args.json.write_text(json.dumps({'con_ficha': con_ficha, 'sin_ficha': sin_ficha}, ensure_ascii=False, indent=1),
                             encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
