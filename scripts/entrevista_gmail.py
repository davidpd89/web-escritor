#!/usr/bin/env python3
"""El correo de «La voz del libro» sin hacerlo a mano: qué ha entrado, enviar cada paso e invitar.

    python scripts/entrevista_gmail.py bandeja
    python scripts/entrevista_gmail.py enviar <slug> preguntas|segundo|publicada [--a correo] [--si]
    python scripts/entrevista_gmail.py invitar <correo> <Nombre> "en noviembre sobre «Título»" [--si]

Sin --si deja el borrador en su hilo y enseña lo que saldría; con --si lo envía y lo comprueba en Enviados.
Necesita Edge con la sesión de Gmail y el puerto de depuración 9297. La dirección sale de `correo` en persona.json.
No envía si el destinatario no es exactamente ese, si el saludo no es el suyo, si lleva la firma de Gmail o un
teléfono, si faltan las imágenes o si en su hilo ya está ese mismo paso.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

from entrevista_borrador import CAJA, cuerpo, pegar
from entrevista_paginas import SITIO

CARPETA = Path.home() / 'Entrevistas'
GMAIL = 'https://mail.google.com/mail/u/1/'
# Lo que delata en el hilo que ese paso ya salió
YA_ENVIADO = {'preguntas': 'Yo abriré la entrevista con este texto', 'segundo': None,
              'publicada': 'Tu entrevista ya está publicada', 'invitar': 'sección de entrevistas'}
TELEFONO = re.compile(r'\+34[ .]?\d|\b[67]\d{2}[ .]?\d{3}[ .]?\d{3}\b')


def invitacion(nombre: str, cuando: str) -> str:
    web = f'{SITIO}/recomendaciones/entrevistas/'
    parrafos = [
        f'Hola, {nombre}:',
        f'Me he acordado del correo que me escribiste {cuando}. Estoy empezando una sección de entrevistas, «La voz del '
        'libro», con quienes escriben, traducen, ilustran o narran libros, y no sé si te interesaría participar. La '
        'entrevista se hace por email y a tu ritmo. Puedes verla aquí:',
        f'<a href="{web}">{web}</a>',
        'Si te animas, respóndeme a este mismo correo y te mando las preguntas. Y si no, sin ningún compromiso.',
        'Un abrazo,<br>David',
    ]
    return ''.join(f'<p>{x}</p>' for x in parrafos)


def problemas(destinos: list[str], direccion: str, texto: str, nombre: str, firma: bool, faltan: list[str]) -> list[str]:
    """Motivos para no enviar. Lista vacía: se puede."""
    mal = []
    if destinos != [direccion]:
        mal.append(f'el destinatario es {destinos}, no {direccion}')
    if not texto.strip().startswith(f'Hola, {nombre}'):
        mal.append(f'el saludo no es para {nombre}')
    if firma:
        mal.append('lleva la firma de Gmail')
    if TELEFONO.search(texto):
        mal.append('lleva un teléfono')
    if faltan:
        mal.append(f'faltan adjuntos: {faltan}')
    return mal


def bandeja(pg) -> None:
    pg.goto(GMAIL + '#search/' + quote('newer_than:4d -from:me -from:google', safe=''), wait_until='commit')
    pg.locator('tr.zA:visible').first.wait_for(timeout=60000)
    pg.wait_for_timeout(3000)
    for f in pg.locator('tr.zA:visible').all():
        marca = 'NUEVO' if 'zE' in (f.get_attribute('class') or '') else '     '
        print(marca, f.inner_text().replace('\n', ' | ')[:200])


def responde(ctx, pg, direccion: str, nombre: str, html: str, marca: str | None, adjuntos: list[Path], si: bool) -> None:
    pg.goto(GMAIL + '#search/' + quote(f'from:({direccion})', safe=''), wait_until='commit')
    pg.locator('tr.zA:visible span.bog').first.wait_for(timeout=60000)
    pg.locator('tr.zA:visible span.bog').first.click()
    pg.wait_for_timeout(9000)
    mensajes = '\n'.join(pg.locator('div[role=main] div.adn.ads div.a3s').all_inner_texts())
    if marca and marca in mensajes:
        raise SystemExit(f'No envío: en su hilo ya está «{marca}»')
    if not pg.locator(CAJA).count():
        pg.locator('div[role=main] span[role=link]').filter(has_text='Responder').last.click()
        pg.locator(CAJA).last.wait_for()
        pg.wait_for_timeout(2000)
        pegar(ctx, pg, html)
        if adjuntos:
            pg.locator('input[type=file][name=Filedata]').last.set_input_files([str(x) for x in adjuntos])
        pg.wait_for_timeout(15000 if adjuntos else 4000)
    else:
        print('retomo el borrador que había en el hilo')
    formulario = pg.locator('div.M9, div.iN').filter(has=pg.locator(CAJA)).last
    destinos = formulario.locator('[email], [data-hovercard-id]').evaluate_all(
        "l => [...new Set(l.map(e => e.getAttribute('email') || e.getAttribute('data-hovercard-id')))]")
    texto = pg.locator(CAJA).last.inner_text()
    mal = problemas(destinos, direccion, texto, nombre, bool(formulario.locator('.gmail_signature').count()),
                    [x.name for x in adjuntos if not formulario.get_by_text(x.name).count()])
    print(texto.strip())
    print('para:', destinos, '| adjuntos:', [x.name for x in adjuntos])
    if mal:
        raise SystemExit('No envío: ' + '; '.join(mal))
    if not si:
        print('Queda en borrador. Con --si se envía.')
        return
    pg.locator(CAJA).last.press('Control+Enter')      # el botón puede quedar tapado por un aviso de Gmail
    pg.wait_for_timeout(9000)
    pg.goto(GMAIL + '#search/' + quote(f'in:sent to:({direccion}) newer_than:1d', safe=''), wait_until='commit')
    fila = pg.locator('tr.zA:visible').filter(has_text=nombre).first      # Gmail deja filas vacías de la búsqueda anterior
    fila.wait_for(timeout=60000)
    print('ENVIADO:', fila.inner_text().replace('\n', ' | ')[:200])


def main() -> None:
    from playwright.sync_api import sync_playwright
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='orden', required=True)
    sub.add_parser('bandeja')
    e = sub.add_parser('enviar')
    e.add_argument('slug')
    e.add_argument('paso', choices=('preguntas', 'segundo', 'publicada'))
    e.add_argument('--a', help='su dirección, si persona.json aún no la tiene (se guarda)')
    e.add_argument('--si', action='store_true')
    i = sub.add_parser('invitar')
    i.add_argument('correo')
    i.add_argument('nombre')
    i.add_argument('cuando')
    i.add_argument('--si', action='store_true')
    a = p.parse_args()
    with sync_playwright() as juego:
        ctx = juego.chromium.connect_over_cdp('http://127.0.0.1:9297').contexts[0]
        pg = ctx.new_page()
        pg.set_default_timeout(45000)
        pg.set_viewport_size({'width': 1300, 'height': 900})
        try:
            if a.orden == 'bandeja':
                bandeja(pg)
            elif a.orden == 'invitar':
                responde(ctx, pg, a.correo, a.nombre, invitacion(a.nombre, a.cuando), YA_ENVIADO['invitar'], [], a.si)
            else:
                carpeta = CARPETA / a.slug
                dato = json.loads((carpeta / 'persona.json').read_text(encoding='utf-8'))
                if a.a:
                    dato['correo'] = a.a
                    (carpeta / 'persona.json').write_text(json.dumps(dato, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
                if not dato.get('correo'):
                    raise SystemExit('persona.json no tiene su correo: pásalo con --a')
                adjuntos = sorted((carpeta / 'borrador').glob('*.jpg')) if a.paso == 'publicada' else []
                if a.paso == 'publicada' and not adjuntos:
                    raise SystemExit('Sin imágenes para compartir: python scripts/tarjeta_entrevista.py')
                html = cuerpo((carpeta / f'{a.paso}.html').read_text(encoding='utf-8'))
                responde(ctx, pg, dato['correo'], dato['nombre'].split()[0], html, YA_ENVIADO[a.paso], adjuntos, a.si)
        finally:
            pg.close()


if __name__ == '__main__':
    main()
