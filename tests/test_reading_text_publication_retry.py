import contextlib,json,subprocess,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reading_branch_retry import load
texts=load('texts_concurrent_publication','scripts/reading-texts.py')
publisher=load('publisher_concurrent_publication','scripts/publish-reading-refresh.py')
class Stale(RuntimeError):pass
class Abierta(TimeoutError):pass

class TextPublicationRetryTests(unittest.TestCase):
 def exercise(self,outcomes,texts_saved=True,verdicts=None):
  with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
   root=Path(tmp);out=root/'saved';out.mkdir()
   if texts_saved:(out/'book.json').write_text('{}')
   if verdicts:(root/'veredictos-none.json').write_text(json.dumps(verdicts))
   tree=root/'main';(tree/'data').mkdir(parents=True)
   pub=types.SimpleNamespace(publication=types.SimpleNamespace(gh=lambda *a:'[]',StaleMerge=Stale,PrAbierta=Abierta),
     clean_main_tree=Mock(return_value=tree),limpiar_arbol=lambda *a,**k:({},[]),allowed_path=lambda p:True,run=Mock(side_effect=outcomes))
   book={'id':'book','estado':'publicado'}
   patches=[(texts,'load_module',lambda *a:pub),(texts,'ROOT',root),
    (texts,'read_json',lambda p,*a:json.loads(Path(p).read_text()) if Path(p).name.startswith('veredictos') and Path(p).exists() else (a[0] if a else None) if 'verdicts' in Path(p).name or 'veredictos' in Path(p).name else {'id':'book','bloques':[{}]*10}),
    (texts.catalogue_store,'load',lambda *a:{'libros':[book]}),(texts,'published',lambda d:[book]),(texts,'payload',lambda *a:{'modulos_permitidos':[{'modulo':'para_quien'},{'modulo':'lecturas_afines'}]}),
    (texts,'valid_blocks',lambda *a:[{}]*10),(texts,'write_json',lambda *a:None),
    (texts,'git',lambda *a,**k:' M data/reading-texts/book.json\n' if k.get('capture') else None),
    (texts,'git_add',lambda *a,**k:None),(texts.git_estado,'rutas',lambda *a,**k:['data/reading-texts/book.json']),(texts.catalogue,'index_categories',lambda *a:None),
    (texts.subprocess,'run',lambda *a,**k:subprocess.CompletedProcess(a,0,'','')),(texts,'regenerar_en_actions',lambda *a,**k:None),(texts,'numero_pr',lambda *a:1),(texts,'chat',lambda *a,**k:self.fail('Saved texts must not be regenerated'))]
   for owner,name,value in patches:stack.enter_context(patch.object(owner,name,value))
   try:return texts.publish(out),pub
   except Exception as exc:return exc,pub
 def test_main_advancing_rebuilds_saved_texts_and_then_publishes(self):
  result,pub=self.exercise([Stale('main advanced'),Stale('main advanced again'),None])
  self.assertIs(result,True)
  self.assertEqual(pub.run.call_count,3)
  self.assertEqual(pub.clean_main_tree.call_count,3)
 def test_concurrent_changes_stop_after_three_attempts(self):
  result,pub=self.exercise([Stale('1'),Stale('2'),Stale('3'),None])
  self.assertIsInstance(result,Stale)
  self.assertEqual(pub.run.call_count,3)
 def test_accepted_verdicts_publish_without_new_texts(self):
  result,pub=self.exercise([None],texts_saved=False,verdicts={'book':{'aceptado':{'gen':['terror'],'pub':'a'}}})
  self.assertIs(result,True)
  self.assertEqual(pub.run.call_count,1)
 def test_nothing_pending_publishes_nothing(self):
  result,pub=self.exercise([None],texts_saved=False,verdicts={'book':{'intentos':1}})
  self.assertEqual(pub.run.call_count,0)
 def test_real_ci_failure_is_not_retried_as_a_stale_branch(self):
  result,pub=self.exercise([RuntimeError('genuine test failure'),None])
  self.assertIsInstance(result,RuntimeError)
  self.assertEqual(pub.run.call_count,1)

class VerdictsOnlyTriggerTests(unittest.TestCase):
 STATE={'a':{'aceptado':{'h':'1'}},'b':{'aceptado':{'h':'2'}},'c':{'intentos':1}}
 def test_counts_only_verdicts_main_does_not_have(self):
  for main,n in (({},2),({'a':{'h':'1'}},1),({'a':{'h':'1'},'b':{'h':'2'}},0),({'a':{'h':'vieja'},'b':{'h':'2'}},1)):
   with self.subTest(main=main),patch.object(texts,'read_json',lambda *a:self.STATE),patch.object(texts,'git',lambda *a,**k:json.dumps(main)):
    self.assertEqual(texts.unpublished_verdicts(),n)
 def run_loop(self,unpublished,code=0,persisted=('',0),saved=None):
  args=types.SimpleNamespace(hours=1,max_books=9,batch=5,publish_at=list(range(24)),publish_every=0,refresh_data=False)
  clock=iter([0.0]+[float(i) for i in range(60)]+[9e9]*99)
  started=Mock(return_value=types.SimpleNamespace(poll=lambda:code,returncode=code,wait=lambda:code))
  saved=[] if saved is None else saved
  with patch.object(texts,'leer_publicacion',lambda p:persisted),patch.object(texts,'guardar_publicacion',lambda p,*v:saved.append(v)),\
    patch.object(texts,'read_json',lambda *a:{}),patch.object(texts.catalogue,'index_categories',lambda d:None),    patch.object(texts,'pending',lambda *a,**k:[]),patch.object(texts,'unpublished_verdicts',lambda:unpublished),    patch.object(texts,'start_publish',started),patch.object(texts.time,'time',lambda:next(clock)),patch.object(texts.time,'sleep',lambda s:None):
   texts.loop(args)
  return started
 def test_loop_publishes_verdicts_without_new_texts(self):
  self.assertEqual(self.run_loop(3).call_count,1)
  self.assertEqual(self.run_loop(0).call_count,0)
 def test_texts_left_by_a_dead_loop_are_published_when_the_next_one_starts(self):
  # 24/12: el bucle colgado (22/12) y el arranque tardío (23/12) perdían las 21 h y lo guardado en memoria.
  saved=[]
  self.assertEqual(self.run_loop(0,persisted=('2026-12-21 21',37),saved=saved).call_count,1)
  self.assertTrue(saved and saved[-1][1]==0,saved)  # salió bien: no queda deuda
  saved=[]
  self.assertEqual(self.run_loop(0,code=1,persisted=('2026-12-21 21',37),saved=saved).call_count,1)
  self.assertTrue(saved and saved[-1][1]==37,saved)  # falló: la deuda sigue para el siguiente arranque

class PublisherPreflightTests(unittest.TestCase):
 def test_conflicted_generated_branch_does_not_start_obsolete_ci(self):
  state=json.dumps({'number':9,'headRefOid':'abc','mergeStateStatus':'DIRTY','mergeable':'CONFLICTING'})
  with patch.object(publisher.publication,'gh',return_value=state),patch.object(publisher.publication,'publish_generated') as launch:
   with self.assertRaises(publisher.publication.StaleMerge):publisher.run('automation/reading-catalogue-textos-test')
   launch.assert_not_called()



class MainPublisherTests(unittest.TestCase):
 """05/12: la lista blanca salía del checkout del bucle (viejo) y rechazaba los sitemap-*.xml que ya genera main."""
 def test_allowlist_and_run_come_from_the_main_tree_and_stale_merge_stays_catchable(self):
  with tempfile.TemporaryDirectory() as tmp:
   tree=Path(tmp);(tree/'scripts').mkdir()
   (tree/'scripts/publish-reading-refresh.py').write_text(
    "class StaleMerge(RuntimeError):pass\n"
    "class publication:\n  StaleMerge=StaleMerge\n"
    "def allowed_path(p):return p.startswith('sitemap-')\n"
    "def run(b):raise StaleMerge('main avanzo')\n")
   own=types.SimpleNamespace(publication=types.SimpleNamespace(StaleMerge=Stale),allowed_path=lambda p:False,run=Mock())
   pub=texts._publisher_of(tree,own)
   self.assertTrue(pub.allowed_path('sitemap-libros-a.xml'))
   self.assertFalse(own.allowed_path('sitemap-libros-a.xml'))
   with self.assertRaises(Stale):pub.run('automation/reading-catalogue-textos-x')
   own.run.assert_not_called()
  with tempfile.TemporaryDirectory() as tmp:
   self.assertIs(texts._publisher_of(Path(tmp),own),own)
 def test_una_pr_que_espera_a_la_carga_sale_con_la_clase_del_bucle(self):
  ajena=type('PrAbierta',(TimeoutError,),{})
  principal=types.SimpleNamespace(publication=types.SimpleNamespace(StaleMerge=Stale,PrAbierta=ajena),run=Mock(side_effect=ajena('la carga sigue')))
  propio=types.SimpleNamespace(publication=types.SimpleNamespace(StaleMerge=Stale,PrAbierta=Abierta))
  with self.assertRaises(Abierta):texts._MainPublisher(propio,principal).run('automation/reading-catalogue-textos-x')
  with patch.object(texts,'load_module',return_value=propio),patch.object(texts,'_publish_once',side_effect=Abierta('la carga sigue')),patch('builtins.print'):
   self.assertEqual(texts.publish(Path('.')),texts.DEFERRED)


if __name__=='__main__':unittest.main()
