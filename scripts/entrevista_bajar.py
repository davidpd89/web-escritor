#!/usr/bin/env python3
"""Baja de Gmail lo que ha contestado una persona: su texto (respuestas.txt) y sus ficheros (adjuntos/).

Uso: python scripts/entrevista_bajar.py <slug> --de <correo o nombre> [--puerto 9297] [--cuenta 1]

Lee en un Edge abierto con puerto de depuración. Junta todos sus mensajes, del más antiguo al más nuevo, sin lo citado
(quien contesta en dos veces no pierde la primera). Recoge adjuntos, imágenes pegadas y enlaces a ficheros de Drive.
Solo lee: no contesta ni etiqueta.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import quote

CARPETA = Path.home() / 'Entrevistas'
SIN_CITA = """e => { const c = e.cloneNode(true); c.querySelectorAll('.gmail_quote, blockquote, .gmail_signature').forEach(q => q.remove());
document.body.appendChild(c); const t = c.innerText; c.remove(); return t; }"""
CABECERA_CITA = re.compile(r'\n(?:On .{5,200}wrote:|El .{5,200}escribió:|Missatge de .{5,200}:|Em .{5,200}escreveu:|-{4,} ?Mensaje original)', re.S)


def sin_cita(texto: str) -> str:
    return CABECERA_CITA.split('\n' + texto)[0].strip()


def nombre_seguro(nombre: str, usados: set) -> str:
    nombre = re.sub(r'[^\w.\- ]', '_', nombre).strip('. ') or 'adjunto'
    base, punto, ext = nombre.rpartition('.')
    if punto and len(nombre) > 80:      # una imagen copiada de Amazon pasa de los 260 caracteres de ruta de Windows
        base, ext = base[:60], ext[:10]
        nombre = f'{base}.{ext}'
    n = 1
    while nombre.lower() in usados:      # dos «image.png» no se pisan
        n += 1
        nombre = f'{base}-{n}.{ext}' if punto else f'{ext}-{n}'
    usados.add(nombre.lower())
    return nombre


def desplegar(pagina) -> None:
    """Abre los mensajes plegados del hilo, de uno en uno: al abrir uno, los demás cambian de posición y una lista
    tomada antes dejaba de existir (hilos de Marisol, 02/01, 45 s colgado y sin bajar nada)."""
    plegados = pagina.locator('div.kv:visible')
    for _ in range(30):
        antes = plegados.count()
        if not antes:
            return
        try:      # Gmail mueve el mensaje mientras lo pinta y el clic normal esperaba 45 s a que se estuviera quieto
            plegados.first.click(force=True, timeout=5000)
        except Exception:
            plegados.first.dispatch_event('click')
        pagina.wait_for_timeout(1500)
        if plegados.count() >= antes:      # no se abre: seguir con lo que hay, sin insistir
            return


def baja(ctx, pagina, de: str, cuenta: int) -> tuple[list[str], list[tuple[str, str]], str]:
    """(sus textos en orden, [(nombre, url) de sus ficheros], su dirección)."""
    base = f'https://mail.google.com/mail/u/{cuenta}/'
    busqueda = base + '#search/' + quote(f'from:({de})', safe='')
    pagina.goto(busqueda, wait_until='commit')
    try:      # la primera carga de Gmail tarda bastante más que las siguientes (01/01, «ningún mensaje» con el correo delante)
        pagina.locator('tr.zA:visible').first.wait_for(timeout=40000)
    except Exception:
        return [], [], ''
    pagina.wait_for_timeout(3000)
    textos, ficheros, direccion = [], [], ''
    for n in range(pagina.locator('tr.zA:visible').count() - 1, -1, -1):
        pagina.goto(busqueda, wait_until='commit')
        pagina.wait_for_timeout(6000)
        pagina.locator('tr.zA:visible span.bog').nth(n).click()
        pagina.wait_for_timeout(8000)
        desplegar(pagina)
        mensajes = pagina.locator('div.adn.ads')
        for i in range(mensajes.count()):
            mensaje = mensajes.nth(i)
            correo = (mensaje.locator('span.gD').first.get_attribute('email') or '').lower()
            nombre = mensaje.locator('span.gD').first.get_attribute('name') or ''
            if de.lower() not in correo and de.lower() not in nombre.lower():
                continue
            direccion = correo
            cuerpo = mensaje.locator('div.a3s').first
            textos.append(sin_cita(cuerpo.evaluate(SIN_CITA)))
            for adjunto in mensaje.locator('span[download_url]').all():
                _, fichero, url = adjunto.get_attribute('download_url').split(':', 2)
                ficheros.append((fichero, url))
            for k, imagen in enumerate(cuerpo.locator('img').all()):
                src = imagen.evaluate('e => e.src')
                if imagen.evaluate('e => e.naturalWidth') > 250 and 'davidportodiaz' not in src and not imagen.evaluate("e => !!e.closest('.gmail_quote,.gmail_signature')"):
                    ficheros.append((f'incrustada-{k + 1}.jpg', src))
            for enlace in cuerpo.locator('a[href*="drive.google.com/file/d/"]').evaluate_all('l => l.map(a => a.href)'):
                identificador = enlace.split('/d/')[1].split('/')[0]
                ficheros.append((f'drive-{identificador[:6]}', f'https://drive.google.com/uc?export=download&authuser={cuenta}&id={identificador}'))
    return textos, list(dict((url, (fichero, url)) for fichero, url in ficheros).values()), direccion


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    p.add_argument('--de', required=True)
    p.add_argument('--puerto', type=int, default=9297)
    p.add_argument('--cuenta', type=int, default=1)
    a = p.parse_args()
    from playwright.sync_api import sync_playwright
    carpeta = CARPETA / a.slug
    (carpeta / 'adjuntos').mkdir(parents=True, exist_ok=True)
    with sync_playwright() as juego:
        ctx = juego.chromium.connect_over_cdp(f'http://127.0.0.1:{a.puerto}').contexts[0]
        pagina = ctx.new_page()
        pagina.set_default_timeout(45000)
        textos, ficheros, direccion = baja(ctx, pagina, a.de, a.cuenta)
        if not textos:
            pagina.close()
            raise SystemExit(f'Ningún mensaje de {a.de}')
        (carpeta / 'respuestas.txt').write_text('\n\n'.join(textos) + '\n', encoding='utf-8')
        usados: set = set()
        for fichero, url in ficheros:
            respuesta = ctx.request.get(url, timeout=120000)
            disposicion = respuesta.headers.get('content-disposition', '')
            if fichero.startswith('drive-') and 'filename="' in disposicion:
                fichero = disposicion.split('filename="')[1].split('"')[0]
            tipo = respuesta.headers.get('content-type', '')
            if not respuesta.ok or tipo.startswith('text/html'):      # Drive sin permiso devuelve una página
                print(f'AVISO no se ha podido bajar {fichero} ({respuesta.status} {tipo})')
                continue
            fichero = nombre_seguro(fichero, usados)
            (carpeta / 'adjuntos' / fichero).write_bytes(respuesta.body())
            print(fichero, len(respuesta.body()))
        pagina.close()
    print(f'{a.slug}: {len(textos)} mensaje(s) de {direccion}, {sum(map(len, textos))} caracteres en respuestas.txt')


if __name__ == '__main__':
    main()
