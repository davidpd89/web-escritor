"""Barredor de listados de Amazon (scripts/amazon_listados.py) y su paso a la cola de altas, con páginas sintéticas."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_listados as al  # noqa: E402
import catalogo_amazon as ca  # noqa: E402


def isbn10(stem):
    """Completa un ISBN-10 de 9 dígitos con su dígito de control."""
    check = (11 - sum((10 - i) * int(d) for i, d in enumerate(stem)) % 11) % 11
    return stem + ('X' if check == 10 else str(check))


def isbn13_de(stem):
    full = '978' + stem
    return full + str((10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(full)) % 10) % 10)


def tarjeta(stem, fecha='3 de enero de 2027', patrocinado=False, asin=None, formatos=None):
    asin = asin or isbn10(stem)
    return {'asin': asin, 'patrocinado': patrocinado, 'titulo': f'Libro {stem}',
            'autores': [{'nombre': 'Ana Pruebas', 'id': 'B0PRUEBA01'}], 'fecha': fecha,
            'formatos': formatos if formatos is not None else [
                {'asin': asin, 'nombre': 'Tapa blanda', 'precio': '18,00', 'pvp': '18,95'}],
            'valoracion': '4,5', 'imagen': 'imgX'}


def pagina(tarjetas, pagina=1, ultima=3, siguiente=True, departamentos=(), captcha=False):
    return {'captcha': captcha, 'sin_resultados': False, 'pagina': pagina, 'ultima_pagina': ultima,
            'siguiente': siguiente, 'tarjetas': tarjetas, 'departamentos': list(departamentos)}


class Analisis(unittest.TestCase):
    def test_nada_de_la_tarjeta_se_pierde(self):
        """25/12/2026: se perdían los autores sin página propia, la edad, la segunda mano y el precio en suscripción."""
        t = tarjeta('846666666', formatos=[
            {'asin': isbn10('846666666'), 'nombre': 'Tapa blanda', 'precio': '18,00', 'pvp': '18,95'},
            {'asin': 'B0KINDLE06', 'nombre': 'Versión Kindle', 'precio': '6,99', 'pvp': None, 'suscripcion': True},
            {'asin': 'B0AUDIO006', 'nombre': 'Audiolibro', 'precio': '13,29', 'pvp': None, 'tachado': '18,99'}])
        t.update(autores=[{'nombre': 'Ana Pruebas', 'id': 'B0PRUEBA01'}, {'nombre': 'Luis Sin Página', 'id': None}],
                 edad='Edad sugerida por los clientes: De 2 a 4 años', otras_ofertas='20,66 €(12+ ofertas usadas y nuevas)')
        fila = al.libros(pagina([t]), '1', '2026-12-25')[0][isbn13_de('846666666')]
        self.assertEqual(fila['autores'], [{'nombre': 'Ana Pruebas', 'id': 'B0PRUEBA01'}, {'nombre': 'Luis Sin Página'}])
        self.assertEqual((fila['edad'], fila['segunda_mano_centimos']), ('Edad sugerida por los clientes: De 2 a 4 años', 2066))
        kindle, audio = fila['formatos'][1:]
        self.assertEqual((kindle['precio_centimos'], kindle['suscripcion']), (699, True))
        self.assertEqual((audio['precio_centimos'], audio['tachado_centimos']), (1329, 1899))
        self.assertNotIn('suscripcion', audio)

    def test_segunda_mano(self):
        self.assertEqual(al.segunda_mano('1.020,66 €(12 ofertas usadas y nuevas)'), 102066)
        for nada in (None, '', '15,00 €(3 ofertas nuevas)'):
            self.assertIsNone(al.segunda_mano(nada))

    def test_fecha_en_castellano(self):
        self.assertEqual(al.fecha_iso('3 de marzo de 2027'), '2027-03-03')
        self.assertEqual(al.fecha_iso('30 de febrero de 2027'), None)
        self.assertEqual(al.fecha_iso('3 de marzzo de 2027'), None)
        self.assertEqual(al.fecha_iso(None), None)

    def test_asin_impreso_es_isbn(self):
        self.assertEqual(al.isbn_de_asin(isbn10('841234567')), isbn13_de('841234567'))
        self.assertIsNone(al.isbn_de_asin('B0ABCDEFGH'))
        self.assertIsNone(al.isbn_de_asin('8412345670' if isbn10('841234567')[-1] != '0' else '8412345671'))

    def test_tarjetas_a_filas(self):
        kindle = tarjeta('841111111', asin='B0KINDLE01', formatos=[
            {'asin': 'B0KINDLE01', 'nombre': 'Versión Kindle', 'precio': '8,54', 'pvp': '8,99'},
            {'asin': isbn10('841111111'), 'nombre': 'Tapa dura', 'precio': '1.018,00', 'pvp': None}])
        datos = pagina([tarjeta('842222222'), tarjeta('843333333', patrocinado=True), kindle,
                        tarjeta('844444444', asin='B0SOLOKIN1', formatos=[]), tarjeta('845555555', fecha=None)])
        filas, cuenta = al.libros(datos, '599364031', '2026-12-21')
        self.assertEqual(sorted(filas), sorted(isbn13_de(s) for s in ('842222222', '841111111', '845555555')))
        fila = filas[isbn13_de('842222222')]
        self.assertEqual((fila['fecha'], fila['precio_centimos'], fila['pvp_centimos'], fila['formato']),
                         ('2027-01-03', 1800, 1895, 'Tapa blanda'))
        self.assertEqual(fila['autores'], [{'nombre': 'Ana Pruebas', 'id': 'B0PRUEBA01'}])
        self.assertEqual(filas[isbn13_de('841111111')]['precio_centimos'], 101800)
        self.assertEqual(cuenta, {'solo_digital': 1, 'sin_fecha': 1, 'impreso_sin_isbn': 0})
        self.assertEqual(fila['nodos'], ['599364031'])
        self.assertNotIn('formatos', fila)
        self.assertEqual([f['nombre'] for f in filas[isbn13_de('841111111')]['formatos']], ['Versión Kindle', 'Tapa dura'])

    def test_tapa_con_asin_b0_no_es_solo_digital(self):
        # 21/12: una tapa dura de 2028 con ASIN B0H8Z34ZBR; el listado no da su ISBN. Va a `impresos` (cola del lector).
        tapa = tarjeta('848888888', asin='B0H8Z34ZBR', fecha='3 de enero de 2028', formatos=[
            {'asin': 'B0H8Z34ZBR', 'nombre': 'Tapa dura', 'precio': '24,90', 'pvp': '24,90'},
            {'asin': 'B0KINDLE09', 'nombre': 'Versión Kindle', 'precio': '9,99'}])
        kindle = tarjeta('849999999', asin='B0KINDLE08', formatos=[
            {'asin': 'B0KINDLE08', 'nombre': 'Versión Kindle', 'precio': '4,99'},
            {'asin': 'B0AUDIBLE8', 'nombre': 'Audiolibro', 'precio': '0,00'}])
        impresos = {}
        filas, cuenta = al.libros(pagina([tapa, kindle]), '599364031', '2026-12-21', impresos)
        self.assertEqual(filas, {})
        self.assertEqual(cuenta, {'solo_digital': 1, 'sin_fecha': 0, 'impreso_sin_isbn': 1})
        fila = impresos['B0H8Z34ZBR']
        self.assertEqual((fila['asin'], fila['formato'], fila['fecha'], fila['precio_centimos'], fila['nodos']),
                         ('B0H8Z34ZBR', 'Tapa dura', '2028-01-03', 2490, ['599364031']))
        self.assertEqual(al.libros(pagina([tapa]), '1', '2026-12-21')[1]['impreso_sin_isbn'], 1)  # sin dict: solo cuenta
        self.assertIsNone(al.impreso_b0([{'asin': 'B0KINDLE08', 'nombre': 'Versión Kindle'}]))
        self.assertEqual(al.impreso_b0([{'asin': 'B0BOLSILL1', 'nombre': 'Libro de bolsillo'}]), 'B0BOLSILL1')

    def test_guardar_impresos_suma_nodos(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'impresos.json'
            al.guardar_impresos({'B0H8Z34ZBR': {'asin': 'B0H8Z34ZBR', 'nodos': ['1'], 'fecha': '2026-12-01', 'visto': '2026-12-20'}}, path, '2026-12-21')
            al.guardar_impresos({'B0H8Z34ZBR': {'asin': 'B0H8Z34ZBR', 'nodos': ['2'], 'fecha': '2026-12-01', 'visto': '2026-12-21'}}, path, '2026-12-21')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')),
                             {'B0H8Z34ZBR': {'asin': 'B0H8Z34ZBR', 'nodos': ['1', '2'], 'fecha': '2026-12-01',
                                             'visto': '2026-12-21'}})

    def test_solo_se_guardan_los_impresos_que_la_cola_puede_abrir(self):
        """25/12/2026: 218.000 filas desde 1993 (117 MB) reescritas en cada página de listado; útiles, 27.600."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'impresos.json'
            path.write_text(json.dumps({'B0VIEJO': {'fecha': '1993-12-06'}, 'B0NUEVO': {'fecha': '2026-12-01'}}), encoding='utf-8')
            antes = path.stat().st_mtime_ns
            al.guardar_impresos({'B0OTRO': {'fecha': '2019-01-01'}, 'B0SIN': {}}, path, '2026-12-21')
            self.assertEqual(path.stat().st_mtime_ns, antes, 'una página sin nada útil no reescribe el fichero')
            al.guardar_impresos({'B0MAS': {'fecha': '2027-02-01'}}, path, '2026-12-21')
            self.assertEqual(sorted(json.loads(path.read_text(encoding='utf-8'))), ['B0MAS', 'B0NUEVO'])

    def test_opiniones(self):
        self.assertEqual([al.opiniones(t) for t in ('497', '1,2 mil', '20.345', '3 mil', '', None, 'muchas')],
                         [497, 1200, 20345, 3000, None, None, None])

    def test_insignia_edicion_y_opiniones_en_la_fila(self):
        especial = dict(tarjeta('846666666'), titulo='El ladrón (Edición especial con cantos tintados)',
                        insignia='Más vendido', insignia_tipo='BEST_SELLER', insignia_en='Misterio violento',
                        opiniones='1,2 mil', opciones='Opciones: 3 formatos')
        fila = al.libros(pagina([especial, tarjeta('847777777')]), '902486031', '2026-12-21')[0]
        self.assertEqual((fila[isbn13_de('846666666')]['insignia'], fila[isbn13_de('846666666')]['opiniones'],
                          fila[isbn13_de('846666666')]['edicion']), ('Más vendido', 1200, 'edición especial'))
        self.assertEqual((fila[isbn13_de('846666666')]['insignia_tipo'], fila[isbn13_de('846666666')]['insignia_en']),
                         ('BEST_SELLER', 'Misterio violento'))
        self.assertFalse({'insignia', 'opiniones', 'edicion'} & set(fila[isbn13_de('847777777')]))


class Barrido(unittest.TestCase):
    HOY = '2026-12-21'

    def setUp(self):
        sin_arbol = patch.object(al, 'ARBOL_BARRIDO', Path(tempfile.gettempdir()) / 'no-hay-arbol-barrido.json')
        sin_arbol.start()
        self.addCleanup(sin_arbol.stop)

    def estado(self):
        return al.preparar({}, self.HOY)

    def test_una_tarjeta_vieja_no_corta_la_hoja(self):
        estado = self.estado()
        datos = pagina([tarjeta('842222222'), tarjeta('843333333'), tarjeta('844444444', '1 de enero de 2001')])
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, datos, self.HOY), 'sigue')

    def test_sin_partidos_siembra_el_arbol_del_barrido(self):
        with tempfile.TemporaryDirectory() as tmp:
            arbol = Path(tmp) / 'arbol.json'
            arbol.write_text(json.dumps({al.BOOKS_NODE: {'padre': None}, '11': {'padre': al.BOOKS_NODE},
                                         '111': {'padre': '11'}, '112': {'padre': '11'}, '12': {'padre': al.BOOKS_NODE}}),
                             encoding='utf-8')
            with patch.object(al, 'ARBOL_BARRIDO', arbol):
                # Mismo día, estado perdido con la raíz ya cortada: se siembra y se vuelve a empezar por las hojas.
                estado = {'dia': self.HOY, 'trozos': {al.BOOKS_NODE: {'pagina': 2, 'hecho': 'corte'}}}
                self.assertEqual(list(al.preparar(estado, self.HOY)['trozos']), ['12', '111', '112'])
                self.assertEqual(list(al.preparar_fondo(estado, self.HOY)['trozos']), ['12', '111', '112'])
                # Con partidos propios no se toca nada.
                self.assertFalse(al.sembrar(estado))

    def test_avanza_hasta_el_corte(self):
        estado = self.estado()
        self.assertEqual(al.siguiente(estado), (al.BOOKS_NODE, 1))
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, pagina([tarjeta('842222222')]), self.HOY), 'sigue')
        self.assertEqual(al.siguiente(estado), (al.BOOKS_NODE, 2))
        viejo = pagina([tarjeta('842222222', '20 de diciembre de 2026'), tarjeta('843333333', '1 de diciembre de 2026'),
                        tarjeta('844444444', '2 de diciembre de 2026')], 2)
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, viejo, self.HOY), 'fin')
        self.assertIsNone(al.siguiente(estado))

    def test_patrocinadas_viejas_no_cortan(self):
        estado = self.estado()
        datos = pagina([tarjeta('842222222'), tarjeta('843333333', '1 de enero de 2001', patrocinado=True)])
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, datos, self.HOY), 'sigue')

    def test_captcha_no_mueve_el_trozo(self):
        estado = self.estado()
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, pagina([], captcha=True), self.HOY), 'captcha')
        self.assertEqual(al.siguiente(estado), (al.BOOKS_NODE, 1))

    def test_tope_parte_en_hijos_y_al_dia_siguiente_se_recorren(self):
        estado = self.estado()
        deps = [{'nombre': 'Libros', 'nodo': al.BOOKS_NODE}, {'nombre': 'Arte', 'nodo': '11'}, {'nombre': 'Fantasía', 'nodo': '12'}]
        tope = pagina([tarjeta('842222222')], pagina=al.TOPE_PAGINAS, ultima=al.TOPE_PAGINAS, siguiente=True, departamentos=deps)
        estado['trozos'][al.BOOKS_NODE]['pagina'] = al.TOPE_PAGINAS
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, tope, self.HOY), 'partido')
        self.assertEqual(al.siguiente(estado), ('11', 1))
        manana = al.preparar(estado, '2026-12-22')
        self.assertEqual(sorted(manana['trozos']), ['11', '12'])
        # El panel de un hijo repite al padre y a sí mismo: no se parte en bucle.
        manana['trozos']['11']['pagina'] = al.TOPE_PAGINAS
        self.assertEqual(al.avanzar(manana, '11', dict(tope, departamentos=deps + [{'nombre': 'Pintura', 'nodo': '111'}]),
                                    '2026-12-22'), 'partido')
        self.assertEqual(estado['partidos']['11'], ['111'])

    def test_trozo_corto_termina(self):
        estado = self.estado()
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, pagina([tarjeta('842222222')], 1, 1, False), self.HOY), 'fin')

    def test_fusionar_conserva_lo_mas_reciente_y_olvida_lo_viejo(self):
        viejo = {'a': {'visto': '2026-12-01', 'fecha': '2027-01-01', 'titulo': 'viejo'},
                 'b': {'visto': '2026-10-01', 'fecha': '2026-09-01'},
                 'c': {'visto': '2026-10-01', 'fecha': '2027-05-01'}}
        junto = al.fusionar(viejo, {'a': {'visto': '2026-12-21', 'fecha': '2027-01-01', 'titulo': 'nuevo'}}, self.HOY)
        self.assertEqual(sorted(junto), ['a', 'c'])
        self.assertEqual(junto['a']['titulo'], 'nuevo')

    def test_fusionar_suma_departamentos(self):
        viejo = {'a': {'visto': '2026-12-21', 'nodos': ['12', '599364031']}}
        junto = al.fusionar(viejo, {'a': {'visto': '2026-12-21', 'nodos': ['902486031'], 'titulo': 't'}}, self.HOY)
        self.assertEqual(junto['a']['nodos'], ['12', '599364031', '902486031'])
        self.assertEqual(junto['a']['titulo'], 't')
        # Una fila vieja que llega tarde no pisa los datos nuevos, pero aporta su departamento.
        tarde = al.fusionar(junto, {'a': {'visto': '2026-12-01', 'nodos': ['77'], 'titulo': 'viejo'}}, self.HOY)
        self.assertEqual((tarde['a']['titulo'], tarde['a']['nodos']), ('t', ['12', '599364031', '77', '902486031']))
        self.assertEqual(viejo['a']['nodos'], ['12', '599364031'])


class LectorFalso:
    def __init__(self, paginas):
        self.paginas, self.urls, self.ws = list(paginas), [], object()

    def cargar(self, url):
        self.urls.append(url)

    def evaluar(self, js):
        return json.dumps(self.paginas.pop(0))

    def cerrar(self):
        self.ws = None


class Turnos(unittest.TestCase):
    def test_turnos_y_ficheros(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(al, 'ESTADO', Path(tmp) / 'estado.json'), patch.object(al, 'SALIDA', Path(tmp) / 'l.json'), \
                    patch.object(al, 'MAS_VENDIDOS', Path(tmp) / 'mv.json'):
                lector = LectorFalso([pagina([tarjeta('842222222')]),
                                      pagina([tarjeta('843333333', '1 de diciembre de 2026')], 2),
                                      pagina([tarjeta('844444444')], 1, 1, False)])  # trozo de más vendidos
                barredor = al.Barredor(lector, extractor='js', pausa=(0, 0))
                self.assertTrue(barredor.pendiente('2026-12-21'))
                self.assertEqual(barredor.turno('2026-12-21'), 'sigue')
                self.assertEqual(barredor.turno('2026-12-21'), 'fin')
                self.assertEqual(barredor.turno('2026-12-21'), 'fin')
                self.assertIsNone(barredor.turno('2026-12-21'))
                self.assertIn('page=2', lector.urls[1])
                self.assertIn('date-desc-rank', lector.urls[0])
                self.assertNotIn('&s=', lector.urls[2])
                guardado = json.loads((Path(tmp) / 'l.json').read_text(encoding='utf-8'))
                self.assertEqual(len(guardado), 2)
                estado = json.loads((Path(tmp) / 'estado.json').read_text(encoding='utf-8'))
                self.assertEqual(estado['recuento']['paginas'], 2)


class BarredorFalso:
    def __init__(self, turnos):
        self.turnos, self.publicados = list(turnos), []

    def pendiente(self, hoy):
        return bool(self.turnos)

    def turno(self, hoy):
        return self.turnos.pop(0)

    def publicar(self, forzar=False):
        self.publicados.append(forzar)


class BucleIntercalado(unittest.TestCase):
    def test_ficha_y_listado_se_turnan(self):
        import importlib.util
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_listados',
                                                      Path(al.__file__).with_name('reading-amazon-audit.py'))
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        hechos, vueltas = [], iter(range(5))
        books = [{'id': 'a', 'estado': 'publicado'}]

        def sleep(_):
            if next(vueltas, None) is None:
                raise StopIteration

        def audit_book(book, fetch, day):
            hechos.append('ficha')
            return {'estado': 'ok', 'amazon': [], 'faltan': [], 'fecha': day}

        barredor = BarredorFalso(['sigue', 'fin'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, 'RECORD', Path(tmp) / 'r.json'), \
                patch.object(audit, 'git'), patch.object(audit, 'publicados_en_main', return_value={}), \
                patch.object(audit.catalogue_store, 'from_git', return_value={'libros': books}), \
                patch.object(audit, 'due', return_value=books), patch.object(audit, 'audit_book', side_effect=audit_book), \
                patch.object(audit.time, 'sleep', side_effect=sleep), \
                patch.object(barredor, 'turno', side_effect=lambda hoy: hechos.append('listado') or barredor.turnos.pop(0)):
            with self.assertRaises(StopIteration):
                audit.loop(SimpleNamespace(hours=1, publish_at=[]), lambda url: '', barredor)
        self.assertEqual(hechos[:4], ['listado', 'ficha', 'listado', 'ficha'])
        self.assertEqual(barredor.publicados[:2], [False, True])  # al acabar el barrido se publica sin esperar la hora
        # con las novedades leídas, los turnos de listado siguen llamando a publicar (importa el barrido rápido cada
        # IMPORTAR_CADA y sube cada hora), sin forzar
        self.assertNotIn(True, barredor.publicados[2:])


class SemillasAmazonListados(unittest.TestCase):
    def test_a_la_cola_con_fecha_dentro_de_la_ventana(self):
        nuevo, conocido, lejano, sin_fecha = (isbn13_de(s) for s in ('842222222', '843333333', '844444444', '845555555'))
        listado = {nuevo: {'fecha': '2027-01-03', 'visto': '2026-12-21'}, conocido: {'fecha': '2027-01-03'},
                   lejano: {'fecha': '2028-06-01'}, sin_fecha: {'fecha': None}}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'amazon-listados.json').write_text(json.dumps(listado), encoding='utf-8')
            out = ca.semillas_amazon_listados('2026-12-21', {conocido})
            cola = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))['cola']
            again = ca.semillas_amazon_listados('2026-12-21', {conocido})
        self.assertEqual(sorted(cola), sorted([nuevo, sin_fecha]))
        self.assertEqual(cola[nuevo]['fecha'], '2027-01-03')
        self.assertEqual(cola[nuevo]['fuente'], 'amazon-listados')
        self.assertEqual((out['nuevas'], out['fuera_de_ventana'], out['en_catalogo']), (2, 1, 1))
        self.assertEqual(again['nuevas'], 0)

    def test_sin_listado(self):
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            self.assertEqual(ca.semillas_amazon_listados('2026-12-21', set()), {'sin_listado': True})


class SemillasAmazonAutores(unittest.TestCase):
    def test_libros_del_autor_a_la_cola_sin_los_conocidos_ni_los_ingleses(self):
        nuevo, conocido, ya_en_cola = (isbn13_de(s) for s in ('842222222', '843333333', '845555555'))
        ingles = isbn13_de('014303943')
        autores = {'B000AQ01G2': {'leido': '2026-12-21', 'libros': [
            {'asin': '842222222X', 'isbn13': nuevo}, {'asin': 'B0KINDLE01'}, {'isbn13': conocido}, {'isbn13': ingles}]},
            'B01DLY0UWY': {'libros': [{'isbn13': nuevo}, {'isbn13': ya_en_cola}]}, 'B000000000': {}}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'amazon-autores.json').write_text(json.dumps(autores), encoding='utf-8')
            (Path(tmp) / 'semillas.json').write_text(json.dumps({'cola': {ya_en_cola: {'fuente': 'autor', 'fecha': '2027-01-01'}}}),
                                                     encoding='utf-8')
            out = ca.semillas_amazon_autores('2026-12-21', {conocido})
            cola = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))['cola']
            again = ca.semillas_amazon_autores('2026-12-21', {conocido})
        self.assertEqual(sorted(cola), sorted([nuevo, ya_en_cola]))
        self.assertEqual((cola[nuevo]['fuente'], cola[nuevo]['escalon']), ('amazon-autores', ca.ESCALON_AUTOR_CON_FICHA))
        self.assertEqual(cola[ya_en_cola], {'fuente': 'autor', 'fecha': '2027-01-01'})
        self.assertEqual(out, {'vistos': 4, 'en_catalogo': 1, 'nuevas': 1, 'en_ingles': 1})
        self.assertEqual(again['nuevas'], 0)

    def test_sin_autores(self):
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            self.assertEqual(ca.semillas_amazon_autores('2026-12-21', set()), {'sin_autores': True})


if __name__ == '__main__':
    unittest.main()
