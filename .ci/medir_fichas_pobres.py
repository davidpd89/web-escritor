"""Mide fichas de libro 'pobres' (SEO noindex). Uso: python .ci/medir_fichas_pobres.py"""
import json, glob, sys, collections
from datetime import date
sys.path.insert(0, 'scripts')
import importlib.util
sp = importlib.util.spec_from_file_location('brc', 'scripts/build-reading-catalogue.py'); brc = importlib.util.module_from_spec(sp); sp.loader.exec_module(brc)
from portada_provisional import es_provisional
bs = []
for f in sorted(glob.glob('data/reading-catalogue/libros/*.json')): bs += json.load(open(f, encoding='utf-8'))
bs = [b for b in bs if b['estado'] == 'publicado']
auth = {a['nombre']: a for a in json.load(open('data/reading-authors.json', encoding='utf-8'))['autores']}
anchor = max(o.get('fecha_verificacion', '') for b in bs for o in (b.get('formatos_compra') or []))
def sin_sin(b): return not b.get('sinopsis_breve') and not b.get('sinopsis_completa')
def sin_cov(b): return es_provisional(b)
def sin_precio(b): return not any(o.get('precio_centimos') for o in (b.get('formatos_compra') or []))
def sin_aut(b):
    # sin ficha de autor útil: ningún autor con biografía propia ni foto
    return not any((auth.get(n) or {}).get('biografia_breve') or (auth.get(n) or {}).get('foto') for n in b['autores'])
def amazon_vigente(b):
    d = brc.amazon_destination(b)
    return any(o.get('url') and brc.amazon_es(o['url']) == d and brc.offer_is_current(o, anchor) for o in brc.purchase_formats(b)) and bool(d) and 'amazon.es/s?' not in d
def enlace_producto(b): return any('/dp/' in (o.get('url') or '') for o in (b.get('formatos_compra') or []))
N = len(bs); print('publicadas', N, 'anchor', anchor)
crit = {'sin_sinopsis': sin_sin, 'sin_portada_real': sin_cov, 'sin_precio': sin_precio, 'sin_autor_ficha': sin_aut}
for k, f in crit.items(): print(f'{k}: {sum(f(b) for b in bs)} ({100*sum(f(b) for b in bs)/N:.1f}%)')
cnt = collections.Counter(sum(f(b) for f in crit.values()) for b in bs); print('n criterios', sorted(cnt.items()))
for k in (4, 3, 2):
    s = [b for b in bs if sum(f(b) for f in crit.values()) >= k]
    v = [b for b in s if amazon_vigente(b)]; e = [b for b in s if enlace_producto(b)]
    print(f'>= {k} criterios: {len(s)} ({100*len(s)/N:.2f}%); con precio Amazon vigente: {len(v)}; con enlace /dp/: {len(e)}')
reg = lambda b: sin_sin(b) and sin_cov(b) and sin_precio(b)
s = [b for b in bs if reg(b)]; print('regla sin sinopsis+sin portada+sin precio:', len(s), f'{100*len(s)/N:.2f}%', 'vigente', sum(amazon_vigente(b) for b in s), 'dp', sum(enlace_producto(b) for b in s))
s = [b for b in bs if reg(b) and sin_aut(b)]; print('+ sin autor ficha:', len(s), f'{100*len(s)/N:.2f}%', 'vigente', sum(amazon_vigente(b) for b in s), 'dp', sum(enlace_producto(b) for b in s))
