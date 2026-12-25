"""Fase 3 de la carga: las fichas de Amazon ya leídas se publican con las reglas de siempre, sin buscar libros."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_fichas_completas as fc  # noqa: E402
import catalogo_amazon as ca  # noqa: E402
import catalogo_estado  # noqa: E402
from amazon_ficha_item import FICHERO, listo  # noqa: E402
from reading_amazon_market import api_cover_url  # noqa: E402

HOY, ISBN, ASIN = '2026-12-25', '9788491296027', '8491296026'
ARBOL = {'1': {'nombre': 'Libros', 'padre': None}, '2': {'nombre': 'Policíaca, negra y suspense', 'padre': '1'}}


def bloque(**cambios):
    return {'titulo': 'Espinas de prueba (SUMA)', 'portada': '81uCNz6yBLL', 'precio': '21,75 €', 'pvp': '22,90', 'disponibilidad': 'En stock',
            'firma': [{'nombre': 'Ruiz, Ana', 'rol': 'Autor', 'id': None}, {'nombre': 'Luis Gil', 'rol': 'Traductor', 'id': None}],
            'migas': ['Libros', 'Literatura y ficción', 'Ficción por género', 'Vida urbana'],
            'formatos': [{'nombre': 'Tapa blanda', 'asin': ASIN, 'precio': '21,75 €', 'seleccionado': True, 'texto': ''},
                         {'nombre': 'Versión Kindle', 'asin': 'B0H7YHH8P6', 'precio': '9,99 €', 'texto': ''},
                         {'nombre': 'Audiolibro', 'asin': 'B0AUDIO001', 'precio': '0,00 €', 'socio': True, 'texto': ''}],
            'detalles': {'Editorial': 'SUMA', 'Fecha de publicación': '8 enero 2027', 'Idioma': 'Español', 'ISBN-13': '978-8491296027',
                         'Longitud de impresión': '416 páginas', 'Libro 1 de 3': 'Serie de prueba', 'Peso del producto': '520 g'},
            'sinopsis': 'Una mujer vuelve al pueblo del que huyó y encuentra una caja con su nombre.\n\nNadie en la casa recuerda haberla dejado allí.',
            'opiniones': [{'texto': 'SECRETO de lector'}], 'bio_editorial': 'SECRETO de biografía', **cambios}


class Conversion(unittest.TestCase):
    def test_la_ficha_pasa_por_las_reglas_de_la_carga(self):
        datos = listo(ISBN, ASIN, bloque())
        record = ca.to_record({**datos, 'ruta': []}, HOY)
        self.assertEqual((record['isbn13'], record['titulo'], record['autores'], record['editorial'], record['formato_edicion']),
                         (ISBN, 'Espinas de prueba (SUMA)', ['Ana Ruiz'], 'SUMA', 'tapa-blanda'))
        self.assertEqual((record['fecha_publicacion_edicion'], record['numero_paginas']), ('2027-01-08', 416))
        self.assertEqual(record['materias'], ['Narrativa contemporánea'])
        self.assertEqual(api_cover_url(datos['item']), 'https://m.media-amazon.com/images/I/81uCNz6yBLL.jpg')
        self.assertEqual(datos['extra']['sinopsis_completa'].count('\n\n'), 1)
        self.assertEqual((datos['ficha']['saga']['numero'], datos['ficha']['peso_g'], datos['ficha']['traductores']), (1, 520, ['Luis Gil']))

    def test_precios_de_papel_y_kindle_y_nunca_el_de_socio(self):
        datos = listo(ISBN, ASIN, bloque())
        libro = {'id': 'x', 'titulo': 'Espinas de prueba', 'autores': ['Ana Ruiz'], 'isbn13': ISBN, 'formato_edicion': 'tapa-blanda'}
        ahora = ca.datetime.now(ca.timezone.utc)
        ofertas = {o['formato']: o['precio_centimos'] for i in (datos['item'], *datos['otras'])
                   for o in ca.select_offers(libro, {'searchResult': {'items': [i]}}, 'tag-21', ahora)}
        self.assertEqual(ofertas, {'tapa-blanda': 2175, 'ebook': 999})

    def test_lo_que_solo_venden_terceros_no_lleva_precio(self):
        datos = listo(ISBN, ASIN, bloque(disponibilidad='Disponible a través de otros vendedores'))
        self.assertNotIn('offersV2', datos['item'])

    def test_un_solo_formato_toma_la_encuadernacion_del_listado(self):
        datos = listo(ISBN, ASIN, bloque(formatos=[]), {'formato': 'Tapa dura', 'nodos': ['2']}, ARBOL)
        self.assertEqual(ca.to_record({**datos, 'ruta': []}, HOY)['formato_edicion'], 'tapa-dura')
        self.assertIn('Policíaca, negra y suspense', datos['categorias'])

    def test_la_imagen_no_disponible_no_es_una_portada(self):
        self.assertIsNone(api_cover_url(listo(ISBN, ASIN, bloque(portada='01GmVhVRioL'), {'imagen': '01GmVhVRioL'})['item']))

    def test_no_viajan_opiniones_ni_biografias(self):
        self.assertNotIn('SECRETO', json.dumps(listo(ISBN, ASIN, bloque()), ensure_ascii=False))

    def test_materia_de_rutas(self):
        self.assertEqual(ca.materia_de_rutas(['Consulta']), [])
        self.assertEqual(ca.materia_de_rutas(['Libros de texto']), [])
        self.assertEqual(ca.materia_de_rutas(None), [])


class Carga(unittest.TestCase):
    def carpeta(self, tmp, datos):
        if datos is not None:
            (Path(tmp) / FICHERO).write_text(json.dumps(datos), encoding='utf-8')
        return mock.patch.object(ca, 'WORK', Path(tmp))

    def test_solo_los_que_no_estan_y_none_si_no_hay_o_es_viejo(self):
        libros = {'1': {'item': {}}, '2': {'item': {}}, '3': 'roto'}
        for datos, espera in (({'generado': HOY, 'libros': libros}, 1), ({'generado': '2026-12-20', 'libros': libros}, None),
                              (None, None), ({'generado': HOY}, None), ({'generado': HOY, 'libros': {}}, 0)):
            with self.subTest(datos=datos), tempfile.TemporaryDirectory() as tmp, self.carpeta(tmp, datos):
                listas = ca.fichas_listas(HOY, {'1'})
                self.assertEqual(None if listas is None else len(listas), espera)

    def test_con_fichas_no_se_busca_nada(self):
        buscadores = ('reintentar', 'semillas_fechas', 'semillas_ttl', 'semillas_mas_vendidos', 'semillas_autores', 'por_isbn', 'por_sellos')
        entrada = {**listo(ISBN, ASIN, bloque()), 'leida': HOY}
        with tempfile.TemporaryDirectory() as tmp, self.carpeta(tmp, {'generado': HOY, 'libros': {ISBN: entrada}}), \
                mock.patch.multiple(ca, **{b: mock.DEFAULT for b in buscadores}) as nada, \
                mock.patch.object(ca, 'config', return_value=('tag-21', {'altas_de_fichas': True})), \
                mock.patch.object(ca, 'guardar_informe_artefacto'), \
                mock.patch.object(ca.catalogue_store, 'load', return_value={'libros': [], 'categorias': [], 'libro_categorias': []}):
            self.assertEqual(ca.main(['descargar', '--dia', HOY]), 0)
            raw = [json.loads(x) for x in (Path(tmp) / 'raw' / f'{HOY}.jsonl').read_text(encoding='utf-8').splitlines()]
            resultado = ca.transformar(HOY, ca.catalogue_store.load(), write_pending=False)
            candidatos = json.loads((Path(tmp) / f'candidatos-{HOY}.json').read_text(encoding='utf-8'))
        self.assertEqual([m for m in nada if nada[m].called], [])
        self.assertEqual((len(raw), resultado['candidatos']), (1, 1))
        self.assertEqual((candidatos[0]['leida'], [i['asin'] for i in candidatos[0]['otras_ediciones']]), (HOY, ['B0H7YHH8P6']))
        self.assertTrue(candidatos[0]['sinopsis_breve'])

    def test_la_ficha_llega_al_libro(self):
        libro = {'id': 'x', 'isbn13': ISBN, 'titulo': 'Espinas'}
        datos = listo(ISBN, ASIN, bloque())
        ca.ficha_al_libro(libro, {'asin': ASIN, 'ficha': datos['ficha'], 'categorias': datos['categorias']}, HOY)
        self.assertEqual((libro['saga_amazon']['numero'], libro['peso_g']), (1, 520))
        self.assertEqual(libro['categorias_amazon'], ['Literatura y ficción > Ficción por género > Vida urbana'])


class Publicacion(unittest.TestCase):
    def test_sube_solo_los_leidos_que_no_estan_en_la_web_una_vez_por_hora(self):
        self.assertIn(FICHERO, catalogo_estado.AJENOS)
        with tempfile.TemporaryDirectory() as tmp:
            n = fc.Nuevos(None, tmp, dict)
            for isbn, asin, estado in ((ISBN, ASIN, 'leido'), ('9788400000001', 'B000000001', 'leido'), ('9788400000002', 'B000000002', 'espera')):
                n.almacen.guardar(asin, bloque(), HOY, entera=True)
                n.registro[isbn] = {'estado': estado, 'asin': asin, 'fecha': HOY, 'v': fc.REGLAS_V}
            n.en_web = {'9788400000001'}
            with mock.patch.object(catalogo_estado, 'escribir') as subir:
                self.assertTrue(n.publicar(HOY))
                self.assertFalse(n.publicar(HOY))
        nombre, datos, _ = subir.call_args.args
        self.assertEqual((nombre, list(json.loads(datos)['libros']), subir.call_count), (FICHERO, [ISBN], 1))


if __name__ == '__main__':
    unittest.main()
