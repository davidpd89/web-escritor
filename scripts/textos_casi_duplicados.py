"""Detector de textos casi duplicados (shingles de palabras + Jaccard) en sinopsis y bloques propios.

Informativo: lista parejas de fichas cuyo texto comparte demasiado y nunca tumba nada salvo con --estricto.
Sirve para medir el objetivo «contenido propio y sin duplicado» antes de generar textos en masa.

Fuentes (todas locales, sin red):
  sinopsis  data/reading-catalogue/libros/*.json  -> sinopsis_completa (o sinopsis_breve)
  bloques   data/reading-texts/*.json             -> un grupo por modulo (para_quien, que_formato_elegir...)

Uso: python scripts/textos_casi_duplicados.py [--umbral 0.5] [--k 5] [--json salida.json] [--estricto]
"""
import argparse
import glob
import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def shingles(texto, k=5):
    """Conjunto de k-gramas de palabras (minusculas, sin signos). Un texto mas corto que k da un solo shingle."""
    palabras = re.findall(r'\w+', str(texto or '').lower())
    if not palabras:
        return set()
    return {' '.join(palabras[i:i + k]) for i in range(max(1, len(palabras) - k + 1))}


def parejas_parecidas(items, umbral=0.5, k=5):
    """items: iterable de (id, texto). Devuelve ([(a, b, jaccard)], textos_comparados). Indice invertido: sin O(n^2)."""
    conj = {i: shingles(t, k) for i, t in items}
    conj = {i: s for i, s in conj.items() if s}
    indice = defaultdict(list)
    salida = []
    for i, s in conj.items():
        comunes = Counter()
        for h in s:
            for j in indice[h]:
                comunes[j] += 1
        for j, c in comunes.items():
            union = len(s) + len(conj[j]) - c
            if union and c / union >= umbral:
                salida.append((j, i, round(c / union, 3)))
        for h in s:
            indice[h].append(i)
    return sorted(salida, key=lambda p: -p[2]), len(conj)


def cargar_sinopsis(raiz=ROOT):
    items = []
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-catalogue/libros/*.json'))):
        for b in json.loads(Path(f).read_text(encoding='utf-8')):
            if b.get('estado') == 'publicado':
                texto = b.get('sinopsis_completa') or b.get('sinopsis_breve') or ''
                if texto:
                    items.append((b['id'], texto))
    return items


def cargar_bloques(raiz=ROOT):
    grupos = defaultdict(list)
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-texts/*.json'))):
        d = json.loads(Path(f).read_text(encoding='utf-8'))
        for b in d.get('bloques', []):
            grupos[b.get('modulo', '?')].append((d['id'], b.get('texto', '')))
    return grupos


def _acotar(ruta, *bases):
    """Ruta de argv dentro de una base permitida (Sonar S8707: ruta de argv sin acotar)."""
    real = Path(ruta).resolve()
    if any(real.is_relative_to(Path(b).resolve()) for b in bases):
        return real
    raise SystemExit(f'textos_casi_duplicados: {ruta} fuera del repo y del directorio temporal')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--umbral', type=float, default=0.5)
    ap.add_argument('--k', type=int, default=5)
    ap.add_argument('--json')
    ap.add_argument('--estricto', action='store_true')
    a = ap.parse_args(argv)
    informe, total = {}, 0
    fuentes = [('sinopsis', cargar_sinopsis())] + sorted(cargar_bloques().items())
    for nombre, items in fuentes:
        pares, n = parejas_parecidas(items, a.umbral, a.k)
        fichas = {x for p in pares for x in p[:2]}
        informe[nombre] = {'textos': n, 'parejas': len(pares), 'fichas_implicadas': len(fichas), 'top': pares[:20]}
        total += len(pares)
        print(f'{nombre}: {n} textos, {len(pares)} parejas >= {a.umbral}, {len(fichas)} fichas implicadas')
    if a.json:
        _acotar(a.json, ROOT, tempfile.gettempdir()).write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding='utf-8')
    return 1 if (a.estricto and total) else 0


if __name__ == '__main__':
    sys.exit(main())
