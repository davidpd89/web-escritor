"""La carga publica antes (24/12/2026, run 51485895680: 3 h 41 min de job, 60 min de altas sin una línea de registro).

- Altas: una línea por fase; los listados por fecha de todostuslibros no piden la ficha de un ISBN cuya fecha ya está
  en casa (catálogo o amazon-listados.json) y la pausa de 1 s cuenta desde la petición anterior. Con la misma entrada,
  la cola de semillas (de la que salen las altas) es idéntica: no se pierde ningún alta.
- Montaje: los contratos que solo leen datos corren antes de construir; tras construir corre el resto, y ningún
  contrato se queda fuera. La comprobación de lo generado (--check) va una vez, tras la última vuelta.
- Repasos: con libros esperando, ninguno va antes de publicar; las sinopsis van en el job Autores pendientes.
"""
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalogo_amazon  # noqa: E402
import reading_ttl_source  # noqa: E402


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


DIA = '2026-12-24'
ISBNS = [f'97884{n:08d}' for n in range(1, 200)]


def isbn13(base):
    """ISBN-13 válido (con su dígito de control) a partir de 12 cifras."""
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base[:12]))
    return base[:12] + str((10 - total % 10) % 10)


LIBROS = [isbn13(i) for i in ISBNS]


class Web:
    """todostuslibros de mentira: cada listado tiene 3 páginas de 5 tarjetas; la ficha devuelve su fecha."""

    def __init__(self):
        self.peticiones = []
        self.fechas = {}
        trozos = [LIBROS[i:i + 5] for i in range(0, 60, 5)]
        self.paginas = {}
        n = 0
        for categoria in ('ficcion_3', 'infantil-y-juvenil_6'):
            for modo, orden in catalogo_amazon.TTL_LISTINGS:
                for pagina in (1, 2, 3):
                    isbns = trozos[n % len(trozos)]
                    n += 1
                    self.paginas[catalogo_amazon.ttl_listing_url(categoria, modo, orden, pagina)] = isbns
                    paso = pagina * 3 if orden == 'asc' else -pagina * 3
                    for k, isbn in enumerate(isbns):
                        self.fechas.setdefault(isbn, f'2026-12-{max(1, min(28, 24 + paso + k)):02d}'
                                               if -21 <= paso <= 3 else f'2027-0{min(9, pagina)}-1{k}')

    def get(self, url):
        self.peticiones.append(url)
        if url in self.paginas:
            return ''.join(f'<a data-gtm-isbn="{i}" href="https://www.todostuslibros.com/libros/x_{i}">x</a>'
                           for i in self.paginas[url])
        if '/libros/' in url:
            return 'FECHA:' + self.fechas[url.rsplit('_', 1)[-1]]
        return ''


def leer_fecha(documento):
    return documento[len('FECHA:'):] if documento.startswith('FECHA:') else None


class ListadosPorFecha(unittest.TestCase):
    def correr(self, conocidas):
        web = Web()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(catalogo_amazon, 'WORK', Path(tmp)), \
                patch.object(catalogo_amazon, 'TTL_CATEGORIES', ('ficcion_3', 'infantil-y-juvenil_6')), \
                patch.object(reading_ttl_source, 'ttl_publication_date', leer_fecha), \
                patch.object(catalogo_amazon.time, 'sleep', lambda s: None):
            informe = catalogo_amazon.semillas_fechas(web.get, DIA, known=set(LIBROS[50:55]), max_requests=500,
                                                      ahead=183, back=60, pause=1.0,
                                                      conocidas=conocidas(web) if conocidas else None)
            cola = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))['cola']
        return informe, cola, web.peticiones

    def test_misma_cola_con_menos_peticiones(self):
        antes, cola_antes, pedidas_antes = self.correr(None)
        # Lo que ya está en casa: la mitad de las fechas (catálogo o listados de Amazon), con la fecha de la ficha.
        despues, cola_despues, pedidas_despues = self.correr(
            lambda web: {i: f for n, (i, f) in enumerate(sorted(web.fechas.items())) if n % 2 == 0})
        self.assertEqual(cola_despues, cola_antes, 'la cola de semillas (de la que salen las altas) no cambia')
        self.assertGreater(len(cola_antes), 0)
        self.assertLess(len(pedidas_despues), len(pedidas_antes))
        self.assertEqual(len(pedidas_antes) - len(pedidas_despues), despues['fechas_de_casa'])
        self.assertTrue(all('/libros/' not in u or u.rsplit('_', 1)[-1] not in
                            {i for n, i in enumerate(sorted(Web().fechas)) if n % 2 == 0} for u in pedidas_despues))
        self.assertEqual(antes['paginas'], despues['paginas'])

    def test_fechas_conocidas_del_catalogo_y_de_los_listados(self):
        fechas = catalogo_amazon.fechas_conocidas(
            [{'isbn13': '9788400000001', 'fecha_publicacion': '2026-12-01'}, {'isbn13': '9788400000002'},
             {'isbn13': '9788400000003', 'fecha_publicacion': '2026-02-31'}],
            {'9788400000001': {'fecha': '2026-11-30'}, '9788400000004': {'fecha': '2027-01-15'},
             '9788400000005': {'visto': DIA}})
        self.assertEqual(fechas, {'9788400000001': '2026-12-01', '9788400000004': '2027-01-15'})

    def test_la_pausa_cuenta_desde_la_peticion_anterior(self):
        reloj = {'t': 0.0}
        esperas = []

        def get(url):
            reloj['t'] += 0.6  # lo que tarda la respuesta
            return ''

        def dormir(segundos):
            esperas.append(round(segundos, 3))
            reloj['t'] += segundos
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(catalogo_amazon, 'WORK', Path(tmp)), \
                patch.object(catalogo_amazon, 'TTL_CATEGORIES', ('ficcion_3', 'infantil-y-juvenil_6')), \
                patch.object(catalogo_amazon.time, 'monotonic', lambda: reloj['t']), \
                patch.object(catalogo_amazon.time, 'sleep', dormir):
            catalogo_amazon.semillas_fechas(get, DIA, set(), max_requests=10, pause=1.0)
        self.assertEqual(esperas, [0.4] * 3, 'un listado vacío por cada uno de los 4: se espera solo lo que falta')


class RegistroPorFase(unittest.TestCase):
    def test_una_linea_con_segundos_y_peticiones(self):
        salida = io.StringIO()
        with redirect_stdout(salida), patch.object(catalogo_amazon.time, 'monotonic', lambda: 130.0):
            ahora = catalogo_amazon.fase('listados por fecha (todostuslibros)', 10.0,
                                         {'peticiones': 1036, 'paginas': 504, 'otro': 'x'})
        self.assertEqual(ahora, 130.0)
        self.assertEqual(salida.getvalue().strip(),
                         'Altas · listados por fecha (todostuslibros): 120 s (peticiones 1036, paginas 504)')

    def test_cada_fase_de_main_deja_su_linea(self):
        fuente = (ROOT / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def main(argv=None):'):]
        for nombre in ('reintentos', 'listados por fecha', 'sitemap', 'semillas cercanas', 'autores con ficha',
                       'resto de semillas', 'novedades por', 'transformar', 'priorizar', 'aplicar', 'revisar'):
            self.assertIn(f"fase('{nombre}" if nombre != 'novedades por' else "fase(f'novedades por", cuerpo, nombre)


class ContratosAntesDeConstruir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = cargar('check_reading_data_corta', 'scripts/check-reading-data.py')

    def test_antes_de_construir_corren_todos_y_despues_lo_aplazado(self):
        todos = self.check.contracts()
        antes, scripts, _ = self.check.elegidos(['--sin-paginas'])
        self.assertEqual(antes, todos)
        self.assertIsNone(scripts, 'también los contratos en script')
        with tempfile.TemporaryDirectory() as tmp:
            lista = Path(tmp) / 'a.json'
            lista.write_text(json.dumps(['test_x.C.test_a', 'tests/test-y.py']), encoding='utf-8')
            self.assertEqual(self.check.elegidos(['--con-paginas', str(lista)]), (['test_x.C.test_a'], ['test-y.py'], []))


class Montaje(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        cls.refresh = cargar('refresh_carga_corta', 'scripts/refresh-reading-catalogue.py')

    def cuerpo(self, funcion):
        inicio = self.fuente.index(f'def {funcion}(')
        return self.fuente[inicio:self.fuente.index('\ndef ', inicio + 1)]

    def test_contratos_de_datos_antes_de_pintar(self):
        montar = self.cuerpo('assemble')
        self.assertLess(montar.index('contratos_antes_de_construir(quarantined)'),
                        montar.index('quarantined = construir_paginas(quarantined)'))
        self.assertLess(montar.index('drop_orphan_pages()'), montar.index('quarantined = construir_paginas(quarantined)'),
                        'el generador para si quedan páginas de otro catálogo')
        self.assertIn("['--con-paginas', str(APLAZADOS)] if previos and huella_catalogo() == previos else []", montar)

    def test_la_comprobacion_de_lo_generado_va_una_vez_tras_las_vueltas(self):
        montar = self.cuerpo('assemble')
        bucle = montar[montar.index('    while True:'):montar.index('    quarantine_alert(report, quarantined)')]
        self.assertEqual(montar.count('materializar.comprobar(ROOT, assets=False'), 1)
        self.assertNotIn('materializar.comprobar(', bucle.split('\n    try:\n        materializar.comprobar(')[0])
        self.assertIn('materializar.construir(ROOT', bucle)

    def test_ni_el_buscador_ni_un_segundo_pintado(self):
        """28/12: 13 min de buscador por vuelta que nadie leía, y el catálogo pintado dos veces seguidas."""
        self.assertNotIn('build-pagefind-index.py', [b[0] for b in self.refresh.SIN_BUSCADOR])
        self.assertEqual(len(self.refresh.SIN_BUSCADOR), len(self.refresh.materializar.INDEXAN) - 1)
        self.assertEqual(self.refresh.materializar.CREAN_RUTAS[0], ('build-reading-catalogue.py',))
        montar = self.cuerpo('assemble')
        self.assertLess(montar.index('crean = materializar.CREAN_RUTAS[1:]'), montar.index('    while True:'))
        self.assertIn('crean = materializar.CREAN_RUTAS\n', montar[montar.index('    while True:'):],
                      'tras apartar libros sí se vuelve a pintar')

    def test_tras_apartar_primero_solo_lo_que_fallo_y_luego_la_entera(self):
        bucle = self.cuerpo('assemble')
        bucle = bucle[bucle.index('    while True:'):]
        solo = bucle.index("data_contract_failures('--solo', ','.join(repetir)) if repetir else []")
        entera = bucle.index('failures = data_contract_failures(*(')
        self.assertLess(solo, entera, 'si lo que falló ya pasa, corre la pasada entera: ningún contrato se salta')
        self.assertIn("repetir = [f['test'] for f in failures]", bucle)
        self.assertLess(bucle.index("repetir = [f['test'] for f in failures]"), bucle.index('de_codigo(None)'))

    def previa(self, tandas, nombran, biseccion=None, ajenos=()):
        """contratos_antes_de_construir con fallos de mentira: (resultado, lo apartado en cada paso, órdenes a la puerta)."""
        refresh, tandas, aplicados, ordenes = self.refresh, iter(tandas), [], []

        def puerta(*args):
            ordenes.append(args)
            return next(tandas)

        def apartar(root, flagged):
            aplicados.append(dict(flagged))
            return [{'libro': {'id': i}, 'motivo': m} for i, m in flagged.items()]
        with tempfile.TemporaryDirectory() as tmp, patch.object(refresh, 'data_contract_failures', puerta), \
                patch.object(refresh, 'APLAZADOS', Path(tmp) / 'x/a.json'), \
                patch.object(refresh.reading_quarantine, 'split_flagged',
                             lambda f, c: ({i: 'mal' for x in f for i in nombran.get(x['test'], ())},
                                           [x for x in f if x['test'] not in nombran])), \
                patch.object(refresh, 'altas_citadas', lambda *a: {}), \
                patch.object(refresh, 'bisect_unattributed', lambda f, con_paginas: dict(biseccion or {})), \
                patch.object(refresh, 'AJENOS', set(ajenos)), \
                patch.object(refresh.catalogue_store, 'load', lambda p: {}), \
                patch.object(refresh.reading_quarantine, 'apply', apartar), \
                patch.object(refresh, 'huella_catalogo', lambda: 'h1'), redirect_stdout(io.StringIO()):
            return refresh.contratos_antes_de_construir([]), aplicados, ordenes

    def test_aparta_antes_de_construir_lo_que_nombran(self):
        mal = [{'test': 'm.C.t', 'texto': 'x'}]
        (cuarentena, huella), aplicados, ordenes = self.previa([mal, [], []], {'m.C.t': ['isbn-1']})
        self.assertEqual(aplicados, [{'isbn-1': 'mal'}])
        self.assertEqual(([q['libro']['id'] for q in cuarentena], huella), (['isbn-1'], 'h1'))
        # entera; tras apartar, primero lo que falló; y entera otra vez, porque el catálogo cambió
        self.assertEqual([('--solo' in o, '--aplazados' in o) for o in ordenes], [(False, True), (True, False), (False, True)])

    def test_sin_libro_nombrado_se_busca_el_culpable_solo_con_datos(self):
        mal = [{'test': 'm.C.t', 'texto': 'x'}]
        (_, huella), aplicados, _ = self.previa([mal, [], []], {}, biseccion={'isbn-2': 'bisección'})
        self.assertEqual((aplicados, huella), ([{'isbn-2': 'bisección'}], 'h1'))

    def test_si_apartarlo_no_lo_arregla_se_para_ya_y_no_tres_horas_despues(self):
        mal = [{'test': 'm.C.t', 'texto': 'x'}]
        with self.assertRaises(self.refresh.ReglaRota):
            self.previa([mal, mal, mal], {'m.C.t': ['isbn-1']})

    def test_lo_que_ya_fallaba_en_main_no_para_la_carga(self):
        mal = [{'test': 'm.C.t', 'texto': 'x'}]
        (_, huella), aplicados, _ = self.previa([mal, []], {}, ajenos={'m.C.t'})
        self.assertEqual((aplicados, huella), ([], 'h1'))


class RepasosDespuesDePublicar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        cls.refresh = cargar('refresh_repasos_corta', 'scripts/refresh-reading-catalogue.py')

    def test_con_altas_de_hoy_tambien_es_urgente(self):
        carga = self.fuente[self.fuente.index('def refresh('):self.fuente.index('\ndef ', self.fuente.index('def refresh(') + 1)]
        self.assertIn("urgente = bool(report.get('new_books'))", carga)
        self.assertLess(carga.index("urgente = bool(report.get('new_books'))"), carga.index('market_refresh(config'))
        self.assertNotIn("urgente = bool(heredado and heredado['new_books'])", carga)

    def test_lote_recuperado_con_libros_se_publica_sin_repasos(self):
        refresh = self.refresh
        llamadas = []
        with patch.object(refresh, 'fichas_de_autor_y_sello', lambda: llamadas.append('fichas') or []), \
                patch.object(refresh, 'sinopsis_guardadas', lambda: 0), \
                patch.object(refresh, 'altas_de_autor', lambda: llamadas.append('altas')), \
                patch.object(refresh, 'assemble', lambda report, **k: llamadas.append('assemble') or 'ok'):
            refresh.publicar_recuperado({'new_books': ['isbn-1'], 'updated_books': [], 'stats': {}})
            refresh.publicar_recuperado({'new_books': [], 'updated_books': [], 'stats': {}})
        self.assertEqual(llamadas, ['altas', 'assemble', 'fichas', 'assemble'])

    def test_los_autores_del_lote_recuperado_tienen_su_ficha_sin_red(self):
        """52030764875 (27/12): «72 Kilos» llegó con dos libros y sin ficha, y el contrato falló en cada vuelta."""
        refresh = self.refresh
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            ruta = root / 'data/reading-authors.json'
            ruta.write_text(json.dumps({'autores': []}), encoding='utf-8')
            hechas = []

            def altas(payload, raiz, hoy):
                self.assertEqual(raiz, root)
                payload['autores'].append({'nombre': '72 Kilos'})
                return {'altas': 1, 'actualizados': 0}
            with patch.object(refresh, 'ROOT', root), patch.object(refresh.authors_enrich, 'altas', altas), \
                    patch.object(refresh.authors_enrich, 'run', side_effect=AssertionError('sin búsquedas')), \
                    patch.object(refresh.git_estado, 'foto', lambda *a: {}), \
                    patch.object(refresh.git_estado, 'restaurar', lambda *a: hechas.append('deshecho')), \
                    patch.object(refresh.reading_quarantine.build, 'load_author_records', lambda p: hechas.append('validado')), \
                    redirect_stdout(io.StringIO()):
                refresh.altas_de_autor()
                self.assertEqual(hechas, ['validado'])
                self.assertEqual(json.loads(ruta.read_text(encoding='utf-8'))['autores'], [{'nombre': '72 Kilos'}])
                with patch.object(refresh.authors_enrich, 'altas', side_effect=ValueError('roto')):
                    refresh.altas_de_autor()  # no tumba la carga
            self.assertEqual(hechas, ['validado', 'deshecho'])

    def test_las_sinopsis_van_en_el_job_de_autores(self):
        self.assertIn('sinopsis_del_job(config) + fichas_de_autor_y_sello()', self.fuente)
        refresh = self.refresh
        with patch.object(refresh.git_estado, 'foto', lambda *a: {}), \
                patch.object(refresh.git_estado, 'restaurar', lambda *a: None), \
                patch.object(refresh, 'sinopsis_refresh', side_effect=RuntimeError('caída')), redirect_stdout(io.StringIO()):
            (fase, exc), = refresh.sinopsis_del_job({})
        self.assertEqual(fase, 'sinopsis')
        with patch.object(refresh.git_estado, 'foto', lambda *a: {}), \
                patch.object(refresh, 'sinopsis_refresh', lambda config, publish: True):
            self.assertEqual(refresh.sinopsis_del_job({}), [])


if __name__ == '__main__':
    unittest.main()
