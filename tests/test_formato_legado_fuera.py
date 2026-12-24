"""«Qué formato elegir» guardado no se pinta en ninguna ficha (24/12): afirmaba formatos «fuera» que sí existían."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
_spec = importlib.util.spec_from_file_location('build_reading_catalogue_fl', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)

TEXTO = ('Ensayo de 320 páginas en tapa dura. Se ofrece solo en esa encuadernación: tapa blanda, Kindle y audiolibro '
         'quedan fuera de los formatos disponibles.')
OTRO = 'Quien busque una mirada sobre la monarquía reciente encontrará aquí una tesis clara y documentada.'


class FormatoLegadoFueraTest(unittest.TestCase):
    def cargar(self, bloques):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / builder.TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'libro.json').write_text(json.dumps({'id': 'libro', 'bloques': bloques}), encoding='utf-8')
            return builder.load_own_texts(root)

    def test_se_quita_y_el_resto_queda(self):
        textos = self.cargar([{'modulo': 'que_formato_elegir', 'texto': TEXTO}, {'modulo': 'para_quien', 'texto': OTRO}])
        self.assertEqual([x['modulo'] for x in textos['libro']['bloques']], ['para_quien'])

    def test_ficha_solo_con_el_legado_queda_sin_textos(self):
        self.assertNotIn('libro', self.cargar([{'modulo': 'que_formato_elegir', 'texto': TEXTO}]))

    def test_el_modulo_sigue_siendo_valido_para_no_ignorar_el_fichero(self):
        self.assertIn('que_formato_elegir', builder.MODULE_TITLES)


if __name__ == '__main__':
    unittest.main()
