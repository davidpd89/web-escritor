"""Contrato del sitemap troceado (02/12/2026).

`sitemap.xml` es un índice de hijos `sitemap-<grupo>.xml` (límite del protocolo: 50.000 URLs y 50 MB por fichero).
Quien lea `sitemap.xml` por su cuenta ve solo los ~30 hijos y aprueba en falso (pasó con 6 tests al trocearlo). Por eso:

1. Nadie lee ni parsea `sitemap.xml` fuera de los dos lectores únicos (`scripts/sitemap_urls.py`, `qa/sitemap-urls.mjs`)
   y del generador `scripts/build-sitemap.py`.
2. El lector sigue el índice y el generador trocea cualquier grupo que pase el límite, sin tope que bloquee la carga.
"""
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sitemap_urls  # noqa: E402

_spec = importlib.util.spec_from_file_location('build_sitemap', ROOT / 'scripts' / 'build-sitemap.py')
build_sitemap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_sitemap)

PERMITIDOS = {'scripts/sitemap_urls.py', 'qa/sitemap-urls.mjs', 'scripts/build-sitemap.py',
              'tests/test_sitemap_lector_unico.py'}
# Una llamada que abre o parsea sitemap.xml en la misma línea (Python o JS). editoriales-sitemap.xml no cuenta.
LECTURA = re.compile(r"""(?:ET\.parse|fromstring|readFileSync|load_text|read_text|\bread)\s*\([^\n]*(?<![\w-])sitemap\.xml"""
                     r"""|(?<![\w-])sitemap\.xml['"]\s*\)?\s*\)?\s*\.read_text""")
VIA_LECTOR = re.compile(r'parseSitemap|sitemap_urls|readSitemapLocs|sitemapChildren|sitemap_lector')


class LectorUnicoTests(unittest.TestCase):
    def test_nadie_parsea_sitemap_xml_por_su_cuenta(self):
        malos = []
        for carpeta in ('scripts', 'tests', 'qa', '.github'):
            for p in sorted((ROOT / carpeta).rglob('*')):
                rel = p.relative_to(ROOT).as_posix()
                if p.suffix not in ('.py', '.mjs', '.js', '.yml', '.sh') or '__pycache__' in p.parts or rel in PERMITIDOS:
                    continue
                for n, linea in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                    if LECTURA.search(linea) and not VIA_LECTOR.search(linea):
                        malos.append(f'{rel}:{n}: {linea.strip()[:100]}')
        self.assertEqual(malos, [], 'sitemap.xml es un índice: usa scripts/sitemap_urls.py o qa/sitemap-urls.mjs')

    def test_el_lector_sigue_el_indice(self):
        indice = ('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                  '<sitemap><loc>https://davidportodiaz.com/sitemap-paginas.xml</loc></sitemap>'
                  '<sitemap><loc>https://davidportodiaz.com/sitemap-libros-a.xml</loc></sitemap></sitemapindex>')
        hijos = {
            'https://davidportodiaz.com/sitemap-paginas.xml':
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://davidportodiaz.com/</loc>'
                '<lastmod>2026-12-01</lastmod></url></urlset>',
            'https://davidportodiaz.com/sitemap-libros-a.xml':
                '<urlset><url><loc> https://davidportodiaz.com/recomendaciones/libros/a/?x=1&amp;y=2 </loc></url></urlset>',
        }
        urls = sitemap_urls.parse(indice, hijos.__getitem__)
        self.assertEqual(urls, {'https://davidportodiaz.com/': '2026-12-01',
                                'https://davidportodiaz.com/recomendaciones/libros/a/?x=1&y=2': None})
        with self.assertRaises(ValueError):
            sitemap_urls.parse(indice)  # un índice sin cargador no puede pasar por «10 URLs»

    def test_una_url_repetida_es_un_error_no_se_colapsa(self):
        u = '<url><loc>https://davidportodiaz.com/a/</loc></url>'
        with self.assertRaises(ValueError):
            sitemap_urls.parse(f'<urlset>{u}{u}</urlset>')
        indice = ('<sitemapindex><sitemap><loc>https://davidportodiaz.com/sitemap-paginas.xml</loc></sitemap>'
                  '<sitemap><loc>https://davidportodiaz.com/sitemap-libros-a.xml</loc></sitemap></sitemapindex>')
        with self.assertRaises(ValueError):
            sitemap_urls.parse(indice, lambda loc: f'<urlset>{u}</urlset>')  # la misma URL en dos hijos

    def test_el_lector_no_sale_de_la_raiz(self):
        for loc in ('https://davidportodiaz.com/../secreto.xml', 'https://davidportodiaz.com/otra/sitemap-a.xml',
                    'https://davidportodiaz.com/sitemap.xml'):
            with self.assertRaises(ValueError):
                sitemap_urls.local_child_path(loc)

    def test_un_grupo_grande_se_trocea_sin_tope(self):
        urls = {f'https://davidportodiaz.com/recomendaciones/libros/a-{i}/': None for i in range(7)}
        urls['https://davidportodiaz.com/'] = '2026-12-01'
        partes = build_sitemap.split_groups(urls, max_urls=3)
        self.assertEqual(sorted(partes), ['sitemap-libros-a-2.xml', 'sitemap-libros-a-3.xml', 'sitemap-libros-a.xml',
                                          'sitemap-paginas.xml'])
        self.assertTrue(all(sitemap_urls.CHILD_NAME.fullmatch(n) for n in partes))
        self.assertEqual(sum(len(v) for v in partes.values()), len(urls))

    def test_lotes_de_a_lo_sumo_2000_y_el_indice_lleva_el_lastmod_real(self):
        self.assertLessEqual(build_sitemap.MAX_URLS, 2000)
        base = 'https://davidportodiaz.com/recomendaciones/libros/l-'
        urls = {f'{base}{i}/': ('2026-12-10' if i == 4500 else '2026-11-01') for i in range(4500 + 1)}
        partes = build_sitemap.split_groups(urls)
        self.assertEqual(sorted(partes), ['sitemap-libros-l-2.xml', 'sitemap-libros-l-3.xml', 'sitemap-libros-l.xml'])
        self.assertTrue(all(len(v) <= 2000 for v in partes.values()))
        indice = build_sitemap.render_index(partes)
        self.assertEqual(indice.count('<lastmod>2026-12-10</lastmod>'), 1)  # solo el hijo que tiene la fecha nueva
        self.assertEqual(indice.count('<lastmod>2026-11-01</lastmod>'), 2)

    def test_ida_y_vuelta_generador_lector(self):
        urls = {f'https://davidportodiaz.com/recomendaciones/libros/{c}-{i}/': '2026-11-30'
                for c in 'ab9' for i in range(4)}
        urls['https://davidportodiaz.com/'] = '2026-12-01'
        with tempfile.TemporaryDirectory() as d:
            for name, text in build_sitemap.render_files(urls).items():
                (Path(d) / name).write_text(text, encoding='utf-8')
            self.assertEqual(sitemap_urls.read(Path(d)), urls)
            self.assertEqual(len(sitemap_urls.all_files(Path(d))), 1 + 4)  # índice + paginas, a, b, num

    def test_el_sitemap_publicado_es_un_indice_completo(self):
        ficheros = sitemap_urls.all_files(ROOT)
        self.assertGreater(len(ficheros), 1, 'sitemap.xml debería ser un índice con hijos')
        self.assertTrue(all(f.is_file() for f in ficheros), 'el índice nombra un hijo que no existe')
        self.assertEqual(sorted(f.name for f in ficheros[1:]), [f.name for f in sitemap_urls.child_files(ROOT)],
                         'hay hijos sitemap-*.xml huérfanos que el índice ya no nombra')
        self.assertIn('https://davidportodiaz.com/', sitemap_urls.read(ROOT))


if __name__ == '__main__':
    unittest.main()
