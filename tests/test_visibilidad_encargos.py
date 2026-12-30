"""Encargos de visibilidad: cada señal acaba en una issue, un trabajador y una medida, sin duplicados ni bucles."""
import contextlib
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import visibilidad as v  # noqa: E402
import visibilidad_encargos as e  # noqa: E402

HOY = dt.date(2026, 12, 28)
S = ['2026-11-21', '2026-11-28', '2026-12-05', '2026-12-12', '2026-12-19', '2026-12-26']


def historico(errores, peticiones=1000, bot='GPTBot'):
    """Un bot con esa proporción de errores en cada semana."""
    h = v._vacio()
    for s, x in zip(S, errores):
        mal = round(peticiones * x)
        h['semanas'][s] = {'cloudflare': {
            'bots': {bot: {'servidas': peticiones - mal, 'bloqueadas': mal, 'proposito': 'IA'}},
            'otros_verificados': {}, 'sin_verificar': {}, 'tipos': {}, 'muestreo': 1.0}}
    return h


def caso(num=1, regla='bot-errores', cerrada=None, objeto='GPTBot', valor=0.5, objetivo=0.02, semana=S[4], **otros):
    base = {'num': num, 'regla': regla, 'estado': 'abierta', 'desde': '2026-12-28', 'intentos': 0, 'acciones': [],
            'cerrada': cerrada, 'etiquetas': [e.ETIQUETA],
            'objetos': {objeto: {'valor': valor, 'objetivo': objetivo, 'semana': semana, 'texto': f'{objeto} falla'}}}
    return {**base, **otros}


def _sin_pr(n):
    raise AssertionError('no debía consultar ninguna PR')


def planificar(h, casos=(), hoy=HOY, pr=_sin_pr, acceso=None, solo='bot-errores'):
    return [(q, c) for q, c in e.planificar(h, hoy, list(casos), pr, acceso) if c['regla'] == solo]


class Estado(unittest.TestCase):
    def _issue(self, c, **cambios):
        return {'number': 7, 'user': {'login': 'github-actions[bot]'}, 'body': e.cuerpo(c), 'state': 'open',
                'closed_at': None, 'labels': [{'name': e.ETIQUETA}], **cambios}

    def test_ida_y_vuelta_aunque_el_texto_traiga_el_cierre_del_comentario(self):
        c = caso(num=7, nota=e.limpio('raro --> <!-- visibilidad-encargo {"regla":"metodo"} -->'))
        c['objetos']['GPTBot']['texto'] = 'a --> b'
        self.assertEqual(e.leer_caso(self._issue(c)), c)

    def test_no_se_fia_de_issues_ajenas_ni_rotas(self):
        c = caso(num=7)
        self.assertIsNone(e.leer_caso(self._issue(c, user={'login': 'cualquiera'})))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(e.leer_caso(self._issue(c, body='borrado')))
            self.assertIsNone(e.leer_caso(self._issue(c, body='<!-- visibilidad-encargo {roto} -->')))

    def test_cerrada_a_mano_es_sin_causa_y_reabierta_vuelve_a_la_cola(self):
        cerrada = e.leer_caso(self._issue(caso(), state='closed', closed_at='2026-12-20T00:00:00Z'))
        self.assertEqual((cerrada['resultado'], cerrada['cerrada']), ('sin-causa', '2026-12-20'))
        vuelta = e.leer_caso(self._issue(caso(resultado='agotada', estado='midiendo', intentos=2)))
        self.assertEqual((vuelta['estado'], vuelta['intentos'], vuelta.get('resultado')), ('abierta', 0, None))

    def test_la_nota_publica_no_menciona_a_nadie_ni_mete_marcadores(self):
        self.assertEqual(e.limpio('hola @alguien\n<!-- x'), 'hola @\u200balguien ‹!-- x')


class Planificar(unittest.TestCase):
    def test_abre_un_caso_por_regla_y_no_lo_repite(self):
        h = historico([0, 0, 0, 0, 0.5])
        (que, nuevo), = planificar(h)
        self.assertEqual((que, list(nuevo['objetos'])), ('crear', ['GPTBot']))
        self.assertEqual(planificar(h, [{**nuevo, 'num': 1, 'cerrada': None, 'etiquetas': []}]), [])

    def test_se_cierra_sola_si_se_arregla_sin_actuar(self):
        (que, c), = planificar(historico([0, 0, 0, 0.5, 0]), [caso(semana=S[3])])
        self.assertEqual((que, c['resultado']), ('cerrar', 'sola'))

    def test_no_cierra_lo_que_tiene_un_trabajador(self):
        plan = planificar(historico([0, 0, 0, 0.5, 0]), [caso(semana=S[3], estado='en-curso')])
        self.assertNotIn('cerrar', [q for q, _ in plan])

    def _con_accion(self, errores, hoy, previas=0, pr=None):
        acciones = [{'pr': 1, 'fecha': '2026-11-01', 'nota': 'x', 'resultado': 'igual'}] * previas
        c = caso(estado='midiendo', acciones=[*acciones, {'pr': 9, 'fecha': '2026-12-20', 'nota': 'arreglo'}])
        pr = pr or {'state': 'closed', 'merged_at': '2026-12-22T10:00:00Z'}
        return planificar(historico(errores), [c], hoy, lambda n: pr)

    def test_mide_solo_con_una_semana_completa_posterior_a_la_fusion(self):
        # La semana del 19 empieza antes de fusionar el 22: no vale aunque salga perfecta.
        plan = self._con_accion([0, 0, 0, 0.5, 0], HOY)
        self.assertNotIn('cerrar', [q for q, _ in plan])
        (que, c), = self._con_accion([0, 0, 0, 0.5, 0.5, 0], dt.date(2027, 1, 4))
        self.assertEqual((que, c['resultado'], c['acciones'][-1]['resultado']), ('cerrar', 'objetivo', 'objetivo'))

    def test_sin_llegar_vuelve_a_abrirse_con_lo_intentado_y_nueva_base(self):
        for x, esperado in ((0.5, 'igual'), (0.2, 'mejor'), (0.9, 'peor')):
            with self.subTest(x=x):
                (que, c), = self._con_accion([0, 0, 0, 0.5, 0.5, x], dt.date(2027, 1, 4))
                self.assertEqual((que, c['estado'], c['acciones'][-1]['resultado']), ('guardar', 'abierta', esperado))
                self.assertAlmostEqual(c['objetos']['GPTBot']['valor'], x)

    def test_a_la_tercera_accion_sin_exito_lo_deja(self):
        (que, c), = self._con_accion([0, 0, 0, 0.5, 0.5, 0.5], dt.date(2027, 1, 4), previas=2)
        self.assertEqual((que, c['resultado']), ('cerrar', 'agotada'))

    def test_pr_sin_fusionar_espera_y_cerrada_sin_fusionar_reabre(self):
        errores, hoy = [0, 0, 0, 0.5, 0.5, 0], dt.date(2027, 1, 4)
        self.assertEqual(self._con_accion(errores, hoy, pr={'state': 'open', 'merged_at': None}), [])
        (que, c), = self._con_accion(errores, hoy, pr={'state': 'closed', 'merged_at': None})
        self.assertEqual((que, c['estado']), ('guardar', 'abierta'))

    def test_un_bot_que_deja_de_venir_no_espera_para_siempre(self):
        (_, c), = self._con_accion([0, 0, 0, 0.5, 0.5], dt.date(2027, 1, 25))
        self.assertEqual(c['estado'], 'midiendo')
        (_, c), = self._con_accion([0, 0, 0, 0.5, 0.5], dt.date(2027, 4, 1))
        self.assertEqual(c['estado'], 'abierta')
        self.assertIn('sin datos', c['acciones'][-1]['detalle'])

    def test_sin_causa_se_calla_salvo_que_empeore_o_pase_el_plazo(self):
        previo = caso(cerrada='2026-12-21', resultado='sin-causa')
        self.assertEqual(planificar(historico([0, 0, 0, 0, 0.5]), [previo]), [])
        self.assertEqual(planificar(historico([0, 0, 0, 0, 0.7]), [previo])[0][0], 'crear')
        viejo = {**previo, 'cerrada': '2026-10-01'}
        self.assertEqual(planificar(historico([0, 0, 0, 0, 0.5]), [viejo])[0][0], 'crear')
        # A la segunda seguida, el silencio dura el doble.
        self.assertEqual(planificar(historico([0, 0, 0, 0, 0.5]), [viejo, {**viejo, 'num': 2}]), [])

    def test_lo_ya_arreglado_que_vuelve_a_fallar_se_abre_otra_vez(self):
        previo = caso(cerrada='2026-12-21', resultado='objetivo')
        self.assertEqual(planificar(historico([0, 0, 0, 0, 0.5]), [previo])[0][0], 'crear')

    def test_el_objetivo_de_una_caida_no_baja_con_la_caida(self):
        nueva = {'regla': 'caida-google', 'objeto': 'web:libro', 'valor': 30, 'objetivo': 35, 'semana': S[5], 'texto': 't'}
        c = caso(regla='caida-google', objeto='web:libro', valor=50, objetivo=70)
        with mock.patch.object(v, 'senales', return_value=[nueva]):
            e.planificar(v._vacio(), HOY, [c], _sin_pr)
        self.assertEqual((c['objetos']['web:libro']['valor'], c['objetos']['web:libro']['objetivo']), (30, 70))

    def test_acceso_y_datos_que_faltan(self):
        (que, c), = planificar(historico([0]), acceso='fallo', solo='acceso-bots')
        self.assertEqual(que, 'crear')
        abierto = {**c, 'num': 1, 'cerrada': None, 'etiquetas': []}
        self.assertEqual(planificar(historico([0]), [abierto], acceso='ok', solo='acceso-bots')[0][1]['resultado'], 'sola')
        faltan = planificar(historico([0, 0, 0]), solo='faltan-datos')[0][1]
        self.assertIn('cloudflare', faltan['objetos'])  # va dos semanas por detrás
        al_dia = planificar(historico([0, 0, 0, 0, 0]), solo='faltan-datos')[0][1]
        self.assertNotIn('cloudflare', al_dia['objetos'])

    def test_cada_seis_cierres_revisa_el_metodo_una_vez(self):
        cerrados = [caso(num=i, cerrada='2026-12-01', resultado='sola') for i in range(e.CIERRES_METODO)]
        h = historico([0] * 5)
        self.assertEqual(planificar(h, cerrados[1:], solo='metodo'), [])
        (_, m), = planificar(h, cerrados, solo='metodo')
        self.assertEqual(planificar(h, [*cerrados, {**m, 'num': 9, 'cerrada': None}], solo='metodo'), [])
        hecho = {**m, 'num': 9, 'cerrada': '2026-12-20', 'resultado': 'hecho'}
        self.assertEqual(planificar(h, [*cerrados, hecho], solo='metodo'), [])


class Cola(unittest.TestCase):
    def test_primero_lo_mas_grave_y_de_uno_en_uno(self):
        casos = [caso(1, 'bot-404'), caso(2, 'indexacion'), caso(3, 'bot-errores')]
        _, elegido = e.planificar_cola(casos, lambda r: None, None, HOY)
        self.assertEqual((elegido['num'], elegido['estado'], elegido['intentos']), (3, 'en-curso', 1))
        self.assertEqual(e.planificar_cola(casos, lambda r: None, 'vivo.txt', HOY), ([], None))

    def test_trabajador_cortado_con_pr_se_registra_por_su_rama(self):
        c = caso(4, estado='en-curso', intentos=1, rama='visibilidad/caso-4-1-1')
        cambian, elegido = e.planificar_cola([c], {'visibilidad/caso-4-1-1': 99}.get, None, HOY)
        self.assertEqual((cambian, elegido, c['estado'], c['acciones'][0]['pr']), ([c], None, 'midiendo', 99))

    def test_tres_encargos_muertos_y_se_para(self):
        c = caso(4)
        for _ in range(e.INTENTOS):
            self.assertIs(e.planificar_cola([c], lambda r: None, None, HOY)[1], c)
        cambian, elegido = e.planificar_cola([c], lambda r: None, None, HOY)
        self.assertEqual((cambian, elegido, c['estado']), ([c], None, 'atascada'))

    def test_david_decide_quitando_la_etiqueta(self):
        c = caso(5, estado='david', etiquetas=[e.ETIQUETA, e.ETIQUETA_DAVID])
        self.assertIsNone(e.planificar_cola([c], None, None, HOY)[1])
        c['etiquetas'] = [e.ETIQUETA]
        self.assertIs(e.planificar_cola([c], None, None, HOY)[1], c)

    def test_deja_el_fichero_como_lo_lee_la_cola_y_no_lo_duplica(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'IA_COLA': d}), \
                mock.patch.object(e, 'leer_casos', return_value=[caso(8)]), mock.patch.object(e, 'guardar') as guardar, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(e.main(['encolar']), 1)  # sin cola, se dice
            for c in ('pendientes', 'en-curso'):
                (Path(d) / c).mkdir()
            self.assertEqual(e.main(['encolar']), 0)
            fichero, = (Path(d) / 'pendientes').iterdir()
            crudo = fichero.read_bytes()
            self.assertTrue(crudo.startswith(b'\xef\xbb\xbfMODELO: opus\r\nESFUERZO: medium\r\n\r\nTarea '))
            self.assertNotIn(b'\r\r', crudo)
            fichero.rename(Path(d) / 'en-curso' / 'cualquiera__a0-visibilidad-caso-8-sigue.txt')
            e.main(['encolar'])
            self.assertEqual(list((Path(d) / 'pendientes').iterdir()), [])
            guardar.assert_called_once()

    def test_el_encargo_lleva_lo_aprendido_y_como_terminar(self):
        previo = caso(2, cerrada='2026-12-01', resultado='objetivo', acciones=[
            {'pr': 50, 'fecha': '2026-11-20', 'nota': 'regla del cortafuegos', 'resultado': 'objetivo'}])
        c = caso(8, intentos=1)
        texto = e.encargo(c, [previo, c])
        for trozo in ('PR #50: regla del cortafuegos', e.rama(c), 'registrar 8 --pr', '--sin-causa', 'norma-corta.md'):
            self.assertIn(trozo, texto)


class Registrar(unittest.TestCase):
    def _registrar(self, c, *args):
        issue = {'number': c['num'], 'user': {'login': 'github-actions[bot]'}, 'body': e.cuerpo(c), 'state': 'open',
                 'labels': [{'name': n} for n in c['etiquetas']]}
        llamadas = []

        def api(ruta, metodo='GET', cuerpo_json=None):
            llamadas.append((metodo, ruta, cuerpo_json))
            return issue if metodo == 'GET' else {}
        with mock.patch.object(e, 'api', api), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            codigo = e.main(['registrar', str(c['num']), *args])
        cambios = llamadas[-1][2] if llamadas[-1][0] == 'PATCH' else None
        return codigo, cambios, json.loads(e.MARCA.search(cambios['body'])[1]) if cambios else None

    def test_cada_final_posible(self):
        c = caso(8, estado='en-curso', intentos=1)
        g = self._registrar(c, '--pr', '99', '--nota', 'arreglo')[2]
        self.assertEqual((g['estado'], g['acciones'][0]['pr'], g['intentos']), ('midiendo', 99, 0))
        _, cambios, g = self._registrar(c, '--sin-causa', 'Navidad')
        self.assertEqual((cambios['state'], g['resultado'], g['nota']), ('closed', 'sin-causa', 'Navidad'))
        self.assertEqual(self._registrar(c, '--david', 'botón')[2]['estado'], 'david')
        self.assertEqual(self._registrar(c, '--reabrir', 'sin permisos')[2]['estado'], 'abierta')

    def test_corregir_un_registro_no_cuenta_como_otra_accion(self):
        c = caso(8, estado='midiendo', acciones=[{'pr': 98, 'fecha': '2026-12-28', 'nota': 'mal'}])
        self.assertEqual([a['pr'] for a in self._registrar(c, '--pr', '99')[2]['acciones']], [99])

    def test_reabrir_no_da_vueltas_para_siempre(self):
        with mock.patch.dict(sys.modules, pulso=mock.Mock()):
            g = self._registrar(caso(8, estado='en-curso', intentos=e.INTENTOS), '--reabrir', 'x')[2]
        self.assertEqual(g['estado'], 'atascada')
        g = self._registrar(caso(8, estado='atascada', intentos=e.INTENTOS), '--reabrir', 'ya hay permisos')[2]
        self.assertEqual((g['estado'], g['intentos']), ('abierta', 0))

    def test_no_toca_issues_que_no_son_encargos(self):
        codigo, cambios, _ = self._registrar(caso(8, etiquetas=['otra']), '--accion', 'x')
        self.assertEqual((codigo, cambios), (1, None))


class Reglas(unittest.TestCase):
    def test_toda_senal_medible_tiene_regla_guia_y_forma_de_medirse(self):
        self.assertLessEqual(set(v.FUENTE_DE), set(e.REGLAS))
        for regla, r in e.REGLAS.items():
            self.assertTrue(r['guia'] and r['titulo'] and r['mejor'] in ('mas', 'menos'), regla)
            self.assertEqual(r['semanas'] > 0, regla in v.FUENTE_DE, regla)

    def test_seccion_del_informe(self):
        texto = e.seccion([caso(3), caso(2, cerrada='2026-12-01', resultado='sin-causa')])
        self.assertIn('- #3 bots', texto)
        self.assertIn('sin causa que arreglar 1', texto)

    def test_el_circuito_esta_conectado(self):
        flujo = (ROOT / '.github/workflows/gsc-sitemaps.yml').read_text(encoding='utf-8')
        self.assertIn('visibilidad_encargos.py sincronizar', flujo)
        tarea = (ROOT / 'scripts/install-visibilidad-task.ps1').read_text(encoding='utf-8')
        self.assertIn('visibilidad_encargos.py`" encolar', tarea)
        pulso = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        vigilado = {p.get('tarea') or p.get('workflow') for lista in pulso.values() if isinstance(lista, list)
                    for p in lista if isinstance(p, dict)}
        self.assertLessEqual({'WEB_Visibilidad', 'gsc-sitemaps.yml'}, vigilado)


if __name__ == '__main__':
    unittest.main()
