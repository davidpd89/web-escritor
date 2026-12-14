#!/usr/bin/env python3
"""Informe de formatos que la web puede estar perdiendo (Kindle y audiolibro), sin red.

Uso: python scripts/formatos_perdidos.py [--json] [--hoy AAAA-MM-DD] [--estricto]

Cuenta, con los datos del catálogo, los libros que Amazon aún no ha buscado con el método vigente o a los que les toca
volver a buscar, y la cobertura de Kindle y audiolibro por año de publicación. No demuestra que falte un formato (eso solo lo
dice Amazon: scripts/muestra_formatos_amazon.py); dice cuántos libros están pendientes de comprobar y por qué.
Con --estricto sale con código 1 si hay libros sin buscar pasados GRACIA_DIAS desde el cambio de método: el relleno no avanza.
"""
import argparse
import collections
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

# El relleno gasta el cupo de Amazon de cada noche (1-2 peticiones por libro): unos días para los ~24 000 libros sin Kindle o
# sin audiolibro. Pasado este plazo desde el cambio de método, un libro que aún espera el método nuevo indica que el relleno se atascó.
GRACIA_DIAS = 14


def report(books, today):
    """{conteos, cobertura por año, pendientes por motivo, ids de muestra}; today es una fecha."""
    now = datetime(today.year, today.month, today.day, 12, tzinfo=timezone.utc)
    published = [b for b in books if b.get('estado') == 'publicado' and m.isbn13(b.get('isbn13'))]
    reasons = collections.Counter()
    sample = collections.defaultdict(list)
    coverage = collections.defaultdict(lambda: {'libros': 0, 'ebook': 0, 'audiolibro': 0})
    for b in published:
        formats = {o['formato'] for o in b.get('formatos_compra', [])}
        year = str(b.get('fecha_publicacion') or '')[:4] or 'sin fecha'
        row = coverage[year]
        row['libros'] += 1
        row['ebook'] += 'ebook' in formats
        row['audiolibro'] += 'audiolibro' in formats
        why = m.discovery_reason(b, now)
        if why:
            reasons[why] += 1
            if len(sample[why]) < 5:
                sample[why].append(b['id'])
    return {
        'dia': today.isoformat(),
        'publicados': len(published),
        'con_ebook': sum(1 for b in published if any(o['formato'] == 'ebook' for o in b.get('formatos_compra', []))),
        'con_audiolibro': sum(1 for b in published if any(o['formato'] == 'audiolibro' for o in b.get('formatos_compra', []))),
        'pendientes_por_motivo': dict(reasons),
        'ejemplos': dict(sample),
        'cobertura_por_anio': {y: coverage[y] for y in sorted(coverage) if '2022' <= y <= '2027'},
        'relleno_dias_restantes_aprox': -(-reasons.get('metodo', 0) // (m.BACKFILL_BOOKS_PER_DAY // 2)),
    }


def stalled(info, today):
    """True si pasado el plazo desde el cambio de método aún quedan libros esperándolo."""
    return (today - m.DISCOVERY_METHOD_DAY).days > GRACIA_DIAS and info['pendientes_por_motivo'].get('metodo', 0) > 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--hoy')
    parser.add_argument('--estricto', action='store_true')
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.hoy) if args.hoy else date.today()
    info = report(catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros'], today)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"{info['dia']}: {info['publicados']} publicados; Kindle {info['con_ebook']}, audiolibro {info['con_audiolibro']}")
        print('Pendientes de buscar:', info['pendientes_por_motivo'] or 'ninguno',
              f"(relleno de método ≈ {info['relleno_dias_restantes_aprox']} días)")
        for year, row in info['cobertura_por_anio'].items():
            print(f"  {year}: {row['libros']} libros, Kindle {row['ebook']}, audiolibro {row['audiolibro']}")
    return 1 if args.estricto and stalled(info, today) else 0


if __name__ == '__main__':
    sys.exit(main())
