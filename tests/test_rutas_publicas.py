"""Fichero <-> URL pública (scripts/rutas_publicas.py) y que nada público enlace a la URL con `.html`.

06/12/2026: Workers responde 307 de /autor.html a /autor; canónicas, og:url, JSON-LD y sitemap seguían en `.html`.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rutas_publicas as rp  # noqa: E402

# Cualquier página X.html de la raíz o subcarpeta que no sea index.html: su URL pública es sin extensión.
CON_HTML = re.compile(r'(?:https://davidportodiaz\.com|(?<![\w.-]))/((?:[\w-]+/)*(?!index)[\w-]+)\.html(?=["\'#?)\s<,`]|$)')
EXCLUIDAS = ('docs/', '.ci/', 'tests/', 'pagefind/', 'recomendaciones/', 'editoriales/', 'assets/no usadas/', 'lab/',
             'qa/', 'scripts/templates/')
# No son páginas indexables: el service worker precarga /offline.html (y quita la marca de redirección, #1855) y el
# widget carga /asistente/embed.html en un iframe noindex.
PERMITIDAS = {'offline', 'asistente/embed', '404'}


class RutasTest(unittest.TestCase):
    def test_ruta_de_fichero(self):
        self.assertEqual(rp.ruta_de_fichero('index.html'), '/')
        self.assertEqual(rp.ruta_de_fichero('libros/x/index.html'), '/libros/x/')
        self.assertEqual(rp.ruta_de_fichero('autor.html'), '/autor')
        self.assertEqual(rp.ruta_de_fichero('assets/a.css'), '/assets/a.css')

    def test_fichero_de_ruta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'autor.html').write_text('x', encoding='utf-8')
            (root / 'robots.txt').write_text('x', encoding='utf-8')
            self.assertEqual(rp.fichero_de_ruta(root, '/'), root / 'index.html')
            self.assertEqual(rp.fichero_de_ruta(root, '/autor#perfil'), root / 'autor.html')
            self.assertEqual(rp.fichero_de_ruta(root, '/autor.html'), root / 'autor.html')
            self.assertEqual(rp.fichero_de_ruta(root, '/robots.txt'), root / 'robots.txt')
            self.assertEqual(rp.fichero_de_ruta(root, '/a/b/?q=1'), root / 'a' / 'b' / 'index.html')
            for ruta in ('/', '/autor', '/a/b/'):
                rel = rp.fichero_de_ruta(root, ruta).relative_to(root).as_posix()
                self.assertEqual(rp.ruta_de_fichero(rel), ruta)


class SinEnlacesHtmlTest(unittest.TestCase):
    """Ninguna página publicada versionada enlaza ni declara una URL `.html` de una página que exista sin ella."""

    def test_sin_urls_con_html(self):
        ficheros = subprocess.run(['git', 'ls-files', '-z', '--', '*.html', '*.xml', '*.json', '*.js', '*.mjs'],
                                  cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout
        malas = []
        for rel in filter(None, ficheros.split('\0')):
            if rel.startswith(EXCLUIDAS):
                continue
            ruta = ROOT / rel
            if not ruta.is_file() or ruta.stat().st_size > 5_000_000:
                continue
            for m in CON_HTML.finditer(ruta.read_text(encoding='utf-8', errors='replace')):
                if (ROOT / f'{m.group(1)}.html').is_file() and m.group(1) not in PERMITIDAS:
                    malas.append(f'{rel}: {m.group(0)}')
        self.assertEqual(malas[:20], [], f'{len(malas)} URLs con .html (Workers las redirige con 307)')


if __name__ == '__main__':
    unittest.main()
