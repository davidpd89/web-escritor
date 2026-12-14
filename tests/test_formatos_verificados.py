"""Contrato: ningún libro publicado se queda sin un formato (Kindle, Audible, tapa dura) que Amazon vende (14/12/2026).

tests/fixtures/formatos_amazon_verificados.json guarda una muestra REAL contra Amazon (getVariations del 14/12/2026): 41
libros publicados a los que la web les faltaba un formato que Amazon sí vendía, con la respuesta de Amazon recortada y los
ASIN verificados, más el caso de control 9788417528973 «Sangre roja y poder azul» (Kindle B0HS6PV9TV). Se regenera con
`python scripts/muestra_formatos_amazon.py fixture <antes.json> tests/fixtures/formatos_amazon_verificados.json 9788417528973`.

1. Lógica: repetida la carga (refresh_offers) con la respuesta guardada de Amazon, cada libro acaba con TODOS sus formatos
   verificados, el caso de control con Kindle. Falla si alguien rompe la lectura de variaciones, el filtro de título/idioma
   o el relleno.
2. Datos: un libro de la muestra que sigue publicado sin un formato verificado tiene que estar pendiente de búsqueda
   (discovery_reason): perderlo en silencio, con la búsqueda dada por hecha, es lo que este contrato impide. Vale 45 días
   desde la muestra: pasado ese plazo Amazon pudo cambiar y hay que regenerarla.
"""
import copy
import json
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402

FIXTURE = json.loads((ROOT / 'tests/fixtures/formatos_amazon_verificados.json').read_text(encoding='utf-8'))
NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
TAG = 'davidporto-21'
VIGENCIA_DIAS = 45
CONTROL = '9788417528973'


class Repetidor:
    """Amazon tal como respondió el 14/12: variaciones guardadas, la búsqueda por texto sin resultados."""
    def __init__(self, caso):
        self.caso = caso

    def items(self, asins):
        items = [i for i in self.caso['variaciones']['variationsResult']['items'] if i['asin'] in asins]
        return {'itemsResult': {'items': items}}

    def variations(self, asin):
        return self.caso['variaciones']

    def discover(self, book):
        return {}

    def discover_title(self, book):
        return {}

    def discover_audio(self, book):
        return {}

    def __call__(self, book):
        return {}


def nombre(caso):
    return caso['libro']['isbn13']


class FormatosVerificadosTests(unittest.TestCase):
    def test_la_muestra_trae_el_caso_de_control_y_casos_de_todos_los_formatos(self):
        self.assertGreaterEqual(len(FIXTURE['casos']), 30)
        control = next(c for c in FIXTURE['casos'] if nombre(c) == CONTROL)
        self.assertEqual(control['verificados'], {'ebook': 'B0HS6PV9TV'})
        formatos = {f for c in FIXTURE['casos'] for f in c['verificados']}
        self.assertTrue({'ebook', 'audiolibro', 'tapa-dura'} <= formatos, formatos)

    def test_tras_la_carga_cada_libro_tiene_todos_sus_formatos_verificados(self):
        fallos = []
        for caso in FIXTURE['casos']:
            libro = copy.deepcopy(caso['libro'])
            m.refresh_offers({'libros': [libro]}, {}, Repetidor(caso), TAG, NOW, sweep_days=1)
            tiene = {o['formato']: m.asin_from_url(o['url']) for o in libro['formatos_compra']}
            for formato, asin in caso['verificados'].items():
                if tiene.get(formato) != asin:
                    fallos.append(f'{nombre(caso)} {libro["titulo"][:40]}: falta {formato} {asin}')
        self.assertEqual(fallos, [])

    def test_el_caso_de_control_acaba_con_kindle(self):
        caso = next(c for c in FIXTURE['casos'] if nombre(c) == CONTROL)
        libro = copy.deepcopy(caso['libro'])
        m.refresh_offers({'libros': [libro]}, {}, Repetidor(caso), TAG, NOW, sweep_days=1)
        self.assertIn('ebook', {o['formato'] for o in libro['formatos_compra']})

    def test_un_libro_publicado_no_pierde_en_silencio_un_formato_verificado(self):
        if (date.today() - date.fromisoformat(FIXTURE['fecha'])).days > VIGENCIA_DIAS:
            self.skipTest(f'muestra del {FIXTURE["fecha"]} caducada: regenerarla con muestra_formatos_amazon.py fixture')
        catalogo = store.load(ROOT / 'data/reading-catalogue.json')
        publicados = {b['isbn13']: b for b in catalogo['libros'] if b.get('estado') == 'publicado'}
        ahora = max(datetime.now(timezone.utc), NOW)  # antes del 15/12 se mira la primera noche con el método nuevo
        perdidos = []
        for caso in FIXTURE['casos']:
            libro = publicados.get(nombre(caso))
            if not libro:
                continue
            tiene = {o['formato'] for o in libro.get('formatos_compra', [])}
            faltan = sorted(set(caso['verificados']) - tiene)
            if faltan and m.discovery_reason(libro, ahora) is None:
                perdidos.append(f'{nombre(caso)} {libro["titulo"][:40]}: {faltan} sin búsqueda pendiente '
                                f'(buscado {libro.get("formatos_amazon_buscados")})')
        self.assertEqual(perdidos, [])


if __name__ == '__main__':
    unittest.main()
