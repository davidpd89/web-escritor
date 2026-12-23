"""La importación del barrido rápido va dentro del bucle de Amazon (sin tarea aparte): cada IMPORTAR_CADA y otra
vez antes de la carga nocturna, solo con el carril de la ventana; el cupo del pasado se da una vez al día.
Datos sintéticos: ISBN de prueba y fechas relativas al día del test."""
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import amazon_listados as al  # noqa: E402
import pulso  # noqa: E402
from test_amazon_listados import isbn13_de, tarjeta  # noqa: E402

HOY = '2026-12-23'
UTC = timezone.utc


def en(hora, minuto=0, dia=23):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=UTC)


class TocaImportar(unittest.TestCase):
    def test_sin_importacion_previa_o_marca_rota_toca(self):
        self.assertTrue(al.toca_importar({}, en(10)))
        self.assertTrue(al.toca_importar({'importado_en': 'ayer'}, en(10)))

    def test_cada_importar_cada(self):
        antes = en(10).isoformat()
        self.assertFalse(al.toca_importar({'importado_en': antes}, en(10) + timedelta(seconds=al.IMPORTAR_CADA - 60)))
        self.assertTrue(al.toca_importar({'importado_en': antes}, en(10) + timedelta(seconds=al.IMPORTAR_CADA)))

    def test_una_vez_mas_antes_de_la_carga(self):
        hora, minuto = al.ANTES_CARGA_UTC
        previa = en(hora, minuto)
        antes = (previa - timedelta(minutes=30)).isoformat()
        self.assertFalse(al.toca_importar({'importado_en': antes}, previa - timedelta(minutes=1)))
        self.assertTrue(al.toca_importar({'importado_en': antes}, previa + timedelta(minutes=1)))
        despues = (previa + timedelta(minutes=1)).isoformat()  # ya hecha la previa: no se repite
        self.assertFalse(al.toca_importar({'importado_en': despues}, previa + timedelta(minutes=20)))

    def test_la_previa_llega_antes_de_la_carga_de_las_22_17_utc(self):
        hora, minuto = al.ANTES_CARGA_UTC
        self.assertLess((hora, minuto), (22, 17))
        self.assertLessEqual(al.IMPORTAR_CADA, 6 * 3600)  # el pulso avisa a las 7 h

    def test_marca_sin_zona_se_lee_como_utc(self):
        self.assertFalse(al.toca_importar({'importado_en': '2026-12-23T10:00:00'}, en(11)))


class Bucle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.barrido = tmp / 'amazon-barrido' / 'tarjetas.jsonl'
        self.barrido.parent.mkdir()
        self.parches = [patch.multiple(al, FONDO=tmp / 'fondo.jsonl', IMPORTADO=tmp / 'imp.json',
                                       SALIDA=tmp / 'listado.json', ESTADO=tmp / 'estado.json',
                                       ARBOL_BARRIDO=tmp / 'arbol.json'),
                        patch.object(al, 'barrido_compartido', return_value=self.barrido),
                        patch.object(al.Barredor, '__init__', return_value=None)]
        for p in self.parches:
            p.start()
        self.b = al.Barredor()
        self.b.fondo, self.b.conocidos, self.b.estado, self.b.listado = True, {'x'}, {}, {}
        self.b.cambios, self.b.publicado, self.b.forzar = 0, 0, False

    def tearDown(self):
        for p in reversed(self.parches):
            p.stop()
        self.tmp.cleanup()

    def tarjetas(self, *filas):
        with open(self.barrido, 'a', encoding='utf-8') as f:
            for stem, fecha in filas:
                f.write(json.dumps(dict(tarjeta(stem, fecha=fecha), nodo='902486031'), ensure_ascii=False) + '\n')

    def pasado(self):
        return {i for i, f in self.b.listado.items() if f.get('pasado')}

    def test_dia_entero_ventana_cada_3_h_y_pasado_una_vez(self):
        self.tarjetas(('842222222', '3 de enero de 2027'), ('841111111', '5 de marzo de 2001'),
                      ('841111112', '6 de marzo de 2001'))
        with patch.object(al, 'PASADO_DIA', 1):
            self.assertTrue(self.b.fondo_al_listado(HOY, en(0, 5)))
        self.assertEqual(self.b.estado['carriles'], HOY)
        self.assertIn(isbn13_de('842222222'), self.b.listado)
        self.assertEqual(self.pasado(), {isbn13_de('841111112')})  # cupo 1: el más reciente del pasado
        cursor = dict(self.b.estado['pasado'])

        # una hora después y con tarjetas nuevas: aún no toca
        self.tarjetas(('843333333', '10 de enero de 2027'), ('841111113', '7 de marzo de 2001'))
        self.assertFalse(self.b.fondo_al_listado(HOY, en(1, 5)))
        self.assertNotIn(isbn13_de('843333333'), self.b.listado)

        # a las 3 h: entra lo nuevo de la ventana; el pasado no crece ni mueve el cursor
        cambios = self.b.cambios
        self.assertTrue(self.b.fondo_al_listado(HOY, en(3, 5)))
        self.assertIn(isbn13_de('843333333'), self.b.listado)
        self.assertEqual(self.pasado(), {isbn13_de('841111112')})
        self.assertEqual(self.b.estado['pasado'], cursor)
        self.assertEqual(self.b.cambios, cambios + 1)

        # otra importación sin tarjetas nuevas: nada que publicar
        self.assertFalse(self.b.fondo_al_listado(HOY, en(6, 10)))
        self.assertEqual(self.b.cambios, cambios + 1)

        # antes de la carga: entra lo último del barrido aunque no hayan pasado 3 h desde la anterior
        hora, minuto = al.ANTES_CARGA_UTC
        self.assertFalse(self.b.fondo_al_listado(HOY, en(hora - 2, minuto)))
        self.tarjetas(('844444444', '20 de diciembre de 2026'))
        self.assertFalse(self.b.fondo_al_listado(HOY, en(hora, minuto) - timedelta(minutes=1)))
        self.assertTrue(self.b.fondo_al_listado(HOY, en(hora, minuto) + timedelta(minutes=1)))
        self.assertIn(isbn13_de('844444444'), self.b.listado)
        guardado = json.loads(al.ESTADO.read_text(encoding='utf-8'))
        self.assertEqual(guardado['importado_en'], (en(hora, minuto) + timedelta(minutes=1)).isoformat())

    def test_publicar_sube_a_la_rama_tras_la_importacion_del_dia(self):
        self.tarjetas(('842222222', '3 de enero de 2027'))
        self.b.estado = {'carriles': HOY, 'importado_en': en(8).isoformat()}
        self.b.publicado = 10 ** 12  # publicado «hace nada»: solo la importación con libros nuevos fuerza subir
        with patch.object(al, 'datetime', wraps=datetime) as reloj, patch('catalogo_estado.escribir') as escribir, \
                patch.object(al, 'subir_fondo', return_value=0):
            reloj.now.side_effect = lambda tz=None: datetime(2026, 12, 23, 12, tzinfo=tz or UTC)
            self.assertTrue(self.b.publicar())
        self.assertIn(isbn13_de('842222222'), self.b.listado)
        self.assertTrue(any(c.args[0] == al.NOMBRE for c in escribir.call_args_list))

    def test_sin_libros_del_catalogo_no_importa(self):
        self.tarjetas(('842222222', '3 de enero de 2027'))
        self.b.conocidos = set()
        with patch.object(al, 'importar_barrido') as imp:
            self.b.publicar()
        imp.assert_not_called()


class ListingTurn(unittest.TestCase):
    def test_con_las_novedades_leidas_publicar_sigue_llamandose(self):
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_bucle',
                                                      ROOT / 'scripts/reading-amazon-audit.py')
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        barredor = MagicMock()
        barredor.pendiente.return_value = False
        self.assertIsNone(audit.listing_turn(barredor, HOY))
        barredor.publicar.assert_called_once_with()
        barredor.turno.assert_not_called()
        barredor.publicar.side_effect = OSError('rama ocupada')
        self.assertIsNone(audit.listing_turn(barredor, HOY))  # el fallo de la rama no tumba el bucle


class Pulso(unittest.TestCase):
    def test_patron_cuenta_solo_importaciones_con_tarjetas(self):
        import re
        patron = re.compile(pulso.PATRONES['importar_barrido'], re.M)
        self.assertTrue(patron.search('Barrido rápido importado: {"lineas": 1200, "libros": 300}'))
        self.assertFalse(patron.search('Barrido rápido importado: {"lineas": 0, "libros": 0}'))
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        self.assertIn('importar_barrido', {c.get('patron') for c in config['comprobaciones']})


if __name__ == '__main__':
    unittest.main()
