#!/usr/bin/env python3
"""Recorrido «texto tal como lo ve el lector»: entidades HTML sin decodificar, inglés suelto, fechas raras,
mayúsculas gritadas, sinopsis cortadas, comillas sin cerrar, espacios antes de signos, plurales («1 libros»),
cifras sin separador de miles, etiquetas huérfanas («Páginas: ») y alt de portadas vacío o repetido.

    python qa/textos_renderizados_lector.py [--origen publicada|local] [--fichas 80] [--autores 20]
        [--editoriales 15] [--salida textos-renderizados] [--capturas]

El origen es uno conocido (ORIGENES), nunca una URL libre de la línea de órdenes (SonarCloud: SSRF).

Navegador: chromium.launch() sin opciones (se cierra siempre). Solo escribe en qa-artifacts/<salida>.
Salida: hallazgos.json (+ capturas de lo raro con --capturas). Código de salida 1 si hay hallazgos
(los de la lista PERMITIDOS no cuentan). `detectar(texto, alts)` es puro y lo prueba tests/test_textos_renderizados.py.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MESES_EN = r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
REGLAS_TEXTO = [
    ('entidad-html', re.compile(r'&(?:amp|quot|lt|gt|apos|nbsp|#\d{2,5}|#x[0-9a-fA-F]{2,4});')),
    ('mojibake', re.compile(r'Ã[¡-¿]|â€|Â[ -¿]|�')),
    ('valor-tecnico', re.compile(r'\b(?:undefined|NaN|null|Invalid Date)\b|\[object |\{\{|\}\}')),
    ('plural-1', re.compile(r'(?<![\d.,/])1 (?:libros|páginas|autores|reseñas|valoraciones|ediciones|resultados|editoriales|opiniones)\b')),
    ('plural-n', re.compile(r'(?<![\d.,/])(?![01] )\d+ (?:libro|página|autor|reseña|valoración|edición|resultado|editorial|opinión)\b')),
    ('fecha-ingles', re.compile(rf'\b{MESES_EN}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b|\b\d{{1,2}}\s+{MESES_EN}\s+\d{{4}}\b')),
    ('fecha-iso-visible', re.compile(r'(?<![\w/-])\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}\S*)?(?![\w/-])')),
    ('puntos-dobles', re.compile(r'\.{4,}|…\s?\.{2,}|\.{3}\s?…|…{2,}')),
    ('espacio-antes-signo', re.compile(r'[\wáéíóúñ»”)] [,;.!?](?=\s|$)(?<!\.\.\.)(?<! \.\.)')),
    ('espacio-doble', re.compile(r'\S {3,}\S')),
    ('cifra-sin-miles', re.compile(r'(?<![\d.,/:-])\d{5,9}(?![\d.,/:-])(?!\s?(?:px|ms|KB|MB))')),
    ('etiqueta-huerfana', re.compile(r'(?m)^\s*(?:Páginas|Editorial|Año|Fecha|Idioma|Formato|ISBN|Autor|Autora|Precio|Género|Géneros|Saga|Serie|Publicación|Traductor|Ilustrador)\s*:\s*$')),
    ('ingles-ui', re.compile(r'\b(?:Read more|Show more|Load more|Buy now|Add to cart|Learn more|Sign up|Loading\.\.\.|Click here|Pages:|Published:|Publisher:|Language:|Author:|Genres?:|Reviews?:|Ratings?:|Related books|Next|Previous|Search results)\b')),
]
# Texto en MAYÚSCULAS sostenido (4+ palabras de 3+ letras separadas solo por espacios o comas) fuera de siglas
# cortas. Sin una regex de repeticiones anidadas (SonarCloud: backtracking): se recorren las palabras una vez.
PALABRA = re.compile(r'\w+')
MAYUSCULAS = re.compile(r'[A-ZÁÉÍÓÚÑ]{3,}')


def gritado(texto: str) -> str | None:
    """Primer tramo de 4+ palabras en mayúsculas seguidas (separadas por «,» o espacios), o None."""
    inicio = fin = None
    n = 0
    for m in PALABRA.finditer(texto):
        if not MAYUSCULAS.fullmatch(m.group(0)):
            if n >= 4:
                break
            n = 0
            continue
        if n and texto[fin:m.start()].strip(' ,') == '':
            n += 1
            fin = m.end()
            continue
        if n >= 4:
            break
        inicio, fin, n = m.start(), m.end(), 1
    return texto[inicio:fin] if n >= 4 else None


FIN_OK = re.compile(r'[.!?…»”"\')\]]$')


def _comillas(t: str) -> list[str]:
    out = []
    if t.count('«') != t.count('»'):
        out.append('comillas-angulares')
    if t.count('“') != t.count('”'):
        out.append('comillas-curvas')
    if t.count('"') % 2:
        out.append('comillas-rectas-impares')
    if t.count('¿') != t.count('?') and abs(t.count('¿') - t.count('?')) > 1:
        out.append('interrogacion-sin-par')
    return out


def detectar(texto: str, alts: list[str] | None = None, sinopsis: list[str] | None = None) -> list[dict]:
    """Devuelve [{regla, muestra}] para un texto visible, los alt de imágenes y los párrafos de sinopsis."""
    res: list[dict] = []
    for regla, rx in REGLAS_TEXTO:
        for m in rx.finditer(texto):
            a, b = max(0, m.start() - 40), min(len(texto), m.end() + 40)
            res.append({'regla': regla, 'muestra': texto[a:b].replace('\n', ' ⏎ ')})
            break
    g = gritado(texto)
    if g:
        res.append({'regla': 'mayusculas-gritadas', 'muestra': g[:100]})
    for linea in texto.split('\n'):
        for r in _comillas(linea):
            res.append({'regla': r, 'muestra': linea[:120]})
    for s in sinopsis or []:
        s = s.strip()
        if len(s) > 120 and not FIN_OK.search(s):
            res.append({'regla': 'sinopsis-cortada', 'muestra': '…' + s[-80:]})
    cuenta = Counter(a.strip() for a in (alts or []))
    for a, n in cuenta.items():
        if n > 1 and a:
            res.append({'regla': 'alt-repetido', 'muestra': f'{a[:80]} ×{n}'})
        if re.search(r'\.(?:jpe?g|png|webp|avif)$|^(?:image|imagen|portada|cover)$', a, re.I):
            res.append({'regla': 'alt-inutil', 'muestra': a[:80]})
    return res


ORIGENES = {'publicada': 'https://davidportodiaz.com', 'local': 'http://127.0.0.1:4173'}


def _get(url: str) -> str:
    if not any(url.startswith(o + '/') for o in ORIGENES.values()):
        raise ValueError(f'origen no permitido: {url[:60]}')
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'qa-textos'}), timeout=30) as r:
        return r.read().decode('utf-8', 'replace')


def _locs(origen: str, nombre: str) -> list[str]:
    return [re.sub(r'^https?://[^/]+', '', u) for u in re.findall(r'<loc>([^<]+)', _get(f'{origen}/{nombre}.xml'))]


def muestra_urls(origen: str, n_fichas: int, n_autores: int, n_edit: int, semilla: int) -> list[str]:
    rnd = random.Random(semilla)
    indice = _get(f'{origen}/sitemap.xml')
    nombres = re.findall(r'/(sitemap-[a-z0-9-]+)\.xml', indice)
    libros, autores, edit, arts = [], [], [], []
    for n in nombres:
        if n.startswith('sitemap-libros'):
            libros += _locs(origen, n)
        elif n.startswith('sitemap-autores'):
            autores += _locs(origen, n)
        elif n.startswith('sitemap-editoriales'):
            edit += _locs(origen, n)
        elif n == 'sitemap-paginas':
            arts += [u for u in _locs(origen, n) if u.startswith('/cuaderno/') and u.count('/') > 2]
    # fichas variadas: reparto por la inicial del slug (novedad/clásico/saga caen repartidos al azar)
    lote = rnd.sample(libros, min(len(libros), n_fichas * 4))
    saga = [u for u in lote if re.search(r'(?:saga|serie|tomo|volumen|-vol-|-libro-\d)', u.rsplit('-', 1)[0])]
    elegidas = saga[: n_fichas // 6] + [u for u in lote if u not in saga]
    base = ['/', '/recomendaciones/', '/libros/', '/lecturas/', '/cuaderno/', '/editoriales/', '/autores/', '/recomendaciones/categorias/']
    return (base + elegidas[:n_fichas] + rnd.sample(autores, min(len(autores), n_autores))
            + rnd.sample(edit, min(len(edit), n_edit)) + rnd.sample(arts, min(len(arts), 10)))


JS_EXTRAE = r'''() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const quitar = 'script,style,noscript,template,svg';
  const clon = document.body.cloneNode(true);
  clon.querySelectorAll(quitar).forEach((e) => e.remove());
  const alts = [...document.querySelectorAll('img')].filter(vis).map((i) => i.getAttribute('alt'));
  const sinAlt = [...document.querySelectorAll('img')].filter((i) => vis(i) && (!i.hasAttribute('alt') || i.alt.trim() === '')
      && !i.closest('[aria-hidden="true"]') && i.getAttribute('role') !== 'presentation' && (i.naturalWidth > 60 || i.width > 60))
      .map((i) => i.currentSrc.slice(-70));
  const attrs = [...document.querySelectorAll('[title],[aria-label]')].filter(vis)
      .map((e) => (e.getAttribute('title') || '') + '\n' + (e.getAttribute('aria-label') || '')).join('\n');
  const sinopsis = [...document.querySelectorAll('.catalogue-synopsis p, [itemprop=description], .book-synopsis p, .sinopsis p')]
      .filter(vis).map((p) => p.innerText);
  const nodos = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode; const e = n.parentElement;
    if (e && !e.closest(quitar) && n.nodeValue.trim() && vis(e)) nodos.push(n.nodeValue.replace(/\s+/g, ' ').trim()); }
  return { texto: nodos.join(String.fromCharCode(10)), attrs, alts: alts.filter((a) => a), sinAlt, sinopsis,
           titulo: document.title, meta: document.querySelector('meta[name=description]')?.content || '' };
}'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--origen', choices=sorted(ORIGENES), default='publicada')
    ap.add_argument('--fichas', type=int, default=80)
    ap.add_argument('--autores', type=int, default=20)
    ap.add_argument('--editoriales', type=int, default=15)
    ap.add_argument('--semilla', type=int, default=81)
    ap.add_argument('--salida', default='textos-renderizados')
    ap.add_argument('--capturas', action='store_true')
    a = ap.parse_args()
    a.origen = ORIGENES[a.origen]
    salida = (ROOT / 'qa-artifacts' / Path(a.salida).name)
    salida.mkdir(parents=True, exist_ok=True)
    urls = muestra_urls(a.origen, a.fichas, a.autores, a.editoriales, a.semilla)
    from playwright.sync_api import sync_playwright
    hallazgos: list[dict] = []
    consola: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, device_scale_factor=1, locale='es-ES')
            page = ctx.new_page()
            actual = {'u': ''}
            page.on('console', lambda m: m.type == 'error' and consola.append({'url': actual['u'], 'consola': m.text[:200]}))
            page.on('response', lambda r: r.status >= 400 and consola.append({'url': actual['u'], 'http': r.status, 'recurso': r.url[-120:]}))
            for i, u in enumerate(urls):
                actual['u'] = u
                try:
                    page.goto(a.origen + u, wait_until='networkidle', timeout=45000)
                    d = page.evaluate(JS_EXTRAE)
                except Exception as e:  # noqa: BLE001
                    hallazgos.append({'url': u, 'regla': 'no-carga', 'muestra': str(e)[:150]})
                    continue
                texto = d['texto'] + '\n' + d['attrs'] + '\n' + d['titulo'] + '\n' + d['meta']
                fs = detectar(texto, d['alts'], d['sinopsis'])
                for s in d['sinAlt']:
                    fs.append({'regla': 'alt-vacio', 'muestra': s})
                for f in fs:
                    f['url'] = u
                hallazgos += fs
                if fs and a.capturas:
                    page.screenshot(path=str(salida / f'{i:03d}.png'))
        finally:
            browser.close()
    (salida / 'hallazgos.json').write_text(json.dumps({'urls': len(urls), 'hallazgos': hallazgos, 'consola': consola},
                                                      ensure_ascii=False, indent=1), encoding='utf-8')
    por = Counter(h['regla'] for h in hallazgos)
    print(f'{len(urls)} páginas, {len(hallazgos)} hallazgos, {len(consola)} errores de red/consola')
    for r, n in por.most_common():
        print(f'  {r}: {n}')
    return 1 if hallazgos else 0


if __name__ == '__main__':
    sys.exit(main())
