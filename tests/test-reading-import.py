import copy
import importlib.util
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402

ROOT=Path(__file__).resolve().parents[1]
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/file)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
imp=module('reading_import_test','import-reading-sheet.py')
discovery=module('reading_discovery_test','discover-reading-books.py')
snapshot=json.loads((ROOT/'data/reading-sheet-snapshot.json').read_text(encoding='utf-8'))
review=json.loads((ROOT/'data/reading-import-review.json').read_text(encoding='utf-8'))
existing=catalogue_store.load(ROOT/'data/reading-catalogue.json')
data,report=imp.convert(snapshot,review,copy.deepcopy(existing),ROOT)
imp.temporadas_en_espera(existing)  # las de fichas ya publicadas las lleva la próxima carga
assert data==existing, imp.diferencia(existing,data)
assert len(data['libros'])==len(existing['libros']) and len(data['libro_categorias'])==len(existing['libro_categorias'])
# La hoja real ya no tiene libros (se borró el piloto hecho a mano): una fila sintética sin revisar entra como borrador.
headers=snapshot['sheets']['01_LIBROS'][0]
real=next(b for b in existing['libros'] if portada_provisional.en_la_web(b))
fields={'id':'LIB-9999','slug':'libro-de-la-hoja-de-prueba','titulo':real['titulo'],'autor':' | '.join(real['autores'])}
sheet_snapshot=copy.deepcopy(snapshot)
sheet_snapshot['sheets']['01_LIBROS']=[headers,[fields.get(h,'') for h in headers]]
unapproved=copy.deepcopy(review)
unapproved['reviews']={}
drafts,report=imp.convert(sheet_snapshot,unapproved,copy.deepcopy(existing),ROOT)
assert drafts['libros'][0]['id']=='lib-9999' and drafts['libros'][0]['estado']=='borrador' and report[0]['needs_review']
assert imp.builder.validate(drafts,ROOT)==[b for b in existing['libros'] if b['id'].startswith('isbn-') and portada_provisional.en_la_web(b)]
seen=set()
payload={'searchResult':{'items':[{'asin':'8498382378','itemInfo':{'title':{'displayValue':'Coraline'}}},{'asin':'bad'}]}}
assert len(discovery.candidates(payload,seen))==1
assert discovery.candidates(payload,seen)==[]
body=discovery.request_body('Salamandra','davidporto-21',1)
assert body['searchIndex']=='Books' and body['sortBy']=='NewestArrivals' and not any('image' in r for r in body['resources'])
assert discovery.is_pending_eligibility(403, {'message':'Your account does not currently meet the eligibility requirements.'})
assert not discovery.is_pending_eligibility(403, {'message':'Access denied'})
assert not discovery.is_pending_eligibility(401, {'message':'Your account does not currently meet the eligibility requirements.'})
try:
    discovery.candidates({'errors':[{'code':'NoCredentials'}]},set())
except ValueError:
    pass
else:
    raise AssertionError('Errores de API no deben aparentar una consulta correcta')
print('PASS importador Sheets, revisión previa, relaciones, fechas conservadoras y descubrimiento Amazon sin publicación.')
