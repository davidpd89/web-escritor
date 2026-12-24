"""Check changed HTML on publication; retain full scheduled/manual audits.

Unchanged remote maintenance must not stall unrelated book updates. No HTTP
status is waived: Lychee and its independent recheck keep their existing rules.
"""
import html
import json
import os
import posixpath
import re
import subprocess
import threading
from urllib.parse import quote, unquote, urlsplit
from pathlib import Path

import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ci import proceso  # noqa: E402  (git de red con plazo y árbol entero)
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)


# Lo que ninguna página enlaza: borrarlo no rompe enlaces (Pagefind carga sus trozos por JS, no por <a>/<img>).
NOT_LINKED = ('scripts/', 'tests/', '.github/', '.ci/', 'docs/', 'data/', 'pagefind/', 'lychee/', 'qa/')


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root).decode('utf-8')  # skipcq: BAN-B607 - git del runner, argumentos fijos


def public_html(paths):
    result=[]
    for path in paths:
        if not path.endswith('.html') or path.startswith(('scripts/', 'tests/')):
            continue
        # These values become CLI arguments, never arbitrary shell text.
        if not re.fullmatch(r'[\w./-]+\.html', path) or '..' in path.split('/'):
            raise ValueError('Unsafe HTML input path: '+repr(path))
        result.append(path)
    return sorted(set(result))


def select(root, event_name, event, ref, full_scan=False):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    all_files=public_html(arbol_publicado.listar(root, '*.html'))
    if not all_files:
        raise ValueError('No HTML inputs; refusing an empty link check')  # el sitio sin páginas sí es un fallo
    base=None
    if not full_scan:
        if event_name=='pull_request':
            base=event.get('pull_request',{}).get('base',{}).get('sha')
        elif event_name=='push':
            base=event.get('before')
        elif event_name=='workflow_dispatch' and ref!='refs/heads/main':
            try:
                base=git(root,'merge-base','origin/main','HEAD').strip()
            except subprocess.CalledProcessError:
                base=None
    reason='full audit requested or no reliable comparison'
    if isinstance(base,str) and re.fullmatch(r'[a-f0-9]{40}',base) and base!='0'*40:
        try:
            status=git(root,'diff','--find-renames','--name-status','-z',base,'HEAD').split('\0')
        except subprocess.CalledProcessError:
            status=None
            reason='comparison unavailable; checking all pages'
        if status is not None:
            removed,changed,naming=set(),set(),set()
            i=0
            while i<len(status)-1:
                kind=status[i]
                if not kind:
                    i+=1;continue
                if kind[0] in 'RC':
                    old,new=status[i+1],status[i+2];i+=3
                    if kind[0]=='R':removed.add(old)
                    changed.add(new)
                else:
                    path=status[i+1];i+=2
                    (removed if kind[0]=='D' else changed).add(path)
            # 26/11: cambiar el propio comprobador ya no manda a la web entera (no cabe en el job de una PR);
            # sus reglas nuevas las audita el programado semanal, que tiene más tiempo.
            removed=set(public_html(removed))|{p for p in removed if not p.endswith('.html') and not p.startswith(NOT_LINKED)}
            pages=set(public_html(changed))
            if COVER_MANIFEST in changed:
                # 26/11 (revisión de #1602): cambiar el almacén cambia URLs de portadas sin tocar el HTML.
                removed|=moved_covers(root,base)
            if removed:
                # 26/11 (carga 45868423421): borrar o renombrar páginas mandaba a revisar las 9.482 y el job
                # agotaba sus 40 min. Un borrado (página, portada, CSS) solo puede romper los enlaces que apuntan a él:
                # se revisan las páginas que lo nombran (por su último tramo, que también casa con enlaces relativos).
                naming=set(referencing(root,removed,all_files))
                pages|=naming
            if not pages:
                # 26/11: una PR de datos que solo reindexa pagefind no trae HTML; antes caía a la web entera.
                return {'scope':'none','base':base,'files':[],
                        'reason':'no public HTML added, modified or removed; nothing to check'}
            return {'scope':'changed-html','base':base,'files':sorted(pages),'whole':sorted(naming),
                    'reason':'every added or modified HTML page'+(' and every page naming a removed file' if removed else '')}
    return {'scope':'full-site','base':base,'files':all_files,'reason':reason}


def link_tail(path):
    """Último tramo con el que otra página enlaza a `path` (carpeta/ para index.html)."""
    parts=path.split('/')
    if parts[-1]=='index.html':
        return (parts[-2]+'/') if len(parts)>1 else None
    return parts[-1]


def referencing(root,removed,candidates):
    """Páginas publicadas que nombran un fichero borrado. Lee el árbol publicado (también lo generado sin
    versionar): `git grep` no veía las fichas generadas en disco."""
    tails={link_tail(p) for p in removed}
    if None in tails:
        return list(candidates)  # se borró la portada del sitio: cualquier página puede enlazarla
    # Un enlace puede ir codificado (ni%C3%B1o.html) o no; se buscan las dos formas.
    needles={v.encode('utf-8') for t in tails for v in (t,quote(t,safe='/'))}
    # Un index.html borrado se enlaza también sin nombrar su carpeta (index.html, ./, ../ desde dentro):
    # toda página de esa carpeta o de sus subcarpetas puede enlazarlo.
    folders=tuple(p[:-len('index.html')] for p in removed if p.endswith('/index.html'))
    found=[]
    for page in candidates:
        if folders and page.startswith(folders):
            found.append(page);continue
        try:
            content=(Path(root)/page).read_bytes()
        except OSError:
            continue
        if any(n in content for n in needles):
            found.append(page)
    return found


COVER_MANIFEST='data/reading-covers-store.json'


def moved_covers(root,base):
    """Portadas cuya URL publicada cambia con el manifiesto del almacén: el despliegue reescribe sus rutas
    /assets/reading-covers/ sin tocar el HTML versionado, así que se tratan como si se hubieran movido."""
    def urls(rev):
        try:
            data=json.loads(git(root,'show',f'{rev}:{COVER_MANIFEST}'))
        except (subprocess.CalledProcessError,ValueError):
            return {}
        where=data.get('almacen') or {};extra=data.get('almacenes') or []
        def url(name):
            k=where.get(name)
            return extra[k-1] if k and 0<k<=len(extra) else data.get('base_url','')
        return {n:url(n) for n in data.get('archivos') or []}
    before,after=urls(base),urls('HEAD')
    return {'assets/reading-covers/'+n for n in set(before)|set(after) if before.get(n)!=after.get(n)}


def store_excludes(root,scope):
    """27/11 (PR #1603): con el almacén activo cada portada es una URL del mismo host, y lychee va de una en una
    (--host-concurrency 1, 750 ms): 87 páginas de recomendaciones agotaron los 40 min. El manifiesto solo registra
    portadas cuyo contenido ya se verificó en el almacén (`reading_cover_store._verified`), y las que no están en él
    siguen como fichero local y lychee las comprueba en disco.
    24/12 (t16): la auditoría completa también las excluye. Pedía las ~64.700 portadas de una en una (más de 13 h) y
    se cancelaba a los 120 min sin informe; el almacén entero lo audita `scripts/check_store_covers.py` (lista del
    repositorio de cada almacén y muestra servida por Pages), en el mismo job."""
    del scope  # misma exclusión en todos los alcances; se conserva la firma
    try:
        data=json.loads((Path(root)/COVER_MANIFEST).read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return []
    out=[]
    for url in [data.get('base_url') or '',*(data.get('almacenes') or [])]:
        url=str(url).rstrip('/')
        # Solo URL sencillas: el valor acaba en la línea de órdenes de lychee.
        if re.fullmatch(r'https://[\w.-]+(/[\w.-]+)*',url) and url not in out:
            out.append(url)
    return ["--exclude '^"+re.escape(u)+"/'" for u in out]


# 05/12 (run 47496261497): un retoque global (el ?v= del CSS en la cabecera) marca las 18.424 páginas como cambiadas
# y lychee tardaba 22 min en revisar 3,7 M enlaces de los que casi ninguno era nuevo. En una revisión parcial lo que
# puede romper la PR son los enlaces que trae; los que ya estaban en la base los audita el programado semanal (y un
# externo caído que ya estaba solo avisaba, #1430). Así que a lychee le llegan solo los enlaces nuevos, únicos, en
# una página sintética; las páginas que nombran un fichero borrado siguen yendo enteras.
NEW_LINKS='lychee/new-links.html'
# Etiquetas y atributos que el extractor de lychee (html5gum, lychee-lib 0.24.2) lee como enlace (GPT 05/12):
# con un subconjunto, un form[action] u object[data] nuevo pasaría sin comprobar.
# Solo las etiquetas que llevan enlaces: recorrer cada <div>/<span> doblaba el tiempo en 18.000 páginas.
_TAG=re.compile(rb'<(a|link|img|script|source|iframe|video|audio|track|embed|image|use|area|object|frame|form|button|input|blockquote|q|del|ins|body|html|table|td|th)\b([^>]*)>',re.I)
_ATTR=re.compile(rb'(?:^|\s)(href|src|srcset|poster|action|data|cite|formaction|background|manifest|usemap)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'=<>`]+))',re.I)
_SKIP_REL=re.compile(rb'\brel\s*=\s*["\'][^"\']*\b(?:preconnect|dns-prefetch)\b',re.I)
_RESOLVED: dict[tuple[str,bool,bytes],list[str]]={}


def _resolve(folder,srcset,raw):  # skipcq: PY-R1000
    """Destinos de un valor de atributo (memorizado: las mismas cabeceras y menús se repiten en miles de páginas)."""
    key=(folder,srcset,raw)
    if key in _RESOLVED:
        return _RESOLVED[key]
    text=html.unescape(raw.decode('utf-8','replace'))
    values=[c.split()[0] for c in text.split(',') if c.strip()] if srcset else [text.strip()]
    found=[]
    for v in values:
        if not v or v.startswith('#') or '{' in v:
            continue
        parts=urlsplit(v)
        if parts.scheme in ('http','https'):
            found.append(v.split('#',1)[0])
        elif v.startswith('//'):
            found.append('https:'+v.split('#',1)[0])
        elif not parts.scheme and parts.path:
            path=unquote(parts.path)
            target=posixpath.normpath(path if path.startswith('/') else posixpath.join('/',folder,path))
            if path.endswith('/') and not target.endswith('/'):
                target+='/'
            found.append(target)
    _RESOLVED[key]=found
    return found


def page_links(page,content):
    """Destinos que lychee comprobaría en `content` (subconjunto prudente: href/src/srcset/poster), resueltos:
    los externos como URL sin fragmento y los internos como ruta desde la raíz, sin consulta ni fragmento."""
    folder=posixpath.dirname(page)
    found=set()
    for tag in _TAG.finditer(content):
        attrs=tag.group(2)
        if tag.group(1).lower()==b'link' and _SKIP_REL.search(attrs):
            continue
        for m in _ATTR.finditer(attrs):
            raw=next((g for g in m.groups()[1:] if g is not None),b'')  # comillas dobles, simples o sin comillas
            found.update(_resolve(folder,m.group(1).lower()==b'srcset',raw))
    return found


def _promisor_remote(root):
    """Remoto del que un clon parcial pide los objetos ausentes, o None si el clon está completo.
    Git antiguo lo anota en extensions.partialclone; el actual, como remote.<nombre>.promisor=true."""
    try:
        rows=git(root,'config','--get-regexp',r'^(extensions\.partialclone|remote\..*\.promisor)$').splitlines()
    except subprocess.CalledProcessError:
        return None
    for row in rows:
        key,_,value=row.partition(' ')
        if key.lower()=='extensions.partialclone' and value.strip():
            return value.strip()
        if key.endswith('.promisor') and value.strip().lower()=='true':
            return key[len('remote.'):-len('.promisor')]
    return None


def _prefetch(root,rev,paths):
    """En un clon parcial (checkout con filter: blob:none) trae de una vez los blobs de `paths` en `rev`.

    06/12/2026: `cat-file --batch` pide cada blob ausente en una petición propia; con las ~miles de fichas
    de una PR de datos el paso consumió los 40 min del job (run 47606874095) y tumbó la publicación.
    Es la misma petición por lotes que hace git (`fetch --filter=blob:none --stdin`). Si falla, git vuelve
    a pedirlas una a una: más lento, pero el resultado no cambia."""
    remote=_promisor_remote(root)
    if not remote:
        return 0  # clon completo: nada que traer
    wanted=set(paths)
    oids=[]
    for row in git(root,'ls-tree','-r','-z','--full-tree',rev).split(chr(0)):
        meta,_,path=row.partition(chr(9))
        parts=meta.split()
        if path in wanted and len(parts)==3 and parts[1]=='blob':
            oids.append(parts[2])
    if oids:
        proceso.red(['git','-c','fetch.negotiationAlgorithm=noop','fetch',remote,'--no-tags',  # skipcq: BAN-B607
                        '--no-write-fetch-head','--recurse-submodules=no','--filter=blob:none','--stdin'],
                       cwd=root,input=''.join(o+chr(10) for o in oids).encode('ascii'),check=False,
                       stdout=subprocess.DEVNULL)
    return len(oids)


def _blobs(root,rev,paths):
    """Contenido de `paths` en `rev` de una sola pasada (git cat-file --batch); las que no existían faltan."""
    out={}
    if not paths:
        return out
    _prefetch(root,rev,paths)
    proc=subprocess.Popen(['git','cat-file','--batch'],  # skipcq: BAN-B607
                         cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE)

    def feed():
        for p in paths:
            proc.stdin.write(f'{rev}:{p}\n'.encode('utf-8'))
        proc.stdin.close()
    writer=threading.Thread(target=feed,daemon=True)
    writer.start()
    for p in paths:
        header=proc.stdout.readline().split()
        if len(header)==3 and header[1]==b'blob':
            out[p]=proc.stdout.read(int(header[2]))
            proc.stdout.read(1)
    writer.join()
    proc.wait()
    return out


def _stored_covers(root):
    try:
        data=json.loads((Path(root)/COVER_MANIFEST).read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return frozenset()
    return frozenset('/assets/reading-covers/'+n for n in data.get('archivos') or [])


def new_links(root,base,pages):
    """Enlaces de `pages` (HEAD, en disco) que no estaban en la misma página en `base`: {destino: primera página}.
    Las portadas del manifiesto se omiten como en store_excludes (el despliegue las sirve desde el almacén)."""
    before=_blobs(root,base,pages)
    covers=_stored_covers(root)
    found={}
    for page in pages:
        try:
            content=(Path(root)/page).read_bytes()
        except OSError:
            continue
        old=page_links(page,before[page]) if page in before else set()
        for link in sorted(page_links(page,content)-old):
            if link not in covers:
                found.setdefault(link,page)
    return found


def synthetic_page(targets):
    rows=''.join(f'<li><a href="{html.escape(u,quote=True)}">{html.escape(u)}</a></li>\n' for u in sorted(targets))
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Enlaces nuevos</title></head>'
            '<body><ul>\n'+rows+'</ul></body></html>\n')


def main():
    event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
    full=event.get('inputs',{}).get('full_scan',False)
    result=select(Path.cwd(),os.environ.get('GITHUB_EVENT_NAME',''),event,
                  os.environ.get('GITHUB_REF',''),full is True or str(full).lower()=='true')
    report=Path('lychee/input-selection.json');report.parent.mkdir(exist_ok=True)
    report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    # The list goes in a file, not on the command line: a data PR with ~2.500 new pages
    # exceeded the kernel's per-argument limit ("Argument list too long") before lychee started.
    files=result['files']
    if result['scope']=='changed-html':
        whole=set(result['whole'])
        links=new_links(Path.cwd(),result['base'],[p for p in files if p not in whole])
        Path('lychee/new-links.json').write_text(json.dumps(links,indent=1,ensure_ascii=False,sort_keys=True)+'\n',
                                                  encoding='utf-8')
        Path(NEW_LINKS).write_text(synthetic_page(links),encoding='utf-8')
        print(f'New links: {len(links)} unique targets from {len(files)-len(whole)} changed pages '
              '(source page of each in lychee/new-links.json).')
        files=sorted(whole)+([NEW_LINKS] if links else [])
    inputs=Path('lychee/inputs.txt')
    inputs.write_text(''.join('./'+p+'\n' for p in files),encoding='utf-8')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
        output.write('files=--files-from '+inputs.as_posix()+'\n')
        output.write('skip='+('true' if not files else 'false')+'\n')
        output.write('scope='+result['scope']+'\n')
        output.write('store_args='+' '.join(store_excludes(Path.cwd(),result['scope']))+'\n')
    message=f"Link scope: {result['scope']}; {len(result['files'])} HTML pages. {result['reason']}."
    print(message)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as summary:
            summary.write(message+'\nFull-site audits run on schedule, on manual main dispatch, or with full_scan=true.\n')


if __name__=='__main__':
    main()
