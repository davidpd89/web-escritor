"""Un fallo de contrato que no nombra libros se atribuye por bisección a los libros de la carga que lo provocan.

28/11: seis tests de código de test_reading_texts tomaban el primer libro del catálogo real como ejemplo; el lote
de 992 libros salió rojo en la QA de la PR dos veces sin que ningún fallo nombrara un id. Aquí: la búsqueda
encuentra uno o varios culpables con pocas sondas, no aparta nada si el fallo no depende de los datos de esta noche
(código), respeta el plazo del job, y assemble() aparta lo hallado en vez de parar (datos) o deja la decisión a la
PR (código).
"""
import contextlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import biseccion_carga as bis  # noqa: E402
import catalogo_amazon

spec = importlib.util.spec_from_file_location('refresh_reading_catalogue_bis', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


def libro(i, **kw):
    return {'id': i, 'titulo': i, **kw}


class BusquedaTest(unittest.TestCase):
    def test_encuentra_el_culpable_con_log2_sondas(self):
        cands = [f'b{i}' for i in range(1000)]
        sondas = []

        def falla(quitar):
            sondas.append(len(quitar))
            return 'b637' not in quitar
        self.assertEqual(bis.culpables(cands, falla), ['b637'])
        self.assertLessEqual(len(sondas), 14)  # reproducir + 1 + log2(1000) + confirmar dos veces

    def test_varios_culpables_se_encuentran_todos(self):
        cands = [f'b{i}' for i in range(64)]
        self.assertEqual(sorted(bis.culpables(cands, lambda q: not {'b3', 'b40'} <= set(q))), ['b3', 'b40'])
        # cualquiera de los dos basta para que falle: también ambos
        self.assertEqual(sorted(bis.culpables(cands, lambda q: bool({'b5', 'b9'} - set(q)))), ['b5', 'b9'])

    def test_si_ni_sin_la_carga_pasa_no_es_un_dato(self):
        self.assertIsNone(bis.culpables(['a', 'b'], lambda q: True))
        self.assertIsNone(bis.culpables([], lambda q: True))

    def test_un_fallo_inestable_no_aparta_nada(self):
        respuestas = iter([True, False, True, True, True])  # pasa al quitar todo y luego nunca: no monótono
        self.assertIsNone(bis.culpables(['a', 'b', 'c', 'd'], lambda q: next(respuestas, True)))

    def test_si_el_fallo_no_se_reproduce_no_se_busca(self):
        sondas = []
        self.assertIsNone(bis.culpables(['a', 'b'], lambda q: sondas.append(q) or False))
        self.assertEqual(sondas, [[]])

    def test_un_arreglo_que_no_aguanta_la_segunda_comprobacion_no_aparta(self):
        vistas = {}

        def falla(q):
            k = tuple(q)
            vistas[k] = vistas.get(k, 0) + 1
            return 'b' not in q or vistas[k] > 1  # quitar b arregla solo la primera vez
        self.assertIsNone(bis.culpables(['a', 'b'], falla))

    def test_el_plazo_corta_la_busqueda(self):
        reloj = iter(range(100))
        with self.assertRaises(bis.SinTiempo):
            bis.culpables([f'b{i}' for i in range(100)], lambda q: 'b99' not in q, hasta=3, reloj=lambda: next(reloj))

    def test_el_plazo_cubre_tambien_la_primera_sonda_y_las_confirmaciones(self):
        sondas = []
        with self.assertRaises(bis.SinTiempo):
            bis.culpables(['a'], lambda q: sondas.append(q) or True, hasta=0, reloj=lambda: 0)
        self.assertEqual(sondas, [])
        reloj = iter([0, 0, 0, 5])  # reproducir, sonda con a retirado (un solo candidato) -> confirmar ya sin plazo
        with self.assertRaises(bis.SinTiempo):
            bis.culpables(['a'], lambda q: 'a' not in q, hasta=3, reloj=lambda: next(reloj))

    def test_candidatos_son_altas_y_cambiados_en_orden_y_retirar_vuelve_a_lo_publicado(self):
        pub = {'libros': [libro('a'), libro('b')], 'libro_categorias': [{'libro_id': 'b', 'categoria_id': 'x'}]}
        data = {'libros': [libro('n1'), libro('a'), libro('b', titulo='cambiado'), libro('n2')],
                'libro_categorias': [{'libro_id': 'b', 'categoria_id': 'y'}, {'libro_id': 'n1', 'categoria_id': 'x'}]}
        self.assertEqual(bis.candidatos(data, pub), ['n1', 'b', 'n2'])
        solo_generos = {'libros': [libro('a'), libro('b')], 'libro_categorias': [{'libro_id': 'b', 'categoria_id': 'y'}]}
        self.assertEqual(bis.candidatos(solo_generos, pub), ['b'])
        out = bis.retirar(data, pub, ['n1', 'b'])
        self.assertEqual(out['libros'], [libro('a'), libro('b'), libro('n2')])
        self.assertEqual(out['libro_categorias'], [{'libro_id': 'b', 'categoria_id': 'x'}])
        self.assertEqual(len(data['libros']), 4)  # no muta la entrada

    def test_ids_que_sabe_repetir_la_puerta(self):
        self.assertEqual(bis.ids_solo([{'test': 'm.C.test_a (libro=1)'}, {'test': 'm.C.test_a (libro=2)'},
                                       {'test': 'unittest.loader._FailedTest.test_mod'}, {'test': 'tests/test-x.py'}]),
                         ['m.C.test_a', 'test_mod', 'tests/test-x.py'])


class SondaSobreElCatalogoTest(unittest.TestCase):
    def test_cada_sonda_deja_el_catalogo_como_estaba(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / refresh.reading_quarantine.CATALOGUE
            path.parent.mkdir(parents=True)
            data = {'libros': [libro('a'), libro('n1'), libro('n2')], 'libro_categorias': []}
            path.write_text(json.dumps(data), encoding='utf-8')
            original = path.read_bytes()
            vistos = []

            def puerta(*args):
                vistos.append(args)
                ids = {b['id'] for b in json.loads(path.read_text(encoding='utf-8'))['libros']}
                return [{'test': 'm.C.test_x', 'texto': 'Best Seller'}] if 'n2' in ids else []
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta), \
                    patch.object(refresh.reading_quarantine, 'committed', lambda r: {'libros': [libro('a')], 'libro_categorias': []}):
                found = refresh.bisect_unattributed([{'test': 'm.C.test_x (p=1)', 'texto': 'Best Seller'}])
            self.assertEqual(list(found), ['n2'])
            self.assertIn('bisección', found['n2'])
            self.assertEqual(path.read_bytes(), original)
            self.assertTrue(all(a == ('--solo', 'm.C.test_x') for a in vistos))

    def test_con_el_catalogo_troceado_sondea_y_lo_deja_como_estaba(self):
        """#1702: sin data/reading-catalogue.json (catálogo en trozos) la bisección caía con FileNotFoundError
        (ensayo del 05/12). Lee y escribe por el almacén y restaura cada trozo."""
        store = refresh.catalogue_store
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / refresh.reading_quarantine.CATALOGUE
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': [libro('a'), libro('n1'), libro('n2')], 'libro_categorias': []}), encoding='utf-8')
            store.convert(path)
            foto = store.snapshot(path)
            self.assertFalse(path.is_file())

            def puerta(*_):
                ids = {b['id'] for b in store.load(path)['libros']}
                return [{'test': 'm.C.test_x', 'texto': 'x'}] if 'n2' in ids else []
            committed = lambda r: {'libros': [libro('a')], 'libro_categorias': []}  # noqa: E731
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta):
                with patch.object(refresh.reading_quarantine, 'committed', committed):
                    found = refresh.bisect_unattributed([{'test': 'm.C.test_x', 'texto': 'x'}])
            self.assertEqual(list(found), ['n2'])
            self.assertEqual(store.snapshot(path), foto)

    def test_una_sonda_que_no_se_puede_evaluar_abandona_sin_apartar(self):
        for puerta in (lambda *a: (_ for _ in ()).throw(RuntimeError('sin fallos.json')),
                       lambda *a: [{'test': 'm', 'tipo': 'tiempo', 'texto': 'cualquier texto'}]):
            with self.subTest(puerta=puerta), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / refresh.reading_quarantine.CATALOGUE
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({'libros': [libro('n1'), libro('n2')], 'libro_categorias': []}), encoding='utf-8')
                original = path.read_bytes()
                with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta),                         patch.object(refresh.reading_quarantine, 'committed', lambda r: {'libros': [], 'libro_categorias': []}):
                    self.assertEqual(refresh.bisect_unattributed([{'test': 'm.C.test_x', 'texto': 'x'}]), {})
                self.assertEqual(path.read_bytes(), original)


class SondaConPaginasTest(unittest.TestCase):
    """Codex P1 en #1634: un contrato que lee las páginas generadas no pasa retirando el libro solo del catálogo."""

    def git(self, root, *args):
        subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)

    def test_contrato_de_pagina_nombra_al_culpable_y_todo_vuelve_a_como_estaba(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cat = root / refresh.reading_quarantine.CATALOGUE
            cat.parent.mkdir(parents=True)

            def pagina(i):
                return root / 'recomendaciones' / 'libros' / i / 'index.html'

            def reconstruir():  # builder falso: una página por libro del catálogo
                for b in json.loads(cat.read_text(encoding='utf-8'))['libros']:
                    pagina(b['id']).parent.mkdir(parents=True, exist_ok=True)
                    pagina(b['id']).write_text('og ' + b['id'], encoding='utf-8')
            cat.write_text(json.dumps({'libros': [libro('a')], 'libro_categorias': []}), encoding='utf-8')
            reconstruir()
            self.git(root, 'init', '-q')
            self.git(root, 'add', '-A')
            self.git(root, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'base')
            cat.write_text(json.dumps({'libros': [libro('a'), libro('n1'), libro('n2')], 'libro_categorias': []}),
                           encoding='utf-8')
            reconstruir()
            self.git(root, 'add', '-N', 'recomendaciones/libros/n1/index.html')  # una registrada, otra suelta
            antes = {i: pagina(i).read_bytes() for i in ('a', 'n1', 'n2')}
            original = cat.read_bytes()
            vistos = []

            fantasmas = []

            def puerta(*args):  # lee las páginas, no el catálogo
                vistos.append(pagina('n2').exists())
                # build-site-shell lee cada HTML de `git ls-files`: una retirada que siga en el índice lo tumba.
                indice = subprocess.run(['git', 'ls-files', '-z', '*.html'], cwd=root, capture_output=True,
                                        text=True, check=True).stdout.split('\0')
                fantasmas.extend(r for r in indice if r and not (root / r).exists())
                return [{'test': 'm.Og.test_x', 'texto': 'og:type distinto'}] if pagina('n2').exists() else []
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta),                     patch.object(refresh.reading_quarantine, 'committed',
                                 lambda r: {'libros': [libro('a')], 'libro_categorias': []}):
                found = refresh.bisect_unattributed([{'test': 'm.Og.test_x', 'texto': 'og:type distinto'}],
                                                    reconstruir=reconstruir)
            self.assertEqual(list(found), ['n2'])
            self.assertIn(False, vistos)  # alguna sonda vio la página retirada
            self.assertEqual(fantasmas, [])  # ninguna sonda dejó en el índice una página retirada (Codex P1)
            self.assertEqual(cat.read_bytes(), original)
            self.assertEqual({i: pagina(i).read_bytes() for i in ('a', 'n1', 'n2')}, antes)
            estado = subprocess.run(['git', 'status', '--porcelain'], cwd=root, capture_output=True, text=True).stdout
            self.assertIn(' A recomendaciones/libros/n1/index.html', estado)  # sigue registrada con -N
            self.assertNotIn(' D ', estado)

    def test_con_las_paginas_ignoradas_por_git_se_prueba_que_el_contrato_ya_fallaba_en_main(self):
        # 25/12: lo generado está en .gitignore y el builder no admite páginas de libros que ya no están en los datos.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cat = root / refresh.reading_quarantine.CATALOGUE
            cat.parent.mkdir(parents=True)
            fichas = root / 'recomendaciones' / 'libros'

            def reconstruir():
                ids = {b['id'] for b in json.loads(cat.read_text(encoding='utf-8'))['libros']}
                if {p.parent.name for p in fichas.glob('*/index.html')} - ids:
                    raise subprocess.CalledProcessError(1, 'build-reading-catalogue.py')
                for i in ids:
                    (fichas / i).mkdir(parents=True, exist_ok=True)
                    (fichas / i / 'index.html').write_text('og ' + i, encoding='utf-8')
            cat.write_text(json.dumps({'libros': [libro('a')], 'libro_categorias': []}), encoding='utf-8')
            (root / '.gitignore').write_text('/recomendaciones/**/*.html\n', encoding='utf-8')
            self.git(root, 'init', '-q')
            self.git(root, 'add', '-A')
            self.git(root, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'base')
            cat.write_text(json.dumps({'libros': [libro('a'), libro('n1')], 'libro_categorias': []}), encoding='utf-8')
            reconstruir()
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'AJENOS', set()) as ajenos, \
                    patch.object(refresh, 'data_contract_failures', lambda *a: [{'test': 'm.Og.test_x', 'texto': 'x'}]), \
                    patch.object(refresh.reading_quarantine, 'committed',
                                 lambda r: {'libros': [libro('a')], 'libro_categorias': []}):
                self.assertEqual(refresh.bisect_unattributed([{'test': 'm.Og.test_x', 'texto': 'x'}], reconstruir=reconstruir), {})
                self.assertEqual(ajenos, {'m.Og.test_x'})
            self.assertEqual(sorted(p.parent.name for p in fichas.glob('*/index.html')), ['a', 'n1'])  # todo vuelve

    def test_contrato_de_catalogo_no_reconstruye_paginas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / refresh.reading_quarantine.CATALOGUE
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': [libro('n1'), libro('n2')], 'libro_categorias': []}), encoding='utf-8')
            llamadas = []

            def puerta(*args):
                return [{'test': 'm.C.t', 'texto': 'x'}] if 'n1' in path.read_text(encoding='utf-8') else []
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta),                     patch.object(refresh.reading_quarantine, 'committed', lambda r: {'libros': [], 'libro_categorias': []}):
                found = refresh.bisect_unattributed([{'test': 'm.C.t', 'texto': 'x'}], reconstruir=lambda: llamadas.append(1))
            self.assertEqual(list(found), ['n1'])
            self.assertEqual(llamadas, [])


class ContratosAjenosTest(unittest.TestCase):
    """Un contrato que ya fallaba en main no se atribuye a los libros de la carga."""

    def test_la_lista_de_main_verde_quita_esos_contratos_y_solo_esos(self):
        fallos = [{'test': 'test_reading_card_contract.T.test_a (libro=1)', 'texto': 'x'},
                  {'test': 'tests/test-page-order.py', 'texto': 'x'}, {'test': 'test_reading_formats.T.test_b', 'texto': 'x'}]
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'RUNNER_TEMP': tmp}), \
                patch.object(refresh, 'AJENOS', set()):
            self.assertEqual(refresh.sin_ajenos(fallos), fallos)
            Path(tmp, 'main-rojo.json').write_text(
                json.dumps(['tests/test_reading_card_contract.py', 'tests/test-page-order.py']), encoding='utf-8')
            self.assertEqual(refresh.sin_ajenos(fallos), fallos[2:])
            Path(tmp, 'main-rojo.json').write_text('roto', encoding='utf-8')
            self.assertEqual(refresh.sin_ajenos(fallos), fallos)

    def bisecar(self, puerta):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / refresh.reading_quarantine.CATALOGUE
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'libros': [libro('a'), libro('n1')], 'libro_categorias': []}), encoding='utf-8')
            nada = {'preparar': lambda s: None, 'restaurar': lambda s: None}
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'data_contract_failures', puerta), \
                    patch.object(refresh, 'AJENOS', set()), patch.multiple(refresh.PaginasDeSonda, **nada), \
                    patch.object(refresh.reading_quarantine, 'committed',
                                 lambda r: {'libros': [libro('a')], 'libro_categorias': []}):
                self.assertEqual(refresh.bisect_unattributed([{'test': 'm.C.t', 'texto': 'x'}]), {})
                return set(refresh.AJENOS)

    def test_la_biseccion_apunta_el_que_falla_sin_ningun_libro_de_la_carga(self):
        self.assertEqual(self.bisecar(lambda *a: [{'test': 'm.C.t', 'texto': 'x'}]), {'m.C.t'})

    def test_el_que_no_se_pudo_evaluar_no_se_da_por_ajeno(self):
        self.assertEqual(self.bisecar(lambda *a: [{'test': 'm.C.t', 'tipo': 'tiempo', 'texto': 'x'}]), set())
        self.assertEqual(self.bisecar(lambda *a: []), set())


class FixturesYCargaTest(unittest.TestCase):
    def test_el_fallo_de_un_fixture_se_repite_por_su_clase_o_modulo(self):
        self.assertEqual(bis.ids_solo([{'test': 'setUpClass (test_reading_texts.ReadingTextsTest)'},
                                       {'test': 'setUpModule (test_reading_texts)'}]),
                         ['test_reading_texts.ReadingTextsTest', 'test_reading_texts'])

    def test_un_modulo_que_no_importa_por_codigo_no_cuenta_como_sonda(self):
        # Codex #1634: decide el campo `tipo` que pone la puerta, nunca el texto (que puede citar «ImportError»).
        roto = {'test': 'unittest.loader._FailedTest.test_x', 'tipo': 'no_carga', 'texto': 'x'}
        script = {'test': 'unittest.loader._FailedTest.test_s', 'tipo': 'fallo', 'texto': 'ModuleNotFoundError'}
        colgado = {'test': 'test_c', 'tipo': 'tiempo', 'texto': 'no carga: SystemExit'}
        self.assertEqual(bis.no_cargo([roto, script, colgado, {'test': 'sin_tipo', 'texto': 'no carga: SystemExit: 1'}]),
                         ['unittest.loader._FailedTest.test_x'])
        self.assertEqual(bis.sin_terminar([roto, script, colgado]), ['test_c'])


class AssembleTest(unittest.TestCase):
    def run_assemble(self, datos, codigo, bisect, libros=(), amplia=True):
        """datos/codigo: listas de rondas de fallos de cada pasada; bisect: {id: motivo} o {}."""
        calls = {'codigo': [], 'flagged': [], 'published': []}
        datos, codigo = list(datos), list(codigo)

        def code(only=None):
            calls['codigo'].append(only)
            return codigo.pop(0) if codigo else []

        def apply(root=None, today=None, flagged=None):
            calls['flagged'].append(dict(flagged or {}))
            return [{'libro': {'id': i}, 'motivo': m} for i, m in (flagged or {}).items()]
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as s:
            for owner, name, value in [
                    (catalogo_amazon, 'reparar_local', lambda *a, **k: {}),
                    (refresh.catalogue_store, 'save', lambda *a, **k: None),
                    (refresh, 'ROOT', Path(tmp)), (refresh, 'command', lambda *a: None), (refresh, 'push', lambda *a, **k: None),
                    (refresh, 'bot_identity', lambda: None), (refresh, 'read_json', lambda p: {'rss_enabled': False, 'libros': []}),
                    (refresh.catalogue_store, 'load', lambda p: {'libros': list(libros)}),
                    (refresh, 'quarantine_summary', lambda *a: ''), (refresh, 'quarantine_alert', lambda *a: None),
                    (refresh, 'data_contract_failures', lambda *a: datos.pop(0) if datos else []),
                    (refresh, 'contratos_antes_de_construir', lambda q: (q, None)),  # su pasada: test_carga_mas_corta
                    (refresh, 'code_contract_failures', code), (refresh, 'bisect_unattributed', lambda u: dict(bisect.pop(0) if isinstance(bisect, list) else bisect)),
                    (refresh, 'drop_orphan_pages', lambda q: None), (refresh.reading_quarantine, 'apply', apply),
                    (refresh.materializar, 'construir', lambda *a, **k: None), (refresh.materializar, 'comprobar', lambda *a, **k: None),
                    (refresh.subprocess, 'check_output', lambda *a, **k: ' M data/reading-catalogue.json\n'),
                    (refresh.git_estado, 'rutas', lambda *a, **k: ['data/reading-catalogue.json']),
                    (refresh.git_estado, 'preparar', lambda *a, **k: None), (refresh.publisher, 'allowed_path', lambda p: True),
                    (refresh.publisher, 'run', lambda b: calls['published'].append(b)),
                    (refresh.publisher.publication, 'fresh_branch', lambda *a, **k: 'automation/reading-catalogue-test'),
                    (refresh.publisher.publication, 'gh', lambda *a: None), (refresh, 'drop_checkpoint', lambda b: None),
                    (refresh.cover_store, 'flush', lambda *a, **k: 0)]:  # nunca el almacén real
                s.enter_context(patch.object(owner, name, value))
            refresh.assemble({'new_books': ['n'], 'updated_books': [], 'stats': {}}, changed=True, checkpoint='saved', amplia=amplia)
        return calls

    SIN_LIBRO = [{'test': 'test_reading_texts.T.test_ejemplo', 'texto': 'Best Seller'}]

    def test_un_lote_recien_consultado_deja_la_pasada_amplia_a_la_pr(self):
        """25/12: 21 min por lote que la puerta de la PR repite; solo la corre el lote que vuelve tras un rojo."""
        calls = self.run_assemble([], [self.SIN_LIBRO], {}, amplia=False)
        self.assertEqual(calls['codigo'], [])
        self.assertEqual(len(calls['published']), 1)

    def test_un_test_de_codigo_sin_libro_aparta_el_culpable_y_publica(self):
        calls = self.run_assemble([], [self.SIN_LIBRO], {'isbn-1': 'bisección'})
        self.assertEqual(calls['flagged'][-1], {'isbn-1': 'bisección'})
        # entera, solo lo que falló y, con eso ya verde, entera otra vez (apartar cambia el catálogo)
        self.assertEqual(calls['codigo'], [None, ['test_reading_texts.T.test_ejemplo'], None])
        self.assertEqual(len(calls['published']), 1)

    def test_tras_apartar_la_pasada_amplia_entera_caza_lo_que_destapa_el_cambio(self):
        otro = [{'test': 'test_reading_x.T.test_primero', 'texto': 'otro libro'}]
        calls = self.run_assemble([], [self.SIN_LIBRO, [], otro], [{'isbn-1': 'bisección'}, {'isbn-2': 'bisección'}])
        self.assertEqual(calls['codigo'][:3], [None, ['test_reading_texts.T.test_ejemplo'], None])
        self.assertEqual(len(calls['flagged']), 3)  # inicial, el primero y el que destapó la pasada final
        self.assertEqual(calls['codigo'][-1], None)
        self.assertEqual(len(calls['published']), 1)

    def test_codigo_roto_sin_culpable_no_pierde_el_lote(self):
        calls = self.run_assemble([], [self.SIN_LIBRO], {})
        self.assertEqual(calls['flagged'], [{}])  # solo la cuarentena inicial: nada apartado
        self.assertEqual(len(calls['published']), 1)

    def test_codigo_roto_que_cita_libros_de_ejemplo_no_repite_vueltas_ni_para_la_carga(self):
        """25/12 (run 51782841457): citaba un ISBN de ejemplo y repetía 30 min de contratos por vuelta."""
        libros = [{'id': 'isbn-9791388493003', 'slug': 'magic-1-9791388493003', 'isbn13': '9791388493003'}]
        roto = [{'test': 'test_x.T.test_ejemplo', 'tipo': 'fallo', 'texto': 'falta 9791388493003'}]
        calls = self.run_assemble([], [roto, roto, roto], [], libros=libros)
        # entera; luego lo que falló, lo primero; y la entera otra vez, ya sin contarlo
        self.assertEqual(calls['codigo'], [None, ['test_x.T.test_ejemplo'], None])
        self.assertEqual(len(calls['published']), 1)

    def test_un_contrato_de_datos_sin_libro_se_atribuye_por_biseccion(self):
        calls = self.run_assemble([self.SIN_LIBRO], [], {'isbn-2': 'bisección'})
        self.assertEqual(calls['flagged'][-1], {'isbn-2': 'bisección'})
        self.assertEqual(len(calls['published']), 1)

    # 07/12 (#1926): comprobadores del artefacto (release-readiness) en la pasada amplia; su id es su comando.
    SEO = [{'test': 'scripts/check-seo-meta-quality.py', 'tipo': 'fallo', 'texto': (
        "FAIL — 2 SEO meta quality issue(s):\n"
        "- Duplicate <meta name='description'> across indexable pages: 'Magic...' in "
        "['recomendaciones/libros/magic-1-9791388493003/index.html', 'recomendaciones/libros/magic-2-9791388493010/index.html']\n"
        "- Duplicate <title> across indexable pages: 'Atlas' in ['atlas/a/index.html', 'atlas/b/index.html']")}]

    def test_el_artefacto_que_cita_la_ficha_aparta_sus_libros_y_publica(self):
        libros = [{'id': 'isbn-9791388493003', 'slug': 'magic-1-9791388493003', 'isbn13': '9791388493003'},
                  {'id': 'isbn-9791388493010', 'slug': 'magic-2-9791388493010', 'isbn13': '9791388493010'}]
        calls = self.run_assemble([], [self.SEO], {}, libros=libros)
        self.assertEqual(set(calls['flagged'][-1]), {'isbn-9791388493003', 'isbn-9791388493010'})
        self.assertIn('magic-1', calls['flagged'][-1]['isbn-9791388493003'])
        self.assertEqual(calls['codigo'][1], ['scripts/check-seo-meta-quality.py'])
        self.assertEqual(len(calls['published']), 1)

    def test_el_artefacto_sin_libro_no_se_biseca_ni_para_la_carga(self):
        # bisect = [] vacía: si se llamara a la bisección, pop() fallaría
        calls = self.run_assemble([], [self.SEO], [])
        self.assertEqual(calls['flagged'], [{}])
        self.assertEqual(len(calls['published']), 1)

    def test_un_contrato_que_ya_fallaba_en_main_no_para_la_carga(self):
        # 24/12: cuatro cargas perdidas por contratos rotos en main. La bisección prueba que falla sin los libros.
        with patch.object(refresh, 'AJENOS', {'test_reading_texts.T.test_ejemplo'}):
            calls = self.run_assemble([self.SIN_LIBRO], [], {})
        self.assertEqual(calls['flagged'], [{}])  # ningún libro apartado
        self.assertEqual(len(calls['published']), 1)

    def test_un_contrato_de_datos_sin_libro_ni_culpable_sigue_parando(self):
        with self.assertRaisesRegex(RuntimeError, 'no nombran ningún libro'):
            self.run_assemble([self.SIN_LIBRO], [], {})


if __name__ == '__main__':
    unittest.main()
