"""Un libro que valida pero no se puede pintar se aparta solo: la carga publica los demás.

24/12 (run 51547184381): la primera edición de bolsillo del catálogo lanzó «KeyError: 'bolsillo'» en una tabla que no
conocía ese formato. El error no decía de qué libro era, así que la cuarentena no pudo apartarlo y la carga perdió 2 h
y 932 altas. Dos clases: una tabla de formatos incompleta y un fallo al pintar sin dueño."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import importlib.util

ROOT = Path(__file__).resolve().parents[1]


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


jsonld = cargar('jsonld_formatos_para_pintar', 'tests/test_book_jsonld_formatos_saga.py')
builder = jsonld.builder
refresh = cargar('refresh_sin_pintar', 'scripts/refresh-reading-catalogue.py')


class TodosLosFormatos(unittest.TestCase):
    def test_cada_formato_que_admite_el_contrato_se_pinta(self):
        for fmt in builder.FORMATS:
            with self.subTest(fmt):
                b = jsonld.ficha('libro-' + fmt, [jsonld.formato(fmt, 1, 995)], formato_edicion=fmt)
                node = jsonld.book_node(jsonld.render(b))
                self.assertTrue(node['bookFormat'].startswith('https://schema.org/'))
                self.assertIn(fmt, builder.HEADING_FORMATS)
                self.assertIn(fmt, builder.BOOK_FORMATS_SCHEMA)


class ErrorConDueno(unittest.TestCase):
    def test_el_fallo_al_pintar_nombra_al_libro(self):
        b = jsonld.ficha('isbn-roto', [], formato_edicion='pergamino')
        with self.assertRaises(builder.ValidationError) as caso:
            jsonld.render(b)
        self.assertEqual(caso.exception.libro, 'isbn-roto')
        self.assertIn('pergamino', caso.exception.regla)

    def test_varios_libros_van_juntos(self):
        exc = builder.FichasSinPintar({'a': 'uno', 'b': 'dos'})
        self.assertEqual(exc.fallos, {'a': 'uno', 'b': 'dos'})
        self.assertIsInstance(exc, builder.ValidationError)


class LaCargaSigue(unittest.TestCase):
    def correr(self, rondas):
        """rondas: lo que nombra el generador en cada intento ({} = falla sin nombrar; None = pinta bien)."""
        rondas, senalados = list(rondas), []

        def command(*_args):
            fallos = rondas.pop(0)
            if fallos is None:
                return
            if fallos:
                Path(os.environ[refresh.reading_quarantine.build.FALLOS_ENV]).write_text(json.dumps(fallos), encoding='utf-8')
            raise subprocess.CalledProcessError(1, 'build')

        def apply(_root, flagged=None):
            senalados.append(dict(flagged))
            return [{'libro': {'id': i}, 'motivo': m} for i, m in flagged.items()]
        with mock.patch.object(refresh, 'command', command), mock.patch.object(refresh.reading_quarantine, 'apply', apply):
            cuarentena = refresh.construir_paginas([])
        self.assertNotIn(refresh.reading_quarantine.build.FALLOS_ENV, os.environ)
        return [h['libro']['id'] for h in cuarentena], senalados

    def test_aparta_los_nombrados_y_repite(self):
        ids, senalados = self.correr([{'isbn-1': 'x', 'isbn-2': 'y'}, {'isbn-3': 'z'}, None])
        self.assertEqual(ids, ['isbn-1', 'isbn-2', 'isbn-3'])
        self.assertEqual(len(senalados), 2)

    def test_sin_libro_nombrado_o_repetido_para(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.correr([{}])
        with self.assertRaises(subprocess.CalledProcessError):
            self.correr([{'isbn-1': 'x'}, {'isbn-1': 'x'}])


if __name__ == '__main__':
    unittest.main()
