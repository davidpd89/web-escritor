#!/usr/bin/env python3
"""Deja un correo de «La voz del libro» como borrador en Gmail. No envía: ni pulsa Enviar ni usa su atajo.

    python scripts/entrevista_borrador.py ~/Entrevistas/<slug>/preguntas.html --hilo <dirección del hilo en Gmail>
    python scripts/entrevista_borrador.py <correo>.html --asunto "PRUEBA"      # borrador suelto, sin destinatario

Necesita Edge abierto con la sesión de Gmail y el puerto de depuración (9297).
Copia el código del correo, no lo que se ve: al copiar la página desde el navegador, los anchos quedan fijos en
600 px y en el móvil se sale de la pantalla.
"""
import argparse
import re
from pathlib import Path

GMAIL = 'https://mail.google.com/mail/u/1/'
CAJA = 'div[contenteditable=true][role=textbox]'


def cuerpo(html: str) -> str:
    """Solo lo de dentro de <body>: Gmail pega el <title> como una línea de texto."""
    dentro = re.search(r'<body[^>]*>(.*)</body>', html, re.S)
    return (dentro.group(1) if dentro else html).strip()


def pegar(contexto, pagina, html: str, rehacer: bool = False):
    copia = contexto.new_page()
    try:
        copia.set_content('<p>correo</p>')
        copia.evaluate("""t => document.addEventListener('copy', e => {
            e.clipboardData.setData('text/html', t); e.preventDefault(); })""", html)
        copia.bring_to_front()
        copia.keyboard.press('Control+a')
        copia.keyboard.press('Control+c')
        copia.wait_for_timeout(500)
    finally:
        copia.close()
    pagina.bring_to_front()
    caja = pagina.locator(CAJA).last
    caja.click()
    pagina.keyboard.press('Control+a' if rehacer else 'Control+Home')
    pagina.keyboard.press('Control+v')
    # La firma automática de Gmail lleva el teléfono y el correo ya se despide.
    caja.evaluate("""b => { b.querySelectorAll('.gmail_signature, .gmail_signature_prefix').forEach(e => e.remove());
        b.dispatchEvent(new InputEvent('input', {bubbles: true})); }""")
    pagina.keyboard.press('Control+End')
    pagina.keyboard.type(' ')  # sin una tecla de verdad, Gmail no guarda lo quitado
    pagina.wait_for_timeout(5000)  # Gmail guarda el borrador solo
    return caja


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('correo', type=Path)
    a.add_argument('--hilo', help='dirección del hilo en Gmail: el borrador queda como respuesta')
    a.add_argument('--rehacer', action='store_true', help='cambia el borrador que ya hay en el hilo; se pierde lo escrito a mano')
    a.add_argument('--asunto', default='')
    a.add_argument('--puerto', type=int, default=9297)
    o = a.parse_args()
    html = cuerpo(o.correo.read_text(encoding='utf-8'))

    from playwright.sync_api import TimeoutError, sync_playwright
    with sync_playwright() as pw:
        contexto = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{o.puerto}', timeout=20000).contexts[0]
        pagina = contexto.new_page()
        pagina.set_viewport_size({'width': 1300, 'height': 900})
        try:
            pagina.goto(o.hilo or f'{GMAIL}#inbox?compose=new')
            if o.hilo:
                pagina.locator('div[role=main] h2').first.wait_for(timeout=30000)
                try:  # el borrador se pinta después del hilo, a veces con bastantes segundos de retraso
                    pagina.locator(CAJA).last.wait_for(timeout=60000 if o.rehacer else 15000)
                    pagina.wait_for_timeout(1500)
                except TimeoutError:
                    pass
                hay = pagina.locator(CAJA).count()
                if hay and not o.rehacer:
                    raise SystemExit('Ese hilo ya tiene un borrador: se deja como está. Con --rehacer se cambia.')
                if not hay:
                    pagina.locator('div[role=main] span[role=link]').filter(has_text=re.compile(r'^Responder$')).last.click()
            pagina.locator(CAJA).last.wait_for(timeout=30000)
            if not o.hilo:
                pagina.locator('input[name=subjectbox]').last.fill(o.asunto)
            caja = pegar(contexto, pagina, html, o.rehacer)
            palabras = len(caja.inner_text().split())
            if palabras < 100:
                raise SystemExit(f'El correo no se ha pegado bien ({palabras} palabras). Revisa el borrador.')
            print(f'Borrador guardado, sin enviar: {palabras} palabras, {caja.locator("table").count()} tablas.')
        finally:
            pagina.close()


if __name__ == '__main__':
    main()
