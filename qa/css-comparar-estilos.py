#!/usr/bin/env python3
"""Compara los estilos computados de TODOS los elementos de la muestra con dos versiones de reading-catalogue.css.

uso: python qa/css-comparar-estilos.py --sitio <dir de qa/css-muestra-catalogo.py> --antes <css> --despues <css> [--repo .]
Para cada página, estado (inicial, tras buscar, con <details> abiertos) y viewport 1440x900, 390x844 y 320x568 captura
getComputedStyle completo (también ::before y ::after) y la caja (getBoundingClientRect) de cada elemento con la hoja
`despues`, cambia en esa misma página el <link> a la hoja `antes` y vuelve a capturar: mismo DOM y mismo estado, solo
cambia el CSS. Sale con 1 si hay alguna diferencia y lista las primeras (página, viewport, estado, elemento, propiedades)."""
import argparse, importlib.util, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('ev', HERE / 'css-catalogo-evidencia.py')
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)

VIEWPORTS = [(1440, 900), (390, 844), (320, 568)]

JS_SNAP = r"""
() => {
  const h = (s) => { let a = 2166136261, b = 5381; for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); a = Math.imul(a ^ c, 16777619); b = (Math.imul(b, 33) ^ c) | 0; } return (a >>> 0).toString(36) + (b >>> 0).toString(36); };
  const all = [...document.querySelectorAll('*')];
  const out = new Array(all.length);
  const flat = (cs) => { let s = ''; for (const p of cs) s += cs.getPropertyValue(p) + '|'; return s; };
  all.forEach((e, i) => {
    const r = e.getBoundingClientRect();
    let s = flat(getComputedStyle(e)) + [r.x, r.y, r.width, r.height].map(v => Math.round(v * 100)).join(',');
    for (const ps of ['::before', '::after']) {
      const c = getComputedStyle(e, ps);
      if (c.content && c.content !== 'none' && c.content !== 'normal') s += ps + flat(c);
    }
    out[i] = h(s);
  });
  return out;
}
"""

JS_DETAIL = r"""
(idx) => {
  const all = [...document.querySelectorAll('*')];
  const dump = (cs) => { const o = {}; for (const p of cs) o[p] = cs.getPropertyValue(p); return o; };
  return idx.map(i => { const e = all[i]; const r = e.getBoundingClientRect();
    const o = {i, t: e.tagName + '.' + String(e.getAttribute('class') || '').split(' ')[0], s: dump(getComputedStyle(e)),
               r: [r.x, r.y, r.width, r.height].map(v => Math.round(v * 100) / 100)};
    for (const ps of ['::before', '::after']) o[ps] = dump(getComputedStyle(e, ps));
    return o; });
}
"""

JS_SWAP = r"""
(href) => new Promise(res => {
  const l = document.querySelector('link[rel=stylesheet][href*="reading-catalogue.css"], link[data-cmp]');
  l.setAttribute('data-cmp', '1');
  const n = l.cloneNode(); n.href = href;
  n.onload = n.onerror = () => { l.remove(); res(true); };
  l.after(n);
})
"""


def estable(pg):
    """Espera a que el DOM deje de crecer (hidratación del hub) para que antes y después midan el mismo árbol."""
    prev = -1
    for _ in range(40):
        n = pg.evaluate('document.querySelectorAll("*").length')
        if n == prev:
            return
        prev = n; pg.wait_for_timeout(250)


def diff(da, db):
    out = []
    for k in da['s']:
        if da['s'][k] != db['s'].get(k): out.append(k)
    if da['r'] != db['r']: out.append('rect')
    for ps in ('::before', '::after'):
        for k in da[ps]:
            if da[ps][k] != db[ps].get(k): out.append(ps + k)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sitio', required=True); ap.add_argument('--repo', default='.')
    ap.add_argument('--antes', required=True); ap.add_argument('--despues', required=True)
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    srv, port = ev.servidor([a.sitio, a.repo], a.despues, {'assets/__antes.css': a.antes, 'assets/__despues.css': a.despues})
    n_el = n_est = 0
    difs = []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch()
            try:
                for w, h in VIEWPORTS:
                    ctx = br.new_context(viewport={'width': w, 'height': h}, reduced_motion='reduce')
                    pg = ctx.new_page()
                    for url in ev.paginas_de(a.sitio, a.repo):
                        try:
                            pg.goto(f'http://127.0.0.1:{port}{url}', wait_until='load', timeout=60000)
                            pg.wait_for_timeout(4500)  # el aviso de guia-web (dp-guia-aviso) entra a los ~4 s: no es CSS
                        except Exception as e:
                            print('fallo', url, e, file=sys.stderr); continue
                        try:
                            pg.add_style_tag(content='*,*::before,*::after{transition:none!important;animation:none!important;caret-color:transparent!important}')
                        except Exception:
                            pass  # CSP sin inline (atlas): reduced_motion ya apaga lo esencial
                        for est in ev.estados(pg):
                            for intento in range(3):
                                estable(pg)
                                pg.evaluate(JS_SWAP, '/assets/__despues.css')
                                pg.wait_for_timeout(300)
                                ha = pg.evaluate(JS_SNAP)
                                pg.evaluate(JS_SWAP, '/assets/__antes.css')
                                pg.wait_for_timeout(300)
                                hb = pg.evaluate(JS_SNAP)
                                idx = [i for i, (x, y) in enumerate(zip(ha, hb)) if x != y]
                                if len(ha) == len(hb) and not idx:
                                    break  # igual (o diferencia transitoria que no se repite)
                            n_est += 1; n_el += len(ha)
                            if len(ha) != len(hb):
                                difs.append((url, w, est, 'DOM distinto', len(ha), len(hb))); continue
                            if idx:
                                db = pg.evaluate(JS_DETAIL, idx[:20])
                                pg.evaluate(JS_SWAP, '/assets/__despues.css'); pg.wait_for_timeout(100)
                                da = pg.evaluate(JS_DETAIL, idx[:20])
                                for x, y in zip(da, db):
                                    difs.append((url, w, est, x['t'], diff(x, y)[:6]))
                                difs.append((url, w, est, 'total elementos distintos', len(idx)))
                    ctx.close()
            finally:
                br.close()
    finally:
        srv.shutdown()
    print(f'estados comparados {n_est}; elementos {n_el}; diferencias {len(difs)}')
    for d in [d for d in difs if d[3] != 'DOM distinto'][:30] + [d for d in difs if d[3] == 'DOM distinto'][:5]:
        print('  ', d)
    return 1 if difs else 0


if __name__ == '__main__':
    sys.exit(main())
