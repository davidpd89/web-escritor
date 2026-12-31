#!/usr/bin/env python3
"""Las preguntas de «La voz del libro» y las colaboraciones, en un solo sitio.

De aquí salen el correo (entrevista_correo.py), la lista de colaboraciones de la guía (entrevista_paginas.py) y la lectura de lo que
contestan (`leer`, que usan el segundo correo y entrevista_alta.py). Cambiar una pregunta es cambiarla aquí.
"""
from __future__ import annotations

import re
import unicodedata


def campo(clave, pregunta, ayuda='', **mas):
    """`oficio`: solo para ese oficio. `destino`: dónde cae en data/entrevistas/<slug>.json; sin él, no se publica."""
    return {'clave': clave, 'p': pregunta, 'ayuda': ayuda, **mas}


BANCO = (
    campo('presentacion', '¿Está bien así o cambiarías algo?', 'Corrige lo que esté mal, añade lo que falte o escríbela entera a tu manera.'),
    campo('sobre_el_libro', '¿De qué va tu libro, contado a un amigo?', 'Dos o tres frases tuyas, distintas de la contraportada.', destino='sobre_el_libro'),
    campo('chispa', '¿De dónde salió?', 'La imagen, la conversación o el enfado con el que empezó todo, y cuándo supiste que ahí había un libro.', oficio='Escritura', destino='chispa'),
    campo('palabra', '¿Qué palabra o frase te costó más traducir y qué hiciste con ella?', oficio='Traducción', destino='preguntas'),
    campo('escena', '¿Cómo decides qué escena se dibuja y cuál se deja imaginar?', oficio='Ilustración', destino='preguntas'),
    campo('voz', '¿Cómo encuentras la voz de cada personaje?', oficio='Narración', destino='preguntas'),
    campo('estanteria', '¿Qué libro de otra persona recomendarías a quien acabe de cerrar el tuyo?', 'Título, autor y qué tiene que ver contigo.', destino='estanteria'),
    campo('pregunta', '¿De qué te habría gustado hablar un poco más?', 'Cuéntamelo aquí. También puedes escribir tu propia pregunta y contestarla.', destino='preguntas'),
    campo('heredada', '¿Qué le preguntarías a la próxima persona que entreviste?', 'Se la haré de tu parte y te contaré qué responde.', destino='preguntas'),
    campo('firma', '¿Con qué nombre firmas?', 'El mismo en todas partes ayuda a que te encuentren.'),
    campo('web', '¿Tienes página web?', 'Si la tienes, ponme la dirección. Si no, dime si te gustaría tenerla.'),
    campo('redes', '¿Qué redes o perfiles quieres que salgan?', 'Instagram, TikTok, Goodreads, un boletín… Pega los enlaces.'),
    campo('permiso', '¿Puedo publicar tus respuestas e imágenes en davidportodiaz.com y en mis redes?', 'Dime también si prefieres ver antes la página. Si algún día quieres retirarlas, me lo dices.'),
    campo('extras', '¿Qué te gustaría añadir a la página de tu libro?', 'Primer capítulo, booktrailer, lista de canciones, mapa, premios, orden de la saga o un apartado que se te ocurra a ti.'),
    campo('requisitos', '¿Hay algo que no quieras que publique?', 'Una de las páginas, un dato, una foto. Sin explicaciones.'),
    campo('colaborar', '¿Te apetece alguna de estas ideas?', 'Con el nombre me basta. No hace falta decidirlo ahora.'),
    campo('idea', '¿Se te ocurre otra cosa que podamos hacer juntos?', 'Las raras también valen.'),
    campo('cable', '¿Qué tarea te quita más tiempo o qué llevas meses queriendo hacer?', 'Dime también qué herramientas usas. Con una frase me vale; si sé cómo resolverlo, te cuento cómo lo haría.'),
    # Para elegir en el bloque «Una pregunta más» (`a_elegir` de persona.json).
    campo('pagina', '¿Por qué página te gustaría que alguien abriera tu libro?', 'Dime el número y qué se encuentra allí.', destino='preguntas'),
    campo('victoria', '¿Qué detalle te costó mucho y casi nadie nota?', destino='preguntas'),
    campo('subrayado', 'Dentro de 30 años alguien encuentra tu libro con una frase subrayada. ¿Cuál es y qué hay escrito al margen?', destino='preguntas'),
    campo('descarte', '¿Qué dejaste fuera del libro y todavía recuerdas?', destino='preguntas'),
    campo('dicho', '¿Qué te ha dicho un lector que no se te olvida?', destino='preguntas'),
    campo('dificil', '¿Qué fue lo más difícil de este libro y cómo lo resolviste?', destino='preguntas'),
    campo('lugar', '¿Hay un sitio real detrás de tu libro?', '¿Qué hay allí y qué cambiaste?', destino='preguntas'),
    campo('camino', '¿Cómo acabaste haciendo esto?', destino='preguntas'),
    campo('lector', '¿Qué libro te hizo lector o lectora?', destino='preguntas'),
    campo('mesa', '¿Cómo es tu mesa mientras trabajas?', 'Si quieres, adjunta una foto.', destino='preguntas'),
    campo('consejo', '¿Qué te habría gustado saber antes de publicar?', destino='preguntas'),
    campo('lectores', '¿A quién se lo darías?', destino='lectores'),
    campo('se_parece', '¿Qué libros, películas o series le gustan a quien disfruta del tuyo?', destino='se_parece'),
    campo('empezar', 'Si alguien no te ha leído, ¿por cuál de tus libros empieza?', destino='empezar'),
)

# La de «web» para quien ya nos dio la suya (`web` de persona.json).
CON_WEB = campo('web', '¿A qué página de tu web quieres que enlace?', 'A la portada, a la del libro o a la que prefieras.')

# El primer correo: (título, claves). PROPIAS, las pensadas para esa persona; OFICIO, la de su oficio; A_ELEGIR, las de `a_elegir`.
PROPIAS, OFICIO, A_ELEGIR = 'propias', 'oficio', 'a_elegir'
NECESARIO = (
    ('Tu presentación', ('presentacion',)),
    ('La entrevista', (PROPIAS, 'sobre_el_libro', OFICIO, 'estanteria', 'pregunta', 'heredada')),
    ('Dónde encontrarte', ('firma', 'web', 'redes')),
    ('Fotos y permiso', ('permiso',)),
)
OPCIONAL = (
    ('Una pregunta más, la que quieras', (A_ELEGIR,)),
    ('Tu espacio en la web', ('extras', 'requisitos')),
    ('Que te encuentren en internet', ()),
    ('¿Hacemos algo juntos?', ('colaborar', 'idea')),
    ('¿Te echo un cable?', ('cable',)),
)
FIN = 'Hasta aquí lo que necesito'  # separa las dos partes; también corta la última respuesta al leer
DESPEDIDA = 'Tengo ganas de leerte. Un abrazo,'  # lo que va detrás de la última pregunta
ELEGIBLES = ('pagina', 'victoria', 'subrayado')

# clave: (cómo se reconoce en su respuesta, nombre, en qué consiste). Lo que se le pide después está en ENCARGOS, en entrevista_correo.py.
COLABORA = {
    'resenas': (r'resen', 'Reseñas', 'Lees un libro del catálogo y cuentas qué te ha parecido. Sale en su ficha con tu firma y un enlace a tu web o a tus redes.'),
    'rincon': (r'rincon|articulo|blog|columna', 'Tu rincón', 'Un apartado tuyo dentro de la web, como un blog, para escribir de lo que quieras alrededor de los libros.'),
    'lista': (r'biblioteca|marcado', 'Tu biblioteca', 'Cinco libros que te han marcado y qué te llevas de cada uno.'),
    'lugares': (r'lugar|mapa', 'Los lugares de tu libro', 'De tres a cinco sitios, con tus fotos y lo que pasa en cada uno.'),
    'dudas': (r'dudas', 'Dudas de lectores', 'Contestas lo que siempre te preguntan sobre tu libro o tu oficio.'),
    'club': (r'\bclub\b', 'Club de lectura de una página', 'Eliges una página de tu libro y tres preguntas para comentarla. Un club de lectura la puede usar tal cual.'),
    'pronuncia': (r'pronunci|audio', 'Así se pronuncia', 'Grabas cómo suenan los nombres de tus personajes o de tus lugares.'),
    'personajes': (r'personajes sin|quien es quien', 'Quién es quién', 'Una guía de personajes sin destripar nada, para no perderse.'),
    'portada': (r'portada|boceto', 'La portada que pudo ser', 'Los bocetos que se quedaron fuera y por qué ganó el que ganó.'),
    'idiomas': (r'idioma|dos voces|versiones', 'Una frase, dos versiones', 'La misma frase en dos idiomas o en dos voces, y cómo llegaste a la buena.'),
    'conjunta': (r'sorteo|conjunta', 'Sorteo o lectura conjunta', 'Ponemos fecha, tú los ejemplares y yo la página y la difusión.'),
}
# Tres por correo, para que elegir sea fácil. Se cambian con `colaborar` en persona.json.
OFRECE = {'Escritura': ('resenas', 'rincon', 'lugares'), 'Traducción': ('idiomas', 'resenas', 'rincon'),
          'Ilustración': ('portada', 'lista', 'rincon'), 'Narración': ('pronuncia', 'idiomas', 'resenas')}


def ofrecidas(dato):
    return tuple(dato.get('colaborar') or OFRECE[dato.get('oficio') or 'Escritura'])


def _llave(texto):
    plano = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', plano).strip()


def correo(dato, partes=NECESARIO + OPCIONAL):
    """[(título, [(número, clave, pregunta, ayuda)])], numeradas de corrido. Las propias llevan la clave (PROPIAS, posición)."""
    por_clave, n, salida = {c['clave']: c for c in BANCO}, 0, []
    if dato.get('web'):
        por_clave['web'] = CON_WEB
    especiales = {PROPIAS: [campo((PROPIAS, i), p) for i, p in enumerate(dato.get('propias', ()))],
                  OFICIO: [c for c in BANCO if c.get('oficio') == (dato.get('oficio') or 'Escritura')],
                  A_ELEGIR: [por_clave[k] for k in dato.get('a_elegir') or ELEGIBLES]}
    for titulo, claves in partes:
        grupo = []
        for clave in claves:
            for c in especiales.get(clave) or ([por_clave[clave]] if clave in por_clave else []):
                n += 1
                grupo.append((n, c['clave'], c['p'], c['ayuda']))
        salida.append((titulo, grupo))
    return salida


NUMERO = re.compile(r'\s*\*?\s*(\d{1,2})\s*[.):-]+\s*\*?\s*(.*)$')
CITA = re.compile(r'^\s*(?:>\s?)+')
CABECERA_CITA = re.compile(r'^\s*(?:El .{5,200}escribió:|De: .+|-{3,} ?Mensaje original.*)\s*$')


def leer(texto, dato=None):
    """Su correo -> ({clave: respuesta}, [{p, r}] de las preguntas propias, [líneas sin dueño]). `dato`: persona.json.

    Vale contestar debajo de cada pregunta y contestar aparte solo con los números. La respuesta se guarda tal cual, sin espacios en los extremos."""
    dato = dato or {}
    propias = dato.get('propias', ())
    lineas = texto.replace('\r\n', '\n').replace('\xa0', ' ').split('\n')
    por_texto = {**{_llave(c['p']): c['clave'] for c in (*BANCO, CON_WEB)}, **{_llave(p): (PROPIAS, i) for i, p in enumerate(propias)}}
    grupos = correo(dato)
    por_numero = {n: clave for _, grupo in grupos for n, clave, _, _ in grupo}
    cortes = {_llave(x) for x in (FIN, DESPEDIDA, *(titulo for titulo, _ in grupos))}
    ayudas = {_llave(c['ayuda']) for c in (*BANCO, CON_WEB) if c['ayuda']}

    # Contestó arriba con números y dejó el correo original debajo: solo cuenta lo de arriba.
    corte = next((i for i, x in enumerate(lineas) if CABECERA_CITA.match(x) or CITA.match(x)), len(lineas))
    es_pregunta = lambda x: (m := NUMERO.match(x)) and _llave(m[2]) in por_texto
    arriba = [x for x in lineas[:corte] if NUMERO.match(x)]
    solo_numeros = len(arriba) >= 2 and not any(map(es_pregunta, arriba))
    if solo_numeros:
        lineas = lineas[:corte]

    respuestas, sueltas, actual, ultimo, i = {}, [], None, 0, 0
    while i < len(lineas):
        cruda, citada = CITA.sub('', lineas[i]), bool(CITA.match(lineas[i]))
        i += 1
        numero = NUMERO.match(cruda)
        if solo_numeros:
            if numero and ultimo < int(numero[1]) and int(numero[1]) in por_numero:
                ultimo = int(numero[1])
                actual, cruda = por_numero[ultimo], numero[2]
        elif numero or '¿' in cruda:  # la pregunta del correo, quizá partida en varias líneas al citarla
            entera, encontrada = numero[2] if numero else cruda, False
            for extra in range(4):
                if _llave(entera) in por_texto:
                    actual, encontrada, i = por_texto[_llave(entera)], True, i + extra
                    break
                if i + extra >= len(lineas):
                    break
                entera += ' ' + CITA.sub('', lineas[i + extra])
            if encontrada:
                continue
        if _llave(re.sub(r'^\s*\*?0\d\s+', '', cruda)) in cortes:
            actual = None
            continue
        if actual is None:
            if cruda.strip() and not citada:
                sueltas.append(cruda.strip())
        elif not citada and (not cruda.strip() or _llave(cruda) not in ayudas):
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


def web(respuestas, ya=''):
    """¿Tiene web? -> ('si', dirección) | ('quiere', '') | ('no', '') | ('', '') si no lo dice. `ya`: la que nos dio al escribir."""
    dicho = respuestas.get('web', '')
    url = next((d['url'] for d in direcciones(dicho) if d['nombre'] == 'Su web'), '')
    if ya:
        return 'si', url or ya
    llave = _llave(dicho)
    if url or re.match(r'si\b', llave):
        return 'si', url
    if re.search(r'gustaria|interesa|me encantaria|quiero|querria|mas adelante|futuro', llave) and not re.search(r'no me (interesa|gustaria)', llave):
        return 'quiere', ''
    return ('no', '') if llave else ('', '')


def colaboraciones(respuestas, dato=None):
    """Claves de COLABORA que ha elegido, escritas a su manera. Una negativa («reseñas no») obliga a leerla: no se adivina."""
    dicho = _llave(respuestas.get('colaborar', ''))
    if re.match(r'(no|nada|de momento no|ahora no)\b', dicho):
        return []
    if re.search(r'\btod[oa]s?\b', dicho) and len(dicho) < 40:
        return list(ofrecidas(dato or {}))
    return [c for c, (patron, _, _) in COLABORA.items() if re.search(patron, dicho)]


def a_ficha(respuestas, propias=(), ya=''):
    """Coloca las respuestas en los campos de data/entrevistas/<slug>.json. Lo que no se publica (permiso, ideas…) no entra."""
    ficha = {'preguntas': [], 'propias': list(propias), 'estanteria': []}
    for c in BANCO:
        r, destino = respuestas.get(c['clave']), c.get('destino')
        if not r or not destino:
            continue
        if destino == 'preguntas':
            ficha['preguntas'].append({'p': c['p'], 'r': r})
        elif destino == 'estanteria':
            ficha['estanteria'] = [_recomendado(x) for x in r.split('\n') if x.strip()][:3]
        else:
            ficha[destino] = r
    enlaces = direcciones(f"{web(respuestas, ya)[1]}\n{respuestas.get('web', '')}\n{respuestas.get('redes', '')}")
    if enlaces:
        ficha['redes'] = enlaces
    return ficha


def _recomendado(linea):
    """«Rebeca, Daphne du Maurier: por la casa» -> título, autor y motivo. Lo que no se entienda queda en el título, para revisarlo."""
    linea = re.sub(r'^\s*(?:[-•*]|\d+[.)])\s*', '', linea).strip()
    cabeza, _, motivo = linea.partition(':')
    m = re.match(r'(.+?)\s*(?:,|\sde\s(?=[A-ZÁÉÍÓÚÑ][^,]*$)|\s[-–—]\s)\s*(.+)$', cabeza)
    return {'titulo': (m[1] if m else cabeza).strip(' «»"'), 'autor': (m[2] if m else '').strip(), 'motivo': motivo.strip()}
