#!/usr/bin/env python3
"""La lista de contenido de la CI (ci_content_lane.py) cubre lo que publica publish-reading-refresh.py.

tests/test-ci-content-lane.py lo comprueba con el árbol generado, que las PR no tienen: #3514 y #3535 ampliaron la
política sin la lista y main se quedó en rojo (31/12). Aquí las rutas de ejemplo salen de la propia política.
"""
import importlib.util
import itertools
import re
import unittest
from pathlib import Path
from re import _constants as c
from re import _parser
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


def cargar(fichero):
    spec = importlib.util.spec_from_file_location(fichero.replace('-', '_')[:-3], SCRIPTS / fichero)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def ejemplos(nodos):
    """Una ruta por alternativa de la expresión; cada tramo opcional, con él y sin él."""
    partes = []
    for op, valor in nodos:
        if op is c.LITERAL:
            partes.append([chr(valor)])
        elif op is c.IN:
            tipo, dato = valor[0]
            partes.append([chr(dato[0] if tipo is c.RANGE else dato)])
        elif op is c.BRANCH:
            partes.append([e for rama in valor[1] for e in ejemplos(rama)])
        elif op is c.SUBPATTERN:
            partes.append(ejemplos(valor[3]))
        elif op is c.MAX_REPEAT:
            minimo, maximo, dentro = valor
            tope = minimo + 1 if maximo is c.MAXREPEAT else maximo
            partes.append([e * n for n in sorted({minimo, tope}) for e in ejemplos(dentro)])
        else:
            raise AssertionError(f'La política usa {op}, que esta prueba no sabe recorrer: añádelo a ejemplos()')
    return [''.join(p) for p in itertools.product(*partes)]


def patron_de(publicador):
    with mock.patch.object(publicador.re, 'fullmatch', return_value=None) as visto:
        publicador.allowed_path('')
    return visto.call_args.args[0]


class CarrilIgualQuePolitica(unittest.TestCase):
    def test_cada_ruta_publicable_esta_en_la_lista(self):
        publicador, carril = cargar('publish-reading-refresh.py'), cargar('ci_content_lane.py')
        glob_regex = cargar('local-ci.py').glob_regex
        globs = [glob_regex(g) for g in carril.CONTENT_GLOBS]
        rutas = set(ejemplos(_parser.parse(patron_de(publicador)))) | set(publicador.EXACT)
        self.assertGreater(len(rutas), 100)
        self.assertEqual([r for r in rutas if not publicador.allowed_path(r)], [], 'ejemplos mal generados')
        self.assertEqual(sorted(r for r in rutas if not any(g.fullmatch(r) for g in globs)), [],
                         'añádelas a CONTENT_GLOBS en scripts/ci_content_lane.py')


if __name__ == '__main__':
    unittest.main()
