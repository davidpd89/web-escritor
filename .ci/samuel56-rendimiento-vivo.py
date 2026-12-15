#!/usr/bin/env python3
"""Rendimiento en vivo de davidportodiaz.com: Lighthouse móvil, 3 pasadas por URL, mediana.

Uso: python .ci/samuel56-rendimiento-vivo.py [--pasadas 3] [--salida DIR] [--solo parte_de_url]
Escribe DIR/<id>-<n>.json (informe Lighthouse) y DIR/resumen.json. Imprime una tabla.
Requiere npx (lighthouse) y el Chromium de Playwright (o CHROME_PATH). Cierra el Chromium que abre
Lighthouse al terminar cada pasada; al final mata cualquier chrome que cuelgue del perfil temporal.
No toca Cloudflare ni el 9240: Lighthouse usa su propio perfil temporal y puerto libre.
"""
import argparse, glob, json, os, statistics, subprocess, sys, tempfile
from pathlib import Path

BASE = 'https://davidportodiaz.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
PAGINAS = {
    'portada': '/',
    'recomendaciones': '/recomendaciones/',
    'paginada': '/recomendaciones/pagina/2/',
    'ficha-real': '/recomendaciones/libros/pintamos-9791388372087/',
    'ficha-provisional': '/recomendaciones/libros/la-entonacion-declarativa-e-interrogativa-del-espanol-en-contraste-9788471339928/',
    'ficha-futura-saga': '/recomendaciones/libros/la-desgracia-inevitable-carl-el-mazmorrero-7-9788410466784/',
    'autor-grande': '/recomendaciones/autores/susaeta-ediciones/',
    'sello-grande': '/recomendaciones/editoriales/penguin-bolsillo/',
    'genero-grande': '/recomendaciones/generos/narrativa/',
    'buscador': '/recomendaciones/#q=dragon',
    'indice-autores': '/recomendaciones/autores/',
    'texto': '/metodologia-editorial/',
}


def chrome():
    if os.environ.get('CHROME_PATH'):
        return os.environ['CHROME_PATH']
    base = Path.home() / 'AppData/Local/ms-playwright'
    c = sorted(glob.glob(str(base / 'chromium-*/chrome-win64/chrome.exe')))
    return c[-1] if c else ''


def ejecutar(url, salida, chrome_path):
    env = dict(os.environ, CHROME_PATH=chrome_path)
    cmd = ['npx', '--yes', 'lighthouse', url, '--output=json', f'--output-path={salida}', '--quiet',
           f'--emulated-user-agent={UA}', '--chrome-flags=--headless=new --no-sandbox --disable-extensions']
    return subprocess.run(cmd, env=env, shell=(os.name == 'nt'), capture_output=True, text=True, timeout=240)


def extraer(r):
    a = r['audits']
    def n(k): return a.get(k, {}).get('numericValue')
    res = {i['resourceType']: i for i in a['resource-summary']['details']['items']}
    lcp = a.get('largest-contentful-paint-element', {}).get('details', {}).get('items', [])
    nodo = ''
    if lcp and lcp[0].get('items'):
        nodo = lcp[0]['items'][0].get('node', {}).get('snippet', '')
    def items(k): return a.get(k, {}).get('details', {}).get('items', [])
    return {
        'lcp_ms': n('largest-contentful-paint'), 'cls': n('cumulative-layout-shift'), 'tbt_ms': n('total-blocking-time'),
        'peso_total': res.get('total', {}).get('transferSize'), 'peso_js': res.get('script', {}).get('transferSize'),
        'peso_css': res.get('stylesheet', {}).get('transferSize'), 'peticiones': res.get('total', {}).get('requestCount'),
        'perf': (r['categories']['performance']['score'] or 0) * 100,
        'lcp_nodo': nodo,
        'lcp_lazy': (a.get('lcp-lazy-loaded', {}).get('score') == 0),
        'lcp_sin_fetchpriority': (a.get('prioritize-lcp-image', {}).get('score') not in (None, 1)) or 'fetchpriority' not in nodo and 'img' in nodo,
        'sin_dimensiones': [i.get('node', {}).get('snippet', '')[:120] for i in items('unsized-images')],
        'bloqueantes': [i['url'] for i in items('render-blocking-resources')],
        'css_sin_usar_bytes': sum(i.get('wastedBytes', 0) for i in items('unused-css-rules')),
        'js_sin_usar_bytes': sum(i.get('wastedBytes', 0) for i in items('unused-javascript')),
        'cache_corta': [(i['url'], i.get('cacheLifetimeMs')) for i in items('uses-long-cache-ttl')][:15],
        'cambios_layout': [i.get('node', {}).get('snippet', '')[:100] for i in items('layout-shifts')][:5],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pasadas', type=int, default=3)
    ap.add_argument('--salida', default=str(Path(tempfile.gettempdir()) / 'samuel56-lh'))
    ap.add_argument('--solo', default='')
    a = ap.parse_args()
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    cp = chrome()
    resumen = {}
    for pid, ruta in PAGINAS.items():
        if a.solo and a.solo not in ruta and a.solo != pid:
            continue
        runs = []
        for i in range(a.pasadas):
            f = out / f'{pid}-{i}.json'
            if f.exists():
                try: json.loads(f.read_text(encoding='utf-8'))
                except ValueError: f.unlink()  # pasada truncada: repetir
            if not f.exists():
                p = ejecutar(BASE + ruta, str(f), cp)
                if not f.exists():
                    print(pid, i, 'FALLO', p.stderr[-300:], file=sys.stderr); continue
            runs.append(extraer(json.loads(f.read_text(encoding='utf-8'))))
        if not runs:
            continue
        runs.sort(key=lambda x: x['lcp_ms'] or 0)
        med = runs[len(runs) // 2]
        med['n'] = len(runs)
        med['lcp_ms_todas'] = [round(x['lcp_ms'] or 0) for x in runs]
        med['tbt_ms_mediana'] = statistics.median([x['tbt_ms'] or 0 for x in runs])
        med['cls_mediana'] = statistics.median([x['cls'] or 0 for x in runs])
        med['url'] = ruta
        resumen[pid] = med
        print(f"{pid:18} perf={med['perf']:.0f} LCP={med['lcp_ms']/1000:.1f}s CLS={med['cls_mediana']:.3f} TBT={med['tbt_ms_mediana']:.0f}ms "
              f"total={med['peso_total']/1024:.0f}K js={med['peso_js']/1024:.0f}K css={med['peso_css']/1024:.0f}K req={med['peticiones']}", flush=True)
    (out / 'resumen.json').write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
