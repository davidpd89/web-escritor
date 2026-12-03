#!/usr/bin/env python3
"""Tumba la PR que hace desaparecer en masa libros publicados del catálogo (03/12).

Medido sobre 25 cargas: lo normal es perder 0 libros publicados por commit (1 como mucho). Una PR que borra cientos
de fichas (un filtro roto, un JSON truncado, un merge mal resuelto) pasaba igual si los tests seguían en verde, y el
despliegue quitaba esas páginas de la web.

Dos clases, con topes distintos:
- desaparecidos: el id publicado en la base ya no está en el catálogo y ningún libro de la PR tiene su isbn13
  (un renombrado de id conserva el isbn13 y no cuenta). Es pérdida de datos: tope MAX_GONE.
- pasados a borrador: siguen en el catálogo (recuperables). La cuarentena ya retira hasta el 1 % por lote con su
  propio tope, así que aquí solo se para lo que lo supera con holgura: max(MAX_DRAFTED, DRAFTED_SHARE·publicados).

Una retirada masiva intencionada se autoriza con la etiqueta `retirada-masiva` en la PR; como la puerta no escucha `labeled`
(cualquier etiqueta relanzaría la batería), después hay que editar el título o la descripción."""
import json
import math
import os
import subprocess
import sys

CATALOGUE = 'data/reading-catalogue.json'
MAX_GONE = 25
MAX_DRAFTED = 200
DRAFTED_SHARE = 0.02
LABEL = 'retirada-masiva'


def published(catalogue):
    return {b['id']: b for b in catalogue.get('libros', []) if b.get('estado') == 'publicado'}


def shrink(base, head):
    """(desaparecidos, pasados a borrador, publicados en la base): listas de ids."""
    before = published(base)
    present = {b['id']: b for b in head.get('libros', [])}
    by_isbn = {}
    for b in head.get('libros', []):
        if b.get('isbn13'):  # con el isbn repetido basta con que uno siga publicado
            by_isbn[b['isbn13']] = by_isbn.get(b['isbn13']) or b.get('estado') == 'publicado'
    gone, drafted = [], []
    for book_id, book in before.items():
        now = present.get(book_id)
        if now is None:
            if not book.get('isbn13') or book['isbn13'] not in by_isbn:
                gone.append(book_id)
            elif not by_isbn[book['isbn13']]:  # renombrado y retirado a la vez (Codex #1755)
                drafted.append(book_id)
        elif now.get('estado') != 'publicado':
            drafted.append(book_id)
    return sorted(gone), sorted(drafted), len(before)


def verdict(base, head, labels=()):
    """Lista de motivos para tumbar la PR (vacía = pasa)."""
    gone, drafted, total = shrink(base, head)
    if LABEL in labels:
        return []
    errors = []
    if len(gone) > MAX_GONE:
        errors.append(f'{len(gone)} libros publicados desaparecen del catálogo (tope {MAX_GONE}): {", ".join(gone[:20])}…')
    cap = max(MAX_DRAFTED, math.ceil(total * DRAFTED_SHARE))
    if len(drafted) > cap:
        errors.append(f'{len(drafted)} libros publicados pasan a borrador (tope {cap}): {", ".join(drafted[:20])}…')
    return errors


def base_catalogue(sha):
    r = subprocess.run(['git', 'show', f'{sha}:{CATALOGUE}'], capture_output=True)
    return json.loads(r.stdout.decode('utf-8')) if r.returncode == 0 else None


def main():
    sha = os.environ.get('BASE_SHA', '').strip()
    if not sha:
        print('Sin BASE_SHA: nada que comparar.')
        return 0
    base = base_catalogue(sha)
    if base is None or not os.path.exists(CATALOGUE):
        print('La base o la PR no tienen catálogo: nada que comparar.')
        return 0
    with open(CATALOGUE, encoding='utf-8') as fh:
        head = json.load(fh)
    labels = [l.strip() for l in os.environ.get('PR_LABELS', '').split(',') if l.strip()]
    gone, drafted, total = shrink(base, head)
    print(f'Publicados en la base: {total}; desaparecen: {len(gone)}; pasan a borrador: {len(drafted)}.')
    errors = verdict(base, head, labels)
    for e in errors:
        print(f'::error::{e} Si es intencionado, añade la etiqueta «{LABEL}» y edita el título o la descripción de la PR para relanzar la puerta (relanzar el job reutiliza las etiquetas viejas).')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
