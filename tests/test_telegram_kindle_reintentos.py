"""Telegram Kindle: si Amazon frena, la tarde tiene más pasadas y solo una envía (lote de avisos 20261228-1744)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Reintentos(unittest.TestCase):
    def test_la_tarea_tiene_al_menos_cuatro_pasadas_por_la_tarde(self):
        texto = (ROOT / 'scripts/install-telegram-kindle-task.ps1').read_text(encoding='utf-8-sig')
        linea = next(l for l in texto.splitlines() if l.startswith('$triggers'))
        horas = re.findall(r"'(\d\d:\d\d)'", linea)
        self.assertGreaterEqual(len(horas), 4, linea)
        self.assertEqual(horas, sorted(horas))
        self.assertIn('-Daily', linea)

    def test_solo_una_pasada_envia_al_dia(self):
        codigo = (ROOT / 'scripts/telegram_kindle.py').read_text(encoding='utf-8')
        self.assertIn("ahora.date().isoformat() in enviados.values() and not args.ver", codigo)


if __name__ == '__main__':
    unittest.main()
