"""La publicación de Amazon (reading-amazon-audit.py publish) sobrevive al lector, sale de una en una, valida antes de
abrir la PR y retoma la PR que quedó sin auto-merge (26/12, PR #3148: «Autor sin fuentes» en la construcción, dos
regeneraciones fallidas y la PR huérfana hasta que alguien la miró)."""
import contextlib
import importlib.util
import io
import json
import marshal
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
# El estado local de verdad (AppData) no se toca desde una prueba.
os.environ['AUTOREPAIR_ESTADO_DIR'] = tempfile.mkdtemp(prefix='amazon-publicacion-test-')
import estado_local  # noqa: E402
from cerrojo_build_pesado import pid_vivo  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_robusta', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

# Hace de `reading-amazon-audit.py publish`: apunta su PID y el de su padre y se queda viva un rato.
STUB = textwrap.dedent('''
    import os, pathlib, sys, time
    if sys.argv[-1] == 'publish':
        pathlib.Path(os.environ['STUB_SALIDA']).write_text(f'{os.getpid()} {os.getppid()}')
        time.sleep(90)
''')


def esperar_fichero(ruta, plazo=90):  # con el PC cargado, arrancar dos Python pasó de 25 s (26/12)
    fin = time.time() + plazo
    while time.time() < fin:
        if ruta.exists() and ruta.read_text().strip():
            return ruta.read_text().split()
        time.sleep(0.2)
    return None


def matar(pid):
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM)
    fin = time.time() + 10
    while pid_vivo(pid) and time.time() < fin:  # que suelte el log antes de borrar la carpeta temporal
        time.sleep(0.2)


class PublicacionAparteDelLector(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / 'stub.py').write_text(STUB, encoding='utf-8')
        self.salida = self.tmp / 'salida.txt'
        for parche in (mock.patch.object(audit, '__file__', str(self.tmp / 'stub.py')),
                       mock.patch.object(audit, 'LOCAL', self.tmp / 'local'),
                       mock.patch.dict(os.environ, {'STUB_SALIDA': str(self.salida)})):
            parche.start()
            self.addCleanup(parche.stop)

    def lanzada(self):
        datos = esperar_fichero(self.salida)
        self.assertIsNotNone(datos, 'la publicación no arrancó')
        pid, padre = map(int, datos)
        self.addCleanup(matar, pid)
        return pid, padre

    def test_la_publicacion_no_es_hija_del_lector(self):
        # Con Popen directo la publicación era hija del lector: `taskkill /T` del lector (amazon-edge-limpiar.ps1) la mataba.
        audit.start_publish()
        pid, padre = self.lanzada()
        self.assertNotEqual(padre, os.getpid())
        self.assertTrue(pid_vivo(pid))

    @unittest.skipUnless(os.name == 'nt', 'taskkill /T es de Windows (amazon-edge-limpiar.ps1)')
    def test_sobrevive_a_que_se_cierre_el_arbol_del_lector(self):
        lector = subprocess.Popen([sys.executable, '-c', textwrap.dedent(f'''
            import importlib.util, time
            from pathlib import Path
            spec = importlib.util.spec_from_file_location('a', {str(ROOT / 'scripts/reading-amazon-audit.py')!r})
            audit = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(audit)
            audit.__file__ = {str(self.tmp / 'stub.py')!r}
            audit.LOCAL = Path({str(self.tmp / 'local')!r})
            audit.start_publish()
            time.sleep(90)
        ''')], cwd=ROOT)
        self.addCleanup(matar, lector.pid)
        pid, _ = self.lanzada()
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(lector.pid)], capture_output=True, check=False)
        lector.wait(30)
        time.sleep(1)
        self.assertTrue(pid_vivo(pid), 'la publicación murió con el lector')

    def test_no_se_lanza_otra_con_una_en_marcha(self):
        (self.tmp / 'local').mkdir()
        (self.tmp / 'local/publish.lock').write_text(json.dumps({'pid': os.getpid(), 'desde': time.time()}))
        self.assertFalse(audit.start_publish())
        datos = esperar_fichero(self.salida, plazo=4)
        if datos:
            matar(int(datos[0]))
        self.assertIsNone(datos, 'se lanzó una segunda publicación')


class UnaPublicacionALaVez(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.local = Path(tmp.name)
        self.cerrojo = self.local / 'publish.lock'
        for parche in (mock.patch.object(audit, 'LOCAL', self.local),
                       mock.patch.object(estado_local, 'vigilado', side_effect=lambda *a, **k: contextlib.nullcontext({}))):
            parche.start()
            self.addCleanup(parche.stop)

    def test_otra_publicacion_viva_para_esta(self):
        self.cerrojo.write_text(json.dumps({'pid': os.getpid(), 'desde': time.time()}))
        with mock.patch.object(audit, 'publish') as publish, contextlib.redirect_stdout(io.StringIO()) as out:
            audit.main(['publish'])
        publish.assert_not_called()
        self.assertIn('en marcha', out.getvalue())
        self.assertTrue(self.cerrojo.exists(), 'no se toca el cerrojo de la otra')

    def test_cerrojo_de_una_publicacion_muerta_no_bloquea(self):
        muerto = subprocess.Popen([sys.executable, '-c', 'pass'])
        muerto.wait()
        self.cerrojo.write_text(json.dumps({'pid': muerto.pid, 'desde': time.time() - 60}))
        dentro = []
        with mock.patch.object(audit, 'publish', side_effect=lambda: dentro.append(json.loads(self.cerrojo.read_text()))):
            audit.main(['publish'])
        self.assertEqual([d['pid'] for d in dentro], [os.getpid()])
        self.assertFalse(self.cerrojo.exists(), 'al terminar se suelta')

    def test_se_suelta_aunque_la_publicacion_falle(self):
        with mock.patch.object(audit, 'publish', side_effect=RuntimeError('regeneración fallida')), \
                self.assertRaises(RuntimeError):
            audit.main(['publish'])
        self.assertFalse(self.cerrojo.exists())

    def test_pid_reutilizado_por_otro_proceso_no_bloquea(self):
        nacido = audit._creado(os.getpid())
        if nacido is None:
            self.skipTest('sin hora de creación de procesos en esta plataforma')
        # El cerrojo es de antes de que naciera el proceso que hoy tiene ese PID: era de otra publicación.
        self.cerrojo.write_text(json.dumps({'pid': os.getpid(), 'desde': nacido - 120}))
        self.assertIsNone(audit.dueno_publicacion())
        self.cerrojo.write_text(json.dumps({'pid': os.getpid(), 'desde': time.time() - audit.TECHO_PUBLICACION_S - 1}))
        self.assertIsNone(audit.dueno_publicacion())


def autor(slug, **cambios):
    return {'slug': slug, 'nombre': slug.replace('-', ' ').title(), 'tipo': 'bibliografico',
            'descripcion': 'Ficha bibliográfica de prueba con sus libros publicados en el catálogo de lectura.',
            'fuentes': [{'titulo': 'Catálogo', 'url': 'https://example.org/' + slug}],
            'fecha_verificacion': '2026-12-20', **cambios}


def autores(*lista):
    return {'schema_version': 1, 'autores': list(lista)}


class AutoresValidadosAntesDeLaPR(unittest.TestCase):
    def test_aparta_el_autor_nuevo_que_falla_y_publica_el_resto(self):
        main = autores(autor('ana-perez'))
        nuevo = autores(autor('ana-perez'), autor('sin-fuentes', fuentes=[]), autor('luis-gil'))
        limpio, avisos = audit.autores_validados(nuevo, main)
        self.assertEqual([a['slug'] for a in limpio['autores']], ['ana-perez', 'luis-gil'])
        self.assertEqual(len(avisos), 1)
        self.assertIn('sin-fuentes', avisos[0])
        self.assertIn('Autor sin fuentes', avisos[0])

    def test_el_autor_ya_publicado_vuelve_a_su_version_de_main(self):
        main = autores(autor('ana-perez'), autor('luis-gil'))
        nuevo = autores(autor('ana-perez', descripcion='corta'), autor('luis-gil', amazon_autor_id='B000ABCDEF'))
        limpio, avisos = audit.autores_validados(nuevo, main)
        self.assertEqual(limpio['autores'], [main['autores'][0], nuevo['autores'][1]])
        self.assertIn('versión de main', avisos[0])

    def test_un_duplicado_nuevo_sale_y_el_publicado_queda(self):
        main = autores(autor('ana-perez'))
        nuevo = autores(autor('ana-perez'), autor('ana-perez-2', nombre='Ana Perez'))
        limpio, avisos = audit.autores_validados(nuevo, main)
        self.assertEqual(limpio['autores'], main['autores'])
        self.assertEqual(len(avisos), 1)

    def test_todo_valido_no_cambia_nada(self):
        nuevo = autores(autor('ana-perez'), autor('luis-gil'))
        self.assertEqual(audit.autores_validados(nuevo, autores(autor('ana-perez'))), (nuevo, []))

    def test_fichero_roto_entero_para_la_publicacion(self):
        with self.assertRaises(ValueError):
            audit.autores_validados({'schema_version': 2, 'autores': []}, autores())


class CatalogoValidadoAntesDeLaPR(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import reading_catalogue_store as store
        data = store.load(ROOT / 'data/reading-catalogue.json')
        libros = [b for b in data['libros'] if b.get('estado') == 'publicado'][:40]
        ids = {b['id'] for b in libros}
        cls.main = {**data, 'libros': libros, 'libro_categorias': [r for r in data['libro_categorias'] if r['libro_id'] in ids]}
        audit.reading_quarantine_build().validate(cls.main, ROOT)  # la muestra ya normalizada, como en la cuarentena

    def test_el_libro_que_falla_vuelve_a_main_y_el_resto_sale(self):
        main = marshal.loads(marshal.dumps(self.main))
        nuevo = marshal.loads(marshal.dumps(self.main))
        nuevo['libros'][3]['autores'] = []
        nuevo['libros'][5]['fecha_actualizacion'] = '2026-12-26'
        limpio, avisos = audit.catalogo_validado(nuevo, main, ROOT)
        por_id = {b['id']: b for b in limpio['libros']}
        self.assertEqual(por_id[main['libros'][3]['id']], main['libros'][3])
        self.assertEqual(por_id[main['libros'][5]['id']]['fecha_actualizacion'], '2026-12-26')
        self.assertEqual(len(avisos), 1)
        self.assertIn(main['libros'][3]['id'], avisos[0])

    def test_una_sinopsis_rota_no_llega_a_la_pr(self):
        """26/12: cinco sinopsis con la codificación rota salieron a main en #3148 y sus contratos quedaron en rojo."""
        main = marshal.loads(marshal.dumps(self.main))
        nuevo = marshal.loads(marshal.dumps(self.main))
        n = next(i for i, b in enumerate(main['libros']) if b.get('sinopsis_completa'))
        nuevo['libros'][n]['sinopsis_completa'] += ' Una mujer vuelve a su pueblo. Bront\ufffd no la espera.'
        limpio, avisos = audit.catalogo_validado(nuevo, main, ROOT)
        self.assertEqual(limpio['libros'][n], main['libros'][n])
        self.assertIn('mojibake en sinopsis_completa', avisos[0])
        # Si ya estaba así en main, la publicación no lo arregla ni lo empeora: el resto de lo leído sale.
        main['libros'][n]['sinopsis_completa'] = nuevo['libros'][n]['sinopsis_completa']
        nuevo['libros'][n]['fecha_actualizacion'] = '2026-12-26'
        self.assertEqual(audit.catalogo_validado(nuevo, main, ROOT)[1], [])

    def test_sin_fallos_no_hay_avisos(self):
        self.assertEqual(audit.catalogo_validado(marshal.loads(marshal.dumps(self.main)), self.main, ROOT)[1], [])


STATS = dict.fromkeys(['formats_added', 'covers_replaced', 'synopses_added', 'ages_added', 'pvps_added'], 1)
HUERFANA = 'automation/reading-catalogue-amazon-2026-12-25-235125'


class PublicacionDeAmazon(unittest.TestCase):
    """publish() de punta a punta con gh, git y Actions simulados."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tree = Path(tmp.name) / 'arbol'
        (self.tree / 'data').mkdir(parents=True)
        self.authors = self.tree / 'data/reading-authors.json'
        self.authors.write_text(json.dumps(autores(autor('ana-perez'))), encoding='utf-8')
        self.abiertas = []
        self.llamadas = []
        self.regeneradas = []
        self.regenerar = lambda gh, pr, **k: self.regeneradas.append(pr)

        def gh(*a):
            self.llamadas.append(a)
            if a[:2] == ('pr', 'create'):
                return 'https://github.com/o/r/pull/77'
            if a[:2] == ('pr', 'list'):
                return json.dumps(self.abiertas)
            if a[:2] == ('pr', 'close'):
                self.abiertas = [pr for pr in self.abiertas if str(pr['number']) != a[2]]
            return '[]'
        self.gh = gh
        self.publisher = mock.Mock()
        self.publisher.publication.gh = gh
        self.publisher.allowed_path.return_value = True
        self.publisher.clean_main_tree.return_value = self.tree

    def aplicar(self, tree, *a, **k):
        # La publicación da de alta un autor sin fuentes (25/12, #3148) junto a otro bueno.
        self.authors.write_text(json.dumps(autores(autor('ana-perez'), autor('sin-fuentes', fuentes=[]), autor('luis-gil'))),
                                encoding='utf-8')
        return dict(STATS)

    def publicar(self):
        textos = mock.Mock(numero_pr=lambda url: int(url.rsplit('/', 1)[1]),
                           regenerar_en_actions=lambda gh, pr, **k: self.regenerar(gh, pr, **k))
        modules = {'publish_reading_refresh': self.publisher, 'reading_texts': textos}
        self.apply = mock.Mock(side_effect=self.aplicar)
        with tempfile.TemporaryDirectory() as local, \
                mock.patch.object(audit, 'LOCAL', Path(local)), \
                mock.patch.object(audit, 'esperar_a_la_carga'), \
                mock.patch.object(audit, 'read_json', side_effect=lambda p, d=None: {'x': {}} if p == audit.RECORD else {} if p == audit.RECORD_PLANO else json.loads(Path(p).read_text(encoding='utf-8')) if Path(p).name == 'reading-authors.json' else {'amazon_partner_tag': 't'}), \
                mock.patch.object(audit.amazon_listados_aplicar, 'filas_locales', return_value={}), \
                mock.patch.object(audit.amazon_listados_aplicar, 'arbol_local', return_value={}), \
                mock.patch.object(audit, 'load_module', side_effect=lambda name, rel: modules[name]), \
                mock.patch.object(audit, 'apply_records', self.apply), \
                mock.patch.object(audit.catalogue_store, 'load', return_value={'libros': []}), \
                mock.patch.object(audit.catalogue_store, 'save'), \
                mock.patch.object(audit, 'catalogo_validado', side_effect=lambda data, previo, raiz: (data, []), create=True), \
                mock.patch.object(audit.git_estado, 'rutas', return_value=['data/reading-authors.json']), \
                mock.patch.object(audit.git_estado, 'preparar'), \
                mock.patch.object(audit.push_rama, 'empujar'), \
                mock.patch.object(audit, 'git'), \
                mock.patch.object(audit.subprocess, 'run'), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            resultado = audit.publish()
            self.cuerpo = (Path(local) / 'pr-body.md').read_text(encoding='utf-8') if (Path(local) / 'pr-body.md').exists() else ''
        self.salida = out.getvalue()
        return resultado

    def ordenes(self, *inicio):
        return [a for a in self.llamadas if a[:len(inicio)] == inicio]

    def test_el_autor_que_no_pasa_el_validador_se_aparta_y_el_resto_se_publica(self):
        self.assertTrue(self.publicar())
        self.assertEqual([a['slug'] for a in json.loads(self.authors.read_text(encoding='utf-8'))['autores']],
                         ['ana-perez', 'luis-gil'])
        self.assertIn('sin-fuentes', self.salida)
        self.assertIn('Autor sin fuentes', self.cuerpo)
        self.assertEqual(len(self.ordenes('pr', 'create')), 1)
        self.assertEqual(self.regeneradas, [77])

    def test_la_pr_huerfana_sin_auto_merge_se_retoma_en_vez_de_abrir_otra(self):
        self.abiertas = [{'number': 3148, 'headRefName': HUERFANA, 'autoMergeRequest': None}]
        self.assertTrue(self.publicar())
        self.assertEqual(self.regeneradas, [3148])
        self.publisher.run.assert_called_once_with(HUERFANA)
        self.assertEqual(self.ordenes('pr', 'create'), [])
        self.assertEqual(self.ordenes('pr', 'close'), [])
        self.apply.assert_not_called()

    def test_si_la_huerfana_no_se_puede_retomar_se_cierra_y_sale_una_nueva_validada(self):
        self.abiertas = [{'number': 3148, 'headRefName': HUERFANA, 'autoMergeRequest': None}]

        def regenerar(gh, pr, **k):
            self.regeneradas.append(pr)
            if pr == 3148:
                raise RuntimeError('La regeneración de la PR #3148 falló dos veces')
        self.regenerar = regenerar
        self.assertTrue(self.publicar())
        self.assertEqual(self.regeneradas, [3148, 77])
        self.assertEqual([a[2] for a in self.ordenes('pr', 'close')], ['3148'])
        self.assertEqual(len(self.ordenes('pr', 'create')), 1)
        self.assertNotIn('sin-fuentes', self.authors.read_text(encoding='utf-8'))

    def test_la_huerfana_que_espera_a_la_carga_no_se_cierra(self):
        self.abiertas = [{'number': 3148, 'headRefName': HUERFANA, 'autoMergeRequest': None}]
        self.publisher.run.side_effect = type('PrAbierta', (TimeoutError,), {})('la carga sigue en marcha')
        self.assertTrue(self.publicar())
        self.assertEqual(self.ordenes('pr', 'close'), [])
        self.assertEqual(self.ordenes('pr', 'create'), [])

    def test_una_publicacion_que_espera_a_la_carga_queda_aplazada_no_fallida(self):
        aplazada = mock.Mock(side_effect=type('PrAbierta', (TimeoutError,), {})('la carga sigue en marcha'))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(audit.publicar_con_reintentos(aplazada))
        aplazada.assert_called_once_with()

    def test_una_pr_con_auto_merge_no_se_retoma(self):
        self.abiertas = [{'number': 3200, 'headRefName': HUERFANA, 'autoMergeRequest': {'mergeMethod': 'SQUASH'}}]
        self.assertTrue(self.publicar())
        self.assertEqual(self.regeneradas, [77])


if __name__ == '__main__':
    unittest.main()
