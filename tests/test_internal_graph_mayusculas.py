"""Contrato: ningún enlace interno generado (href, canonical, og:url, sitemap) lleva mayúsculas en la ruta.

Clase del fallo (16/12, informe de samuel89, PR #2352): «/Recomendaciones/…» da 404 porque el alojamiento distingue
mayúsculas y no se tocan las reglas de Cloudflare. El rescate en el navegador está en assets/404-redirect.js (con test);
esto impide que el propio sitio genere una de esas URL. Reutiliza la puerta que ya recorre los enlaces internos."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'https://davidportodiaz.com'


def pagina(canonical, href='/a/', og=None):
    og_tag = f'<meta property="og:url" content="{og}">' if og else ''
    return (f'<html><head><link rel="canonical" href="{canonical}">{og_tag}</head>'
            f'<body><a href="{href}">x</a><a href="/">inicio</a></body></html>')


def correr(paginas, sitemap=None):
    with tempfile.TemporaryDirectory() as tmp:
        raiz = Path(tmp)
        for ruta, html in paginas.items():
            (raiz / ruta).parent.mkdir(parents=True, exist_ok=True)
            (raiz / ruta).write_text(html, encoding='utf-8')
        if sitemap is not None:
            (raiz / 'sitemap.xml').write_text(sitemap, encoding='utf-8')
        r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'check-internal-graph.py'), '--root', str(raiz)],
                           capture_output=True, text=True, encoding='utf-8')
        return r.returncode, r.stdout.replace('\\', '/')


def sitio(**cambios):
    base = {'index.html': pagina(DOMAIN + '/'), 'a/index.html': pagina(DOMAIN + '/a/', href='/')}
    base.update(cambios)
    return base


class SinMayusculasEnLaRuta(unittest.TestCase):
    def test_sitio_en_minusculas_pasa(self):
        codigo, salida = correr(sitio(), sitemap=f'<urlset><url><loc>{DOMAIN}/a/</loc></url></urlset>')
        self.assertEqual(codigo, 0, salida)
        self.assertNotIn('uppercase-path', salida)

    def test_href_con_mayusculas_falla(self):
        codigo, salida = correr(sitio(**{'index.html': pagina(DOMAIN + '/', href='/A/')}))
        self.assertEqual(codigo, 2)
        self.assertIn('[uppercase-path] index.html -> /A/', salida)

    def test_href_absoluto_con_mayusculas_falla(self):
        _, salida = correr(sitio(**{'index.html': pagina(DOMAIN + '/', href=DOMAIN + '/Recomendaciones/')}))
        self.assertIn('uppercase-path', salida)

    def test_canonical_con_mayusculas_falla(self):
        _, salida = correr(sitio(**{'a/index.html': pagina(DOMAIN + '/A/', href='/')}))
        self.assertIn('canonical: ' + DOMAIN + '/A/', salida)

    def test_og_url_con_mayusculas_falla(self):
        _, salida = correr(sitio(**{'a/index.html': pagina(DOMAIN + '/a/', href='/', og=DOMAIN + '/A/')}))
        self.assertIn('og:url: ' + DOMAIN + '/A/', salida)

    def test_sitemap_con_mayusculas_falla(self):
        _, salida = correr(sitio(), sitemap=f'<urlset><url><loc>{DOMAIN}/A/</loc></url></urlset>')
        self.assertIn('[uppercase-path] sitemap.xml <loc>', salida)

    def test_query_fragmento_y_externos_no_cuentan(self):
        pag = pagina(DOMAIN + '/', href='/a/?Q=Buscar#Seccion')
        pag = pag.replace('</body>', '<a href="https://example.com/Ruta/Mayus">e</a></body>')
        codigo, salida = correr(sitio(**{'index.html': pag}))
        self.assertNotIn('uppercase-path', salida, salida)


class CadaPaginaSuHallazgo(unittest.TestCase):
    """El control resuelve cada destino una sola vez (30/12, por velocidad): no por eso puede callar repeticiones."""

    def test_el_mismo_enlace_roto_se_informa_en_cada_pagina(self):
        paginas = {f'{n}/index.html': pagina(f'{DOMAIN}/{n}/', href='/no-existe/') for n in 'bc'}
        codigo, salida = correr(sitio(**paginas))
        self.assertEqual(codigo, 2)
        for n in 'bc':
            self.assertIn(f'{n}/index.html -> /no-existe/', salida)

    def test_un_enlace_relativo_se_resuelve_desde_cada_carpeta(self):
        hoja = pagina(DOMAIN + '/b/hoja/', href='/')
        _, salida = correr(sitio(**{'b/index.html': pagina(DOMAIN + '/b/', href='hoja/'), 'b/hoja/index.html': hoja,
                                    'c/index.html': pagina(DOMAIN + '/c/', href='hoja/')}))
        self.assertIn('c/index.html -> hoja/', salida)
        self.assertNotIn('b/index.html -> hoja/', salida)


if __name__ == '__main__':
    unittest.main()
