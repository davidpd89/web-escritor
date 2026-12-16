#!/usr/bin/env python3
"""scripts/agente/lecciones_loader.py: lee config/lecciones/<id>.json y, si existe, el config/lecciones.json viejo.

Incluye la prueba de la razón de ser del cambio: dos PR que añaden lecciones distintas se fusionan sin conflicto.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts' / 'agente'))
from lecciones_loader import cargar  # noqa: E402


def leccion(i, **extra):
    return {'id': i, 'clase': 'c', 'invariante': 'i', 'control': ['x'], 'estado': 'revision-manual', 'nota': 'n', **extra}


def escribir(ruta, obj):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', *args],
                   cwd=cwd, check=True, capture_output=True, text=True)


class Cargar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name)

    def test_lee_el_directorio_ordenado_por_id_y_la_meta(self):
        d = self.raiz / 'config' / 'lecciones'
        escribir(d / '_meta.json', {'_doc': 'doc', 'prohibido_en_instrucciones': [{'texto': 't', 'motivo': 'm'}]})
        escribir(d / 'b-dos.json', leccion('b-dos'))
        escribir(d / 'a-uno.json', leccion('a-uno'))
        datos = cargar(self.raiz)
        self.assertEqual([l['id'] for l in datos['lecciones']], ['a-uno', 'b-dos'])
        self.assertEqual((datos['_doc'], datos['prohibido_en_instrucciones']), ('doc', [{'texto': 't', 'motivo': 'm'}]))

    def test_compatibilidad_lee_el_json_viejo_y_lo_suma_al_directorio(self):
        escribir(self.raiz / 'config' / 'lecciones.json',
                 {'_doc': 'viejo', 'lecciones': [leccion('vieja')], 'prohibido_en_instrucciones': [{'texto': 'v', 'motivo': 'm'}]})
        solo_viejo = cargar(self.raiz)
        self.assertEqual([l['id'] for l in solo_viejo['lecciones']], ['vieja'])
        self.assertEqual(solo_viejo['_doc'], 'viejo')
        escribir(self.raiz / 'config' / 'lecciones' / 'nueva.json', leccion('nueva'))
        ambos = cargar(self.raiz)
        self.assertEqual([l['id'] for l in ambos['lecciones']], ['nueva', 'vieja'])
        self.assertEqual(ambos['prohibido_en_instrucciones'], [{'texto': 'v', 'motivo': 'm'}])

    def test_id_repetido_entre_directorio_y_json_viejo_es_error(self):
        escribir(self.raiz / 'config' / 'lecciones.json', {'lecciones': [leccion('x')]})
        escribir(self.raiz / 'config' / 'lecciones' / 'x.json', leccion('x'))
        with self.assertRaisesRegex(ValueError, 'repetido'):
            cargar(self.raiz)

    def test_el_nombre_del_fichero_debe_ser_el_id(self):
        escribir(self.raiz / 'config' / 'lecciones' / 'otro.json', leccion('x'))
        with self.assertRaisesRegex(ValueError, 'nombre del fichero'):
            cargar(self.raiz)

    def test_sin_registro_falla_claro(self):
        with self.assertRaises(FileNotFoundError):
            cargar(self.raiz)

    def test_el_registro_real_carga_y_no_queda_json_viejo(self):
        datos = cargar(RAIZ)
        self.assertTrue(datos['lecciones'])
        self.assertFalse((RAIZ / 'config' / 'lecciones.json').exists(), 'las lecciones nuevas van en config/lecciones/<id>.json')


class DosPrNoChocan(unittest.TestCase):
    def test_dos_lecciones_nuevas_en_ramas_distintas_se_fusionan_sin_conflicto(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            git(raiz, 'init', '-q', '-b', 'main')
            escribir(raiz / 'config' / 'lecciones' / '_meta.json', {'_doc': 'd', 'prohibido_en_instrucciones': []})
            escribir(raiz / 'config' / 'lecciones' / 'base.json', leccion('base'))
            git(raiz, 'add', '-A')
            git(raiz, 'commit', '-q', '-m', 'base')
            for rama in ('pr-a', 'pr-b'):
                git(raiz, 'checkout', '-q', '-b', rama, 'main')
                escribir(raiz / 'config' / 'lecciones' / f'{rama}.json', leccion(rama))
                git(raiz, 'add', '-A')
                git(raiz, 'commit', '-q', '-m', rama)
            git(raiz, 'checkout', '-q', 'main')
            git(raiz, 'merge', '-q', '--no-edit', 'pr-a')
            git(raiz, 'merge', '-q', '--no-edit', 'pr-b')  # check=True: un conflicto haría fallar la prueba
            self.assertEqual([l['id'] for l in cargar(raiz)['lecciones']], ['base', 'pr-a', 'pr-b'])


if __name__ == '__main__':
    unittest.main()
