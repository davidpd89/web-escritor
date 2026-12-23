"""Un solo azul (23/12, diseño aprobado por David).

Había unos seis azules distintos (#1d4f96, #0d2c57, #0a4d9f, #0075b8, #136b94, #017db8…) repartidos en 47 hojas,
cada familia con su --x-blue y su --x-blue-deep para el hover. Ahora el único literal azul de toda la web es
--color-accent en assets/v1-tokens.css (#1d4f96, 8:1 sobre blanco); las transparencias se hacen con
color-mix(in srgb,var(--color-accent) N%,transparent). Las marcas de Telegram y Discord tienen su token propio,
solo para iconos. Este contrato impide que vuelva a entrar un azul suelto en el CSS o en los estilos en línea.
"""
import colorsys
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AZUL = '#1d4f96'
TOKENS = 'assets/v1-tokens.css'
# Páginas autónomas que no cargan v1-tokens.css (página sin conexión del service worker, guía para imprimir):
# pueden declarar su propia variable, pero con el mismo azul.
AUTONOMAS = {'offline.html', 'clubes-de-lectura/samuel-entre-mundos/guia-imprimible/index.html'}
# /redes-sociales/ pinta cada red con su color de marca (Facebook, Bluesky, LinkedIn…): no son azules de la web.
MARCAS_AJENAS = {'redes-sociales/index.html'}
EXCLUIDOS = ('tests/', 'qa/', 'lab/', 'docs/', 'experimentos/', 'video-ios-test/', 'scripts/', 'data/')

COLOR = re.compile(r'#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![0-9a-zA-Z_-])'
                   r'|rgba?\(\s*(\d+)\s*[, ]\s*(\d+)\s*[, ]\s*(\d+)')


def es_azul(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return 195 <= h * 360 <= 250 and s > 0.35 and 0.12 < l < 0.8


def azules(texto):
    """Literales azules de un texto CSS (los SVG incrustados en url(data:…) usan %23 y no cuentan)."""
    for m in COLOR.finditer(texto):
        if m.group(1):
            x = m.group(1)
            x = ''.join(c * 2 for c in x) if len(x) in (3, 4) else x
            r, g, b = (int(x[i:i + 2], 16) for i in (0, 2, 4))
        else:
            r, g, b = (int(v) for v in m.group(2, 3, 4))
        if es_azul(r, g, b):
            yield m.group(0), '#%02x%02x%02x' % (r, g, b)


def css_en_linea(html):
    bloques = re.findall(r'<style\b[^>]*>(.*?)</style>', html, re.S | re.I)
    bloques += re.findall(r'\sstyle\s*=\s*"([^"]*)"', html, re.I) + re.findall(r"\sstyle\s*=\s*'([^']*)'", html, re.I)
    return '\n'.join(bloques)


def contraste_sobre_blanco(hexa):
    def canal(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 1.05 / (0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b) + 0.05)


class UnSoloAzulTest(unittest.TestCase):
    def test_token_unico_y_contraste_aa(self):
        tokens = (ROOT / TOKENS).read_text(encoding='utf-8')
        self.assertRegex(tokens, r'--color-accent:%s;' % AZUL)
        self.assertIn('--color-accent-hover:var(--color-accent);', tokens, 'hover del mismo azul')
        self.assertGreaterEqual(contraste_sobre_blanco(AZUL), 4.5)
        literales = {h for _, h in azules(tokens)}
        self.assertLessEqual(literales, {AZUL, '#229ed9', '#5865f2'}, 'en los tokens, solo el azul y las dos marcas')

    def test_ninguna_hoja_tiene_azules_sueltos(self):
        sueltos = []
        for css in sorted([*(ROOT / 'assets').glob('*.css'), ROOT / 'styles.css']):
            rel = css.relative_to(ROOT).as_posix()
            if rel == TOKENS:
                continue
            texto = re.sub(r'url\([^)]*\)', '', css.read_text(encoding='utf-8', errors='replace'))
            sueltos += [f'{rel}: {lit}' for lit, _ in azules(texto)]
        self.assertEqual(sueltos, [], 'usa var(--color-accent) o color-mix(in srgb,var(--color-accent) N%,transparent)')

    def test_ningun_estilo_en_linea_tiene_azules_sueltos(self):
        nombres = subprocess.run(['git', '-c', 'core.quotepath=false', 'ls-files', '-z', '*.html'], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout.split('\0')
        sueltos = []
        for rel in filter(None, nombres):
            if rel.startswith(EXCLUIDOS) or rel in MARCAS_AJENAS:
                continue
            css = css_en_linea((ROOT / rel).read_text(encoding='utf-8', errors='replace'))
            for lit, hexa in azules(css):
                if rel in AUTONOMAS and hexa == AZUL and re.search(r'--[\w-]+\s*:\s*' + re.escape(lit), css):
                    continue
                sueltos.append(f'{rel}: {lit}')
        self.assertEqual(sueltos, [])

    def test_no_hay_ciclos(self):
        """--color-accent:var(--color-accent) fuera de los tokens invalida la variable y deja el texto sin color."""
        for css in (ROOT / 'assets').glob('*.css'):
            self.assertNotRegex(css.read_text(encoding='utf-8', errors='replace'),
                                r'--color-accent(-strong|-hover)?\s*:\s*var\(--color-accent\)\s*;' if css.name != 'v1-tokens.css'
                                else r'--color-accent\s*:\s*var\(--color-accent\)', css.name)

    def test_detector(self):
        self.assertEqual([h for _, h in azules('a{color:#0d2c57;border:1px solid rgba(29,79,150,.4)}')],
                         ['#0d2c57', '#1d4f96'])
        self.assertEqual(list(azules('a{color:#171412;background:#fff;box-shadow:0 0 0 rgba(12,20,32,.6)}')), [])


if __name__ == '__main__':
    unittest.main()
