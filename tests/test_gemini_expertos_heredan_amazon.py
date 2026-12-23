"""Contrato: gemini-meta hereda los textos de ficha con el árbol de Amazon y expertos no escribe fichas (24/12/2026).

`web-escritor-gemini-meta-9229-9239` lanza `scripts/textos_web_carriles.py`: cada carril (Gemini 9267, Meta 9239,
Copilot 9264) ejecuta `textos_web_bucle.py`, que llama a `reading-texts.py run --proveedor=<carril>`. El proveedor
solo cambia el canal de envío (`make_send`); el prompt (`build_prompt`, con `genero_amazon`), los módulos y el
contrato de calidad (`validate_text`) son los de #2811. Al arrancar, el supervisor deja su árbol en origin/main con
la misma función que textos-meta (`meta_bucle.refrescar_arbol`): el 24/12 el árbol operativo seguía sin #2811.

`web-escritor-expertos` (`expertos_gpt.py`) responde las preguntas de `empleados-expertos.yml` y abre issues sobre la
web: no escribe fichas ni lee el catálogo de lectura, así que no tiene campos de Amazon que heredar. Si algún día
escribiera textos de ficha, tendría que hacerlo por `reading-texts.py`: este test lo vigila.
Ver .ci/gemini-expertos-con-amazon-2026-12-24.md y tests/test_textos_meta_hereda_amazon.py (#2831).
"""
import importlib.util
import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


carriles = load('carriles_hereda', 'scripts/textos_web_carriles.py')
bucle = load('textos_web_bucle_hereda', 'scripts/textos_web_bucle.py')
texts = load('reading_texts_gemini_hereda', 'scripts/reading-texts.py')

ENVIO = {
    'gemini-web': ['from gemini_web import make_send', 'args.send = make_send(args.port)'],
    'copilot-web': ['from copilot_web import make_send', 'args.send = make_send(args.port)'],
    'meta': ["sys.path.insert(0, str(ROOT / 'scripts'))", 'import meta_web',
             'args.send = meta_web.make_send(args.meta_port)'],
}


def rama(proveedor):
    """Líneas de la rama de `loop` que prepara el envío de un proveedor web."""
    fuente = inspect.getsource(texts.loop)
    inicio = fuente.index(f"if provider == '{proveedor}':") if proveedor == 'meta' else \
        fuente.index(f"elif provider == '{proveedor}':")
    fin = fuente.index('elif provider', inicio + 10)
    return [l.strip() for l in fuente[inicio:fin].splitlines()[1:] if l.strip()]


class GeminiMetaHeredaAmazon(unittest.TestCase):
    def test_cada_carril_acaba_en_reading_texts_con_su_proveedor(self):
        args = SimpleNamespace(base=Path('base'), agrupar_autor=True, batch=6, out=Path('out'))
        for name, provider, port, reverse in carriles.CARRILES:
            orden = carriles.orden(args, name, provider, port, reverse)
            self.assertEqual(Path(orden[2]).name, 'textos_web_bucle.py')
            self.assertEqual(orden[orden.index('--proveedor') + 1], provider)
            hijo = bucle.orden(SimpleNamespace(proveedor=provider, puerto=port, estado='e.json', out='out', horas=1,
                                               parte=None, desde_final=reverse, agrupar_autor=True, batch=6))
            self.assertEqual(Path(hijo[2]).name, 'reading-texts.py')
            self.assertEqual(hijo[3], 'run')
            self.assertIn(f'--proveedor={provider}', hijo)
            self.assertIn('--refresh-data', hijo)

    def test_el_proveedor_solo_cambia_el_envio(self):
        for provider in {p for _, p, _, _ in carriles.CARRILES}:
            self.assertEqual(rama(provider), ENVIO[provider], provider)
        self.assertNotIn('provider', inspect.signature(texts.build_prompt).parameters)
        self.assertNotIn('provider', inspect.signature(texts.validate_text).parameters)

    def test_los_canales_web_no_tienen_prompt_ni_validador_propios(self):
        for script in ('gemini_web.py', 'copilot_web.py', 'meta_web.py', 'textos_web_bucle.py',
                       'textos_web_carriles.py'):
            fuente = (ROOT / 'scripts' / script).read_text(encoding='utf-8')
            for propio in ('def build_prompt', 'def validate_text', 'modulos_permitidos', "'categorias'"):
                self.assertNotIn(propio, fuente, f'{script}: {propio}')

    def test_el_supervisor_actualiza_el_arbol_con_la_funcion_de_textos_meta(self):
        funcion = carriles.ACTUALIZAR_ARBOL
        self.assertEqual((funcion.__module__, funcion.__name__), ('meta_bucle', 'refrescar_arbol'))
        self.assertEqual(Path(funcion.__code__.co_filename).resolve(), (ROOT / 'scripts/meta_bucle.py').resolve())
        fuente = inspect.getsource(carriles.servir)
        # Antes de comprobar el código y fijar el commit, y antes de lanzar ningún carril.
        self.assertLess(fuente.index('ACTUALIZAR_ARBOL(ROOT)'), fuente.index("git('rev-parse', 'HEAD')"))
        self.assertLess(fuente.index('ACTUALIZAR_ARBOL(ROOT)'), fuente.index('subprocess.Popen'))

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


class ExpertosNoEscribeFichas(unittest.TestCase):
    def test_expertos_no_tiene_prompt_de_ficha_ni_lee_el_catalogo(self):
        for script in ('expertos_gpt.py', 'empleados_expertos.py'):
            fuente = (ROOT / 'scripts' / script).read_text(encoding='utf-8')
            for ajeno in ('def build_prompt', 'def validate_text', 'reading-catalogue', 'reading-texts',
                          'modulos_permitidos', 'genero_amazon'):
                self.assertNotIn(ajeno, fuente, f'{script}: {ajeno}')

    def test_las_preguntas_de_los_expertos_no_son_de_fichas(self):
        for prompt in (ROOT / '.github' / 'empleados').glob('*.md'):
            texto = prompt.read_text(encoding='utf-8')
            for ajeno in ('modulos_permitidos', 'sinopsis_editorial', 'que_formato_elegir'):
                self.assertNotIn(ajeno, texto, f'{prompt.name}: {ajeno}')


if __name__ == '__main__':
    unittest.main()
