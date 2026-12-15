#!/usr/bin/env python3
"""Poda de reading-catalogue.css con evidencia de navegador: declaraciones que otra regla del mismo CSS pisa SIEMPRE.

uso: python qa/css-catalogo-evidencia.py --sitio <dir de qa/css-muestra-catalogo.py> [--repo .] [--escribir] [--informe x.json]

Para cada página de la muestra, ancho de ventana y estado (inicial, tras buscar, con <details> abiertos), cargado con Chromium
(Playwright), se anota qué elementos casa cada selector estático del CSS. Con eso se emula la cascada y una declaración
solo se da por muerta si, en TODOS los elementos y anchos observados donde su regla está activa, existe otra declaración del
mismo CSS que la vence (mayor especificidad o igual y posterior, !important incluido) y que no depende de estados
(:hover, :focus, [aria-*], [hidden], :nth-*...). Las reglas con selectores de estado, pseudoelementos o sin ninguna
coincidencia observada se conservan. La equivalencia final la demuestra qa/css-comparar-estilos.py.
"""
import argparse, importlib.util, json, re, sys, threading, http.server, mimetypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('podar', HERE / 'css-podar-catalogo.py')
podar = importlib.util.module_from_spec(spec); spec.loader.exec_module(podar)

ESTADO = re.compile(r':(hover|focus|focus-visible|focus-within|active|checked|disabled|enabled|target|visited|link|empty|has|'
                    r'nth-[a-z-]+|first-child|last-child|first-of-type|last-of-type|only-child|only-of-type|read-only|'
                    r'placeholder-shown|invalid|valid|required|optional|indeterminate|open|popover-open|fullscreen|'
                    r'not\([^)]*\[(?!data-card|data-genero|type|role)[a-z-]+)|::|\[(?!data-card|data-genero|type=|type\]|role)[a-z-]+',
                    re.I)


def clases_dinamicas(repo):
    """Clases que algún JS de assets/ añade, quita o alterna: su presencia en el momento de observar no es estable."""
    out = set()
    for f in (Path(repo) / 'assets').glob('*.js'):
        t = f.read_text(encoding='utf-8', errors='ignore')
        for m in re.finditer(r'classList\.(?:add|remove|toggle|replace)\(([^)]*)\)', t):
            for lit in re.findall(r'[\'"]([A-Za-z0-9_ -]+)[\'"]', m.group(1)):
                out.update(lit.split())
    return out


DINAMICAS = set()


def estatica(sel):
    if ESTADO.search(sel):
        return False
    return not any(c in DINAMICAS for c in re.findall(r'\.([A-Za-z_][\w-]*)', re.sub(r'"[^"]*"', '', sel)))


def especificidad(sel):
    s = re.sub(r'"[^"]*"|\'[^\']*\'', '""', sel)
    s = re.sub(r'\[[^\]]*\]', ' [a]', s)
    a = b = c = 0
    # pseudo-clases funcionales: :is/:not/:has = el mayor de sus argumentos; :where = 0
    def fun(m):
        nonlocal a, b, c
        name, args = m.group(1), m.group(2)
        if name == 'where':
            return ' '
        best = (0, 0, 0)
        for alt in podar.split_top(args, ','):
            best = max(best, especificidad(alt[0]))
        a += best[0]; b += best[1]; c += best[2]
        return ' '
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r':(is|not|has|where|matches)\(([^()]*)\)', fun, s)
    a += len(re.findall(r'#[\w-]+', s))
    b += len(re.findall(r'\.[\w-]+', s)) + s.count('[a]')
    b += len(re.findall(r'(?<!:):(?!:)[\w-]+', s))
    c += len(re.findall(r'::[\w-]+', s))
    s2 = re.sub(r'::?[\w-]+(\([^)]*\))?|[.#][\w-]+|\[a\]', ' ', s)
    c += len(re.findall(r'(?:^|[\s>+~(])[a-zA-Z][\w-]*', s2))
    return (a, b, c)


JS = r"""
({rules, estado}) => {
  const els = [...document.querySelectorAll('*')];
  els.forEach((e, i) => e.__i = i);
  const act = (ctx) => ctx.every(c => {
    const m = c.match(/^@(media|supports)\s*(.*)$/i);
    if (!m) return false;
    if (m[1].toLowerCase() === 'media') return matchMedia(m[2]).matches;
    try { return CSS.supports(m[2]); } catch (e) { return false; }
  });
  const out = [];
  rules.forEach((r, ri) => {
    if (!act(r.ctx)) { out.push(null); return; }
    out.push(r.sels.map(s => { try { return [...document.querySelectorAll(s)].map(e => e.__i); } catch (e) { return null; } }));
  });
  return {n: els.length, m: out};
}
"""


class H(http.server.BaseHTTPRequestHandler):
    roots = []; css = None; extra = {}

    def log_message(self, *a): pass

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.endswith('/'): path += 'index.html'
        rel = path.lstrip('/')
        if rel in H.extra:
            body = Path(H.extra[rel]).read_bytes(); kind = 'text/css'
        elif rel == 'assets/reading-catalogue.css' and H.css:
            body = Path(H.css).read_bytes(); kind = 'text/css'
        else:
            f = next((r / rel for r in H.roots if (r / rel).is_file()), None)
            if f is None:
                self.send_response(404); self.end_headers(); return
            body = f.read_bytes(); kind = mimetypes.guess_type(str(f))[0] or 'application/octet-stream'
        self.send_response(200)
        self.send_header('Content-Type', kind + ('; charset=utf-8' if kind.startswith('text') or kind.endswith('json') else ''))
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)


def servidor(raices, css, extra=None):
    H.roots = [Path(r) for r in raices]; H.css = css; H.extra = extra or {}
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def paginas_de(sitio, repo):
    sitio = Path(sitio)
    urls = ['/' + str(p.relative_to(sitio)).replace('\\', '/').replace('index.html', '') for p in sorted(sitio.rglob('index.html'))]
    if (Path(repo) / 'atlas-literario/index.html').is_file():
        urls.append('/atlas-literario/')
    return urls


def anchos(css):
    nums = {320, 360, 390, 1440}
    for n in re.findall(r'(?:max|min)-width\s*:\s*(\d+)px', css):
        nums.update({int(n), int(n) + 1})
    return sorted(w for w in nums if 300 <= w <= 1920)


def estados(page):
    """Generador de estados: se llama tras cargar; cada yield es un estado listo para observar."""
    yield 'inicial'
    campo = page.query_selector('input[type=search]')
    if campo:
        try:
            campo.fill('la'); page.wait_for_timeout(1200)
            yield 'busqueda'
        except Exception:
            pass
    page.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
    page.wait_for_timeout(200)
    yield 'details'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sitio', required=True); ap.add_argument('--repo', default='.')
    ap.add_argument('--css', default='assets/reading-catalogue.css')
    ap.add_argument('--escribir', action='store_true'); ap.add_argument('--informe')
    ap.add_argument('--solo-anchos', help='lista separada por comas (depuración)')
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    DINAMICAS.update(clases_dinamicas(a.repo))
    print('clases dinámicas:', len(DINAMICAS))
    css_path = Path(a.css)
    css = css_path.read_bytes().decode('utf-8')
    items = podar.parse(css)
    rules = podar.flat_rules(items); rules = list(rules)
    spec_alts = [[especificidad(s) for s in r['sels']] for r in rules]
    est_alts = [[estatica(s) for s in r['sels']] for r in rules]
    # orden de declaración: (regla, posición de declaración)
    payload = [{'sels': r['sels'], 'ctx': list(r['ctx'])} for r in rules]
    ws = [int(x) for x in a.solo_anchos.split(',')] if a.solo_anchos else anchos(css)
    srv, port = servidor([a.sitio, a.repo], str(css_path))
    vivas = {}        # (ri,di) -> True si gana en algún sitio
    observada = {}    # (ri, alt) -> n de coincidencias donde la regla está activa
    activa_alguna = set()
    obs_total = 0
    try:
        with sync_playwright() as p:
            br = p.chromium.launch()
            try:
                for w in ws:
                    ctx = br.new_context(viewport={'width': w, 'height': 900})
                    pg = ctx.new_page()
                    for url in paginas_de(a.sitio, a.repo):
                        try:
                            pg.goto(f'http://127.0.0.1:{port}{url}', wait_until='load', timeout=60000)
                            pg.wait_for_timeout(500)
                        except Exception as e:
                            print('fallo', url, e, file=sys.stderr); continue
                        for est in estados(pg):
                            res = pg.evaluate(JS, {'rules': payload, 'estado': est})
                            obs_total += 1
                            evaluar(rules, res['m'], spec_alts, est_alts, vivas, observada, activa_alguna)
                    ctx.close()
            finally:
                br.close()
    finally:
        srv.shutdown()
    dead = {}
    for ri, r in enumerate(rules):
        if not all(est_alts[ri]):
            continue
        if not all(observada.get((ri, k), 0) > 0 for k in range(len(r['sels']))):
            continue
        for di, d in enumerate(r['decls']):
            if d['prop'] and not vivas.get((ri, di)):
                dead[(ri, di)] = ['evidencia']
    estaticas = podar.dead_declarations(rules)
    for k, v in estaticas.items():
        dead.setdefault(k, v)
    nuevo, quitadas = podar.apply_edits(css, rules, dead)
    nuevo = podar.clean_empty(nuevo)
    print(f'anchos {ws}\nobservaciones {obs_total}; reglas {len(rules)}; declaraciones muertas {len(dead)} '
          f'({len(estaticas)} por mismo selector); reglas enteras {quitadas}')
    print(f'bytes {len(css.encode())} -> {len(nuevo.encode())} (-{len(css.encode()) - len(nuevo.encode())})')
    if a.informe:
        det = [{'selector': rules[ri]['sels'], 'ctx': list(rules[ri]['ctx']), 'prop': rules[ri]['decls'][di]['prop']}
               for (ri, di) in sorted(dead)]
        Path(a.informe).write_text(json.dumps(det, ensure_ascii=False, indent=1), encoding='utf-8')
    if a.escribir:
        css_path.write_bytes(nuevo.encode('utf-8'))


def evaluar(rules, matches, spec_alts, est_alts, vivas, observada, activa_alguna):
    """Emula la cascada sobre los elementos observados y marca qué declaraciones ganan en algún elemento."""
    por_el = {}
    for ri, alts in enumerate(matches):
        if alts is None:
            continue
        for k, ids in enumerate(alts):
            if ids is None:
                continue
            if ids:
                observada[(ri, k)] = observada.get((ri, k), 0) + len(ids)
            for e in ids:
                prev = por_el.setdefault(e, {}).get(ri)
                sp = spec_alts[ri][k]
                est = est_alts[ri][k]
                if prev is None or sp > prev[0]:
                    por_el[e][ri] = (sp, est)
    for e, aplicables in por_el.items():
        # declaraciones aplicables en e: (imp, spec, orden_regla, orden_decl, prop, ri, di, estatica)
        decls = []
        for ri, (sp, est) in aplicables.items():
            for di, d in enumerate(rules[ri]['decls']):
                if d['prop']:
                    decls.append((1 if d['imp'] else 0, sp, ri, di, d['prop'], est))
        # para cada declaración, ¿existe otra que la venza y sea fiable?
        por_prop = {}
        for t in decls:
            por_prop.setdefault(t[4], []).append(t)
        for t in decls:
            imp, sp, ri, di, prop, est = t
            if vivas.get((ri, di)):
                continue
            clave = (imp, sp, ri, di)
            vencida = False
            for q, lista in por_prop.items():
                if not podar.covers(q, prop):
                    continue
                for u in lista:
                    if (u[2], u[3]) == (ri, di):
                        continue
                    if not u[5] or u[2] == ri:
                        continue
                    if (u[0], u[1], u[2], u[3]) > clave:
                        vencida = True; break
                if vencida: break
            if not vencida:
                vivas[(ri, di)] = True


if __name__ == '__main__':
    main()
