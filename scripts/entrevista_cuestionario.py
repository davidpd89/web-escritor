#!/usr/bin/env python3
"""El cuestionario de «La voz del libro», en un solo sitio.

De aquí salen la página del cuestionario, las preguntas del correo (entrevista_correo.py) y la lectura de las respuestas
(`leer`, que usa entrevista_alta.py). Cambiar una pregunta es cambiarla aquí.
"""
from __future__ import annotations

import re
import unicodedata

MARCA = '■'  # delante de cada pregunta en el texto que devuelve la persona
OFICIOS = ('Escritura', 'Traducción', 'Ilustración', 'Narración')


def campo(clave, pregunta, ayuda='', tipo='texto', **mas):
    """tipo: linea, texto u opcion (una), varias (casillas). `si=(clave, valor)`: solo se enseña con esa respuesta.
    `oficio`: solo para ese oficio. `destino`: dónde cae en data/entrevistas/<slug>.json."""
    return {'clave': clave, 'p': pregunta, 'ayuda': ayuda, 'tipo': tipo, **mas}


# (clave, título, tiempo, explicación, campos)
PASOS = (
    ('entrevista', 'La entrevista', '15 minutos', 'Contesta como hablas. Sáltate lo que no encaje contigo.', (
        campo('frase', 'Una frase que te defina', 'Quién eres cuando no hablas de tus libros. 15 palabras como máximo; saldrá en grande junto a tu foto.', 'linea', destino='frase'),
        campo('sobre_el_libro', '¿De qué va tu libro, contado a un amigo?', 'Dos o tres frases tuyas, distintas de la contraportada.', destino='sobre_el_libro'),
        campo('chispa', '¿De dónde salió?', 'La imagen, la conversación o el enfado con el que empezó todo, y cuándo supiste que ahí había un libro.', destino='chispa'),
        campo('trozo_cita', 'Copia tu frase favorita del libro', 'Una o dos líneas.', destino='trozo.cita'),
        campo('trozo_texto', '¿Por qué esa?', destino='trozo.texto'),
        campo('camino', '¿Cómo acabaste haciendo esto?', destino='preguntas'),
        campo('lector', '¿Qué libro te hizo lector o lectora?', destino='preguntas'),
        campo('manias', '¿Tienes alguna manía al trabajar?', destino='preguntas'),
        campo('dificil', '¿Qué fue lo más difícil de este libro y cómo lo resolviste?', destino='preguntas'),
        campo('borrador', '¿Qué cambió más entre el primer borrador y el libro publicado?', oficio='Escritura', destino='preguntas'),
        campo('palabra', '¿Qué palabra o frase te costó más traducir y qué hiciste con ella?', oficio='Traducción', destino='preguntas'),
        campo('escena', '¿Cómo decides qué escena se dibuja y cuál se deja imaginar?', oficio='Ilustración', destino='preguntas'),
        campo('voz', '¿Cómo encuentras la voz de cada personaje?', oficio='Narración', destino='preguntas'),
        campo('mesa', '¿Cómo es tu mesa mientras trabajas?', 'Si quieres, adjunta una foto.', destino='preguntas'),
        campo('lugar', '¿Hay un sitio real detrás de tu libro?', 'Un pueblo, una calle, una casa. ¿Qué hay allí y qué cambiaste?', destino='preguntas'),
        campo('dicho', '¿Qué te ha dicho un lector que no se te olvida?', destino='preguntas'),
        campo('consejo', '¿Qué te habría gustado saber antes de publicar?', destino='preguntas'),
        campo('pregunta', '¿Qué pregunta te gustaría que te hicieran y nadie te hace?', 'Escríbela y, en la línea siguiente, contéstala.', destino='libre'),
        campo('heredada', '¿Qué le preguntarías a la próxima persona que entreviste?', 'Se la haré de tu parte.', destino='preguntas'),
    )),
    ('linea', 'En una línea', '2 minutos', 'Lo primero que se te ocurra.', tuple(
        campo('r_' + clave, texto, tipo='linea', destino='rapidas') for clave, texto in (
            ('papel', 'Papel o pantalla'), ('hora', 'Mañana o noche'), ('musica', 'Música o silencio'), ('final', 'Final cerrado o abierto'),
            ('palabra', 'Una palabra que te guste'), ('sitio', 'Un sitio para leer'), ('cena', 'Con qué personaje cenarías'),
            ('regalo', 'Qué libro regalas')))),
    ('lectores', 'Para quién es', '5 minutos', 'Ayuda a que el libro llegue a quien le va a gustar.', (
        campo('lectores', '¿A quién se lo darías?', destino='lectores'),
        campo('se_parece', '¿Qué libros, películas o series le gustan a quien disfruta del tuyo?', destino='se_parece'),
        campo('empezar', 'Si tienes varios libros, ¿por cuál se empieza?', destino='empezar'),
        campo('estanteria', 'Tres libros de otras personas que recomiendas', 'Título, autor y una línea de por qué. Uno por línea.', destino='estanteria'),
    )),
    ('ti', 'Sobre ti', '3 minutos', 'Lo que saldrá en tu ficha. Deja en blanco lo que no quieras publicar.', (
        campo('presentacion', 'La presentación que te he escrito, ¿está bien?', 'Dime qué cambiarías o qué está mal.'),
        campo('firma', '¿Con qué nombre firmas?', tipo='linea'),
        campo('bio', 'Tu biografía, con palabras nuevas', 'Tres a cinco líneas que no estén ya en otra web.'),
        campo('web', '¿Tienes página web?', tipo='opcion', opciones=('Sí', 'No', 'No, pero me gustaría')),
        campo('web_url', 'Dirección de tu web', tipo='linea', si=('web', 'Sí')),
        campo('redes', 'Tus redes y perfiles', 'Pega los enlaces: Instagram, TikTok, Goodreads, boletín… Uno por línea.'),
    )),
    ('libro', 'Tu libro', '4 minutos', 'Para que tu ficha esté completa y bien escrita.', (
        campo('libro_datos', 'Título, ISBN y año', 'Si tienes varios libros, uno por línea.'),
        campo('edicion', '¿Cómo está publicado?', tipo='opcion', opciones=('Con editorial', 'Lo publiqué yo')),
        campo('editorial', '¿Con qué editorial?', 'Nombre y web. Si quieres contarme cómo es trabajar con ellos, mejor.', si=('edicion', 'Con editorial')),
        campo('saga', '¿Es parte de una saga?', 'Nombre y orden de lectura.', 'linea'),
        campo('extras', '¿Tienes algo más del libro que enseñar?', 'Primer capítulo, booktrailer, lista de canciones, mapa, premios, curiosidades…'),
        campo('compra', '¿Dónde se puede comprar?', 'El enlace que prefieras que use.', 'linea'),
    )),
    ('juntos', '¿Hacemos algo más?', '2 minutos', 'Todo esto es opcional y no cambia nada de tu entrevista.', (
        campo('colaborar', '¿Qué te apetecería?', tipo='varias', opciones=(
            'Escribir reseñas de libros, firmadas y con enlace a tu web', 'Tener un rincón propio en la web, con tus artículos',
            'Preparar tu biblioteca: cinco libros que te han marcado', 'Enseñar los lugares de tu libro',
            'Contestar dudas de lectores sobre tu libro',
            'Hacer un sorteo o una lectura conjunta')),
        campo('idea', '¿Se te ocurre algo que no esté aquí?', 'Las ideas raras también valen.'),
        campo('invitado', '¿A quién debería entrevistar y qué le preguntarías?', 'Quien tradujo, ilustró o narró tu libro, o alguien a quien admires.'),
        campo('requisitos', '¿Hay algo que no quieras que publique?', 'La ficha del libro, la de autor, la de la editorial, algún dato…'),
    )),
    ('permiso', 'Permiso', '1 minuto', 'Sin esto no publico nada.', (
        campo('permiso', '¿Puedo publicar tus respuestas e imágenes en davidportodiaz.com y en mis redes?', 'Si algún día quieres retirarlas, me lo dices.',
              'opcion', opciones=('Sí, puedes publicarlas', 'Prefiero ver antes la página')),
    )),
)


# Lo que va dentro del correo (entrevista_correo.py): (título, claves). El resto, solo en la página. PROPIAS: las pensadas para esa persona.
PROPIAS = 'propias'
CORREO = (
    ('Tu presentación', ('presentacion',)),
    ('La entrevista', ('frase', 'sobre_el_libro', 'chispa', PROPIAS, 'pregunta', 'estanteria', 'heredada')),
    ('Dónde encontrarte', ('web', 'redes')),
    ('¿Hacemos algo más?', ('colaborar',)),
    ('Fotos y permiso', ('permiso',)),
)
FIN = 'Hasta aquí las preguntas'  # lo que venga detrás en el correo citado ya no es respuesta


def campos(oficio=None):
    """Todas las preguntas en orden; con `oficio`, solo las de ese oficio."""
    return [c for _, _, _, _, grupo in PASOS for c in grupo if not oficio or c.get('oficio') in (None, oficio)]


def _llave(texto):
    plano = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', plano).strip()


def correo(propias=()):
    """[(título, [(número, clave, pregunta, ayuda)])] del correo, numeradas de corrido. Las propias llevan la clave (PROPIAS, posición)."""
    por_clave, n, salida = {c['clave']: c for c in campos()}, 0, []
    for titulo, claves in CORREO:
        grupo = []
        for clave in claves:
            for c in ([campo((PROPIAS, i), p) for i, p in enumerate(propias)] if clave == PROPIAS else [por_clave[clave]]):
                n += 1
                grupo.append((n, c['clave'], c['p'], c['ayuda']))
        salida.append((titulo, grupo))
    return salida


NUMERO = re.compile(r'\s*\*?\s*(\d{1,2})\s*[.):-]+\s*\*?\s*(.*)$')
CITA = re.compile(r'^\s*(?:>\s?)+')
CABECERA_CITA = re.compile(r'^\s*(?:El .{5,200}escribió:|De: .+|-{3,} ?Mensaje original.*)\s*$')


def leer(texto, propias=()):
    """Respuestas del correo o del cuestionario -> ({clave: respuesta}, [{p, r}] de las preguntas propias, [líneas sin dueño]).

    Vale lo que copia la página («■ pregunta»), contestar debajo de cada pregunta del correo y contestar aparte solo con los números.
    La respuesta se guarda tal cual, sin espacios en los extremos."""
    lineas = texto.replace('\r\n', '\n').replace('\xa0', ' ').split('\n')
    suyas = {_llave(p): (PROPIAS, i) for i, p in enumerate(propias)}
    por_texto = {**{_llave(c['p']): c['clave'] for c in campos()}, **suyas}
    grupos = correo(propias)
    por_numero = {n: clave for _, grupo in grupos for n, clave, _, _ in grupo}
    cortes = {_llave(x) for x in (FIN, *(titulo for titulo, _ in grupos))}
    ayudas = {_llave(c['ayuda']) for c in campos() if c['ayuda']}

    # Contestó arriba con números y dejó el correo original debajo: solo cuenta lo de arriba.
    corte = next((i for i, x in enumerate(lineas) if CABECERA_CITA.match(x) or CITA.match(x)), len(lineas))
    es_pregunta = lambda x: (m := NUMERO.match(x)) and _llave(m[2]) in por_texto
    arriba = [x for x in lineas[:corte] if NUMERO.match(x)]
    solo_numeros = len(arriba) >= 2 and not any(map(es_pregunta, arriba)) and not any(MARCA in x for x in lineas)
    if solo_numeros:
        lineas = lineas[:corte]

    respuestas, sueltas, actual, con_marca, ultimo, i = {}, [], None, False, 0, 0
    while i < len(lineas):
        cruda, citada = CITA.sub('', lineas[i]), bool(CITA.match(lineas[i]))
        i += 1
        marca = re.match(r'\s*\*?\s*' + MARCA + r'\s*(.+?)\s*\*?\s*$', cruda)
        if marca:
            actual, con_marca = por_texto.get(_llave(marca[1])), True
            if actual is None:
                sueltas.append(cruda.strip())
            continue
        numero = NUMERO.match(cruda)
        if solo_numeros:
            if numero and ultimo < int(numero[1]) and int(numero[1]) in por_numero:
                ultimo = int(numero[1])
                actual, cruda = por_numero[ultimo], numero[2]
        elif numero or '¿' in cruda:  # la pregunta del correo, quizá partida en varias líneas al citarla
            entera, encontrada = numero[2] if numero else cruda, False
            for extra in range(4):
                if _llave(entera) in por_texto:
                    actual, con_marca, encontrada, i = por_texto[_llave(entera)], False, True, i + extra
                    break
                if i + extra >= len(lineas):
                    break
                entera += ' ' + CITA.sub('', lineas[i + extra])
            if encontrada:
                continue
        if not con_marca and _llave(re.sub(r'^\s*\*?0\d\s+', '', cruda)) in cortes:
            actual = None
            continue
        if actual is None:
            if cruda.strip() and not citada:
                sueltas.append(cruda.strip())
        elif con_marca or (not citada and (not cruda.strip() or _llave(cruda) not in ayudas)):
            respuestas.setdefault(actual, []).append(cruda.rstrip())
    limpias = {k: v for k, v in ((k, re.sub(r'\n{3,}', '\n\n', '\n'.join(v)).strip()) for k, v in respuestas.items()) if v}
    libres = [{'p': p, 'r': limpias.pop((PROPIAS, i))} for i, p in enumerate(propias) if (PROPIAS, i) in limpias]
    return limpias, libres, sueltas


DIRECCION = re.compile(r'(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:/[^\s,;)>\]]*)?', re.I)
PERFILES = {'instagram.com': 'Instagram', 'tiktok.com': 'TikTok', 'facebook.com': 'Facebook', 'x.com': 'X', 'twitter.com': 'X', 'threads.net': 'Threads',
            'threads.com': 'Threads', 'goodreads.com': 'Goodreads', 'youtube.com': 'YouTube', 'linkedin.com': 'LinkedIn', 'substack.com': 'Boletín',
            'bsky.app': 'Bluesky', 'pinterest.com': 'Pinterest', 'pinterest.es': 'Pinterest', 'linktr.ee': 'Linktree', 'wattpad.com': 'Wattpad'}


def direcciones(texto):
    """[{nombre, url}] de las webs y perfiles escritos en una respuesta. Las tiendas de Amazon y los correos no cuentan."""
    salida = []
    for m in DIRECCION.finditer(re.sub(r'\S+@\S+\.\S+', ' ', texto or '')):
        url = 'https://' + re.sub(r'^https?://', '', m[0], flags=re.I).rstrip('.')
        sitio = re.sub(r'^www\.', '', url.split('/')[2].lower())
        if re.search(r'(^|\.)(amazon\.[a-z.]+|amzn\.[a-z]+)$', sitio):
            continue
        nombre = next((n for d, n in PERFILES.items() if sitio == d or sitio.endswith('.' + d)), 'Su web')
        if url not in [x['url'] for x in salida]:
            salida.append({'nombre': nombre, 'url': url})
    return salida


def web(respuestas):
    """¿Tiene web? -> ('si', dirección) | ('quiere', '') | ('no', '') | ('', '') si no lo dice."""
    dicho = respuestas.get('web', '')
    url = next((d['url'] for d in direcciones(respuestas.get('web_url', '') + ' ' + dicho) if d['nombre'] == 'Su web'), '')
    llave = _llave(dicho)
    if url or re.match(r'si\b', llave):
        return 'si', url
    if re.search(r'gustaria|interesa|me encantaria|quiero|querria|mas adelante|futuro', llave) and not re.search(r'no me (interesa|gustaria)', llave):
        return 'quiere', ''
    return ('no', '') if llave else ('', '')


COLABORA = (('resenas', r'resen'), ('rincon', r'rincon|articulo|blog|columna'), ('lista', r'lista|recomendad|biblioteca|marcado'), ('lugares', r'lugar|mapa'), ('dudas', r'dudas|lectores'),
            ('conjunta', r'sorteo|conjunta'))


def colaboraciones(respuestas):
    """Claves de COLABORA que ha elegido, por casilla o escritas a su manera. Una negativa («reseñas no») obliga a leerla: no se adivina."""
    dicho = _llave(respuestas.get('colaborar', ''))
    if re.match(r'(no|nada|de momento no|ahora no)\b', dicho):
        return []
    if re.search(r'\btod[oa]s?\b', dicho) and len(dicho) < 40:
        return [c for c, _ in COLABORA]
    return [c for c, patron in COLABORA if re.search(patron, dicho)]


def a_ficha(respuestas, propias=()):
    """Coloca las respuestas en los campos de data/entrevistas/<slug>.json. Lo que no se publica (permiso, ideas…) no entra."""
    ficha = {'preguntas': [], 'rapidas': [], 'propias': list(propias), 'trozo': {'cita': '', 'texto': ''}, 'estanteria': []}
    for c in campos():
        r, destino = respuestas.get(c['clave']), c.get('destino')
        if not r or not destino:
            continue
        if destino in ('preguntas', 'rapidas'):
            ficha[destino].append({'p': c['p'], 'r': r})
        elif destino.startswith('trozo.'):
            ficha['trozo'][destino.split('.')[1]] = r
        elif destino == 'estanteria':
            ficha['estanteria'] = [_recomendado(x) for x in r.split('\n') if x.strip()][:3]
        elif destino == 'libre':  # la escribe y la contesta la persona: primera línea, la pregunta
            pregunta, _, contesta = r.partition('\n')
            if contesta.strip() and len(ficha['propias']) < 5:
                ficha['propias'].append({'p': pregunta.strip(), 'r': contesta.strip()})
        else:
            ficha[destino] = r
    enlaces = direcciones('\n'.join(respuestas.get(k, '') for k in ('web_url', 'web', 'redes')))
    if enlaces:
        ficha['redes'] = enlaces
    return ficha


def _recomendado(linea):
    """«Rebeca, Daphne du Maurier: por la casa» -> título, autor y motivo. Lo que no se entienda queda en el título, para revisarlo."""
    linea = re.sub(r'^\s*(?:[-•*]|\d+[.)])\s*', '', linea).strip()
    cabeza, _, motivo = linea.partition(':')
    m = re.match(r'(.+?)\s*(?:,|\sde\s(?=[A-ZÁÉÍÓÚÑ][^,]*$)|\s[-–—]\s)\s*(.+)$', cabeza)
    return {'titulo': (m[1] if m else cabeza).strip(' «»"'), 'autor': (m[2] if m else '').strip(), 'motivo': motivo.strip()}
