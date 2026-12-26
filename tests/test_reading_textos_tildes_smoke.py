"""Un texto propio sin tildes no retiene el lote: el builder lo repara o retira solo ese texto.

10/12 (#2087, run 48649594496): «coincide con edicion Tapa blanda» en isbn-9788466667289 e isbn-9788467940923 dejó sin
publicar 2598 fichas, 104 de autor y 1159 veredictos. El arreglo va en el builder, que corre con el código de main,
para que valga también con textos guardados por un bucle atrasado.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('builder_textos_tildes', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
tildes = builder.copy_tildes


def write(root, folder, name, value):
    (root / folder).mkdir(parents=True, exist_ok=True)
    (root / folder / f'{name}.json').write_text(json.dumps(value), encoding='utf-8')


class ProsaSinTildes(unittest.TestCase):
    def test_repara_lo_que_el_comprobador_senalaria(self):
        self.assertEqual(tildes.repair_prose('coincide con edicion Tapa blanda'), 'coincide con edición Tapa blanda')

    def test_no_toca_lo_que_el_comprobador_admite(self):
        for text in ('Vive con su esposa Frances en Richmond.', 'La edición: ver textos/edicion.txt'):
            self.assertEqual(tildes.repair_prose(text), text)
        self.assertEqual(tildes.repair_prose('Su novela Linea nigra abre la serie.', ('Linea nigra',)),
                         'Su novela Linea nigra abre la serie.')

    def test_cita_irreparable_retira_solo_ese_bloque(self):
        modulo, otro = list(builder.MODULE_TITLES)[:2]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, builder.TEXTS_DIR, 'a', {'id': 'a', 'bloques': [
                {'modulo': modulo, 'texto': 'Dialoga con «Biografia del foc».'}, {'modulo': otro, 'texto': 'En esta edicion.'}]})
            write(root, builder.TEXTS_DIR, 'b', {'id': 'b', 'bloques': [{'modulo': modulo, 'texto': 'Sin fallos.'}]})
            texts = builder.load_own_texts(root)
        self.assertEqual(texts['a']['bloques'], [{'modulo': otro, 'texto': 'En esta edición.'}])
        self.assertEqual(set(texts), {'a', 'b'})

    def test_el_nombre_de_una_linea_tambien_recupera_su_tilde(self):
        """26/12 (run 51968988277): la línea «INGLES» de un sello dejó en rojo los índices de main."""
        self.assertEqual(builder.repair_text_record({'lineas': [{'nombre': 'INGLES'}, {'nombre': 'Sagas'}]}),
                         {'lineas': [{'nombre': 'INGLÉS'}, {'nombre': 'Sagas'}]})

    def test_fichas_de_autor_y_sello(self):
        autor = {'slug': 'x', 'identificado': True, 'intro': 'Tambien escribe.', 'biografia': 'Uno.\n\nDos.',
                 'por_donde_empezar': [{'titulo': 'Linea nigra', 'motivo': 'Linea nigra es breve.'}],
                 'obras': [{'titulo': 'Linea nigra', 'anio': 2020}], 'faq': [{'pregunta': 'Quien', 'respuesta': 'Su ultima obra.'}],
                 'fuentes': [{'titulo': 'Web', 'url': 'https://example.com/edicion'}]}
        sello = {'slug': 'y', 'identificado': True, 'intro': 'Sello.', 'historia': 'Publica «La edicion» y mas.',
                 'faq': [{'pregunta': 'p', 'respuesta': 'r'}], 'fuentes': [{'titulo': 't', 'url': 'https://example.com'}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, builder.AUTHOR_TEXTS_DIR, 'x', autor)
            write(root, builder.PUBLISHER_TEXTS_DIR, 'y', sello)
            texts = builder.load_author_texts(root)['x']
            self.assertEqual(builder.load_publisher_texts(root), {})
        self.assertEqual(texts['intro'], 'También escribe.')
        self.assertEqual(texts['por_donde_empezar'], autor['por_donde_empezar'])
        self.assertEqual(texts['faq'][0]['respuesta'], 'Su última obra.')
        self.assertEqual(texts['fuentes'], autor['fuentes'])


if __name__ == '__main__':
    unittest.main()
