#!/usr/bin/env python3
"""Radar de convocatorias como lector: recuento vs tarjetas, filtros activos, vacío, restaurar por hash/atrás.

    python qa/recorrido_lector_radar.py [--puerto 9376]

Sale con 1 si encuentra estados incoherentes.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recorrido_lector as base_mod  # noqa: E402

JS_ESTADO = """() => {
  const cards = [...document.querySelectorAll('[data-radar-item]')].filter(e => !e.hidden && !e.closest('[hidden]') && e.getBoundingClientRect().height > 0);
  const cuenta = document.querySelector('[data-radar-count]');
  const vacio = document.querySelector('[data-radar-filter-empty]');
  const val = (s) => { const e = document.querySelector(s); return e ? (e.type === 'checkbox' ? e.checked : e.value) : null; };
  return { n: cards.length, cuenta: cuenta ? cuenta.textContent.trim() : null, vacioVisible: !!vacio && !vacio.hidden,
    search: val('[data-radar-search]'), type: val('[data-radar-type]'), genre: val('[data-radar-genre]'), kind: val('[data-radar-kind]'),
    soon: val('[data-radar-soon]'), expired: val('[data-radar-expired]'), hash: location.hash, search_q: location.search,
    chips: [...document.querySelectorAll('[data-radar-chip], .radar-chip, .filter-chip, [data-filter-chip]')].length };
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=9376)
    a = ap.parse_args()
    srv = base_mod.servir(a.puerto)
    base = f'http://127.0.0.1:{a.puerto}'
    fallos: list[str] = []
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            try:
                for vp, cfg in base_mod.VIEWPORTS.items():
                    c = nav.new_context(**cfg)
                    page = c.new_page()
                    errs: list[str] = []
                    page.on('pageerror', lambda e: errs.append(str(e)[:150]))
                    page.on('console', lambda m: errs.append(m.text[:150]) if m.type == 'error' and 'Failed to load' not in m.text else None)

                    def estado(etq: str) -> dict:
                        page.wait_for_timeout(350)
                        e = page.evaluate(JS_ESTADO)
                        num = re.search(r'(\d+)', e['cuenta'] or '')
                        if num and int(num.group(1)) != e['n']:
                            fallos.append(f'[{vp}] {etq}: el recuento dice {num.group(1)} y hay {e["n"]} tarjetas visibles ({e["cuenta"]})')
                        if e['n'] == 0 and not e['vacioVisible']:
                            fallos.append(f'[{vp}] {etq}: 0 tarjetas y no se muestra el estado vacío')
                        if e['n'] > 0 and e['vacioVisible']:
                            fallos.append(f'[{vp}] {etq}: estado vacío visible con {e["n"]} tarjetas')
                        return e

                    page.goto(base + '/convocatorias-escritores/', wait_until='load'); page.wait_for_timeout(600)
                    total = estado('inicial')
                    for sel in ('[data-radar-type]', '[data-radar-genre]', '[data-radar-kind]'):
                        opts = page.evaluate(f"[...document.querySelector('{sel}').options].map(o => o.value)")
                        for o in opts[1:]:
                            page.select_option(sel, o)
                            e = estado(f'{sel}={o}')
                            if e['n'] > total['n']:
                                fallos.append(f'[{vp}] {sel}={o}: filtrar AUMENTA las tarjetas ({total["n"]} -> {e["n"]})')
                            page.select_option(sel, opts[0])
                            estado(f'{sel} reset')
                    for sel in ('[data-radar-soon]', '[data-radar-expired]'):
                        page.locator(sel).evaluate('e => e.scrollIntoView({block:"center"})')
                        page.locator(sel).click(); estado(f'{sel} on'); page.locator(sel).click(); estado(f'{sel} off')
                    page.fill('[data-radar-search]', 'zzzzqqq'); e = estado('búsqueda sin resultados')
                    if e['n'] != 0:
                        fallos.append(f'[{vp}] búsqueda absurda devuelve {e["n"]} tarjetas')
                    page.locator('[data-radar-empty-clear]').click(); e = estado('limpiar desde vacío')
                    if e['n'] != total['n'] or e['search']:
                        fallos.append(f'[{vp}] «Limpiar» del vacío no restaura ({e["n"]} vs {total["n"]}, búsqueda={e["search"]!r})')
                    # término real + recarga con hash
                    page.fill('[data-radar-search]', 'novela'); e1 = estado('búsqueda «novela»')
                    page.wait_for_timeout(600)
                    url = page.url
                    page.goto('about:blank'); page.goto(url, wait_until='load'); page.wait_for_timeout(700)
                    e2 = estado('recarga con la URL')
                    if e1['search'] != e2['search'] or e1['n'] != e2['n']:
                        fallos.append(f'[{vp}] la URL ({url[len(base):]}) no restaura el filtro: {e1["n"]}/{e1["search"]!r} -> {e2["n"]}/{e2["search"]!r}')
                    page.fill('[data-radar-search]', 'concurso'); estado('«concurso»'); page.wait_for_timeout(500)
                    page.go_back(); page.wait_for_timeout(600); estado('atrás (un paso)') if page.url.startswith(base + '/convocatorias') else None
                    for m in errs:
                        fallos.append(f'[{vp}] consola: {m}')
                    c.close()
            finally:
                nav.close()
    finally:
        srv.shutdown()
    print(f'{len(fallos)} fallos')
    for f in fallos:
        print('-', f)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
