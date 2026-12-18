"""Piloto «Esta edición en datos»: el filtro por prefijo elige exactamente los mismos bloques que comparar con todos.

17/12: `pilot_blocks` comparaba cada bloque con todos los elegidos que compartían algún shingle (las frases fijas del
bloque las comparten casi todos: ~105 s del build). Este test fija la equivalencia con el algoritmo de antes sobre
bloques sintéticos con mucha frase común, casi duplicados y Jaccard justo en el umbral.
"""
import importlib.util
import random
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_pilot', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def exhaustivo(data, block):
    """El algoritmo anterior al 17/12, tal cual."""
    pool = [x for x in data['libros'] if x['estado'] == 'publicado' and x['id'] not in builder.OWN_TEXTS]
    pool.sort(key=lambda x: (len(x.get('sinopsis_completa') or x.get('descripcion_breve') or ''), x['id']))
    chosen, index, sizes = {}, {}, {}
    for x in pool:
        if len(chosen) >= builder.PILOT_LIMIT:
            break
        html = block(data, x, _pilot=True)
        if not html:
            continue
        sh = builder._shingles5(html)
        common = {}
        for h in sh:
            for j in index.get(h, ()):
                common[j] = common.get(j, 0) + 1
        if any(c / (len(sh) + sizes[j] - c) >= builder.PILOT_DUP_MAX for j, c in common.items()):
            continue
        chosen[x['id']] = html
        sizes[x['id']] = len(sh)
        for h in sh:
            index.setdefault(h, []).append(x['id'])
    return chosen


def catalogo(semilla, n=400):
    rnd = random.Random(semilla)
    fijas = ['esta edición en datos', 'formato tapa blanda', 'publicada el 3 de mayo de 2020', 'si te gusta',
             'compara con', 'también se publica en', 'orden de lectura es el libro']
    vocab = [f'w{i}' for i in range(60)]
    libros, textos = [], {}
    for i in range(n):
        bid = f'b{i:04d}'
        libros.append({'id': bid, 'estado': 'publicado' if i % 13 else 'borrador',
                       'sinopsis_completa': 'x' * rnd.randrange(0, 50)})
        if i % 17 == 0:
            textos[bid] = ''
            continue
        if i > 10 and rnd.random() < 0.35:  # casi duplicado de uno anterior: se cambian unas pocas palabras
            palabras = textos[f'b{rnd.randrange(0, i):04d}'].split() or ['vacio']
            for _ in range(rnd.randrange(0, 6)):
                palabras[rnd.randrange(len(palabras))] = rnd.choice(vocab)
        else:
            palabras = []
            for _ in range(rnd.randrange(1, 6)):
                palabras += rnd.choice(fijas).split() + [rnd.choice(vocab) for _ in range(rnd.randrange(0, 8))]
        textos[bid] = '<p>' + ' '.join(palabras) + '</p>'
    return {'libros': libros}, textos


class PilotDedupTest(unittest.TestCase):
    def test_mismos_bloques_que_comparar_con_todos(self):
        for semilla in range(8):
            for limite in (5, 60, 10_000):
                data, textos = catalogo(semilla)
                block = lambda data, x, _pilot=False: textos[x['id']]  # noqa: E731
                with self.subTest(semilla=semilla, limite=limite), \
                        mock.patch.object(builder, 'isbn_facts_block', block), \
                        mock.patch.object(builder, 'PILOT_LIMIT', limite), \
                        mock.patch.object(builder, 'OWN_TEXTS', {'b0005': {}}):
                    esperado = exhaustivo(data, block)
                    self.assertTrue(0 < len(esperado))
                    self.assertEqual(list(builder.pilot_blocks(data).items()), list(esperado.items()))

    def test_prefijo_nunca_vacio_ni_mayor_que_el_bloque(self):
        for size in range(1, 300):
            self.assertTrue(1 <= builder._pilot_prefix(size) <= size)


if __name__ == '__main__':
    unittest.main()
