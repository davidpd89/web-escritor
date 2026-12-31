#!/usr/bin/env python3
"""Los tres correos de «La voz del libro», listos para pegar en un borrador de Gmail. No envía nada.

    python scripts/entrevista_correo.py nueva ana-perez             crea ~/Entrevistas/ana-perez/persona.json para rellenar
    python scripts/entrevista_correo.py preguntas <persona.json>    primer correo: presentación, preguntas y qué haremos
    python scripts/entrevista_correo.py segundo <persona.json>      según lo contestado (respuestas.txt, en la misma carpeta)
    python scripts/entrevista_correo.py publicada <persona.json>    aviso con los enlaces y los textos para compartir

Deja <paso>.html y <paso>.txt junto a persona.json. Son datos personales: se niega a trabajar dentro de un repositorio.
Las preguntas salen de entrevista_cuestionario.py y los ejemplos de entrevista_paginas.py. Proceso: docs/entrevistas-proceso.md.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
from html import escape
from pathlib import Path

import entrevista_cuestionario as cuestionario
from entrevista_paginas import CUESTIONARIO, EJEMPLOS, GUIA, SITIO
from entrevistas import BASE, OFICIOS, SECCION

CARPETA = Path.home() / 'Entrevistas'
FIRMA = 'David Porto'
NUEVA = {
    'slug': '', 'nombre': '', 'oficio': 'Escritura', 'libro': '',
    'asunto': '',        # del primer correo, con algo suyo: «Clara, aquella llave que no abría ninguna puerta»
    'apertura': '',      # una frase sobre lo que contó en su correo
    'presentacion': '',  # la presentación que valida, 60-90 palabras
    'propias': [],       # 2 o 3 preguntas pensadas para esa persona (5 como máximo)
    'editorial': '',     # vacío si lo publicó por su cuenta
    'autopublicado': False,
    'en_la_web': {'libro': '', 'autor': '', 'editorial': ''},  # direcciones de las fichas que ya existan
    'apertura_segundo': '', 'repregunta': [], 'faltan': [],     # segundo correo; en `faltan`: foto, portada…
    'compartir': '',     # último correo: el texto que ella pondría en sus redes, con un detalle de la entrevista
}

# Azules de la web. Todo en línea: Gmail quita las hojas de estilo al reenviar y al pegar.
TINTA, AZUL, SUAVE, CELESTE, RAYA = '#171412', '#1d4f96', '#55798A', '#EFF6F9', '#C9DCE4'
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


def cita(texto):
    parrafos = [x.strip() for x in texto.split('\n') if x.strip()]
    dentro = ''.join(f'<p style="margin:0 0 {0 if i == len(parrafos) - 1 else 12}px;font:italic 400 18px/1.6 {SERIF};color:{TINTA};">{_html(x)}</p>'
                     for i, x in enumerate(parrafos))
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 20px;"><tr>'
            f'<td bgcolor="{CELESTE}" style="background:{CELESTE};padding:22px 24px;">{dentro}</td></tr></table>', '\n'.join(parrafos))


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


def fin():
    return (f'<p style="margin:30px 0 0;padding:14px 0;border-top:1px solid {RAYA};font:italic 400 16px/1.4 {SERIF};color:{SUAVE};">{cuestionario.FIN}</p>',
            '\n' + cuestionario.FIN)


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
    faltan = [k for k in ('slug', 'nombre', 'libro') if not dato[k].strip()]
    if faltan:
        raise CorreoError('Falta en persona.json: ' + ', '.join(faltan))
    if dato['oficio'] not in OFICIOS:
        raise CorreoError('oficio: ' + ', '.join(OFICIOS))
    if len(dato['propias']) > 5:
        raise CorreoError('Cinco preguntas propias como máximo')
    if any(url and not url.startswith(SITIO + '/') for url in dato['en_la_web'].values()):
        raise CorreoError(f'en_la_web: direcciones completas de {SITIO}')
    return dato


def _exige(dato, *claves):
    faltan = [k for k in claves if not dato[k]]
    if faltan:
        raise CorreoError('Falta en persona.json: ' + ', '.join(faltan))


def _pila(dato):
    return dato.get('trato') or dato['nombre'].split()[0]


def enlace_cuestionario(dato):
    """Los datos van detrás de «#»: el navegador no los manda al servidor y la página los quita de la dirección."""
    carga = {'n': _pila(dato), 'l': dato['libro'], 'o': dato['oficio'], 'i': dato['presentacion'], 'p': dato['propias']}
    crudo = json.dumps(carga, ensure_ascii=False, separators=(',', ':')).encode()
    return f'{SITIO}{CUESTIONARIO}#p=' + base64.urlsafe_b64encode(crudo).decode().rstrip('=')


def _modelo(clave):
    nombre, ruta = EJEMPLOS[clave]
    return f'[{nombre}]({SITIO}{ruta})'


def _a_guia(ancla, frase):
    return f'[{frase}]({SITIO}{GUIA}#{ancla})'


def que_hare(dato):
    ya = dato['en_la_web']
    filas = [('Tu entrevista', f'Con tu foto, tu web y tus redes. Así queda: {_modelo("entrevista")}.')]
    filas.append(('Tu libro', (f'[Ya tiene su ficha]({ya["libro"]}). Dime si falta o sobra algo.' if ya['libro'] else
                               f'Le hago su ficha, con sinopsis, datos y dónde comprarlo. Como esta: {_modelo("libro")}.')
                  + ' Puedes añadir el primer capítulo, el booktrailer, una lista de canciones o un mapa.'))
    filas.append(('Tu ficha', f'[Ya la tienes]({ya["autor"]}). Mándame lo que quieras cambiar.' if ya['autor'] else
                  f'Biografía, libros, por dónde empezar y redes. Como la de {_modelo("autor")}.'))
    if dato['editorial']:
        filas.append(('Tu editorial', f'[{dato["editorial"]} ya está]({ya["editorial"]}). Si conoces un dato que falte, me sirve.' if ya['editorial'] else
                      f'Doy de alta {dato["editorial"]}. Como esta: {_modelo("editorial")}. Cuéntame lo que sepas: cómo nació, qué publica, si acepta manuscritos.'))
    return filas


def preguntas(dato):
    _exige(dato, 'apertura', 'presentacion')
    grupos = cuestionario.correo(dato['propias'])
    total = sum(len(g) for _, g in grupos)
    antes = {
        'Tu presentación': [p('He preparado un primer borrador, con lo que me contaste y lo que he leído sobre ti, para que no empieces de cero. Corrígelo, añade lo que falte o cámbialo entero: tú decides cómo presentarte.'), cita(dato['presentacion'])],
        'La entrevista': [p('Contesta como si me lo contaras en persona, sin preocuparte de que quede bonito. Solo te pido que sean palabras nuevas, que no estén ya en otra web.')],
        'Dónde encontrarte': [p('Lo que me digas aquí saldrá en tu página con su enlace.')],
        '¿Hacemos algo más?': [p('Es opcional y no hace falta decidirlo ahora: primero, tu página. Si después te apetece escribir, tienes sitio en mi web, con tu firma y un enlace a la tuya o a tus redes:'),
                               lista('**Reseñas** de libros que hayas leído.', '**Tu rincón**, un apartado con tus artículos.', '**Tu biblioteca:** cinco libros que te han marcado.',
                                     '**Los lugares de tu libro**, con tus fotos.')],
        'Fotos y permiso': [p('Adjunta una foto tuya y la portada del libro, lo más grandes que las tengas.')],
    }
    ayudas = {'web': 'Si la tienes, ponme la dirección. Si no, dime si te gustaría tenerla.', 'colaborar': 'O cuéntame una idea tuya. Las raras también valen.',
              'permiso': 'Dime también si prefieres ver antes la página o si hay algo que no quieras que publique.'}
    piezas = [p(f'Hola, {_pila(dato)}:'), p('Gracias por escribirme. ' + dato['apertura']),
              p(f'Te propongo una entrevista por escrito, sin prisa. Con ella prepararé tres páginas enlazadas entre sí: la entrevista, la de tu libro y la tuya, para que quien llegue a una te descubra en las demás.'),
              p(f'Son {total} preguntas. **Contesta a este correo**, debajo de cada una o con su número, y sáltate las que no encajen contigo.'),
              p('Si te resulta más cómodo, contesta desde esta página. No tienes que terminarla de una vez: lo que escribas se queda guardado en tu navegador.'),
              boton('Abrir mi cuestionario', enlace_cuestionario(dato))]
    n = 0
    for n, (nombre, grupo) in enumerate(grupos, 1):
        piezas += [titulo(n, nombre), *antes[nombre], *(pregunta(k, frase, ayudas.get(clave, ayuda)) for k, clave, frase, ayuda in grupo)]
    piezas += [fin(), titulo(n + 1, 'Qué haré yo'),
               p('Estas son tus páginas, con un ejemplo de cada una. No cuestan nada.'), fichas(que_hare(dato)),
               p('Si prefieres que no publique alguna, dímelo. Y si echas en falta un apartado, propónmelo.'),
               p(f'Si quieres saber más, {_a_guia("que-hago", "aquí lo explico a fondo")}: cómo trabajo, qué poner en tu web si la tienes y dónde conviene estar si no.'),
               despedida('Tengo ganas de leerte. Un abrazo,')]
    return montar(piezas, f'Tu presentación y {total} preguntas sobre «{dato["libro"]}»')


ENCARGOS = {
    'resenas': ('Tus reseñas', 'Elige un libro que hayas leído y cuéntame en 250 o 400 palabras qué tiene, qué no te convenció y a quién se lo darías. Sin destripar el final. Saldrá en la ficha del libro con tu firma y tu enlace. Con una basta para empezar.'),
    'rincon': ('Tu rincón', 'Podemos abrirlo con una presentación de tres líneas y un primer artículo. Después vas añadiendo cuando te apetezca. Una escena de tu trabajo o el antes y el después de una página son buenos comienzos.'),
    'lista': ('Tu biblioteca', 'Cinco libros que hayan dejado huella en tu manera de escribir o de leer, con dos o tres líneas sobre qué te llevas de cada uno. La publico con tu firma.'),
    'lugares': ('Los lugares de tu libro', 'Elige de tres a cinco sitios, reales o inventados, y cuéntame qué pasa en cada uno. Si tienes fotos hechas por ti, mándamelas.'),
    'dudas': ('Dudas de lectores', 'Mándame las cinco preguntas que más te hacen y tu respuesta. Las pongo en la ficha de tu libro.'),
    'conjunta': ('Sorteo o lectura conjunta', 'Dime cuántos ejemplares podrías aportar o qué semanas te vendrían bien, y te propongo un plan.'),
}


def segundo(dato, texto):
    """Solo lleva los bloques que hacen falta según lo contestado."""
    _exige(dato, 'apertura_segundo')
    r, _, _ = cuestionario.leer(texto, dato['propias'])
    faltan = list(dato['faltan'])
    if not r.get('permiso'):
        faltan.append('tu permiso para publicar las respuestas y las imágenes en davidportodiaz.com y en mis redes')
    if not r.get('frase'):
        faltan.append('una frase que te defina, de 15 palabras como máximo')
    bloques = []
    if dato['repregunta']:
        bloques.append(('Me he quedado con ganas de más', [pregunta(i, x) for i, x in enumerate(dato['repregunta'], 1)]))
    if faltan:
        bloques.append(('Me falta', [lista(*(x[0].upper() + x[1:] + '.' for x in faltan))]))
    if not dato['en_la_web']['libro']:
        datos = ('Título completo, ISBN, páginas, fecha y formatos.',) if dato['autopublicado'] else ()
        datos += 'Una sinopsis con palabras nuevas, distinta de la contraportada.', 'El enlace donde prefieres que se compre.'
        extra = 'Como lo has publicado tú, lo doy de alta a mano. Mándame:' if dato['autopublicado'] else 'De los datos me encargo yo. Mándame lo que solo tienes tú:'
        bloques.append(('La ficha de tu libro', [p(f'{extra}'), lista(*datos, 'Lo que quieras enseñar: primer capítulo, booktrailer, mapa, canciones, premios.'), p(f'Así queda una completa: {_modelo("libro")}.')]))
    tiene, url = cuestionario.web(r)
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
    fichas_ya = [(a, f'[Ver la página]({ya[k]})') for a, k in (('Tu libro', 'libro'), ('Tu ficha', 'autor'), ('Tu editorial', 'editorial')) if ya[k]]
    piezas = [p(f'Hola, {_pila(dato)}:'), p('Tu entrevista ya está publicada. Léela con calma y, si quieres cambiar algo, dímelo.'), boton('Leer mi entrevista', url)]
    if fichas_ya:
        piezas += [p('También puedes ver:'), fichas(fichas_ya)]
    piezas += [titulo(1, 'Para compartirla'), p('Te adjunto la imagen con tu foto y tu frase. En WhatsApp, X o Facebook sale sola al pegar el enlace. Este texto te vale para cualquier red:'),
               copiable((dato['compartir'] or f'He pasado por «{SECCION}» para hablar de «{libro}», de cómo trabajo y de los libros que recomiendo.') + f'\n{url}'),
               p('En Instagram, sube la imagen a una historia y añade el adhesivo de enlace.'),
               titulo(2, 'Para presentarte'), p('Inclúyela en tu biografía, en tu dossier o cuando escribas a una librería. Si tienes web, pega esto en la página de prensa o en la del libro:'),
               copiable(f'<a href="{url}">Entrevista a {nombre} sobre «{libro}»</a>'),
               p(f'Si no la tienes, pon la dirección de la entrevista en tus perfiles. {_a_guia("compartir", "Aquí hay más ideas")}.'),
               titulo(3, 'Y ahora'), p('Avísame cuando tengas un libro nuevo, un premio o una presentación y actualizo tu ficha. Y si conoces a alguien que escriba, traduzca, ilustre o narre y a quien le gustaría participar, pásale mi contacto.'),
               despedida('Gracias por contármelo. Un abrazo,')]
    return montar(piezas, f'Ya se puede leer: {nombre} y «{libro}»')


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('paso', choices=('nueva', 'preguntas', 'segundo', 'publicada'))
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
    if o.paso == 'segundo':
        html, texto = segundo(dato, (o.respuestas or ruta.with_name('respuestas.txt')).read_text(encoding='utf-8-sig'))
    else:
        html, texto = {'preguntas': preguntas, 'publicada': publicada}[o.paso](dato)
    print('Asunto:', asunto(o.paso, dato))
    for sufijo, contenido in (('.html', html), ('.txt', texto)):
        salida = ruta.with_name(o.paso + sufijo)
        salida.write_text(contenido, encoding='utf-8', newline='\n')
        print(salida)


if __name__ == '__main__':
    main()
