"""Telegram Kindle: si Amazon frena, la tarde tiene más pasadas y solo una envía (lote de avisos 20261228-1744)."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import telegram_kindle as tk  # noqa: E402

PAGINA = ''.join(f'<div id="gridItemRoot" data-asin="B0KINDLE{n:02d}"><img alt="T"><span>0,00 €</span></div>' for n in range(8))


def leer_salvo(rotos):
    def leer(asin):
        if asin in rotos:
            raise OSError('Amazon no ha dado la ficha')
        return {'asin': asin, 'precio_centimos': 0}
    return leer


@mock.patch.object(tk, 'ESPERAS', ())
class UnFalloNoDejaSinEnvio(unittest.TestCase):
    def elegir(self, leer_ficha, pagina=PAGINA, ofertas=()):
        return tk.seleccionar({}, lambda _u: pagina, leer_ficha, lambda: {'ofertas': list(ofertas)})

    def test_una_ficha_que_no_llega_se_salta(self):
        libros, fuera = self.elegir(leer_salvo({'B0KINDLE00'}))
        self.assertTrue(libros)
        self.assertNotIn('B0KINDLE00', [b['asin'] for b in libros])
        self.assertEqual([a for a, _m in fuera], ['B0KINDLE00'])

    def test_con_varios_fallos_seguidos_deja_de_pedir(self):
        pedidas = []

        def leer(asin):
            pedidas.append(asin)
            raise OSError('frenado')

        libros, _fuera = self.elegir(leer)
        self.assertEqual((libros, len(pedidas)), ([], tk.FALLOS_SEGUIDOS))

    def test_sin_lista_de_gratuitos_siguen_las_rebajas(self):
        oferta = {'url': 'https://www.amazon.es/dp/B0REBAJA01', 'formato': 'ebook', 'descuento_pct': 90,
                  'precio_antes_centimos': 1000}
        libros, fuera = self.elegir(lambda a: {'asin': a, 'precio_centimos': 99}, pagina='', ofertas=[oferta])
        self.assertEqual([b['asin'] for b in libros], ['B0REBAJA01'])
        self.assertTrue(fuera[0][1].startswith(tk.SIN_LEER))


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
