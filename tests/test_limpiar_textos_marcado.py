import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('limpiar_textos_marcado', ROOT / 'scripts/limpiar_textos_marcado.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

MARCA = '【entity-Daniela Ginestar¦canonical_name=Daniela Ginestar】'


class LimpiarTextosMarcadoTest(unittest.TestCase):
    def arbol(self, raiz):
        for carpeta in mod.CARPETAS:
            (raiz / 'data' / carpeta).mkdir(parents=True)

    def guardar(self, raiz, carpeta, nombre, valor):
        (raiz / 'data' / carpeta / nombre).write_text(json.dumps(valor, ensure_ascii=False), encoding='utf-8')

    def test_limpia_libro_autor_y_sello_y_es_idempotente(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.arbol(raiz)
            libro = {'id': 'isbn-1', 'bloques': [
                {'modulo': 'lecturas_afines', 'texto': f'Frente a otro libro, de {MARCA}, comparte enfoque.', 'evidencias': ['a']},
                {'modulo': 'para_quien', 'texto': 'Texto sin marcas.', 'evidencias': ['b']}],
                'clasificacion': {'motivo': f'Encaja con {MARCA}.', 'genero': 'x'}}
            self.guardar(raiz, 'reading-texts', 'isbn-1.json', libro)
            self.guardar(raiz, 'reading-author-texts', 'a.json', {'slug': 'a', 'bio': f'Obra de {MARCA}.'})
            self.guardar(raiz, 'reading-publisher-texts', 's.json', {'slug': 's', 'resumen': 'Limpio.'})
            resumen, _ = mod.limpiar_arbol(raiz, aplicar=True)
            self.assertEqual(resumen['reading-texts:ficheros'], 1)
            self.assertEqual(resumen['reading-author-texts:ficheros'], 1)
            self.assertNotIn('reading-publisher-texts:ficheros', resumen)
            texto = (raiz / 'data/reading-texts/isbn-1.json').read_text(encoding='utf-8')
            self.assertNotIn('entity', texto)
            self.assertIn('de Daniela Ginestar,', texto)
            self.assertNotIn('entity', (raiz / 'data/reading-author-texts/a.json').read_text(encoding='utf-8'))
            guardado = json.loads(texto)
            self.assertEqual(guardado['clasificacion']['genero'], 'x')
            self.assertEqual(guardado['bloques'][1]['evidencias'], ['b'])
            self.assertEqual(mod.limpiar_arbol(raiz, aplicar=True)[0], {})

    def test_sin_aplicar_solo_informa(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.arbol(raiz)
            self.guardar(raiz, 'reading-author-texts', 'a.json', {'bio': f'Obra de {MARCA}.'})
            resumen, hallazgos = mod.limpiar_arbol(raiz)
            self.assertEqual(resumen['reading-author-texts:limpiados'], 1)
            self.assertEqual(len(hallazgos), 1)
            self.assertIn('entity', (raiz / 'data/reading-author-texts/a.json').read_text(encoding='utf-8'))

    def test_bloque_sin_arreglo_se_retira(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.arbol(raiz)
            malo = 'El libro se resume en lo que dice el campo afines_catalogo y el campo formatos_disponibles y nada más.'
            self.guardar(raiz, 'reading-texts', 'isbn-2.json', {'bloques': [
                {'modulo': 'para_quien', 'texto': malo, 'evidencias': []},
                {'modulo': 'otro', 'texto': 'Bien.', 'evidencias': []}]})
            resumen, _ = mod.limpiar_arbol(raiz, aplicar=True)
            guardado = json.loads((raiz / 'data/reading-texts/isbn-2.json').read_text(encoding='utf-8'))
            if resumen.get('reading-texts:apartados'):
                self.assertEqual([b['modulo'] for b in guardado['bloques']], ['otro'])

    def test_la_publicacion_de_textos_llama_al_limpiador(self):
        codigo = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        self.assertIn("'scripts/limpiar_textos_marcado.py'", codigo)
        self.assertLess(codigo.index('limpiar_textos_marcado'), codigo.index("'scripts/reading_author_links.py', 'check'"))

    def test_main_publicado_esta_limpio(self):
        resumen, _ = mod.limpiar_arbol(ROOT)
        self.assertEqual(resumen, {})


if __name__ == '__main__':
    unittest.main()
