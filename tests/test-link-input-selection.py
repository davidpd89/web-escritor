"""Changed-page checks must include all changes and keep full audit fallbacks."""
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('link_input_selection',ROOT/'scripts/select-link-check-inputs.py')
selector=importlib.util.module_from_spec(spec);spec.loader.exec_module(selector)


class LinkInputSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='link-selection-')
        self.root=Path(self.tmp.name)
        self.git('init','-q');self.git('config','user.name','QA');self.git('config','user.email','qa@example.invalid')
        for name in ['index.html','books/index.html','tests/fixture.html']:
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('<p>original</p>',encoding='utf-8')
        self.commit();self.base=self.git('rev-parse','HEAD').strip()
        self.git('update-ref','refs/remotes/origin/main',self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self,*args):
        return subprocess.check_output(['git',*args],cwd=self.root,stderr=subprocess.PIPE).decode('utf-8')

    def commit(self):
        self.git('add','.');self.git('commit','-qm','fixture')

    def changed(self):
        (self.root/'books/index.html').write_text('<p>modified</p>',encoding='utf-8')
        (self.root/'new.html').write_text('<p>new</p>',encoding='utf-8');self.commit()

    def test_pr_and_push_check_every_added_or_modified_page(self):
        self.changed()
        for name,event in [('pull_request',{'pull_request':{'base':{'sha':self.base}}}),('push',{'before':self.base})]:
            with self.subTest(name=name):
                result=selector.select(self.root,name,event,'refs/heads/main')
                self.assertEqual(result['scope'],'changed-html')
                self.assertEqual(result['files'],['books/index.html','new.html'])

    def test_branch_dispatch_compares_with_main_but_manual_main_checks_all(self):
        self.changed()
        self.assertEqual(selector.select(self.root,'workflow_dispatch',{},'refs/heads/automation/books')['files'],['books/index.html','new.html'])
        self.assertEqual(selector.select(self.root,'workflow_dispatch',{},'refs/heads/main')['scope'],'full-site')

    def test_schedule_override_missing_comparison_and_empty_diff_check_all(self):
        for name,event,full in [('schedule',{},False),('push',{'before':'invalid'},False),
                                ('push',{'before':'0'*40},False),('push',{'before':self.base},True)]:
            with self.subTest(name=name,event=event,full=full):
                result=selector.select(self.root,name,event,'refs/heads/main',full)
                self.assertEqual(result['scope'],'full-site')
                self.assertEqual(result['files'],['books/index.html','index.html'])

    def test_nothing_public_changed_checks_nothing(self):
        """26/11 (carga 45868423421): la PR de datos #1601 solo reindexaba pagefind y se revisaron las 9.482 páginas;
        el job agotó sus 40 min y la carga salió roja."""
        self.assertEqual(selector.select(self.root,'push',{'before':self.base},'refs/heads/main')['scope'],'none')
        (self.root/'pagefind').mkdir();(self.root/'pagefind/index.pf').write_text('x',encoding='utf-8')
        (self.root/'data').mkdir();(self.root/'data/x.json').write_text('{}',encoding='utf-8');self.commit()
        result=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':self.base}}},'refs/heads/main')
        self.assertEqual((result['scope'],result['files']),('none',[]))

    def test_deletion_or_rename_checks_only_pages_naming_it(self):
        """Antes, cualquier borrado o renombrado mandaba a revisar la web entera."""
        (self.root/'index.html').write_text('<a href="books/">libros</a><img src="assets/c/x.webp">',encoding='utf-8')
        (self.root/'other.html').write_text('<p>nada</p>',encoding='utf-8')
        (self.root/'assets/c').mkdir(parents=True);(self.root/'assets/c/x.webp').write_bytes(b'img')
        self.commit();base=self.git('rev-parse','HEAD').strip()
        self.git('mv','books/index.html','renamed.html');self.commit()
        result=selector.select(self.root,'push',{'before':base},'refs/heads/main')
        self.assertEqual((result['scope'],result['files']),('changed-html',['index.html','renamed.html']))
        self.git('rm','-q','renamed.html');self.commit()
        result=selector.select(self.root,'push',{'before':base},'refs/heads/main')
        self.assertEqual((result['scope'],result['files']),('changed-html',['index.html']))
        self.git('rm','-q','assets/c/x.webp');self.commit()
        result=selector.select(self.root,'push',{'before':self.git('rev-parse','HEAD~1').strip()},'refs/heads/main')
        self.assertEqual((result['scope'],result['files']),('changed-html',['index.html']))

    def test_deleted_index_and_encoded_links_are_found(self):
        """Revisión de #1602 (Codex/CodeRabbit): ./, ../, index.html y %C3%B1 no nombran el tramo literal."""
        (self.root/'books/sub').mkdir()
        (self.root/'books/review.html').write_text('<a href="index.html">x</a>',encoding='utf-8')
        (self.root/'books/sub/deep.html').write_text('<a href="../">x</a>',encoding='utf-8')
        (self.root/'other.html').write_text('<a href="books/ni%C3%B1o.html">x</a>',encoding='utf-8')
        (self.root/'books/niño.html').write_text('<p>n</p>',encoding='utf-8')
        self.commit();base=self.git('rev-parse','HEAD').strip()
        self.git('rm','-q','books/index.html','books/niño.html');self.commit()
        result=selector.select(self.root,'push',{'before':base},'refs/heads/main')
        self.assertEqual(result['files'],['books/review.html','books/sub/deep.html','other.html'])

    def test_cover_store_change_checks_pages_with_moved_covers(self):
        """Revisión de #1602: el despliegue reescribe las portadas con el manifiesto; cambiarlo sin HTML no es «nada»."""
        manifest=self.root/'data/reading-covers-store.json';manifest.parent.mkdir()
        def store(base,names):
            manifest.write_text(json.dumps({'base_url':base,'archivos':names,'sha256':{},'almacenes':[],'almacen':{}}),encoding='utf-8')
        (self.root/'index.html').write_text('<img src="/assets/reading-covers/a.webp">',encoding='utf-8')
        (self.root/'other.html').write_text('<img src="/assets/reading-covers/b.webp">',encoding='utf-8')
        store('https://x.github.io/p',['a.webp']);self.commit();base=self.git('rev-parse','HEAD').strip()
        store('https://x.github.io/p',['a.webp','b.webp']);self.commit()
        result=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':base}}},'refs/heads/main')
        self.assertEqual(result['files'],['other.html'])
        store('https://y.github.io/q',['a.webp','b.webp']);self.commit()
        result=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':base}}},'refs/heads/main')
        self.assertEqual(result['files'],['index.html','other.html'])

    def test_partial_scan_trusts_the_cover_manifest_instead_of_fetching_every_cover(self):
        """27/11 (PR #1603): 87 páginas con portadas del almacén agotaron los 40 min pidiéndolas de una en una."""
        manifest=self.root/'data/reading-covers-store.json';manifest.parent.mkdir()
        manifest.write_text(json.dumps({'base_url':'https://x.github.io/portadas/','almacenes':['https://y.github.io/p2','https://evil;rm/'],
                                        'archivos':[],'sha256':{}}),encoding='utf-8')
        args=selector.store_excludes(self.root,'changed-html')
        self.assertEqual(args,["--exclude '^https://x\\.github\\.io/portadas/'","--exclude '^https://y\\.github\\.io/p2/'"])
        # t16 (24/12): la auditoría completa tampoco pide las portadas una a una (las audita check_store_covers.py).
        self.assertEqual(selector.store_excludes(self.root,'full-site'),args)
        manifest.unlink()
        self.assertEqual(selector.store_excludes(self.root,'changed-html'),[])
        workflow=(ROOT/'.github/workflows/broken-links.yml').read_text(encoding='utf-8')
        self.assertIn('${{ steps.scope.outputs.store_args }}',workflow)

    def test_removed_home_page_checks_all_pages(self):
        self.git('rm','-q','index.html');self.commit()
        result=selector.select(self.root,'push',{'before':self.base},'refs/heads/main')
        self.assertEqual(result['files'],['books/index.html'])

    def test_changing_the_checker_does_not_force_the_whole_site_in_a_pr(self):
        """26/11 (run 45891455063): la propia PR del selector revisó las 9.482 páginas y agotó los 40 min.
        Las reglas nuevas las audita el programado, que tiene su propio límite largo."""
        (self.root/'.lycheeignore').write_text('x',encoding='utf-8');self.commit()
        result=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':self.base}}},'refs/heads/main')
        self.assertEqual((result['scope'],result['files']),('none',[]))
        workflow=(ROOT/'.github/workflows/broken-links.yml').read_text(encoding='utf-8')
        limit=[l for l in workflow.splitlines() if 'timeout-minutes:' in l][0]
        self.assertIn("github.event_name == 'schedule'",limit)
        self.assertIn('inputs.full_scan',limit)

    def test_workflow_skips_lychee_when_there_is_nothing_to_check(self):
        workflow=(ROOT/'.github/workflows/broken-links.yml').read_text(encoding='utf-8')
        step=workflow[workflow.index('id: lychee'):]
        self.assertIn("if: steps.scope.outputs.skip != 'true'",step[:200])
        self.assertIn("output.write('skip='",(ROOT/'scripts/select-link-check-inputs.py').read_text(encoding='utf-8'))

    def test_shell_metacharacters_and_parent_traversal_cannot_be_emitted(self):
        for name in ['bad;command.html','$(bad).html','../outside.html','bad name.html']:
            with self.subTest(name=name),self.assertRaises(ValueError):
                selector.public_html([name])

    def test_partial_scan_checks_only_links_the_change_brings(self):
        """05/12 (run 47496261497): un ?v= en la cabecera cambia las 18.424 páginas y lychee tardaba 22 min en 3,7 M
        enlaces ya existentes. A lychee le llegan solo los destinos nuevos, una vez cada uno."""
        head='<link rel="stylesheet" href="/assets/site.css?v={}"><link rel="preconnect" href="https://fonts.example">'
        for page in ['index.html','books/index.html']:
            (self.root/page).write_text(head.format(1)+'<a href="/books/">l</a><a href="https://old.example/x#a">o</a>',encoding='utf-8')
        self.commit();base=self.git('rev-parse','HEAD').strip()
        for page in ['index.html','books/index.html']:
            (self.root/page).write_text(head.format(2)+'<a href="/books/">l</a><a href="https://old.example/x#b">o</a>',encoding='utf-8')
        self.commit()
        pages=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':base}}},'refs/heads/main')['files']
        self.assertEqual(pages,['books/index.html','index.html'])
        self.assertEqual(selector.new_links(self.root,base,pages),{})
        (self.root/'books/index.html').write_text(
            head.format(2)+'<a href="../new.html#top">n</a><img srcset="a.webp 1x, /b.webp 2x"><a href="https://new.example/y?q=1&amp;r=2">x</a>'
            '<a href="/assets/reading-covers/kept.webp">c</a>',encoding='utf-8')
        (self.root/'new.html').write_text('<a href="//cdn.example/z">z</a><a href="#s">s</a>',encoding='utf-8')
        manifest=self.root/'data/reading-covers-store.json';manifest.parent.mkdir()
        manifest.write_text(json.dumps({'archivos':['kept.webp']}),encoding='utf-8');self.commit()
        pages=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':base}}},'refs/heads/main')['files']
        links=selector.new_links(self.root,base,pages)
        self.assertEqual(links,{'/new.html':'books/index.html','/books/a.webp':'books/index.html','/b.webp':'books/index.html',
                                'https://new.example/y?q=1&r=2':'books/index.html','https://cdn.example/z':'new.html'})
        page=selector.synthetic_page(links)
        self.assertIn('href="https://new.example/y?q=1&amp;r=2"',page)
        self.assertEqual(page.count('<li>'),5)

    def test_pages_naming_a_removed_file_still_go_whole(self):
        (self.root/'index.html').write_text('<a href="books/gone.html">g</a>',encoding='utf-8')
        (self.root/'books/gone.html').write_text('<p>x</p>',encoding='utf-8');self.commit()
        base=self.git('rev-parse','HEAD').strip()
        self.git('rm','-q','books/gone.html');(self.root/'new.html').write_text('<p>n</p>',encoding='utf-8');self.commit()
        result=selector.select(self.root,'pull_request',{'pull_request':{'base':{'sha':base}}},'refs/heads/main')
        self.assertEqual(result['whole'],['index.html'])
        self.assertEqual(result['files'],['index.html','new.html'])
        workflow=(ROOT/'.github/workflows/broken-links.yml').read_text(encoding='utf-8')
        self.assertNotIn('--verbose',workflow)  # 05/12: 3,7 M líneas de «OK» en el registro

    def test_extractor_reads_every_link_attribute_lychee_reads(self):
        # lychee-lib 0.24.2 (html5gum) lee también form[action], object[data], cite, formaction, background...
        page=(b'<form action="/enviar/"></form><object data="https://o.example/x.pdf"></object>'
              b'<blockquote cite="https://c.example/"></blockquote><button formaction="/b/"></button>'
              b'<img srcset="/i-320.jpg 320w, /i-640.jpg 640w"><link rel="preconnect" href="https://pre.example">')
        found=selector.page_links('libros/x.html',page)
        for want in ('/enviar/','https://o.example/x.pdf','https://c.example/','/b/','/i-320.jpg','/i-640.jpg'):
            self.assertIn(want,found)
        self.assertNotIn('https://pre.example',found)  # lychee no comprueba preconnect/dns-prefetch

    def test_unquoted_attributes_are_links_too(self):
        # Codex #1824: href=https://x sin comillas es HTML válido y lychee lo lee.
        found=selector.page_links('libros/x.html',b'<a href=https://new.example/missing>x</a><img src=/i.jpg alt=x>')
        self.assertIn('https://new.example/missing',found)
        self.assertIn('/i.jpg',found)

if __name__=='__main__':
    unittest.main()
