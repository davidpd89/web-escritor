"""Modo de ChatGPT web por proceso (config/gpt-modos.json): fichero válido, GPT_MODO manda y todo proceso usado existe."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import gpt_modo  # noqa: E402

CONFIG = json.loads(gpt_modo.CONFIG.read_text(encoding='utf-8'))
USOS = re.compile(r"GPT_PROCESO['\"]?\s*[:=]\s*['\"]([a-z-]+)['\"]|gpt_modo\('([a-z-]+)'\)|preguntar\([^)]*'([a-z-]+)'\)")


class GptModo(unittest.TestCase):
    def test_config_valida(self):
        self.assertIn(CONFIG['por_defecto'], gpt_modo.MODOS)
        for proceso, modo in CONFIG['procesos'].items():
            self.assertIn(modo, gpt_modo.MODOS, proceso)

    def test_todo_proceso_usado_esta_en_config(self):
        usados = set()
        for ruta in (ROOT / 'scripts').glob('*.py'):
            for m in USOS.finditer(ruta.read_text(encoding='utf-8')):
                usados.add(next(g for g in m.groups() if g))
        self.assertTrue(usados)
        self.assertEqual(sorted(usados - set(CONFIG['procesos'])), [])

    def test_gpt_modo_manda_y_desconocido_falla(self):
        with mock.patch.dict(os.environ, {'GPT_MODO': 'Instant'}):
            self.assertEqual(gpt_modo.modo('expertos'), 'instant')
        with mock.patch.dict(os.environ, {'GPT_MODO': 'extra'}), self.assertRaises(ValueError):
            gpt_modo.modo('expertos')

    def test_por_defecto_si_no_esta(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'GPT_MODO': ''}):
            cfg = Path(tmp) / 'c.json'
            cfg.write_text(json.dumps({'por_defecto': 'instant', 'procesos': {'a': 'high'}}), encoding='utf-8')
            self.assertEqual(gpt_modo.modo('a', cfg), 'high')
            self.assertEqual(gpt_modo.modo('b', cfg), 'instant')

    def test_consulta_mjs_lee_el_mismo_fichero(self):
        js = (ROOT / 'scripts' / 'gpt-consulta.mjs').read_text(encoding='utf-8')
        self.assertIn("config/gpt-modos.json", js)
        self.assertIn('GPT_PROCESO', js)
        self.assertNotIn('Siempre High', js)

class SubidaSola(unittest.TestCase):
    """26/12/2026: con Instantánea puesta, ChatGPT pasó solo a 6.2 Sol Alta en una consulta automática."""

    def test_reconoce_el_aviso_y_solo_actua_en_instant(self):
        fuente = (Path(__file__).resolve().parents[1] / 'scripts/gpt-consulta.mjs').read_text(encoding='utf-8')
        patron = re.compile(re.search('const SUBIDA = /(.+)/i;', fuente)[1], re.I)
        self.assertTrue(patron.search('Se ha cambiado a 6.2 Sol Alta para ejecutar una tarea más compleja'))
        self.assertFalse(patron.search('Se ha cambiado a otra pestaña'))
        self.assertIn("if (MODO !== 'instant' || subidas >= 3) return;", fuente)
        self.assertEqual(fuente.count('await quedarseEnInstant();'), 2)


if __name__ == '__main__':
    unittest.main()
