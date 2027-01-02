"""El pulso avisa de lo que deja de correr, se cuelga o corre sin avanzar, y no repite el aviso cada hora.

Casos reales del 18/11-03/12: el auditor de Amazon sin correr 15 días (checkout abortado), los expertos sin playwright
(tarea con resultado 1) y el clasificador con 0 aceptados (log que crece sin progreso).
"""
import datetime as dt

import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pulso', ROOT / 'scripts/pulso.py')
pulso = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pulso)

T = dt.datetime(2026, 12, 3, 12, tzinfo=dt.timezone.utc)

def hace(h):
    return (T - dt.timedelta(hours=h)).isoformat()

class Tareas(unittest.TestCase):
    @staticmethod
    def tarea(**info):
        """Comprueba una tarea de Windows simulada con la información dada."""
        return pulso.chequear_tarea({'tarea': 'x', 'max_horas': 26}, T, lambda _: info or None)

    def test_resultado_distinto_de_cero_es_fallo(self):
        self.assertFalse(self.tarea(estado='Ready', resultado=1, ultima=hace(1))[0])  # expertos sin playwright

    def test_en_marcha_y_sin_correr_aun_son_bien(self):
        self.assertTrue(self.tarea(estado='Running', resultado=267009, ultima=hace(1))[0])
        self.assertTrue(self.tarea(estado='Ready', resultado=267011, ultima='1999-11-30T00:00:00+00:00')[0])

    def test_ya_en_marcha_solo_es_bien_si_sigue_corriendo(self):
        # 25/12: web-escritor-textos (IgnoreNew) saltó un disparo porque la vuelta anterior seguía: 0x80070420 no es caída.
        self.assertTrue(self.tarea(estado='Running', resultado=2147946720, ultima=hace(1))[0])
        self.assertFalse(self.tarea(estado='Ready', resultado=2147946720, ultima=hace(1))[0])

    def test_sin_correr_en_plazo_es_fallo(self):
        bien, texto = self.tarea(estado='Ready', resultado=0, ultima=hace(40))
        self.assertFalse(bien)
        self.assertIn('40 h', texto)

    def test_desactivada_no_avisa_y_la_que_no_existe_si(self):
        self.assertTrue(self.tarea(estado='Disabled', resultado=1, ultima=hace(100))[0])
        self.assertFalse(self.tarea()[0])

class Logs(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.log = Path(d.name) / 'bucle.log'
        patrones = unittest.mock.patch.dict(pulso.PATRONES, {'prueba': r'^isbn-\d+: ok'})
        patrones.start()
        self.addCleanup(patrones.stop)
        self.c = {'ruta': str(self.log), 'patron': 'prueba', 'max_horas': 30}

    def escribir(self, texto):
        self.log.write_text(texto, encoding='utf-8')
        os.utime(self.log, (T.timestamp(), T.timestamp()))  # escrito en T, no con el reloj real (04/12)

    def test_cuenta_que_crece_es_progreso(self):
        self.escribir('isbn-1: ok\nisbn-2: ok\n')
        bien, _, nuevo = pulso.chequear_log(self.c, T, {'cuenta': 1, 'desde': hace(100)})
        self.assertTrue(bien)
        self.assertEqual(nuevo, {'cuenta': 2, 'desde': T.isoformat()})

    def test_log_que_se_escribe_sin_progreso_avisa(self):
        # el clasificador: escribía cada hora «0/40 válidos» y nada avanzaba
        self.escribir('isbn-1: ok\n--- árbol sucio\n')
        bien, texto, nuevo = pulso.chequear_log(self.c, T, {'cuenta': 1, 'desde': hace(31)})
        self.assertFalse(bien)
        self.assertIn('sin progreso', texto)
        self.assertEqual(nuevo['desde'], hace(31))  # no se reinicia mientras no crezca

    def test_log_que_no_se_escribe_avisa(self):
        self.escribir('isbn-1: ok\n')
        bien, texto, _ = pulso.chequear_log(self.c, T + dt.timedelta(hours=40), {})
        self.assertFalse(bien)
        self.assertIn('no se escribe', texto)

    def test_fichas_de_amazon_cuentan_las_que_el_lector_lee_antes_que_el_catalogo(self):
        """25/12: «7 h sin progreso» con el lector leyendo libros nuevos, autores e impresos B0."""
        patron = re.compile(pulso.PATRONES['amazon'], re.M)
        log = ('isbn-979: ok amazon=tapa-blanda faltan=-\n'
               'Nuevo 9783112256886 (2027-03-18): leido, quedan 593\n'
               'Autor B004MOUB4U: leido, 31 libros, bio=no, foto=no\n'
               'Impreso B0 B0HPPGG29X: isbn 9791388034985 (quedan 32362)\n'
               'Impreso B0 B0HJT6XJDW: sin_isbn (quedan 32360)\n'
               # no son lecturas: no cuentan
               'Nuevo 9791043309687: sin leer (timeout)\n'
               'Autor B0X: captcha\n'
               'Impreso B0 B0Y: captcha o 429\n'
               'Listado 13355894031 p1: sigue, 16 tarjetas\n')
        self.assertEqual(len(patron.findall(log)), 5)

    def test_log_que_no_existe_avisa(self):
        self.assertFalse(pulso.chequear_log(self.c, T, {})[0])

    def test_pausa_deliberada_al_final_no_avisa_y_el_progreso_posterior_la_anula(self):
        # bucle de Amazon: la guardia «run desactivado» sale con 1 cada hora a propósito (03/12)
        c = {**self.c, 'pausa': 'run-desactivado'}
        self.escribir('isbn-1: ok\nrun desactivado: lee fichas de amazon.es\n')
        bien, texto, _ = pulso.chequear_log(c, T + dt.timedelta(hours=40), {'cuenta': 1, 'desde': hace(100)})
        self.assertTrue(bien)
        self.assertIn('parada deliberada', texto)
        self.escribir('run desactivado: x\nisbn-1: ok\n')  # vuelve a correr: se vigila de nuevo
        self.assertFalse(pulso.chequear_log(c, T, {'cuenta': 1, 'desde': hace(31)})[0])

    def test_altas_en_pausa_calla_el_barrido_hasta_un_arranque_sin_pausa(self):
        """25/12 (lote 2239): con las altas en pausa el barrido está apagado a propósito; avisaba cada hora."""
        patrones = unittest.mock.patch.dict(pulso.PATRONES, {'prueba': pulso.PATRONES['barrido']})
        patrones.start()
        self.addCleanup(patrones.stop)
        c = {**self.c, 'pausa': 'altas-en-pausa', 'max_horas': 1}
        previo = {'cuenta': 1, 'desde': hace(3)}
        self.escribir('19:55:21 páginas 962 vuelta 3 páginas 962\n--- 25/12/2026 23:01:27,35 arranque\n'
                      'Altas en pausa: solo libros publicados (25/12/2026, David)\nPrecios y formatos: 16 de 16\n')
        bien, texto, _ = pulso.chequear_log(c, T, previo)
        self.assertTrue(bien, texto)
        self.assertIn('parada deliberada', texto)
        # se levanta la pausa: el arranque siguiente ya no la anuncia y, si no avanza, se avisa
        self.escribir('19:55:21 páginas 962 vuelta 3\n--- a arranque\nAltas en pausa: x\n--- b arranque\nPrecios: 1\n')
        self.assertFalse(pulso.chequear_log(c, T, previo)[0])

    def test_ruta_con_comodin_suma_los_registros_de_cada_ia(self):
        """25/12 (lote 2239): cada IA escribe carril-<ia>.log; carril.log solo dice «lanzado»."""
        d = self.log.parent
        (d / 'carril.log').write_text('--- carril de meta lanzado\n', encoding='utf-8')
        for nombre, texto in (('meta', 'Lote de 20: 20 guardados\n'), ('gemini', '  autor guardado\n  autor guardado\n')):
            (d / f'carril-{nombre}.log').write_text(texto, encoding='utf-8')
            os.utime(d / f'carril-{nombre}.log', (T.timestamp(), T.timestamp()))
        c = {'ruta': str(d / 'carril-*.log'), 'patron': 'textos', 'max_horas': 3}
        bien, texto, nuevo = pulso.chequear_log(c, T, {'cuenta': 1, 'desde': hace(5)})
        self.assertTrue(bien, texto)
        self.assertEqual(nuevo['cuenta'], 3)
        self.assertIn('no existe', pulso.chequear_log({**c, 'ruta': str(d / 'nada-*.log')}, T, {})[1])

    def test_registro_de_tarea_desactivada_no_avisa_y_activa_si(self):
        # 24/12: «progreso expertos» avisaba de 51 h sin escribir con web-escritor-expertos desactivada a propósito
        c = {**self.c, 'de_tarea': 'web-escritor-expertos'}
        self.escribir('isbn-1: ok\n')
        tarde = T + dt.timedelta(hours=40)
        bien, texto, _ = pulso.chequear_log(c, tarde, {}, lambda _: {'estado': 'Disabled'})
        self.assertTrue(bien)
        self.assertIn('desactivada', texto)
        self.assertFalse(pulso.chequear_log(c, tarde, {}, lambda _: {'estado': 'Ready'})[0])
        self.assertFalse(pulso.chequear_log(c, tarde, {}, lambda _: None)[0])  # si no se sabe, se vigila

    def test_patron_o_ruta_fuera_de_lo_permitido_avisa_sin_leer(self):
        # Sonar S2631/S2083 (03/12): la configuración nombra patrones del código y solo rutas de C:/GIT o temporales
        self.escribir('isbn-1: ok\n')
        self.assertIn('patrón desconocido', pulso.chequear_log({**self.c, 'patron': '(a+)+$'}, T, {})[1])
        self.assertIn('patrón desconocido', pulso.chequear_log({**self.c, 'pausa': 'otra'}, T, {})[1])
        fuera = {**self.c, 'ruta': str(Path(pulso.ROOT.anchor) / 'Windows' / 'win.ini')}
        self.assertIn('fuera de las raíces', pulso.chequear_log(fuera, T, {})[1])

class Locales(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)

    def local(self, **estado):
        (self.dir / 'pub.json').write_text(json.dumps(estado), encoding='utf-8')
        return pulso.chequear_local({'local': 'pub', 'max_horas': 30, 'max_en_marcha': 6}, T, self.dir)

    def test_colgada_fallida_o_vieja_avisan(self):
        self.assertFalse(self.local(status='in_progress', createdAt=hace(7))[0])
        self.assertFalse(self.local(status='completed', conclusion='failure', createdAt=hace(13))[0])
        # Amazon: el último estado era del 18/11 y nadie lo miraba
        self.assertFalse(self.local(status='completed', conclusion='success', createdAt=hace(24 * 15))[0])

    def test_reciente_y_bien_no_avisa(self):
        self.assertTrue(self.local(status='completed', conclusion='success', createdAt=hace(2))[0])
        self.assertTrue(self.local(status='in_progress', createdAt=hace(2))[0])

    def test_fallida_reciente_no_avisa_porque_la_reintenta_la_siguiente(self):
        # 24-28/12: 8 avisos de fallos de GitHub que la pasada siguiente arregló sola (lote 20261228-1744)
        bien, texto = self.local(status='completed', conclusion='failure', createdAt=hace(4))
        self.assertTrue(bien)
        self.assertIn('reintenta', texto)
        self.assertFalse(pulso.chequear_local({'local': 'pub', 'max_fallida_h': 2}, T, self.dir)[0])

    def test_sin_fichero_avisa(self):
        self.assertFalse(pulso.chequear_local({'local': 'otro'}, T, self.dir)[0])

    def test_publicacion_textos_de_10_h_no_es_colgada(self):
        # Lotes 28/12, 29/12 y 30/12: la tanda de la mañana tarda ~10 h (7 h en local, luego CI y fusión) y con el
        # máximo por defecto de 6 h el pulso la daba por colgada cada día a las 14:40. Una de 13 h sí avisa.
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        c = {**next(x for x in config['comprobaciones'] if x.get('local') == 'publicacion-textos'), 'local': 'pub'}
        (self.dir / 'pub.json').write_text(json.dumps({'status': 'in_progress', 'createdAt': hace(10)}), encoding='utf-8')
        self.assertTrue(pulso.chequear_local(c, T, self.dir)[0])
        (self.dir / 'pub.json').write_text(json.dumps({'status': 'in_progress', 'createdAt': hace(13)}), encoding='utf-8')
        self.assertFalse(pulso.chequear_local(c, T, self.dir)[0])

class RachaMain(unittest.TestCase):
    """Tres rojos seguidos de un mismo workflow en main (push o schedule) avisan; un éxito corta la racha."""

    @staticmethod
    def r(nombre, conclusion, n, event='push'):
        return {'workflowName': nombre, 'conclusion': conclusion, 'createdAt': f'2026-12-10T{n:02d}:00:00Z',
                'url': f'https://x/{nombre}/{n}', 'event': event}

    def chequear(self, runs, **c):
        return pulso.chequear_racha_main({'racha_main': True, 'minimo': 2, **c}, T, lambda *_: runs)

    def test_tres_rojos_seguidos_avisan_con_la_cuenta(self):
        bien, texto = self.chequear([self.r('qa', 'failure', n) for n in range(1, 5)] + [self.r('qa', 'success', 0)])
        self.assertFalse(bien)
        self.assertIn('qa (4 seguidos, runs 4, 3, 2, …)', texto)

    def test_dos_rojos_avisan_con_nombre_y_runs_tambien_los_advisory(self):
        bien, texto = self.chequear([self.r('Catalogue failure resilience', 'failure', 2),
                                     self.r('Catalogue failure resilience', 'failure', 1)])
        self.assertFalse(bien)
        self.assertIn('Catalogue failure resilience (2 seguidos, runs 2, 1)', texto)
        self.assertTrue(self.chequear([self.r('qa', 'failure', 1)])[0])

    def test_un_exito_en_medio_no_avisa(self):
        runs = [self.r('qa', 'failure', 1), self.r('qa', 'failure', 2), self.r('qa', 'success', 3),
                self.r('qa', 'failure', 4)]
        self.assertTrue(self.chequear(runs)[0])

    def test_cancelados_no_cortan_ni_suman_y_otros_eventos_no_cuentan(self):
        runs = [self.r('qa', 'failure', 1), self.r('qa', 'cancelled', 2), self.r('qa', 'failure', 3),
                self.r('qa', 'failure', 4)]
        self.assertFalse(self.chequear(runs)[0])
        manual = [self.r('qa', 'failure', n, event='workflow_dispatch') for n in range(1, 5)]
        self.assertTrue(self.chequear(manual)[0])

    def test_un_workflow_no_tapa_a_otro_y_gh_caido_no_cuenta(self):
        runs = [self.r('a', 'failure', 1), self.r('b', 'failure', 2), self.r('a', 'success', 3), self.r('b', 'success', 4)]
        self.assertTrue(self.chequear(runs)[0])

        def caido(*_):
            raise RuntimeError('sin red')
        self.assertIsNone(pulso.chequear_racha_main({'racha_main': True}, T, caido)[0])


class PrAtascadas(unittest.TestCase):
    """PR con auto-merge activo más de 60 min y en DIRTY o BLOCKED."""

    @staticmethod
    def pr(n, estado, minutos, draft=False, auto=True):
        enabled = (T - dt.timedelta(minutes=minutos)).isoformat() if auto else None
        return {'number': n, 'url': f'https://x/pull/{n}', 'isDraft': draft, 'mergeStateStatus': estado,
                'autoMergeRequest': {'enabledAt': enabled} if auto else None}

    def chequear(self, prs):
        return pulso.chequear_pr_atascadas({'pr_atascada': True, 'max_min': 60}, T, lambda *_: prs)

    def test_dirty_y_blocked_pasada_la_hora_avisan(self):
        bien, texto = self.chequear([self.pr(1, 'DIRTY', 90), self.pr(2, 'BLOCKED', 61)])
        self.assertFalse(bien)
        self.assertIn('#1 DIRTY 90 min', texto)
        self.assertIn('#2 BLOCKED', texto)

    def test_recientes_borradores_sin_auto_merge_y_otros_estados_no_avisan(self):
        self.assertTrue(self.chequear([self.pr(1, 'DIRTY', 30), self.pr(2, 'BLOCKED', 300, draft=True),
                                       self.pr(3, 'DIRTY', 300, auto=False), self.pr(4, 'CLEAN', 300),
                                       self.pr(5, 'BEHIND', 300)])[0])

    def test_gh_caido_no_cuenta(self):
        def caido(*_):
            raise RuntimeError('sin red')
        self.assertIsNone(pulso.chequear_pr_atascadas({'pr_atascada': True}, T, caido)[0])


class PrDirty(unittest.TestCase):
    """PR abierta en DIRTY en dos vueltas seguidas: se avisa con número y rama, una sola vez mientras nada cambie."""

    @staticmethod
    def pr(n, estado='DIRTY', draft=False, rama=None):
        return {'number': n, 'url': f'https://x/pull/{n}', 'isDraft': draft, 'mergeStateStatus': estado,
                'headRefName': rama or f'rama-{n}'}

    def vuelta(self, prs, previo, t=T):
        return pulso.chequear_pr_dirty({'pr_dirty': True}, t, previo, lambda *_: prs)

    def test_primera_vuelta_no_avisa_la_segunda_si_con_numero_y_rama(self):
        bien, texto, estado = self.vuelta([self.pr(7)], {})
        self.assertTrue(bien)
        bien, texto, estado = self.vuelta([self.pr(7)], estado)
        self.assertFalse(bien)
        self.assertIn('#7 (rama-7)', texto)

    def test_borradores_otros_estados_y_las_que_se_arreglan_no_avisan(self):
        prs = [self.pr(1, draft=True), self.pr(2, 'CLEAN'), self.pr(3, 'BLOCKED'), self.pr(4)]
        _, _, estado = self.vuelta(prs, {})
        self.assertEqual(list(estado['dirty']), ['4'])
        bien, _, estado = self.vuelta([self.pr(4, 'CLEAN')], estado)
        self.assertTrue(bien)
        self.assertEqual(estado['dirty'], {})

    def test_pr_retenida_con_no_fusionar_no_avisa(self):
        # 27/12 lote 0519: #3268 «NO FUSIONAR: falta que David vea las capturas» avisaba en DIRTY sin pedir nada.
        retenida = dict(self.pr(3268), body='**NO FUSIONAR: falta que David vea las capturas.**\n\nPR 2...')
        normal = dict(self.pr(8), body='Arregla algo.')
        _, _, estado = self.vuelta([retenida, normal], {})
        bien, texto, estado = self.vuelta([retenida, normal], estado)
        self.assertFalse(bien)
        self.assertIn('#8', texto)
        self.assertNotIn('3268', texto)
        bien, _, _ = self.vuelta([retenida], estado)
        self.assertTrue(bien)

    def test_pr_de_dependabot_no_avisa(self):
        # 02/01 lote 0824: #3680 de dependabot avisaba en DIRTY; dependabot la sustituyó solo (#3710).
        dep = self.pr(3680, rama='dependabot/pip/scripts/pip-3ce164e789')
        _, _, estado = self.vuelta([dep, self.pr(9)], {})
        self.assertEqual(list(estado['dirty']), ['9'])
        bien, texto, _ = self.vuelta([dep, self.pr(9)], estado)
        self.assertFalse(bien)
        self.assertNotIn('3680', texto)
        bien, _, _ = self.vuelta([dep], {'dirty': {'3680': T.isoformat()}})
        self.assertTrue(bien)

    def test_el_aviso_no_se_repite_si_nada_cambia(self):
        _, _, estado = self.vuelta([self.pr(7)], {})
        bien, texto, estado = self.vuelta([self.pr(7)], estado)
        caidos, _, e1 = pulso.decidir_avisos({'dirty': (bien, texto)}, {}, T)
        self.assertEqual(len(caidos), 1)
        bien, texto, estado = self.vuelta([self.pr(7)], estado, T + dt.timedelta(minutes=30))
        caidos, _, _ = pulso.decidir_avisos({'dirty': (bien, texto)}, e1, T + dt.timedelta(minutes=30))
        self.assertEqual(caidos, [])

    def test_gh_caido_no_cuenta_y_conserva_el_estado(self):
        def caido(*_):
            raise RuntimeError('sin red')
        previo = {'dirty': {'7': T.isoformat()}}
        bien, _, estado = pulso.chequear_pr_dirty({'pr_dirty': True}, T, previo, caido)
        self.assertIsNone(bien)
        self.assertEqual(estado, previo)


class PulsoProgramado(unittest.TestCase):
    """Contrato (17/12): el pulso paró del 11/12 al 17/12 porque su único disparador era la tarea de Windows de la
    autorreparación, desactivada. Debe tener un disparador programado en Actions, sin LLM, que no dependa de ella."""

    def test_un_workflow_con_schedule_corre_el_pulso_en_modo_actions(self):
        import re
        ficheros = [f for f in (ROOT / '.github/workflows').glob('*.yml')
                    if 'scripts/pulso.py --actions' in f.read_text(encoding='utf-8')]
        self.assertTrue(ficheros, 'ningún workflow corre scripts/pulso.py --actions: el pulso volvería a depender del PC')
        for f in ficheros:
            texto = f.read_text(encoding='utf-8')
            crons = re.findall(r"^\s*-\s*cron:\s*'([^']+)'", texto, re.M)
            self.assertTrue(any(c.split()[1] == '*' or c.split()[1].startswith('*/') for c in crons),
                            f'{f.name}: el pulso necesita un cron al menos horario, hay {crons}')
            self.assertIn('GH_TOKEN', texto)
            self.assertNotRegex(texto, r'(?i)uses:.*(claude|anthropic|openai)|secrets\.\w*(claude|anthropic|openai)')

    def test_el_modo_actions_solo_usa_comprobaciones_de_github(self):
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        utiles = [c['nombre'] for c in config['comprobaciones'] if any(k in c for k in pulso.CLAVES_ACTIONS)]
        for nombre in ('racha roja en main', 'PR con auto-merge atascada', 'main en rojo'):
            self.assertIn(nombre, utiles)
        self.assertNotIn('tarea web-escritor-autorepair', utiles)

    def test_actions_filtra_la_configuracion_y_no_falla_el_job(self):
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(pulso, 'ESTADO_DIR', pulso.Path(d)), \
                unittest.mock.patch.object(pulso, 'comprobar', lambda cfg, *_, **__: (
                    {c['nombre']: (False, 'x') for c in cfg['comprobaciones']}, {})), \
                unittest.mock.patch.object(pulso, 'ntfy', return_value=True) as aviso, \
                unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
            self.assertEqual(pulso.main(['--actions']), 0)
        self.assertNotIn('autorepair', salida.getvalue())
        self.assertIn('racha roja en main', salida.getvalue())
        aviso.assert_called_once()


class MainRojo(unittest.TestCase):
    """El último veredicto de cada workflow en main manda; cancelados y saltados no cuentan."""

    @staticmethod
    def r(nombre, conclusion, hora):
        return {'workflowName': nombre, 'conclusion': conclusion, 'createdAt': f'2026-12-10T{hora}:00Z',
                'url': f'https://x/{nombre}/{hora}'}

    def chequear(self, runs, **c):
        return pulso.chequear_main_rojo({'main_rojo': True, **c}, T, lambda *_: runs)

    def test_fallo_tras_exito_avisa_con_enlace(self):
        bien, texto = self.chequear([self.r('QA', 'success', '10'), self.r('QA', 'failure', '12')])
        self.assertFalse(bien)
        self.assertIn('https://x/QA/12', texto)

    def test_arreglado_despues_no_avisa(self):
        self.assertTrue(self.chequear([self.r('QA', 'failure', '10'), self.r('QA', 'success', '12')])[0])

    def test_cancelado_no_tapa_el_fallo_anterior(self):
        runs = [self.r('QA', 'failure', '10'), self.r('QA', 'cancelled', '12'), self.r('QA', 'skipped', '13')]
        self.assertFalse(self.chequear(runs)[0])

    def test_ignorados_y_gh_caido(self):
        self.assertTrue(self.chequear([self.r('Ruidoso', 'failure', '10')], ignorar=['Ruidoso'])[0])

        def caido(*_):
            raise RuntimeError('HTTP 502')
        self.assertIsNone(pulso.chequear_main_rojo({'main_rojo': True}, T, caido)[0])


class VeredictoMain(unittest.TestCase):
    """25/12 (#3009): contratos amplios rojos horas en main sin aviso. Un rojo de main-contratos o de la puerta
    nocturna avisa aunque sea de workflow_dispatch y aunque la ventana común de runs de main no llegue a él."""

    @staticmethod
    def r(conclusion, hora, event='schedule'):
        return {'conclusion': conclusion, 'createdAt': f'2026-12-24T{hora}:00Z', 'event': event,
                'url': f'https://x/{hora}'}

    def chequear(self, por_wf):
        c = {'veredicto_main': list(por_wf)}
        return pulso.chequear_veredicto_main(c, T, lambda wf, repo, n: por_wf[wf])

    def test_un_solo_rojo_de_dispatch_avisa_con_enlace(self):
        bien, texto = self.chequear({'main-contratos.yml': [self.r('success', '10'),
                                                            self.r('failure', '15', 'workflow_dispatch')],
                                     'required-merge-gate.yml': [self.r('success', '07')]})
        self.assertFalse(bien)
        self.assertIn('main-contratos.yml', texto)
        self.assertIn('https://x/15', texto)
        self.assertNotIn('required-merge-gate.yml', texto)

    def test_cancelado_no_tapa_el_rojo_y_verde_posterior_lo_cierra(self):
        self.assertFalse(self.chequear({'a.yml': [self.r('failure', '10'), self.r('cancelled', '12')]})[0])
        self.assertTrue(self.chequear({'a.yml': [self.r('failure', '10'), self.r('success', '12')]})[0])

    def test_sin_runs_no_avisa_y_gh_caido_no_cuenta(self):
        self.assertTrue(self.chequear({'a.yml': []})[0])

        def caido(*_):
            raise RuntimeError('HTTP 502')
        self.assertIsNone(pulso.chequear_veredicto_main({'veredicto_main': ['a.yml']}, T, caido)[0])

    def test_va_en_actions_y_vigila_los_dos_flujos_de_contratos(self):
        self.assertIn('veredicto_main', pulso.CLAVES_ACTIONS)
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        vigilados = {wf for c in config['comprobaciones'] for wf in c.get('veredicto_main', [])}
        self.assertLessEqual({'main-contratos.yml', 'required-merge-gate.yml'}, vigilados)
        for wf in vigilados:
            self.assertTrue((ROOT / '.github/workflows' / wf).is_file(), wf)


class Workflows(unittest.TestCase):
    def test_exito_viejo_avisa_y_gh_caido_no_cuenta(self):
        c = {'workflow': 'radar.yml', 'max_horas': 30}
        self.assertFalse(pulso.chequear_workflow(c, T, lambda *_: T - dt.timedelta(hours=37))[0])
        self.assertTrue(pulso.chequear_workflow(c, T, lambda *_: T - dt.timedelta(hours=2))[0])
        viejo = lambda *_: T - dt.timedelta(days=40)  # noqa: E731
        self.assertFalse(pulso.chequear_workflow(c, T, lambda *_: None, creado=viejo)[0])

        def caido(*_):
            raise RuntimeError('HTTP 502')
        self.assertIsNone(pulso.chequear_workflow(c, T, caido)[0])

    def test_workflow_recien_anadido_sin_exito_no_avisa(self):
        # 30/12: «recursos oficiales» avisó «ningún run con éxito» con su primer run aún en curso.
        c = {'workflow': 'reading-recursos.yml', 'max_horas': 30}
        nuevo = lambda *_: T - dt.timedelta(hours=3)  # noqa: E731
        self.assertTrue(pulso.chequear_workflow(c, T, lambda *_: None, creado=nuevo)[0])
        self.assertFalse(pulso.chequear_workflow(c, T, lambda *_: None, creado=lambda *_: T - dt.timedelta(hours=31))[0])

        def sin_fecha(*_):
            raise RuntimeError('HTTP 404')
        self.assertFalse(pulso.chequear_workflow(c, T, lambda *_: None, creado=sin_fecha)[0])

    def test_workflow_pausado_a_mano_no_avisa(self):
        # 30/12: carga pausada a mano el 29/12; el pulso avisaba «último éxito hace 30 h» sin nada que hacer.
        c = {'workflow': 'reading-catalogue-sync.yml', 'max_horas': 30}
        viejo = lambda *_: T - dt.timedelta(hours=37)  # noqa: E731
        bien, texto = pulso.chequear_workflow(c, T, viejo, pausa=lambda *_: True)
        self.assertTrue(bien)
        self.assertIn('pausado a mano', texto)
        self.assertFalse(pulso.chequear_workflow(c, T, viejo, pausa=lambda *_: False)[0])

    def test_workflow_pausado_solo_cuenta_disabled_manually(self):
        estados = {'disabled_manually': True, 'disabled_inactivity': False, 'active': False}
        for estado, esperado in estados.items():
            with unittest.mock.patch.object(pulso, '_gh', return_value=estado + '\n'):
                self.assertIs(pulso.workflow_pausado('x.yml', 'a/b'), esperado, estado)

        def caido(*_):
            raise RuntimeError('HTTP 502')
        with unittest.mock.patch.object(pulso, '_gh', caido):
            self.assertFalse(pulso.workflow_pausado('x.yml', 'a/b'))

    def test_envio_diario_avisa_si_pasada_la_hora_no_hay_exito_hoy(self):
        """Con desde_hora, sin éxito hoy en Madrid y pasada la hora, el pulso avisa."""
        c = {'workflow': 'tg.yml', 'max_horas': 30, 'desde_hora': 13}
        tarde = dt.datetime(2026, 12, 5, 13, 30, tzinfo=dt.timezone.utc)   # 14:30 Madrid
        pronto = dt.datetime(2026, 12, 5, 9, 0, tzinfo=dt.timezone.utc)    # 10:00 Madrid

        def ayer(*_):
            """Último éxito: ayer."""
            return dt.datetime(2026, 12, 4, 20, tzinfo=dt.timezone.utc)

        def hoy(*_):
            """Último éxito: hoy."""
            return dt.datetime(2026, 12, 5, 10, 40, tzinfo=dt.timezone.utc)

        self.assertFalse(pulso.chequear_workflow(c, tarde, ayer)[0])
        self.assertTrue(pulso.chequear_workflow(c, tarde, hoy)[0])
        self.assertTrue(pulso.chequear_workflow(c, pronto, ayer)[0])

    def test_con_paso_manda_el_ciclo_completado_no_el_exito_del_workflow(self):
        """Un run «closed» tardío es éxito del workflow, pero sin el paso del ciclo no cuenta."""
        c = {'workflow': 'tg.yml', 'paso': 'Ciclo', 'max_horas': 30, 'desde_hora': 13}
        tarde = dt.datetime(2026, 12, 5, 17, 30, tzinfo=dt.timezone.utc)
        pasos = {1: 'skipped', 2: 'success'}

        def gh(*args):
            """gh simulado: el run 1 es de hoy sin ciclo; el 2, de ayer con ciclo."""
            if args[1] == 'list':
                return json.dumps([{'databaseId': 1, 'createdAt': '2026-12-05T17:07:00Z'},
                                   {'databaseId': 2, 'createdAt': '2026-12-04T10:30:00Z'}])
            return json.dumps({'jobs': [{'steps': [{'name': 'Ciclo', 'conclusion': pasos[int(args[2])]}]}]})

        def ciclo(workflow, repo, paso):
            """Consulta real sobre el gh simulado."""
            return pulso.ultimo_ciclo(workflow, repo, paso, gh=gh)

        self.assertFalse(pulso.chequear_workflow(c, tarde, ciclo=ciclo)[0])
        pasos[1] = 'success'
        self.assertTrue(pulso.chequear_workflow(c, tarde, ciclo=ciclo)[0])

    def test_el_paso_vigilado_existe_en_el_workflow(self):
        """Renombrar o quitar el paso del ciclo en el workflow dejaría el aviso ciego o siempre en rojo."""
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        vigilados = [c for grupo in config.values() if isinstance(grupo, list)
                     for c in grupo if isinstance(c, dict) and 'paso' in c]
        self.assertTrue(vigilados)
        for c in vigilados:
            texto = (ROOT / '.github/workflows' / c['workflow']).read_text(encoding='utf-8')
            self.assertIn(f"- name: {c['paso']}\n", texto)

    def test_un_dia_sin_envio_no_marca_el_ciclo(self):
        """CodeRabbit #1837: con todos los libros de hoy excluidos el ciclo acaba «ok» sin enviar nada; el paso
        vigilado no debe correr entonces, o el pulso da por bueno un día sin Telegram."""
        import yaml
        wf = yaml.safe_load((ROOT / '.github/workflows/reading-telegram-publish.yml').read_text(encoding='utf-8'))
        pasos = [p for job in wf['jobs'].values() for p in job.get('steps', [])]
        ciclo = next(p for p in pasos if p.get('name') == 'Ciclo diario completado')
        self.assertIn("steps.result.outputs.sin_envio != 'true'", ciclo['if'])
        resultado = next(p for p in pasos if p.get('id') == 'result')
        self.assertIn('sin_envio=', resultado['run'])

class RelanzarDespliegue(unittest.TestCase):
    """23/12: sin despliegue por push, el cron de Deploy Pages no saltó de 11:30 a 13:40. El pulso lo relanza si main
    va por delante del último éxito (> 45 min) y nada está en vuelo; como mucho una vez por hora."""

    C = {'nombre': 'despliegue pendiente', 'relanzar_despliegue': 'deploy-pages.yml', 'max_min': 45, 'cada_min': 60}

    def gh(self, sha='b' * 40, exito_sha='a' * 40, exito_min=90, en_vuelo=(), falla_run=False, caido=False):
        """gh falso: responde a api commits/main, run list (éxito y recientes) y workflow run; guarda las llamadas."""
        self.llamadas = []

        def gh(*args):
            self.llamadas.append(args)
            if caido:
                raise RuntimeError('sin red')
            if args[0] == 'api':
                return sha + '\n'
            if args[:2] == ('run', 'list') and 'success' in args:
                if exito_sha is None:
                    return '[]'
                creado = (T - dt.timedelta(minutes=exito_min)).isoformat().replace('+00:00', 'Z')
                return json.dumps([{'headSha': exito_sha, 'createdAt': creado}])
            if args[:2] == ('run', 'list'):
                return json.dumps([{'status': s} for s in en_vuelo] + [{'status': 'completed'}])
            if args[:2] == ('workflow', 'run'):
                if falla_run:
                    raise RuntimeError('HTTP 403')
                return ''
            raise AssertionError(args)
        return gh

    def relanzar(self, previo=None, actuar=True, t=T, **kw):
        self.avisos = []
        with unittest.mock.patch.object(pulso, 'ntfy', lambda titulo, texto, *a, **k: self.avisos.append((titulo, texto))):
            return pulso.chequear_despliegue(self.C, t, previo or {}, actuar, self.gh(**kw))

    def despachos(self):
        return [a for a in self.llamadas if a[:2] == ('workflow', 'run')]

    def test_cron_perdido_relanza_en_main_sin_aviso(self):
        bien, texto, estado = self.relanzar()
        self.assertTrue(bien)
        self.assertEqual(self.despachos(), [('workflow', 'run', 'deploy-pages.yml', '-R', 'davidpd89/web-escritor',
                                             '--ref', 'main')])
        # 24/12: relanzar ya es el arreglo; el aviso a la bandeja nunca pedía nada.
        self.assertEqual(self.avisos, [])
        self.assertIn('cron de despliegue perdido, relanzado', texto)
        self.assertIn('hace 90 min', texto)
        self.assertEqual(estado['relanzado'], T.isoformat())

    def test_no_relanza_si_main_esta_desplegado_es_reciente_o_hay_run_en_vuelo(self):
        for kw in ({'exito_sha': 'b' * 40}, {'exito_min': 30}, {'en_vuelo': ('queued',)},
                   {'en_vuelo': ('in_progress',)}):
            with self.subTest(**kw):
                bien, _, estado = self.relanzar(**kw)
                self.assertTrue(bien)
                self.assertEqual(self.despachos(), [])
                self.assertEqual(self.avisos, [])
                self.assertEqual(estado, {})

    def test_como_mucho_una_vez_por_hora(self):
        _, _, estado = self.relanzar()
        media_hora = T + dt.timedelta(minutes=30)
        bien, texto, estado2 = self.relanzar(estado, t=media_hora, exito_min=120)
        self.assertTrue(bien)
        self.assertEqual(self.despachos(), [])
        self.assertIn('ya relanzado hace 30 min', texto)
        self.assertEqual(estado2, estado)
        _, _, estado3 = self.relanzar(estado, t=T + dt.timedelta(minutes=61), exito_min=150)
        self.assertEqual(len(self.despachos()), 1)
        self.assertNotEqual(estado3['relanzado'], estado['relanzado'])

    def test_sin_ningun_exito_tambien_relanza(self):
        bien, texto, _ = self.relanzar(exito_sha=None)
        self.assertTrue(bien)
        self.assertEqual(len(self.despachos()), 1)
        self.assertIn('ningún despliegue con éxito', texto)

    def test_sin_avisos_solo_lo_dice(self):
        bien, texto, estado = self.relanzar(actuar=False)
        self.assertFalse(bien)
        self.assertIn('se relanzaría', texto)
        self.assertEqual((self.despachos(), self.avisos, estado), ([], [], {}))

    def test_despacho_fallido_queda_en_mal_y_sin_estado(self):
        bien, texto, estado = self.relanzar(falla_run=True)
        self.assertFalse(bien)
        self.assertIn('no se pudo relanzar', texto)
        self.assertEqual((self.avisos, estado), ([], {}))

    def test_gh_caido_no_cuenta_y_conserva_el_estado(self):
        previo = {'relanzado': T.isoformat()}
        bien, _, estado = self.relanzar(previo, caido=True)
        self.assertIsNone(bien)
        self.assertEqual(estado, previo)

    def test_en_el_pc_y_en_actions_y_comprobar_no_actua_por_defecto(self):
        cfg = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        c = [c for c in cfg['comprobaciones'] if 'relanzar_despliegue' in c]
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]['relanzar_despliegue'], c[0]['max_min'], c[0]['cada_min']), ('deploy-pages.yml', 45, 60))
        # 23/12: dos redes (PC y empleados-latido.yml); el job de Actions necesita actions: write para despachar.
        self.assertIn('relanzar_despliegue', pulso.CLAVES_ACTIONS)
        latido = (ROOT / '.github/workflows/empleados-latido.yml').read_text(encoding='utf-8')
        self.assertIn('actions: write', latido.split('  pulso:', 1)[1])
        with unittest.mock.patch.object(pulso, 'chequear_despliegue', return_value=(True, 'ok', {})) as ch:
            pulso.comprobar({'comprobaciones': c}, {}, T)
        self.assertFalse(ch.call_args.args[3])


class ConstruccionCortada(unittest.TestCase):
    """29/12: «Construir generados» se quedó sin máquina hasta su tope en tres PR; nadie las relanzó."""

    C = {'nombre': 'construcción cortada', 'relanzar_construccion': 38}
    CORTADA = (1, 'a', 1, 'completed', 'cancelled')

    def gh(self, runs, minutos=45, conclusion='cancelled', falla=False):
        self.relanzados = []
        iso = lambda m: (T + dt.timedelta(minutes=m)).isoformat().replace('+00:00', 'Z')

        def gh(*args):
            if args[:2] == ('pr', 'list'):
                return json.dumps([{'number': 7, 'headRefOid': 'a'}])
            if args[:2] == ('run', 'list'):
                return json.dumps([{'databaseId': i, 'headSha': sha, 'attempt': n, 'status': s, 'conclusion': c}
                                   for i, sha, n, s, c in runs])
            if args[:2] == ('run', 'view'):
                return json.dumps({'jobs': [{'name': 'Construir generados', 'conclusion': conclusion,
                                             'startedAt': iso(0), 'completedAt': iso(minutos)}]})
            if args[:2] == ('run', 'rerun'):
                if falla:
                    raise RuntimeError('HTTP 403')
                self.assertIn('--failed', args)
                self.relanzados.append(args[2])
                return ''
            raise AssertionError(args)
        return gh

    def test_timed_out_tambien_es_un_corte(self):
        runs = [(1, 'a', 1, 'completed', 'timed_out')]
        self.assertFalse(pulso.chequear_construccion(self.C, False, self.gh(runs, conclusion='timed_out'))[0])

    def test_relanza_la_cortada_por_tiempo(self):
        bien, texto = pulso.chequear_construccion(self.C, True, self.gh([self.CORTADA]))
        self.assertTrue(bien)
        self.assertIn('#7', texto)
        self.assertEqual(self.relanzados, ['1'])

    def test_no_relanza_lo_que_no_es_un_corte(self):
        casos = {'segundo intento': dict(runs=[(1, 'a', 2, 'completed', 'cancelled')]),
                 'en marcha': dict(runs=[(1, 'a', 1, 'in_progress', '')]),
                 'cabeza vieja': dict(runs=[(1, 'vieja', 1, 'completed', 'cancelled')]),
                 'hay otro más nuevo': dict(runs=[(2, 'a', 1, 'in_progress', ''), self.CORTADA]),
                 'cancelada a mano': dict(runs=[self.CORTADA], minutos=5),
                 'fallo de verdad': dict(runs=[self.CORTADA], conclusion='failure')}
        for caso, kw in casos.items():
            with self.subTest(caso):
                self.assertTrue(pulso.chequear_construccion(self.C, True, self.gh(**kw))[0])
                self.assertEqual(self.relanzados, [])

    def test_sin_actuar_solo_lo_dice_y_un_rechazo_avisa(self):
        self.assertFalse(pulso.chequear_construccion(self.C, False, self.gh([self.CORTADA]))[0])
        self.assertEqual(self.relanzados, [])
        bien, texto = pulso.chequear_construccion(self.C, True, self.gh([self.CORTADA], falla=True))
        self.assertFalse(bien)
        self.assertIn('403', texto)

    def test_configurada_por_debajo_del_tope_del_job_y_tambien_en_actions(self):
        cfg = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        c, = [c for c in cfg['comprobaciones'] if 'relanzar_construccion' in c]
        puerta = (ROOT / '.github/workflows' / pulso.PUERTA).read_text(encoding='utf-8')
        job = puerta.split('name: ' + pulso.JOB_CONSTRUIR, 1)[1]
        self.assertLess(c['relanzar_construccion'], int(job.split('timeout-minutes:', 1)[1].split()[0]))
        self.assertIn('relanzar_construccion', pulso.CLAVES_ACTIONS)


class Avisos(unittest.TestCase):
    def test_silenciar_no_oculta_el_fallo_ni_lo_marca_entregado(self):
        caidos, _, estado = pulso.decidir_avisos({'interno': (False, 'mal'), 'produccion': (False, 'caída')}, {}, T, {'interno'})
        self.assertEqual(caidos, [('produccion', 'caída')])
        self.assertFalse(estado['interno']['bien'])
        self.assertNotIn('avisado', estado['interno'])
        caidos, _, _ = pulso.decidir_avisos({'interno': (False, 'mal')}, estado, T)
        self.assertEqual(caidos, [('interno', 'mal')])

    def test_avisa_al_caer_no_cada_hora_y_recuerda_a_las_24_h(self):
        caidos, _, estado = pulso.decidir_avisos({'a': (False, 'mal')}, {}, T)
        self.assertEqual(caidos, [('a', 'mal')])
        t2 = T + dt.timedelta(hours=1)
        caidos, _, estado = pulso.decidir_avisos({'a': (False, 'mal')}, estado, t2)
        self.assertEqual(caidos, [])
        self.assertEqual(estado['a']['caido_desde'], T.isoformat())
        caidos, _, _ = pulso.decidir_avisos({'a': (False, 'mal')}, estado, T + dt.timedelta(hours=24))
        self.assertEqual(caidos, [('a', 'mal')])

    def test_avisa_al_recuperarse_una_vez(self):
        _, _, estado = pulso.decidir_avisos({'a': (False, 'mal')}, {}, T)
        _, recuperados, estado = pulso.decidir_avisos({'a': (True, 'bien')}, estado, T)
        self.assertEqual(recuperados, [('a', 'bien')])
        self.assertNotIn('caido_desde', estado['a'])
        _, recuperados, _ = pulso.decidir_avisos({'a': (True, 'bien')}, estado, T)
        self.assertEqual(recuperados, [])

    def test_no_comprobado_conserva_el_estado(self):
        _, _, estado = pulso.decidir_avisos({'a': (False, 'mal')}, {}, T)
        caidos, recuperados, nuevo = pulso.decidir_avisos({'a': (None, 'gh caído')}, estado, T)
        self.assertEqual((caidos, recuperados, nuevo), ([], [], estado))

class Comprobar(unittest.TestCase):
    def test_una_comprobacion_rota_es_un_fallo_y_no_tumba_las_demas(self):
        config = {'comprobaciones': [{'nombre': 'rota', 'tarea': 'x'}, {'nombre': 'wf', 'workflow': 'w.yml'}]}

        def rota(_):
            raise OSError('powershell no está')
        res, _ = pulso.comprobar(config, {}, T, tarea=rota, exito=lambda *_: T)
        self.assertFalse(res['rota'][0])
        self.assertIn('OSError', res['rota'][1])
        self.assertTrue(res['wf'][0])

    def test_la_configuracion_real_carga_y_cada_entrada_tiene_un_tipo(self):
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        nombres = [c['nombre'] for c in config['comprobaciones']]
        self.assertEqual(len(nombres), len(set(nombres)))
        for c in config['comprobaciones']:
            self.assertEqual(sum(k in c for k in ('tarea', 'patron', 'local', 'workflow', 'main_rojo', 'racha_main',
                                                'pr_atascada', 'pr_dirty', 'cupo_workers', 'bugs_web', 'slo_ci', 'disco', 'max_mb', 'max_repo_gb',
                                                'frescura', 'relanzar_despliegue', 'carga_publicada',
                                                'relanzar_construccion',
                                                'hueco_novedades', 'veredicto_main')), 1, c)
            if 'patron' in c:
                self.assertIn(c['patron'], pulso.PATRONES, c)
                self.assertIn(c.get('pausa', 'run-desactivado'), pulso.PAUSAS, c)
            if 'ruta' in c:
                self.assertNotIn('\\', c['ruta'], 'rutas con / (un heredoc se comió las barras invertidas)')


class CupoWorkers(unittest.TestCase):
    C = {'nombre': 'cupo', 'cupo_workers': 100000, 'umbral': 0.8}

    def test_avisa_al_pasar_el_umbral_y_nombra_el_que_mas_gasta(self):
        # 06/12: 146.091 invocaciones, producción en 1027 y nadie avisó.
        bien, texto = pulso.chequear_cupo_workers(self.C, T, lambda dia: {'dp-frag-a': 68619, 'dp-frag-b': 66202,
                                                                         'dp-nucleo': 10647})
        self.assertFalse(bien)
        self.assertIn('dp-frag-a (68619)', texto)
        bien, _ = pulso.chequear_cupo_workers(self.C, T, lambda dia: {'dp-nucleo': 79999})
        self.assertTrue(bien)

    def test_mide_el_dia_utc_y_sin_medida_no_avisa(self):
        dias = []
        pulso.chequear_cupo_workers(self.C, dt.datetime(2026, 12, 7, 0, 30, tzinfo=dt.timezone(dt.timedelta(hours=1))),
                                    lambda dia: dias.append(dia) or {})
        self.assertEqual(dias, ['2026-12-06'])

        def caida(_):
            raise RuntimeError('sin token')
        self.assertIsNone(pulso.chequear_cupo_workers(self.C, T, caida)[0])

    def test_graphql_suma_por_script_y_los_errores_no_son_cupo(self):
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        filas = [{'sum': {'requests': 5}, 'dimensions': {'scriptName': 'a'}},
                 {'sum': {'requests': 7}, 'dimensions': {'scriptName': 'a'}}]
        ok = json.dumps({'data': {'viewer': {'accounts': [{'w': filas}]}}}).encode()
        self.assertEqual(pulso.invocaciones_workers('2026-12-06', 't', 'c', lambda *a, **k: Resp(ok)), {'a': 12})
        mal = json.dumps({'data': None, 'errors': [{'message': 'not authorized'}]}).encode()
        with self.assertRaises(RuntimeError):
            pulso.invocaciones_workers('2026-12-06', 't', 'c', lambda *a, **k: Resp(mal))
        with self.assertRaises(RuntimeError):
            pulso.invocaciones_workers('2026-12-06', '', 'c')

    def test_env_local_del_repo_de_autorreparacion(self):
        # El autorreparador nocturno copia pulso.py fuera del repo: el .env.local está en AUTOREPAIR_REPO.
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / '.env.local').write_text('OTRA=1\nCLAVE_PRUEBA_PULSO="abc"\n', encoding='utf-8')
            with unittest.mock.patch.dict(os.environ, {'AUTOREPAIR_REPO': tmp, 'CLAVE_PRUEBA_PULSO': ''}), \
                    unittest.mock.patch.object(pulso, 'ROOT', Path(tmp) / 'no-existe'):
                self.assertEqual(pulso._env_local('CLAVE_PRUEBA_PULSO'), 'abc')
                self.assertEqual(pulso._env_local('FALTA'), '')

    def test_token_de_wrangler_caducado_se_refresca(self):
        with tempfile.TemporaryDirectory() as tmp:
            toml = Path(tmp) / 'default.toml'
            toml.write_text('oauth_token = "viejo"\nexpiration_time = "2020-01-01T00:00:00Z"\n', encoding='utf-8')
            llamadas = []

            def refrescar():
                llamadas.append(1)
                toml.write_text('oauth_token = "nuevo"\nexpiration_time = "2999-01-01T00:00:00Z"\n', encoding='utf-8')
            with unittest.mock.patch.dict(os.environ, {'CLOUDFLARE_ANALYTICS_TOKEN': ''}), \
                    unittest.mock.patch.object(pulso, '_env_local', lambda k: ''):
                self.assertEqual(pulso.token_cloudflare(toml, refrescar), 'nuevo')
                self.assertEqual(pulso.token_cloudflare(toml, refrescar), 'nuevo')
            self.assertEqual(len(llamadas), 1)


class Frescura(unittest.TestCase):
    """El job de precios acabó «con éxito» sin barrer (20/12): se vigila el dato, no el run."""

    def medir(self, libros, **extra):
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d) / 'data/reading-catalogue/libros'
            carpeta.mkdir(parents=True)
            (carpeta / '00.json').write_text(json.dumps(libros), encoding='utf-8')
            return pulso.chequear_frescura({'frescura': 'precios_amazon_revision', 'max_dias': 9, **extra}, T, d)

    def test_precio_viejo_o_nunca_revisado_avisa(self):
        bien, texto = self.medir([{'estado': 'publicado', 'precios_amazon_revision': '2026-11-20'},
                                  {'estado': 'publicado'},
                                  {'estado': 'publicado', 'precios_amazon_revision': '2026-12-02'}])
        self.assertFalse(bien)
        self.assertIn('2 de 3', texto)

    def test_borradores_no_cuentan_y_todo_al_dia_es_bien(self):
        bien, _ = self.medir([{'estado': 'borrador'}, {'estado': 'publicado', 'precios_amazon_revision': '2026-11-30'}])
        self.assertTrue(bien)

    def test_tolerancia_y_sin_catalogo(self):
        self.assertTrue(self.medir([{'estado': 'publicado'}], max_libros=1)[0])
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(pulso.chequear_frescura({'frescura': 'x'}, T, d)[0])

    def test_va_en_el_pulso_de_actions_con_el_catalogo(self):
        config = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        self.assertIn('frescura precios amazon',
                      [c['nombre'] for c in config['comprobaciones'] if any(k in c for k in pulso.CLAVES_ACTIONS)])
        flujo = (ROOT / '.github/workflows/empleados-latido.yml').read_text(encoding='utf-8')
        self.assertIn('data/reading-catalogue/libros/', flujo)


class Main(unittest.TestCase):
    def test_politica_sin_recuperaciones_y_reintento_si_ntfy_falla(self):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = d / 'c.json'
        cfg.write_text(json.dumps({'avisos': {'recuperaciones': False}, 'comprobaciones': [
            {'nombre': 'wf', 'workflow': 'w.yml'}]}), encoding='utf-8')
        enviados = []
        with unittest.mock.patch.object(pulso, 'ESTADO_DIR', d), \
                unittest.mock.patch.object(pulso, 'CONFIG', cfg), \
                unittest.mock.patch.object(pulso, 'comprobar', return_value=({'wf': (False, 'mal')}, {})) as comprobar, \
                unittest.mock.patch.object(pulso, 'ntfy', side_effect=lambda *a, **k: enviados.append(a) or False), \
                unittest.mock.patch.dict(pulso.os.environ, {'HEALTHCHECKS_PULSO_URL': ''}):
            self.assertEqual(pulso.main([]), 1)
            self.assertEqual(pulso.main([]), 1)
            self.assertEqual(len(enviados), 2)
            comprobar.return_value = ({'wf': (True, 'bien')}, {})
            self.assertEqual(pulso.main([]), 0)
            self.assertEqual(len(enviados), 2)

    def test_avisa_por_ntfy_una_vez_y_guarda_el_estado(self):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = d / 'c.json'
        cfg.write_text(json.dumps({'comprobaciones': [{'nombre': 'wf', 'workflow': 'w.yml', 'max_horas': 30}]}),
                       encoding='utf-8')
        enviados = []
        with unittest.mock.patch.object(pulso, 'ESTADO_DIR', d), \
                unittest.mock.patch.object(pulso, 'CONFIG', cfg), \
                unittest.mock.patch.object(pulso, 'ultimo_exito', lambda *_: T - dt.timedelta(hours=50)), \
                unittest.mock.patch.object(pulso, 'ntfy', lambda titulo, texto, **_: enviados.append(texto)), \
                unittest.mock.patch.dict(pulso.os.environ, {'HEALTHCHECKS_PULSO_URL': ''}):
            # Salida 1 mientras algo esté parado (Sonar: main devolvía siempre 0).
            self.assertEqual(pulso.main([]), 1)
            self.assertEqual(pulso.main([]), 1)
            self.assertEqual(pulso.main(['--sin-avisos']), 1)
        self.assertEqual(len(enviados), 1)
        self.assertIn('wf', enviados[0])
        estado = json.loads((d / 'pulso-estado.json').read_text(encoding='utf-8'))
        self.assertFalse(estado['wf']['bien'])

    def test_la_configuracion_no_se_elige_por_argumentos(self):
        # Sonar S2083/S2631 (03/12): de la configuración salen rutas de registros y patrones; no viene de argv.
        with self.assertRaises(SystemExit):
            pulso.main(['--config', 'otro.json'])
        self.assertIn(pulso.CONFIG.parent, {Path(pulso.__file__).resolve().parent, ROOT / 'config'})

    def test_healthchecks_url_that_is_not_https_is_never_opened(self):
        # DeepSource (03/12): urlopen abre también file:// o ftp://; la URL viene del entorno
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = d / 'c.json'
        cfg.write_text(json.dumps({'comprobaciones': []}), encoding='utf-8')
        abiertas = []
        with unittest.mock.patch.object(pulso, 'ESTADO_DIR', d), unittest.mock.patch.object(pulso, 'CONFIG', cfg),                 unittest.mock.patch.object(pulso.urllib.request, 'urlopen', lambda u, **_: abiertas.append(u)),                 unittest.mock.patch.dict(pulso.os.environ, {'HEALTHCHECKS_PULSO_URL': 'file:///etc/passwd'}):
            self.assertEqual(pulso.main([]), 0)
        self.assertEqual(abiertas, [])


class PatronTextos(unittest.TestCase):
    def test_los_carriles_por_autor_cuentan_como_progreso(self):
        # 22/12: los 4 carriles web escribían «  autor guardado» y el patrón solo veía «N guardados».
        log = 'Autor peyo (3 obras) con copilot-web\n  autor guardado\nlote: 6 guardados\n  turno 2\n'
        self.assertEqual(len(re.findall(pulso.PATRONES['textos'], log, re.M)), 2)


class PlazosDeWorkflowsProgramados(unittest.TestCase):
    """GitHub descarta ejecuciones de cron con la cola llena: el smoke de producción (cada 6 h) corrió solo
    2 veces al día del 28 al 31/12 (huecos de 13,5 y 16 h) y un plazo de 13 h avisaba sin nada que hacer."""

    def test_el_plazo_aguanta_dos_ejecuciones_perdidas_del_cron_por_horas(self):
        conf = json.loads((ROOT / 'config/pulso.json').read_text(encoding='utf-8'))
        entradas = []

        def recorrer(o):
            if isinstance(o, dict):
                if 'workflow' in o and 'max_horas' in o:
                    entradas.append(o)
                for v in o.values():
                    recorrer(v)
            elif isinstance(o, list):
                for v in o:
                    recorrer(v)

        recorrer(conf)
        revisadas = 0
        for e in entradas:
            wf = ROOT / '.github/workflows' / e['workflow']
            crones = re.findall(r"cron:\s*['\"][^'\"]*?\*/(\d+) \* \* \*['\"]", wf.read_text(encoding='utf-8')) if wf.exists() else []
            for cada in crones:
                revisadas += 1
                self.assertGreater(e['max_horas'], 3 * int(cada), f"{e['nombre']}: plazo corto para un cron cada {cada} h")
        self.assertGreater(revisadas, 0)


class Tamano(unittest.TestCase):
    def test_mira_el_repositorio_de_la_tarea_y_no_la_copia(self):
        repo = str(Path(__file__).resolve().parents[1])
        with unittest.mock.patch.dict(os.environ, AUTOREPAIR_REPO=repo), \
                unittest.mock.patch.object(pulso, 'ROOT', Path(tempfile.gettempdir())):  # copia en %LOCALAPPDATA%
            bien, texto = pulso.chequear_tamano({'max_repo_gb': 10000}, None)
        self.assertTrue(bien)
        self.assertIn('.git ocupa', texto)


if __name__ == '__main__':
    unittest.main()
