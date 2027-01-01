"""25/12: con los libros agotados, los cuatro carriles pasaron casi una hora «en espera» habiendo autores y editoriales sin
texto: el carril único no pasaba --autores-si-vacio, con libros reservados por otra IA ni lo miraba, y solo probaba autores."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


rt = cargar('reading_texts_sin_huecos', 'reading-texts.py')


class SinHuecos(unittest.TestCase):
    def args(self, **extra):
        return types.SimpleNamespace(**{'autores_si_vacio': True, 'send': object(), 'ocioso': 600, **extra})

    def test_sin_autores_prueba_editoriales(self):
        args = self.args()
        with mock.patch.object(rt, 'ficha_intercalada', side_effect=[None, True]) as ficha:
            self.assertTrue(rt.autor_si_vacio(args, 'out', {'libros': []}))
        self.assertEqual((ficha.call_count, args.ocioso), (2, 0))

    def test_sin_nada_que_escribir_espera(self):
        args = self.args()
        with mock.patch.object(rt, 'ficha_intercalada', return_value=None) as ficha:
            self.assertIsNone(rt.autor_si_vacio(args, 'out'))
        self.assertEqual((ficha.call_count, args.ocioso), (len(rt.CICLO), 600))

    def test_chatgpt_sin_send_propio_tambien_escribe_fichas(self):
        """27/12: con la cola de libros vacía ChatGPT esperaba para siempre: su `send` es None, el de serie."""
        with mock.patch.object(rt, 'ficha_intercalada', return_value=True) as ficha:
            self.assertTrue(rt.autor_si_vacio(self.args(send=None), 'out'))
        self.assertEqual(ficha.call_count, 1)

    def test_un_rechazo_no_es_falta_de_trabajo(self):
        with mock.patch.object(rt, 'ficha_intercalada', return_value=False) as ficha:
            self.assertIs(rt.autor_si_vacio(self.args(), 'out'), False)
        self.assertEqual(ficha.call_count, 1)

    def test_con_autores_por_hacer_no_se_duerme_diez_minutos(self):
        self.assertEqual(rt.espera_vacia(self.args()), 60)
        self.assertEqual(rt.espera_vacia(types.SimpleNamespace()), 600)

    def test_el_carril_unico_lo_pide(self):
        cu = cargar('textos_carril_unico_sin_huecos', 'textos_carril_unico.py')
        ia = types.SimpleNamespace(nombre='meta', proveedor='meta', puerto=9239, lote=20)
        self.assertIn('--autores-si-vacio', cu.orden(ia, Path('out'), 1.0))

    def test_autores_identificados_primero(self):
        au = cargar('reading_author_texts_sin_huecos', 'reading-author-texts.py')
        autores = [{'slug': s, 'nombre': s, **x} for s, x in (
            ('desconocido', {}), ('con-bio', {'biografia_amazon': 'Nació…'}), ('con-wikidata', {'wikidata': 'Q1'}))]
        libros = [{'autores': ['desconocido']}, {'autores': ['desconocido']}, {'autores': ['con-bio']},
                  {'autores': ['con-wikidata']}, {'autores': ['con-wikidata']}]
        with mock.patch.object(au, 'read_json', return_value={}), \
                mock.patch.object(au.portada_provisional, 'en_la_web', return_value=True), \
                mock.patch.object(au, 'author_books', lambda a, books: [b for b in books if a['nombre'] in b['autores']]):
            orden = [a['slug'] for a in au.pending({}, libros, autores)]
        self.assertEqual(orden, ['con-wikidata', 'con-bio', 'desconocido'])

    def test_la_huella_no_cambia_por_calcularla_sin_el_payload(self):
        au = cargar('reading_author_texts_huella', 'reading-author-texts.py')
        a = {'slug': 'ana', 'nombre': 'Ana', 'nacimiento': '1970', 'fallecimiento': '', 'wikidata': 'Q1', 'imagen': 'x.webp'}
        p = {'slug': 'ana', 'nombre': 'Ana', 'nacimiento': '1970', 'wikidata': 'Q1', 'libros_en_la_web': []}
        self.assertEqual(au.source_hash({k: v for k, v in a.items() if v}), au.source_hash(p))


if __name__ == '__main__':
    unittest.main()
