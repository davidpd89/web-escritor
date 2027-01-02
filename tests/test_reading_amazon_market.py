"""Price identity, format, currency and expiry; no Amazon calls in CI tests."""
import copy
import io
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from reading_amazon_market import select_offers,refresh_offers,CreatorsPrices,money_cents,miss_reason,discover_page_formats,swatch_formats,discover_real_covers,page_cover_url,isbn10,store_prices,prune_foreign_editions,reconcile_edition_binding,cover_kind,AMAZON_COVER_BASIS,recheck_generated_covers,fallback_cover_urls
import reading_amazon_market
import tempfile

NOW=datetime(2026,10,21,10,tzinfo=timezone.utc)
BOOK={'id':'lib-1','titulo':'Coraline','autores':['Neil Gaiman'],
      'isbn13':'9788498382372','estado':'publicado','formato_edicion':'tapa-blanda'}


def response():
    return {'searchResult':{'items':[{'asin':'8498382378','itemInfo':{
        'title':{'displayValue':'Coraline (Spanish Edition)'},
        'byLineInfo':{'contributors':[{'name':'Neil Gaiman','role':'Author'}]},
        'externalIds':{'eans':{'displayValues':['9788498382372']}},
        'classifications':{'binding':{'displayValue':'Paperback'}}},
        'offersV2':{'listings':[{'condition':{'value':'New'},
            'availability':{'type':'IN_STOCK'},'price':{'money':{'amount':11.35,'currency':'EUR'},
                'savingBasis':{'money':{'amount':11.95,'currency':'EUR'}}}}]}}]}}


class AmazonPriceTests(unittest.TestCase):
    def test_verified_edition_and_exact_cents(self):
        offers=select_offers(BOOK,response(),'contrato-21',NOW)
        self.assertEqual(len(offers),1)
        self.assertEqual(offers[0]['precio_centimos'],1135)
        self.assertEqual(offers[0]['precio_referencia_centimos'],1195)
        self.assertEqual(offers[0]['formato'],'tapa-blanda')
        self.assertEqual(offers[0]['url'],'https://www.amazon.es/dp/8498382378?tag=contrato-21')
        self.assertEqual(offers[0]['caduca_en'],'2026-10-22T10:00:00Z')

    def test_la_disponibilidad_es_la_que_dice_amazon(self):
        for kind,salida,expected in [('IN_STOCK','2020-01-01','InStock'),('IN_STOCK_SCARCE','2020-01-01','InStock'),
                                     ('PREORDER','2027-05-01','PreOrder'),('AVAILABLE_DATE','2027-05-01','PreOrder'),
                                     ('AVAILABLE_DATE','2020-01-01','BackOrder'),('LEADTIME','2020-01-01',None)]:
            payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0]['availability']['type']=kind
            offers=select_offers(dict(BOOK,fecha_publicacion=salida),payload,'contrato-21',NOW)
            with self.subTest(kind,salida=salida):
                self.assertEqual([o.get('disponibilidad') for o in offers],[expected])

    def test_la_disponibilidad_de_ayer_no_acompana_al_precio_de_hoy(self):
        payload=response()
        book=dict(BOOK,formatos_compra=[])
        store_prices(book,select_offers(BOOK,payload,'contrato-21',NOW),'2026-10-21')
        self.assertEqual(book['formatos_compra'][0]['disponibilidad'],'InStock')
        payload['searchResult']['items'][0]['offersV2']['listings'][0]['availability']['type']='LEADTIME'
        store_prices(book,select_offers(BOOK,payload,'contrato-21',NOW),'2026-10-22')
        self.assertNotIn('disponibilidad',book['formatos_compra'][0])

    def test_creators_scarce_stock_spelling_keeps_the_price(self):
        # Creators escribe IN_STOCK_SCARCE («solo quedan 2»): ~10 % de las ofertas de una descarga real.
        for kind,expected in [('IN_STOCK_SCARCE',1),('INSTOCKSCARCE',1),('OUT_OF_STOCK',0),('UNAVAILABLE',0)]:
            payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0]['availability']['type']=kind
            self.assertEqual(len(select_offers(BOOK,payload,'contrato-21',NOW)),expected,kind)

    def test_wrong_isbn_author_title_or_unknown_binding_is_rejected(self):
        for field,value in [('title',{'displayValue':'Otro libro'}),
                            ('byLineInfo',{'contributors':[{'name':'Otra persona','role':'Author'}]}),
                            ('externalIds',{'eans':{'displayValues':['9788425374012']}}),
                            ('classifications',{'binding':{'displayValue':'Unknown'}})]:
            payload=response(); payload['searchResult']['items'][0]['itemInfo'][field]=value
            self.assertEqual(select_offers(dict(BOOK,formato_edicion=None),payload,'contrato-21',NOW),[])

    def test_exact_ean_with_untranslated_binding_preorder_date_or_collective_author_is_priced(self):
        # 08/11: 90 libros publicados sin ningún formato con precio. Tres causas de método con el EAN exacto:
        # encuadernación que no traducimos («Libro de cartón»), preventa AVAILABLE_DATE y «AA. VV.» por «Varios autores».
        payload=response(); payload['searchResult']['items'][0]['itemInfo']['classifications']={'binding':{'displayValue':'Libro de cartón'}}
        self.assertEqual([o['formato'] for o in select_offers(dict(BOOK,formato_edicion='tapa-dura'),payload,'contrato-21',NOW)],['tapa-dura'])
        payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0]['availability']['type']='AVAILABLE_DATE'
        self.assertEqual(len(select_offers(BOOK,payload,'contrato-21',NOW)),1)
        book=dict(BOOK,autores=['Varios autores'])
        for name in ('AA. VV.','AA.VV.','VV.AA.'):
            payload=response(); payload['searchResult']['items'][0]['itemInfo']['byLineInfo']={'contributors':[{'name':name,'role':'Author'}]}
            self.assertEqual(len(select_offers(book,payload,'contrato-21',NOW)),1,name)
        # «¡Ya es Navidad!»: Amazon solo acredita a la editorial.
        payload=response(); payload['searchResult']['items'][0]['itemInfo']['byLineInfo']={'contributors':[{'name':'Penguin Random House Grupo Editorial, S.A.U.','role':'Traductor'}]}
        self.assertEqual(len(select_offers(book,payload,'contrato-21',NOW)),1)
        payload['searchResult']['items'][0]['itemInfo']['title']={'displayValue':'Otro libro'}
        self.assertEqual(select_offers(book,payload,'contrato-21',NOW),[])
        payload=response(); payload['searchResult']['items'][0]['itemInfo']['byLineInfo']={'contributors':[{'name':'AA. VV.','role':'Author'}]}
        # Sin el EAN exacto, ni la encuadernación ni el autor colectivo bastan.
        payload['searchResult']['items'][0]['itemInfo']['externalIds']={'eans':{'displayValues':['9788425374012']}}
        self.assertEqual(select_offers(book,payload,'contrato-21',NOW),[])
        payload=response(); info=payload['searchResult']['items'][0]['itemInfo']
        info['classifications']={'binding':{'displayValue':'Libro de cartón'}}; info['externalIds']={'eans':{'displayValues':['9788425374012']}}
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[])
        # Un autor colectivo no vale por una persona concreta.
        payload=response(); payload['searchResult']['items'][0]['itemInfo']['byLineInfo']={'contributors':[{'name':'AA. VV.','role':'Author'}]}
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[])

    def test_exact_ean_tolerates_series_order_and_longer_names(self):
        # Con el EAN exacto: «Saga 1. Título» frente a «Título (Saga 1)», un segundo apellido
        # o el crédito como ilustrador no dejan el libro sin precio.
        book=dict(BOOK,titulo='Indomables 1. El despertar de la magia',autores=['Diego Arboleda'])
        for title,contributor in [('El despertar de la magia (Indomables 1)',{'name':'Diego Arboleda Rodríguez','role':'Author'}),
                                  ('Indomables 1: El despertar de la magia (Spanish Edition)',{'name':'Diego Arboleda','role':'Illustrator'})]:
            payload=response(); info=payload['searchResult']['items'][0]['itemInfo']
            info['title']={'displayValue':title}; info['byLineInfo']={'contributors':[contributor]}
            self.assertEqual(len(select_offers(book,payload,'contrato-21',NOW)),1,title)
            self.assertEqual(miss_reason(book,[payload]),'sin_oferta_nueva')

    def test_tolerance_needs_the_exact_ean(self):
        book=dict(BOOK,titulo='Indomables 1. El despertar de la magia',autores=['Diego Arboleda'])
        payload=response(); info=payload['searchResult']['items'][0]['itemInfo']
        info['title']={'displayValue':'El despertar de la magia (Indomables 1)'}
        info['byLineInfo']={'contributors':[{'name':'Diego Arboleda Rodríguez','role':'Author'}]}
        info['externalIds']={'eans':{'displayValues':['9788425374012']}}
        self.assertEqual(select_offers(book,payload,'contrato-21',NOW),[])
        # Ni con el EAN exacto pasa otro libro de la serie u otra persona con un nombre en común.
        for title,name in [('Indomables 2. El despertar de la magia','Diego Arboleda'),
                           ('Indomables 1. El despertar de la magia','Diego Pérez')]:
            payload=response(); info=payload['searchResult']['items'][0]['itemInfo']
            info['title']={'displayValue':title}; info['byLineInfo']={'contributors':[{'name':name,'role':'Author'}]}
            self.assertEqual(select_offers(book,payload,'contrato-21',NOW),[],title+name)

    def test_known_asin_of_another_edition_in_the_same_binding_is_not_priced(self):
        # «Mentiras y secretos» (Penguin Bolsillo) guardaba el ASIN de la rústica de Montena:
        # 18,95 € contra un PVP de 10,95 €. El ASIN conocido no basta si es otro ISBN-10.
        url='https://www.amazon.es/dp/8418057610?tag=contrato-21'
        book=dict(BOOK,formatos_compra=[{'formato':'tapa-blanda','url':url,'precio_centimos':1895}])
        payload=response(); item=payload['searchResult']['items'][0]
        item['asin']='8418057610'; item['itemInfo']['externalIds']={'eans':{'displayValues':['9788418057618']}}
        self.assertEqual(select_offers(book,payload,'contrato-21',NOW),[])
        self.assertEqual(prune_foreign_editions(book),1)
        self.assertEqual(book['formatos_compra'],[])
        # Otra encuadernación con otro ISBN sí es legítima (la tapa dura de una edición en rústica).
        other=dict(BOOK,formatos_compra=[{'formato':'tapa-dura','url':url}])
        self.assertEqual(prune_foreign_editions(other),0)
        own=dict(BOOK,formatos_compra=[{'formato':'tapa-blanda','url':'https://www.amazon.es/dp/8498382378'}])
        self.assertEqual(prune_foreign_editions(own),0)

    def test_known_asin_tolerates_reordered_title_but_not_other_edition_or_volume(self):
        # 08/11: 31 de 39 «Ver precio» tenían precio en la API; el filtro los tiraba por el título en otro orden.
        def priced(titulo,amazon_title,eans=(),name='Jeff Kinney',asin='B0TESTGREG',known=True):
            book=dict(BOOK,titulo=titulo,autores=['Jeff Kinney'],
                      formatos_compra=[{'formato':'ebook','url':f'https://www.amazon.es/dp/{asin}'}] if known else [])
            payload=response(); item=payload['searchResult']['items'][0]; info=item['itemInfo']
            item['asin']=asin; info['title']={'displayValue':amazon_title}
            info['byLineInfo']={'contributors':[{'name':name,'role':'Author'}]}
            info['externalIds']={'eans':{'displayValues':list(eans)}}
            info['classifications']['binding']['displayValue']='Versión Kindle'
            return len(select_offers(book,payload,'contrato-21',NOW))
        self.assertEqual(priced('Diario de Greg 21 - Montando un pollo','Montando un pollo: Diario de Greg 21'),1)
        self.assertEqual(priced('Alas de escarcha y oro (El canto del cisne)','Alas de escarcha y oro'),1)
        # La ficha de una edición especial agrupa la normal: su precio no es el de esta edición.
        self.assertEqual(priced('Perdiendo el control (edición especial)','Perdiendo el control (Windy City 1)'),0)
        self.assertEqual(priced('Neuromante (Edición especial)','Neuromante (NE)'),0)
        # Otro tomo de la serie con un ASIN mal guardado.
        self.assertEqual(priced('Mentiras y secretos (Perfectos mentirosos 2)','Perfectos mentirosos 1. Mentiras y secretos'),0)
        # Con su EAN exacto y el título bien, Amazon puede escribir el autor de otra manera.
        self.assertEqual(priced('Coraline','Coraline',eans=['9788498382372'],name='Editorial Salamandra'),1)
        self.assertEqual(priced('Coraline','Coraline',name='Editorial Salamandra'),0)
        # Un ASIN que no es de este libro sigue con el filtro estricto.
        self.assertEqual(priced('Diario de Greg 21 - Montando un pollo','Montando un pollo: Diario de Greg 21',known=False),0)

    def test_used_subscription_and_prime_prices_are_not_general_prices(self):
        for update in [{'condition':{'value':'Used'}},{'type':'SUBSCRIBEAND_SAVE'},
                       {'dealDetails':{'accessType':'PRIME_EXCLUSIVE'}},
                       {'availability':{'type':'OUTOFSTOCK'}}]:
            payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0].update(update)
            self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[])

    def test_only_eur_and_finite_decimal_amounts(self):
        for amount,currency in [('11,35','EUR'),(True,'EUR'),('nan','EUR'),('1.111','EUR'),(5,'USD'),(0,'EUR')]:
            self.assertIsNone(money_cents({'amount':amount,'currency':currency}))

    def test_prices_outside_the_published_range_are_dropped(self):
        for amount in [0.99,1000.01]:
            payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0]['price']['money']['amount']=amount
            self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[],amount)
        for amount,cents in [(1,100),(1000,100000)]:
            payload=response(); payload['searchResult']['items'][0]['offersV2']['listings'][0]['price']['money']['amount']=amount
            self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW)[0]['precio_centimos'],cents)

    def test_edition_specific_known_formats_keep_independent_prices(self):
        book=copy.deepcopy(BOOK)
        book['formatos_compra']=[{'formato':'ebook','url':'https://www.amazon.es/dp/B08CYCPBZN?tag=contrato-21'}]
        payload=response(); item=payload['searchResult']['items'][0]
        item['asin']='B08CYCPBZN'; item['itemInfo']['externalIds']={}
        item['itemInfo']['classifications']['binding']['displayValue']='Versión Kindle'
        self.assertEqual(select_offers(book,payload,'contrato-21',NOW)[0]['formato'],'ebook')

    def test_deal_never_outlives_its_actual_end(self):
        payload=response()
        listing=payload['searchResult']['items'][0]['offersV2']['listings'][0]
        listing['dealDetails']={'accessType':'ALL','endTime':'2026-10-21T11:00:00Z'}
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW)[0]['caduca_en'],'2026-10-21T11:00:00Z')
        listing['dealDetails']['endTime']='2026-10-21T09:00:00Z'
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[])

    def test_ineligible_account_stops_after_one_call_without_fake_refresh(self):
        calls=[]
        def unavailable(book):
            calls.append(book['id']); raise RuntimeError('pending_amazon_eligibility')
        market={'schema_version':1,'offers':[],'ratings':[]}
        result,stats=refresh_offers({'libros':[BOOK,dict(BOOK,id='lib-2')]},market,unavailable,'contrato-21',NOW)
        self.assertEqual(result,market)
        self.assertEqual(len(calls),1)
        self.assertEqual(stats['status'],'pending_amazon_eligibility')

    def test_odd_answer_for_one_book_does_not_stop_the_sweep(self):
        """R2-02/R2-05 GPT (26/11): un KeyError leyendo un libro o guardándolo aparta ese libro; el barrido sigue."""
        books=[dict(BOOK,id=f'lib-{i}',precios_amazon_revision='2026-10-01') for i in range(4)]
        real_read,real_store=reading_amazon_market.item_sales_rank,reading_amazon_market.store_prices
        def odd_rank(book,payload):
            if book['id']=='lib-1': raise KeyError('salesRank')
            return real_read(book,payload)
        def odd_store(book,offers,day):
            if book['id']=='lib-2': raise TypeError('precio raro')
            return real_store(book,offers,day)
        with patch.object(reading_amazon_market,'item_sales_rank',odd_rank),patch.object(reading_amazon_market,'store_prices',odd_store):
            _,stats=refresh_offers({'libros':books},{'offers':[]},lambda b:response(),'contrato-21',NOW,sweep_days=1)
        revised={b['id'] for b in books if b.get('precios_amazon_revision')==NOW.date().isoformat()}
        self.assertEqual(revised,{'lib-0','lib-3'})
        self.assertNotIn('status',stats)
        self.assertEqual(sorted(f['book_id'] for f in stats['failures']),['lib-1','lib-2'])
        self.assertFalse(books[2].get('formatos_compra'),'un guardado a medias no deja precios sin fecha')

    def test_chained_batch_does_not_reprice_what_was_revised_today(self):
        calls=[]
        def provider(book):
            calls.append(book['id']); return response()
        today=NOW.date().isoformat()
        books=[dict(BOOK,id='hoy',precios_amazon_revision=today),dict(BOOK,id='ayer',precios_amazon_revision='2026-10-20')]
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW,sweep_days=1)
        self.assertEqual(calls,['ayer'])

    def test_real_eligibility_error_is_classified_without_leaking_credentials(self):
        client=CreatorsPrices('private-client','private-secret','contrato-21')
        error=HTTPError('https://api.amazon.co.uk/auth/o2/token',403,'Forbidden',{},
                        io.BytesIO(b'{"message":"Your account does not currently meet the eligibility requirements."}'))
        with patch('reading_amazon_market.urlopen',side_effect=error):
            with self.assertRaisesRegex(RuntimeError,'^pending_amazon_eligibility$'):
                client.post('https://api.amazon.co.uk/auth/o2/token',{})

    def test_amazon_detail_url_is_kept_only_with_our_tag_and_asin(self):
        payload=response(); item=payload['searchResult']['items'][0]
        item['detailPageURL']='https://www.amazon.es/dp/8498382378?tag=contrato-21&linkCode=ogi&th=1&psc=1'
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW)[0]['url'],item['detailPageURL'])
        for other in ['https://www.amazon.es/dp/8498382378?tag=otro-21&linkCode=ogi',
                      'https://www.amazon.es/dp/B000000000?tag=contrato-21',
                      'https://evil.example/dp/8498382378?tag=contrato-21',None]:
            item['detailPageURL']=other
            self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW)[0]['url'],
                             'https://www.amazon.es/dp/8498382378?tag=contrato-21')

    def test_throttling_waits_and_retries_before_giving_up(self):
        client=CreatorsPrices('id','secret','contrato-21')
        def throttled():
            return HTTPError('https://creatorsapi.amazon/catalog/v1/searchItems',429,'Too Many Requests',{},
                             io.BytesIO(b'{"retryAfterSeconds":3}'))
        ok=io.BytesIO(b'{"searchResult":{"items":[]}}')
        with patch('reading_amazon_market.time.sleep') as sleep,\
             patch('reading_amazon_market.urlopen',side_effect=[throttled(),throttled(),ok]):
            self.assertEqual(client.post('https://creatorsapi.amazon/catalog/v1/searchItems',{}),{'searchResult':{'items':[]}})
        self.assertIn(3.0,[c.args[0] for c in sleep.call_args_list])
        with patch('reading_amazon_market.time.sleep'),\
             patch('reading_amazon_market.urlopen',side_effect=[throttled() for _ in range(4)]):
            with self.assertRaisesRegex(RuntimeError,'^Amazon Creators HTTP 429$'):
                client.post('https://creatorsapi.amazon/catalog/v1/searchItems',{})


def kindle(title='Coraline',language='Español',asin='B08CYCPBZN',amount=6.64):
    payload=response(); item=payload['searchResult']['items'][0]
    item.update(asin=asin)
    item['itemInfo'].update(title={'displayValue':title},externalIds={},
                            classifications={'binding':{'displayValue':'Versión Kindle'}},
                            contentInfo={'languages':{'displayValues':[{'displayValue':language,'type':'Publicado'}]}})
    item['offersV2']['listings'][0]['price']={'money':{'amount':amount,'currency':'EUR'}}
    return payload


class AmazonFormatDiscoveryTests(unittest.TestCase):
    def test_own_isbn10_binding_from_amazon_overrides_publisher_template(self):
        # Anagrama declares Paperback in every JSON-LD: «Tres cuentos» is a hardcover on Amazon.
        book={'id':'isbn-9788433951168','isbn13':'9788433951168','formato_edicion':'tapa-blanda',
              'edicion':'Tapa blanda · Editorial Anagrama',
              'descripcion_breve':'Tres cuentos, de Truman Capote. Edición de Editorial Anagrama en castellano, en tapa blanda. Consta de 112 páginas.',
              'formatos_compra':[{'formato':'tapa-dura','url':'https://www.amazon.es/dp/8433951165?tag=x'},
                                 {'formato':'ebook','url':'https://www.amazon.es/dp/B0BDT8LG7S?tag=x'}]}
        self.assertTrue(reconcile_edition_binding(book))
        self.assertEqual(book['formato_edicion'],'tapa-dura')
        self.assertEqual(book['edicion'],'Tapa dura · Editorial Anagrama')
        self.assertIn('en tapa dura.',book['descripcion_breve'])
        self.assertFalse(reconcile_edition_binding(book))
        # Another ISBN-10 in the other binding is another edition: it never rewrites this one.
        other={**book,'formato_edicion':'tapa-blanda','formatos_compra':[{'formato':'tapa-dura','url':'https://www.amazon.es/dp/847888579X'}]}
        self.assertFalse(reconcile_edition_binding(other))

    def test_report_says_why_a_book_still_has_no_offer(self):
        empty={'searchResult':{'items':[]}}
        self.assertEqual(miss_reason(BOOK,[empty]),'sin_resultados')
        self.assertEqual(miss_reason(BOOK,[kindle('Otra cosa')]),'titulo_distinto')
        other=response(); other['searchResult']['items'][0]['itemInfo']['byLineInfo']['contributors'][0]['name']='Otra Persona'
        self.assertEqual(miss_reason(BOOK,[empty,other]),'autor_distinto')
        print_no_isbn=response(); print_no_isbn['searchResult']['items'][0]['itemInfo']['externalIds']={}
        self.assertEqual(miss_reason(BOOK,[print_no_isbn]),'sin_isbn_ni_edicion_digital')
        no_listing=response(); no_listing['searchResult']['items'][0]['offersV2']={'listings':[]}
        self.assertEqual(miss_reason(BOOK,[no_listing]),'sin_oferta_nueva')
        book=dict(BOOK,formatos_compra=[])
        _,stats=refresh_offers({'libros':[book]},{'offers':[]},lambda b:no_listing,'contrato-21',NOW)
        self.assertEqual(stats['sin_oferta'],[{'book_id':'lib-1','motivo':'sin_oferta_nueva'}])
        _,stats=refresh_offers({'libros':[dict(BOOK,formatos_compra=[])]},{'offers':[]},lambda b:response(),'contrato-21',NOW)
        self.assertEqual(stats['sin_oferta'],[])

    def test_spanish_kindle_without_isbn_is_accepted_by_exact_title(self):
        offers=select_offers(BOOK,kindle('Coraline (Edición ilustrada)'),'contrato-21',NOW)
        self.assertEqual([(o['formato'],o['precio_centimos']) for o in offers],[('ebook',664)])

    def test_other_language_or_longer_title_is_not_our_edition(self):
        self.assertEqual(select_offers(BOOK,kindle(language='Inglés'),'contrato-21',NOW),[])
        self.assertEqual(select_offers(BOOK,kindle('Coraline y la otra madre'),'contrato-21',NOW),[])
        payload=kindle(); payload['searchResult']['items'][0]['itemInfo']['classifications']['binding']['displayValue']='Tapa blanda'
        self.assertEqual(select_offers(BOOK,payload,'contrato-21',NOW),[],'una edición impresa exige ISBN')

    def test_prices_are_stored_per_format_and_kept_until_a_new_one_arrives(self):
        class Provider:
            def __init__(self): self.discovered=0
            def __call__(self,book): return response()
            def discover(self,book):
                self.discovered+=1
                return kindle()
        book=dict(BOOK,formatos_compra=[])
        catalogue={'libros':[book]}
        provider=Provider()
        market,stats=refresh_offers(catalogue,{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(market,{'offers':[]},'los precios viven en el catálogo, no en market')
        self.assertEqual([(o['formato'],o['precio_centimos'],o['url']) for o in book['formatos_compra']],
                         [('tapa-blanda',1135,'https://www.amazon.es/dp/8498382378?tag=contrato-21'),
                          ('ebook',664,'https://www.amazon.es/dp/B08CYCPBZN?tag=contrato-21')])
        self.assertEqual((stats['requests'],stats['formats_added'],book['precios_amazon_revision']),(2,2,'2026-10-21'))
        # Weeks later Amazon returns nothing: the published prices stay.
        refresh_offers(catalogue,market,lambda b:{'searchResult':{'items':[]}},'contrato-21',NOW+timedelta(days=30))
        self.assertEqual([o['precio_centimos'] for o in book['formatos_compra']],[1135,664])
        # A new price replaces the old one; the verified edition is not swapped for another ASIN.
        refresh_offers(catalogue,market,lambda b:kindle(amount=5.99),'contrato-21',NOW+timedelta(days=31))
        self.assertEqual(book['formatos_compra'][1]['precio_centimos'],599)
        refresh_offers(catalogue,market,lambda b:kindle(asin='B000000000',amount=1.99),'contrato-21',NOW+timedelta(days=32))
        self.assertEqual(book['formatos_compra'][1]['precio_centimos'],599)

    def test_nightly_sweep_covers_the_catalogue_oldest_first(self):
        many={'libros':[dict(BOOK,id=f'lib-{i}',formatos_compra=[]) for i in range(70)]}
        _,stats=refresh_offers(many,{'offers':[]},lambda b:response(),'contrato-21',NOW)
        self.assertEqual(stats['updated'],70,'los libros sin precio entran todos la primera noche')
        seen=[]
        for night in range(1,8):
            _,stats=refresh_offers(many,{'offers':[]},lambda b:(seen.append(b['id']) or response()),
                                   'contrato-21',NOW+timedelta(days=night))
            self.assertEqual(stats['attempted'],10,'70 libros en un barrido de 7 noches: 10 por noche')
        self.assertEqual(sorted(seen),sorted(b['id'] for b in many['libros']),'cada libro una vez por barrido')
        _,stats=refresh_offers(many,{'offers':[]},lambda b:response(),'contrato-21',NOW,budget=3)
        self.assertEqual(stats['requests'],3,'nunca por encima del límite de Amazon')

    def test_books_coming_out_soon_are_priced_every_night(self):
        many={'libros':[dict(BOOK,id=f'lib-{i}',formatos_compra=[],fecha_publicacion='2026-09-01') for i in range(70)]}
        refresh_offers(many,{'offers':[]},lambda b:response(),'contrato-21',NOW)
        many['libros'][40]['fecha_publicacion']='2026-10-23'
        many['libros'][41]['fecha_publicacion']='2026-10-30'
        for night in (1,2):
            seen=[]
            refresh_offers(many,{'offers':[]},lambda b:(seen.append(b['id']) or response()),
                           'contrato-21',NOW+timedelta(days=night))
            self.assertIn('lib-40',seen,'sale en los próximos días: precio de esta noche')
            self.assertNotIn('lib-41',seen,'sale dentro de semanas: espera su turno')
            self.assertEqual(len(seen),len(set(seen)))

    def test_books_without_ebook_are_searched_in_the_kindle_store(self):
        # Ten results across all departments miss the Kindle of a saga's fourth volume.
        class Provider:
            def __init__(self): self.searched=[]
            def __call__(self,book): return response()
            def discover(self,book): self.searched.append(book['id']); return {'searchResult':{'items':[]}}
        books=[dict(BOOK,id=f'lib-{i}',precios_amazon_revision='2026-10-20',formatos_amazon_buscados='2026-10-20',formatos_compra=[{'formato':'tapa-blanda'}]) for i in range(14)]
        # An entry without url (written by hand) is no ASIN, not the end of the night.
        books[9].pop('formatos_amazon_buscados')
        provider=Provider()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(provider.searched,['lib-9'],'el libro sin buscar no espera a su turno de precio')

    def test_known_asins_are_priced_ten_per_request_and_formats_searched_once(self):
        class Provider:
            def __init__(self): self.calls=[]
            def __call__(self,book): self.calls.append('isbn'); return response()
            def discover(self,book): self.calls.append('discover'); return {'searchResult':{'items':[]}}
            def items(self,asins):
                self.calls.append(len(asins))
                payload=response(); item=payload['searchResult']['items'][0]
                def priced(a):
                    clone=copy.deepcopy(item); clone['asin']=a
                    clone['itemInfo']['classifications']['binding']['displayValue']='Hardcover' if a.startswith('84983824') else 'Paperback'
                    return clone
                return {'itemsResult':{'items':[priced(a) for a in asins]}}
        # ASIN ficticios: sin formato_edicion no se toman por otra edición de la misma encuadernación.
        books=[dict(BOOK,id=f'lib-{i}',isbn13='9788498382372',formato_edicion=None,formatos_compra=[
            {'formato':'tapa-blanda','url':f'https://www.amazon.es/dp/84983823{i:02d}?tag=contrato-21'},
            {'formato':'tapa-dura','url':f'https://www.amazon.es/dp/84983824{i:02d}?tag=contrato-21'}]) for i in range(10)]
        provider=Provider()
        _,stats=refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(provider.calls.count('isbn'),0,'con ASIN no hace falta buscar por ISBN')
        self.assertEqual([c for c in provider.calls if isinstance(c,int)],[10,10],'20 ASIN en 2 peticiones')
        self.assertEqual(stats['requests'],12,'10 búsquedas de formatos + 2 lotes')
        self.assertTrue(all(o.get('precio_centimos')==1135 for b in books for o in b['formatos_compra']),
                        'cada formato recibe el precio de su propio ASIN dentro del lote')
        provider.calls.clear()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW+timedelta(days=7),sweep_days=1)
        self.assertNotIn('discover',provider.calls,'la búsqueda de formatos no se repite cada noche')
        provider.calls.clear()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW+timedelta(days=91),sweep_days=1)
        self.assertEqual(provider.calls.count('discover'),10,'se vuelve a buscar a los 90 días')

    def test_books_without_any_offer_search_formats_weekly(self):
        class Provider:
            def __init__(self): self.calls=[]
            def __call__(self,book): self.calls.append('isbn'); return {'searchResult':{'items':[]}}
            def discover(self,book): self.calls.append('discover'); return {'searchResult':{'items':[]}}
        books=[dict(BOOK,id='lib-sin',formatos_compra=[])]
        provider=Provider()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW)
        provider.calls.clear()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW+timedelta(days=1),sweep_days=1)
        self.assertEqual(provider.calls,['isbn'],'el papel se pide cada noche; la búsqueda por título, no')
        provider.calls.clear()
        refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW+timedelta(days=7),sweep_days=1)
        self.assertEqual(provider.calls,['isbn','discover'],'sin ninguna oferta no se esperan 90 días para buscar por título')

    def test_books_without_asin_go_by_isbn10_in_the_shared_batch_and_979_by_search(self):
        class Provider:
            def __init__(self): self.calls=[]
            def __call__(self,book): self.calls.append(('isbn',book['isbn13'])); return {}
            def items(self,asins):
                self.calls.append(('items',list(asins)))
                return {'itemsResult':{'items':[i for i in response()['searchResult']['items'] if i['asin'] in asins]}}
        coraline=dict(BOOK,formatos_compra=[],formatos_amazon_buscados='2026-10-20')
        nuevo=dict(BOOK,id='lib-979',isbn13='9791387500009',formatos_compra=[])
        provider=Provider()
        _,stats=refresh_offers({'libros':[coraline,nuevo]},{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(provider.calls,[('isbn','9791387500009'),('items',['8498382378'])],
                         'el 978 sin ASIN entra en getItems por su ISBN-10; el 979 no tiene ISBN-10 y se busca')
        self.assertEqual([(o['formato'],o['precio_centimos']) for o in coraline['formatos_compra']],[('tapa-blanda',1135)])
        self.assertEqual(stats['requests'],2)
        provider.calls.clear()
        later=dict(BOOK,id='lib-otra',formatos_compra=[],formatos_amazon_buscados='2026-10-14')
        refresh_offers({'libros':[later]},{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(provider.calls,[('isbn','9788498382372'),('items',['8498382378'])],
                         'en su noche semanal también se busca: el ISBN-10 puede existir sin oferta y venderse con otro ASIN')

    def test_asins_of_different_books_fill_batches_of_ten(self):
        class Provider:
            def __init__(self): self.batches=[]
            def __call__(self,book): raise AssertionError('con ASIN no se busca')
            def items(self,asins): self.batches.append(len(asins)); return {'itemsResult':{'items':[]}}
        books=[dict(BOOK,id=f'lib-{i}',formato_edicion=None,formatos_compra=[
            {'formato':f,'url':f'https://www.amazon.es/dp/84983{i:03d}{n}0?tag=contrato-21'}
            for n,f in enumerate(('tapa-blanda','ebook','audiolibro'))]) for i in range(7)]
        provider=Provider()
        _,stats=refresh_offers({'libros':books},{'offers':[]},provider,'contrato-21',NOW)
        self.assertEqual(provider.batches,[10,10,1],'21 ASIN de 7 libros: 3 peticiones (antes, 1 por cada 5 libros a medias)')

    @patch.object(reading_amazon_market,'PRICE_GROUP',5)
    def test_a_cut_off_night_still_moves_the_sweep_forward(self):
        many={'libros':[dict(BOOK,id=f'lib-{i}',formatos_compra=[]) for i in range(20)]}
        _,stats=refresh_offers(many,{'offers':[]},lambda b:response(),'contrato-21',NOW,budget=7)
        self.assertEqual(stats['updated'],5,'el primer grupo queda guardado')
        _,stats=refresh_offers(many,{'offers':[]},lambda b:response(),'contrato-21',NOW+timedelta(days=1),budget=7)
        self.assertEqual({b['id'] for b in many['libros'] if b.get('precios_amazon_revision')=='2026-10-22'},
                         {f'lib-{i}' for i in range(5,10)},'la noche siguiente sigue por los pendientes')

    def test_a_book_amazon_does_not_list_does_not_stop_the_sweep(self):
        # HTTP 200 with only errors cut the whole night after five books.
        many={'libros':[dict(BOOK,id=f'lib-{i}',formatos_compra=[]) for i in range(12)]}
        def provider(book):
            return {'errors':[{'code':'NoResults','message':'No results'}]} if book['id']=='lib-0' else response()
        _,stats=refresh_offers(many,{'offers':[]},provider,'contrato-21',NOW)
        self.assertNotIn('status',stats)
        self.assertEqual(stats['updated'],12)
        self.assertEqual(stats['errores_amazon'],{'NoResults':1})
        self.assertEqual([m['book_id'] for m in stats['sin_oferta']],['lib-0'])
        self.assertTrue(all(b.get('formatos_compra') for b in many['libros'][1:]))


SWATCH_PAGE=('<ul><li id="tmm-grid-swatch-KINDLE" class="a-column swatchElement unselected"><a href="/Coraline/dp/B00EBOOK01/ref=tmm">Kindle</a></li>'
             '<li id="tmm-grid-swatch-AUDIO_DOWNLOAD" class="a-column swatchElement unselected"><a href="/dp/B0AUDIO001?ref=tmm">Audiolibro</a></li>'
             '<li id="tmm-grid-swatch-PAPERBACK" class="a-column swatchElement selected"><a href="javascript:void(0)">Tapa blanda</a></li></ul>')


class ReleaseRediscoveryTests(unittest.TestCase):
    """Kindle y audiolibro se dan de alta al salir: buscados antes de la salida se vuelven a buscar ese día
    y a las dos semanas, no a los 90 días («Los fuegos de Diciembre», 10/12)."""
    needs=staticmethod(reading_amazon_market.needs_discovery)

    def setUp(self):
        # El cambio de método (12/12) tiene sus propios tests: aquí solo cuentan los hitos de salida.
        patcher=patch.object(reading_amazon_market,'DISCOVERY_METHOD_DAY',datetime(2000,1,1).date())
        patcher.start(); self.addCleanup(patcher.stop)

    def book(self,searched,published='2026-12-10',formats=('tapa-dura','ebook')):
        return dict(BOOK,fecha_publicacion=published,formatos_amazon_buscados=searched,
                    formatos_compra=[{'formato':f} for f in formats])

    def at(self,day):
        return datetime.fromisoformat(day+'T22:00:00+00:00')

    def test_searched_before_release_is_searched_again_on_release_day(self):
        b=self.book('2026-11-03')
        self.assertFalse(self.needs(b,self.at('2026-12-09')),'antes de salir no hay nada nuevo que buscar')
        self.assertTrue(self.needs(b,self.at('2026-12-10')))

    def test_second_search_two_weeks_after_release_and_then_the_usual_wait(self):
        b=self.book('2026-12-10')
        self.assertFalse(self.needs(b,self.at('2026-12-23')))
        self.assertTrue(self.needs(b,self.at('2026-12-24')))
        b['formatos_amazon_buscados']='2026-12-24'
        self.assertFalse(self.needs(b,self.at('2027-01-30')),'tras los dos hitos vuelve la espera de 90 días')

    def test_complete_or_undated_books_are_not_searched_by_release(self):
        # Completo = los cuatro formatos (16/12): con solo los dos digitales falta la otra edición en papel.
        self.assertFalse(self.needs(self.book('2026-11-03',formats=('tapa-blanda','tapa-dura','ebook','audiolibro')),self.at('2026-12-10')))
        self.assertTrue(self.needs(self.book('2026-11-03',formats=('tapa-blanda','ebook','audiolibro')),self.at('2026-12-10')))
        self.assertFalse(self.needs(self.book('2026-11-03',published='2026'),self.at('2026-12-10')))
        self.assertFalse(self.needs(self.book('2026-11-03',published=None),self.at('2026-12-10')))


class EanBindingTests(unittest.TestCase):
    def test_979_book_priced_in_another_binding_adopts_amazons_binding(self):
        # Sin ISBN-10 (979) reconcile_edition_binding no actuaba: «Tapa blanda: Ver precio» con el precio en la tapa dura.
        book={**BOOK,'isbn13':'9791387922429','formato_edicion':'tapa-blanda','edicion':'Tapa blanda · Acantilado','formatos_compra':[]}
        payload=response()
        item=payload['searchResult']['items'][0]
        item['asin']='B0ABCDEFGH'
        item['itemInfo']['externalIds']['eans']['displayValues']=['9791387922429']
        item['itemInfo']['classifications']['binding']['displayValue']='Hardcover'
        offers=select_offers(book,payload,'contrato-21',NOW)
        store_prices(book,offers,'2026-10-21')
        self.assertEqual(book['formato_edicion'],'tapa-dura')
        self.assertEqual(book['edicion'],'Tapa dura · Acantilado')
        self.assertEqual([(o['formato'],o['precio_centimos']) for o in book['formatos_compra']],[('tapa-dura',1135)])

    def test_a_priced_own_format_is_not_replaced(self):
        book={**BOOK,'isbn13':'9791387922429','formatos_compra':[{'formato':'tapa-blanda','url':'https://www.amazon.es/dp/B0AAAAAAAA','precio_centimos':900}]}
        self.assertFalse(reading_amazon_market.adopt_ean_binding(book,[{'formato':'tapa-dura','ean_exacto':True}]))


class AmazonPageFormatTests(unittest.TestCase):
    def test_swatches_map_to_formats_and_selected_is_own_asin(self):
        self.assertEqual(swatch_formats(SWATCH_PAGE,'8498382378'),
                         {'ebook':'B00EBOOK01','audiolibro':'B0AUDIO001','tapa-blanda':'8498382378'})

    def test_missing_formats_are_added_without_price(self):
        book={**BOOK,'formatos_compra':[{'formato':'tapa-blanda','url':'https://www.amazon.es/dp/8498382378?tag=davidporto-21'}]}
        stats=discover_page_formats({'libros':[book]},lambda url:SWATCH_PAGE,'davidporto-21',NOW)
        self.assertEqual(stats['formats_added'],2)
        self.assertEqual([o['formato'] for o in book['formatos_compra']],['tapa-blanda','ebook','audiolibro'])
        self.assertNotIn('precio_centimos',book['formatos_compra'][2])
        self.assertEqual(book['formatos_pagina_buscados'],'2026-10-21')
        # Not asked again until the rediscovery window passes.
        self.assertEqual(discover_page_formats({'libros':[book]},lambda url:SWATCH_PAGE,'davidporto-21',NOW)['checked'],0)

    def test_bot_check_page_stops_the_run(self):
        books=[{**BOOK,'id':f'lib-{i}','formatos_compra':[{'formato':'tapa-blanda','url':'https://www.amazon.es/dp/8498382378'}]} for i in range(3)]
        calls=[]
        stats=discover_page_formats({'libros':books},lambda url:calls.append(url) or '<form action="/errors/validateCaptcha">',
                                    'davidporto-21',NOW)
        self.assertEqual((stats['blocked'],len(calls)),(1,1))
        self.assertNotIn('formatos_pagina_buscados',books[0])

    def test_book_without_verified_asin_reads_its_isbn10_page(self):
        # «Enviado Especial» (978-607, agotado en la API): sin precio no había ASIN verificado y su ficha, con tapa dura,
        # Kindle y audio, nunca se leyó. Ahora se lee la ficha del ISBN-10 y salen los formatos.
        book={**BOOK,'formatos_compra':[]}
        urls=[]
        page='<span id="productTitle"> %s </span>'%book['titulo']+SWATCH_PAGE
        stats=discover_page_formats({'libros':[book]},lambda url:urls.append(url) or page,'davidporto-21',NOW)
        self.assertEqual(urls,['https://www.amazon.es/dp/'+isbn10(book['isbn13'])])
        self.assertEqual(stats['formats_added'],3)
        self.assertEqual({o['formato'] for o in book['formatos_compra']},{'tapa-blanda','ebook','audiolibro'})

    def test_isbn10_page_of_another_work_adds_nothing(self):
        book={**BOOK,'formatos_compra':[]}
        page='<span id="productTitle"> Un libro completamente distinto </span>'+SWATCH_PAGE
        stats=discover_page_formats({'libros':[book]},lambda url:page,'davidporto-21',NOW)
        self.assertEqual((stats['formats_added'],stats['other_work']),(0,1))
        self.assertEqual(book['formatos_compra'],[])
        self.assertEqual(book['formatos_pagina_buscados'],'2026-10-21')

COVER_PAGE=('<img alt="x" src="https://m.media-amazon.com/images/I/51qFSR41gJL._SY342_.jpg" '
            'data-a-dynamic-image="{&quot;https://m.media-amazon.com/images/I/51qFSR41gJL._SY342_.jpg&quot;:[342,225]}" id="landingImage">')


class AmazonRealCoverTests(unittest.TestCase):
    def test_cover_url_drops_size_suffix(self):
        self.assertEqual(page_cover_url(COVER_PAGE),'https://m.media-amazon.com/images/I/51qFSR41gJL.jpg')
        self.assertIsNone(page_cover_url('<html></html>'))
        self.assertEqual(isbn10('9788498382372'),'8498382378')
        self.assertIsNone(isbn10('9791388147302'))

    def test_typographic_cover_is_replaced_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'assets').mkdir()
            book={**BOOK,'portada_local':'/assets/isbn-9788498382372.webp',
                  'portada_fuente_url':'https://www.todostuslibros.com/libros/coraline_978-84-9838-237-2'}
            pages=[]
            stats=discover_real_covers({'libros':[book,{**BOOK,'id':'lib-2','portada_fuente_url':'https://editorial.example/c.jpg'}]},
                                       root,lambda url:pages.append(url) or COVER_PAGE,lambda url:b'raw',
                                       lambda raw:(b'big',b'small',(650,988)),NOW)
            self.assertEqual((stats['covers_replaced'],pages),(1,['https://www.amazon.es/dp/8498382378']))
            self.assertEqual((root/book['portada_local'].lstrip('/').replace('.webp','-320.webp')).read_bytes(),b'small')
            self.assertEqual((book['portada_ancho'],book['portada_sustituida']),(650,True))
            self.assertEqual(discover_real_covers({'libros':[book]},root,lambda url:COVER_PAGE,lambda url:b'',
                                                  lambda raw:(b'',b'',(1,1)),NOW)['checked'],0)

    def test_typographic_cover_from_the_amazon_intake_is_generated_too(self):
        # La ingesta de Amazon no trae imagen: guarda la URL de la ficha y una portada tipográfica propia.
        typographic={**BOOK,'portada_fuente_url':'https://www.amazon.es/dp/8409923432',
                     'autorizacion_o_base_uso':'Portada tipográfica propia generada con los datos bibliográficos; no reproduce la cubierta editorial'}
        editorial={**BOOK,'portada_fuente_url':'https://www.penguinlibros.com/c.jpg',
                   'autorizacion_o_base_uso':'Cubierta proporcionada en la ficha oficial de la edición'}
        self.assertEqual([cover_kind(b) for b in (typographic,editorial,{**typographic,'portada_sustituida':True})],
                         ['generada','editorial','amazon'])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'assets').mkdir()
            typographic['portada_local']='/assets/isbn-9788409923434.webp'
            stats=discover_real_covers({'libros':[typographic,editorial]},root,lambda url:COVER_PAGE,lambda url:b'raw',
                                       lambda raw:(b'big',b'small',(650,988)),NOW)
            self.assertEqual(stats['covers_replaced'],1)
            self.assertEqual(typographic['autorizacion_o_base_uso'],AMAZON_COVER_BASIS)
            self.assertEqual(cover_kind(typographic),'amazon')

    def test_nightly_cover_pass_checks_every_typographic_cover(self):
        # 09/11: 1580 tipográficas porque solo se miraba la portada de los libros a los que tocaba precio ese día.
        tipo={'portada_fuente_url':'https://www.amazon.es/dp/x','autorizacion_o_base_uso':'Portada tipográfica propia generada'}
        def item(asin,image,ean=None):
            info={'classifications':{'binding':{'displayValue':'Tapa blanda'}}}
            if ean:
                info['externalIds']={'eans':{'displayValues':[ean]}}
            return {'asin':asin,'images':{'primary':{'large':{'url':image}}},'itemInfo':info}
        con_asin={**BOOK,**tipo,'id':'a','portada_local':'/assets/a.webp','url_amazon_afiliada':'https://www.amazon.es/dp/8498382378'}
        sin_imagen={**BOOK,**tipo,'id':'b','isbn13':'9791388322914','portada_local':'/assets/b.webp','url_amazon_afiliada':'https://www.amazon.es/dp/B0HNWJ3LX2'}
        sin_asin={**BOOK,**tipo,'id':'c','isbn13':'9788430625963','portada_local':'/assets/c.webp'}
        editorial={**BOOK,'id':'d','portada_local':'/assets/d.webp','portada_fuente_url':'https://editorial.example/c.jpg'}
        hoy={**BOOK,**tipo,'id':'e','portada_local':'/assets/e.webp','portadas_amazon_buscadas':NOW.date().isoformat()}

        class Provider:
            def __init__(self):
                self.calls=[]
            def items(self,asins):
                self.calls.append(('items',tuple(asins)))
                return {'itemsResult':{'items':[item('8498382378','https://m.media-amazon.com/images/I/51real._SL500_.jpg'),
                                                item('B0HNWJ3LX2','https://m.media-amazon.com/images/I/01GmVhVRioL._SL500_.gif')]}}
            def __call__(self,book):
                self.calls.append(('search',book['isbn13']))
                return {'searchResult':{'items':[item('843062596X','https://m.media-amazon.com/images/I/41otra.jpg','9788430625963')]}}

        images={'https://m.media-amazon.com/images/I/51real.jpg':b'ok','https://m.media-amazon.com/images/I/41otra.jpg':b'ok',
                'https://covers.openlibrary.org/b/isbn/9791388322914-L.jpg?default=false':b'ok'}
        def fetch_bytes(url):
            if url not in images:
                raise OSError('404')
            return images[url]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'assets').mkdir()
            provider=Provider()
            stats=recheck_generated_covers({'libros':[con_asin,sin_imagen,sin_asin,editorial,hoy]},root,provider,fetch_bytes,
                                           lambda raw,n=iter(range(99)):(b'big%d'%next(n),b'small',(500,780)),NOW,fetch_json=lambda url:{})
            self.assertEqual(provider.calls,[('items',('8498382378','B0HNWJ3LX2')),('search','9788430625963')])
            self.assertEqual((stats['amazon'],stats['otras_fuentes'],stats['sin_imagen'],stats['revisadas']),(2,1,0,3))
            self.assertEqual(con_asin['autorizacion_o_base_uso'],AMAZON_COVER_BASIS)
            self.assertTrue(sin_imagen['autorizacion_o_base_uso'].startswith('Cubierta de la edición localizada por su ISBN en Open Library'))
            self.assertEqual(sin_asin['portada_fuente_url'],'https://m.media-amazon.com/images/I/41otra.jpg')
            self.assertEqual((root/sin_imagen['portada_local'].lstrip('/').replace('.webp','-320.webp')).read_bytes(),b'small')
            self.assertNotIn('portada_sustituida',editorial)
            self.assertNotIn('portada_sustituida',hoy)
            # Sin imagen en ninguna fuente: se apunta la fecha y se vuelve a mirar mañana, no se pierde el libro.
            otra={**BOOK,**tipo,'id':'f','isbn13':'9788419943590','portada_local':'/assets/f.webp'}
            stats=recheck_generated_covers({'libros':[otra]},root,Provider(),lambda url:(_ for _ in ()).throw(OSError('404')),
                                           lambda raw:(b'',b'',(1,1)),NOW,fetch_json=lambda url:{})
            self.assertEqual((stats['sin_imagen'],otra['portadas_amazon_buscadas']),(1,'2026-10-21'))
            self.assertEqual(recheck_generated_covers({'libros':[otra]},root,Provider(),fetch_bytes,lambda raw:(b'',b'',(1,1)),NOW)['revisadas'],0)

    def test_amazon_outage_still_tries_other_sources(self):
        book={**BOOK,'id':'a','portada_local':'/assets/a.webp','portada_fuente_url':'https://www.todostuslibros.com/libros/x'}
        class Down:
            def __call__(self,book):
                raise RuntimeError('Amazon Creators unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'assets').mkdir()
            stats=recheck_generated_covers({'libros':[book]},Path(tmp),Down(),lambda url:b'ok',lambda raw:(b'b',b's',(500,780)),NOW,
                                           fetch_json=lambda url:{})
        self.assertEqual((stats['otras_fuentes'],stats['error'][:12]),(1,'RuntimeErro'+'r'))

    def test_google_books_only_for_the_same_isbn(self):
        data={'items':[{'volumeInfo':{'industryIdentifiers':[{'identifier':'9780000000000'}],'imageLinks':{'thumbnail':'http://books.google.com/books/content?id=X&zoom=1'}}},
                       {'volumeInfo':{'industryIdentifiers':[{'identifier':'9788498382372'}],'imageLinks':{'thumbnail':'http://books.google.com/books/content?id=Y&zoom=1&edge=curl'}}}]}
        self.assertEqual(fallback_cover_urls(BOOK,lambda url:data),
                         [('Open Library','https://covers.openlibrary.org/b/isbn/9788498382372-L.jpg?default=false'),
                          ('Google Books','https://books.google.com/books/content?id=Y&zoom=1&fife=w800')])
        def quota(url):
            raise OSError('429')
        self.assertEqual(len(fallback_cover_urls(BOOK,quota)),1)

    def test_rejected_image_keeps_generated_cover(self):
        book={**BOOK,'portada_local':'/assets/x.webp','portada_fuente_url':'https://www.todostuslibros.com/libros/x'}
        def reject(raw):
            raise ValueError('pequeña')
        stats=discover_real_covers({'libros':[book]},Path('.'),lambda url:COVER_PAGE,lambda url:b'',reject,NOW)
        self.assertEqual((stats['covers_replaced'],stats['errors']),(0,1))
        self.assertNotIn('portada_sustituida',book)



class AmazonPriceDropTests(unittest.TestCase):
    URL='https://www.amazon.es/dp/B000000001?tag=davidporto-21'
    def option(self,**extra):
        return {'formato':'ebook','url':self.URL,'fuente_url':'https://www.amazon.es/dp/B000000001','fecha_verificacion':'2026-11-01','precio_centimos':1000,**extra}
    def offer(self,price,reference=None):
        return {'formato':'ebook','url':self.URL,'precio_centimos':price,**({'precio_referencia_centimos':reference} if reference else {})}

    def test_drop_against_our_old_price_is_not_an_offer(self):
        # 2026-11-05: 17,96 -> 17,95 € appeared as an offer; only Amazon's own reference price counts.
        book={'formatos_compra':[self.option(precio_anterior_centimos=1200,bajada_fecha='2026-11-01')]}
        store_prices(book,[self.offer(799)],'2026-11-03')
        self.assertEqual(book['formatos_compra'][0]|{},self.option(precio_centimos=799,fecha_verificacion='2026-11-03'))

    def test_reference_price_only_when_higher(self):
        book={'formatos_compra':[self.option()]}
        store_prices(book,[self.offer(1000,1500)],'2026-11-03')
        self.assertEqual(book['formatos_compra'][0]['precio_referencia_centimos'],1500)
        store_prices(book,[self.offer(1000,1000)],'2026-11-04')
        self.assertNotIn('precio_referencia_centimos',book['formatos_compra'][0])

    def test_kindle_print_price_is_not_a_discount(self):
        # 2026-11-04: Amazon gives the print edition price as the ebook savingBasis; 12 ebooks showed -50 %.
        book={'pvp_centimos':2390,'formatos_compra':[
            {'formato':'tapa-dura','url':'https://www.amazon.es/dp/8400000001?tag=davidporto-21','precio_centimos':2270,'precio_referencia_centimos':2390},
            self.option()]}
        store_prices(book,[self.offer(1234,2390)],'2026-11-04')
        self.assertNotIn('precio_referencia_centimos',book['formatos_compra'][1])
        store_prices(book,[self.offer(950,1000)],'2026-11-05')  # a real ebook list price still counts
        self.assertEqual(book['formatos_compra'][1]['precio_referencia_centimos'],1000)




def ranked(rank,binding='Paperback',ean='9788498382372'):
    payload=response(); item=payload['searchResult']['items'][0]
    item['browseNodeInfo']={'websiteSalesRank':{'salesRank':rank,'displayName':'Libros'}}
    item['itemInfo']['classifications']['binding']['displayValue']=binding
    item['itemInfo']['externalIds']={'eans':{'displayValues':[ean]}}
    return payload


class AmazonSalesRankTests(unittest.TestCase):
    def test_print_edition_rank_is_stored_with_expiry(self):
        catalogue={'libros':[copy.deepcopy(BOOK)]}
        market,stats=refresh_offers(catalogue,{'offers':[]},lambda b:ranked(1234),'contrato-21',NOW,sweep_days=7)
        self.assertEqual(stats['puestos_ventas'],1)
        self.assertEqual(market['sales_ranks'],[{'libro_id':'lib-1','posicion':1234,'fuente':'amazon_es_books',
                                                 'actualizado_en':'2026-10-21T10:00:00Z','caduca_en':'2026-10-29T10:00:00Z'}])

    def test_kindle_other_isbn_and_bad_ranks_are_not_book_ranks(self):
        # La lista de Kindle es otra; otra edición u otro número no dicen nada de este libro.
        for payload in [ranked(5,binding='Versión Kindle'),ranked(5,ean='9788425374012'),ranked(0),ranked(True),ranked('12a'),ranked(None)]:
            market,_=refresh_offers({'libros':[copy.deepcopy(BOOK)]},{'offers':[]},lambda b,p=payload:p,'contrato-21',NOW)
            self.assertNotIn('sales_ranks',market)

    def test_numeric_string_rank_is_accepted(self):
        market,_=refresh_offers({'libros':[copy.deepcopy(BOOK)]},{'offers':[]},lambda b:ranked('77'),'contrato-21',NOW)
        self.assertEqual(market['sales_ranks'][0]['posicion'],77)

    def test_expired_and_removed_books_disappear_and_current_ones_stay(self):
        other=dict(BOOK,id='lib-2',isbn13='9788425374012',precios_amazon_revision='2026-10-20')
        book=dict(BOOK,precios_amazon_revision='2026-10-20')
        stale={'libro_id':'lib-1','posicion':9,'fuente':'amazon_es_books','actualizado_en':'2026-10-01T10:00:00Z','caduca_en':'2026-10-09T10:00:00Z'}
        current={'libro_id':'lib-2','posicion':3,'fuente':'amazon_es_books','actualizado_en':'2026-10-20T10:00:00Z','caduca_en':'2026-10-28T10:00:00Z'}
        gone=dict(current,libro_id='lib-borrado')
        market={'offers':[],'sales_ranks':[stale,current,gone]}
        market,_=refresh_offers({'libros':[book,other]},market,lambda b:{},'contrato-21',NOW,budget=0)
        self.assertEqual(market['sales_ranks'],[current])

    def test_cut_off_group_does_not_publish_partial_ranks(self):
        books=[dict(copy.deepcopy(BOOK),id=f'lib-{i}') for i in range(3)]
        market,stats=refresh_offers({'libros':books},{'offers':[]},lambda b:ranked(50),'contrato-21',NOW,budget=2)
        self.assertNotIn('sales_ranks',market)
        self.assertEqual(stats['puestos_ventas'],0)

    def test_rank_lifetime_never_exceeds_the_portal_contract(self):
        market,_=refresh_offers({'libros':[copy.deepcopy(BOOK)]},{'offers':[]},lambda b:ranked(9),'contrato-21',NOW,sweep_days=30)
        self.assertEqual(market['sales_ranks'][0]['caduca_en'],'2026-10-29T10:00:00Z')


class AmazonApiCoverTests(unittest.TestCase):
    """La cubierta llega en la misma respuesta de precios (images.primary.large): ninguna tipográfica se queda
    si Amazon tiene imagen, sin depender de la ficha web ni del captcha (David, 2026-11-08)."""
    GENERATED={'portada_fuente_url':'https://www.amazon.es/dp/8498382378','portada_local':'/assets/isbn-9788498382372.webp',
               'autorizacion_o_base_uso':'Portada tipográfica propia generada con los datos bibliográficos; no reproduce la cubierta editorial'}

    def with_image(self,url='https://m.media-amazon.com/images/I/51qFSR41gJL._SL500_.jpg'):
        payload=response()
        payload['searchResult']['items'][0]['images']={'primary':{'large':{'url':url,'width':329,'height':500}}}
        return payload

    def test_api_cover_is_full_size_and_only_from_amazon_cdn(self):
        self.assertIn('images.primary.large',reading_amazon_market.RESOURCES)
        item=self.with_image()['searchResult']['items'][0]
        self.assertEqual(reading_amazon_market.api_cover_url(item),'https://m.media-amazon.com/images/I/51qFSR41gJL.jpg')
        for bad in ['https://evil.example/images/I/51qFSR41gJL.jpg','http://m.media-amazon.com/images/I/x.jpg',None,12]:
            item['images']['primary']['large']['url']=bad
            self.assertIsNone(reading_amazon_market.api_cover_url(item),bad)
        self.assertIsNone(reading_amazon_market.api_cover_url({'asin':'8498382378'}))

    def test_nightly_sweep_swaps_the_typographic_cover_for_the_api_one(self):
        book={**copy.deepcopy(BOOK),**self.GENERATED,'formatos_compra':[]}
        editorial={**copy.deepcopy(BOOK),'id':'lib-2','portada_fuente_url':'https://www.penguinlibros.com/c.jpg',
                   'autorizacion_o_base_uso':'Cubierta proporcionada en la ficha oficial de la edición','formatos_compra':[]}
        swapped=[]
        _,stats=refresh_offers({'libros':[book,editorial]},{'offers':[]},lambda b:self.with_image(),'contrato-21',NOW,
                               cover=lambda b,url:swapped.append((b['id'],url)) or True)
        self.assertEqual(swapped,[('lib-1','https://m.media-amazon.com/images/I/51qFSR41gJL.jpg')],
                         'solo la tipográfica; la cubierta editorial no se toca')
        self.assertEqual(stats['portadas_api'],1)

    def test_failed_cover_swap_keeps_the_new_prices(self):
        """R3-05 GPT (26/11): la portada iba en la misma transacción y un fallo al bajarla tiraba los precios del día."""
        book={**copy.deepcopy(BOOK),**self.GENERATED,'formatos_compra':[]}
        def broken(b,url):
            b['portada_local']='/a-medias.webp'
            raise OSError('disco lleno')
        _,stats=refresh_offers({'libros':[book]},{'offers':[]},lambda b:self.with_image(),'contrato-21',NOW,cover=broken)
        self.assertEqual(book['precios_amazon_revision'],NOW.date().isoformat())
        self.assertTrue(book.get('formatos_compra'))
        self.assertEqual(book['portada_local'],self.GENERATED['portada_local'],'nada de portada a medio cambiar')
        self.assertEqual(stats['portadas_api'],0)
        self.assertIn('portada: OSError',stats['failures'][0]['error'])

    def test_sweep_replaces_an_amazon_cover_that_amazon_has_since_changed(self):
        # «El árbol de la buena muerte» (22/11): revisada el 09/11, Amazon cambió la imagen y la web seguía con la vieja.
        old={**copy.deepcopy(BOOK),'portada_sustituida':True,'portada_local':'/assets/a.webp',
             'portada_fuente_url':'https://m.media-amazon.com/images/I/OLDOLDOLDOL.jpg','formatos_compra':[]}
        same={**copy.deepcopy(BOOK),'id':'lib-2','portada_sustituida':True,'portada_local':'/assets/b.webp',
              'portada_fuente_url':'https://m.media-amazon.com/images/I/51qFSR41gJL.jpg','formatos_compra':[]}
        swapped=[]
        _,stats=refresh_offers({'libros':[old,same]},{'offers':[]},lambda b:self.with_image(),'contrato-21',NOW,
                               cover=lambda b,url:swapped.append(b['id']) or True)
        self.assertEqual(swapped,['lib-1'],'solo la que Amazon ha cambiado; la idéntica no se descarga otra vez')

    def test_swap_cover_writes_files_or_keeps_the_typographic_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'assets').mkdir()
            book={**copy.deepcopy(BOOK),**self.GENERATED}
            def reject(raw):
                raise ValueError('marcador sin cubierta')
            self.assertFalse(reading_amazon_market.swap_cover(book,root,'https://m.media-amazon.com/images/I/x.jpg',lambda u:b'raw',reject,'2026-11-08'))
            self.assertNotIn('portada_sustituida',book)
            self.assertTrue(reading_amazon_market.swap_cover(book,root,'https://m.media-amazon.com/images/I/x.jpg',lambda u:b'raw',
                                                             lambda raw:(b'big',b'small',(650,988)),'2026-11-08'))
            self.assertEqual((root/book['portada_local'].lstrip('/')).read_bytes(),b'big')
            self.assertEqual((cover_kind(book),book['portada_fuente_url']),('amazon','https://m.media-amazon.com/images/I/x.jpg'))
            # La misma imagen ya es la portada de otro libro (imagen de serie de Amazon): no se publica dos veces.
            other={**copy.deepcopy(BOOK),**self.GENERATED,'id':'isbn-9788498382389','portada_local':'/assets/isbn-9788498382389.webp'}
            self.assertFalse(reading_amazon_market.swap_cover(other,root,'https://m.media-amazon.com/images/I/x.jpg',lambda u:b'raw',
                                                              lambda raw:(b'big',b'small',(650,988)),'2026-11-08'))
            self.assertNotIn('portada_sustituida',other)
            self.assertFalse((root/'assets/isbn-9788498382389.webp').exists())


if __name__=='__main__':
    unittest.main()
