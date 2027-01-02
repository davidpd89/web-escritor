import importlib.util
import json
import unittest
import subprocess
import tempfile
from unittest.mock import patch
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    'rebase_regenerando', Path(__file__).resolve().parents[1] / 'scripts' / 'rebase-regenerando.py')
rr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rr)


class ResolverCommitTest(unittest.TestCase):
    def test_onto_con_forma_de_opcion_se_rechaza(self):
        for malo in ('--upload-pack=touch x', '-h', 'no-existe-esta-rama'):
            with self.subTest(malo=malo), self.assertRaises(SystemExit):
                rr.resolver_commit(malo)

    def test_onto_valido_sale_como_sha_completo(self):
        sha = rr.resolver_commit('HEAD')
        self.assertRegex(sha, r'^[0-9a-f]{40,64}$')


class ClasificarTest(unittest.TestCase):
    def test_nuevo_no_generado_no_se_versiona(self):
        cambios, sueltos = rr.clasificar([
            (' M', 'recomendaciones/index.html'),
            (' M', 'data/reading-books.json'),
            ('??', 'pagefind/fragment/nuevo.pf_fragment'),
            ('??', 'reports/performance-budget.json'),
        ])
        self.assertEqual(cambios, ['recomendaciones/index.html', 'data/reading-books.json',
                                   'pagefind/fragment/nuevo.pf_fragment'])
        self.assertEqual(sueltos, ['reports/performance-budget.json'])

    def test_generado(self):
        self.assertTrue(rr.generado('sitemap-libros.xml'))
        self.assertTrue(rr.generado('assets/page-order.generated.js'))
        self.assertFalse(rr.generado('data/reading-books.json'))
        self.assertFalse(rr.generado('scripts/build-sitemap.py'))


class _RepoGit(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        root_patch=patch.object(rr,'ROOT',self.root);root_patch.start();self.addCleanup(root_patch.stop)
        self.git('init','-q','-b','main')
        self.git('config','user.name','test');self.git('config','user.email','test@example.test')
        self.git('config','core.autocrlf','false')
        self.write('pagefind/fragment/old.pf_fragment','base')
        self.write('scripts/source.py','base')
        self.commit('base')
    def git(self,*args):
        return subprocess.run(['git',*args],cwd=self.root,check=True,capture_output=True,text=True).stdout.strip()
    def write(self,name,value):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
    def commit(self,label):
        self.git('add','-A');self.git('commit','-qm',label)


class RealGitConflictsTest(_RepoGit):
    def test_main_deleted_an_old_generated_hash_changed_by_the_branch(self):
        self.git('switch','-qc','feature')
        self.write('pagefind/fragment/old.pf_fragment','feature')
        self.write('data/new.json','{}');self.commit('source addition')
        self.git('switch','-q','main');self.git('rm','-q','pagefind/fragment/old.pf_fragment')
        self.write('pagefind/fragment/new.pf_fragment','main');self.commit('new generated hash')
        self.git('switch','-q','feature');rr.rebasar('main')
        self.assertFalse((self.root/'pagefind/fragment/old.pf_fragment').exists())
        self.assertEqual((self.root/'pagefind/fragment/new.pf_fragment').read_text(),'main')
        self.assertTrue((self.root/'data/new.json').exists())
        self.assertEqual(self.git('status','--porcelain'),'')
    def test_a_stop_without_conflicts_says_why_git_stopped(self):
        """04/12 (#1793): salía «Conflictos que no son generados: ?» y el motivo real de git se perdía."""
        parada = subprocess.CompletedProcess([], 1, 'salida de git', 'motivo de git')
        llamadas = []
        def git(*args, check=True):
            llamadas.append(args)
            return parada if 'rebase' in args and '--abort' not in args else subprocess.CompletedProcess([], 0, '', '')
        with patch.object(rr, 'git', git), patch.object(rr, 'rebase_en_curso', lambda: True),                 patch.object(rr, 'en_conflicto', lambda: []):
            with self.assertRaises(SystemExit) as fin:
                rr.rebasar('main')
        self.assertIn('motivo de git', str(fin.exception.code))
        self.assertIn('salida de git', str(fin.exception.code))
        self.assertIn(('rebase', '--abort'), llamadas)
    def test_real_source_conflict_aborts_without_overwriting_the_branch(self):
        self.git('switch','-qc','feature');self.write('scripts/source.py','feature');self.commit('source feature')
        original=self.git('rev-parse','HEAD')
        self.git('switch','-q','main');self.write('scripts/source.py','main');self.commit('source main')
        self.git('switch','-q','feature')
        with self.assertRaisesRegex(SystemExit,'no son generados'):rr.rebasar('main')
        self.assertEqual(self.git('rev-parse','HEAD'),original)
        self.assertEqual((self.root/'scripts/source.py').read_text(),'feature')
        self.assertEqual(self.git('status','--porcelain'),'')
    def test_catalogue_conflict_is_real_unless_the_branch_declares_it_derived(self):
        cat = 'data/reading-catalogue.json'
        self.write(cat, 'base'); self.commit('catalogue')
        self.git('switch', '-qc', 'feature'); self.write(cat, 'feature'); self.commit('derived catalogue')
        self.git('switch', '-q', 'main'); self.write(cat, 'main'); self.commit('nightly load')
        self.git('switch', '-q', 'feature')
        with self.assertRaisesRegex(SystemExit, 'no son generados'):
            rr.rebasar('main')
        rr.rebasar('main', frozenset({cat}))
        self.assertEqual((self.root / cat).read_text(), 'main')  # se rederiva después sobre la carga de main
        self.assertEqual(self.git('status', '--porcelain'), '')
    def test_branch_already_containing_main_is_not_rebased(self):
        self.git('switch','-qc','feature');self.write('scripts/source.py','feature');self.commit('f')
        self.git('merge','-q','--no-edit','main');antes=self.git('rev-parse','HEAD')
        self.assertEqual(rr.integrar('main'),'nada')
        self.assertEqual(self.git('rev-parse','HEAD'),antes)
    def test_branch_with_resolved_merge_is_merged_not_flattened(self):
        """06/12 (#1873): el rebase aplanaba el «Merge origin/main» y volvía a chocar en lo ya resuelto."""
        self.git('switch','-qc','feature');self.write('scripts/source.py','feature');self.commit('source feature')
        self.git('switch','-q','main');self.write('scripts/source.py','main');self.commit('source main')
        self.git('switch','-q','feature')
        subprocess.run(['git','merge','-q','main'],cwd=self.root,capture_output=True)
        self.write('scripts/source.py','resuelto');self.commit('merge main a mano')
        self.write('pagefind/fragment/old.pf_fragment','feature');self.commit('generado en la rama')
        self.git('switch','-q','main');self.write('pagefind/fragment/old.pf_fragment','main');self.commit('generado main')
        self.git('switch','-q','feature')
        self.assertEqual(rr.integrar('main'),'merge')
        self.assertEqual((self.root/'scripts/source.py').read_text(),'resuelto')
        self.assertEqual((self.root/'pagefind/fragment/old.pf_fragment').read_text(),'main')
        self.assertEqual(self.git('status','--porcelain'),'')
        self.assertEqual(self.git('merge-base','--is-ancestor','main','HEAD'),'')
    def test_merge_with_real_source_conflict_aborts(self):
        self.git('switch','-qc','feature');self.write('data/x.json','base');self.commit('x')
        self.git('switch','-q','main');self.write('scripts/other.py','m');self.commit('m1')
        self.git('switch','-q','feature');self.git('merge','-q','--no-edit','main')
        self.write('scripts/source.py','feature');self.commit('source feature')
        self.git('switch','-q','main');self.write('scripts/source.py','main');self.commit('source main')
        self.git('switch','-q','feature');antes=self.git('rev-parse','HEAD')
        with self.assertRaisesRegex(SystemExit,'no son generados'):rr.integrar('main')
        self.assertEqual(self.git('rev-parse','HEAD'),antes)
        self.assertEqual(self.git('status','--porcelain'),'')
    def test_many_generated_paths_are_staged_without_windows_argv_limit(self):
        def generated():
            for i in range(400):self.write('pagefind/fragment/'+str(i)+'-'+'x'*75+'.pf_fragment','generated')
        with patch.object(rr,'integrar'),patch.object(rr,'regenerar',side_effect=generated),patch.object(rr.sys,'argv',['rebase-regenerando','--sin-fetch','--onto','main']):
            self.assertEqual(rr.main(),0)
        self.assertEqual(len(self.git('ls-tree','-r','--name-only','HEAD','--','pagefind/fragment').splitlines()),401)




class SoloDatosTest(_RepoGit):
    """26/12: dos publicaciones seguidas chocaban en el mapa del sitio y cada una construía la web entera 25 min."""
    MAPA, REGISTRO = 'mapa-del-sitio/index.html', 'data/content-registry.json'

    def preparar(self, rama, extra=None):
        self.write(self.MAPA, 'base'); self.write(self.REGISTRO, '{}'); self.write('data/reading-texts/a.json', '{}')
        self.commit('datos')
        self.git('switch', '-qc', rama)
        self.write('data/reading-texts/a.json', '{"n": 1}'); self.write('assets/reading-covers/isbn-9788400000000.webp', 'x')
        self.write(self.MAPA, 'rama')
        if extra:
            self.write(extra, 'rama')
        self.commit('publicación')
        self.git('switch', '-q', 'main'); self.write(self.MAPA, 'main'); self.commit('otra publicación')
        self.git('switch', '-q', rama)

    def correr(self):
        with patch.object(rr, 'regenerar') as regenerar, patch.object(rr.materializar, 'versionado', return_value=False), \
             patch.object(rr.sys, 'argv', ['rebase-regenerando', '--sin-fetch', '--onto', 'main']):
            self.assertEqual(rr.main(), 0)
        self.assertEqual(self.git('status', '--porcelain'), '')
        return regenerar.called

    def test_la_rama_del_bot_se_une_a_main_sin_construir_y_no_lleva_el_mapa(self):
        self.preparar('automation/reading-catalogue-textos-2026-12-26-084829')
        self.assertFalse(self.correr())
        self.assertEqual(self.git('diff', '--name-only', 'main', 'HEAD').split(),
                         ['assets/reading-covers/isbn-9788400000000.webp', 'data/reading-texts/a.json'])

    def test_con_codigo_o_en_la_rama_de_una_persona_se_construye(self):
        for rama, extra in (('automation/reading-catalogue-x', 'scripts/build-x.py'), ('fix/datos', None)):
            with self.subTest(rama=rama):
                self.preparar(rama, extra)
                self.assertTrue(self.correr())
                self.git('switch', '-q', 'main')


class SoloVersionesTest(_RepoGit):
    """06/12 (#1844): subir ?v= en miles de páginas chocaba con el atlas que main reescribe; no es conflicto real.

    25/12: el atlas ya es regenerable entero (#3055); el caso sigue valiendo para una página escrita a mano."""
    PAGINA = 'index.html'

    def pagina(self, cuerpo, version):
        return f'<link href="/assets/reading-catalogue.css?v={version}"><main>{cuerpo}</main>\n'

    def preparar(self, cuerpo_rama):
        self.write(self.PAGINA, self.pagina('base', 36)); self.commit('atlas')
        self.git('switch', '-qc', 'feature'); self.write(self.PAGINA, self.pagina(cuerpo_rama, 37))
        self.write('scripts/source.py', 'feature'); self.commit('bump css')
        self.git('switch', '-q', 'main'); self.write(self.PAGINA, self.pagina('main', 36)); self.commit('atlas bot')
        self.git('switch', '-q', 'feature')

    def test_branch_that_only_bumped_versions_takes_main_content_with_branch_versions(self):
        self.preparar('base')
        rr.rebasar('main')
        self.assertEqual((self.root / self.PAGINA).read_text(), self.pagina('main', 37))
        self.assertEqual((self.root / 'scripts/source.py').read_text(), 'feature')
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_branch_that_also_changed_content_still_needs_a_person(self):
        self.preparar('feature')
        with self.assertRaisesRegex(SystemExit, 'no son generados'):
            rr.rebasar('main')

    def test_solo_versiones_keeps_unrelated_assets_and_rejects_missing_sides(self):
        base = 'a.css?v=1 b.js?v=4'
        self.assertEqual(rr.solo_versiones(base, 'x a.css?v=1 b.js?v=5', 'a.css?v=2 b.js?v=4'), 'x a.css?v=2 b.js?v=4')
        self.assertIsNone(rr.solo_versiones(base, None, 'a.css?v=2 b.js?v=4'))
        self.assertIsNone(rr.solo_versiones(base, 'x', base))


class CachePorClaveTest(_RepoGit):
    """07/12 (#1902): la caché de enlaces de autor cambió en main (carga) y en la rama de textos; no es conflicto real."""
    CACHE = 'data/reading-author-links.json'

    @staticmethod
    def js(d):
        return json.dumps(d, ensure_ascii=False, indent=2, sort_keys=True) + '\n'

    def preparar(self):
        base = {'https://a': {'estado': 200, 'fecha': '2026-11-01'}, 'https://b': {'estado': 404, 'fecha': '2026-11-01'}}
        self.write(self.CACHE, self.js(base)); self.commit('cache')
        self.git('switch', '-qc', 'feature')
        rama = dict(base, **{'https://a': {'estado': 403, 'fecha': '2026-12-06'}, 'https://r': {'estado': 200, 'fecha': '2026-12-06'}})
        self.write(self.CACHE, self.js(rama)); self.write('scripts/source.py', 'feature'); self.commit('textos')
        self.git('switch', '-q', 'main')
        main = dict(base, **{'https://a': {'estado': 200, 'fecha': '2026-12-07'}, 'https://m': {'estado': 200, 'fecha': '2026-12-07'}})
        self.write(self.CACHE, self.js(main)); self.commit('carga')
        self.git('switch', '-q', 'feature')

    def esperado(self):
        return {'https://a': {'estado': 200, 'fecha': '2026-12-07'}, 'https://b': {'estado': 404, 'fecha': '2026-11-01'},
                'https://m': {'estado': 200, 'fecha': '2026-12-07'}, 'https://r': {'estado': 200, 'fecha': '2026-12-06'}}

    def test_el_rebase_une_la_cache_y_gana_la_fecha_mas_reciente(self):
        self.preparar()
        rr.rebasar('main')
        self.assertEqual(json.loads((self.root / self.CACHE).read_text()), self.esperado())
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_el_merge_tambien(self):
        self.preparar()
        self.git('switch', '-qc', 'lado', 'main~1'); self.write('otro.txt', 'x'); self.commit('lado')
        self.git('switch', '-q', 'feature')
        self.git('merge', '-q', '--no-ff', '-m', 'merge previo', 'lado')  # rama con merges: integrar() mezcla
        self.assertEqual(rr.integrar('main'), 'merge')
        self.assertEqual(json.loads((self.root / self.CACHE).read_text()), self.esperado())

    def test_wikidata_de_autores_se_une_igual(self):
        self.CACHE = 'data/reading-authors-wikidata.json'  # 30/12 (#3508)
        self.preparar()
        rr.rebasar('main')
        self.assertEqual(json.loads((self.root / self.CACHE).read_text()), self.esperado())

    def test_la_cache_con_varios_mapas_dentro_se_une_en_cada_uno(self):
        b = self.js({'logos': {'a': 1}, 'sin': {'b': '1'}}); m = self.js({'logos': {'a': 1, 'c': 3}, 'sin': {'b': '1'}})
        r = self.js({'logos': {'a': 2, 'b': 9}, 'sin': {}, 'nuevo': {'z': 1}})
        self.assertEqual(json.loads(rr.unir_cache_por_partes(b, m, r)), {'logos': {'a': 2, 'b': 9, 'c': 3}, 'sin': {}, 'nuevo': {'z': 1}})
        self.assertIsNone(rr.unir_cache_por_partes(b, m, self.js({'logos': [1]})))

    def test_borrados_de_un_lado_y_lados_que_no_son_objetos(self):
        b = self.js({'x': 1, 'y': 2}); m = self.js({'x': 1, 'y': 2, 'z': 3}); r = self.js({'y': 2})
        self.assertEqual(json.loads(rr.unir_cache(b, m, r)), {'y': 2, 'z': 3})
        self.assertIsNone(rr.unir_cache(b, '[1]', r))
        self.assertIsNone(rr.unir_cache(b, None, r))
        self.assertIsNone(rr.unir_cache(b, 'no json', r))

    def test_otro_json_en_conflicto_sigue_siendo_de_una_persona(self):
        self.assertNotIn('data/reading-catalogue.json', rr.CACHES_POR_CLAVE)
        self.assertNotIn('data/reading-catalogue.json', rr.RELACIONES)

    def preparar_textos(self, rama):
        ficha, opiniones = 'data/reading-texts/isbn-1.json', rr.OPINIONES
        self.git('switch', '-q', 'main')
        self.write(ficha, self.js({'t': 'vieja'})); self.write(opiniones, self.js({'a': 1, 'b': 1, 'c': 1}))
        self.commit('base textos')
        self.git('switch', '-qc', rama)
        self.write(ficha, self.js({'t': 'tanda nueva'})); self.write(opiniones, self.js({'a': 2, 'b': 1, 'c': 1, 'e': 5}))
        self.write('data/reading-author-texts/x.json', self.js({'t': 'autor nuevo'}))
        self.commit('tanda')
        self.git('switch', '-q', 'main')
        self.write(ficha, self.js({'t': 'tanda anterior'})); self.write(opiniones, self.js({'a': 3, 'b': 4, 'd': 4}))
        self.write('data/reading-author-texts/x.json', self.js({'t': 'autor anterior'}))
        self.commit('tanda anterior')
        self.git('switch', '-q', rama)

    def leer(self, ruta):
        return json.loads((self.root / ruta).read_text(encoding='utf-8'))

    def test_dos_tandas_de_textos_con_fichas_en_comun(self):
        for modo in ('rebase', 'merge'):
            with self.subTest(modo):
                rama = rr.RAMA_DE_TEXTOS + modo
                self.preparar_textos(rama)
                (rr.rebasar if modo == 'rebase' else rr.mezclar)('main')
                self.assertEqual(rr.rama_actual(), rama)
                self.assertEqual(self.leer('data/reading-texts/isbn-1.json'), {'t': 'tanda nueva'})
                self.assertEqual(self.leer('data/reading-author-texts/x.json'), {'t': 'autor nuevo'})
                self.assertEqual(self.leer(rr.OPINIONES), {'a': 2, 'b': 4, 'd': 4, 'e': 5})
                self.assertEqual(self.git('status', '--porcelain'), '')

    def test_en_otra_rama_la_ficha_en_conflicto_es_de_una_persona(self):
        self.preparar_textos('fix/a-mano')
        with self.assertRaisesRegex(SystemExit, 'los resuelve una persona.*isbn-1'):
            rr.rebasar('main')

    def test_ficha_borrada_en_un_lado_no_se_resuelve_sola(self):
        self.assertIsNone(rr.unir_textos('data/reading-texts/x.json', '{}', None, '{"t": 1}'))

    def test_relaciones_se_unen_como_conjunto(self):
        def f(c, l):
            return {'categoria_id': c, 'libro_id': l}
        b = self.js([f('a', '1'), f('b', '1'), f('a', '2')])
        # main reclasifica el libro 1 (quita b, añade c); la rama añade el libro 3 y quita a/2
        m = self.js([f('a', '1'), f('c', '1'), f('a', '2')])
        r = self.js([f('a', '1'), f('b', '1'), f('x', '3'), f('y', '3')])
        self.assertEqual(json.loads(rr.unir_relaciones(b, m, r)),
                         [f('a', '1'), f('c', '1'), f('x', '3'), f('y', '3')])
        self.assertIsNone(rr.unir_relaciones(b, self.js({'a': 1}), r))
        self.assertIsNone(rr.unir_relaciones(None, m, r))


class UnionSinChoqueDeLineasTest(_RepoGit):
    """30/12 (#3464): git une las líneas sin ver conflicto y el libro queda con dos tapas blandas; la web no se construía."""
    TROZO = 'data/reading-catalogue/libros/07.json'

    @staticmethod
    def oferta(formato, dia, **mas):
        return {'formato': formato, 'url': 'u-' + formato, 'fuente_url': 'f', 'fecha_verificacion': dia, **mas}

    def preparar(self):
        medio = [self.oferta('kindle', '2026-12-01'), self.oferta('audiolibro', '2026-12-01')]
        main = self.oferta('tapa-blanda', '2026-12-28')
        rama = self.oferta('tapa-blanda', '2026-12-29', precio_centimos=1700)
        def libro(*formatos):
            return json.dumps([{'id': 'a', 'formatos_compra': list(formatos)}], indent=1) + '\n'
        self.write(self.TROZO, libro(*medio))
        self.write('data/reading-authors.json', json.dumps({'autores': [{'slug': 'x', 'n': 1}]}, indent=1) + '\n')
        self.commit('datos')
        self.git('switch', '-qc', 'feature')
        self.write(self.TROZO, libro(*medio, rama)); self.commit('la rama la pone al final')
        self.git('switch', '-q', 'main')
        self.write(self.TROZO, libro(main, *medio)); self.commit('main la pone al principio')
        self.git('switch', '-q', 'feature')
        return rama

    def comprobar(self, rama):
        formatos = json.loads((self.root / self.TROZO).read_text(encoding='utf-8'))[0]['formatos_compra']
        self.assertEqual(sorted(f['formato'] for f in formatos), ['audiolibro', 'kindle', 'tapa-blanda'])
        self.assertIn(rama, formatos)
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_git_solo_las_duplica(self):
        self.preparar()
        self.git('rebase', '-q', 'main')  # sin conflicto: por eso hace falta `unir`
        formatos = json.loads((self.root / self.TROZO).read_text(encoding='utf-8'))[0]['formatos_compra']
        self.assertEqual([f['formato'] for f in formatos].count('tapa-blanda'), 2)

    def test_al_rebasar_queda_una_por_formato(self):
        rama = self.preparar()
        rr.rebasar('main')
        self.comprobar(rama)

    def test_al_mezclar_queda_una_por_formato(self):
        rama = self.preparar()
        rr.mezclar('main')
        self.comprobar(rama)


class UnirLibrosTest(unittest.TestCase):
    """27/12 (#3260): la carga y una tanda de datos tocan los mismos trozos del catálogo."""

    @staticmethod
    def js(*libros):
        return rr.catalogue_store.dumps(list(libros))

    def unir(self, b, m, r):
        return json.loads(rr.unir_libros(self.js(*b), self.js(*m), self.js(*r)))

    def test_cada_lado_aporta_lo_suyo_y_las_altas_de_los_dos(self):
        b = [{'id': 'a', 'titulo': 'T', 'paginas': 1, 'nota': 'x'}]
        m = [{'id': 'a', 'titulo': 'T', 'paginas': 2, 'nota': 'x'}, {'id': 'm'}]
        r = [{'id': 'a', 'titulo': 'T2', 'paginas': 1}, {'id': 'r'}]
        self.assertEqual(self.unir(b, m, r), [{'id': 'a', 'titulo': 'T2', 'paginas': 2}, {'id': 'r'}, {'id': 'm'}])

    def test_si_chocan_vale_main_y_las_listas_se_unen(self):
        b = [{'id': 'a', 'paginas': 1, 'cats': ['A', 'B']}]
        m = [{'id': 'a', 'paginas': 2, 'cats': ['A', 'B', 'M']}]
        r = [{'id': 'a', 'paginas': 3, 'cats': ['A', 'R']}]
        self.assertEqual(self.unir(b, m, r), [{'id': 'a', 'paginas': 2, 'cats': ['A', 'M', 'R']}])

    def test_de_la_misma_oferta_queda_la_lectura_mas_reciente(self):
        def oferta(dia, precio):
            return {'formato': 'kindle', 'url': 'u', 'fecha_verificacion': dia, 'precio_centimos': precio}
        for main, rama, queda in ((26, 27, 2), (27, 26, 1), (26, 26, 1)):
            salida = self.unir([{'id': 'a', 'formatos_compra': [oferta('2026-12-20', 0)]}],
                               [{'id': 'a', 'formatos_compra': [oferta(f'2026-12-{main}', 1)]}],
                               [{'id': 'a', 'formatos_compra': [oferta(f'2026-12-{rama}', 2)]}])
            self.assertEqual([x['precio_centimos'] for x in salida[0]['formatos_compra']], [queda])

    def test_un_libro_no_acaba_con_el_mismo_formato_dos_veces(self):
        def oferta(formato, url, dia):
            return {'formato': formato, 'url': url, 'fecha_verificacion': f'2026-12-{dia}'}
        salida = self.unir([{'id': 'a'}], [{'id': 'a', 'formatos_compra': [oferta('kindle', 'm', 25)]}],
                           [{'id': 'a', 'formatos_compra': [oferta('kindle', 'r', 26), oferta('bolsillo', 'b', 26)]}])
        self.assertEqual([(x['formato'], x['url']) for x in salida[0]['formatos_compra']], [('kindle', 'r'), ('bolsillo', 'b')])

    def test_baja_en_un_lado_se_respeta_si_el_otro_no_lo_toco(self):
        b = [{'id': 'a'}, {'id': 'z', 'n': 1}]
        self.assertEqual(self.unir(b, [{'id': 'a'}], b), [{'id': 'a'}])
        self.assertEqual(self.unir(b, b, [{'id': 'a'}]), [{'id': 'a'}])
        self.assertEqual(self.unir(b, [{'id': 'a'}], [{'id': 'a'}, {'id': 'z', 'n': 2}]), [{'id': 'a'}, {'id': 'z', 'n': 2}])

    def test_la_revision_de_precios_no_queda_antes_que_un_precio(self):
        # 28/12 (#3337): la oferta del 27 venía de la rama, la revisión chocaba y quedaba la de main (26): main rojo.
        def oferta(formato, dia):
            return {'formato': formato, 'url': formato, 'fecha_verificacion': f'2026-12-{dia}', 'precio_centimos': 100}
        b = [{'id': 'a', 'precios_amazon_revision': '2026-12-20', 'formatos_compra': [oferta('ebook', 20)]}]
        m = [{'id': 'a', 'precios_amazon_revision': '2026-12-26', 'formatos_compra': [oferta('ebook', 26)]}]
        r = [{'id': 'a', 'precios_amazon_revision': '2026-12-27',
              'formatos_compra': [oferta('ebook', 20), oferta('tapa-blanda', 27)]}]
        salida = self.unir(b, m, r)[0]
        self.assertEqual(salida['precios_amazon_revision'], '2026-12-27')
        from reparar_en_origen import precio_incumple
        from datetime import date
        self.assertEqual([precio_incumple(salida, o, date(2026, 12, 28)) for o in salida['formatos_compra']], [None, None])

    def test_un_libro_retirado_no_recupera_el_precio_de_main(self):
        # 29/12 (#3403): la carga retiró «El doble» y le quitó el precio; main lo había actualizado ese mismo día.
        def libro(estado, dia, **precio):
            return {'id': 'a', 'estado': estado, 'formatos_compra': [
                {'formato': 'ebook', 'url': 'u', 'fecha_verificacion': f'2026-12-{dia}', **precio}]}
        b = libro('publicado', 28, precio_centimos=1300, precio_referencia_centimos=1500)
        m = libro('publicado', 29, precio_centimos=1400, precio_referencia_centimos=1500)
        r = libro('borrador', 28)
        self.assertEqual(self.unir([b], [m], [r]), [libro('borrador', 29)])
        self.assertEqual(self.unir([b], [r], [m]), [libro('borrador', 29)])
        self.assertEqual(self.unir([b], [m], [libro('publicado', 28)]), [m])  # publicado: el precio se conserva

    def test_lo_que_no_es_un_trozo_de_libros_no_se_une(self):
        self.assertTrue(rr.es_trozo_de_libros('data/reading-catalogue/libros/07.json'))
        self.assertFalse(rr.es_trozo_de_libros('data/reading-catalogue/meta.json'))
        self.assertIsNone(rr.unir_libros('[]', '{}', '[]'))
        self.assertIsNone(rr.unir_libros(None, '[]', '[]'))


class UnirFichasTest(unittest.TestCase):
    """28/12 (#3376, run 52365196293): el barrido de precios y una tanda de Amazon tocaron autores distintos."""
    RUTA = 'data/reading-authors.json'

    @staticmethod
    def js(*autores):
        return rr.catalogue_store.dumps({'autores': list(autores), 'schema_version': 1})

    def unir(self, b, m, r):
        return json.loads(rr.unir_fichas(self.RUTA, self.js(*b), self.js(*m), self.js(*r)))['autores']

    def test_cada_lado_aporta_lo_suyo_y_las_altas_de_los_dos(self):
        b = [{'slug': 'a', 'descripcion': 'v'}, {'slug': 'b', 'descripcion': 'v'}]
        m = [{'slug': 'a', 'descripcion': 'v', 'amazon_autor_id': 'M'}, {'slug': 'b', 'descripcion': 'v'}, {'slug': 'm'}]
        r = [{'slug': 'a', 'descripcion': 'r'}, {'slug': 'b', 'descripcion': 'v'}, {'slug': 'r'}]
        self.assertEqual(self.unir(b, m, r), [{'slug': 'a', 'descripcion': 'r', 'amazon_autor_id': 'M'},
                                              {'slug': 'b', 'descripcion': 'v'}, {'slug': 'm'}, {'slug': 'r'}])

    def test_si_chocan_vale_main_una_fuente_por_enlace_y_la_fecha_mas_reciente(self):
        def ficha(texto, dia, *fuentes):
            return {'slug': 'a', 'descripcion': texto, 'fecha_verificacion': f'2026-12-{dia}',
                    'fuentes': [{'titulo': t, 'url': u} for t, u in fuentes]}
        salida = self.unir([ficha('b', 20, ('T', 'u1'), ('V', 'u2'))], [ficha('m', 27, ('T main', 'u1'), ('V', 'u2'))],
                           [ficha('r', 28, ('T rama', 'u1'), ('N', 'u3'))])
        self.assertEqual(salida, [ficha('m', 28, ('T main', 'u1'), ('N', 'u3'))])
        una, otra = ('T', 'u1'), ('V', 'u2')
        self.assertEqual(self.unir([ficha('b', 20, una, otra)], [ficha('b', 20, una)], [ficha('b', 20, otra)]), [ficha('b', 20, una)])

    def test_una_ficha_retirada_no_vuelve(self):
        b = [{'slug': 'a'}, {'slug': 'z', 'n': 1}]
        toca = [{'slug': 'a'}, {'slug': 'z', 'n': 2}]
        self.assertEqual(self.unir(b, [{'slug': 'a'}], toca), [{'slug': 'a'}])
        self.assertEqual(self.unir(b, toca, [{'slug': 'a'}]), [{'slug': 'a'}])

    def test_lo_que_solo_vale_junto_sale_de_un_solo_lado(self):
        def amazon(dia, *libros):
            return {'slug': 'a', 'amazon_leido': f'2026-12-{dia}', 'amazon_libros': list(libros),
                    'amazon_libro_popular': libros[0]}
        b, m, r = amazon(20, 'a', 'b'), amazon(27, 'a', 'd'), amazon(28, 'c', 'a', 'b')
        self.assertEqual(self.unir([b], [m], [r]), [r])
        self.assertEqual(self.unir([b], [r], [m]), [r])
        yo = {'slug': 'a', 'wikidata': 'Q1', 'nacimiento': '1950', 'pais': 'Chile', 'pais_wikidata': 'Q298'}
        otro = {'slug': 'a', 'wikidata': 'Q2', 'nacimiento': '1801', 'fallecimiento': '1870'}
        self.assertEqual(self.unir([{'slug': 'a'}], [yo], [otro]), [yo])
        en_main, en_rama = {'nacimiento': '1951'}, {'pais': 'Perú', 'pais_wikidata': 'Q419'}
        self.assertEqual(self.unir([yo], [yo | en_main], [yo | en_rama]), [yo | en_main | en_rama])

    def test_los_sellos_unidos_en_la_rama_conservan_su_redireccion(self):
        def js(*retiradas, **sello):
            return rr.catalogue_store.dumps({'editoriales': [{'slug': 'a', **sello}], 'schema_version': 1,
                                             'retiradas': [{'url': u, 'sustituidaPor': ['/a/']} for u in retiradas]})
        salida = json.loads(rr.unir_fichas('data/reading-publishers.json', js('/v/'), js('/v/', '/m/', grupo='G'),
                                           js('/v/', '/r/')))
        self.assertEqual([x['url'] for x in salida['retiradas']], ['/v/', '/m/', '/r/'])
        self.assertEqual(salida['editoriales'], [{'slug': 'a', 'grupo': 'G'}])

    def test_un_sello_que_se_une_a_otro_arrastra_las_bajas_que_apuntaban_a_el(self):
        def js(destino, *sellos):
            return rr.catalogue_store.dumps({'editoriales': [{'slug': s, 'nombre': s} for s in sellos], 'schema_version': 1,
                                             'retiradas': [{'url': '/a/', 'sustituidaPor': [destino]}]})
        salida = json.loads(rr.unir_fichas('data/reading-publishers.json', js('/b/', 'b', 'c'), js('/b/', 'b', 'c', 'm'),
                                           js('/c/', 'c')))
        self.assertEqual(salida['retiradas'], [{'url': '/a/', 'sustituidaPor': ['/c/']}])
        self.assertEqual([x['slug'] for x in salida['editoriales']], ['c', 'm'])

    def test_el_mismo_sello_con_dos_grafias_lo_decide_una_persona(self):
        def js(*sellos):
            return rr.catalogue_store.dumps({'editoriales': [{'slug': s, 'nombre': n} for s, n in sellos], 'schema_version': 1})
        ruta, una, otra = 'data/reading-publishers.json', ('editorial-prueba', 'Editorial Prueba'), ('prueba-ediciones', 'Prueba Ediciones')
        self.assertIsNone(rr.unir_fichas(ruta, js(), js(una), js(otra)))
        self.assertIsNotNone(rr.unir_fichas(ruta, js(), js(una), js(('otro', 'Otro Sello'))))

    def test_lo_que_no_tiene_esa_forma_lo_decide_una_persona(self):
        self.assertIsNone(rr.unir_fichas(self.RUTA, None, self.js(), self.js()))
        self.assertIsNone(rr.unir_fichas(self.RUTA, '{}', self.js(), self.js()))
        self.assertIsNone(rr.unir_fichas(self.RUTA, self.js(), self.js({'slug': 'a'}, {'slug': 'a'}), self.js()))

    def test_los_ficheros_de_verdad_tienen_esa_forma_y_no_cambian_de_formato(self):
        for ruta in rr.FICHAS_EN_LISTA:
            with self.subTest(ruta=ruta):
                texto = (rr.ROOT / ruta).read_text(encoding='utf-8')
                self.assertEqual(rr.unir_fichas(ruta, texto, texto, texto), texto)


class UnirLugaresTest(unittest.TestCase):
    """28/12 (#3340, run 52245373558): la tanda de textos y el atlas añadieron libros distintos a libros-lugares.json."""

    def unir(self, b, m, r):
        return json.loads(rr.unir_lugares(*(json.dumps({'version': 1, 'libros': x}) for x in (b, m, r))))['libros']

    def test_altas_de_los_dos_y_la_rama_gana_en_lo_suyo(self):
        b = {'a': 1, 'q': 1, 'z': 1}
        m = {'a': 2, 'q': 1, 'z': 1, 'm': 1}
        r = {'a': 3, 'z': 1, 'r': 1}
        self.assertEqual(self.unir(b, m, r), {'a': 3, 'm': 1, 'r': 1, 'z': 1})

    def test_lo_que_no_tiene_esa_forma_lo_decide_una_persona(self):
        self.assertIsNone(rr.unir_lugares('{}', '[]', '{}'))
        self.assertIsNone(rr.unir_lugares('{}', None, '{}'))
        self.assertEqual(rr.LUGARES, 'data/atlas/libros-lugares.json')


class UnirVeredictosTest(unittest.TestCase):
    """28/12 (#3384, run 52382728649): veredictos y recuentos del atlas en conflicto paraban la tanda de textos."""

    @staticmethod
    def js(d):
        return '{\n' + ',\n'.join(f' {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())) + '\n}\n'

    def test_altas_de_los_dos_y_si_chocan_main(self):
        b = {'isbn-1': {'h': 'a'}, 'isbn-2': {'h': 'a'}}
        m = {'isbn-1': {'h': 'm'}, 'isbn-2': {'h': 'a'}, 'isbn-3': {'h': 'm'}}
        r = {'isbn-1': {'h': 'r'}, 'isbn-2': {'h': 'r'}, 'isbn-4': {'gen': ['ensayo'], 'h': 'r'}}
        texto = rr.unir_veredictos(self.js(b), self.js(m), self.js(r))
        self.assertEqual(texto, self.js({'isbn-1': {'h': 'm'}, 'isbn-2': {'h': 'r'}, 'isbn-3': {'h': 'm'},
                                         'isbn-4': {'gen': ['ensayo'], 'h': 'r'}}))
        self.assertIsNone(rr.unir_veredictos('{}', '[]', '{}'))

    def test_el_fichero_de_verdad_no_cambia_de_formato(self):
        texto = (rr.ROOT / rr.VEREDICTOS).read_text(encoding='utf-8')
        self.assertEqual(rr.unir_veredictos(texto, texto, texto), texto)

    def test_los_recuentos_del_atlas_en_conflicto_se_toman_de_main(self):
        lados = {1: '{"b": 1}\n', 2: '{"m": 1}\n', 3: '{"r": 1}\n'}
        escritos = {}
        with patch.object(rr, 'etapa', lambda ruta, n: lados[n]), patch.object(rr, 'rama_actual', lambda: 'x'), \
                patch.object(rr, 'git', lambda *a, **k: None), \
                patch.object(Path, 'write_text', lambda self, t, **k: escritos.__setitem__(self.name, t)):
            quedan = rr.resolver_versiones(sorted(rr.RECUENTOS_ATLAS))
        self.assertEqual(quedan, [])
        self.assertEqual(set(escritos.values()), {lados[2]})


class ConflictoSoloFormatoTest(_RepoGit):
    """18/12 (#2450, run 50218510449): main solo pasó libro-categorias.json a forma canónica (#2375) y la PR de
    datos, con contenido nuevo en el formato viejo, abortaba con «Conflictos que no son generados»."""
    RUTA = 'data/reading-catalogue/libro-categorias.json'
    # Tres JSON de ejemplo: la base en formato viejo (claves sin ordenar), main solo reformateada, la rama con
    # contenido nuevo en el formato viejo.
    BASE = {'b': ['x', 'y'], 'a': ['z']}
    RAMA = {'b': ['x', 'y', 'w'], 'c': ['v']}

    @staticmethod
    def viejo(d):
        return json.dumps(d, ensure_ascii=False, indent=2) + '\n'

    def preparar(self, main_contenido=None):
        self.write(self.RUTA, self.viejo(self.BASE)); self.commit('base')
        self.git('switch', '-qc', 'feature')
        self.write(self.RUTA, self.viejo(self.RAMA)); self.commit('textos')
        self.git('switch', '-q', 'main')
        self.write(self.RUTA, rr.catalogue_store.dumps(main_contenido or self.BASE)); self.commit('forma canonica')
        self.git('switch', '-q', 'feature')

    def test_solo_formato_en_main_toma_la_rama_en_forma_canonica(self):
        self.preparar()
        rr.rebasar('main')
        self.assertEqual((self.root / self.RUTA).read_text(encoding='utf-8'), rr.catalogue_store.dumps(self.RAMA))
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_el_merge_tambien(self):
        self.preparar()
        self.git('switch', '-qc', 'lado', 'main~1'); self.write('otro.txt', 'x'); self.commit('lado')
        self.git('switch', '-q', 'feature')
        self.git('merge', '-q', '--no-ff', '-m', 'merge previo', 'lado')
        self.assertEqual(rr.integrar('main'), 'merge')
        self.assertEqual((self.root / self.RUTA).read_text(encoding='utf-8'), rr.catalogue_store.dumps(self.RAMA))

    def test_contenido_en_los_dos_lados_sigue_siendo_de_una_persona(self):
        self.preparar(main_contenido={'b': ['x'], 'a': ['z']})
        original = self.git('rev-parse', 'HEAD')
        with self.assertRaisesRegex(SystemExit, 'no son generados.*libro-categorias'):
            rr.rebasar('main')
        self.assertEqual(self.git('rev-parse', 'HEAD'), original)
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_contrato_de_solo_formato(self):
        canon, viejo = rr.catalogue_store.dumps, self.viejo
        base, rama = viejo(self.BASE), viejo(self.RAMA)
        # main solo formato, rama contenido: contenido de la rama en el formato de main
        self.assertEqual(rr.solo_formato(base, canon(self.BASE), rama), canon(self.RAMA))
        # rama solo formato, main contenido: main tal cual
        self.assertEqual(rr.solo_formato(base, viejo(self.RAMA), canon(self.BASE)), viejo(self.RAMA))
        # contenido en los dos lados: conflicto real
        self.assertIsNone(rr.solo_formato(base, canon({'a': ['z']}), rama))
        # el orden de una lista es contenido, no formato
        self.assertIsNone(rr.solo_formato(base, canon({'b': ['y', 'x'], 'a': ['z']}), rama))
        # lado ausente o que no es JSON: de una persona
        self.assertIsNone(rr.solo_formato(None, canon(self.BASE), rama))
        self.assertIsNone(rr.solo_formato(base, 'no json', rama))
        # main con un formato que ningún escritor reproduce: no se inventa el formato
        self.assertIsNone(rr.solo_formato(base, json.dumps(self.BASE, indent=4), rama))

    def test_solo_json_de_datos(self):
        self.assertTrue(rr.json_de_datos(self.RUTA))
        self.assertFalse(rr.json_de_datos('config/agente.json'))
        self.assertFalse(rr.json_de_datos('data/notas.md'))


class PrecargaClonParcialTest(unittest.TestCase):
    """06/12 (#1859): el rebase de un clon parcial moría con «not our ref» al pedir blobs uno a uno a mitad de camino."""

    def run_git(self, cwd, *args):
        return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def test_partial_clone_has_every_rebase_blob_before_rebasing(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        server, clone = Path(tmp.name) / 'server', Path(tmp.name) / 'clone'
        server.mkdir()
        g = lambda *a: self.run_git(server, *a)
        g('init', '-q', '-b', 'main'); g('config', 'user.name', 't'); g('config', 'user.email', 't@example.test')
        g('config', 'uploadpack.allowFilter', 'true'); g('config', 'uploadpack.allowAnySHA1InWant', 'true')
        (server / 'a.txt').write_text('base'); (server / 'otro.txt').write_text('sin tocar')
        g('add', '-A'); g('commit', '-qm', 'base')
        g('switch', '-qc', 'rama')
        (server / 'a.txt').write_text('rama'); (server / 'b.txt').write_text('añadido y luego borrado')
        g('add', '-A'); g('commit', '-qm', 'r1')
        g('rm', '-q', 'b.txt'); g('commit', '-qm', 'r2')
        g('switch', '-q', 'main'); (server / 'a.txt').write_text('main'); g('commit', '-qam', 'm1')
        subprocess.run(['git', 'clone', '-q', '--filter=blob:none', '--no-checkout', '-b', 'rama',
                        server.as_uri(), str(clone)], check=True, capture_output=True)
        with patch.object(rr, 'ROOT', clone):
            self.assertEqual(rr.remoto_parcial(), 'origin')
            esperados = {self.run_git(server, 'rev-parse', ref) for ref in
                         ('main~1:a.txt', 'rama:a.txt', 'rama~1:b.txt', 'main:a.txt')}
            self.assertEqual(set(rr.blobs_del_rebase('origin/main')), esperados)
            self.assertEqual(self.ausentes(clone, esperados), len(esperados))
            self.assertEqual(rr.precargar('origin/main'), len(esperados))
        self.assertEqual(self.ausentes(clone, esperados), 0)

    def ausentes(self, clone, oids):
        salida = subprocess.run(['git', 'cat-file', '--batch-check'], cwd=clone, capture_output=True, text=True,
                                input=''.join(o + '\n' for o in oids),
                                env={**__import__('os').environ, 'GIT_NO_LAZY_FETCH': '1'}).stdout
        return salida.count('missing')

    def test_full_clone_does_not_prefetch(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.run_git(root, 'init', '-q')
        with patch.object(rr, 'ROOT', root):
            self.assertIsNone(rr.remoto_parcial())
            self.assertEqual(rr.precargar('main'), 0)


class CoberturaBuildersTest(unittest.TestCase):
    """Todo `build-*.py --check` de un workflow lo rehace la regeneración o declara por qué no (06/12, #1733/#1873)."""

    def test_todo_check_de_workflow_se_regenera_o_se_justifica(self):
        import re
        root = Path(__file__).resolve().parents[1]
        en_ci = set()
        for wf in (root / '.github' / 'workflows').glob('*.yml'):
            texto = wf.read_text(encoding='utf-8')
            # Une las continuaciones de línea de los `run: |` para ver el --check aunque vaya en otra línea.
            for bloque in re.split(r'\n(?=\s*(?:-|run:))', texto):
                for script in re.findall(r'scripts/(build-[\w-]+\.py)', bloque):
                    if re.search(r'--check(?![\w-])', bloque):
                        en_ci.add(script)
        cubiertos = {s for s, *_ in rr.SECUNDARIOS + rr.POSTERIORES}
        cubiertos |= {s for s, *_ in rr.materializar.BUILDERS} | set(rr.materializar.CHECKS)
        cubiertos |= set(rr.SIN_REGENERAR)
        self.assertEqual(sorted(en_ci - cubiertos), [],
                         'añadir a SECUNDARIOS/POSTERIORES de scripts/rebase-regenerando.py o a SIN_REGENERAR con motivo')

    def _regenerar(self, en_git):
        llamadas = []
        with patch.object(rr.materializar, '_py', lambda root, s, *a: llamadas.append((s, a))), \
                patch.object(rr.materializar, 'versionado', lambda root: en_git), \
                patch.object(rr.materializar, 'construir',
                             lambda root, indexan: llamadas.append(('construir', tuple(b[0] for b in indexan)))), \
                patch.object(rr.materializar, 'comprobar', lambda root: llamadas.append(('comprobar', ()))):
            rr.regenerar()
        return llamadas

    def test_con_lo_generado_fuera_de_git_no_indexa_ni_construye_dos_veces(self):
        """#2891 (24/12): 45 min en construir Pagefind dos veces y el catálogo otra vez para un --check que nadie sube."""
        llamadas = self._regenerar(en_git=False)
        nombres = [s for s, _ in llamadas]
        self.assertNotIn('comprobar', nombres)
        self.assertNotIn('build-pagefind-index.py', nombres + list(dict(llamadas)['construir']))
        self.assertEqual(llamadas[-1], ('check-asset-versions.py', ()))
        # Lo versionado se rehace y se comprueba igual, y el shell y el sitemap van tras los posteriores.
        ultimo_posterior = max(nombres.index(s) for s, *_ in rr.POSTERIORES)
        for script in ('build-site-shell.py', 'build-sitemap.py'):
            self.assertIn(script, dict(llamadas)['construir'])
            self.assertIn(script, nombres[ultimo_posterior:])
        for script, *args in rr.SECUNDARIOS + rr.POSTERIORES:
            self.assertIn((script, (*args, '--check')), llamadas)

    def test_regenerar_construye_comprueba_en_orden(self):
        llamadas = self._regenerar(en_git=True)
        nombres = [s for s, _ in llamadas]
        self.assertLess(nombres.index('build-atlas-pages.py'), nombres.index('construir'))
        self.assertLess(nombres.index('construir'), nombres.index('build-human-site-stats.py'))
        # Lo que indexa va después del último posterior que reescribe páginas (autor.html): si no, Pagefind desfasado.
        ultimo_posterior = max(nombres.index(s) for s, *_ in rr.POSTERIORES)
        for script, *_ in rr.materializar.INDEXAN:
            self.assertIn(script, nombres[ultimo_posterior:], script)
        self.assertEqual(nombres[-1], 'comprobar')
        # Las versiones se sincronizan lo primero: Pagefind (en construir) indexa el HTML con sus ?v=.
        self.assertEqual(llamadas[0], ('check-asset-versions.py', ('--sync-refs',)))
        self.assertIn(('build-atlas-pages.py', ('--data', 'data/atlas/catalogue.json', '--root', '.', '--check')), llamadas)

    def test_sync_refs_lleva_al_declarado_sin_tocar_lo_demas(self):
        spec = importlib.util.spec_from_file_location(
            'cav', Path(__file__).resolve().parents[1] / 'scripts' / 'check-asset-versions.py')
        cav = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cav)
        v = cav.TRACKED_ASSETS['v1-shell.js']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vieja = root / 'vieja.html'
            vieja.write_text('<script src="/assets/v1-shell.js?v=0viejo"></script>\r\n', encoding='utf-8', newline='')
            sin = root / 'sin.html'
            sin.write_text('<script src="/assets/v1-shell.js"></script>', encoding='utf-8')
            js = root / 'x.js'
            js.write_text('import("/assets/v1-shell.js?v=0viejo")', encoding='utf-8')
            # Builder que emite la etiqueta: #1987 dejó siete atrás tras subir v1-shell.js a mano.
            builder = root / 'build-x.py'
            builder.write_text('SHELL = \'<script src="/assets/v1-shell.js?v=0viejo"></script>\'\n', encoding='utf-8')
            with patch.object(cav, 'ROOT', root), \
                    patch.object(cav, 'git_tracked_html', lambda: iter([vieja, sin])), \
                    patch.object(cav, 'git_tracked_js', lambda: iter([js])), \
                    patch.object(cav, 'builder_sources', lambda: iter([builder])):
                self.assertEqual(cav.sync_refs(), 0)
            self.assertIn(f'v1-shell.js?v={v}"', builder.read_text(encoding='utf-8'))
            self.assertEqual(vieja.read_bytes(), f'<script src="/assets/v1-shell.js?v={v}"></script>\r\n'.encode())
            self.assertEqual(sin.read_text(encoding='utf-8'), '<script src="/assets/v1-shell.js"></script>')
            self.assertEqual(js.read_text(encoding='utf-8'), f'import("/assets/v1-shell.js?v={v}")')


class HerramientaDeMainTest(unittest.TestCase):
    """#1859: regenerar-pr ejecuta la herramienta de main, con sus módulos, sobre la rama."""

    def test_workflow_runs_main_revision_of_the_tool(self):
        """#1859: con el script de la rama, una PR antigua seguía sin los arreglos de la herramienta."""
        wf = (Path(__file__).resolve().parents[1] / '.github' / 'workflows' / 'regenerar-pr.yml').read_text(
            encoding='utf-8')
        # Con todos sus módulos (scripts/ entero de main): uno de la rama antigua no tenía git_estado.en_indice y una
        # lista a mano se quedaba corta, el cierre de imports ya pasa por reading_taxonomy, reading_titles... (#1873).
        self.assertIn('git archive "$GITHUB_SHA" scripts | tar -x -C "$RUNNER_TEMP/herramientas"', wf)
        self.assertIn('python "$RUNNER_TEMP/herramientas/scripts/rebase-regenerando.py"', wf)
        self.assertNotIn('python scripts/rebase-regenerando.py', wf)
        self.assertIn('REBASE_REGENERANDO_RAIZ="$GITHUB_WORKSPACE"', wf)
        # La copia ve los datos de la rama antes de que corra ningún script de ella (#1902, veredictos).
        enlace = 'scripts/ci/arbol_de_la_rama.py" "$RUNNER_TEMP/herramientas" "$GITHUB_WORKSPACE"'
        self.assertIn(enlace, wf)
        self.assertLess(wf.index('tar -x -C "$RUNNER_TEMP/herramientas"'), wf.index(enlace))
        self.assertLess(wf.index(enlace), wf.index('herramientas/scripts/regenerar_pr.py'))
        fuente = (Path(__file__).resolve().parents[1] / 'scripts' / 'rebase-regenerando.py').read_text(encoding='utf-8')
        self.assertIn('sys.path.insert(0, str(Path(__file__).resolve().parent))', fuente)

    def test_copied_tool_imports_its_own_modules_over_the_branch(self):
        """Copia de main en RUNNER_TEMP sobre una rama cuyo git_estado no tiene en_indice: gana la copia."""
        import os
        import shutil
        import sys
        origen = Path(__file__).resolve().parents[1] / 'scripts'
        with tempfile.TemporaryDirectory() as tmp:
            herramientas, rama = Path(tmp) / 'herramientas' / 'scripts', Path(tmp) / 'rama'
            shutil.copytree(origen, herramientas, ignore=shutil.ignore_patterns('__pycache__'))
            (rama / 'scripts').mkdir(parents=True)
            (rama / 'scripts' / 'git_estado.py').write_text('VIEJO = True\n', encoding='utf-8')
            codigo = ('import importlib.util, sys; s = importlib.util.spec_from_file_location("rr", sys.argv[1]); '
                      'm = importlib.util.module_from_spec(s); s.loader.exec_module(m); '
                      'print(hasattr(m.git_estado, "en_indice"), m.catalogue_store.allowed_roots()[-1] == m.ROOT.__fspath__())')
            r = subprocess.run([sys.executable, '-c', codigo, str(herramientas / 'rebase-regenerando.py')],
                               env={**os.environ, 'REBASE_REGENERANDO_RAIZ': str(rama), 'GITHUB_WORKSPACE': str(rama)},
                               capture_output=True, text=True, check=True)
            self.assertEqual(r.stdout.split(), ['True', 'True'])



class HerramientasSobreElArbolDeLaRamaTest(unittest.TestCase):
    """#1902 (06/12): la copia de main leía los veredictos de su propio árbol, no los 9104 nuevos de la rama."""

    def test_la_copia_lee_los_datos_de_la_rama(self):
        import json
        import shutil
        import sys
        origen = Path(__file__).resolve().parents[1] / 'scripts'
        sys.path.insert(0, str(origen / 'ci'))
        import arbol_de_la_rama
        with tempfile.TemporaryDirectory() as tmp:
            copia, rama = Path(tmp) / 'herramientas', Path(tmp) / 'rama'
            shutil.copytree(origen, copia / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
            (rama / 'data').mkdir(parents=True)
            (rama / 'scripts').mkdir()
            (rama / '.git').mkdir()
            (rama / 'README.md').write_text('rama', encoding='utf-8')
            (rama / 'data' / 'reading-classification-verdicts.json').write_text(
                json.dumps({'isbn-solo-en-la-rama': {'gen': ['romance'], 'pub': 'a'}}), encoding='utf-8')
            hechos: list = []  # skipTest lanza; CodeQL no lo sabe
            try:
                hechos = arbol_de_la_rama.enlazar(copia, rama)
            except OSError as exc:  # Windows sin modo desarrollador no crea enlaces; en Actions (Linux) sí corre.
                self.skipTest(f'sin enlaces simbólicos: {exc}')
            self.assertEqual(hechos, ['README.md', 'data'])
            self.assertEqual(arbol_de_la_rama.enlazar(copia, rama), hechos)  # idempotente
            codigo = ('import sys; sys.path.insert(0, sys.argv[1]); import reading_taxonomy as t; '
                      'print(sorted(t.load_verdicts()))')
            r = subprocess.run([sys.executable, '-c', codigo, str(copia / 'scripts')],
                               capture_output=True, text=True, check=True)
            self.assertEqual(r.stdout.strip(), "['isbn-solo-en-la-rama']")

    def test_no_pisa_una_entrada_ajena(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'ci'))
        import arbol_de_la_rama
        with tempfile.TemporaryDirectory() as tmp:
            copia, rama = Path(tmp) / 'herramientas', Path(tmp) / 'rama'
            (copia / 'scripts').mkdir(parents=True)
            (copia / 'data').mkdir()
            (rama / 'data').mkdir(parents=True)
            with self.assertRaises(SystemExit):
                arbol_de_la_rama.enlazar(copia, rama)
            with self.assertRaises(SystemExit):
                arbol_de_la_rama.enlazar(Path(tmp) / 'sin-scripts', rama)

    def test_main_rechaza_copia_fuera_del_temporal(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'ci'))
        import arbol_de_la_rama
        fuera = Path(__file__).resolve().parents[1]  # el repo no es temporal: ahí no se escriben enlaces
        with patch.dict('os.environ', {'RUNNER_TEMP': ''}):
            self.assertEqual(arbol_de_la_rama.main([str(fuera), str(fuera)]), 2)
            self.assertEqual(arbol_de_la_rama.main([tempfile.gettempdir(), str(fuera)]), 2)  # la raíz misma no


if __name__ == '__main__':
    unittest.main()
