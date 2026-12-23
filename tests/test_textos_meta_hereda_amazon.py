"""Contrato: la tarea web-escritor-textos-meta hereda los textos de ficha con el árbol de Amazon (23/12/2026).

La tarea de Windows lanza `scripts/meta_bucle.py`, que en cada tanda deja su árbol en origin/main y ejecuta
`scripts/reading-texts.py run --proveedor meta`. Meta solo cambia el canal de envío (`meta_web.make_send`): el prompt
(`build_prompt`, con `genero_amazon` y sin categorías de IA), los módulos y el contrato de calidad (`validate_text`)
son los de #2811. Si alguien diera a Meta un prompt o un validador propios, la tarea volvería a escribir con
otra entrada sin que nadie lo viera: este test lo impide. Ver .ci/textos-meta-rehacer-2026-12-23.md.
"""
import inspect
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bucle = load('meta_bucle_hereda', 'scripts/meta_bucle.py')
texts = load('reading_texts_meta_hereda', 'scripts/reading-texts.py')


class MetaHeredaAmazon(unittest.TestCase):
    def test_la_tanda_llama_a_reading_texts_con_proveedor_meta(self):
        orden = bucle.orden_tanda(1.0, 9265, salida=Path('out'), agrupar_autor=True, batch=20)
        self.assertEqual(Path(orden[2]).name, 'reading-texts.py')
        self.assertEqual(orden[3], 'run')
        self.assertEqual(orden[orden.index('--proveedor') + 1], 'meta')
        self.assertIn('--refresh-data', orden)

    def test_cada_tanda_actualiza_el_arbol_a_origin_main(self):
        self.assertIn('refrescar_arbol()', inspect.getsource(bucle.main))

    def test_meta_solo_cambia_el_envio(self):
        fuente = inspect.getsource(texts.loop)
        rama = fuente[fuente.index("if provider == 'meta':"):fuente.index("elif provider == 'gemini-web':")]
        self.assertEqual([l.strip() for l in rama.splitlines()[1:] if l.strip()],
                         ["sys.path.insert(0, str(ROOT / 'scripts'))", 'import meta_web',
                          'args.send = meta_web.make_send(args.meta_port)'])
        self.assertNotIn('provider', inspect.signature(texts.build_prompt).parameters)
        self.assertNotIn('provider', inspect.signature(texts.validate_text).parameters)

    def test_meta_web_no_tiene_prompt_ni_validador_propios(self):
        fuente = (ROOT / 'scripts/meta_web.py').read_text(encoding='utf-8')
        for propio in ('def build_prompt', 'def validate_text', 'modulos_permitidos', "'categorias'"):
            self.assertNotIn(propio, fuente)

    def test_la_entrada_comun_es_la_de_amazon(self):
        self.assertIn('que_formato_elegir', texts.RETIRED_MODULES)
        self.assertIn('genero_amazon', texts.LABEL_EVIDENCE)
        p = {'id': 'isbn-1', 'familia': 'narrativa',
             'modulos_permitidos': [{'modulo': 'para_quien', 'titulo': 'Para quién es', 'necesidad': 'x'}],
             'evidencias': {'titulo': 'T', 'genero_amazon': ['Novela > Fantasía > Épica'], 'sinopsis_editorial': 'x' * 300},
             'clasificacion_actual': {}, 'afines_ids': {}}
        prompt = texts.build_prompt([p])
        self.assertIn('genero_amazon', prompt)
        self.assertNotIn('"categorias"', prompt)


if __name__ == '__main__':
    unittest.main()
