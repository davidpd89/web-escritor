"""Índice de los bots (recomendaciones/bot-books.json): lo genera la cadena de generados y cubre todo lo publicado.

Clase del fallo (16/12): un índice versionado a mano se quedó en 1.805 de 26.125 libros y además en data/, que no se
publica (el bot lo pediría y recibiría 404). Los contratos: lo escribe un builder de la cadena, vive bajo un prefijo
público, ningún fichero pasa del tope y `cobertura` falla si falta o sobra un libro publicado."""
import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import materializar_generados as mat  # noqa: E402

spec = importlib.util.spec_from_file_location('build_bot_index', ROOT / 'scripts' / 'build-bot-index.py')
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def libro(n, estado='publicado', **extra):
    return {'id': f'isbn-97800000{n:05d}', 'titulo': f'Libro {n}', 'autores': ['Ana'], 'estado': estado,
            'sinopsis_breve': f'Sinopsis {n}', 'edad_recomendada': '+12 años', 'fecha_publicacion': '2026-01-01',
            'formatos_compra': [{'formato': 'ebook', 'precio_centimos': 499,
                                 'url': 'https://www.amazon.es/dp/B0ABCDEFGH?tag=davidporto-21&linkCode=ogi&th=1&psc=1'}],
            'portada_local': f'/assets/reading-covers/isbn-97800000{n:05d}.webp', **extra}


def catalogo(total, **kw):
    libros = [libro(n) for n in range(total)] + [libro(total, estado='borrador')]
    return {'categorias': [{'id': 'fantasia', 'nombre': 'Fantasía'}, {'id': 'vieja', 'nombre': 'Vieja', 'activa': False}],
            'libro_categorias': [{'libro_id': libros[0]['id'], 'categoria_id': 'fantasia'},
                                 {'libro_id': libros[0]['id'], 'categoria_id': 'vieja'}], 'libros': libros, **kw}


class IndiceDeBots(unittest.TestCase):
    def test_cubre_exactamente_los_publicados(self):
        cat = catalogo(50)
        salida = bot.construir(cat)
        self.assertEqual(bot.cobertura(cat, salida), [])
        self.assertEqual(json.loads(salida[bot.MANIFEST])['total'], 50, 'el borrador no entra')

    def test_falla_si_falta_un_libro_publicado(self):
        cat = catalogo(50)
        salida = bot.construir(cat)
        ruta = json.loads(salida[bot.MANIFEST])['trozos'][0]['ruta'].lstrip('/')
        trozo = json.loads(salida[ruta])
        quitado = trozo['libros'].pop()
        salida[ruta] = json.dumps(trozo)
        problemas = ' '.join(bot.cobertura(cat, salida))
        self.assertIn('sin entrada en el índice', problemas)
        self.assertIn(quitado['i'], problemas)

    def test_falla_si_el_catalogo_crece_y_el_indice_no(self):
        # La desincronización original: el índice se generó con menos libros que los publicados hoy.
        viejo = bot.construir(catalogo(40))
        self.assertTrue(any('sin entrada' in p for p in bot.cobertura(catalogo(50), viejo)))

    def test_falla_si_sobra_un_libro_no_publicado(self):
        cat = catalogo(10)
        salida = bot.construir(cat)
        cat['libros'][3]['estado'] = 'retirado'
        self.assertTrue(any('no son libros publicados' in p for p in bot.cobertura(cat, salida)))

    def test_el_reparto_es_estable_y_los_trozos_son_pequenos(self):
        cat = catalogo(5000)
        a, b = bot.construir(cat), bot.construir(cat)
        self.assertEqual(a, b)
        trozos = json.loads(a[bot.MANIFEST])['trozos']
        self.assertEqual(len(trozos), 4)
        self.assertEqual(sum(t['libros'] for t in trozos), 5000)
        self.assertLess(max(len(a[t['ruta'].lstrip('/')].encode()) for t in trozos), 1_000_000)

    def test_solo_guarda_lo_que_no_se_deriva(self):
        salida = bot.construir(catalogo(3))
        fila = json.loads(salida[json.loads(salida[bot.MANIFEST])['trozos'][0]['ruta'].lstrip('/')])['libros'][0]
        self.assertEqual(fila['p']['ebook'], [499, 'B0ABCDEFGH'], 'URL estándar → solo el código')
        self.assertNotIn('x', fila, 'el buscador de Amazon por ISBN se deriva del id')
        for derivado in ('web', 'editorial', 'anio', 'paginas', 'edad'):
            self.assertNotIn(derivado, fila)
        self.assertEqual(json.loads(salida[bot.MANIFEST])['categorias'], {'fantasia': 'Fantasía'}, 'solo categorías activas')

    def test_vive_en_un_prefijo_publico_y_lo_materializa_la_cadena(self):
        dist_spec = importlib.util.spec_from_file_location('build_public_dist', ROOT / 'scripts' / 'build-public-dist.py')
        dist = importlib.util.module_from_spec(dist_spec)
        dist_spec.loader.exec_module(dist)
        for rel in (bot.MANIFEST, f'{bot.TROZOS}/00.json'):
            self.assertTrue(dist.is_publishable(rel, ROOT), f'{rel} no se publica: el bot recibiría 404')
            self.assertTrue(mat.generado(rel), f'{rel} debe ser salida de la cadena (y estar en .gitignore)')
        self.assertIn(('build-bot-index.py',), mat.BUILDERS)
        self.assertIn('build-bot-index.py', mat.CHECKS)
        self.assertFalse((ROOT / 'data' / 'bot-books.json').exists(), 'data/ no se publica: no versionar el índice allí')
        ignorado = (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines()
        self.assertIn('/recomendaciones/bot-books.json', ignorado)
        self.assertIn('/recomendaciones/bot-books/', ignorado)

    def test_lectores_node(self):
        """Los .mjs no los corre ningún workflow por sí solos: los lanza esta prueba, que sí está en la puerta."""
        node = shutil.which('node')
        if not node:
            self.skipTest('sin node')
        for test in ('test-book-finder.mjs', 'test-community-bot-worker.mjs', 'test-404-redirect-mayusculas.mjs'):
            r = subprocess.run([node, f'tests/{test}'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(r.returncode, 0, f'{test}: {r.stdout}{r.stderr}'[-1500:])


if __name__ == '__main__':
    unittest.main()
