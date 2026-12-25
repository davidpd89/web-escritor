import re,json,sys,html as H,urllib.request,urllib.parse,collections
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
B='https://davidportodiaz.com'
def get(u,m='GET',n=0):
    rq=urllib.request.Request(u,method=m,headers={'User-Agent':'qa-muestra/1'})
    try:
        r=urllib.request.urlopen(rq,timeout=30);return r.status,r.read() if m=='GET' else b''
    except urllib.error.HTTPError as e:return e.code,b''
    except Exception as e:
        if n<2:return get(u,m,n+1)
        return 0,b''
cache={}
def st(u):
    if u not in cache:cache[u]=get(u,'HEAD')[0] if 'github.io' in u or True else 0
    if cache[u] in (405,403,0):cache[u]=get(u)[0]
    return cache[u]
class P(HTMLParser):
    def __init__(s):
        super().__init__();s.ids=[];s.hs=[];s.imgs=[];s.links=[];s.text=[];s.skip=0;s.cur=None;s.bc=[];s.inbc=0;s.hbuf=None
    def handle_starttag(s,t,a):
        a=dict(a)
        if 'id' in a:s.ids.append(a['id'])
        if t in('script','style'):s.skip+=1
        if t in('h1','h2','h3','h4','h5','h6'):s.hs.append(int(t[1]))
        if t=='img':s.imgs.append(a)
        if t=='a' and 'href' in a:s.links.append(a)
        if t=='nav' and 'book-breadcrumb' in (a.get('class') or ''):s.inbc=1
        if s.inbc and t=='a':s.bc.append(a['href'])
    def handle_endtag(s,t):
        if t in('script','style'):s.skip-=1
        if t=='nav':s.inbc=0
    def handle_data(s,d):
        if not s.skip:s.text.append(d)
BAD=[(r'\bundefined\b','undefined'),(r'\bNone\b','None'),(r'\bnull\b','null'),(r'\bNaN\b','NaN'),(r'\{\{|\}\}|\{%|%\}','plantilla'),(r'\[object ','object'),(r'\bTrue\b|\bFalse\b','booleano py'),(r'\d{4}-\d{2}-\d{2}','fecha ISO'),(r'  +','doble espacio'),(r'(?<![.\d])\.\.(?!\.)','punto doble'),(r'(?<!\.)\.\s\.(?!\.)','puntos repetidos'),(r'\s,|\s\.(?!\d)\s','espacio antes de signo'),(r',,|;;','coma doble'),(r'&amp;|&lt;|&#\d+;','entidad sin decodificar'),(r'\b(de|la|el|y|en|con|por|para|del|que)\s*$','frase cortada')]
def check(kind,url):
    f=[];s,b=get(url)
    if s!=200:return [('http %s'%s,url)]
    h=b.decode('utf8','replace');p=P();p.feed(h)
    t=re.search(r'<title>(.*?)</title>',h,re.S);t=H.unescape(t.group(1)).strip() if t else ''
    if not t:f.append(('sin título',''))
    c=re.findall(r'<link rel="canonical" href="([^"]*)"',h)
    if len(c)!=1:f.append(('canonical n=%d'%len(c),''))
    elif c[0]!=url:f.append(('canonical distinto',c[0]))
    d=re.findall(r'<meta name="description" content="([^"]*)"',h)
    d=H.unescape(d[0]) if d else ''
    if len(d)<50:f.append(('descripción corta/ausente',d))
    if len(t)>75:f.append(('título largo %d'%len(t),t))
    if len(d)>200:f.append(('descripción larga %d'%len(d),d[-40:]))
    if not re.search(r'[.!?)»"”]$',d):f.append(('descripción sin cierre',d[-40:]))
    js=re.findall(r'<script type="application/ld\+json">(.*?)</script>',h,re.S);nodes=[]
    if not js:f.append(('sin JSON-LD',''))
    for j in js:
        try:
            o=json.loads(j);nodes+=o.get('@graph',[o]) if isinstance(o,dict) else o
        except Exception as e:f.append(('JSON-LD inválido',str(e)[:60]))
    vis=re.sub(r'<script.*?</script>|<style.*?</style>','',h,flags=re.S);vis=re.sub(r'</?(?:a|span|strong|em|b|i|small|abbr|time|cite)(?=[\s>])[^>]*>','',vis);vis=H.unescape(re.sub(r'<[^>]+>',' ',vis));vis=re.sub(r'\s+',' ',vis)
    ty=lambda n:[x for x in nodes if x.get('@type')==n or n in (x.get('@type') if isinstance(x.get('@type'),list) else [])]
    if kind=='libro':
        bk=ty('Book')
        if not bk:f.append(('sin Book',''))
        else:
            k=bk[0]
            au=[a.get('name') for a in (k.get('author') if isinstance(k.get('author'),list) else [k.get('author')] if k.get('author') else [])]
            if not au:f.append(('Book sin autor',''))
            for a in au:
                if a and a not in vis:f.append(('autor JSON-LD no visible',a))
            isbn=k.get('isbn')
            if not isbn:f.append(('Book sin isbn',''))
            elif isbn not in url:f.append(('isbn != url',isbn))
            elif isbn not in h.replace(k.get('isbn'),'',0).split('application/ld+json')[0] and not re.search(isbn[:3]+r'[-\s]?'+isbn[3:],vis) and isbn not in vis:f.append(('isbn no visible',isbn))
            dp=k.get('datePublished')
            if dp:
                m=re.match(r'(\d{4})-(\d\d)-(\d\d)',dp)
                mes='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
                if m and f"{int(m[3])} de {mes[int(m[2])-1]} de {m[1]}" not in vis and f"{mes[int(m[2])-1]} de {m[1]}" not in vis:f.append(('fecha JSON-LD no visible',dp))
            pu=(k.get('publisher') or {}).get('name') if isinstance(k.get('publisher'),dict) else None
            if pu and pu not in vis:f.append(('editorial JSON-LD no visible',pu))
            if not pu:f.append(('Book sin editorial',''))
            if k.get('name') and k['name'] not in vis:f.append(('nombre JSON-LD no visible',k['name']))
            offs=[]
            def walk(x):
                if isinstance(x,dict):
                    if x.get('@type')=='Offer':offs.append(x)
                    [walk(v) for v in x.values()]
                elif isinstance(x,list):[walk(v) for v in x]
            walk(bk)
            for o in offs:
                pr=o.get('price')
                if pr is None:f.append(('Offer sin precio',''));continue
                es=f"{float(pr):.2f}".replace('.',',');es2=es[:-3] if es.endswith(',00') else es
                if not re.search(re.escape(es)+r'\s*(€|EUR)',vis) and not re.search(re.escape(es2)+r'\s*(€|EUR)',vis):f.append(('precio JSON-LD no visible',pr))
            if not offs and re.search(r'\d[\d.]*,\d\d\s*€',vis):f.append(('INFO precio visible sin Offer',re.search(r'\d[\d.]*,\d\d\s*€',vis)[0]))
            for it in ty('BreadcrumbList'):
                for e in it['itemListElement']:
                    pass
    if kind=='libro':
        if not p.bc:f.append(('sin migas',''))
    for u in set(p.bc):
        if st(urllib.parse.urljoin(url,u))!=200:f.append(('miga no 200',u))
    # JSON-LD breadcrumb
    for it in ty('BreadcrumbList'):
        for e in it['itemListElement']:
            u=e.get('item')
            if u and st(u)!=200:f.append(('miga JSON-LD no 200',u))
    # imágenes
    srcs=set()
    for im in p.imgs:
        if 'alt' not in im:f.append(('img sin alt',im.get('src','')[-60:]))
        s_=im.get('src')
        if s_ and not s_.startswith('data:'):srcs.add(urllib.parse.urljoin(url,s_))
    for s_ in srcs:
        if st(s_)!=200:f.append(('img no 200',s_[-70:]))
    # afiliados
    aff=0
    for a in p.links:
        hr=a['href']
        if re.search(r'amazon\.|amzn\.to|a\.co/',hr):
            aff+=1
            if 'amzn.to' in hr or 'a.co/' in hr:continue
            if 'tag=davidporto-21' not in hr:f.append(('enlace Amazon sin tag',hr[:90]))
            if 'sponsored' not in (a.get('rel') or ''):f.append(('enlace Amazon sin rel sponsored',hr[:80]))
    if kind=='libro' and not aff:f.append(('libro sin enlace de compra',''))
    # texto
    txt=re.sub(r'\s+',' ',' '.join(p.text)) if False else ''.join(p.text)
    for rx,nm in BAD:
        for mm in re.finditer(rx,txt if nm=='doble espacio' else vis):
            if nm=='doble espacio':
                continue
            if nm in('None','null') and False:continue
            f.append((nm,vis[max(0,mm.start()-30):mm.end()+30]));break
    for nm_,src in (('título',t),('descripción',d)):
        for rx,n2 in BAD[:4]+BAD[7:12]:
            if re.search(rx,src):f.append((n2+' en '+nm_,src[:80]))
    # encabezados
    hs=p.hs
    if hs.count(1)!=1:f.append(('h1 n=%d'%hs.count(1),''))
    for a,b2 in zip(hs,hs[1:]):
        if b2>a+1:f.append(('salto de encabezado h%d->h%d'%(a,b2),''));break
    dup=[k for k,v in collections.Counter(p.ids).items() if v>1]
    if dup:f.append(('ids repetidos',','.join(dup[:5])))
    # saga
    if kind=='libro':
        m=re.search(r'<p class="catalogue-more-author"><a href="(/[^"]*)">(?:Libro \d+ de|Pertenece a) la saga',h)
        if m:f+=saga(url,urllib.parse.urljoin(url,m[1]))
    return f
sc={}
def saga(url,su):
    if su not in sc:
        s,b=get(su);sc[su]=(s,b.decode('utf8','replace'))
    s,h=sc[su]
    if s!=200:return [('saga no 200',su)]
    slug=url.rstrip('/').split('/')[-1]
    if slug not in h and url.rstrip('/').split('-')[-1] not in h:return [('libro ausente en su saga',su)]
    return []
if __name__=='__main__':
    m=json.load(open('muestra.json'))
    jobs=[(k[:-0] if False else {'libro':'libro','autor':'autor','editorial':'editorial'}[k],u) for k,v in m.items() for u in v]
    with ThreadPoolExecutor(6) as ex:res=list(ex.map(lambda j:check(*j),jobs))
    out=[{'tipo':j[0],'url':j[1],'fallos':r} for j,r in zip(jobs,res)]
    json.dump(out,open('res.json','w'),ensure_ascii=False,indent=1)
    cl=collections.defaultdict(list)
    for o in out:
        for n,d in o['fallos']:cl[(o['tipo'],re.sub(r'\d+','N',n))].append((o['url'].split('/')[-2],d))
    print('páginas',len(out),'con fallo',sum(1 for o in out if o['fallos']))
    for k,v in sorted(cl.items(),key=lambda x:-len(x[1])):print(k,len(v),v[:2])
