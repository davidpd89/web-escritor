"""Textos con Meta AI por el chat web: turnos en el mismo chat, respuesta estable, pestaña cerrada siempre."""
from pathlib import Path
import importlib.util
import sys
import time
import types
import os
import tempfile
import uuid
import unittest
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
TEMP = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(TEMP.cleanup)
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

    def click(self, timeout=None):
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

    def on(self, event, callback):
        pass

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
        if js == meta.VER_RAW:
            self.raw_pedido = getattr(self, 'raw_pedido', 0) + 1
            return 0
        if not self.visibles:
            return {'n': 0, 't': ''}
        pasos = self.visibles[-1]
        texto = pasos.pop(0) if len(pasos) > 1 else pasos[0]
        return {'n': len(self.visibles), 't': texto}

    def close(self):
        self.cerrada = True

    def is_closed(self):
        return self.cerrada

    def bring_to_front(self):
        self.al_frente = True


def preparar(pagina, reloj, pestanas=()):
    contexto = types.SimpleNamespace(new_page=lambda: pagina, pages=list(pestanas), cookies=mock.Mock(return_value=[]),
                                     add_cookies=mock.Mock())
    cdp = mock.Mock()
    navegador = types.SimpleNamespace(contexts=[contexto], new_browser_cdp_session=mock.Mock(return_value=cdp))
    pw = mock.Mock()
    pw.chromium.connect_over_cdp.return_value = navegador
    sync = mock.Mock(return_value=mock.Mock(start=mock.Mock(return_value=pw)))
    modulo = types.ModuleType('playwright.sync_api')
    modulo.sync_playwright = sync
    parches = [mock.patch.dict(os.environ, {'META_CONTROL_DIR': str(Path(TEMP.name) / uuid.uuid4().hex)}),
               mock.patch.dict(sys.modules, {'playwright': types.ModuleType('playwright'),
                                             'playwright.sync_api': modulo}),
               mock.patch.object(meta.time, 'time', reloj.time),
               mock.patch.object(meta, 'abrir_edge', mock.Mock(return_value=False)),
               mock.patch.object(meta, 'avisar_login', mock.Mock(return_value=False)),
               mock.patch.object(meta.atexit, 'register')]
    pw.cdp = cdp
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

    def test_pide_el_texto_en_bruto_del_json_que_meta_dibuja_como_arbol(self):
        """11/12: Meta AI mostraba «JSON{"fichas":[{3 keys}]}» y todos los lotes se rechazaban como «sin respuesta»."""
        reloj = Reloj()
        pagina = Pagina(reloj, ['{"fichas": []}'])
        self.correr(pagina, reloj, lambda r, n: None)
        self.assertGreaterEqual(pagina.raw_pedido, 1)
        self.assertIn('ur-json-tree-toolbar__button', meta.VER_RAW)
        self.assertIn("'raw'", meta.VER_RAW)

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

        # 11/12: con la sesión perdida la pestaña de inicio se queda abierta para que David entre (y el bucle sigue solo).
        self.assertFalse(pagina.cerrada)

    def test_portada_con_login_fuera_del_arbol_accesible_no_reinicia_edge(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [], con_sesion=False)
        pagina.get_by_role = lambda *_a, **_kw: Rol(0)
        locator = pagina.locator
        pagina.locator = lambda sel: types.SimpleNamespace(count=lambda: 1) if sel == meta.ACCESO_SESION else locator(sel)
        parches, pw = preparar(pagina, reloj)
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        with mock.patch.object(meta, 'cerrar_edge') as cerrar:
            with self.assertRaises(meta.SinSesion):
                send('pregunta', None, 3, lambda *_: None)
            cerrar.assert_not_called()
        self.assertFalse(pagina.cerrada)
        self.assertEqual(pagina.mensajes, [])
        self.assertTrue(pagina.al_frente)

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

    def test_reposo_cierra_el_edge_sin_pestanas_con_trabajo(self):
        """10/12: el Edge 9265 (~550 MB) quedaba abierto con el bucle esperando libros nuevos."""
        reloj = Reloj()
        pagina = Pagina(reloj, ['ok'])
        portada = types.SimpleNamespace(url='https://www.meta.ai/')
        parches, pw = preparar(pagina, reloj, [portada, types.SimpleNamespace(url='about:blank')])
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        self.assertFalse(send.reposo())  # sin conectar todavía: nada que cerrar
        send('pregunta', None, 3, lambda r, n: None)
        self.assertTrue(send.reposo())
        pw.cdp.send.assert_called_once_with('Browser.close')
        meta.atexit.register.assert_called_once_with(send.reposo)

    def test_reposo_respeta_la_pestana_de_otro_bucle(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['ok'])
        ajena = types.SimpleNamespace(url='https://www.meta.ai/c/abc')
        parches, pw = preparar(pagina, reloj, [ajena])
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        send('pregunta', None, 3, lambda r, n: None)
        self.assertFalse(send.reposo())
        pw.cdp.send.assert_not_called()

    def test_edge_cerrado_a_mitad_de_lote_se_reabre_y_repite(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['ok'])
        enviar, fallos = pagina.enviar, []

        def enviar_una_vez_cerrado():
            if not fallos:
                fallos.append(1)
                raise RuntimeError('Target page, context or browser has been closed')
            enviar()
        pagina.enviar = enviar_una_vez_cerrado
        pw = self.correr(pagina, reloj, lambda r, n: None)
        self.assertEqual(pw.chromium.connect_over_cdp.call_count, 2)
        self.assertEqual(len(pagina.mensajes), 1)

    def test_abrir_edge_solo_si_el_puerto_esta_cerrado(self):
        lanzar = mock.Mock()
        self.assertFalse(meta.abrir_edge(9265, lanzar=lanzar, abierto=lambda p: True, responde=lambda p: True))
        lanzar.assert_not_called()
        estados = iter([False, False, True])
        with mock.patch.object(meta.os.path, 'exists', return_value=True):
            self.assertTrue(meta.abrir_edge(9265, lanzar=lanzar, abierto=lambda p: next(estados),
                                            dormir=lambda s: None, responde=lambda p: True, matar=mock.Mock()))
        args = lanzar.call_args.args[0]
        self.assertIn('--remote-debugging-port=9265', args)
        self.assertIn('--disable-extensions', args)
        self.assertTrue(any(a.startswith('--user-data-dir=') and a.endswith('.edge-meta-9265') for a in args))

    def test_el_cli_acepta_meta_y_ya_no_perplexity(self):
        """11/12: Perplexity abandonado (18 textos en total y sin cupo): ni entrada, ni opción, ni código."""
        texto = (RAIZ / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        self.assertIn("'meta'", texto)
        self.assertIn('meta_web.make_send(args.meta_port)', texto)
        self.assertNotIn('perplexity', texto.lower())
        self.assertEqual(set(meta.SITIOS), {'meta'})


class RecuperacionDelEdge(unittest.TestCase):
    """10/12 18:23: el Edge 9265 se cayó y el bucle no volvió a producir. Cada clase de fallo, su recuperación."""

    def test_edge_colgado_se_cierra_por_su_perfil_y_se_reabre(self):
        lanzar, matar = mock.Mock(), mock.Mock()
        estados = iter([True, False, True])  # abierto sin responder; tras cerrar, puerto cerrado; el nuevo abre
        with mock.patch.object(meta.os.path, 'exists', return_value=True):
            self.assertTrue(meta.abrir_edge(9265, lanzar=lanzar, abierto=lambda p: next(estados), dormir=lambda s: None,
                                            responde=lambda p: False, matar=matar))
        matar.assert_called_once_with(9265)
        lanzar.assert_called_once()

    def test_edge_vivo_sin_puerto_se_cierra_y_se_lanza_otra_vez(self):
        """RRSS 13/11: un Edge del perfil vivo sin puerto se queda los arranques nuevos."""
        lanzar, matar = mock.Mock(), mock.Mock()
        tras = {'n': 0}

        def abierto(puerto):
            tras['n'] = lanzar.call_count
            return lanzar.call_count >= 2  # solo el segundo lanzamiento abre el puerto
        with mock.patch.object(meta.os.path, 'exists', return_value=True):
            self.assertTrue(meta.abrir_edge(9265, espera_s=2, lanzar=lanzar, abierto=abierto, dormir=lambda s: None,
                                            responde=lambda p: True, matar=matar))
        self.assertEqual(lanzar.call_count, 2)
        matar.assert_called_once_with(9265)

    def test_si_nunca_abre_el_puerto_falla_con_motivo(self):
        with mock.patch.object(meta.os.path, 'exists', return_value=True), self.assertRaises(RuntimeError):
            meta.abrir_edge(9265, espera_s=1, lanzar=mock.Mock(), abierto=lambda p: False, dormir=lambda s: None,
                            matar=mock.Mock())

    def test_matar_perfil_solo_toca_el_perfil_de_su_puerto(self):
        ejecutar = mock.Mock(return_value=types.SimpleNamespace(stdout='123\r\n456\r\nx\r\n'))
        if meta.os.name == 'nt':
            self.assertEqual(meta.matar_perfil(9265, ejecutar=ejecutar), ['123', '456'])
            script = ejecutar.call_args.args[0][-1]
            self.assertIn('.edge-meta-9265'.lower(), script.lower())
            self.assertIn("-notmatch '--type='", script)
            self.assertNotIn('taskkill', script)

    def test_vigilante_cierra_el_perfil_de_un_edge_que_deja_de_contestar(self):
        matar = mock.Mock()
        with meta.Vigilante(9265, matar=matar, responde=lambda p: False, sondeo_s=0.01, gracia=3) as v:
            for _ in range(200):
                if v.disparado:
                    break
                time.sleep(0.01)
        self.assertTrue(v.disparado)
        matar.assert_called_with(9265)

    def test_vigilante_no_toca_un_edge_que_contesta(self):
        matar = mock.Mock()
        with meta.Vigilante(9265, matar=matar, responde=lambda p: True, sondeo_s=0.01, gracia=2) as v:
            time.sleep(0.15)
        self.assertFalse(v.disparado)
        matar.assert_not_called()

    def test_cerrar_edge_por_cdp_si_responde_y_a_la_fuerza_si_no(self):
        nav, matar = mock.Mock(), mock.Mock()
        abierto = iter([True, False])
        self.assertTrue(meta.cerrar_edge(9265, nav, dormir=lambda s: None, abierto=lambda p: next(abierto), matar=matar,
                                         responde=lambda p: True))
        nav.new_browser_cdp_session.return_value.send.assert_called_once_with('Browser.close')
        matar.assert_not_called()
        # Colgado: ni se intenta por CDP (Playwright se queda esperando) y se cierra el perfil.
        nav2, matar2, estados = mock.Mock(), mock.Mock(), iter([True] * 10 + [False])
        self.assertTrue(meta.cerrar_edge(9265, nav2, dormir=lambda s: None, abierto=lambda p: next(estados), matar=matar2,
                                         responde=lambda p: False))
        nav2.new_browser_cdp_session.assert_not_called()
        matar2.assert_called_once_with(9265)

    def _enviar_con(self, pagina, reloj):
        parches, pw = preparar(pagina, reloj)
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        return meta.make_send(9265), pw

    def test_dos_fallos_seguidos_reinician_el_edge_una_sola_vez_por_tramo(self):
        reloj = Reloj()
        reloj.t = 10000.0
        pagina = Pagina(reloj, [])
        pagina.locator = mock.Mock(side_effect=TimeoutError('Locator.click: Timeout 30000ms exceeded'))
        send, _pw = self._enviar_con(pagina, reloj)
        with mock.patch.object(meta, 'cerrar_edge') as cerrar:
            for _ in range(2):
                with self.assertRaises(TimeoutError):
                    send('pregunta', None, 3, lambda r, n: None)
            self.assertEqual(cerrar.call_count, 1)
            # Sin dejar pasar REINICIO_MIN_S no se vuelve a reiniciar aunque sigan los fallos.
            for _ in range(2):
                with self.assertRaises(TimeoutError):
                    send('pregunta', None, 3, lambda r, n: None)
            self.assertEqual(cerrar.call_count, 1)

    def test_fallos_y_reposo_no_cierran_el_edge_con_otro_trabajador_activo(self):
        reloj = Reloj()
        reloj.t = 10000.0
        pagina = Pagina(reloj, [])
        pagina.locator = mock.Mock(side_effect=TimeoutError('clic'))
        send, _pw = self._enviar_con(pagina, reloj)
        with meta.Control(9265).worker(), mock.patch.object(meta, 'edge_responde', return_value=True), \
                mock.patch.object(meta, 'cerrar_edge') as cerrar:
            for _ in range(2):
                with self.assertRaises(TimeoutError):
                    send('pregunta', None, 3, lambda *_: None)
            self.assertFalse(send.reposo())
            cerrar.assert_not_called()

    def test_un_lote_bueno_pone_a_cero_los_fallos(self):
        reloj = Reloj()
        pagina = Pagina(reloj, ['ok'])
        locator = pagina.locator
        llamadas = {'n': 0}

        def locator_que_falla_una_vez(sel):
            llamadas['n'] += 1
            if llamadas['n'] == 1:
                raise TimeoutError('clic')
            return locator(sel)
        pagina.locator = locator_que_falla_una_vez
        send, _pw = self._enviar_con(pagina, reloj)
        with mock.patch.object(meta, 'cerrar_edge') as cerrar:
            with self.assertRaises(TimeoutError):
                send('pregunta', None, 3, lambda r, n: None)
            send('pregunta', None, 3, lambda r, n: None)  # bueno
            pagina.locator = mock.Mock(side_effect=TimeoutError('clic'))
            with self.assertRaises(TimeoutError):
                send('pregunta', None, 3, lambda r, n: None)
            cerrar.assert_not_called()  # un fallo suelto tras un lote bueno no reinicia

    def test_sin_sesion_repone_las_cookies_de_la_ultima_sesion_buena(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [], con_sesion=False)
        ctx = types.SimpleNamespace(new_page=lambda: pagina, cookies=mock.Mock(),
                                    add_cookies=mock.Mock(side_effect=lambda c: setattr(pagina, 'con_sesion', True)))
        estado = {'puerto': 9265, 'ctx': ctx, 'cookies': [{'name': 'sesion'}]}
        with mock.patch.object(meta, 'avisar_login') as avisar:
            self.assertIs(meta._abrir(ctx, estado=estado), pagina)
        ctx.add_cookies.assert_called_once_with([{'name': 'sesion'}])
        avisar.assert_not_called()
        self.assertFalse(pagina.cerrada)

    def test_sin_sesion_y_sin_copia_avisa_deja_la_pestana_y_frena_el_reposo(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [], con_sesion=False)
        parches, _pw = preparar(pagina, reloj, [types.SimpleNamespace(url='https://www.meta.ai/')])
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        with self.assertRaises(meta.SinSesion) as ctx:
            send('pregunta', None, 3, lambda r, n: None)
        self.assertEqual(ctx.exception.segundos, meta.SIN_SESION_ESPERA_S)
        meta.avisar_login.assert_called_once_with(9265)
        self.assertFalse(pagina.cerrada)  # David entra en esa pestaña
        self.assertTrue(pagina.al_frente)
        self.assertFalse(send.reposo())  # el Edge no se cierra mientras espera su inicio de sesión

    def test_sin_sesion_no_cuenta_como_fallo_del_edge(self):
        reloj = Reloj()
        pagina = Pagina(reloj, [], con_sesion=False)
        parches, _pw = preparar(pagina, reloj)
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        send = meta.make_send(9265)
        with mock.patch.object(meta, 'cerrar_edge') as cerrar:
            for _ in range(3):
                with self.assertRaises(meta.SinSesion):
                    send('pregunta', None, 3, lambda r, n: None)
            cerrar.assert_not_called()

    def test_aviso_de_sesion_una_vez_cada_tanto(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            marca = Path(tmp) / 'aviso.txt'
            ntfy = mock.Mock(return_value=True)
            reloj = [1000.0]
            self.assertTrue(meta.avisar_login(9265, ntfy=ntfy, marca=marca, ahora=lambda: reloj[0]))
            reloj[0] = marca.stat().st_mtime + 60
            self.assertFalse(meta.avisar_login(9265, ntfy=ntfy, marca=marca, ahora=lambda: reloj[0]))
            reloj[0] = marca.stat().st_mtime + meta.AVISO_H * 3600 + 1
            self.assertTrue(meta.avisar_login(9265, ntfy=ntfy, marca=marca, ahora=lambda: reloj[0]))
            self.assertEqual(ntfy.call_count, 2)
            self.assertNotIn('=', ntfy.call_args.args[1])  # solo el puerto y la acción: nada de claves ni cookies

    def test_aviso_sin_ntfy_no_tumba_el_lote(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            marca = Path(tmp) / 'aviso.txt'
            self.assertFalse(meta.avisar_login(9265, ntfy=mock.Mock(side_effect=OSError('sin red')), marca=marca))
            self.assertIn('NO enviado', marca.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
