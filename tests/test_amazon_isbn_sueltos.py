"""Búsqueda suelta por ISBN de la ruta de Amazon (scripts/amazon_isbn_sueltos.py), con libros y páginas sintéticos."""
import importlib.util
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_isbn_sueltos as su  # noqa: E402
import amazon_listados as al  # noqa: E402
import amazon_listados_aplicar as aplicar  # noqa: E402

HOY = '2026-12-23'
LIBROS_NODE = al.BOOKS_NODE


def isbn13_de(stem, prefijo='978'):
    full = prefijo + stem
    return full + str((10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(full)) % 10) % 10)


def libro(n, stem, prefijo='978', **extra):
    return {'id': f'libro-{n}', 'estado': 'publicado', 'isbn13': isbn13_de(stem, prefijo), **extra}


def ficha(isbn, nodos=(LIBROS_NODE, '900001031', '900002031'), nombres=('Libros', 'Ficción sintética', 'Misterio sintético')):
    return {'titulo': 'Libro sintético', 'migas': list(nombres), 'migas_nodos': list(nodos),
            'detalles': {'ISBN-13': f'{isbn[:3]}-{isbn[3:]}'}, 'url': 'https://www.amazon.es/dp/X'}


class LectorFalso:
    """Doble de amazon_edge.Lector: cada URL devuelve (estado HTTP, datos del extractor)."""

    def __init__(self, paginas):
        self.paginas, self.ws, self.urls, self.abiertas, self.url = paginas, None, [], 0, None

    def abrir(self):
        self.ws, self.abiertas = object(), self.abiertas + 1

    def cerrar(self):
        self.ws = None

    def cargar(self, url):
        self.url = url
        self.urls.append(url)

    def evaluar(self, js):
        estado, datos = self.paginas.get(self.url, (404, {'no_encontrada': True}))
        return estado if js == su.ESTADO_JS else json.dumps(datos)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pila = ExitStack()
        for nombre in ('FONDO', 'SALIDA', 'ESTADO', 'ARBOL_BARRIDO', 'ARBOL_ISBN', 'IMPRESOS_B0'):
            self.pila.enter_context(patch.object(al, nombre, self.tmp / f'{nombre}.json'))
        self.pila.enter_context(patch.object(su, 'HECHOS', self.tmp / 'hechos.json'))
        self.pila.enter_context(patch.object(su.time, 'sleep'))
        self.addCleanup(self.pila.close)

    def sueltos(self, paginas):
        s = su.Sueltos(LectorFalso(paginas), pausa=(0, 0))
        return s


class Cola(Base):
    def test_solo_publicados_sin_ruta_los_mas_cercanos_primero(self):
        arbol = {LIBROS_NODE: {'nombre': 'Libros', 'padre': None}, '900001031': {'nombre': 'Ficción', 'padre': LIBROS_NODE}}
        lejano = libro(1, '842000001', fecha_publicacion='1990-01-01')
        cercano = libro(2, '842000002', fecha_publicacion='2026-12-01')
        con_campo = libro(3, '842000003', categorias_amazon=['Ficción'])
        con_fila = libro(4, '842000004')
        con_migas = libro(5, '842000005')
        reciente = libro(6, '842000006')
        antiguo = libro(7, '842000007', fecha_publicacion='1980-01-01')
        borrador = {**libro(8, '842000008'), 'estado': 'borrador'}
        fila_sin_nodo = libro(9, '842000009', fecha_publicacion='2000-01-01')
        filas = {con_fila['isbn13']: {'nodos': ['900001031']}, fila_sin_nodo['isbn13']: {'nodos': ['999999031']}}
        hechos = {reciente['isbn13']: {'visto': '2026-12-20', 'estado': 'sin_ficha'},
                  antiguo['isbn13']: {'visto': '2026-10-01', 'estado': 'sin_ficha'}}
        registros = {con_migas['id']: {'ficha': {'migas': ['Libros', 'Ficción']}}}
        todos = [lejano, cercano, con_campo, con_fila, con_migas, reciente, antiguo, borrador, fila_sin_nodo]
        self.assertEqual(su.cola(todos, filas, arbol, hechos, HOY, registros),
                         [cercano['isbn13'], fila_sin_nodo['isbn13'], lejano['isbn13'], antiguo['isbn13']])

    def test_poner_cola_lee_las_filas_y_el_arbol_locales(self):
        a, b = libro(1, '842000001'), libro(2, '842000002')
        al._escribir(al.ARBOL_BARRIDO, {LIBROS_NODE: {'nombre': 'Libros', 'padre': None},
                                        '900001031': {'nombre': 'Ficción', 'padre': LIBROS_NODE}})
        al.FONDO.write_text(json.dumps([a['isbn13'], {'asin': 'X', 'visto': HOY, 'nodos': ['900001031']}]) + '\n',
                            encoding='utf-8')
        s = self.sueltos({})
        self.assertEqual(s.poner_cola([a, b], HOY), 1)
        self.assertEqual(s.pendientes, [b['isbn13']])


class Turno(Base):
    def test_isbn_978_por_su_isbn10_llega_al_libro_como_cualquier_fila(self):
        b = libro(1, '842000001')
        isbn = b['isbn13']
        s = self.sueltos({f'https://www.amazon.es/dp/{su.isbn10(isbn)}': (200, ficha(isbn))})
        s.poner_cola([b], HOY)
        self.assertEqual(s.turno(HOY), 'ruta')
        self.assertEqual(s.lector.abiertas, 1)  # la pestaña la abre Lector.abrir (crear_pestana_fondo)
        self.assertEqual(s.pendientes, [])
        self.assertEqual(json.loads(su.HECHOS.read_text(encoding='utf-8'))[isbn]['estado'], 'ruta')
        # Por el camino de siempre: filas_locales + arbol_local -> combinar -> aplicar_categorias.
        registros = aplicar.combinar({}, aplicar.filas_locales(), [b], aplicar.arbol_local())
        self.assertEqual(registros[b['id']]['categorias_amazon'], ['Ficción sintética > Misterio sintético'])
        self.assertEqual(aplicar.aplicar_categorias(b, registros[b['id']]), {'categorias'})
        self.assertEqual(b['categorias_amazon'], ['Ficción sintética > Misterio sintético'])
        self.assertEqual(s.poner_cola([{**b, 'categorias_amazon': None}], HOY), 0)  # ya con ruta: fuera de la cola

    def test_la_fila_previa_conserva_sus_datos_y_suma_el_nodo(self):
        b = libro(1, '842000001')
        isbn = b['isbn13']
        previa = {'asin': su.isbn10(isbn), 'visto': '2026-12-01', 'nodos': ['999999031'], 'precio_centimos': 1500,
                  'formatos': [{'asin': su.isbn10(isbn), 'nombre': 'Tapa blanda', 'precio_centimos': 1500}]}
        al.FONDO.write_text(json.dumps([isbn, previa]) + '\n', encoding='utf-8')
        s = self.sueltos({f'https://www.amazon.es/dp/{su.isbn10(isbn)}': (200, ficha(isbn))})
        s.poner_cola([b], HOY)
        self.assertEqual(s.turno(HOY), 'ruta')
        fila = al.leer_fondo()[isbn]
        self.assertEqual((fila['precio_centimos'], fila['nodos']), (1500, ['900002031', '999999031']))

    def test_captcha_y_429_frenan_y_el_isbn_sigue_el_primero(self):
        b = libro(1, '842000001')
        url = f'https://www.amazon.es/dp/{su.isbn10(b["isbn13"])}'
        for pagina in ((200, {'captcha': True}), (429, {}), (503, {})):
            s = self.sueltos({url: pagina})
            s.poner_cola([b], HOY)
            self.assertEqual(s.turno(HOY), 'captcha')
            self.assertEqual(s.pendientes, [b['isbn13']])
        self.assertFalse(su.HECHOS.exists())

    def test_isbn_979_por_la_busqueda_y_solo_si_la_ficha_es_de_ese_isbn(self):
        bueno, otro = libro(1, '120000001', '979'), libro(2, '120000002', '979')
        tarjetas = {'tarjetas': [{'asin': 'B0PATROCIN', 'patrocinado': True}, {'asin': 'B0SINTETI1'}]}
        s = self.sueltos({su.url_busqueda(bueno['isbn13']): (200, tarjetas),
                          su.url_busqueda(otro['isbn13']): (200, tarjetas),
                          'https://www.amazon.es/dp/B0SINTETI1': (200, {**ficha(bueno['isbn13']),
                                                                        'url': 'https://www.amazon.es/dp/B0SINTETI1'})})
        s.poner_cola([bueno, otro], HOY)
        self.assertEqual([s.turno(HOY), s.turno(HOY)], ['ruta', 'sin_ficha'])
        self.assertEqual(al.leer_fondo()[bueno['isbn13']]['asin'], 'B0SINTETI1')
        self.assertNotIn(otro['isbn13'], al.leer_fondo())
        self.assertNotIn('https://www.amazon.es/dp/B0PATROCIN', s.lector.urls)

    def test_sin_ficha_en_dp_prueba_la_busqueda_y_migas_ajenas_no_se_guardan(self):
        b = libro(1, '842000001')
        isbn = b['isbn13']
        kindle = ficha(isbn, nodos=('818936031', '827231031'), nombres=('Tienda Kindle', 'eBooks Kindle'))
        s = self.sueltos({su.url_busqueda(isbn): (200, {'tarjetas': [{'asin': 'B0KINDLE01'}]}),
                          'https://www.amazon.es/dp/B0KINDLE01': (200, kindle)})
        s.poner_cola([b], HOY)
        self.assertEqual(s.turno(HOY), 'sin_migas')
        self.assertEqual(s.lector.urls[0], f'https://www.amazon.es/dp/{su.isbn10(isbn)}')
        self.assertFalse(al.FONDO.exists())

    def test_las_migas_sin_nodo_no_dan_ruta(self):
        self.assertIsNone(su.ruta_de_migas({'migas': ['Libros', 'Ficción'], 'migas_nodos': [LIBROS_NODE, None]}))
        self.assertIsNone(su.ruta_de_migas({'migas': ['Libros'], 'migas_nodos': []}))
        self.assertEqual(su.ruta_de_migas({'migas': ['Libros', 'Ficción'], 'migas_nodos': [LIBROS_NODE, '9']}),
                         [(LIBROS_NODE, 'Libros', None), ('9', 'Ficción', LIBROS_NODE)])


class Impresos(Base):
    """Tapas con ASIN B0… sin ISBN en el listado (amazon_listados.IMPRESOS_B0): se abre su ficha y se lee el ISBN-13."""

    def fila(self, asin, fecha, **extra):
        return {'asin': asin, 'fecha': fecha, 'visto': '2026-12-21', 'nodos': ['599364031'], 'formato': 'Tapa dura',
                'precio_centimos': 2490, **extra}

    def test_cola_solo_ventana_mas_cercanos_primero_y_sin_repetir(self):
        impresos = {'B0LEJANO01': self.fila('B0LEJANO01', '2028-01-03'), 'B0CERCANO1': self.fila('B0CERCANO1', '2026-12-24'),
                    'B0VIEJO001': self.fila('B0VIEJO001', '2020-01-01'), 'B0SINFECHA': self.fila('B0SINFECHA', None),
                    'B0RECIENTE': self.fila('B0RECIENTE', '2026-12-20'), 'B0YAVISTO1': self.fila('B0YAVISTO1', '2026-12-25')}
        hechos = {'B0YAVISTO1': {'visto': '2026-12-22', 'estado': 'sin_isbn'}}
        self.assertEqual(su.cola_impresos(impresos, hechos, HOY), ['B0CERCANO1', 'B0LEJANO01', 'B0RECIENTE'])

    def test_ficha_con_isbn_lleva_la_fila_al_fondo_y_al_libro(self):
        isbn = isbn13_de('842000077')
        al._escribir(al.IMPRESOS_B0, {'B0H8Z34ZBR': self.fila('B0H8Z34ZBR', '2027-02-01')})
        s = self.sueltos({'https://www.amazon.es/dp/B0H8Z34ZBR': (200, {**ficha(isbn), 'url': 'https://www.amazon.es/dp/B0H8Z34ZBR'})})
        self.assertEqual(s.poner_cola([], HOY), 1)
        self.assertTrue(s.pendiente(HOY))
        self.assertEqual(s.turno(HOY), 'isbn')
        fila = al.leer_fondo()[isbn]
        self.assertEqual((fila['asin'], fila['formato'], fila['precio_centimos'], fila['fecha']),
                         ('B0H8Z34ZBR', 'Tapa dura', 2490, '2027-02-01'))
        self.assertEqual(fila['nodos'], ['599364031', '900002031'])
        self.assertEqual(s.poner_cola([], HOY), 0)  # al rehacer la cola sale también de IMPRESOS_B0
        self.assertEqual(json.loads(al.IMPRESOS_B0.read_text(encoding='utf-8')), {})
        self.assertEqual(json.loads(su.HECHOS.read_text(encoding='utf-8'))['B0H8Z34ZBR']['estado'], 'isbn')
        self.assertFalse(s.pendiente(HOY))
        # Por el camino de siempre: la fila del fondo da el registro del listado del libro con ese ISBN.
        b = libro(1, '842000077')
        registros = aplicar.combinar({}, aplicar.filas_locales(), [b], aplicar.arbol_local())
        self.assertEqual(registros[b['id']]['asin'], 'B0H8Z34ZBR')

    def test_sin_isbn_o_isbn_roto_no_escribe_y_captcha_frena(self):
        al._escribir(al.IMPRESOS_B0, {'B0SINISBN1': self.fila('B0SINISBN1', '2027-02-01'),
                                      'B0ROTO0001': self.fila('B0ROTO0001', '2027-02-02')})
        bueno = isbn13_de('842000077')
        roto = {'detalles': {'ISBN-13': bueno[:-1] + str((int(bueno[-1]) + 1) % 10)}, 'migas': [], 'migas_nodos': []}
        s = self.sueltos({'https://www.amazon.es/dp/B0SINISBN1': (200, {'detalles': {}}),
                          'https://www.amazon.es/dp/B0ROTO0001': (200, roto)})
        s.poner_cola([], HOY)
        self.assertEqual([s.turno(HOY), s.turno(HOY)], ['sin_isbn', 'sin_isbn'])
        self.assertFalse(al.FONDO.exists())
        s = self.sueltos({'https://www.amazon.es/dp/B0CAPTCHA1': (429, {})})
        al._escribir(al.IMPRESOS_B0, {'B0CAPTCHA1': self.fila('B0CAPTCHA1', '2027-02-01')})
        s.poner_cola([], HOY)
        self.assertEqual(s.turno(HOY), 'captcha')
        self.assertEqual(s.impresos, ['B0CAPTCHA1'])

    def test_solo_lo_cercano_o_futuro_pasa_delante_de_las_fichas(self):
        for fecha, delante in (('2027-06-03', True), (HOY, True), ('2026-12-15', True), ('2026-11-01', False)):
            al._escribir(al.IMPRESOS_B0, {'B0H8Z34ZBR': self.fila('B0H8Z34ZBR', fecha)})
            s = self.sueltos({})
            s.poner_cola([], HOY)
            self.assertEqual(s.impreso_cercano(HOY), delante, fecha)
        self.assertFalse(self.sueltos({}).impreso_cercano(HOY))

    def test_impresos_van_antes_que_los_isbn_sin_ruta(self):
        b = libro(1, '842000001')
        al._escribir(al.IMPRESOS_B0, {'B0H8Z34ZBR': self.fila('B0H8Z34ZBR', '2027-02-01')})
        s = self.sueltos({})
        self.assertEqual(s.poner_cola([b], HOY), 2)
        self.assertEqual(s.turno(HOY), 'sin_isbn')
        self.assertEqual(s.lector.urls, ['https://www.amazon.es/dp/B0H8Z34ZBR'])
        self.assertEqual(s.pendientes, [b['isbn13']])


class Bucle(unittest.TestCase):
    def cargar_auditoria(self):
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_sueltos',
                                                      Path(al.__file__).with_name('reading-amazon-audit.py'))
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        return audit

    def correr(self, books, resultados, cercano=False):
        audit = self.cargar_auditoria()
        hechos, vueltas = [], iter(range(4))

        class SueltosFalso:
            def __init__(self):
                self.colas = []

            def poner_cola(self, libros, hoy, registros):
                self.colas.append(len(libros))

            def pendiente(self, hoy):
                return bool(resultados)

            def impreso_cercano(self, hoy):
                return cercano and bool(resultados)

            def turno(self, hoy):
                hechos.append('suelto')
                return resultados.pop(0)

        def sleep(segundos):
            hechos.append(('espera', segundos))
            if next(vueltas, None) is None:
                raise StopIteration

        def audit_book(book, fetch, day):
            hechos.append('ficha')
            return {'estado': 'ok', 'amazon': [], 'faltan': [], 'fecha': day}

        sueltos = SueltosFalso()
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, 'RECORD', Path(tmp) / 'r.json'), \
                patch.object(audit, 'git'), patch.object(audit, 'publicados_en_main', return_value={}), \
                patch.object(audit.catalogue_store, 'from_git', return_value={'libros': books}), \
                patch.object(audit, 'due', return_value=books), patch.object(audit, 'audit_book', side_effect=audit_book), \
                patch.object(audit, 'pausa', return_value=5), patch.object(audit.time, 'sleep', side_effect=sleep):
            with self.assertRaises(StopIteration):
                audit.loop(SimpleNamespace(hours=1, publish_at=[]), lambda url: '', None, None, sueltos)
        return hechos, sueltos

    def test_con_fichas_por_leer_la_cola_espera(self):
        hechos, sueltos = self.correr([{'id': 'a', 'estado': 'publicado'}], ['ruta'])
        self.assertNotIn('suelto', hechos)
        self.assertEqual(sueltos.colas, [1])

    def test_un_impreso_cercano_se_intercala_con_las_fichas(self):
        hechos, _ = self.correr([{'id': 'a', 'estado': 'publicado'}], ['isbn', 'isbn'], cercano=True)
        self.assertEqual([h for h in hechos if h in ('suelto', 'ficha')][:4], ['suelto', 'ficha', 'suelto', 'ficha'])

    def test_sin_otra_cosa_que_hacer_la_cola_avanza_sin_tope_y_el_captcha_frena(self):
        hechos, _ = self.correr([], ['ruta', 'captcha', 'sin_ficha'])
        self.assertEqual(hechos[:6], ['suelto', ('espera', 5), 'suelto', ('espera', 300), 'suelto', ('espera', 5)])


if __name__ == '__main__':
    unittest.main()
