"""Un solo estilo de título (23/12, diseño aprobado por David).

1. Cada página publicada (versionada y generada: fichas, autores, editoriales, géneros, catálogo, páginas fijas)
   tiene exactamente un <h1> en el HTML. Dos h1 confunden a buscadores y lectores de pantalla; ninguno deja la
   página sin título. A diferencia de test-a11y-heading-outline-transversal.py, cuenta en todo el documento (no
   solo dentro de <main>) y no se salta las páginas sin <main>.
2. El h1 se ve igual en toda la web: Manrope 800 con la escala --titulo-h1, definido una sola vez en v1-shell.css
   (la hoja común de todas las páginas v1). h2 y h3 bajan desde ahí.
"""
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)

EXCLUIDOS = ('tests/', 'qa/', 'scripts/', 'docs/', 'lab/', 'data/', 'experimentos/', 'video-ios-test/', 'pagefind/',
             'node_modules/', 'assets/')
SIN_RENDER = re.compile(r'<(script|template|noscript|style)\b.*?</\1\s*>|<!--.*?-->', re.S | re.I)
H1 = re.compile(r'<h1\b', re.I)
REDIRECCION = re.compile(r'<meta\s+http-equiv=["\']refresh', re.I)


def h1_por_pagina(html: str):
    """Número de h1 que ve un buscador, o None si no es una página (fragmento o redirección)."""
    if REDIRECCION.search(html) or not re.search(r'<html\b', html, re.I):
        return None
    return len(H1.findall(SIN_RENDER.sub('', html)))


def paginas(root: Path = ROOT):
    for rel in arbol_publicado.listar(root, '*.html'):
        if not rel.startswith(EXCLUIDOS):
            yield rel


class UnSoloH1Test(unittest.TestCase):
    def test_cada_pagina_publicada_tiene_un_h1(self):
        malas, vistas = [], 0
        for rel in paginas():
            n = h1_por_pagina((ROOT / rel).read_text(encoding='utf-8', errors='replace'))
            if n is None:
                continue
            vistas += 1
            if n != 1:
                malas.append(f'{rel}: {n} h1')
        self.assertGreater(vistas, 50, 'no se han encontrado páginas que comprobar')
        self.assertEqual(malas[:40], [], f'{len(malas)} páginas sin exactamente un h1 (de {vistas})')

    def test_detector(self):
        self.assertEqual(h1_por_pagina('<html><body><h1>A</h1></body></html>'), 1)
        self.assertEqual(h1_por_pagina('<html><body><h1>A</h1><h1 class="x">B</h1></body></html>'), 2)
        self.assertEqual(h1_por_pagina('<html><body><h2>A</h2></body></html>'), 0)
        self.assertEqual(h1_por_pagina('<html><script>"<h1>"</script><template><h1>t</h1></template><h1>A</h1></html>'), 1)
        self.assertIsNone(h1_por_pagina('<html><meta http-equiv="refresh" content="0;url=/"></html>'))
        self.assertIsNone(h1_por_pagina('<div><h1>fragmento</h1></div>'))


class EstiloUnicoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = (ROOT / 'assets/v1-shell.css').read_text(encoding='utf-8')
        cls.tokens = (ROOT / 'assets/v1-tokens.css').read_text(encoding='utf-8')
        cls.fuentes = (ROOT / 'assets/v1-fonts.css').read_text(encoding='utf-8')

    def test_h1_manrope_800_en_la_hoja_comun(self):
        regla = re.search(r'html\.v1 h1\{([^}]*)\}', self.shell)
        self.assertIsNotNone(regla, 'falta la regla única de h1 en v1-shell.css')
        for decl in ('font-family:var(--font-ui)!important', 'font-weight:800!important',
                     'font-size:var(--titulo-h1)!important', 'color:var(--color-accent)!important'):
            self.assertIn(decl, regla.group(1))

    def test_la_fuente_sirve_el_800(self):
        """El fichero variable de Manrope llega a 800; si el @font-face se queda en 700, el 800 se pinta a 700."""
        for familia in ('Manrope', 'Manrope Display'):
            pesos = re.findall(r"font-family:'%s';[^}]*font-weight:(\d+) (\d+)" % re.escape(familia), self.fuentes)
            self.assertTrue(pesos, familia)
            for _, maximo in pesos:
                self.assertGreaterEqual(int(maximo), 800, familia)

    def test_escala_h1_h2_h3_decreciente(self):
        def maximo(nombre):
            m = re.search(r'--%s:clamp\([^,]+,[^,]+,([\d.]+)rem\)' % nombre, self.tokens)
            self.assertIsNotNone(m, nombre)
            return float(m.group(1))
        self.assertGreater(maximo('titulo-h1'), maximo('titulo-h2'))
        self.assertGreater(maximo('titulo-h2'), maximo('titulo-h3'))

    def test_ninguna_otra_hoja_fija_el_h1_con_important(self):
        """La regla común usa !important para ganar a las hojas de cada familia; otra que también lo use la anula."""
        culpables = []
        for css in sorted((ROOT / 'assets').glob('*.css')):
            if css.name == 'v1-shell.css':
                continue
            texto = css.read_text(encoding='utf-8', errors='replace')
            for sel, cuerpo in re.findall(r'([^{}]*\bh1\b[^{}]*)\{([^}]*)\}', texto):
                if re.search(r'font-(family|size|weight)\s*:[^;]*!important', cuerpo):
                    culpables.append(f'{css.name}: {sel.strip()[:80]}')
        self.assertEqual(culpables, [])


if __name__ == '__main__':
    unittest.main()
