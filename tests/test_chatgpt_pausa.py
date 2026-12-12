"""Bloqueo del servicio: pausa de horas compartida; expira sin intervención y no penaliza libros."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import chatgpt_pausa as pausa


class PausaTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, {'CHATGPT_PAUSA_DIR': tmp}))

    def test_bloqueo_visible_persiste_entre_instancias_y_expira_solo(self):
        page = mock.Mock()
        page.get_by_text.return_value.all.return_value = [mock.Mock(**{
            'is_visible.return_value': True,
            'inner_text.return_value': 'Unusual activity has been detected from your device. Try again later.'})]
        with self.assertRaises(pausa.ChatGPTUnusualActivity) as caught:
            pausa.comprobar_pagina(page)
        self.assertGreaterEqual(caught.exception.segundos, 3 * 3600 - 1)
        with self.assertRaises(pausa.ChatGPTUnusualActivity):
            pausa.comprobar_pausa()
        self.assertEqual(pausa.control().remaining(clock=lambda: 10**12), 0)
        with mock.patch.object(pausa, 'control', return_value=mock.Mock(**{'remaining.return_value': 0})):
            pausa.comprobar_pausa()

    def test_una_pausa_mas_larga_no_se_acorta(self):
        pausa.control().pause(8 * 3600)
        with self.assertRaises(pausa.ChatGPTUnusualActivity) as caught:
            pausa.comprobar_texto('Hemos detectado actividad inusual')
        self.assertGreaterEqual(caught.exception.segundos, 8 * 3600 - 1)

    def test_menciones_y_mensajes_ocultos_no_bloquean(self):
        pausa.comprobar_texto('Una novela sobre unusual activity y otros asuntos.')
        page = mock.Mock()
        page.get_by_text.return_value.all.return_value = [mock.Mock(**{'is_visible.return_value': False})]
        pausa.comprobar_pagina(page)
        pausa.comprobar_pausa()

    def test_textos_no_gastan_intentos_y_reanudan_el_mismo_lote(self):
        spec = importlib.util.spec_from_file_location('rt_pausa', ROOT / 'scripts/reading-texts.py')
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        args, state = SimpleNamespace(port=0, wait_min=1), {}
        with mock.patch.object(rt, 'converse', side_effect=[pausa.ChatGPTUnusualActivity(10800), [{'id': 'a'}]]), \
             mock.patch.object(rt, 'esperar') as sleep:
            self.assertEqual(rt.consult_batch([{'id': 'a'}], state, args), rt.SIN_SESION)
            sleep.assert_called_once_with(args, 10800)
            self.assertEqual(rt.consult_batch([{'id': 'a'}], state, args), [{'id': 'a'}])
        self.assertEqual(state, {})

    def test_pausa_activa_impide_abrir_navegador(self):
        spec = importlib.util.spec_from_file_location('rt_pausa_previa', ROOT / 'scripts/reading-texts.py')
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        pausa.control().pause(10800)
        with mock.patch.object(rt, 'rrss') as browser, self.assertRaises(pausa.ChatGPTUnusualActivity):
            rt.chat('pregunta', 0, 1, lambda *_: None)
        browser.assert_not_called()

    def test_fichas_de_autor_y_sello_esperan_y_reanudan_sin_gastar_intentos(self):
        for filename in ('reading-author-texts.py', 'reading-publisher-texts.py'):
            with self.subTest(filename=filename):
                spec = importlib.util.spec_from_file_location('ficha_pausa', ROOT / 'scripts' / filename)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                args = SimpleNamespace(hours=1, max=1, slug=None, port=0, wait_min=1, publish_every=0)
                state = {}
                with mock.patch.object(module, 'context', return_value=({}, [], [])), \
                     mock.patch.object(module, 'pending', return_value=[{'slug': 'autor'}]), \
                     mock.patch.object(module, 'payload', return_value={'slug': 'autor', 'libros_en_la_web': []}), \
                     mock.patch.object(module, 'converse', side_effect=[pausa.ChatGPTUnusualActivity(10800), ({}, [])]), \
                     mock.patch.object(module, 'save', return_value=True) as save, \
                     mock.patch.object(module, 'write_json'), \
                     mock.patch.object(module.time, 'sleep') as sleep, \
                     mock.patch.object(module, 'read_json', return_value=state):
                    result = module._loop(args, state, {'since': 0, 'publishing': None}) if hasattr(module, '_loop') else module.loop(args)
                self.assertEqual(result, 0)
                sleep.assert_called_once_with(10800)
                save.assert_called_once()
                self.assertEqual(state, {})


if __name__ == '__main__':
    unittest.main()
