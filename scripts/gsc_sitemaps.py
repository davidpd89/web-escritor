#!/usr/bin/env python3
"""Envía el sitemap a Search Console y resume su estado (04/12).

Cuenta de servicio con permiso Completo en sc-domain:davidportodiaz.com (enviar sitemaps lo exige); el workflow le pasa
un token OAuth en GSC_TOKEN. Solo biblioteca estándar. Sale con 1 si la API falla o el sitemap tiene errores, para que
el run quede rojo y se vea; los avisos solo se listan.

    GSC_TOKEN=... python scripts/gsc_sitemaps.py [--sin-enviar]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

SITE = 'sc-domain:davidportodiaz.com'
SITEMAP = 'https://davidportodiaz.com/sitemap.xml'
API = 'https://www.googleapis.com/webmasters/v3/sites/'


def llamar(metodo, url, token):
    req = Request(url, method=metodo, headers={'Authorization': 'Bearer ' + token})
    with urlopen(req, timeout=60) as resp:  # noqa: S310  # skipcq: BAN-B310 - URL fija https de googleapis
        cuerpo = resp.read()
    return json.loads(cuerpo) if cuerpo.strip() else {}


def resumen(sitemaps):
    """Filas en Markdown y número de sitemaps con errores."""
    filas = ['| Sitemap | Enviado | Leído | Pendiente | Errores | Avisos | URL enviadas | Indexadas |',
             '|---|---|---|---|---|---|---|---|']
    con_errores = 0
    for s in sitemaps:
        errores = int(s.get('errors') or 0)
        con_errores += errores > 0
        enviadas = sum(int(c.get('submitted') or 0) for c in s.get('contents') or [])
        # `indexed` está obsoleto en la API y suele venir vacío: «-» si no lo da (no es un 0 real).
        indexadas = [c['indexed'] for c in s.get('contents') or [] if c.get('indexed') not in (None, '')]
        filas.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            s.get('path', '?'), (s.get('lastSubmitted') or '-')[:10], (s.get('lastDownloaded') or '-')[:10],
            'sí' if s.get('isPending') else 'no', errores, int(s.get('warnings') or 0), enviadas,
            sum(int(x) for x in indexadas) if indexadas else '-'))
    return filas, con_errores


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--sin-enviar', action='store_true', help='solo consulta el estado')
    args = ap.parse_args(argv)
    token = os.environ.get('GSC_TOKEN', '').strip()
    if not token:
        print('Falta GSC_TOKEN', file=sys.stderr)
        return 2
    base = API + quote(SITE, safe='') + '/sitemaps'
    try:
        if not args.sin_enviar:
            llamar('PUT', base + '/' + quote(SITEMAP, safe=''), token)
            print('Enviado', SITEMAP)
        datos = llamar('GET', base, token)
        sitemaps = list(datos.get('sitemap') or [])
        # sitemap.xml es un índice: los errores de un hijo (sitemap-libros-N.xml) no salen en la lista de enviados.
        for indice in [s for s in sitemaps if s.get('isSitemapsIndex')]:
            hijos = llamar('GET', base + '?sitemapIndex=' + quote(indice['path'], safe=''), token)
            sitemaps += hijos.get('sitemap') or []
    except HTTPError as e:
        print(f'Search Console respondió {e.code}: {e.read()[:300].decode("utf-8", "replace")}', file=sys.stderr)
        return 1
    filas, con_errores = resumen(sitemaps)
    texto = '\n'.join(['## Search Console: sitemaps', ''] + filas) + '\n'
    print(texto)
    salida = os.environ.get('GITHUB_STEP_SUMMARY')
    if salida:
        with open(salida, 'a', encoding='utf-8') as f:
            f.write(texto)
    if not sitemaps:
        print('Search Console no lista ningún sitemap', file=sys.stderr)
        return 1
    return 1 if con_errores else 0


if __name__ == '__main__':
    sys.exit(main())
