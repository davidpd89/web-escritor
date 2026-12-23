"""La carga desde el barrido de Amazon (scripts/amazon_listados.py): importar tarjetas al fondo, carriles diarios
del fondo al listado (ventana entera + pasado con cursor), copia adelgazada de la rama y su paso a la cola de altas."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados as al  # noqa: E402
import catalogo_amazon as ca  # noqa: E402
from test_amazon_listados import isbn10, isbn13_de, tarjeta  # noqa: E402

HOY = '2026-12-22'


def fondo(path, filas):
    with open(path, 'w', encoding='utf-8') as f:
        for isbn, fila in filas.items():
            f.write(json.dumps([isbn, fila]) + '\n')


class Carriles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'fondo.jsonl'
        # 2 en la ventana (una futura), 1 conocida, 5 del pasado (una sin fecha)
        self.isbn = {n: isbn13_de(f'84{n:07d}') for n in range(8)}
        fechas = {0: '2027-03-01', 1: '2026-11-01', 2: '2027-01-01', 3: '2026-10-01', 4: '2025-05-01',
                  5: '2020-01-01', 6: '2010-01-01', 7: None}
        fondo(self.path, {self.isbn[n]: {'fecha': f, 'visto': HOY, 'asin': 'x'} for n, f in fechas.items()})
        self.conocidos = {self.isbn[2]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_ventana_entera_y_pasado_por_cupo_con_cursor(self):
        estado = {}
        hoy = al.carriles_fondo(self.conocidos, estado, HOY, self.path, cupo=2)
        self.assertEqual(set(hoy), {self.isbn[0], self.isbn[1], self.isbn[3], self.isbn[4]})
        self.assertEqual({i for i, f in hoy.items() if f.get('pasado')}, {self.isbn[3], self.isbn[4]})
        # el mismo día, lo mismo (idempotente)
        self.assertEqual(al.carriles_fondo(self.conocidos, estado, HOY, self.path, cupo=2), hoy)
        manana = al.carriles_fondo(self.conocidos, estado, '2026-12-23', self.path, cupo=2)
        self.assertEqual({i for i, f in manana.items() if f.get('pasado')}, {self.isbn[5], self.isbn[6]})
        pasado = al.carriles_fondo(self.conocidos, estado, '2026-12-24', self.path, cupo=2)
        self.assertEqual({i for i, f in pasado.items() if f.get('pasado')}, {self.isbn[7]})  # sin fecha al final
        vuelta = al.carriles_fondo(self.conocidos, estado, '2026-12-25', self.path, cupo=2)
        self.assertEqual({i for i, f in vuelta.items() if f.get('pasado')}, set())  # nada más viejo: hasta=None
        otra = al.carriles_fondo(self.conocidos, estado, '2026-12-26', self.path, cupo=2)
        self.assertEqual({i for i, f in otra.items() if f.get('pasado')}, {self.isbn[3], self.isbn[4]})

    def test_fusionar_conserva_pasado_y_lo_olvida_a_los_dias(self):
        fila = {'fecha': '2010-01-01', 'visto': '2026-01-01', 'pasado': HOY}
        junto = al.fusionar({}, {'a': fila}, HOY)
        self.assertEqual(junto['a']['pasado'], HOY)
        nuevo = al.fusionar(junto, {'a': {'fecha': '2010-01-01', 'visto': HOY}}, HOY)
        self.assertEqual(nuevo['a']['pasado'], HOY)  # una lectura más nueva no borra la marca
        self.assertNotIn('a', al.fusionar(junto, {}, '2027-01-10'))

    def test_rama_adelgazada_y_semillas_aceptan_el_pasado(self):
        estado = {}
        listado = al.fusionar({}, al.carriles_fondo(self.conocidos, estado, HOY, self.path, cupo=2), HOY)
        rama = json.loads(al.para_rama(listado))
        self.assertTrue(all(set(f) <= set(al.CAMPOS_RAMA) for f in rama.values()))
        with tempfile.TemporaryDirectory() as tmp, patch.object(ca, 'WORK', Path(tmp)):
            (Path(tmp) / 'amazon-listados.json').write_text(json.dumps(rama), encoding='utf-8')
            out = ca.semillas_amazon_listados(HOY, self.conocidos)
            cola = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))['cola']
        self.assertEqual(set(cola), {self.isbn[0], self.isbn[1], self.isbn[3], self.isbn[4]})
        self.assertEqual(out['pasado'], 2)

    def test_otra_edicion_de_un_libro_del_catalogo_no_entra_en_la_cola(self):
        rama = {self.isbn[0]: {'fecha': '2027-01-01', 'visto': HOY, 'otras_ediciones': [self.isbn[2]]},
                self.isbn[1]: {'fecha': '2027-01-01', 'visto': HOY, 'otras_ediciones': [self.isbn[5]]}}
        listado = json.loads(al.para_rama(rama))
        self.assertEqual(listado[self.isbn[0]]['otras_ediciones'], [self.isbn[2]])  # la rama lo lleva
        with tempfile.TemporaryDirectory() as tmp, patch.object(ca, 'WORK', Path(tmp)):
            (Path(tmp) / 'amazon-listados.json').write_text(json.dumps(listado), encoding='utf-8')
            out = ca.semillas_amazon_listados(HOY, self.conocidos, ahead=30)
            cola = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))['cola']
        self.assertEqual(set(cola), {self.isbn[1]})
        self.assertEqual(out['otra_edicion'], 1)


class Importar(unittest.TestCase):
    def test_importa_desde_donde_se_quedo_y_guarda_el_arbol(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            tarjetas, destino, marcas, arbol = tmp / 'tarjetas.jsonl', tmp / 'fondo.jsonl', tmp / 'imp.json', tmp / 'e.json'
            arbol.write_text(json.dumps({'arbol': {'902486031': {'nombre': 'Arte', 'padre': al.BOOKS_NODE}}}),
                             encoding='utf-8')
            uno = dict(tarjeta('842222222'), nodo='902486031', pagina=1)
            kindle = dict(tarjeta('x', asin='B0KINDLE01', formatos=[{'asin': 'B0KINDLE01', 'nombre': 'Kindle'}]),
                          nodo='902486031')
            tarjetas.write_text(json.dumps(uno) + '\n' + json.dumps(kindle) + '\n{"a medias', encoding='utf-8')
            with patch.object(al, 'ARBOL_BARRIDO', tmp / 'arbol-barrido.json'), patch.object(al, 'ESTADO', tmp / 'no'):
                cuenta = al.importar(tarjetas, HOY, arbol=arbol, fondo=destino, importado=marcas)
                self.assertEqual((cuenta['lineas'], cuenta['libros'], cuenta['solo_digital']), (2, 1, 1))
                self.assertEqual(al.importar(tarjetas, HOY, fondo=destino, importado=marcas)['lineas'], 0)
                with open(tarjetas, 'a', encoding='utf-8') as f:
                    f.write('"}\n' + json.dumps(dict(tarjeta('843333333'), nodo='902486031')) + '\n')
                otra = al.importar(tarjetas, HOY, fondo=destino, importado=marcas)
                self.assertEqual((otra['lineas'], otra['rotas'], otra['libros']), (2, 1, 1))
                self.assertIn('902486031', al.arbol_completo())
            filas = al.leer_fondo(destino)
        self.assertEqual(set(filas), {isbn13_de('842222222'), isbn13_de('843333333')})
        self.assertEqual(filas[isbn13_de('842222222')]['nodos'], ['902486031'])


class ImportarSolo(unittest.TestCase):
    """La carga usa el barrido sin que nadie lance `importar`: publicar lo importa antes de los carriles."""

    def test_publicar_importa_el_barrido_y_lo_pasa_a_los_carriles(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            barrido = tmp / 'amazon-barrido' / 'tarjetas.jsonl'
            barrido.parent.mkdir()
            barrido.write_text(json.dumps(dict(tarjeta('842222222'), nodo='902486031')) + '\n', encoding='utf-8')
            parches = {'FONDO': tmp / 'fondo.jsonl', 'IMPORTADO': tmp / 'imp.json', 'SALIDA': tmp / 'listado.json',
                       'ESTADO': tmp / 'estado.json', 'ARBOL_BARRIDO': tmp / 'arbol.json'}
            with patch.multiple(al, **parches), patch.object(al, 'barrido_compartido', return_value=barrido), \
                    patch.object(al.Barredor, '__init__', return_value=None):
                b = al.Barredor()
                b.fondo, b.conocidos, b.estado, b.listado = True, {'x'}, {}, {}
                b.cambios, b.publicado, b.forzar = 0, 0, False
                with patch('catalogo_estado.escribir'):
                    b.publicar()
                self.assertIn(isbn13_de('842222222'), b.listado)
                self.assertEqual(b.estado['carriles'], al.datetime.now(al.MADRID).date().isoformat())

    def test_sin_barrido_sigue(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(al.importar_barrido(HOY, Path(tmp) / 'no.jsonl'))


class TopePaginas(unittest.TestCase):
    def test_amazon_no_pasa_de_75_paginas(self):
        self.assertEqual(al.TOPE_PAGINAS, 75)
        self.assertEqual(al.VENTANA_CARGA, ca.FRESH_BACK)


class ContratoCampos(unittest.TestCase):
    """Ningún campo del barrido sin destino: si el extractor o libros() traen uno nuevo, hay que decir quién lo usa."""

    def test_claves_del_extractor(self):
        js = (ROOT / 'scripts/amazon_listados_extraer.js').read_text(encoding='utf-8')
        cuerpo = js[js.index('return {', js.index('img.s-image')):]
        cuerpo = cuerpo[:cuerpo.index('};')]
        claves = re.findall(r'^\s+(\w+)(?::|,)', cuerpo, re.M)
        claves += re.findall(r'asin: [^,]+, (\w+),', cuerpo)
        self.assertEqual(set(claves), set(al.CAMPOS_TARJETA))

    def test_toda_la_fila_clasificada_y_usada_donde_dice(self):
        fila, _ = al.libros({'tarjetas': [dict(
            tarjeta('842222222', asin=isbn10('842222222'), formatos=[
                {'asin': isbn10('842222222'), 'nombre': 'Tapa dura', 'precio': '20,00', 'pvp': '21,00'},
                {'asin': isbn10('843333333'), 'nombre': 'Tapa blanda', 'precio': '15,00'}]),
            titulo='Libro edición especial', opiniones='(1,2 mil)', insignia='Más vendido',
            insignia_tipo='BEST_SELLER', insignia_en='Novela', opciones='2 formatos')]}, '1', HOY)
        campos = set(next(iter(fila.values()))) | {'pasado'}
        self.assertLessEqual(campos, set(al.CAMPOS_FILA), 'campo sin clasificar en CAMPOS_FILA')
        for campo, (uso, donde) in al.CAMPOS_FILA.items():
            self.assertIn(uso, ('usa', 'pendiente', 'descartado'))
            if uso == 'usa':
                fuente = (ROOT / 'scripts' / f'{donde}.py').read_text(encoding='utf-8')
                self.assertIn(f"'{campo}'", fuente, f'{campo}: {donde} no lo lee')


if __name__ == '__main__':
    unittest.main()
