"""Los publicados de 16 en 16 (scripts/amazon_lotes.py) y el precio más reciente en la web."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import amazon_listados  # noqa: E402
import amazon_listados_aplicar as aplicar  # noqa: E402
import amazon_lotes  # noqa: E402
from reading_amazon_market import apply_audit  # noqa: E402

A, B, C, D = '9788408000006', '9788408000013', '9791300000007', '9791300000014'


def libro(isbn, titulo, asin=None, **mas):
    return {'id': f'isbn-{isbn}', 'isbn13': isbn, 'titulo': titulo, 'estado': 'publicado', 'fecha_publicacion': '2026-12-01',
            'formatos_compra': [{'formato': 'tapa-blanda', 'fuente_url': f'https://www.amazon.es/dp/{asin}'}] if asin else [], **mas}


def tarjeta(asin, titulo, precio='10,00 €', **mas):
    return {'asin': asin, 'titulo': titulo, 'formatos': [{'asin': asin, 'nombre': 'Tapa blanda', 'precio': precio}], **mas}


class Lector:
    ws = None

    def __init__(self, paginas):
        self.paginas, self.urls = paginas, []

    def abrir(self):
        self.ws = 1

    def cerrar(self):
        self.ws = None

    def evaluar(self, js):
        return json.dumps(self.paginas.pop(0))


class Lotes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        antes = amazon_listados.FONDO, amazon_lotes.HECHOS, amazon_lotes.amazon_barrido.cargar_rapido
        amazon_listados.FONDO, amazon_lotes.HECHOS = Path(d.name) / 'fondo.jsonl', Path(d.name) / 'lotes.json'
        amazon_lotes.amazon_barrido.cargar_rapido = lambda lector, u: lector.urls.append(u)

        def volver():
            amazon_listados.FONDO, amazon_lotes.HECHOS, amazon_lotes.amazon_barrido.cargar_rapido = antes
        self.addCleanup(volver)

    def test_un_lote_guarda_solo_los_pedidos(self):
        libros = [libro(A, 'Uno'), libro(C, 'Dos', 'B0AAAAAAA1'), libro(D, 'Tres: subtítulo'), libro(B, 'Cuatro')]
        pagina = {'tarjetas': [tarjeta('8408000004', 'Uno'), tarjeta('B0AAAAAAA1', 'Dos'), tarjeta('B0AAAAAAA2', 'Tres'),
                               tarjeta('B0AAAAAAA3', 'Otro libro')]}
        lotes = amazon_lotes.Lotes(Lector([pagina]), pausa=(0, 0))
        self.assertEqual(lotes.poner_cola(libros, '2026-12-25'), 4)
        self.assertEqual(lotes.turno('2026-12-25'), 'lote')
        self.assertIn('%7C', lotes.lector.urls[0])
        filas = amazon_listados.leer_fondo(amazon_listados.FONDO)
        self.assertEqual({i: f['asin'] for i, f in filas.items()}, {A: '8408000004', C: 'B0AAAAAAA1', D: 'B0AAAAAAA2'})
        self.assertNotIn('nodos', filas[A])
        # Ni los vistos ni el que Amazon no enseñó se vuelven a pedir hasta que toque.
        lotes.poner_cola(libros, '2026-12-26')
        self.assertEqual(len(lotes.cola), 0)  # la oferta sin precio va por la repesca, no otra vez por ISBN
        lotes.poner_cola(libros, '2026-12-27')
        self.assertEqual(len(lotes.cola), 4)

    def test_lo_ya_visto_no_se_pide_y_una_fila_sin_tarjeta_si(self):
        with open(amazon_listados.FONDO, 'w', encoding='utf-8') as f:
            f.write(json.dumps([A, {'titulo': 'Uno', 'visto': '2026-12-25'}]) + '\n')
            f.write(json.dumps([B, {'nodos': ['1'], 'visto': '2026-12-25'}]) + '\n')
        lotes = amazon_lotes.Lotes(Lector([]), pausa=(0, 0))
        self.assertEqual(lotes.poner_cola([libro(A, 'Uno'), libro(B, 'Dos')], '2026-12-25'), 1)
        self.assertEqual(lotes.cola[0]['isbn13'], B)

    def test_recien_salido_se_pregunta_a_diario(self):
        # «El Libro Azul de la Persuasión Grupal»: leído el día de salida, Amazon aún no enseñaba tapa dura ni Kindle.
        lotes = amazon_lotes.Lotes(Lector([]), pausa=(0, 0))
        lotes.hechos.update({A: '2026-12-26', B: '2026-12-26'})
        libros = [libro(A, 'Uno', fecha_publicacion='2026-12-26'), libro(B, 'Dos', fecha_publicacion='2026-10-01')]
        lotes.poner_cola(libros, '2026-12-27')
        self.assertEqual([b['isbn13'] for b in lotes.cola], [A])

    def test_los_aparcados_por_la_carga_van_detras_y_una_vez_al_mes(self):
        fuera = amazon_lotes.aparcados({'8408000012': {'motivo': 'sin materia'}, '0003883566': {'isbn13': '9780003883565'},
                                        'B0X': {'isbn13': '9791300000009'}}, [{'asin': '8408000004'}, {'asin': 'B0Y'}], {A})
        self.assertEqual([b['isbn13'] for b in fuera], [B, '9791300000009'])
        lotes = amazon_lotes.Lotes(Lector([]), pausa=(0, 0))
        self.assertEqual(lotes.poner_cola([libro(A, 'Uno')], '2026-12-26', fuera), 3)
        self.assertEqual([b['isbn13'] for b in lotes.cola], [A, B, '9791300000009'])
        lotes.hechos[B] = '2026-12-20'
        lotes.poner_cola([libro(A, 'Uno')], '2026-12-26', fuera)
        self.assertEqual([b['isbn13'] for b in lotes.cola], [A, '9791300000009'])

    def test_captcha_y_pagina_vacia_conservan_el_lote(self):
        lotes = amazon_lotes.Lotes(Lector([{'captcha': True}, {'tarjetas': []}]), pausa=(0, 0))
        lotes.poner_cola([libro(A, 'Uno')], '2026-12-25')
        self.assertEqual(lotes.turno('2026-12-25'), 'captcha')
        with self.assertRaises(OSError):
            lotes.turno('2026-12-25')
        self.assertTrue(lotes.pendiente())

    def test_dos_libros_del_mismo_titulo_no_se_adivinan(self):
        impresos = {'B0AAAAAAA1': {'asin': 'B0AAAAAAA1', 'titulo': 'Poemas'}}
        self.assertEqual(amazon_lotes.repartir({}, impresos, {C: libro(C, 'Poemas'), D: libro(D, 'Poemas')}), {})

    def test_el_pedido_es_otro_formato_de_la_tarjeta(self):
        fila = {'asin': '8408000004', 'titulo': 'Uno', 'imagen': 'x', 'otras_ediciones': [B], 'visto': '2026-12-25', 'formatos': [
            {'asin': '8408000004', 'nombre': 'Tapa blanda', 'precio_centimos': 1000},
            {'asin': '8408000012', 'nombre': 'Tapa dura', 'precio_centimos': 2000}]}
        propia = amazon_lotes.repartir({A: fila}, {}, {B: libro(B, 'Uno')})[B]
        self.assertEqual(propia['asin'], '8408000012')
        self.assertNotIn('imagen', propia)


def oferta(formato, asin, **mas):
    return {'formato': formato, 'fuente_url': f'https://www.amazon.es/dp/{asin}', **mas}


class Repesca(unittest.TestCase):
    def setUp(self):
        Lotes.setUp(self)
        antes = amazon_listados.PRECIOS_ASIN
        amazon_listados.PRECIOS_ASIN = amazon_listados.FONDO.with_name('precios-asin.json')
        self.addCleanup(setattr, amazon_listados, 'PRECIOS_ASIN', antes)

    def test_solo_las_ofertas_sin_precio_y_nunca_el_audiolibro(self):
        libros = [{**libro(A, 'Uno'), 'formatos_compra': [
            oferta('tapa-blanda', '8408000004', precio_centimos=1000, fecha_verificacion='2027-01-02'),
            oferta('ebook', 'B0AAAAAAA1'), oferta('audiolibro', 'B0AAAAAAA2'),
            oferta('tapa-dura', '8408000012', precio_centimos=2000, fecha_verificacion='2026-12-20')]}]
        trozos = amazon_lotes.sin_precio(libros, {}, '2027-01-02', set())
        self.assertEqual(trozos, [('digital-text', [('B0AAAAAAA1', A, 'ebook')]), ('stripbooks', [('8408000012', A, 'tapa-dura')])])
        self.assertEqual(amazon_lotes.sin_precio(libros, {}, '2027-01-02', {A}), [])

    def test_guarda_aparte_no_toca_el_fondo_y_no_repregunta(self):
        libros = [{**libro(A, 'Uno'), 'formatos_compra': [oferta('ebook', 'B0AAAAAAA1'), oferta('ebook', 'B0AAAAAAA2')]}]
        libros.append({**libro(B, 'Dos'), 'formatos_compra': [oferta('ebook', 'B0AAAAAAA3')]})
        pagina = {'tarjetas': [{'asin': 'B0AAAAAAA1', 'formatos': [{'asin': 'B0AAAAAAA1', 'precio': '4,99'}]},
                               {'asin': 'B0AAAAAAA9', 'formatos': [{'asin': 'B0AAAAAAA9', 'precio': '1,00'}]}]}
        lotes = amazon_lotes.Lotes(Lector([pagina]), pausa=(0, 0))
        lotes.repesca = amazon_lotes.sin_precio(libros, {}, '2027-01-02', set())
        self.assertTrue(lotes.pendiente())
        self.assertEqual(lotes.turno('2027-01-02'), 'lote')
        self.assertIn('i=digital-text', lotes.lector.urls[0])
        self.assertFalse(amazon_listados.FONDO.exists())
        guardado = amazon_listados._leer(amazon_listados.PRECIOS_ASIN, {})
        self.assertEqual(guardado[B]['ebook'], {'asin': 'B0AAAAAAA3', 'visto': '2027-01-02'})
        self.assertEqual(amazon_lotes.sin_precio(libros[1:], guardado, '2027-01-20', set()), [])  # sin precio: un mes
        self.assertTrue(amazon_lotes.sin_precio(libros[1:], guardado, '2027-02-05', set()))

    def test_el_precio_llega_al_registro_sin_pisar_uno_mas_nuevo(self):
        libros = [{'id': 'x', 'isbn13': A, 'formatos_compra': [oferta('ebook', 'B0AAAAAAA1')]}]
        ficha = {'estado': 'ok', 'fecha': '2026-12-20', 'amazon': {'ebook': 'B0AAAAAAA1'}, 'ficha': {'precios': {'ebook': 900}}}
        nuevo = {A: {'ebook': {'asin': 'B0AAAAAAA1', 'visto': '2027-01-02', 'precio_centimos': 499}}}
        junto = aplicar.combinar({'x': ficha}, {}, libros, precios=nuevo)['x']['ficha']
        self.assertEqual((junto['precios'], junto['precios_fecha']), ({'ebook': 499}, {'ebook': '2027-01-02'}))
        fila = {'asin': 'B0AAAAAAA1', 'visto': '2027-01-03', 'formatos': [
            {'asin': 'B0AAAAAAA1', 'nombre': 'Versión Kindle', 'precio_centimos': 299}]}
        junto = aplicar.combinar({'x': ficha}, {A: fila}, libros, precios=nuevo)['x']['ficha']
        self.assertEqual(junto['precios'], {'ebook': 299})
        solo = aplicar.combinar({}, {}, libros, precios=nuevo)['x']
        self.assertEqual((solo['amazon'], solo['fuente']), ({'ebook': 'B0AAAAAAA1'}, 'listado'))
        cambiado = [{**libros[0], 'formatos_compra': [oferta('ebook', 'B0AAAAAAA9')]}]  # la oferta cambió de ASIN
        self.assertEqual(aplicar.combinar({}, {}, cambiado, precios=nuevo), {})


class PrecioReciente(unittest.TestCase):
    def aplicar(self, formato, viejo, nuevo, asin='B0AAAAAAA1', visto='2026-12-25', **opcion):
        book = {'id': 'x', 'titulo': 'Uno', 'precios_amazon_revision': '2026-12-13', 'formatos_compra': [
            {'formato': formato, 'fuente_url': 'https://www.amazon.es/dp/B0AAAAAAA1', 'url': 'https://www.amazon.es/dp/B0AAAAAAA1',
             'precio_centimos': viejo, 'fecha_verificacion': '2026-12-13', **opcion}]}
        apply_audit(book, {'estado': 'ok', 'fecha': '2026-12-25', 'amazon': {formato: asin},
                           'ficha': {'precios': {formato: nuevo}, 'precios_fecha': {formato: visto}}}, 't-21')
        return book['formatos_compra'][0], book

    def test_el_mas_reciente_sustituye_y_avanza_la_fecha(self):
        opcion, book = self.aplicar('tapa-blanda', 2000, 1900, precio_referencia_centimos=2000)
        self.assertEqual((opcion['precio_centimos'], opcion['fecha_verificacion'], opcion['precio_referencia_centimos']), (1900, '2026-12-25', 2000))
        self.assertEqual(book['precios_amazon_revision'], '2026-12-25')
        self.assertNotIn('precio_referencia_centimos', self.aplicar('tapa-blanda', 1900, 2000, precio_referencia_centimos=2000)[0])

    def test_un_precio_de_la_ficha_no_hereda_la_disponibilidad_del_barrido(self):
        self.assertNotIn('disponibilidad', self.aplicar('tapa-blanda', 2000, 1900, disponibilidad='InStock')[0])
        sin_novedad = self.aplicar('ebook', 900, 500, visto='2026-12-12', disponibilidad='InStock')[0]
        self.assertEqual(sin_novedad['disponibilidad'], 'InStock')  # el precio guardado sigue siendo el del barrido

    def test_lo_que_no_se_toca(self):
        for caso in (dict(formato='tapa-blanda', viejo=1000, nuevo=3000), dict(formato='audiolibro', viejo=1970, nuevo=1379),
                     dict(formato='ebook', viejo=900, nuevo=500, asin='B0AAAAAAA9'), dict(formato='ebook', viejo=900, nuevo=500, visto='2026-12-12')):
            with self.subTest(caso):
                opcion, _ = self.aplicar(**caso)
                self.assertEqual((opcion['precio_centimos'], opcion['fecha_verificacion']), (caso['viejo'], '2026-12-13'))

    def test_unir_se_queda_con_el_precio_mas_nuevo(self):
        fila = {'asin': '8408000004', 'visto': '2026-12-25', 'formatos': [
            {'asin': '8408000004', 'nombre': 'Tapa blanda', 'precio_centimos': 1000},
            {'asin': 'B0AAAAAAA1', 'nombre': 'Versión Kindle', 'precio_centimos': 500}]}
        ficha = {'estado': 'ok', 'fecha': '2026-12-20', 'amazon': {'tapa-blanda': '8408000004'}, 'ficha': {'precios': {'tapa-blanda': 1200}}}
        junto = aplicar.unir(copy.deepcopy(ficha), aplicar.registro(fila))['ficha']
        self.assertEqual(junto['precios'], {'tapa-blanda': 1000, 'ebook': 500})
        junto = aplicar.unir({**ficha, 'fecha': '2026-12-26'}, aplicar.registro(fila))['ficha']
        self.assertEqual((junto['precios']['tapa-blanda'], junto['precios_fecha']), (1200, {'tapa-blanda': '2026-12-26', 'ebook': '2026-12-25'}))


if __name__ == '__main__':
    unittest.main()
