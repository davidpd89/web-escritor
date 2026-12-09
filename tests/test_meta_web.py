"""Textos con Meta AI por el chat web: turnos en el mismo chat, respuesta estable, pestaña cerrada siempre."""
from pathlib import Path
import importlib.util
import sys
import types
import unittest
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('meta_web', RAIZ / 'scripts/meta_web.py')
meta = importlib.util.module_from_spec(spec)
sys.modules['meta_web'] = meta
spec.loader.exec_module(meta)


class Reloj:
    def __init__(self):
        self.t = 0.0

    def time(self):
        return self.t


class Caja:
    def __init__(self, pagina):
        self.pagina = pagina

    @property
    def first(self):
        return self

    def click(self):
        pass

    def wait_for(self, timeout):
        if not self.pagina.con_sesion:
            raise TimeoutError('sin compositor')

    def press(self, tecla):
        self.pagina.enviar()

    def count(self):
        return 0  # sin botón de detener


class Rol:
    def __init__(self, n, pagina=None, nombre=''):
        self.n, self.pagina, self.nombre = n, pagina, nombre

    @property
    def first(self):
        return self

    def count(self):
        return self.n

    def click(self, timeout=None):
        self.pagina.pulsados.append(self.nombre)


class Pagina:
    """Cada mensaje enviado produce una respuesta que crece en dos pasos y luego se queda quieta."""

    def __init__(self, reloj, respuestas, con_sesion=True):
        self.reloj, self.respuestas, self.con_sesion = reloj, list(respuestas), con_sesion
        self.mensajes, self.escrito, self.visibles = [], '', []
        self.cerrada = False
        self.keyboard = types.SimpleNamespace(insert_text=self._escribir)
        self.cuerpo, self.botones, self.pulsados = '', set(), []

    def goto(self, url, timeout):
        self.url = url

    def locator(self, sel):
        return Caja(self)

    def inner_text(self, sel, timeout=None):
        return self.cuerpo

    def get_by_role(self, rol, name):
        if name in self.botones:
            return Rol(1, self, name)
        return Rol(0 if self.con_sesion else int(name == 'Iniciar sesión'))

    def _escribir(self, texto):
        self.escrito += texto

    def enviar(self):
        self.mensajes.append(self.escrito)
        self.escrito = ''
        completa = self.respuestas.pop(0)
        self.visibles.append([completa[:len(completa) // 2], completa])

    def wait_for_timeout(self, ms):
        self.reloj.t += ms / 1000

    def evaluate(self, js, sel):
        if not self.visibles:
            return {'n': 0, 't': ''}
        pasos = self.visibles[-1]
        texto = pasos.pop(0) if len(pasos) > 1 else pasos[0]
        return {'n': len(self.visibles), 't': texto}

    def close(self):
        self.cerrada = True


def preparar(pagina, reloj):
    contexto = types.SimpleNamespace(new_page=lambda: pagina)
    navegador = types.SimpleNamespace(contexts=[contexto])
    pw = mock.Mock()
    pw.chromium.connect_over_cdp.return_value = navegador
    sync = mock.Mock(return_value=mock.Mock(start=mock.Mock(return_value=pw)))
    modulo = types.ModuleType('playwright.sync_api')
    modulo.sync_playwright = sync
    parches = [mock.patch.dict(sys.modules, {'playwright': types.ModuleType('playwright'),
                                             'playwright.sync_api': modulo}),
               mock.patch.object(meta.time, 'time', reloj.time)]
    return parches, pw


class MetaWeb(unittest.TestCase):
    def correr(self, pagina, reloj, follow_up, wait_min=3):
        parches, pw = preparar(pagina, reloj)
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        self.assertEqual(send.origen, 'meta-web')
        send('pregunta', None, wait_min, follow_up)
        return pw

    def test_turnos_en_el_mismo_chat_y_pestana_cerrada(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['{"fichas": []} uno', '{"fichas": []} dos'])
        vistas = []

        def follow_up(respuesta, n):
            vistas.append((n, respuesta))
            return 'corrige' if n == 1 else None

        pw = self.correr(pagina, reloj, follow_up)
        self.assertEqual(pagina.mensajes, ['pregunta', 'corrige'])
        # Se devuelve la respuesta completa, no el trozo a medio escribir.
        self.assertEqual(vistas, [(1, '{"fichas": []} uno'), (2, '{"fichas": []} dos')])
        self.assertTrue(pagina.cerrada)
        pw.chromium.connect_over_cdp.assert_called_once_with('http://127.0.0.1:9265', timeout=15000)

    def test_respuesta_vacia_falla_y_cierra(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [''])
        with self.assertRaises(TimeoutError):
            self.correr(pagina, reloj, lambda r, n: None)
        self.assertTrue(pagina.cerrada)

    def test_sin_sesion_avisa(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [], con_sesion=False)
        with self.assertRaises(meta.SinSesion):
            self.correr(pagina, reloj, lambda r, n: None)

        # La pestaña propia se cierra también cuando no llega a servir.
        self.assertTrue(pagina.cerrada)

    def test_perplexity_usa_su_url_selectores_y_origen(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['{"fichas": []}'])
        selectores = []
        evaluar = pagina.evaluate
        pagina.evaluate = lambda js, sel: (selectores.append(sel), evaluar(js, sel))[1]
        parches, _pw = preparar(pagina, reloj)
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265, sitio='perplexity')
        self.assertEqual(send.origen, 'perplexity-web')
        send('pregunta', None, 3, lambda r, n: None)
        self.assertEqual(pagina.url, 'https://www.perplexity.ai/')
        self.assertEqual(set(selectores), {'div.prose'})
        self.assertTrue(pagina.cerrada)

    def test_limite_gratuito_al_abrir_pide_dormir_y_cierra(self):
        """09/12: Perplexity sin cupo gratuito; cada lote esperaba 20 min y se apartaba sin culpa del libro."""
        reloj = Reloj()
        pagina = Pagina(reloj, [])
        pagina.cuerpo = 'Has alcanzado tu límite de búsquedas gratuitas. Tu acceso se restablecerá en unas horas.'
        with self.assertRaises(meta.SinCupo) as ctx:
            self.correr(pagina, reloj, lambda r, n: None)
        self.assertEqual(ctx.exception.segundos, meta.SIN_CUPO_ESPERA_S)
        self.assertTrue(pagina.cerrada)
        self.assertEqual(pagina.mensajes, [])

    def test_limite_que_aparece_tras_enviar_se_nombra_como_cupo(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [''])  # sin respuesta: agota el plazo

        def enviar():
            pagina.cuerpo = 'You have reached your limit of free searches'
            raise TimeoutError('clic')
        pagina.enviar = enviar
        with self.assertRaises(meta.SinCupo):
            self.correr(pagina, reloj, lambda r, n: None)
        self.assertTrue(pagina.cerrada)

    def test_aviso_de_cookies_se_cierra_con_solo_las_necesarias(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['ok'])
        pagina.botones = {'Solo las necesarias'}
        self.correr(pagina, reloj, lambda r, n: None)
        self.assertEqual(pagina.pulsados, ['Solo las necesarias'])

    def test_el_cli_acepta_meta_y_perplexity(self):
        texto = (RAIZ / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        self.assertIn("'meta'", texto)
        self.assertIn('meta_web.make_send(args.meta_port)', texto)
        self.assertIn("'perplexity'", texto)
        self.assertIn("meta_web.make_send(args.meta_port, sitio='perplexity')", texto)


if __name__ == '__main__':
    unittest.main()
