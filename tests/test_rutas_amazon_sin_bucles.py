"""Las categorías de Amazon nunca salen en bucle (24/12/2026).

El árbol de departamentos juntaba tres fuentes y mandaba la peor: el barredor apuntaba a veces el padre al revés. 1.391
nodos eran antepasados de sí mismos y 4.815 libros guardaban «Ficción histórica > Biográfica > Ficción histórica > …»
hasta 32 niveles. Se corrige el orden, la ruta de un nodo así no se escribe y cada carga repara lo ya guardado.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados as al  # noqa: E402
import amazon_listados_aplicar as aplicar  # noqa: E402
import amazon_rutas_catalogo as rutas  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402

BUCLE = ' > '.join(['Ficción histórica', 'Biográfica'] * 16)
MIGAS = ['Literatura y ficción', 'Literatura y ficción > Ficción histórica > Biográfica', 'Infantil > Arte > Historia',
         'Juvenil > Arte > Historia']


class ArbolDeCategorias(unittest.TestCase):
    def test_manda_el_barrido_que_baja_desde_libros_y_el_barredor_solo_anade(self):
        raiz = {al.BOOKS_NODE: {'nombre': 'Libros', 'padre': None}}
        barrido = {**raiz, 'hist': {'nombre': 'Ficción histórica', 'padre': al.BOOKS_NODE},
                   'bio': {'nombre': 'Biográfica', 'padre': 'hist'}}
        barredor = {**raiz, 'hist': {'nombre': 'Ficción histórica', 'padre': 'bio'},  # el panel al revés
                    'nuevo': {'nombre': 'Nuevo', 'padre': 'bio'}}
        with tempfile.TemporaryDirectory() as tmp:
            camino = Path(tmp) / 'arbol-barrido.json'
            camino.write_text(json.dumps(barrido), encoding='utf-8')
            with patch.object(al, 'ARBOL_BARRIDO', camino), patch.object(al, 'ARBOL_ISBN', Path(tmp) / 'no.json'):
                arbol = al.arbol_completo({'arbol': barredor})
        self.assertEqual(aplicar.rutas(['nuevo'], arbol), ['Ficción histórica > Biográfica > Nuevo'])

    def test_un_nodo_antepasado_de_si_mismo_no_da_ruta(self):
        arbol = {'a': {'nombre': 'A', 'padre': 'b'}, 'b': {'nombre': 'B', 'padre': 'a'}}
        self.assertEqual(aplicar.rutas(['a', 'b'], arbol), [])


class RutasYaGuardadas(unittest.TestCase):
    def setUp(self):
        self.finales = rutas.finales_de(MIGAS)

    def test_el_bucle_se_cambia_por_su_camino_si_solo_hay_uno(self):
        self.assertTrue(rutas.en_bucle(BUCLE))
        self.assertEqual(rutas.sin_bucles([BUCLE], self.finales), ['Literatura y ficción > Ficción histórica > Biográfica'])

    def test_un_bucle_ambiguo_o_desconocido_se_quita_y_lo_sano_no_se_toca(self):
        ambiguo = ' > '.join(['Arte', 'Historia'] * 16)
        raro = ' > '.join(['X', 'Y'] * 16)
        sana = 'Literatura y ficción > Literatura española > Historia, crítica > Historia, crítica > Géneros'
        self.assertFalse(rutas.en_bucle(sana))  # Amazon repite un nombre en dos niveles: no es un bucle
        self.assertEqual(rutas.sin_bucles([ambiguo, raro, sana], self.finales), [sana])

    def test_la_carga_repara_todo_el_catalogo(self):
        for libro in store.load(ROOT / 'data/reading-catalogue.json')['libros']:
            if origen.detecta_ruta_en_bucle(libro):
                origen.repara_ruta_en_bucle(libro, origen.Contexto())
                self.assertIsNone(origen.detecta_ruta_en_bucle(libro), libro['id'])
                self.assertNotEqual(libro.get('categorias_amazon'), [], libro['id'])


class ContratosQueEscriben(unittest.TestCase):
    def test_un_contrato_que_escribe_en_el_catalogo_del_repo_falla_con_su_nombre(self):
        real = ROOT / 'data/reading-catalogue/libros/00.json'
        with patch.dict(os.environ, {'CONTRATO_ACTUAL': 'tests/test_x.py'}):
            with self.assertRaisesRegex(RuntimeError, 'tests/test_x.py'):
                store._write(real, '{}')
            with tempfile.TemporaryDirectory() as tmp:
                store._write(Path(tmp) / 'data' / '00.json', '{}')


if __name__ == '__main__':
    unittest.main()
