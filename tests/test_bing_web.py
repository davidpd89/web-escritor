"""Descarga de las citas de Copilot: no abre el navegador sin motivo, distingue sesión caducada de página cambiada."""
import contextlib
import datetime as dt
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bing_web as b  # noqa: E402
import visibilidad as v  # noqa: E402

LUNES = dt.date(2026, 12, 28)
SIN_SESION = 'https://www.bing.com/webmasters/about?siteUrl=https://davidportodiaz.com/&from=aiperformance'


class Falsa:
    """Pestaña de mentira: `botones` son los que existen; cada descarga deja un CSV."""

    def __init__(self, carpeta, url=b.URL, botones=('Download', 'Pages', 'Download all')):
        self.carpeta, self.url, self.botones, self.pulsados = carpeta, url, botones, []

    def cmd(self, *_, **__):
        return {}

    def ir(self, url):
        """La dirección la fija cada prueba."""

    def js(self, _):
        return self.url

    def al_frente(self):
        return True

    def pulsar(self, texto):
        if texto not in self.botones:
            return False
        self.pulsados.append(texto)
        if texto.startswith('Download'):
            (self.carpeta / f'{len(self.pulsados)}.csv').write_text(texto, encoding='utf-8')
        return True


class Descarga(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)

    def test_baja_por_dia_y_por_pagina_pero_no_las_consultas(self):
        p = Falsa(self.carpeta)
        self.assertEqual(b.obtener(p, self.carpeta, dormir=lambda s: None), ['Download', 'Download all'])
        self.assertEqual(p.pulsados, ['Download', 'Pages', 'Download all'])

    def test_pagina_cambiada_no_es_sesion_caducada(self):
        avisar = mock.Mock()
        with self.assertRaises(v.SinDatos):
            b.obtener(Falsa(self.carpeta, botones=()), self.carpeta, avisar, lambda s: None)
        avisar.assert_not_called()

    def test_sin_sesion_avisa_y_sigue_cuando_david_entra(self):
        p = Falsa(self.carpeta, SIN_SESION)

        def avisar():
            p.url = b.WEBMASTERS + 'home'
            return True
        self.assertEqual(len(b.obtener(p, self.carpeta, avisar, lambda s: None)), 2)

    def test_sin_sesion_y_ya_avisado_no_espera(self):
        dormir = mock.Mock()
        with self.assertRaises(b.SinSesion):
            b.obtener(Falsa(self.carpeta, SIN_SESION), self.carpeta, lambda: False, dormir)
        self.assertEqual(dormir.call_count, b.RENOVAR_S)

    def test_renovar_la_sesion_no_es_perderla(self):
        p, avisar = Falsa(self.carpeta, 'https://login.live.com/x'), mock.Mock()
        self.assertEqual(len(b.obtener(p, self.carpeta, avisar, lambda s: setattr(p, 'url', b.URL))), 2)
        avisar.assert_not_called()

    def test_direcciones(self):
        for url, esperado in ((b.URL, 'dentro'), (SIN_SESION, 'sin sesion'), ('https://login.live.com/x', 'sin sesion'),
                              ('about:blank', 'otra'), (None, 'otra')):
            self.assertEqual(b.estado(url), esperado)
        self.assertFalse(b.sobra('https://chatgpt.com/'))


class Orden(unittest.TestCase):
    def _main(self, historico, bajar):
        salida = io.StringIO()
        with mock.patch.object(v, 'leer_historico', return_value=historico), \
                mock.patch.object(v, 'guardar') as guardar, contextlib.redirect_stdout(salida):
            return b.main([], bajar, LUNES), guardar, salida.getvalue()

    def test_al_dia_no_abre_el_navegador(self):
        bajar = mock.Mock()
        h = {'semanas': {'2026-12-19': {'copilot': {'citas': 0}}}, 'bing_ia': {}}
        self.assertEqual(self._main(h, bajar)[0], 0)
        bajar.assert_not_called()

    def test_fallo_o_semana_sin_publicar_no_guarda(self):
        corto = '"Date","Citations"\n"12/20/2026 12:00:00 AM","1"\n'
        for bajar in (mock.Mock(side_effect=b.SinSesion), mock.Mock(side_effect=v.SinDatos('x')),
                      mock.Mock(return_value=[corto])):
            codigo, guardar, salida = self._main(v._vacio(), bajar)
            self.assertEqual(codigo, 1)
            self.assertIn('::warning::copilot', salida)
            guardar.assert_not_called()


if __name__ == '__main__':
    unittest.main()
