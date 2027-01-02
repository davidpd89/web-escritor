#!/usr/bin/env python3
"""¿Lo que ha contestado ya está publicado en otro sitio? Se mira antes de montar su página (docs/entrevistas-proceso.md).

Uso: python scripts/entrevista_duplicados.py <slug> [--puerto 9297] [--url dirección …] [--sin-google]

Dos comprobaciones, en una sola pestaña de un Edge abierto con puerto de depuración:
1. Sus propias páginas (las de persona.json, las que dé en la respuesta y sus enlaces internos): tramos de 8 palabras seguidas iguales.
2. Google: una frase entrecomillada de cada respuesta. Si Google pide comprobar que no eres un robot, se para y lo dice.

Deja el informe en ~/Entrevistas/<slug>/duplicados.txt. Solo salen de aquí esas frases, que son las que se van a publicar.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

import entrevista_cuestionario as cuestionario

TRAMO = 8
PAGINAS = 25
REDES_CERRADAS = ('instagram.com', 'facebook.com', 'tiktok.com', 'x.com', 'threads.net', 'threads.com')  # piden cuenta: se miran a mano
SE_PUBLICA = {c['clave'] for c in cuestionario.BANCO if c.get('destino')} | {'presentacion'}


def palabras(texto: str) -> list[str]:
    llano = unicodedata.normalize('NFKD', texto.lower()).encode('ascii', 'ignore').decode()
    return re.findall(r'[a-z0-9]+', llano)


def tramos(texto: str) -> set[tuple[str, ...]]:
    p = palabras(texto)
    return {tuple(p[i:i + TRAMO]) for i in range(len(p) - TRAMO + 1)}


def frase(texto: str) -> str:
    """La frase que mejor identifica la respuesta: de 8 a 14 palabras y con las palabras más largas."""
    candidatas = []
    texto = re.sub(r'«[^»]*»', '. ', texto)      # un título de libro sale en cualquier tienda: no es texto copiado
    for trozo in re.split(r'(?<=[.!?…])\s+|\n+|[:;()«»"“”]|\s[—–]\s', texto):
        p = trozo.split()
        if len(p) >= TRAMO:
            candidatas.append(' '.join(p[:14]).strip(' .,!?¿¡—-'))
    return max(candidatas, key=lambda f: sum(len(x) for x in f.split()) / len(f.split()), default='')


def respuestas(ruta: Path) -> dict[str, str]:
    """{etiqueta: texto} de lo que acabaría en su página."""
    dato = cuestionario.persona(ruta)
    dato['enviado'] = cuestionario.enviado(ruta)
    dichas, libres, _ = cuestionario.leer(ruta.with_name('respuestas.txt').read_text(encoding='utf-8-sig'), dato)
    salida = {k: v for k, v in dichas.items() if k in SE_PUBLICA}
    salida.update({f'propia {i}': x['r'] for i, x in enumerate(libres, 1)})
    return salida


def publicadas(ficha: Path) -> dict[str, str]:
    """Lo que de verdad sale en su página, si ya está montada: quien contesta en un Word deja respuestas.txt casi vacío."""
    if not ficha.is_file():
        return {}
    item = json.loads(ficha.read_text(encoding='utf-8'))
    sueltos = {k: item[k] for k in ('entradilla', 'sobre_el_libro', 'chispa', 'lectores', 'empezar') if item.get(k)}
    return sueltos | {f'{bloque} {n}': q['r'] for bloque in ('preguntas', 'propias') for n, q in enumerate(item.get(bloque, []), 1) if q.get('r')}


def suyas(pagina, inicios: list[str]) -> dict[str, str]:
    """{dirección: texto} de sus páginas: las dadas y, dentro del mismo sitio, sus enlaces."""
    cola, vistas, leidas = list(dict.fromkeys(inicios)), set(), {}
    sitios = {urlsplit(u).netloc.removeprefix('www.') for u in cola if urlsplit(u).path in ('', '/')}  # solo se recorre un sitio propio, no un perfil en casa ajena
    while cola and len(leidas) < PAGINAS:
        url = cola.pop(0).split('#')[0]
        sitio = urlsplit(url).netloc.removeprefix('www.')
        if url in vistas or any(sitio == r or sitio.endswith('.' + r) for r in REDES_CERRADAS):
            continue
        vistas.add(url)
        try:
            pagina.goto(url, wait_until='domcontentloaded', timeout=30000)
            pagina.wait_for_timeout(2500)
            leidas[url] = pagina.inner_text('body')
            if sitio in sitios:
                enlaces = pagina.locator('a[href]').evaluate_all('l => l.map(a => a.href)')
                cola += [e for e in enlaces if urlsplit(e).netloc.removeprefix('www.') == sitio and not re.search(r'\.(jpe?g|png|pdf|webp|zip)$', e, re.I)]
        except Exception as error:  # una página suya caída no para la revisión: queda anotada
            leidas[url] = ''
            print('No se pudo abrir:', url, str(error).splitlines()[0])
    return leidas


def google(pagina, buscada: str) -> tuple[str, list[str]]:
    """('no', []) | ('literal', direcciones que la enseñan) | ('robot', [])."""
    pagina.goto('https://www.google.com/search?hl=es&q=' + quote_plus(f'"{buscada}"'), wait_until='domcontentloaded', timeout=30000)
    pagina.wait_for_timeout(3500)
    if '/sorry/' in pagina.url:
        return 'robot', []
    if pagina.locator('button:has-text("Rechazar todo")').count():
        pagina.locator('button:has-text("Rechazar todo")').first.click()
        pagina.wait_for_timeout(3000)
    bloques = pagina.evaluate("""() => [...document.querySelectorAll('#rso a[href^="http"] h3')].map(h => {
        const a = h.closest('a'), caja = a.closest('[data-hveid]')?.parentElement ?? a.parentElement;
        return [a.href, caja.innerText];
    })""")
    clave = ' '.join(palabras(buscada))
    return (('literal', hallado) if (hallado := [u for u, t in bloques if clave[:60] in ' '.join(palabras(t))]) else ('no', []))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    p.add_argument('--puerto', type=int, default=9297)
    p.add_argument('--url', action='append', default=[], help='otra página donde puede haber contado lo mismo')
    p.add_argument('--sin-google', action='store_true')
    a = p.parse_args()
    ruta = Path.home() / 'Entrevistas' / a.slug / 'persona.json'
    dato = cuestionario.persona(ruta)
    dichas = publicadas(Path(__file__).resolve().parents[1] / f'data/entrevistas/{a.slug}.json') or respuestas(ruta)
    inicios = [*a.url, *dato.get('enlaces', ()), *([dato['web']] if dato.get('web') else []),
               *(d['url'] for d in cuestionario.direcciones(ruta.with_name('respuestas.txt').read_text(encoding='utf-8-sig'))
                 if 'davidportodiaz' not in d['url'])]
    from playwright.sync_api import sync_playwright
    informe = []
    with sync_playwright() as juego:
        contexto = juego.chromium.connect_over_cdp(f'http://127.0.0.1:{a.puerto}').contexts[0]
        pagina = contexto.new_page()
        leidas = suyas(pagina, inicios)
        informe.append(f'Páginas suyas leídas: {sum(bool(t) for t in leidas.values())}')
        informe += [f'  {"" if t else "(sin texto) "}{u}' for u, t in leidas.items()]
        ajenos = {u: tramos(t) for u, t in leidas.items()}
        for clave, texto in dichas.items():
            propios = tramos(texto)
            for url, otros in ajenos.items():
                if comunes := propios & otros:
                    informe.append(f'REPETIDO en su web · {clave} · {len(comunes)} tramos de {len(propios)} · {url} · «{" ".join(min(comunes))}»')
        if not a.sin_google:
            for clave, texto in dichas.items():
                if not (buscada := frase(texto)):
                    informe.append(f'Google · {clave}: demasiado corta para buscarla')
                    continue
                try:      # una búsqueda lenta no tira el informe entero (02/01: caía en la primera y no dejaba nada)
                    estado, urls = google(pagina, buscada)
                except Exception as error:
                    informe.append(f'Google · {clave}: SIN MIRAR ({str(error).splitlines()[0][:60]})')
                    continue
                if estado == 'robot':
                    informe.append('Google pide comprobar que no eres un robot: PARADO, lo que falta está sin mirar')
                    break
                informe.append(f'Google · {clave} · {"APARECE " + " ".join(urls[:3]) if urls else "no aparece"} · «{buscada}»')
                pagina.wait_for_timeout(6000)
        pagina.close()
    salida = '\n'.join(informe) + '\n'
    ruta.with_name('duplicados.txt').write_text(salida, encoding='utf-8')
    print(salida)


if __name__ == '__main__':
    main()
