"""Contrato: ningún libro publicado se queda sin el Kindle, el audiolibro o la tapa que Amazon vende (14/12/2026).

tests/fixtures/formatos-amazon-verificados.json guarda una muestra VERIFICADA contra la ficha de Amazon.es (selector de
formatos) con la respuesta de getVariations de ese día. El test pasa cada libro por la carga real (refresh_offers) con
esa respuesta y falla si un formato verificado no acaba en formatos_compra, si la carga inventa uno que la ficha no
tiene o si el caso de control (isbn-9788417528973, «Sangre roja y poder azul») no queda con su Kindle.
Regenerar: python scripts/muestra_formatos_amazon.py medir 220 35 > muestra.json; python scripts/muestra_formatos_amazon.py
fixture muestra.json tests/fixtures/formatos-amazon-verificados.json
"""
import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402

FIXTURE = json.loads((ROOT / 'tests/fixtures/formatos-amazon-verificados.json').read_text(encoding='utf-8'))
TAG = 'contrato-21'
NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
DIGITAL = ('ebook', 'audiolibro')


class Repetidor:
    """Creators reproducido: getVariations devuelve lo guardado; sin él (o por título) Amazon no contesta nada."""
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def __call__(self, book):
        return {}

    def variations(self, asin):
        return copy.deepcopy(self.respuesta)

    def discover(self, book):
        return {}

    def discover_audio(self, book):
        return {}

    def items(self, asins):
        return {}


def cargar(entrada):
    libro = copy.deepcopy(entrada['libro'])
    libro.setdefault('estado', 'publicado')
    libro['formatos_amazon_buscados'] = '2026-12-01'
    libro['precios_amazon_revision'] = '2026-12-01'
    # Cada libro del fixture vale un año de historia: la ficha de Amazon manda, no lo que la web tuviera.
    libro['formatos_compra'] = [{**o, 'precio_centimos': 1500} for o in libro.get('formatos_compra', [])]
    m.refresh_offers({'libros': [libro]}, {'offers': []}, Repetidor(entrada['getVariations']), TAG, NOW, sweep_days=1)
    return {o['formato']: m.asin_from_url(o['url']) for o in libro['formatos_compra']}


class MuestraVerificada(unittest.TestCase):
    def test_la_muestra_es_real_y_suficiente(self):
        self.assertGreaterEqual(len(FIXTURE['libros']), 20)
        self.assertTrue(any(l['formatos_verificados_en_la_ficha'] for l in FIXTURE['libros']))
        self.assertIn(FIXTURE['control'], {l['libro']['id'] for l in FIXTURE['libros']})

    def test_todo_formato_digital_verificado_acaba_en_la_ficha_del_libro(self):
        faltan = []
        for entrada in FIXTURE['libros']:
            hecho = cargar(entrada)
            for formato, asin in entrada['formatos_verificados_en_la_ficha'].items():
                if hecho.get(formato) != asin:
                    faltan.append(f'{entrada["libro"]["id"]}: {formato} {asin} (la carga dejó {hecho.get(formato)})')
        self.assertEqual(faltan, [], f'{len(faltan)} formatos que Amazon vende no llegan al libro')

    def test_la_carga_no_inventa_formatos_que_la_ficha_no_tiene(self):
        sobran = []
        for entrada in FIXTURE['libros']:
            for formato, asin in cargar(entrada).items():
                if formato in DIGITAL and entrada['formatos_verificados_en_la_ficha'].get(formato) != asin:
                    sobran.append(f'{entrada["libro"]["id"]}: {formato} {asin}')
        self.assertEqual(sobran, [])

    def test_el_caso_de_control_queda_con_kindle(self):
        entrada = next(l for l in FIXTURE['libros'] if l['libro']['id'] == 'isbn-9788417528973')
        self.assertEqual(entrada['libro']['titulo'], 'Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931) (INCIPIT EDITORES)')
        self.assertEqual(cargar(entrada)['ebook'], 'B0HS6PV9TV')


class NingunLibroSeQuedaAtras(unittest.TestCase):
    def test_todo_libro_publicado_sin_formato_digital_esta_en_la_cola_o_ya_se_busco_con_el_metodo_vigente(self):
        """La cadencia (nuevo, hito, espera, método) cubre TODO el catálogo: ningún libro sin Kindle o audio queda fuera
        de la cola sin haber sido buscado con getVariations. Con la fecha fija de la primera carga con el método."""
        catalogo = store.load(ROOT / 'data/reading-catalogue.json')['libros']
        sueltos = []
        for libro in catalogo:
            if libro.get('estado') != 'publicado' or not m.isbn13(libro.get('isbn13')):
                continue
            if m.DIGITAL_FORMATS <= {o['formato'] for o in libro.get('formatos_compra', [])}:
                continue
            buscado = libro.get('formatos_amazon_buscados')
            if m.discovery_reason(libro, NOW) is None and not (buscado and buscado >= m.DISCOVERY_METHOD_DAY.isoformat()):
                sueltos.append(libro['id'])
        self.assertEqual(sueltos[:5], [], f'{len(sueltos)} libros sin formato digital que ninguna regla vuelve a buscar')

    def test_el_relleno_cubre_el_catalogo_en_un_plazo_razonable(self):
        """Plazo = libros por buscar / lo que cabe cada noche (BACKFILL_BOOKS_PER_DAY, de la ventana del job y el 1 por
        segundo de Amazon). Si el catálogo crece y el plazo pasa de dos semanas, el relleno necesita más ventana."""
        catalogo = store.load(ROOT / 'data/reading-catalogue.json')['libros']
        por_buscar = sum(1 for b in catalogo if b.get('estado') == 'publicado' and m.discovery_reason(b, NOW) == 'metodo')
        self.assertLessEqual(por_buscar / m.BACKFILL_BOOKS_PER_DAY, 14, f'{por_buscar} libros por buscar')


if __name__ == '__main__':
    unittest.main()
