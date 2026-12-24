#!/usr/bin/env python3
"""Rendimiento móvil (Core Web Vitals de laboratorio) de davidportodiaz.com, con PageSpeed Insights o Lighthouse local.

Mide en móvil las páginas de PAGINAS (o las que se pasen con --url) y saca LCP, CLS, TBT, peso, peticiones, el nodo
LCP y las oportunidades principales (auditorías con ahorro estimado en LCP/FCP/TBT/CLS o en bytes).

Motor: la API de PageSpeed Insights si hay clave (PSI_API_KEY, CRUX_API_KEY o GOOGLE_API_KEY) y responde; si no hay
clave, la cuota anónima está agotada (429) o la clave no tiene la API (403), usa Lighthouse local, que es el mismo
motor y la misma configuración móvil que PSI (Moto G Power simulado, 4G lenta, CPU x4). Lighthouse se busca en
LIGHTHOUSE_BIN, en node_modules/lighthouse del repo o del checkout principal (si esto es un worktree) y, si no, npx.

    python scripts/psi_movil.py [--pasadas 2] [--salida DIR] [--solo texto,texto] [--motor auto|psi|local]

Escribe DIR/<id>-<n>.json (informe Lighthouse completo) y DIR/resumen.json; imprime una tabla en Markdown con la
mediana por LCP. Informativo: sale con 0 aunque alguna página falle (la marca como FALLO).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = 'https://davidportodiaz.com'
# Cloudflare responde 403 al user agent por defecto de Lighthouse; se emula un Chrome móvil real.
UA = ('Mozilla/5.0 (Linux; Android 11; moto g power (2022)) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/131.0.0.0 Mobile Safari/537.36')
# Fichas y autores: los de más clics en Search Console (gsc-rendimiento del 22/11 al 19/12/2026).
PAGINAS = {
    'portada': '/',
    'recomendaciones': '/recomendaciones/',
    'indice-autores': '/recomendaciones/autores/',
    'indice-editoriales': '/recomendaciones/editoriales/',
    'ficha-todo-bajo-control': '/recomendaciones/libros/todo-bajo-control-menos-tu-9788467083378/',
    'ficha-abadia-sin-ojos': '/recomendaciones/libros/la-abadia-sin-ojos-9788466686884/',
    'ficha-reset': '/recomendaciones/libros/reset-si-hay-vida-hay-oportunidad-grou-9791387924614/',
    # valores-en-el-tiempo (103 clics) y arte-en-aragon (63) dan 404 el 23/12: se toma la siguiente con 200.
    'ficha-bola-negra': '/recomendaciones/libros/la-bola-negra-fotografias-del-rodaje-libros-de-autor-9791387960490/',
    'ficha-te-lo-digo': ('/recomendaciones/libros/te-lo-digo-como-amiga-100-cosas-que-me-habria-gustado-escuchar-'
                         'cuando-estab-9798199834025/'),
    'autor-brian-weiss': '/recomendaciones/autores/brian-weiss/',
    'autor-pedro-feijoo': '/recomendaciones/autores/pedro-feijoo/',
    'herramientas': '/herramientas/',
    'test-lector': '/herramientas/que-tipo-de-lector-eres/',
}
PSI = 'https://www.googleapis.com/pagespeedonline/v5/runPagespeed?'
# Lighthouse local en un equipo cargado da TBT/LCP de 10-20 s sin relación con la web: si el benchmarkIndex de la
# pasada (CPU del equipo; los servidores de PSI rondan 1500-2000) baja de este mínimo, la pasada se repite.
BENCH_MIN = 800
REINTENTOS = 3


def clave_psi():
    for nombre in ('PSI_API_KEY', 'CRUX_API_KEY', 'GOOGLE_API_KEY'):
        if os.environ.get(nombre):
            return os.environ[nombre]
    return ''


def por_psi(url, clave):
    """Informe Lighthouse de PSI o None si la API no está disponible (sin clave, 429 o 403)."""
    params = {'url': url, 'strategy': 'mobile', 'category': 'performance'}
    if clave:
        params['key'] = clave
    try:
        with urlopen(PSI + urlencode(params), timeout=180) as resp:  # noqa: S310  # skipcq: BAN-B310 - googleapis
            return json.load(resp).get('lighthouseResult')
    except HTTPError as e:
        # 400: clave no válida o restringida (API_KEY_INVALID); 403: la clave no tiene la API; 429: cuota.
        if e.code in (400, 403, 429):
            print(f'PSI no disponible ({e.code}); uso Lighthouse local', file=sys.stderr)
            return None
        raise


def lighthouse_bin():
    if os.environ.get('LIGHTHOUSE_BIN'):
        return [os.environ['LIGHTHOUSE_BIN']]
    raiz = Path(__file__).resolve().parent.parent
    candidatos = [raiz]
    if '.worktrees' in raiz.parts:
        candidatos.append(Path(*raiz.parts[:raiz.parts.index('.worktrees')]))
    for base in candidatos:
        cli = base / 'node_modules' / 'lighthouse' / 'cli' / 'index.js'
        if cli.exists():
            return [shutil.which('node') or 'node', str(cli)]
    return [shutil.which('npx') or 'npx', '--yes', 'lighthouse']


def chrome():
    if os.environ.get('CHROME_PATH'):
        return os.environ['CHROME_PATH']
    base = Path.home() / 'AppData/Local/ms-playwright'
    c = sorted(glob.glob(str(base / 'chromium-*/chrome-win64/chrome.exe')))
    return c[-1] if c else ''


def por_local(url, destino):
    perfil = tempfile.mkdtemp(prefix='psi-movil-')
    env = dict(os.environ)
    if chrome():
        env['CHROME_PATH'] = chrome()
    cmd = [*lighthouse_bin(), url, '--output=json', f'--output-path={destino}', '--quiet',
           '--only-categories=performance', f'--emulated-user-agent={UA}',
           f'--chrome-flags=--headless=new --no-sandbox --disable-extensions --user-data-dir={perfil}']
    try:
        subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300,
                       check=False)
    finally:
        shutil.rmtree(perfil, ignore_errors=True)
    try:
        return json.loads(Path(destino).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def oportunidades(audits, n=5):
    filas = []
    for aid, a in audits.items():
        if a.get('score') is None or a.get('score') >= 0.9 or a.get('scoreDisplayMode') in ('informative', 'notApplicable'):
            continue
        ahorro = a.get('metricSavings') or {}
        ms = sum(ahorro.get(k) or 0 for k in ('LCP', 'FCP', 'TBT'))
        cls = ahorro.get('CLS') or 0
        kb = ((a.get('details') or {}).get('overallSavingsBytes') or 0) / 1024
        if ms or cls or kb:
            filas.append((ms + cls * 10000 + kb, aid, round(ms), round(kb)))
    filas.sort(reverse=True)
    return [f'{aid} ({ms} ms, {kb} KB)' for _, aid, ms, kb in filas[:n]]


def extraer(r):
    a = r['audits']

    def n(k):
        return (a.get(k) or {}).get('numericValue')
    res = {i['resourceType']: i for i in (a.get('resource-summary') or {}).get('details', {}).get('items', [])}
    nodo = ''
    # Lighthouse 13 da el nodo LCP en lcp-breakdown-insight (tipo node); los anteriores, en largest-contentful-paint-element.
    for clave in ('lcp-breakdown-insight', 'largest-contentful-paint-element'):
        for item in (a.get(clave) or {}).get('details', {}).get('items', []):
            for sub in [item, *(item.get('items') or [])]:
                cand = sub.get('node') if isinstance(sub.get('node'), dict) else sub
                if isinstance(cand, dict) and cand.get('type') == 'node' or (isinstance(cand, dict) and cand.get('selector')):
                    nodo = f"{cand.get('selector', '')} «{(cand.get('nodeLabel') or '')[:50]}»"
                    break
            if nodo:
                break
        if nodo:
            break
    return {
        'perf': round((r['categories']['performance']['score'] or 0) * 100),
        'lcp_ms': n('largest-contentful-paint'), 'fcp_ms': n('first-contentful-paint'),
        'cls': n('cumulative-layout-shift'), 'tbt_ms': n('total-blocking-time'), 'si_ms': n('speed-index'),
        'peso_kb': round((res.get('total') or {}).get('transferSize', 0) / 1024),
        'js_kb': round((res.get('script') or {}).get('transferSize', 0) / 1024),
        'img_kb': round((res.get('image') or {}).get('transferSize', 0) / 1024),
        'fuentes_kb': round((res.get('font') or {}).get('transferSize', 0) / 1024),
        'peticiones': (res.get('total') or {}).get('requestCount'),
        'lcp_nodo': nodo[:160],
        'oportunidades': oportunidades(a),
        'bench': (r.get('environment') or {}).get('benchmarkIndex'),
        'version': r.get('lighthouseVersion'),
        'hilo': hilo_principal(a),
    }


def hilo_principal(audits, n=6):
    """Qué ocupa el hilo principal (traza de Lighthouse): reparto por tipo, scripts y tareas largas."""
    def items(aid):
        return (audits.get(aid) or {}).get('details', {}).get('items', []) or []
    reparto = sorted(items('mainthread-work-breakdown'), key=lambda i: -(i.get('duration') or 0))
    scripts = sorted(items('bootup-time'), key=lambda i: -(i.get('total') or 0))
    largas = sorted(items('long-tasks'), key=lambda i: -(i.get('duration') or 0))
    corto = lambda u: str(u or '').replace(BASE, '')[:90]  # noqa: E731
    return {
        'reparto': [f"{i.get('groupLabel') or i.get('group')}: {round(i.get('duration') or 0)} ms" for i in reparto[:n]],
        'scripts': [f"{corto(i.get('url'))}: {round(i.get('total') or 0)} ms (eval {round(i.get('scripting') or 0)}, "
                    f"parse {round(i.get('scriptParseCompile') or 0)})" for i in scripts[:n]],
        'tareas_largas': [f"{corto(i.get('url'))} a {round(i.get('startTime') or 0)} ms: {round(i.get('duration') or 0)} ms"
                          for i in largas[:n]],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pasadas', type=int, default=2)
    ap.add_argument('--salida', default=str(Path(tempfile.gettempdir()) / 'psi-movil'))
    ap.add_argument('--solo', default='')
    ap.add_argument('--motor', choices=('auto', 'psi', 'local'), default='auto')
    args = ap.parse_args()
    out = Path(args.salida)
    out.mkdir(parents=True, exist_ok=True)
    clave = clave_psi()
    usar_psi = args.motor == 'psi' or (args.motor == 'auto' and bool(clave))
    resumen = {}
    print('| Página | Perf | LCP s (pasadas) | CLS | TBT ms | Peso KB (JS/img/fuentes) | Pet. | Motor (CPU) |')
    print('|---|---|---|---|---|---|---|---|')
    for pid, ruta in PAGINAS.items():
        tokens = [t for t in args.solo.split(',') if t]
        # Un id exacto (p. ej. «recomendaciones») elige solo esa página; un texto que no es id filtra por ruta.
        if tokens and not any(t == pid or (t not in PAGINAS and t in ruta) for t in tokens):
            continue
        runs = []
        for i in range(args.pasadas):
            f = out / f'{pid}-{i}.json'
            for _ in range(REINTENTOS):
                informe = None
                if f.exists():
                    try:
                        informe = json.loads(f.read_text(encoding='utf-8'))
                    except ValueError:
                        f.unlink()
                if informe is None and usar_psi:
                    informe = por_psi(BASE + ruta, clave)
                    if informe is None:
                        usar_psi = False
                    else:
                        f.write_text(json.dumps(informe), encoding='utf-8')
                if informe is None:
                    informe = por_local(BASE + ruta, f)
                if informe is None or not informe.get('audits') or informe.get('runtimeError'):
                    codigo = ((informe or {}).get('runtimeError') or {}).get('code', 'FALLO')
                    print(f'{pid} pasada {i}: {codigo}', file=sys.stderr)
                    f.unlink(missing_ok=True)
                    continue
                datos = extraer(informe)
                if not usar_psi and (datos['bench'] or 0) < BENCH_MIN:
                    print(f"{pid} pasada {i}: benchmarkIndex {datos['bench']} < {BENCH_MIN}, repito", file=sys.stderr)
                    f.unlink(missing_ok=True)
                    time.sleep(5)
                    continue
                runs.append(datos)
                break
        if not runs:
            print(f'| {pid} | FALLO | | | | | | |', flush=True)
            continue
        runs.sort(key=lambda x: x['lcp_ms'] or 0)
        med = dict(runs[len(runs) // 2])
        med.update(url=ruta, n=len(runs), lcp_todas=[round((x['lcp_ms'] or 0) / 1000, 1) for x in runs],
                   tbt_mediana=statistics.median([x['tbt_ms'] or 0 for x in runs]),
                   cls_mediana=statistics.median([x['cls'] or 0 for x in runs]))
        resumen[pid] = med
        motor = 'PSI' if usar_psi else f"LH {med['version']} local ({med['bench']:.0f})"
        print(f"| {pid} | {med['perf']} | {med['lcp_ms'] / 1000:.1f} ({', '.join(map(str, med['lcp_todas']))}) | "
              f"{med['cls_mediana']:.3f} | {med['tbt_mediana']:.0f} | {med['peso_kb']} ({med['js_kb']}/{med['img_kb']}/"
              f"{med['fuentes_kb']}) | {med['peticiones']} | {motor} |", flush=True)
    for pid, med in resumen.items():
        hilo = med.get('hilo') or {}
        print(f"\n### Hilo principal en {pid} (pasada mediana)")
        for clave, titulo in (('reparto', 'Reparto'), ('scripts', 'Scripts'), ('tareas_largas', 'Tareas largas')):
            print(f"- {titulo}: " + ('; '.join(hilo.get(clave) or []) or 'sin datos'))
    (out / 'resumen.json').write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'\nResumen: {out / "resumen.json"}')


if __name__ == '__main__':
    main()
