#!/usr/bin/env python3
"""Tumba la PR que hace desaparecer en masa libros publicados del catálogo (03/12).

Medido sobre 25 cargas: lo normal es perder 0 libros publicados por commit (1 como mucho). Una PR que borra cientos
de fichas (un filtro roto, un JSON truncado, un merge mal resuelto) pasaba igual si los tests seguían en verde, y el
despliegue quitaba esas páginas de la web.

Dos clases, y solo una bloquea (David, 03/12: un umbral mal pensado acaba parando una carga legítima):
- desaparecidos: el id publicado en la base ya no está en el catálogo y ningún libro de la PR tiene su isbn13
  (un renombrado de id conserva el isbn13 y no cuenta; el 03/12 los 17.290 publicados lo tenían). Es pérdida de
  datos y en el flujo normal no ocurre (las retiradas pasan a borrador): bloquea por encima de
  max(MAX_GONE, GONE_SHARE·publicados), un tope que crece con el catálogo.
- pasados a borrador: siguen en el catálogo y se recuperan sin perder nada, y la cuarentena ya retira como mucho
  el 1 % por lote con su propio tope. Por eso solo **avisa** (anotación y resumen), nunca tumba la carga.

Lee las dos formas del catálogo: el fichero único y la carpeta troceada de #1702 (si conviven, manda el fichero,
como en reading_catalogue_store). Si la base tiene catálogo y la PR ninguno, es una pérdida total y no un «nada que
comparar».

Una retirada masiva intencionada se autoriza con la etiqueta `retirada-masiva` en la PR; como la puerta no escucha `labeled`
(cualquier etiqueta relanzaría la batería), después hay que editar el título o la descripción."""
import glob
import json
import math
import os
import subprocess
import sys

CATALOGUE = 'data/reading-catalogue.json'
SHARDS = 'data/reading-catalogue/libros'  # forma troceada (#1702): cada trozo es una lista de libros
MAX_GONE = 25
GONE_SHARE = 0.005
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


def restore(base, head):
    """Devuelve a `head` (en el sitio) los libros publicados en la base que han desaparecido; lista de ids devueltos.

    Invariante de conservación (03/12, «conservar, no bloquear»): la carga nocturna llama a esto antes de la
    cuarentena, así que un fallo de la ingesta que pierde libros publicados no los quita de la web ni tumba la carga:
    vuelven tal como estaban publicados y se avisa. La puerta de abajo solo para lo que no pasa por la carga (una PR
    hecha a mano). Una retirada legítima no se pierde: la cuarentena y los vetados retiran pasando a borrador."""
    gone = shrink(base, head)[0]
    before = published(base)
    head.setdefault('libros', []).extend(json.loads(json.dumps(before[i])) for i in gone)
    return gone


def evaluate(base, head, labels=()):
    """(errores que tumban la PR, avisos que no). Con la etiqueta no hay errores."""
    gone, drafted, total = shrink(base, head)
    errors, warnings = [], []
    gone_cap = max(MAX_GONE, math.ceil(total * GONE_SHARE))
    if len(gone) > gone_cap and LABEL not in labels:
        errors.append(f'{len(gone)} libros publicados desaparecen del catálogo (tope {gone_cap}): {", ".join(gone[:20])}…')
    cap = max(MAX_DRAFTED, math.ceil(total * DRAFTED_SHARE))
    if len(drafted) > cap:
        warnings.append(f'{len(drafted)} libros publicados pasan a borrador (aviso desde {cap}; recuperables, no bloquea): '
                        f'{", ".join(drafted[:20])}…')
    return errors, warnings


def verdict(base, head, labels=()):
    """Lista de motivos para tumbar la PR (vacía = pasa)."""
    return evaluate(base, head, labels)[0]


def _books(raw):
    data = json.loads(raw)
    return data.get('libros', []) if isinstance(data, dict) else data


def tree_catalogue():
    """Catálogo de la PR en disco, en cualquiera de las dos formas; None si no hay ninguna."""
    if os.path.isfile(CATALOGUE):
        with open(CATALOGUE, encoding='utf-8') as fh:
            return {'libros': _books(fh.read())}
    shards = sorted(glob.glob(os.path.join(SHARDS, '*.json')))
    if shards:
        books = []
        for path in shards:
            with open(path, encoding='utf-8') as fh:
                books += _books(fh.read())
        return {'libros': books}
    return None


def _git(*args):
    r = subprocess.run(['git', *args], capture_output=True, check=False)
    return r.stdout.decode('utf-8') if r.returncode == 0 else None


def base_catalogue(sha):
    """Catálogo de la base, en cualquiera de las dos formas; None si no hay ninguna."""
    raw = _git('show', f'{sha}:{CATALOGUE}')
    if raw is not None:
        return {'libros': _books(raw)}
    names = [n for n in (_git('ls-tree', '-z', '--name-only', f'{sha}', f'{SHARDS}/') or '').split('\0') if n]
    if not names:
        return None
    books = []
    for name in sorted(n for n in names if n.endswith('.json')):
        books += _books(_git('show', f'{sha}:{name}') or '[]')
    return {'libros': books}


def main():
    sha = os.environ.get('BASE_SHA', '').strip()
    if not sha:
        print('Sin BASE_SHA: nada que comparar.')
        return 0
    base = base_catalogue(sha)
    if base is None:
        print('La base no tiene catálogo: nada que comparar.')
        return 0
    head = tree_catalogue()
    if head is None:
        print('::warning::La PR no tiene catálogo en ninguna de sus dos formas: se cuenta como pérdida total.')
        head = {'libros': []}
    labels = [l.strip() for l in os.environ.get('PR_LABELS', '').split(',') if l.strip()]
    gone, drafted, total = shrink(base, head)
    print(f'Publicados en la base: {total}; desaparecen: {len(gone)}; pasan a borrador: {len(drafted)}.')
    errors, warnings = evaluate(base, head, labels)
    for w in warnings:
        print(f'::warning::{w}')
    for e in errors:
        print(f'::error::{e} Si es intencionado, añade la etiqueta «{LABEL}» y edita el título o la descripción de la PR para relanzar la puerta (relanzar el job reutiliza las etiquetas viejas).')
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary and (errors or warnings):
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write('## Desaparición de libros publicados\n\n' + ''.join(f'- {m}\n' for m in errors + warnings))
    return 1 if errors else 0

if __name__ == '__main__':
    sys.exit(main())
