"""El lector de Amazon con menos memoria (26/12/2026) da lo mismo que antes: catálogo con solo CAMPOS_BUCLE, registro
publicado resumido y guardado por trozos. Medidas: .ci/memoria-lector-carriles-2026-12-26.md."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import amazon_autores  # noqa: E402
import amazon_fichas_planas  # noqa: E402
import amazon_isbn_sueltos  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
from test_reading_amazon_market import BOOK, SWATCH_PAGE, COVER_PAGE  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
PAGE = '<span id="productTitle"> Coraline (Edición en español) </span>' + SWATCH_PAGE + COVER_PAGE


def ficticios(n):
    return [{'id': f'isbn-978000000{i:04d}', 'titulo': f'T{i}', 'resenas': ['x'], 'estado': 'publicado'} for i in range(n)]


def solo_titulo(libros):
    return [{'id': b['id'], 'titulo': b['titulo']} for b in libros]


def git(root, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=root, check=True, capture_output=True)


class GuardadoPorTrozos(unittest.TestCase):
    def test_mismos_bytes_que_la_cadena_entera_con_emoji_y_trozos_cortos(self):
        valor = {f'isbn-{i}': {'fecha': '2026-12-26', 'sinopsis_amazon': 'Ñandú 📚 «comillas» \\ "x"', 'n': i,
                               'ficha': {'precios': {'kindle': 999}, 'vacia': [], 'nada': None}} for i in range(300)}
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / 'a.json', Path(tmp) / 'sub/b.json'
            a.write_text(json.dumps(valor, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            with mock.patch.object(audit, 'TROZO_ESCRITURA', 100):
                audit.write_json(b, valor)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertFalse(b.with_name('b.json.tmp').exists())
            audit.write_json(b, {})
            self.assertEqual(b.read_text(encoding='utf-8'), '{}\n')


class RegistroPublicadoResumido(unittest.TestCase):
    PUBLICADOS = {
        'a': {'fecha': '2026-12-20', 'estado': 'ok', 'asin': 'X1', 'sinopsis_v': 3, 'precios_v': 2, 'ficha_v': 9,
              'amazon': {'kindle': 'B1'}, 'ficha': {'migas': ['Libros', 'Novela'], 'precios': {'kindle': 1}}},
        'b': {'fecha': '2026-12-01', 'estado': 'sin_asin', 'amazon': {}, 'ficha': {'precios': {}}},
    }

    def test_solo_lo_que_mira_el_bucle(self):
        corto = audit.resumen_publicado(self.PUBLICADOS)
        self.assertEqual(corto, {
            'a': {'fecha': '2026-12-20', 'estado': 'ok', 'asin': 'X1', 'sinopsis_v': 3, 'precios_v': 2, 'ficha_v': 9,
                  'ficha': {'migas': ['Libros', 'Novela']}},
            'b': {'fecha': '2026-12-01', 'estado': 'sin_asin'}})

    def test_colas_iguales_con_el_resumen_y_con_el_entero(self):
        hoy, now = '2026-12-26', datetime(2026, 12, 26, 12, tzinfo=audit.MADRID)
        libros = [{**BOOK, 'id': i, 'isbn13': f'978000000000{n}', 'estado': 'publicado'} for n, i in enumerate('abc')]
        data = {'libros': libros}
        salidas = []
        for vistos in (self.PUBLICADOS, audit.resumen_publicado(self.PUBLICADOS)):
            regs = amazon_fichas_planas.mas_reciente(vistos, {})
            salidas.append(([b['id'] for b in audit.due(data, regs, now)],
                            amazon_isbn_sueltos.cola(libros, {}, {}, {}, hoy, regs)))
        self.assertEqual(salidas[0], salidas[1])
        self.assertEqual(salidas[0][1], ['9780000000001', '9780000000002'])  # 'a' fuera: sus migas siguen


class CatalogoConCamposDelBucle(unittest.TestCase):
    def test_audit_book_due_y_colas_iguales_con_campos_del_bucle(self):
        hoy, now = '2026-12-26', datetime(2026, 12, 26, 12, tzinfo=audit.MADRID)
        entero = {**BOOK, 'id': 'x', 'estado': 'publicado', 'resenas': [{'texto': 'larga'}], 'slug': 'coraline',
                  'editorial': 'Salamandra', 'numero_paginas': 160, 'autores': ['Neil Gaiman']}
        corto = {k: v for k, v in entero.items() if k in audit.CAMPOS_BUCLE}
        self.assertLess(len(corto), len(entero))
        self.assertEqual(audit.audit_book(entero, lambda url: PAGE, hoy), audit.audit_book(corto, lambda url: PAGE, hoy))
        self.assertEqual(audit.due({'libros': [entero]}, {}, now), [entero])
        self.assertEqual(audit.due({'libros': [corto]}, {}, now), [corto])
        firma = amazon_autores.libros_por_firma
        self.assertEqual(firma([entero]), firma([corto]))

    def test_from_git_conserva_solo_esos_campos_y_sin_relaciones_en_las_dos_formas(self):
        data = {'version': 1, 'libros': ficticios(30), 'libro_categorias': {'a': ['b']}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git(root, 'init', '-q')
            ruta = root / 'data/reading-catalogue.json'
            ruta.parent.mkdir(parents=True)
            ruta.write_text(json.dumps(data), encoding='utf-8')
            git(root, 'add', '-A')
            git(root, 'commit', '-qm', 'uno')
            esperado = {'version': 1, 'libros': solo_titulo(data['libros'])}
            self.assertEqual(store.from_git(root, 'HEAD', campos=('titulo',)), esperado)
            store.convert(ruta)
            git(root, 'add', '-A', *store.add_pathspecs(root))
            git(root, 'commit', '-qm', 'dos')
            self.assertEqual(store.from_git(root, 'HEAD', campos=('titulo',)), esperado)
            self.assertEqual(store.from_git(root, 'HEAD'), data)  # sin campos, entero

    def test_el_bucle_pide_el_catalogo_con_campos_del_bucle(self):
        texto = (ROOT / 'scripts/reading-amazon-audit.py').read_text(encoding='utf-8')
        self.assertIn("catalogue_store.from_git(ROOT, 'origin/main', campos=CAMPOS_BUCLE)", texto)
        self.assertIn('vistos = resumen_publicado(publicados_en_main())', texto)


if __name__ == '__main__':
    unittest.main()
