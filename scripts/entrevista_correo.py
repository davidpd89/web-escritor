#!/usr/bin/env python3
"""Los tres correos de «La voz del libro», listos para pegar en un borrador de Gmail. No envía nada.

    python scripts/entrevista_correo.py nueva ana-perez             crea ~/Entrevistas/ana-perez/persona.json para rellenar
    python scripts/entrevista_correo.py investigar <persona.json>   la consulta para ChatGPT o Copilot: solo nombre, oficio y libro
    python scripts/entrevista_correo.py preguntas <persona.json>    primer correo: qué necesito (en blanco) y lo opcional (en color)
    python scripts/entrevista_correo.py segundo <persona.json>      según lo contestado (respuestas.txt, en la misma carpeta)
    python scripts/entrevista_correo.py publicada <persona.json>    aviso con los enlaces y los textos para compartir

Deja <paso>.html y <paso>.txt junto a persona.json. Son datos personales: se niega a trabajar dentro de un repositorio.
Las preguntas salen de entrevista_cuestionario.py y los ejemplos de entrevista_paginas.py. Proceso: docs/entrevistas-proceso.md.
"""
from __future__ import annotations

import argparse
import json
import re
from html import escape
from pathlib import Path

import entrevista_cuestionario as cuestionario
from entrevista_paginas import EJEMPLOS, GUIA, SITIO
from entrevistas import BASE, OFICIOS, SECCION

CARPETA = Path.home() / 'Entrevistas'
FIRMA = 'David Porto'
NUEVA = {
    'slug': '', 'nombre': '', 'oficio': 'Escritura', 'libro': '',
    'asunto': '',        # del primer correo, con algo suyo: «Clara, aquella llave que no abría ninguna puerta»
    'apertura': '',      # una frase sobre lo que contó en su correo
    'presentacion': '',  # la presentación que valida, 60-90 palabras
    'propias': [],       # 2 o 3 preguntas pensadas para esa persona (5 como máximo). La heredada: «Laura Gil te pregunta: ¿…?»
    'web': '',           # su web, si la dio al escribir: así no se le pregunta si tiene
    'enlaces': [],       # web y perfiles suyos encontrados y abiertos, para que solo confirme
    'portada': '',       # dirección de la portada encontrada, si la hay
    'a_elegir': [],      # claves del banco para «Una pregunta más»; vacío, las de siempre
    'editorial': '',     # vacío si lo publicó por su cuenta
    'autopublicado': False,
    'sin_libro': False,  # traduce, ilustra o narra y no hay un libro propio del que hablar: `libro` puede quedar vacío
    'en_la_web': {'libro': '', 'autor': '', 'editorial': ''},  # direcciones de las fichas que ya existan
    'apertura_segundo': '', 'repregunta': [], 'faltan': [],     # segundo correo; en `faltan`: foto, portada…
    'frase': '',         # segundo correo: la frase de sus respuestas que iría en grande junto a su foto
    'contesto': [],      # segundo correo: qué le digo a su idea o a lo que le quita tiempo, un párrafo por elemento
    'compartir': '',     # último correo: el texto que ella pondría en sus redes, con un detalle de la entrevista
}

# Azules de la web. Todo en línea: Gmail quita las hojas de estilo al reenviar y al pegar.
TINTA, AZUL, SUAVE, CELESTE, RAYA = '#171412', '#1d4f96', '#55798A', '#EFF6F9', '#C9DCE4'
ROJO = '#B3261E'
SERIF = "Georgia,'Times New Roman',serif"
SANS = "'Segoe UI',Helvetica,Arial,sans-serif"
TEXTO = f'margin:0 0 16px;font:400 16px/1.6 {SANS};color:{TINTA};'


class CorreoError(SystemExit):
    pass


# --- Piezas: cada una sabe escribirse en HTML y en texto. [texto](dirección) y **negrita** valen en cualquier frase. ---

def _html(frase):
    frase = escape(frase, quote=False)
    frase = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', frase)
    return re.sub(r'\[(.+?)\]\((https://[^\s)]+)\)', rf'<a href="\2" style="color:{AZUL};text-decoration:underline;">\1</a>', frase)


def _plano(frase):
    return re.sub(r'\[(.+?)\]\((https://[^\s)]+)\)', r'\1: \2', re.sub(r'\*\*(.+?)\*\*', r'\1', frase))


def p(frase):
    return f'<p style="{TEXTO}">{_html(frase)}</p>', _plano(frase)


def titulo(n, frase):
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:36px 0 18px;"><tr>'
            f'<td style="border-top:1px solid {RAYA};padding-top:22px;"><p style="margin:0 0 4px;font:400 15px/1.3 {SERIF};color:{SUAVE};">{n:02d}</p>'
            f'<h2 style="margin:0;font:400 25px/1.25 {SERIF};color:{TINTA};">{_html(frase)}</h2></td></tr></table>', f'\n{n:02d}  {frase.upper()}')


def _tabla(celda, dentro, margen='0 0 20px'):
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:{margen};"><tr>'
            f'<td {celda}>{dentro}</td></tr></table>')


def cita(texto):
    parrafos = [x.strip() for x in texto.split('\n') if x.strip()]
    dentro = ''.join(f'<p style="margin:0 0 {0 if i == len(parrafos) - 1 else 12}px;font:italic 400 19px/1.6 {SERIF};color:{TINTA};">{_html(x)}</p>'
                     for i, x in enumerate(parrafos))
    return _tabla(f'style="border-top:1px solid {AZUL};border-bottom:1px solid {AZUL};padding:20px 0;"', dentro, '0 0 24px'), '\n'.join(parrafos)


def bloque(n, frase, etiqueta, piezas):
    """Apartado opcional: sobre fondo de color y con su etiqueta, para verlo y saltárselo de un vistazo."""
    cabeza = (f'<p style="margin:0 0 10px;font:600 13px/1.3 {SANS};color:{AZUL};">{etiqueta}</p>'
              f'<h2 style="margin:0 0 16px;font:400 24px/1.25 {SERIF};color:{TINTA};">{_html(frase)}</h2>')
    return (_tabla(f'bgcolor="{CELESTE}" style="background:{CELESTE};padding:26px 24px 12px;"', cabeza + ''.join(h for h, _ in piezas), '0 0 14px'),
            '\n\n'.join([f'\n{n:02d}  {frase.upper()}', *(t for _, t in piezas)]))


def pregunta(n, frase, ayuda=''):
    nota = f'<br><span style="font:400 15px/1.5 {SANS};color:{SUAVE};">{_html(ayuda)}</span>' if ayuda else ''
    return (f'<p style="margin:0 0 26px;font:700 17px/1.45 {SANS};color:{TINTA};"><span style="color:{AZUL};">{n}.</span> {_html(frase)}{nota}</p>',
            f'{n}. {frase}' + (f'\n{_plano(ayuda)}' if ayuda else '') + '\n')


def lista(*puntos):
    filas = ''.join(f'<li style="margin:0 0 10px;">{_html(x)}</li>' for x in puntos)
    return f'<ul style="margin:0 0 18px;padding:0 0 0 20px;font:400 16px/1.55 {SANS};color:{TINTA};">{filas}</ul>', '\n'.join('- ' + _plano(x) for x in puntos)


def fichas(filas):
    """Tabla de dos columnas: qué página, en qué estado está y su enlace."""
    celdas = ''.join(f'<tr><td valign="top" width="32%" style="padding:13px 12px 13px 0;border-bottom:1px solid {RAYA};font:400 18px/1.35 {SERIF};color:{TINTA};">{_html(a)}</td>'
                     f'<td valign="top" style="padding:13px 0;border-bottom:1px solid {RAYA};font:400 15px/1.5 {SANS};color:{TINTA};">{_html(b)}</td></tr>' for a, b in filas)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 20px;border-top:1px solid {RAYA};">{celdas}</table>',
            '\n'.join(f'- {a}. {_plano(b)}' for a, b in filas))


def boton(frase, url):
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:6px 0 22px;"><tr><td bgcolor="{AZUL}" style="background:{AZUL};">'
            f'<a href="{escape(url)}" style="display:inline-block;padding:14px 26px;font:600 16px/1.2 {SANS};color:#ffffff;text-decoration:none;">{escape(frase)}</a>'
            '</td></tr></table>', f'{frase}: {url}')


def copiable(texto):
    """Texto para que lo copie tal cual (un enlace HTML, un pie de foto)."""
    dentro = escape(texto, quote=False).replace('\n', '<br>')
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 20px;"><tr>'
            f'<td style="border:1px solid {RAYA};padding:14px 16px;font:400 14px/1.6 {SANS};color:{TINTA};word-break:break-word;">{dentro}</td></tr></table>', texto)


def fin(frase):
    """La raya entre lo necesario y lo opcional."""
    dentro = (f'<p style="margin:0 0 8px;font:400 25px/1.25 {SERIF};color:#ffffff;">{cuestionario.FIN}</p>'
              f'<p style="margin:0;font:400 16px/1.6 {SANS};color:#ffffff;">{_html(frase)}</p>')
    return _tabla(f'bgcolor="{AZUL}" style="background:{AZUL};padding:26px 24px;"', dentro, '36px 0 14px'), f'\n{cuestionario.FIN}\n\n{_plano(frase)}'


def aviso(cabeza, frase):
    """Lo único en rojo del correo: si todo grita, no se oye nada."""
    dentro = (f'<p style="margin:0 0 6px;font:700 17px/1.4 {SANS};color:{ROJO};">{_html(cabeza)}</p>'
              f'<p style="margin:0;font:400 15px/1.6 {SANS};color:{TINTA};">{_html(frase)}</p>')
    return _tabla(f'style="border:1px solid {ROJO};padding:18px 20px;"', dentro, '8px 0 8px'), f'{cabeza.upper()}\n({_plano(frase)})'


def resumen(*puntos):
    """Recordatorio numerado, al final del todo."""
    filas = ''.join(f'<tr><td valign="top" width="34" style="padding:0 0 14px;font:400 22px/1.2 {SERIF};color:{AZUL};">{n}</td>'
                    f'<td valign="top" style="padding:0 0 14px;font:400 16px/1.55 {SANS};color:{TINTA};">{_html(x)}</td></tr>' for n, x in enumerate(puntos, 1))
    dentro = (f'<h2 style="margin:0 0 18px;font:400 24px/1.25 {SERIF};color:{TINTA};">{cuestionario.RESUMEN}</h2>'
              f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{filas}</table>')
    return (_tabla(f'style="border:2px solid {AZUL};padding:24px 22px 10px;"', dentro, '28px 0 14px'),
            '\n'.join([f'\n{cuestionario.RESUMEN.upper()}\n', *(f'- {_plano(x)}' for x in puntos)]))


def despedida(frase):
    return (f'<p style="{TEXTO}margin-top:34px;">{_html(frase)}</p><p style="margin:0;font:400 22px/1.3 {SERIF};color:{TINTA};">{FIRMA}</p>'
            f'<p style="margin:2px 0 0;font:400 14px/1.5 {SANS};color:{SUAVE};">{SECCION} · <a href="{SITIO}{BASE}" style="color:{AZUL};">davidportodiaz.com</a></p>',
            f'{_plano(frase)}\n\n{FIRMA}\n{SECCION} · {SITIO}{BASE}')


def asunto(paso, dato):
    """Si se contesta en su mismo hilo, Gmail pone «Re:» y este no se usa."""
    pila = _pila(dato)
    return {'preguntas': dato['asunto'] or f'{pila}, tu entrevista para «{SECCION}»', 'segundo': f'{pila}, ya tengo algunas cosas para tu página',
            'publicada': f'{pila}, tu entrevista ya está publicada'}[paso]


def montar(piezas, avance):
    """(html, texto). La cabecera es la imagen de la sección, que ya está publicada; sin imágenes se lee igual."""
    html = ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="light"><title>{SECCION}</title></head><body style="margin:0;padding:0;background:#ffffff;">'
            f'<div style="display:none;max-height:0;overflow:hidden;">{escape(avance)}</div>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td align="center" style="padding:0 0 32px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;text-align:left;">'
            f'<tr><td><a href="{SITIO}{BASE}"><img src="{SITIO}/assets/entrevistas/listado-compartir.jpg" width="600" alt="{SECCION}" '
            f'style="display:block;width:100%;height:auto;border:0;font:400 28px/2 {SERIF};color:{AZUL};"></a></td></tr>'
            f'<tr><td style="padding:32px 20px 0;">{"".join(h for h, _ in piezas)}</td></tr></table></td></tr></table></body></html>')
    texto = re.sub(r'\n{3,}', '\n\n', '\n\n'.join(t for _, t in piezas)).strip() + '\n'
    return html, texto


# --- Datos ---

def cargar(ruta: Path) -> dict:
    ruta = ruta.resolve()
    if any((padre / '.git').exists() for padre in ruta.parents):
        raise CorreoError(f'{ruta} está dentro de un repositorio. Los datos de una persona van fuera, en {CARPETA}')
    dato = {**NUEVA, **json.loads(ruta.read_text(encoding='utf-8-sig'))}
    for clave, vacio in NUEVA.items():  # un texto suelto donde va una lista saldría letra a letra
        if isinstance(vacio, list) and isinstance(dato[clave], str):
            dato[clave] = [dato[clave]] if dato[clave].strip() else []
    faltan = [k for k in ('slug', 'nombre', *(() if dato['sin_libro'] else ('libro',))) if not dato[k].strip()]
    if faltan:
        raise CorreoError('Falta en persona.json: ' + ', '.join(faltan))
    if dato['oficio'] not in OFICIOS:
        raise CorreoError('oficio: ' + ', '.join(OFICIOS))
    if len(dato['propias']) > 5:
        raise CorreoError('Cinco preguntas propias como máximo')
    valen = [c['clave'] for c in cuestionario.BANCO if c.get('destino')]
    if set(dato['a_elegir']) - set(valen):
        raise CorreoError('a_elegir: ' + ', '.join(valen))
    if any(not url.startswith('https://') for url in [*dato['enlaces'], *filter(None, [dato['portada'], dato['web']])]):
        raise CorreoError('web, enlaces y portada: direcciones completas, con https://')
    if any(url and not url.startswith(SITIO + '/') for url in dato['en_la_web'].values()):
        raise CorreoError(f'en_la_web: direcciones completas de {SITIO}')
    return dato


def _exige(dato, *claves):
    faltan = [k for k in claves if not dato[k]]
    if faltan:
        raise CorreoError('Falta en persona.json: ' + ', '.join(faltan))


def _pila(dato):
    return dato.get('trato') or dato['nombre'].split()[0]


def _modelo(clave):
    nombre, ruta = EJEMPLOS[clave]
    return f'[{nombre}]({SITIO}{ruta})'


def _a_guia(ancla, frase):
    return f'[{frase}]({SITIO}{GUIA}#{ancla})'


def que_hare(dato):
    ya = dato['en_la_web']
    filas = [('Tu entrevista', f'Con tu foto, tu web y tus redes. Así queda: {_modelo("entrevista")}.')]
    filas.append(('Los libros en los que has trabajado', 'Dime cuáles están publicados y se pueden contar. En su página pondré tu nombre y lo que hiciste.') if dato['sin_libro'] else
                 ('Tu libro', f'[Ya tiene su página]({ya["libro"]}). Dime si falta o sobra algo.' if ya['libro'] else
                  f'Le hago su página, con sinopsis, datos y dónde comprarlo. Como esta: {_modelo("libro")}.'))
    filas.append(('Tu ficha', f'[Ya la tienes]({ya["autor"]}). Mándame lo que quieras cambiar.' if ya['autor'] else
                  f'{"Biografía, trabajos y redes" if dato["sin_libro"] else "Biografía, libros, por dónde empezar y redes"}. Como la de {_modelo("autor")}.'))
    if dato['editorial']:
        filas.append(('Tu editorial', f'[{dato["editorial"]} ya está]({ya["editorial"]}). Si conoces un dato que falte, me sirve.' if ya['editorial'] else
                      f'Doy de alta {dato["editorial"]}. Como esta: {_modelo("editorial")}. Cuéntame lo que sepas: cómo nació, qué publica, si acepta manuscritos.'))
    return filas


INVESTIGAR = """Busca en internet información pública sobre {nombre} ({oficio}) y su libro «{libro}». Es para preparar una entrevista.

Dame solo lo que hayas leído en una página, con su dirección al lado de cada dato, escrita entera (https://…) y como texto, no como enlace con nombre. Si no encuentras algo, escribe «no encontrado».
Si hay varias personas con ese nombre, dime cómo sabes que es la que hizo ese libro.

1. Quién es: de dónde, a qué se dedica, qué más ha publicado y en qué orden.
2. El libro: editorial o autopublicado, ISBN, fecha, páginas, formatos, saga, premios y dirección de la portada más grande.
3. Su web y sus perfiles públicos: la dirección exacta de cada uno.
4. Qué ha contado ya en otras entrevistas y qué preguntas le repiten, para no hacérselas yo.
5. Qué dicen quienes han leído el libro: qué destacan y qué discuten.
6. Tres detalles concretos y poco conocidos de su obra o de su manera de trabajar.
7. Cinco preguntas que solo se le podrían hacer a esta persona. Cada una sale de un dato anterior; dime de cuál.
8. Si tiene editorial: cómo nació, qué publica, si acepta manuscritos y su web.

No incluyas nada de su vida privada que no haya contado en público."""


def investigar(dato):
    """Solo datos públicos: nunca su correo ni lo que contó al escribir."""
    return INVESTIGAR.format(**{k: dato[k] for k in ('nombre', 'oficio', 'libro')}) + '\n'


def preguntas(dato):
    _exige(dato, 'apertura', 'presentacion')
    grupos = cuestionario.correo(dato)
    necesario = sum(len(g) for _, g in grupos[:len(cuestionario.NECESARIO)])
    fotos = ['**Una foto tuya**, lo más grande que la tengas.',
             '**Dos o tres trabajos tuyos** que te guste enseñar y que se puedan publicar.' if dato['sin_libro'] else
             f'**La portada.** He encontrado [esta]({dato["portada"]}); si la tienes más grande, mándamela.' if dato['portada'] else '**La portada del libro** en alta resolución.',
             '**Otras imágenes, si quieres:** tu mesa, un boceto, un mapa, una página con tachones… Lo que te apetezca enseñar.']
    antes = {
        'Tu presentación': [p('Yo abriré la entrevista con este texto. Lo he escrito con lo que me contaste y lo que hay publicado sobre ti:'), cita(dato['presentacion'])],
        'La entrevista': [p('Contesta como si me lo contaras en persona, sin preocuparte de que quede bonito. '
                            'Si ya te han hecho alguna de estas preguntas, me gustará saber qué contestarías ahora.')],
        'Dónde encontrarte': [p('Para que quien lea la entrevista pueda seguirte.')],
        'Fotos y permiso': [p('Adjúntame a este correo:'), lista(*fotos)],
        'Una pregunta más, la que quieras': [p('Elige una, o las que te apetezcan. Van a la entrevista con las demás.')],
        'Tu espacio en la web': [p('La entrevista no se queda sola. La uno a estas páginas para que quien llegue a una te descubra en las demás. No cuestan nada.'), fichas(que_hare(dato)),
                                 p('A veces alguien llega buscando el mapa de una novela y acaba descubriendo a quien la escribió. Cuanto más tengan que no esté en otra parte, más fácil es que pase.')],
        'Que te encuentren en internet': [
            lista(('**En tu web,**' if dato['web'] else '**Si tienes web o blog,**') + ' enlaza la entrevista desde ' + ('la página donde te presentas' if dato['sin_libro'] else 'tu página de prensa o la del libro') + '. Así el buscador entiende que todo habla de la misma persona. Te mandaré el enlace listo para pegar.',
                  *(() if dato['web'] else ('**Si no la tienes,** tu entrevista y tu ficha pueden hacer de página tuya: ponlas en tus perfiles' + ('.' if dato['sin_libro'] else ' o al final del libro.'),)),
                  '**En redes,** al compartir la entrevista sale sola una imagen con tu foto y una frase tuya. Te mandaré también el texto.'),
            p(f'{_a_guia("con-web", "En la guía lo explico paso a paso")}, con ejemplos para copiar.')],
        '¿Hacemos algo juntos?': [p('Hay cosas que se quedan pequeñas en una entrevista y dan para una página entera: ' + ('un boceto descartado, una frase que se resistió, algo que guardas' if dato['sin_libro'] else 'una escena que quitaste, lo que hay de verdad en tu libro, algo que guardas') + ' en un cajón y nunca supiste dónde publicar. Aquí tienen sitio. '
                                    f'{_a_guia("juntos", "Tienes más ideas en la guía")}, aunque seguro que se te ocurre otra mejor.')],
        '¿Te echo un cable?': [p(f'En la web tengo publicadas unas cuantas [herramientas gratuitas para quien escribe]({SITIO}/herramientas/) y tengo ganas de seguir haciendo más. Piensa en esa tarea que repites y que alguien tendría que haberte resuelto ya: a lo mejor es la siguiente.')],
        'Cajón desastre': [p('Si después de todo esto has llegado hasta aquí, eres una persona muy constante. Y valiente. Te dejo este cajón para lo que se haya quedado fuera, también para eso que ibas a callarte pensando que no me interesaría.')],
    }
    hechas = {titulo: [*antes[titulo], *(pregunta(k, frase, ayuda) for k, _, frase, ayuda in grupo)] for titulo, grupo in grupos}
    if dato['enlaces']:
        hechas['Dónde encontrarte'].append(lista(*(f'[{re.sub("^https://(www[.])?", "", x).rstrip("/")}]({x})' for x in dato['enlaces'])))
    piezas = [p(f'Hola, {_pila(dato)}:'), p('Muchas gracias por escribirme. ' + dato['apertura']), p('Me encantaría entrevistarte. Lo haremos por correo y sin prisa:'),
              fichas([('Yo preparo', 'Ya he escrito tu presentación y unas preguntas pensadas para ti.'),
                      ('Tú contestas', '**Responde a este mismo correo**, debajo de cada pregunta o con su número. Puedes hacerlo en varios ratos y saltarte las que no te encajen.'),
                      ('Seguimos hablando', 'Leo lo que me cuentas y, si me quedo con ganas de más, te repregunto.'),
                      ('Se publica', 'Te aviso con el enlace, una imagen y un texto para compartirla.')]),
              p('**Lo que necesito de ti** para empezar: que revises tu presentación, contestes a la entrevista, me digas dónde encontrarte y me mandes las fotos con tu permiso. '
                f'Las {necesario} primeras preguntas van sobre fondo blanco y casi todas son cortas: con eso ya preparo la entrevista. Lo que verás después en color es opcional y puede esperar a otro día.'),
              aviso('Importante: todos los contenidos deben ser inéditos',
                    'Cuando dos páginas cuentan lo mismo, Google suele enseñar solo una. Si me mandas textos que ya hayas publicado en otra entrevista o en una web, '
                    'puede que la tuya no salga y perdamos lectores por el camino.')]
    for n, (nombre, _) in enumerate(cuestionario.NECESARIO, 1):
        piezas += [titulo(n, nombre), *hechas[nombre]]
    piezas.append(fin('Con esto ya puedes darle a responder. Lo que sigue es para cuando tengas un rato: lee solo lo que te interese.'))
    for n, ((nombre, _), etiqueta) in enumerate(zip(cuestionario.OPCIONAL, cuestionario.ETIQUETAS, strict=True), n + 1):
        piezas.append(bloque(n, nombre, etiqueta, hechas[nombre]))
    piezas.append(resumen('**Contenido único.** Textos que no estén en otra web, para que Google te enseñe y te encuentren.',
                          '**Contenido tuyo.** ' + ('En la entrevista y en tu ficha' if dato['sin_libro'] else 'En la entrevista, en tu libro y en tu ficha') + ', lo que solo puedes contar tú es lo que te diferencia.',
                          f'**Para empezar me basta con lo blanco:** las {necesario} preguntas, tu foto y {"dos o tres trabajos tuyos" if dato["sin_libro"] else "la portada"}.',
                          '**Sin prisa y en este mismo correo.** Lo opcional puede llegar otro día.',
                          '**Cualquier idea que tengas, cuéntamela.** Siempre estoy dispuesto a colaborar y a mejorar lo que haya.'))
    piezas.append(despedida(cuestionario.DESPEDIDA))
    return montar(piezas, f'Tu presentación y {necesario} preguntas sobre ' + ('tu trabajo' if dato['sin_libro'] else f'«{dato["libro"]}»'))


ENCARGOS = {
    'resenas': ('Tus reseñas', 'Elige un libro que hayas leído y cuéntame en 250 o 400 palabras qué tiene, qué no te convenció y a qué tipo de lector se lo recomendarías. Sin destripar el final. Saldrá en la ficha del libro con tu firma y tu enlace. Con una basta para empezar.'),
    'rincon': ('Tu rincón', 'Podemos abrirlo con una presentación de tres líneas y un primer artículo. Después vas añadiendo cuando te apetezca. Una escena de tu trabajo o el antes y el después de una página son buenos comienzos.'),
    'lista': ('Tu biblioteca', 'Cinco libros que hayan dejado huella en tu manera de escribir o de leer, con dos o tres líneas sobre qué te llevas de cada uno. La publico con tu firma.'),
    'lugares': ('Los lugares de tu libro', 'Elige de tres a cinco sitios, reales o inventados, y cuéntame qué pasa en cada uno. Si tienes fotos hechas por ti, mándamelas.'),
    'dudas': ('Dudas de lectores', 'Mándame las cinco preguntas que más te hacen y tu respuesta. Las pongo en la ficha de tu libro.'),
    'club': ('Club de lectura de una página', 'Dime qué página eliges, cópiame un fragmento corto y escribe tres preguntas para comentarla. Si quieres, añade qué contestarías tú a la última.'),
    'pronuncia': ('Así se pronuncia', 'Grábame con el móvil una nota de voz con los nombres que más se atascan, uno detrás de otro, y escríbemelos en el mismo orden.'),
    'personajes': ('Quién es quién', 'Hazme una lista de personajes con una línea cada uno: quién es al empezar el libro y con quién se relaciona. Nada de lo que pasa después.'),
    'portada': ('La portada que pudo ser', 'Mándame dos o tres bocetos descartados, una línea sobre cada uno y el nombre de quien los hizo. Si no son tuyos, pregúntale antes si le parece bien.'),
    'idiomas': ('Una frase, dos versiones', 'Elige una frase, mándame las dos versiones y cuéntame qué se perdía en la primera. Si trabajas con la voz, dos notas de audio.'),
    'escena': ('La escena eliminada', 'Mándame la escena, de una página o dos, y tres líneas sobre por qué la quitaste. Si destripa algo, avísame y lo pongo delante.'),
    'verdad': ('Qué hay de verdad', 'Elige tres detalles de tu libro y dime cuál es real, cuál inventado y cuál está a medias, con la historia de cada uno.'),
    'final': ('Después del final', 'Escribe entre 150 y 300 palabras sobre lo que hace uno de tus personajes al día siguiente de terminar el libro. Avisaré de que es para quien ya lo ha leído.'),
    'rara': ('La búsqueda más rara', 'Cuéntame tres cosas insólitas que tuviste que averiguar, para qué te hacían falta y dónde acabaste encontrándolas.'),
    'diccionario': ('El diccionario del libro', 'Escoge cinco palabras de tu libro y dime qué significa cada una y de dónde sale.'),
    'escondido': ('A plena vista', 'Señálame tres detalles escondidos en el texto o en las ilustraciones y la página donde está cada uno.'),
    'conjunta': ('Sorteo o lectura conjunta', 'Dime cuántos ejemplares podrías aportar o qué semanas te vendrían bien, y te propongo un plan.'),
}


def segundo(dato, texto):
    """Solo lleva los bloques que hacen falta según lo contestado."""
    _exige(dato, 'apertura_segundo')
    r, _, _ = cuestionario.leer(texto, dato)
    faltan = list(dato['faltan'])
    if not r.get('permiso'):
        faltan.append('tu permiso para publicar las respuestas y las imágenes en davidportodiaz.com y en mis redes')
    bloques = []
    if dato['contesto']:
        bloques.append(('Lo que me comentabas', [p(x) for x in dato['contesto']]))
    if dato['repregunta']:
        bloques.append(('Me he quedado con ganas de más', [pregunta(i, x) for i, x in enumerate(dato['repregunta'], 1)]))
    if faltan:
        bloques.append(('Me falta', [lista(*(x[0].upper() + x[1:] + '.' for x in faltan))]))
    if dato['frase']:
        bloques.append(('Tu frase', [p('De todo lo que me has escrito, esto lo pondría en grande junto a tu foto:'), cita(f'«{dato["frase"]}»'), p('¿Te gusta o prefieres otra?')]))
    if not dato['en_la_web']['libro'] and not dato['sin_libro']:
        datos = ('Título completo, ISBN, páginas, fecha y formatos.',) if dato['autopublicado'] else ()
        datos += 'Una sinopsis con palabras nuevas, distinta de la contraportada.', 'El enlace donde prefieres que se compre.'
        extra = 'Como lo has publicado tú, lo doy de alta a mano. Mándame:' if dato['autopublicado'] else 'De los datos me encargo yo. Mándame lo que solo tienes tú:'
        bloques.append(('La ficha de tu libro', [p(f'{extra}'), lista(*datos, 'Lo que quieras enseñar: primer capítulo, el enlace a un booktrailer, mapa, canciones, premios.'), p(f'Así queda una completa: {_modelo("libro")}.')]))
    tiene, url = cuestionario.web(r, dato['web'])
    if tiene == 'si':
        bloques.append(('Tu web', [p(f'¿En qué página de {"[tu web](" + url + ")" if url else "tu web"} pondrías la entrevista? Van bien la de prensa, la de «Sobre mí» o la del libro. Cuando se publique te mando el enlace listo para pegar.'),
                                   p(f'{_a_guia("con-web", "Aquí explico el resto")}, con unos datos que ayudan al buscador a saber qué perfiles son tuyos.')]))
    elif tiene == 'quiere':
        bloques.append(('Tu futura web', [p('Si mañana la tuvieras, ¿qué te gustaría que encontrara quien llega por primera vez a conocerte? Cuéntamelo y te digo por dónde empezaría yo.'),
                                          p(f'Mientras, tu entrevista y tu ficha pueden hacer de página tuya. {_a_guia("sin-web", "Aquí tienes otros sitios gratuitos donde estar")}.')]))
    elif tiene == 'no':
        bloques.append(('Sin web también te encuentran', [p(f'Tu entrevista y tu ficha tendrán una dirección fija que puedes poner en tus perfiles o al final del libro. {_a_guia("sin-web", "Aquí tienes otros sitios gratuitos donde estar")}.')]))
    elegidas = cuestionario.colaboraciones(r)
    bloques += [(ENCARGOS[c][0], [p(ENCARGOS[c][1])]) for c in elegidas]
    if len(elegidas) > 1:
        bloques[-len(elegidas)][1].insert(0, p('Has elegido varias cosas. Empieza por la que más te apetezca; las demás pueden esperar.'))
    if dato['editorial'] and not dato['en_la_web']['editorial']:
        bloques.append((dato['editorial'], [p(f'Estoy preparando su página, como la de {_modelo("editorial")}. Si sabes algo que no cuenten en su web, me ayuda: cómo nació, si acepta manuscritos o cómo es trabajar con ellos.')]))
    piezas = [p(f'Hola, {_pila(dato)}:'), p(dato['apertura_segundo'])]
    if bloques:
        piezas.append(p('Ya estoy preparando tu página. Contesta solo a lo que te apetezca' + (', menos a «Me falta», que lo necesito para publicar.' if faltan else '.')))
    else:
        piezas.append(p('Lo tengo todo. Preparo tu página y te aviso en cuanto esté.'))
    for n, (nombre, dentro) in enumerate(bloques, 1):
        piezas += [titulo(n, nombre), *dentro]
    return montar([*piezas, despedida('Un abrazo,')], 'He leído tus respuestas')


def publicada(dato):
    url, nombre, libro, ya = f'{SITIO}{BASE}{dato["slug"]}/', dato['nombre'], dato['libro'], dato['en_la_web']
    de, sobre = ('mi trabajo', '') if dato['sin_libro'] else (f'«{libro}»', f' sobre «{libro}»')
    fichas_ya = [(a, f'[Ver la página]({ya[k]})') for a, k in (('Tu libro', 'libro'), ('Tu ficha', 'autor'), ('Tu editorial', 'editorial')) if ya[k]]
    piezas = [p(f'Hola, {_pila(dato)}:'), p('Tu entrevista ya está publicada. Léela con calma y, si quieres cambiar algo, dímelo.'), boton('Leer mi entrevista', url)]
    if fichas_ya:
        piezas += [p('También puedes ver:'), fichas(fichas_ya)]
    piezas += [titulo(1, 'Para compartirla'), p('Te adjunto la imagen con tu foto y tu frase. En WhatsApp, X o Facebook sale sola al pegar el enlace. Este texto te vale para cualquier red:'),
               copiable((dato['compartir'] or f'He pasado por «{SECCION}» para hablar de {de}, de cómo trabajo y de los libros que recomiendo.') + f'\n{url}'),
               p('En Instagram, sube la imagen a una historia y añade el adhesivo de enlace.'),
               titulo(2, 'Para presentarte'), p('Inclúyela en tu biografía, en tu dossier o cuando escribas a una librería. Si tienes web, pega esto en ' + ('la página donde te presentas:' if dato['sin_libro'] else 'la página de prensa o en la del libro:')),
               copiable(f'<a href="{url}">Entrevista a {nombre}{sobre}</a>'),
               p(f'Si no la tienes, pon la dirección de la entrevista en tus perfiles. {_a_guia("compartir", "Aquí hay más ideas")}.'),
               titulo(3, 'Y ahora'), p('Avísame cuando tengas ' + ('un trabajo nuevo' if dato['sin_libro'] else 'un libro nuevo') + ', un premio o una presentación y actualizo tu ficha. Y si conoces a alguien que escriba, traduzca, ilustre o narre y a quien le gustaría participar, pásale mi contacto.'),
               despedida('Gracias por contármelo. Un abrazo,')]
    return montar(piezas, f'Ya se puede leer: {nombre}' + ('' if dato['sin_libro'] else f' y «{libro}»'))


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('paso', choices=('nueva', 'investigar', 'preguntas', 'segundo', 'publicada'))
    a.add_argument('persona', help='persona.json (o el slug, con «nueva»)')
    a.add_argument('--respuestas', type=Path, help='por defecto, respuestas.txt junto a persona.json')
    o = a.parse_args()
    if o.paso == 'nueva':
        if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', o.persona):
            raise CorreoError('El slug va en minúsculas, sin acentos y con guiones')
        ruta = CARPETA / o.persona / 'persona.json'
        if ruta.exists():
            raise CorreoError(f'Ya existe {ruta}: no se pisa')
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({**NUEVA, 'slug': o.persona}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(ruta)
        return
    ruta = Path(o.persona)
    dato = cargar(ruta)
    dato['enviado'] = cuestionario.enviado(ruta)
    if o.paso == 'investigar':
        salida = ruta.with_name('investigar.txt')
        salida.write_text(investigar(dato), encoding='utf-8', newline='\n')
        print(salida)
        return
    if o.paso == 'segundo':
        suyo = (o.respuestas or ruta.with_name('respuestas.txt')).read_text(encoding='utf-8-sig')
        html, texto = segundo(dato, suyo)
        dicho = cuestionario.leer(suyo, dato)[0]
        for clave in ('colaborar', 'cable', 'cajon', 'web', 'redes', 'requisitos', 'presentacion'):
            if dicho.get(clave):
                print(f'Para leer ({clave}):', dicho[clave])
        if any(map(dicho.get, ('colaborar', 'cable', 'cajon'))) and not dato['contesto']:
            print('OJO: propone o pide algo y `contesto` está vacío')
    else:
        html, texto = {'preguntas': preguntas, 'publicada': publicada}[o.paso](dato)
    if o.paso == 'preguntas':
        cuestionario.recordar(ruta, dato)
    print('Asunto:', asunto(o.paso, dato))
    for sufijo, contenido in (('.html', html), ('.txt', texto)):
        salida = ruta.with_name(o.paso + sufijo)
        salida.write_text(contenido, encoding='utf-8', newline='\n')
        print(salida)


if __name__ == '__main__':
    main()
