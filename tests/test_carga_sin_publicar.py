"""Carga sin publicar (22-24/12): el pulso lo corrige solo y avisa en su sitio.

Del 22 al 24/12 las cargas guardaron datos en automation/reading-datos-* sin abrir PR; la 51485895680 salió en
«success» con «aplazado» y la última carga fusionada en main seguía siendo la #2591 (21/12 09:24). Casos sintéticos:
relanzar (motivo=manual), no relanzar a ciegas (carga en curso, PR abierta, main rojo, misma firma y huella),
reanudar al volver main a verde (también de día), encargo por firma, aviso a David solo a las 48 h y una vez al día,
--sin-avisos, ::error «CARGA SIN PUBLICAR», guardadas frente a publicadas y el hueco de novedades.
"""
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import noche  # noqa: E402
import presupuesto_sitio  # noqa: E402
import pulso  # noqa: E402
import reintento_main_verde as rmv  # noqa: E402

UTC = dt.timezone.utc
T = dt.datetime(2026, 12, 24, 12, 0, tzinfo=UTC)  # 13:00 en Madrid: de día
HUELLA = 'huella-de-main'
C = {'nombre': 'carga publicada', 'carga_publicada': 'reading-catalogue-sync.yml', 'max_horas': 30, 'cada_h': 6,
     'aviso_david_h': 48}
PR_2591 = {'number': 2591, 'headRefName': 'automation/reading-catalogue-2026-12-21-50710096729',
           'mergedAt': '2026-12-21T08:24:40Z', 'body': 'Incorpora 401 ediciones verificadas en sus fichas.'}
APLAZADA = {'run': 51485895680, 'intento': 1, 'motivo': 'manual', 'inicio': '2026-12-24T02:42:53Z',
            'fin': '2026-12-24T06:23:43Z', 'resultado': 'aplazado', 'clase': None, 'firma': None, 'codigo': 'otra'}


def libro(*intentos):
    return {'dia': '2026-12-24', 'intentos': list(intentos)}


class GhFalso:
    """gh de mentira: PR, runs, main-contratos, noche.json, altas-por-dia y el árbol de main."""

    def __init__(self, fusionadas=(PR_2591,), abiertas=(), runs=(), contratos=('success', '2026-12-24T11:00:00Z'),
                 noche_json=None, ledger=None, falla_relanzar=False):
        self.fusionadas, self.abiertas, self.runs = list(fusionadas), list(abiertas), list(runs)
        self.contratos, self.noche_json = contratos, noche_json or libro(APLAZADA)
        self.ledger = ledger if ledger is not None else {'2026-12-21': 401, '2026-12-22': 353, '2026-12-23': 978}
        self.falla_relanzar, self.lanzados = falla_relanzar, []

    def __call__(self, *args):
        import base64
        if args[:2] == ('pr', 'list'):
            return json.dumps(self.fusionadas if 'merged' in args else self.abiertas)
        if args[:2] == ('run', 'list') and 'main-contratos.yml' in args:
            return json.dumps([{'conclusion': self.contratos[0], 'createdAt': self.contratos[1]}] if self.contratos[0] else [])
        if args[:2] == ('run', 'list'):
            return json.dumps(self.runs)
        if args[0] == 'api' and 'noche.json' in args[1]:
            return json.dumps({'content': base64.b64encode(json.dumps(self.noche_json).encode()).decode()})
        if args[0] == 'api' and 'altas-por-dia.json' in args[1]:
            return json.dumps({'content': base64.b64encode(json.dumps(self.ledger).encode()).decode()})
        if args[0] == 'api' and 'git/trees' in args[1]:
            return json.dumps({'tree': [{'mode': '100644', 'type': 'blob', 'sha': 'abc', 'path': 'README.md'}]})
        if args[:2] == ('workflow', 'run'):
            if self.falla_relanzar:
                raise RuntimeError('HTTP 500')
            self.lanzados.append(args)
            return ''
        raise AssertionError(f'gh inesperado: {args}')


class Avisos:
    def __init__(self):
        self.bandeja, self.david = [], []

    def a_bandeja(self, titulo, texto, prioridad='high'):
        self.bandeja.append(texto)
        return True

    def a_david(self, titulo, texto, prioridad='high'):
        self.david.append(texto)
        return True


def chequear(gh, previo=None, t=T, actuar=True, cola=None, huella=HUELLA):
    avisos = Avisos()
    with mock.patch.object(pulso, 'huella_main', lambda repo, g=None: huella):
        bien, texto, estado = pulso.chequear_carga(C, t, previo or {}, actuar, gh, avisos.a_bandeja, avisos.a_david,
                                                    cola)
    return bien, texto, estado, avisos


class CargaPublicada(unittest.TestCase):
    def test_con_carga_fusionada_reciente_esta_bien_y_no_actua(self):
        gh = GhFalso(fusionadas=[{**PR_2591, 'mergedAt': '2026-12-24T02:00:00Z'}])
        bien, texto, _, avisos = chequear(gh)
        self.assertTrue(bien)
        self.assertIn('#2591', texto)
        self.assertEqual(gh.lanzados, [])
        self.assertEqual(avisos.bandeja + avisos.david, [])

    def test_22_al_24_aplazada_sin_pr_relanza_manual_y_avisa_a_la_bandeja(self):
        gh = GhFalso()
        bien, texto, estado, avisos = chequear(gh)
        self.assertFalse(bien)
        self.assertEqual(len(gh.lanzados), 1)
        self.assertIn('motivo=manual', gh.lanzados[0])
        self.assertIn('--ref', gh.lanzados[0])
        self.assertIn('relanzada', texto)
        self.assertIn('22/12 353/0', texto)  # guardadas frente a publicadas
        self.assertIn('23/12 978/0', texto)
        self.assertEqual(len(avisos.bandeja), 1)
        self.assertEqual(avisos.david, [])  # aún no ha fallado la corrección automática
        self.assertEqual(estado['relanzado'], T.isoformat())

    def test_sin_avisos_solo_lo_dice(self):
        gh = GhFalso()
        bien, texto, _, avisos = chequear(gh, actuar=False)
        self.assertFalse(bien)
        self.assertIn('se relanzaría', texto)
        self.assertEqual(gh.lanzados, [])
        self.assertEqual(avisos.bandeja + avisos.david, [])

    def test_no_relanza_con_carga_en_curso_ni_con_pr_de_carga_abierta(self):
        en_curso = GhFalso(runs=[{'databaseId': 1, 'status': 'in_progress', 'createdAt': '2026-12-24T11:00:00Z'}])
        self.assertIn('en curso', chequear(en_curso)[1])
        abierta = GhFalso(abiertas=[{'number': 2900, 'headRefName': 'automation/reading-catalogue-2026-12-24-1'}])
        self.assertIn('#2900 abierta', chequear(abierta)[1])
        # textos y amazon no son PR de carga
        ajena = GhFalso(abiertas=[{'number': 2901, 'headRefName': 'automation/reading-catalogue-textos-2026-12-24'}])
        chequear(ajena)
        self.assertEqual(en_curso.lanzados + abierta.lanzados, [])
        self.assertEqual(len(ajena.lanzados), 1)

    def test_una_cada_6_horas(self):
        gh = GhFalso(runs=[{'databaseId': 2, 'status': 'completed', 'conclusion': 'success',
                            'createdAt': '2026-12-24T09:00:00Z'}])
        self.assertIn('menos de 6 h', chequear(gh)[1])
        self.assertEqual(gh.lanzados, [])
        previo = {'relanzado': (T - dt.timedelta(hours=2)).isoformat()}
        self.assertIn('menos de 6 h', chequear(GhFalso(), previo)[1])

    def test_main_rojo_no_impide_relanzar_y_al_volver_a_verde_relanza_aunque_haya_carga_reciente(self):
        parada = {'run': 51543633601, 'intento': 1, 'motivo': 'manual', 'inicio': '2026-12-24T08:15:52Z',
                  'fin': '2026-12-24T08:17:15Z', 'resultado': 'fallido', 'clase': 'determinista',
                  'firma': 'main rojo: tests/test-ci-pr-concurrency.py', 'codigo': 'codigo-viejo'}
        reciente = [{'databaseId': 51543633601, 'status': 'completed', 'conclusion': 'failure',
                     'createdAt': '2026-12-24T08:15:52Z'}]
        rojo = GhFalso(runs=reciente, contratos=('failure', '2026-12-24T08:00:00Z'), noche_json=libro(parada))
        self.assertIn('menos de 6 h', chequear(rojo)[1])
        self.assertEqual(rojo.lanzados, [])
        # 24/12: main en rojo ya no para la carga, así que tampoco impide relanzarla.
        sin_reciente = GhFalso(contratos=('failure', '2026-12-24T08:00:00Z'))
        chequear(sin_reciente)
        self.assertEqual(len(sin_reciente.lanzados), 1)
        verde = GhFalso(runs=reciente, contratos=('success', '2026-12-24T10:30:00Z'), noche_json=libro(parada))
        bien, texto, estado, _ = chequear(verde)
        self.assertEqual(len(verde.lanzados), 1)
        self.assertIn('tras volver main a verde', texto)
        # Una sola vez por carga parada: la siguiente pasada respeta las 6 h.
        otra = GhFalso(runs=reciente, contratos=('success', '2026-12-24T10:30:00Z'), noche_json=libro(parada))
        chequear(otra, estado, t=T + dt.timedelta(hours=1))
        self.assertEqual(otra.lanzados, [])

    def test_misma_firma_y_huella_no_relanza_y_encarga_un_arreglo_por_firma(self):
        caida = {'run': 51600000000, 'intento': 1, 'inicio': '2026-12-24T03:00:00Z', 'fin': '2026-12-24T04:00:00Z',
                 'resultado': 'fallido', 'clase': 'determinista', 'firma': 'FALLA: tests/test_x.py', 'codigo': HUELLA}
        with tempfile.TemporaryDirectory() as cola:
            (Path(cola) / 'pendientes').mkdir()
            gh = GhFalso(noche_json=libro(caida))
            bien, texto, estado, avisos = chequear(gh, cola=cola)
            self.assertEqual(gh.lanzados, [])
            self.assertIn('arreglo encargado', texto)
            encargos = list((Path(cola) / 'pendientes').glob('cualquiera__a1-carga-*.txt'))
            self.assertEqual([e.name for e in encargos], ['cualquiera__a1-carga-falla-tests-test-x-py.txt'])
            self.assertIn('FALLA: tests/test_x.py', encargos[0].read_text(encoding='utf-8'))
            self.assertEqual(len(avisos.bandeja), 1)
            # Otra pasada (o el encargo ya en curso): ni otro encargo ni otro aviso.
            (Path(cola) / 'en-curso').mkdir()
            encargos[0].rename(Path(cola) / 'en-curso' / encargos[0].name)
            _, _, _, avisos2 = chequear(GhFalso(noche_json=libro(caida)), {}, cola=cola)
            self.assertEqual(list((Path(cola) / 'pendientes').iterdir()), [])
            self.assertEqual(avisos2.bandeja, [])
        # Con otra huella (arreglo en main) sí se relanza.
        nueva = GhFalso(noche_json=libro(caida))
        chequear(nueva, huella='huella-nueva')
        self.assertEqual(len(nueva.lanzados), 1)

    def test_a_david_solo_con_48_h_y_la_correccion_fallada_y_una_vez_al_dia(self):
        previo = {'relanzado': (T - dt.timedelta(hours=7)).isoformat()}
        _, _, estado, avisos = chequear(GhFalso(), previo)
        self.assertEqual(len(avisos.david), 1)
        self.assertEqual(avisos.david[0],
                         'Llevamos 3 días sin publicar libros nuevos. Estoy en ello; no tienes que hacer nada.')
        _, _, _, otra = chequear(GhFalso(), {**estado, 'relanzado': (T - dt.timedelta(hours=7)).isoformat()},
                                 t=T + dt.timedelta(hours=1))
        self.assertEqual(otra.david, [])
        # Con menos de 48 h, nunca al móvil.
        reciente = GhFalso(fusionadas=[{**PR_2591, 'mergedAt': '2026-12-23T00:00:00Z'}])
        self.assertEqual(chequear(reciente, previo)[3].david, [])

    def test_carga_pausada_a_mano_ni_relanza_ni_avisa(self):
        # 30/12: reading-catalogue-sync.yml desactivado a mano desde el 29/12; relanzar da HTTP 422.
        gh = GhFalso()
        avisos = Avisos()
        with mock.patch.object(pulso, 'huella_main', lambda repo, g=None: HUELLA):
            bien, texto, estado = pulso.chequear_carga(C, T, {'x': 1}, True, gh, avisos.a_bandeja, avisos.a_david,
                                                        pausa=lambda *_: True)
        self.assertTrue(bien)
        self.assertIn('pausadas a mano', texto)
        self.assertEqual(gh.lanzados, [])
        self.assertEqual(avisos.bandeja + avisos.david, [])
        self.assertEqual(estado, {'x': 1})

    def test_relanzar_que_falla_queda_en_mal(self):
        bien, texto, _, _ = chequear(GhFalso(falla_relanzar=True))
        self.assertFalse(bien)
        self.assertIn('no se pudo relanzar', texto)

    def test_comprobar_lo_enruta(self):
        config = {'comprobaciones': [C]}
        with mock.patch.object(pulso, 'chequear_carga', return_value=(True, 'ok', {'x': 1})) as ch:
            resultados, logs = pulso.comprobar(config, {}, T, actuar=False)
        self.assertEqual(resultados['carga publicada'], (True, 'ok'))
        self.assertEqual(logs['carga publicada'], {'x': 1})
        self.assertFalse(ch.call_args.args[3])  # --sin-avisos llega como actuar=False

    def test_la_configuracion_lo_vigila(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'config/pulso.json').read_text(encoding='utf-8'))
        claves = {k for c in config['comprobaciones'] for k in c}
        self.assertIn('carga_publicada', claves)
        self.assertIn('hueco_novedades', claves)


class CierreSinPublicar(unittest.TestCase):
    def test_aplazado_y_degradado_anotan_error_y_resumen(self):
        for resultado in ('aplazado', 'degradado'):
            with tempfile.TemporaryDirectory() as tmp:
                resumen = Path(tmp) / 'resumen.md'
                salida = io.StringIO()
                with mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': str(resumen)}), redirect_stdout(salida):
                    self.assertTrue(noche.sin_publicar(resultado, 'altas de Amazon'))
                self.assertIn('::error title=CARGA SIN PUBLICAR::', salida.getvalue())
                self.assertIn('CARGA SIN PUBLICAR', resumen.read_text(encoding='utf-8'))

    def test_publicado_y_fallido_no(self):
        salida = io.StringIO()
        with redirect_stdout(salida):
            self.assertFalse(noche.sin_publicar('publicado'))
            self.assertFalse(noche.sin_publicar('fallido'))
        self.assertEqual(salida.getvalue(), '')

    def test_cerrar_aplazado_sale_con_0(self):
        """La anotación no cambia el código de salida: la cadena nocturna sigue."""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, noche.DIFERIDA).write_text('{}', encoding='utf-8')
            salida = io.StringIO()
            with mock.patch.dict('os.environ', {'RUNNER_TEMP': tmp, 'GITHUB_STEP_SUMMARY': ''}), redirect_stdout(salida), \
                    mock.patch.object(noche, 'leer', return_value=None), \
                    mock.patch.object(noche, 'escribir'), mock.patch.object(noche, '_codigo', return_value='c'), \
                    mock.patch.object(noche, '_head', return_value='h'):
                args = mock.Mock(resultado='success')
                self.assertEqual(noche._cerrar(T, 1, 1, args), 0)
            self.assertIn('CARGA SIN PUBLICAR', salida.getvalue())


class MainVerdeSinPr(unittest.TestCase):
    PARADA = {'run': 51543633601, 'intento': 1, 'motivo': 'manual', 'inicio': '2026-12-24T08:15:52Z',
              'fin': '2026-12-24T08:17:15Z', 'resultado': 'fallido', 'clase': 'determinista',
              'firma': 'main rojo: tests/test-ci-pr-concurrency.py', 'codigo': 'viejo'}

    def test_carga_parada_por_main_rojo_se_reanuda_de_dia_una_vez(self):
        toca, porque = noche.toca_main_verde(libro(self.PARADA), T, noche.SIN_PR, 'm1')
        self.assertTrue(toca, porque)
        anotado = noche.pendiente(libro(self.PARADA), T, 'reintento', {'cabeza': noche.SIN_PR, 'main': 'm1'})
        anotado['intentos'][-1]['resultado'] = 'fallido'  # ya corrió
        self.assertFalse(noche.toca_main_verde(anotado, T, noche.SIN_PR, 'm1')[0])

    def test_sin_parada_por_main_rojo_no(self):
        self.assertFalse(noche.toca_main_verde(libro(APLAZADA), T, noche.SIN_PR, 'm1')[0])
        otra = {**self.PARADA, 'firma': 'FALLA: tests/test_x.py'}
        self.assertFalse(noche.toca_main_verde(libro(otra), T, noche.SIN_PR, 'm1')[0])

    def test_el_reintento_despachado_carga_de_dia(self):
        anotado = noche.pendiente(libro(self.PARADA), T, 'reintento', {'cabeza': noche.SIN_PR, 'main': 'm1'})
        cargar, porque, _ = noche.abrir(anotado, T, 9, 1, 'sha', 'reintento', codigo='nuevo')
        self.assertTrue(cargar, porque)

    def test_reintento_main_verde_despacha_sin_pr(self):
        despachados, anotados = [], []
        entorno = {'GITHUB_REPOSITORY': 'o/r', 'GITHUB_SHA': 'm1', 'GITHUB_RUN_ID': '10'}
        with mock.patch.object(rmv, 'tras_rojo', return_value=True), \
                mock.patch.object(rmv, 'pr_roja', return_value=None), \
                mock.patch.object(rmv, 'carga_activa', return_value=[]):
            r = rmv.decidir(None, entorno, set(), anotar=lambda c, m: anotados.append(c) or 0,
                            despachar=lambda: despachados.append(1), imprimir=lambda *_: None)
            self.assertEqual(r, 'despachado_sin_pr')
            self.assertEqual(anotados, [rmv.SIN_PR])
            self.assertEqual(rmv.decidir(None, entorno, set(), anotar=lambda c, m: 1, despachar=lambda: 1 / 0,
                                         imprimir=lambda *_: None), 'sin_pr')
        self.assertEqual(rmv.SIN_PR, noche.SIN_PR)


class GuardadasFrentePublicadas(unittest.TestCase):
    def test_publicadas_aparte_y_el_cupo_solo_cuenta_guardadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            presupuesto_sitio.anotar(tmp, '2026-12-22', 353, {'2026-12-21': 401})
            presupuesto_sitio.anotar(tmp, '2026-12-23', 978, None)  # gh caído: se conservan las de antes
            self.assertEqual(presupuesto_sitio._ledger(tmp), {'2026-12-22': 353, '2026-12-23': 978})
            self.assertEqual(presupuesto_sitio.publicadas(tmp), {'2026-12-21': 401})
            presupuesto_sitio.anotar(tmp, '2026-12-23', 0, {'2026-12-01': 7, '2026-12-23': 978})
            self.assertEqual(presupuesto_sitio.publicadas(tmp), {'2026-12-23': 978})  # solo la ventana de 14 días
            self.assertEqual(presupuesto_sitio._ledger(tmp)['2026-12-23'], 978)

    def test_publicadas_en_main_suma_por_dia_de_rama(self):
        prs = [PR_2591, {'headRefName': 'automation/reading-catalogue-2026-12-21-2', 'body': 'Incorpora 9 ediciones'},
               {'headRefName': 'automation/reading-catalogue-textos-2026-12-22', 'body': 'Incorpora 5 ediciones'}]
        self.assertEqual(presupuesto_sitio.publicadas_en_main(lambda *a: json.dumps(prs)), {'2026-12-21': 410})
        self.assertEqual(pulso.publicadas_por_dia(prs), {'2026-12-21': 410})

    def test_gh_caido_devuelve_none(self):
        def caido(*_):
            raise OSError('sin red')
        self.assertIsNone(presupuesto_sitio.publicadas_en_main(caido))


class HuecoNovedades(unittest.TestCase):
    @staticmethod
    def datos():
        listados, libros = {}, []
        for n in range(28):  # 31/12: 28 españoles en Amazon, 3 en la web
            listados[f'978840000{n:04d}'] = {'fecha': '2026-12-31'}
            if n < 3:
                libros.append({'isbn13': f'978840000{n:04d}', 'estado': 'publicado'})
        libros.append({'isbn13': '9788400000003', 'estado': 'borrador'})
        for n in range(10):  # 05/01: bien cubierto
            listados[f'978841111{n:04d}'] = {'fecha': '2027-01-05'}
            libros.append({'isbn13': f'978841111{n:04d}', 'estado': 'publicado'})
        for n in range(8):  # 28/12: bien cubierto
            listados[f'978842222{n:04d}'] = {'fecha': '2026-12-28'}
            libros.append({'isbn13': f'978842222{n:04d}', 'estado': 'publicado'})
        listados['9780000000001'] = {'fecha': '2026-12-31'}  # no español: no cuenta
        listados['9788499999999'] = {'fecha': '2027-02-01'}  # fuera de la ventana
        return listados, libros

    def test_el_31_12_cae_con_sus_isbn_y_motivo(self):
        listados, libros = self.datos()
        umbral, malos = pulso.huecos_novedades(listados, libros, '2026-12-24', apartados={'9788400000004': 'vetado'})
        self.assertEqual(umbral, 0.5)
        self.assertEqual([(d, a, w) for d, a, w, _ in malos], [('2026-12-31', 28, 3)])
        faltan = dict(malos[0][3])
        self.assertEqual(len(faltan), 25)
        self.assertEqual(faltan['9788400000003'], 'en el catálogo como borrador')
        self.assertEqual(faltan['9788400000004'], 'vetado')
        self.assertEqual(faltan['9788400000005'], 'sin alta todavía')

    def test_un_festivo_sin_lanzamientos_no_es_un_fallo(self):
        listados, libros = self.datos()
        listados = {k: v for k, v in listados.items() if v['fecha'] != '2026-12-31'}
        self.assertEqual(pulso.huecos_novedades(listados, libros, '2026-12-24')[1], [])
        self.assertEqual(pulso.huecos_novedades({}, libros, '2026-12-24'), (None, []))

    def test_chequear_hueco_lee_el_checkout(self):
        listados, libros = self.datos()
        with tempfile.TemporaryDirectory() as raiz:
            (Path(raiz) / 'data/reading-catalogue/libros').mkdir(parents=True)
            (Path(raiz) / 'data/reading-catalogue/libros/00.json').write_text(json.dumps(libros), encoding='utf-8')
            (Path(raiz) / '.local/amazon-listados').mkdir(parents=True)
            (Path(raiz) / '.local/amazon-listados/amazon-listados.json').write_text(json.dumps(listados),
                                                                                    encoding='utf-8')
            (Path(raiz) / 'data/reading-quarantine.json').write_text(json.dumps(
                {'libros': [{'isbn': '9788400000006', 'causa': 'título vacío'}]}), encoding='utf-8')
            bien, texto = pulso.chequear_hueco({'hueco_novedades': True}, T, raiz)
        self.assertFalse(bien)
        self.assertIn('2026-12-31: 28 en Amazon, 3 en la web', texto)
        self.assertIn('9788400000006 (en cuarentena: título vacío)', texto)
        with tempfile.TemporaryDirectory() as vacio, \
                mock.patch.object(pulso, 'REPO_GIT', Path(vacio)), \
                mock.patch.object(pulso, 'LISTADOS_ESTADO', Path(vacio) / 'no-esta.json'):
            self.assertIsNone(pulso.chequear_hueco({'hueco_novedades': True}, T, vacio)[0])

    def test_la_copia_de_la_tarea_sin_catalogo_lee_origin_main_y_los_listados_del_lector(self):
        # 26/12: la tarea web-escritor-pulso corre en %LOCALAPPDATA% sin catálogo ni .local y el hueco dio «??» en
        # 41 de 41 pasadas. Debe leer el catálogo de origin/main sin checkout y los listados del estado del lector.
        import subprocess
        listados, libros = self.datos()
        libros[0]['sinopsis'] = 'x' * 1000  # lo que no usa el hueco no se guarda en memoria
        with tempfile.TemporaryDirectory() as base:
            repo, copia, estado = Path(base) / 'repo', Path(base) / 'copia', Path(base) / 'estado'
            for d in (repo / 'data/reading-catalogue/libros', copia, estado):
                d.mkdir(parents=True)
            mitad = len(libros) // 2
            (repo / 'data/reading-catalogue/libros/00.json').write_text(json.dumps(libros[:mitad]), encoding='utf-8')
            (repo / 'data/reading-catalogue/libros/01.json').write_text(json.dumps(libros[mitad:]), encoding='utf-8')
            (repo / 'data/reading-quarantine.json').write_text(json.dumps(
                {'libros': [{'isbn': '9788400000006', 'causa': 'título vacío'}]}), encoding='utf-8')
            (estado / 'amazon-listados.json').write_text(json.dumps(listados), encoding='utf-8')
            git = ['git', '-C', str(repo), '-c', 'user.email=t@example.invalid', '-c', 'user.name=t']
            for orden in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'c'],
                          ['update-ref', pulso.REF_GIT, 'HEAD']):
                subprocess.run([*git, *orden], check=True, capture_output=True)
            with mock.patch.object(pulso, 'REPO_GIT', repo), \
                    mock.patch.object(pulso, 'LISTADOS_ESTADO', estado / 'amazon-listados.json'):
                leidos, apartados = pulso._datos_hueco(copia)
                bien, texto = pulso.chequear_hueco({'hueco_novedades': True}, T, copia)
        self.assertEqual(len(leidos), len(libros))
        self.assertEqual({k for l in leidos for k in l}, {'isbn13', 'estado'})
        self.assertIsNone(apartados['data/reading-vetados.json'])
        self.assertFalse(bien)
        self.assertIn('2026-12-31: 28 en Amazon, 3 en la web', texto)
        self.assertIn('9788400000006 (en cuarentena: título vacío)', texto)
        self.assertIn('9788400000003 (en el catálogo como borrador)', texto)


if __name__ == '__main__':
    unittest.main()
