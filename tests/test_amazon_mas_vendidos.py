"""Trozo diario de «Más vendidos» por departamento (scripts/amazon_listados.py): el distintivo solo sale en el orden
por defecto de Amazon. HTML sintético de tarjeta con y sin el distintivo, del extractor hasta `mas_vendidos_amazon`."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados as al  # noqa: E402
import amazon_listados_aplicar as aplicar  # noqa: E402


def isbn10(stem):
    check = (11 - sum((10 - i) * int(d) for i, d in enumerate(stem)) % 11) % 11
    return stem + ('X' if check == 10 else str(check))


def isbn13_de(stem):
    full = '978' + stem
    return full + str((10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(full)) % 10) % 10)


def tarjeta(stem, fecha='3 de enero de 2027'):
    asin = isbn10(stem)
    return {'asin': asin, 'patrocinado': False, 'titulo': f'Libro {stem}', 'autores': [{'nombre': 'Ana Pruebas'}],
            'fecha': fecha, 'formatos': [{'asin': asin, 'nombre': 'Tapa blanda', 'precio': '18,00'}]}


def pagina(tarjetas, pagina=1, ultima=3, siguiente=True, captcha=False):
    return {'captcha': captcha, 'sin_resultados': False, 'pagina': pagina, 'ultima_pagina': ultima,
            'siguiente': siguiente, 'tarjetas': tarjetas, 'departamentos': []}


class LectorFalso:
    def __init__(self, paginas):
        self.paginas, self.urls, self.ws = list(paginas), [], object()

    def cargar(self, url):
        self.urls.append(url)

    def evaluar(self, js):
        return json.dumps(self.paginas.pop(0))

    def cerrar(self):
        self.ws = None

HOY = '2026-12-23'
CON, SIN = isbn10('846666666'), isbn10('847777777')


def tarjeta_html(asin, titulo, distintivo=''):
    return f'''
<div data-component-type="s-search-result" data-asin="{asin}">
  {distintivo}
  <img class="s-image" src="/images/I/81abcDEF12L._AC_UY218_.jpg">
  <h2><span>{titulo}</span></h2>
  <div><a href="/e/B0PRUEBA01">Ana Pruebas</a> | 3 de enero de 2026</div>
  <a href="/{titulo}/dp/{asin}/">Tapa blanda</a>
  <a href="/{titulo}/dp/{asin}/"><span>18,00 €</span></a>
</div>'''


DISTINTIVO = ('<span class="rio-badge-label rio-badge-style-BEST_SELLER">Más vendido</span>'
              '<span class="rio-badge-supplementary-text" style="display:none">en Misterio violento</span>')
HTML = ('<html><body><div class="s-main-slot">' + tarjeta_html(CON, 'Libro con distintivo', DISTINTIVO)
        + tarjeta_html(SIN, 'Libro sin distintivo') + '</div></body></html>')


def extraer(html):
    """Evalúa el extractor de verdad (amazon_listados_extraer.js) sobre el HTML en Chromium; sin él, se salta."""
    sync_api = pytest.importorskip('playwright.sync_api')
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f'Chromium no disponible: {exc}')
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="domcontentloaded")
            return json.loads(page.evaluate(al.EXTRACTOR.read_text(encoding='utf-8')))
        finally:
            browser.close()


def test_extractor_html_con_y_sin_distintivo():
    datos = extraer(HTML)
    por_asin = {t['asin']: t for t in datos['tarjetas']}
    assert (por_asin[CON]['insignia'], por_asin[CON]['insignia_tipo'], por_asin[CON]['insignia_en']) == (
        'Más vendido', 'BEST_SELLER', 'Misterio violento')
    assert (por_asin[SIN]['insignia'], por_asin[SIN]['insignia_tipo'], por_asin[SIN]['insignia_en']) == (None, None, None)
    filas, _ = al.libros(datos, '902486031', HOY)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'mv.json'
        assert al.guardar_mas_vendidos(filas, HOY, path) == 1
        guardado = json.loads(path.read_text(encoding='utf-8'))
    assert list(guardado) == [isbn13_de('846666666')]
    assert guardado[isbn13_de('846666666')]['insignia_en'] == 'Misterio violento'


class TrozoMasVendidos(unittest.TestCase):
    def test_url_en_el_orden_por_defecto(self):
        self.assertNotIn('&s=', al.url_trozo('902486031', 2, orden=None))
        self.assertIn('page=2', al.url_trozo('902486031', 2, orden=None))
        self.assertIn('s=date-desc-rank', al.url_trozo('902486031'))

    def test_pocas_paginas_por_departamento(self):
        estado = al.preparar({}, HOY)
        rama = al.preparar_mas_vendidos(estado, HOY)
        nodo = al.BOOKS_NODE
        self.assertEqual(al.avanzar_mas_vendidos(rama, nodo, pagina([tarjeta('842222222')], captcha=True)), 'captcha')
        self.assertEqual(al.avanzar_mas_vendidos(rama, nodo, pagina([tarjeta('842222222')])), 'sigue')
        self.assertEqual(rama['trozos'][nodo]['pagina'], 2)
        self.assertEqual(al.avanzar_mas_vendidos(rama, nodo, pagina([tarjeta('843333333')], 2)), 'fin')
        self.assertIsNone(al.siguiente(rama))
        self.assertIs(al.preparar_mas_vendidos(estado, HOY), rama)  # el mismo día no se repite
        self.assertIsNotNone(al.siguiente(al.preparar_mas_vendidos(estado, '2026-12-24')))  # al día siguiente, otra vez
        vacia = al.preparar_mas_vendidos({}, '2026-12-25')
        self.assertEqual(al.avanzar_mas_vendidos(vacia, nodo, pagina([])), 'vacia')

    def test_guardar_suma_departamentos_y_caduca(self):
        mv = dict(tarjeta('846666666'), insignia='Más vendido', insignia_tipo='BEST_SELLER', insignia_en='Novela')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'mv.json'
            al.guardar_mas_vendidos(al.libros(pagina([mv, tarjeta('847777777')]), '11', '2026-12-10')[0], '2026-12-10', path)
            al.guardar_mas_vendidos(al.libros(pagina([mv]), '12', '2026-12-11')[0], '2026-12-11', path)
            fila = al.leer_mas_vendidos('2026-12-11', path)[isbn13_de('846666666')]
            self.assertEqual((fila['nodos'], fila['visto']), (['11', '12'], '2026-12-11'))
            self.assertEqual(al.leer_mas_vendidos('2026-12-21', path), {})  # 10 días sin verlo: caducado
            al.guardar_mas_vendidos({}, '2026-12-21', path)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {})

    def test_barredor_turno_diario_con_el_barrido_rapido(self):
        con = dict(tarjeta('846666666'), insignia='Más vendido', insignia_tipo='BEST_SELLER', insignia_en='Novela negra')
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with patch.object(al, 'ESTADO', d / 'estado.json'), patch.object(al, 'SALIDA', d / 'l.json'), \
                    patch.object(al, 'MAS_VENDIDOS', d / 'mv.json'), \
                    patch.object(al, 'ARBOL_BARRIDO', d / 'no-hay-arbol.json'):
                lector = LectorFalso([pagina([tarjeta('842222222')], 1, 1, False),  # novedades
                                      pagina([con, tarjeta('847777777')]),  # más vendidos p1
                                      pagina([tarjeta('848888888')], 2)])  # más vendidos p2: tope del trozo
                barredor = al.Barredor(lector, extractor='js', pausa=(0, 0), fondo=True, rapido=True)
                self.assertEqual([barredor.turno(HOY) for _ in range(3)], ['fin', 'sigue', 'fin'])
                self.assertFalse(barredor.pendiente(HOY))
                self.assertEqual([u.count('&s=') for u in lector.urls], [1, 0, 0])
                self.assertEqual(list(al.leer_mas_vendidos(HOY, d / 'mv.json')), [isbn13_de('846666666')])
                estado = json.loads((d / 'estado.json').read_text(encoding='utf-8'))
                self.assertEqual((estado['recuento']['paginas_mas_vendidos'], estado['recuento']['mas_vendidos']), (2, 1))
                # El listado publicado no cambia por el trozo: solo la novedad.
                self.assertEqual(list(json.loads((d / 'l.json').read_text(encoding='utf-8'))), [isbn13_de('842222222')])


class AlLibro(unittest.TestCase):
    def test_la_fila_por_fecha_mas_nueva_no_borra_el_distintivo(self):
        isbn = isbn13_de('846666666')
        mv = {'asin': CON, 'visto': '2026-12-20', 'nodos': ['12'], 'insignia': 'Más vendido',
              'insignia_tipo': 'BEST_SELLER', 'insignia_en': 'Novela negra'}
        fecha = {'asin': CON, 'visto': '2026-12-22', 'nodos': ['11'], 'formato': 'Tapa blanda', 'precio_centimos': 1800}
        fila = aplicar.con_mas_vendidos({isbn: fecha}, {isbn: mv})[isbn]
        self.assertEqual((fila['visto'], fila['precio_centimos'], fila['insignia_en'], fila['insignia_visto'], fila['nodos']),
                         ('2026-12-22', 1800, 'Novela negra', '2026-12-20', ['11', '12']))
        registro = aplicar.registro(fila)
        self.assertEqual(registro['ficha']['mas_vendidos'], [{'puesto': 1, 'categoria': 'Novela negra'}])
        self.assertEqual(registro['ficha']['mas_vendidos_fecha'], '2026-12-20')  # el día del distintivo, no el de la fila
        junto = aplicar.unir({'estado': 'ok', 'asin': CON, 'fecha': '2026-12-01T10:00:00', 'amazon': {},
                              'ficha': {'precios': {}}}, registro)
        self.assertEqual(junto['ficha']['mas_vendidos_fecha'], '2026-12-20')

    def test_sin_fila_previa_toma_la_del_trozo(self):
        isbn = isbn13_de('846666666')
        mv = {'asin': CON, 'visto': '2026-12-20', 'formato': 'Tapa blanda', 'insignia_tipo': 'BEST_SELLER',
              'insignia_en': 'Thriller'}
        fila = aplicar.con_mas_vendidos({}, {isbn: mv})[isbn]
        self.assertEqual((fila['insignia_en'], fila['insignia_visto']), ('Thriller', '2026-12-20'))
        self.assertEqual(aplicar.registro(fila)['ficha']['mas_vendidos'], [{'puesto': 1, 'categoria': 'Thriller'}])


if __name__ == '__main__':
    unittest.main()
