import contextlib,importlib.util,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reading_branch_retry import Repo,CATALOGUE,books,refresh as default_refresh
refresh=default_refresh
if os.environ.get('READING_REFRESH_TEST_MODULE'):
 spec=importlib.util.spec_from_file_location('before_refresh',os.environ['READING_REFRESH_TEST_MODULE'])
 refresh=importlib.util.module_from_spec(spec);spec.loader.exec_module(refresh)
import catalogo_amazon

class RecoveryTests(unittest.TestCase):
 def test_concurrent_book_additions_keep_main_and_pending_source_data(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-test'
   repo.bot_batch(branch)
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book')})
   self.assertEqual(refresh.carry(branch,root=repo.work),['nuevo1','nuevo2'])
   result=json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))
   self.assertEqual({b['id'] for b in result['libros']},set('abcdef')|{'main-book','nuevo1','nuevo2'})
   self.assertEqual((repo.work/'assets/reading-covers/nuevo1.webp').read_bytes(),bytes(range(256))*4)
   self.assertIn('9788400000000',(repo.work/'data/reading-intake-state.json').read_text())
   self.assertEqual((repo.work/'pagefind/index.txt').read_text(),'v1\n')
 def held_batch(self,repo,branch,base_held=(),main=None,state=True,extra_held=()):
  """Punto de guardado con un alta apartada (portada, autor, categoría y procedencia) y main en conflicto."""
  quarantine='data/reading-quarantine.json'
  if base_held:
   repo.main_moves({quarantine:json.dumps({'schema_version':1,'libros':list(base_held)})})
   repo.git('fetch','-q','origin')
  repo.git('switch','-q','-c',branch,'origin/main')
  data=json.loads(books('a','b','c','d','e','f'));data['libros'].append({'id':'otro'})
  data['categorias']=data.get('categorias',[])+[{'id':'cat-nueva'}]
  book={'id':'isbn-9780241838044','isbn13':'9780241838044','titulo':'Visual','autores':['Autor Nuevo'],'portada_local':'/assets/reading-covers/isbn-9780241838044.webp'}
  held={'libro':book,'categorias':['cat-nueva'],'motivo':'contrato','desde':'2026-11-29','ultimo_intento':'2026-11-29','huella':'h'}
  item={'estado_ingesta':'publicado','libro_id':book['id']}
  files={CATALOGUE:json.dumps(data),quarantine:json.dumps({'schema_version':1,'libros':[held,*extra_held]}),
         'data/reading-authors.json':json.dumps({'schema_version':1,'autores':[{'slug':'autor-nuevo','nombre':'Autor Nuevo'}]})}
  if state:
   files['data/reading-intake-state.json']=json.dumps({'schema_version':1,'items':{'isbn13:9780241838044':item}})
  repo.write(files)
  (repo.work/'assets/reading-covers').mkdir(parents=True,exist_ok=True)
  (repo.work/'assets/reading-covers/isbn-9780241838044.webp').write_bytes(b'portada')
  repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
  repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),**(main or {})})
  return held,item
 def recovered_held(self,repo):
  path=repo.work/'data/reading-quarantine.json'
  return json.loads(path.read_text(encoding='utf-8'))['libros'] if path.exists() else []
 def test_a_book_held_only_in_the_checkpoint_survives_a_conflicting_main(self):
  # CodeRabbit #1663: el punto reescrito lleva el alta en cuarentena, ya fuera del catálogo.
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-datos-2026-11-29-held'
   held,item=self.held_batch(repo,branch)
   self.assertEqual(refresh.carry(branch,root=repo.work),['otro'])
   self.assertEqual(self.recovered_held(repo),[held])
   data=json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))
   self.assertNotIn(held['libro']['id'],{b['id'] for b in data['libros']})
   self.assertIn('cat-nueva',{c['id'] for c in data['categorias']})
   self.assertEqual(json.loads((repo.work/'data/reading-intake-state.json').read_text())['items']['isbn13:9780241838044'],item)
   self.assertIn('autor-nuevo',(repo.work/'data/reading-authors.json').read_text())
   self.assertEqual((repo.work/'assets/reading-covers/isbn-9780241838044.webp').read_bytes(),b'portada')
 def test_main_decisions_about_a_held_book_win(self):
  quarantine='data/reading-quarantine.json'
  book={'id':'isbn-9780241838044','isbn13':'9780241838044'}
  mine={'libro':{**book,'titulo':'De main'},'categorias':[],'motivo':'main'}
  empty=json.dumps({'schema_version':1,'libros':[]})
  cases=(('held',(),{quarantine:json.dumps({'schema_version':1,'libros':[mine]})},[mine]),
         ('released',({'libro':book,'categorias':[]},),{quarantine:empty},[]))
  for name,base_held,main,expected in cases:
   with self.subTest(name),tempfile.TemporaryDirectory() as tmp:
    repo=Repo(tmp);branch='automation/reading-datos-2026-11-29-'+name
    self.held_batch(repo,branch,base_held,main)
    self.assertEqual(refresh.carry(branch,root=repo.work),['otro'])
    self.assertEqual(self.recovered_held(repo),expected)
 def test_a_held_book_without_provenance_is_reported_as_skipped(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-datos-2026-11-29-orphan'
   held,_=self.held_batch(repo,branch,state=False)
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['otro'])
   self.assertEqual(skipped,[held['libro']['id']])
   self.assertEqual(self.recovered_held(repo),[])
 def test_a_malformed_held_book_never_stops_the_recovery(self):
  # CodeRabbit #1663: la cuarentena guarda el libro tal cual llegó; `autores: null` tumbaba todo el lote.
  def entry(**changes):
   return {'libro':{'id':'malo','autores':['A'],**changes},'categorias':[],'motivo':'contrato','desde':'2026-11-29'}
  cases=[(entry(autores=None),'malo'),(entry(autores='Autor'),'malo'),(entry(autores=[['A']]),'malo'),
         (entry(isbn13=978),'malo'),(entry(editorial_catalogo_slug=['x']),'malo'),
         ({**entry(),'categorias':None},'malo'),({**entry(),'categorias':[{}]},'malo'),
         ({k:v for k,v in entry().items() if k!='desde'},'malo'),
         (entry(id=''),'apartado-sin-id'),(entry(id=None),'apartado-sin-id'),
         ({'libro':None},'apartado-sin-id'),(None,'apartado-sin-id')]
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-datos-2026-11-29-malformed'
   held,_=self.held_batch(repo,branch,extra_held=[bad for bad,_ in cases])
   with self.assertRaises(ValueError):
    refresh.carry(branch,root=repo.work)
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['otro'])
   self.assertEqual(skipped,[expected for _,expected in cases])
   self.assertEqual(self.recovered_held(repo),[held])
 def test_squashed_published_checkpoint_has_no_new_source_changes(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-squashed'
   repo.bot_batch(branch)
   # main contains the same published data through a different commit.
   commit=repo.git('commit-tree',branch+'^{tree}','-p','origin/main','-m','squashed publication')
   repo.git('push','-q','origin',commit+':refs/heads/main')
   self.assertIsNone(refresh.carry(branch,root=repo.work))
   self.assertEqual(repo.git('status','--porcelain'),'')
 def test_new_pending_candidates_survive_even_if_all_books_are_already_published(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-pending-only'
   repo.bot_batch(branch)
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','nuevo1','nuevo2','main-book')})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   state=json.loads((repo.work/'data/reading-intake-state.json').read_text())
   self.assertEqual(state['pending'],['9788400000000'])
   self.assertEqual(repo.git('diff','--name-only','HEAD'),'data/reading-intake-state.json')
 def test_published_state_does_not_reactivate_a_book_main_quarantined(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-held'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   book={'id':'isbn-9780241838044','isbn13':'9780241838044','titulo':'Visual'};data['libros'].append(book)
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'items':{'isbn13:9780241838044':{'estado_ingesta':'publicado','libro_id':book['id']}}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),'data/reading-quarantine.json':json.dumps({'libros':[{'libro':book}]})})
   self.assertIsNone(refresh.carry(branch,root=repo.work))
   self.assertEqual(repo.git('status','--porcelain'),'')
 def test_original_provenance_is_carried_and_other_records_are_not_replaced(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-evidence'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'));data['libros'].append({'id':'isbn-9780241838044','isbn13':'9780241838044','titulo':'Visual'})
   item={'estado_ingesta':'publicado','libro_id':'isbn-9780241838044','fuente':'original'}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':{'isbn13:9780241838044':item}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':{'keep':{'estado_ingesta':'pendiente','fuente':'main'}}})})
   self.assertEqual(refresh.carry(branch,root=repo.work),['isbn-9780241838044'])
   state=json.loads((repo.work/'data/reading-intake-state.json').read_text())
   self.assertEqual(state['items']['isbn13:9780241838044'],item)
   self.assertEqual(state['items']['keep']['fuente'],'main')
 def test_store_manifest_registrations_travel_with_recovered_books(self):
  # CodeRabbit #1495: una alta cuya portada vive en el almacén externo conserva su registro; main gana en los suyos.
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-store'
   store='data/reading-covers-store.json';base='https://example.github.io/portadas'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'));data['libros'].append({'id':'isbn-9780241838044','isbn13':'9780241838044','portada_local':'/assets/reading-covers/isbn-9780241838044.webp'})
   item={'estado_ingesta':'publicado','libro_id':'isbn-9780241838044'}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':{'isbn13:9780241838044':item}}),
               store:json.dumps({'base_url':base,'archivos':['isbn-9780241838044.webp','compartida.webp'],'sha256':{'isbn-9780241838044.webp':'1'*64,'compartida.webp':'2'*64}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),store:json.dumps({'base_url':base,'archivos':['compartida.webp','main.webp'],'sha256':{'compartida.webp':'3'*64,'main.webp':'4'*64}})})
   self.assertEqual(refresh.carry(branch,root=repo.work),['isbn-9780241838044'])
   manifest=json.loads((repo.work/store).read_text(encoding='utf-8'))
   self.assertEqual(manifest['archivos'],['compartida.webp','isbn-9780241838044.webp','main.webp'])
   self.assertEqual(manifest['sha256'],{'compartida.webp':'3'*64,'isbn-9780241838044.webp':'1'*64,'main.webp':'4'*64})
 def test_a_recovered_cover_keeps_the_store_it_lives_in(self):
  # Varios almacenes (25/11): la portada de una alta vive en el segundo; sin su número se serviría desde el primero (404).
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-25-store2'
   store='data/reading-covers-store.json';base='https://example.github.io/portadas';second=base+'-2'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'));data['libros'].append({'id':'isbn-9780241838044','isbn13':'9780241838044','portada_local':'/assets/reading-covers/isbn-9780241838044.webp'})
   item={'estado_ingesta':'publicado','libro_id':'isbn-9780241838044'}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':{'isbn13:9780241838044':item}}),
               store:json.dumps({'base_url':base,'archivos':['isbn-9780241838044.webp','vieja.webp'],'sha256':{'isbn-9780241838044.webp':'1'*64,'vieja.webp':'2'*64},
                                 'almacenes':[second],'almacen':{'isbn-9780241838044.webp':1}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   # main ya abrió otro almacén antes (CodeRabbit #1586): el número se recalcula en la lista de main, no se copia.
   third=base+'-3'
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),store:json.dumps({'base_url':base,'archivos':['vieja.webp','main3.webp'],'sha256':{'vieja.webp':'2'*64,'main3.webp':'5'*64},
                                                                                      'almacenes':[third],'almacen':{'main3.webp':1}})})
   self.assertEqual(refresh.carry(branch,root=repo.work),['isbn-9780241838044'])
   manifest=json.loads((repo.work/store).read_text(encoding='utf-8'))
   self.assertEqual(manifest['almacenes'],[third,second])
   self.assertEqual(manifest['almacen'],{'main3.webp':1,'isbn-9780241838044.webp':2})
 def test_a_legacy_manifest_without_digests_sets_its_books_aside_instead_of_failing(self):
  # #1500: el punto de guardado de una carga cuyo runner murió registró nombres sin huella y sin bytes subidos.
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-atascado-2026-11-20-legacy'
   store='data/reading-covers-store.json';base='https://example.github.io/portadas'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros']+=[{'id':'isbn-9780241838044','isbn13':'9780241838044','portada_local':'/assets/reading-covers/isbn-9780241838044.webp'},
                    {'id':'isbn-9780241838051','isbn13':'9780241838051'}]
   items={'isbn13:'+i[5:]:{'estado_ingesta':'publicado','libro_id':i} for i in ('isbn-9780241838044','isbn-9780241838051')}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':items}),
               store:json.dumps({'base_url':base,'archivos':['isbn-9780241838044.webp','isbn-9780241838044-320.webp']})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book')})
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['isbn-9780241838051'])
   self.assertEqual(skipped,['isbn-9780241838044'])
   ids={b['id'] for b in json.loads((repo.work/CATALOGUE).read_text())['libros']}
   self.assertIn('isbn-9780241838051',ids);self.assertNotIn('isbn-9780241838044',ids)
   manifest=repo.work/store
   self.assertTrue(not manifest.exists() or 'isbn-9780241838044.webp' not in json.loads(manifest.read_text(encoding='utf-8'))['archivos'])
 def test_legacy_names_main_already_proved_and_null_covers_do_not_block_recovery(self):
  # Codex #1501: un nombre que main registró con huella sí está probado; una portada null no rompe el apartado.
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-atascado-2026-11-20-proved'
   store='data/reading-covers-store.json';base='https://example.github.io/portadas'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros']+=[{'id':'isbn-9780241838044','isbn13':'9780241838044','portada_local':'/assets/reading-covers/isbn-9780241838044.webp'},
                    {'id':'isbn-9780241838051','isbn13':'9780241838051','portada_local':None},
                    {'id':'isbn-9780241838068','isbn13':'9780241838068','portada_local':None}]
   # CodeRabbit #1501: un alta con procedencia y sin portada (null) se traslada sin tumbar el lote.
   items={'isbn13:9780241838044':{'estado_ingesta':'publicado','libro_id':'isbn-9780241838044'},
          'isbn13:9780241838068':{'estado_ingesta':'publicado','libro_id':'isbn-9780241838068'}}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':items}),
               store:json.dumps({'base_url':base,'archivos':['isbn-9780241838044.webp','isbn-9780241838044-320.webp']})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   names=['isbn-9780241838044-320.webp','isbn-9780241838044.webp']
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),store:json.dumps({'base_url':base,'archivos':names,'sha256':{n:'5'*64 for n in names}})})
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['isbn-9780241838044','isbn-9780241838068'])
   self.assertEqual(skipped,['isbn-9780241838051'])
 def test_missing_provenance_fails_before_writing_a_conflicting_recovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-invalid'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'));data['libros'].append({'id':'isbn-9780241838044','isbn13':'9780241838044'})
   repo.write({CATALOGUE:json.dumps(data)});repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book')})
   with self.assertRaisesRegex(ValueError,'procedencia'):
    refresh.carry(branch,root=repo.work)
   self.assertEqual(repo.git('status','--porcelain'),'')

 def test_a_book_without_provenance_is_set_aside_and_the_rest_is_recovered(self):
  # CodeRabbit #1397: una sola alta sin procedencia no retira todo el punto de guardado.
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-12-mixed'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros']+= [{'id':'isbn-9780241838044','isbn13':'9780241838044'},{'id':'isbn-9780241838051','isbn13':'9780241838051'}]
   item={'estado_ingesta':'publicado','libro_id':'isbn-9780241838051'}
   repo.write({CATALOGUE:json.dumps(data),'data/reading-intake-state.json':json.dumps({'schema_version':1,'items':{'isbn13:9780241838051':item}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book')})
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['isbn-9780241838051'])
   self.assertEqual(skipped,['isbn-9780241838044'])
   ids={b['id'] for b in json.loads((repo.work/CATALOGUE).read_text())['libros']}
   self.assertIn('isbn-9780241838051',ids);self.assertNotIn('isbn-9780241838044',ids)
   self.assertIn('main-book',ids)

 def test_author_enrichment_and_its_reports_survive_a_conflicting_main(self):
  """Codex #1753: con choque solo viajaban autores nuevos; la foto de uno existente y el informe de Wikidata se perdían."""
  authors,wiki,links='data/reading-authors.json','data/reading-authors-wikidata.json','data/reading-author-links.json'
  def doc(*rows):return json.dumps({'schema_version':1,'autores':list(rows)})
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-datos-2026-12-03-autores'
   repo.main_moves({authors:doc({'slug':'ana','nombre':'Ana'},{'slug':'luis','nombre':'Luis','biografia_breve':'vieja'}),
                    wiki:json.dumps({'ana':{'busqueda':1}})})
   repo.git('fetch','-q','origin');repo.git('switch','-q','-c',branch,'origin/main')
   repo.write({authors:doc({'slug':'ana','nombre':'Ana','foto':{'src':'/assets/a.webp'}},{'slug':'luis','nombre':'Luis','biografia_breve':'de la carga'}),
               wiki:json.dumps({'ana':{'busqueda':2},'luis':{'fallida':True}}),links:json.dumps({'https://ana.example':{'estado':200}})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),
                    authors:doc({'slug':'ana','nombre':'Ana'},{'slug':'luis','nombre':'Luis','biografia_breve':'de main'})})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   result={a['slug']:a for a in json.loads((repo.work/authors).read_text(encoding='utf-8'))['autores']}
   self.assertEqual(result['ana']['foto'],{'src':'/assets/a.webp'})
   self.assertEqual(result['luis']['biografia_breve'],'de main')
   self.assertEqual(json.loads((repo.work/wiki).read_text(encoding='utf-8')),{'ana':{'busqueda':2},'luis':{'fallida':True}})
   self.assertIn('https://ana.example',(repo.work/links).read_text(encoding='utf-8'))
 def test_awards_read_on_both_sides_survive_a_conflicting_main(self):
  """Codex #3402: el mapa va dentro de «autores»; fusionado por fuera, los premios del origen se perdían enteros."""
  premios='data/reading-premios.json'
  def doc(**rows):return json.dumps({'autores':{s:{'qid':'Q1','premios':[{'premio':'Q2','anio':a,'obra':None,'refs':0}]} for s,a in rows.items()}})
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-datos-2026-12-29-premios'
   repo.main_moves({premios:doc(ana='1990')});repo.git('fetch','-q','origin');repo.git('switch','-q','-c',branch,'origin/main')
   repo.write({premios:doc(ana='1991',luis='2000')});repo.commit('source')
   repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book'),premios:doc(ana='1990',eva='2010')})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   self.assertEqual(json.loads((repo.work/premios).read_text(encoding='utf-8')),json.loads(doc(ana='1991',luis='2000',eva='2010')))
 def test_existing_book_updates_survive_a_conflicting_main(self):
  """#1312 (CodeRabbit): con choque, solo se trasladaban altas y los cambios de libros existentes se perdían."""
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-14-updates'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros'][0]['titulo']='A corregido';data['libros'][1]['titulo']='B de la carga'
   repo.write({CATALOGUE:json.dumps(data),'assets/reading-covers/a.webp':b'portada nueva'})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   moved=json.loads(books('a','b','c','d','e','f','main-book'));moved['libros'][1]['titulo']='B de main'
   repo.main_moves({CATALOGUE:json.dumps(moved)})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   result={b['id']:b['titulo'] for b in json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))['libros']}
   self.assertEqual(result['a'],'A corregido')
   self.assertEqual(result['b'],'B de main')
   self.assertIn('main-book',result)
   self.assertEqual((repo.work/'assets/reading-covers/a.webp').read_bytes(),b'portada nueva')
 def test_un_libro_que_cambian_la_carga_y_main_se_une_por_campos(self):
  """25/12: la carga traía la sinopsis y main el precio del mismo libro; al chocar se quedaba entero el de main."""
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-12-25-campos'
   base=json.loads(books('a','b','c','d','e','f'))
   base['libros'][0].update(sinopsis_breve='Corta',sinopsis_fuente_url='u0',formatos_compra=[],portada_local='/v.webp',portada_ancho=1)
   repo.main_moves({CATALOGUE:json.dumps(base)});repo.git('fetch','-q','origin')
   repo.git('switch','-q','-c',branch,'origin/main')
   carga=json.loads(json.dumps(base))
   carga['libros'][0].update(sinopsis_breve='Entera',sinopsis_completa='Entera y larga',sinopsis_fuente_url='u1',
                             formatos_compra=['de la carga'],portada_local='/assets/reading-covers/a-n.webp',portada_ancho=2)
   repo.write({CATALOGUE:json.dumps(carga),'assets/reading-covers/a-n.webp':b'nueva'})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   main=json.loads(json.dumps(base));main['libros'].append({'id':'main-book','titulo':'M'})
   main['libros'][0].update(formatos_compra=['de main'],peso_g=300)
   repo.main_moves({CATALOGUE:json.dumps(main)})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   a=next(b for b in json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))['libros'] if b['id']=='a')
   self.assertEqual((a['sinopsis_breve'],a['sinopsis_completa'],a['sinopsis_fuente_url']),('Entera','Entera y larga','u1'))
   self.assertEqual((a['formatos_compra'],a['peso_g']),(['de main'],300))
   self.assertEqual((a['portada_local'],a['portada_ancho']),('/assets/reading-covers/a-n.webp',2))
   self.assertEqual((repo.work/'assets/reading-covers/a-n.webp').read_bytes(),b'nueva')
 def test_los_campos_que_van_juntos_no_se_mezclan(self):
  """Si main cambió la fuente de la sinopsis, no se le pone el texto de la carga."""
  from reading_source_recovery import merge_book
  base={'id':'a','sinopsis_breve':'x','sinopsis_fuente_url':'u0'}
  self.assertEqual(merge_book(base,{**base,'sinopsis_breve':'carga'},{**base,'sinopsis_fuente_url':'main'}),(None,[]))
 def test_a_malformed_source_book_is_set_aside_and_the_rest_is_recovered(self):
  """Codex #1969: un libro del origen con `autores: null` (alta) o con forma rota (existente) tumbaba la
  recuperación entera; ahora se aparta y el resto viaja."""
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-12-08-malformed'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros'][0]['titulo']='A corregido';data['libros'][1]['autores']='No es lista'
   data['libros']+=[{'id':'roto','titulo':'Roto','autores':None},{'titulo':'Sin id'},{'id':'sano','titulo':'Sano','autores':['X']}]
   repo.write({CATALOGUE:json.dumps(data)})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   repo.main_moves({CATALOGUE:books('a','b','c','d','e','f','main-book')})
   skipped=[]
   self.assertEqual(refresh.carry(branch,root=repo.work,skipped=skipped),['sano'])
   self.assertEqual(set(skipped),{'b','roto','libro-sin-id'})
   result={b['id']:b for b in json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))['libros']}
   self.assertEqual(result['a']['titulo'],'A corregido')
   self.assertNotIn('autores',result['b'])
   self.assertNotIn('roto',result)
   self.assertIn('main-book',result)
 def test_a_category_removal_on_an_untouched_book_survives(self):
  """Codex #1969: solo viajaban relaciones nuevas; una baja de categoría se perdía y un punto de guardado con
  solo esa baja devolvía None (y se descartaba). Si main también cambió las relaciones del libro, main gana."""
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-12-08-removal'
   base=json.loads(books('a','b','c','d','e','f'));base['categorias']=[{'id':'c1'},{'id':'c2'}]
   base['libro_categorias']=[{'libro_id':'a','categoria_id':'c1'},{'libro_id':'a','categoria_id':'c2'},
                             {'libro_id':'b','categoria_id':'c1'},{'libro_id':'b','categoria_id':'c2'}]
   repo.main_moves({CATALOGUE:json.dumps(base)});repo.git('fetch','-q','origin')
   repo.git('switch','-q','-c',branch,'origin/main')
   source=json.loads(json.dumps(base))
   source['libro_categorias']=[r for r in base['libro_categorias'] if r['categoria_id']=='c1']
   repo.write({CATALOGUE:json.dumps(source)})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   moved=json.loads(json.dumps(base));moved['libros'].append({'id':'main-book','titulo':'M'})
   moved['libro_categorias'].append({'libro_id':'b','categoria_id':'c3'});moved['categorias'].append({'id':'c3'})
   repo.main_moves({CATALOGUE:json.dumps(moved)})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   result=json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))
   rel=lambda b:sorted(r['categoria_id'] for r in result['libro_categorias'] if r['libro_id']==b)
   self.assertEqual(rel('a'),['c1'])
   self.assertEqual(rel('b'),['c1','c2','c3'])
   self.assertIn('main-book',{b['id'] for b in result['libros']})
 def test_existing_book_dependencies_and_asset_only_changes_survive(self):
  """CodeRabbit #1320: editorial y categoría nuevas de un libro actualizado, y la portada nueva de un libro cuya
  ficha no cambió, se perdían al recuperar con choque."""
  with tempfile.TemporaryDirectory() as tmp:
   repo=Repo(tmp);branch='automation/reading-catalogue-2026-11-14-deps'
   repo.git('switch','-q','-c',branch,'origin/main')
   data=json.loads(books('a','b','c','d','e','f'))
   data['libros'][0]['editorial_catalogo_slug']='nueva';data['libros'][1]['titulo']='B de la carga'
   data['categorias']=[{'id':'cat-x'}];data['libro_categorias']=[{'libro_id':'a','categoria_id':'cat-x'}]
   repo.write({CATALOGUE:json.dumps(data),'assets/reading-covers/c.webp':b'portada de c',
               'assets/reading-covers/b.webp':b'portada de b','data/reading-publishers.json':json.dumps({'editoriales':[{'slug':'nueva','nombre':'Nueva'}]})})
   repo.commit('source');repo.git('push','-q','origin',branch);repo.git('switch','-q','--detach','origin/main')
   moved=json.loads(books('a','b','c','d','e','f','main-book'));moved['libros'][1]['titulo']='B de main'
   repo.main_moves({CATALOGUE:json.dumps(moved)})
   self.assertEqual(refresh.carry(branch,root=repo.work),[])
   result=json.loads((repo.work/CATALOGUE).read_text(encoding='utf-8'))
   self.assertEqual({b['id']:b.get('editorial_catalogo_slug') for b in result['libros']}['a'],'nueva')
   self.assertIn({'libro_id':'a','categoria_id':'cat-x'},result['libro_categorias'])
   publishers=json.loads((repo.work/'data/reading-publishers.json').read_text(encoding='utf-8'))
   self.assertEqual([p['slug'] for p in publishers['editoriales']],['nueva'])
   self.assertEqual((repo.work/'assets/reading-covers/c.webp').read_bytes(),b'portada de c')
   # b lo cambió main: su portada del origen no se trae.
   self.assertFalse((repo.work/'assets/reading-covers/b.webp').exists())

class CheckpointLifetimeTests(unittest.TestCase):
 def check(self,fail):
  with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
   order=[];root=Path(tmp)
   def run(branch):
    order.append('publish')
    if fail: raise RuntimeError('CI failed')
   patches=[(refresh,'ROOT',root),(refresh,'command',lambda *a:None),(refresh,'push',lambda *a,**k:None),(refresh,'bot_identity',lambda:None),
    (refresh.catalogue_store,'load',lambda p:{'libros':[]}),(catalogo_amazon,'reparar_local',lambda *a,**k:{}),
    (refresh,'read_json',lambda p:{'rss_enabled':False}),(refresh,'quarantine_summary',lambda *a:''),
    (refresh,'data_contract_failures',lambda *a:[]),(refresh,'contratos_antes_de_construir',lambda q:(q,None)),(refresh,'code_contract_failures',lambda *a:[]),(refresh,'drop_orphan_pages',lambda:None),(refresh.reading_quarantine,'apply',lambda *a:[]),
    (refresh.materializar,'construir',lambda *a,**k:None),(refresh.materializar,'comprobar',lambda *a,**k:None),
    (refresh.subprocess,'check_output',lambda *a,**k:' M data/reading-catalogue.json\n'),
    (refresh.git_estado,'rutas',lambda *a,**k:['data/reading-catalogue.json']),
    (refresh.git_estado,'preparar',lambda *a,**k:None),
    (refresh.publisher,'allowed_path',lambda p:True),(refresh.publisher,'run',run),
    (refresh.publisher.publication,'fresh_branch',lambda *a,**k:'automation/reading-catalogue-test'),
    (refresh.publisher.publication,'gh',lambda *a:None),(refresh,'drop_checkpoint',lambda b:order.append('drop'))]
   for owner,name,value in patches:stack.enter_context(patch.object(owner,name,value,create=name=='code_contract_failures'))
   if fail:
    with self.assertRaisesRegex(RuntimeError,'CI failed'):
     refresh.assemble({'new_books':['new'],'updated_books':[],'stats':{}},changed=True,checkpoint='saved')
    self.assertEqual(order,['publish'])
   else:
    refresh.assemble({'new_books':['new'],'updated_books':[],'stats':{}},changed=True,checkpoint='saved')
    self.assertEqual(order,['publish','drop'])
 def test_failed_publication_keeps_the_durable_checkpoint(self):self.check(True)
 def test_checkpoint_is_removed_only_after_verified_publication(self):self.check(False)

class QuarantineRoundsTests(unittest.TestCase):
 """Sin tope de rondas: se aparta mientras cada ronda nombre libros nuevos; repetir los mismos para la carga."""
 def run_rounds(self,rounds,apply=lambda *a,**k:[]):
  with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
   published=[];pending=list(rounds)
   def failures(*a):return [{'test':'contrato','libros':pending.pop(0)}] if pending else []
   patches=[(refresh,'ROOT',Path(tmp)),(refresh,'command',lambda *a:None),(refresh,'push',lambda *a,**k:None),(refresh,'bot_identity',lambda:None),
    (refresh,'read_json',lambda p:{'rss_enabled':False}),(refresh,'quarantine_summary',lambda *a:''),
    (refresh,'data_contract_failures',failures),(refresh,'contratos_antes_de_construir',lambda q:(q,None)),(refresh,'code_contract_failures',lambda *a:[]),(refresh,'drop_orphan_pages',lambda:None),
    (refresh.catalogue_store,'load',lambda p:{'libros':[]}),
    (catalogo_amazon,'reparar_local',lambda *a,**k:{}),
    (refresh.reading_quarantine,'split_flagged',lambda f,c:({b:'motivo' for b in f[0]['libros']},[])),
    (refresh.reading_quarantine,'apply',apply),
    (refresh.materializar,'construir',lambda *a,**k:None),(refresh.materializar,'comprobar',lambda *a,**k:None),
    (refresh.subprocess,'check_output',lambda *a,**k:' M data/reading-catalogue.json\n'),
    (refresh.git_estado,'rutas',lambda *a,**k:['data/reading-catalogue.json']),
    (refresh.git_estado,'preparar',lambda *a,**k:None),
    (refresh.publisher,'allowed_path',lambda p:True),(refresh.publisher,'run',lambda b:published.append(b)),
    (refresh.publisher.publication,'fresh_branch',lambda *a,**k:'automation/reading-catalogue-test'),
    (refresh.publisher.publication,'gh',lambda *a:None),(refresh,'drop_checkpoint',lambda b:None)]
   for owner,name,value in patches:stack.enter_context(patch.object(owner,name,value,create=name=='code_contract_failures'))
   refresh.assemble({'new_books':['new'],'updated_books':[],'stats':{}},changed=True,checkpoint='saved')
   return published
 def test_more_than_three_rounds_with_new_books_still_publish(self):
  self.assertEqual(len(self.run_rounds([['a'],['b'],['c'],['d'],['e']])),1)
 def test_a_published_book_that_cannot_change_sets_aside_the_new_one_it_names(self):
  # 27/12: el contrato nombraba a dos libros ya publicados que recomendaban un alta; revertirlos no hacía nada.
  with patch.object(refresh.reading_quarantine,'committed',lambda root:{'libros':[{'id':'viejo'}]}), \
    patch.object(refresh.catalogue_store,'load',lambda p:{'libros':[{'id':'viejo'},{'id':'isbn-9788419260451'},{'id':'isbn-9788419260444'}]}):
   named={'viejo':'recomienda otra edición de la misma obra: isbn-9788419260451'}
   self.assertEqual(list(refresh.altas_citadas(named,{'viejo':'x'})),['isbn-9788419260451'])
   self.assertEqual(refresh.altas_citadas(named,{'viejo':'x','isbn-9788419260451':'y'}),{})
   self.assertEqual(refresh.altas_citadas({'viejo':'sin sinopsis'},{}),{})
 def test_a_round_naming_the_same_books_stops_the_load(self):
  with self.assertRaisesRegex(RuntimeError,'no se resuelven apartando libros'):
   self.run_rounds([['a'],['a']])
 def test_a_repeated_book_the_quarantine_can_still_act_on_keeps_the_load_going(self):
  # 16/11: isbn-9791388205675 se repitió en la segunda ronda porque la primera solo pudo revertirlo (un dato
  # ajeno al contrato había cambiado); la segunda ronda ya lo encuentra idéntico a su versión publicada y
  # isolate() lo retira. Repetir el mismo libro no es «regla rota» mientras la cuarentena siga moviendo algo.
  calls=[]
  def apply(*a,**k):
   calls.append(None)
   # La 1ª llamada es la cuarentena inicial (antes del bucle) y la 2ª es la 1ª ronda: ninguna aparta nada
   # todavía. La 3ª es la ronda que repite «a» y por fin lo retira.
   return [] if len(calls)<3 else [{'libro':{'id':'a'},'motivo':'un solo módulo'}]
  self.assertEqual(len(self.run_rounds([['a'],['a']],apply=apply)),1)
  self.assertEqual(len(calls),3)
 def test_unrelated_quarantine_activity_does_not_mask_a_repeated_book_stuck(self):
  # La cuarentena puede seguir moviendo libros de noches anteriores (`held`) sin relación con el que se repite
  # aquí; que `apply` no devuelva una lista vacía no basta para creer que el repetido avanza.
  with self.assertRaisesRegex(RuntimeError,'no se resuelven apartando libros'):
   self.run_rounds([['a'],['a']],apply=lambda *a,**k:[{'libro':{'id':'otro-libro-en-cuarentena'},'motivo':'x'}])

 def test_a_repeated_book_already_held_the_same_way_is_not_progress(self):
  # R3-08 GPT (25/11): el repetido ya estaba apartado igual en la vuelta anterior; que siga en la lista de la
  # cuarentena no es avance y, sin parar, la vuelta se repetiría idéntica hasta el timeout del job.
  # apply() suma un intento en cada llamada: el contador no cuenta como cambio.
  vueltas=[]
  def apply(*a,**k):
   vueltas.append(None);return [{'libro':{'id':'a'},'motivo':'x','intentos':len(vueltas),'ultimo_intento':'2026-11-25'}]
  with self.assertRaisesRegex(RuntimeError,'no se resuelven apartando libros'):
   self.run_rounds([['a'],['a'],['a']],apply=apply)

if __name__=='__main__':unittest.main()
