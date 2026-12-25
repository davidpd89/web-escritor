"""PVP de la ficha de Amazon (auditoría de campos, 25/12/2026): el extractor tomaba el primer contenedor de precio del
documento (#corePrice_feature_div), que no lleva «Precio recomendado», y el PVP salía vacío en las 8.598 fichas
guardadas aunque 3.154 enseñaban «-5 %». La maqueta de abajo copia el orden real (8466672087, leída el 25/12).

Se ejecuta el extractor de verdad (scripts/amazon_edge_extraer.js) con el DOM mínimo de cheerio y su JSON pasa por
page_ficha como en la lectura real."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_amazon_market import page_ficha  # noqa: E402

FICHA = '''<html><head><title>Patria digna</title></head><body>
<span id="productTitle">Patria digna</span>
<div id="corePrice_feature_div" class="celwidget"><div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">19,85€</span></span></div></div>
<div id="corePriceDisplay_desktop_feature_div" class="celwidget"><div id="corePriceDisplay_desktop_feature_div">
<span class="a-size-large savingsPercentage apex-savings-percentage">-5 %</span>
<span class="a-price"><span class="a-offscreen">19,85€</span></span>
<div class="a-section">Precio recomendado: <span class="a-price a-text-price apex-basisprice-value"><span class="a-offscreen">20,90€</span><span aria-hidden="true">20,90€</span></span></div>
</div></div></body></html>'''

# Ficha Kindle: «PVP ed. impresa» es el de la tapa, no el del ebook (B0HP57N8D8, 25/12).
KINDLE = '''<html><head><title>People First</title></head><body>
<div id="corePriceDisplay_desktop_feature_div"><span class="a-offscreen">9,99€</span>
<div>PVP ed. impresa: <span class="a-price a-text-price"><span class="a-offscreen">16,00€</span></span></div></div></body></html>'''


def extraer(html):
    if not shutil.which('node'):
        raise unittest.SkipTest('sin node')
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / 'ficha.html'
        ruta.write_text(html, encoding='utf-8')
        r = subprocess.run(['node', str(ROOT / 'tests/fixtures/edge-extraer-dom.mjs'), str(ROOT / 'scripts/amazon_edge_extraer.js'), str(ruta)],
                           capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    if r.returncode and 'cheerio' in r.stderr:
        raise unittest.SkipTest('sin cheerio en node_modules')
    if r.returncode:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout)


def con_bloque(data):
    return '<script type="application/json" id="edge-extract">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'


class PvpDeLaFicha(unittest.TestCase):
    def test_pvp_aunque_el_primer_contenedor_no_lo_lleve(self):
        data = extraer(FICHA)
        self.assertEqual(data['pvp'], '20,90')
        self.assertEqual(data['descuento'], '-5 %')
        self.assertEqual(page_ficha(con_bloque(data))['pvp_centimos'], 2090)

    def test_pvp_de_la_edicion_impresa_no_es_el_del_ebook(self):
        data = extraer(KINDLE)
        self.assertIsNone(data['pvp'])
        self.assertNotIn('pvp_centimos', page_ficha(con_bloque(data)))


if __name__ == '__main__':
    unittest.main()
