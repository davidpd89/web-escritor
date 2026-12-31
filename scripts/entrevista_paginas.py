#!/usr/bin/env python3
"""Las dos páginas de apoyo de «La voz del libro»: la guía para quien sale entrevistado y su cuestionario.

- Guía (`/recomendaciones/entrevistas/guia/`): pública e indexable. Lo breve a la vista y lo largo en desplegables.
- Cuestionario (`/recomendaciones/entrevistas/cuestionario/`): noindex. Las preguntas salen de entrevista_cuestionario.py; lo que se
  escribe se queda en el navegador de la persona (assets/entrevista.js), que después lo pega en su correo.
"""
from __future__ import annotations

from html import escape

import entrevista_cuestionario as cuestionario
from entrevistas import BASE, OFICIOS, cabecera_seccion

GUIA = BASE + 'guia/'
CUESTIONARIO = BASE + 'cuestionario/'
RESERVADOS = ('guia', 'cuestionario')
JS = '<script src="/assets/entrevista.js?v=1"></script>'  # sin defer: retira de la dirección los datos personales antes que nada
SITIO = 'https://davidportodiaz.com'

# Fichas reales que se enseñan como modelo, aquí y en el correo.
EJEMPLOS = {
    'libro': ('La chica de nieve', '/recomendaciones/libros/la-chica-de-nieve-1-suma-9788491297420/'),
    'autor': ('Elísabet Benavent', '/recomendaciones/autores/elisabet-benavent/'),
    'editorial': ('Siren Books', '/recomendaciones/editoriales/siren-books/'),
    'entrevista': ('una entrevista de ejemplo', BASE + 'ejemplo/'),
}

GUIA_TITULO = 'Cómo conseguir que encuentren tu libro en internet'
GUIA_META = ('Guía para quienes escriben, traducen, ilustran o narran: qué poner en tu web, cómo enlazar tus libros, '
             'qué hacer si no tienes página y cómo compartir.')

CODIGO_ENLACE = f'<a href="{SITIO}{BASE}tu-nombre/">Entrevista a Tu Nombre sobre «Tu libro»</a>'
CODIGO_DATOS = '''<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Person",
  "name": "Tu Nombre",
  "jobTitle": "Escritora",
  "url": "https://tuweb.com/",
  "sameAs": [
    "https://www.instagram.com/tunombre/",
    "https://www.goodreads.com/tunombre",
    "%s%stu-nombre/"
  ]
}
</script>''' % (SITIO, BASE)


def _ver(clave, texto):
    return f'<a class="solapa-enlace" href="{EJEMPLOS[clave][1]}">{texto} <span aria-hidden="true">→</span></a>'


def _fondo(*bloques, titulo='A fondo'):
    return f'<details class="solapa-fondo"><summary>{titulo}</summary><div>{"".join(bloques)}</div></details>'


def _lista(*puntos):
    return '<ul>' + ''.join(f'<li>{p}</li>' for p in puntos) + '</ul>'


def _codigo(texto, boton):
    return (f'<div class="solapa-codigo"><pre tabindex="0"><code>{escape(texto)}</code></pre>'
            f'<button type="button" class="solapa-boton" data-copiar>{boton}</button></div>')


def capitulos():
    """(ancla, título, contenido). Lo que va fuera de _fondo se lee en un minuto."""
    return (
        ('que-hago', 'Qué hago yo con tu libro',
         '<p>Cuando publico tu entrevista no se queda sola: la uno a tu libro, a tu ficha y a tu editorial, para que se llegue a ti desde cualquiera de ellas. No cuesta nada.</p>'
         '<ul class="solapa-modelos">'
         f'<li><h3>Tu libro</h3><p>Sinopsis, ficha técnica, formatos, saga y dónde comprarlo.</p>{_ver("libro", "Ver «La chica de nieve»")}</li>'
         f'<li><h3>Tu ficha</h3><p>Biografía, libros en orden, por dónde empezar y tus redes.</p>{_ver("autor", "Ver a Elísabet Benavent")}</li>'
         f'<li><h3>Tu editorial</h3><p>Su historia, sus colecciones y sus novedades.</p>{_ver("editorial", "Ver Siren Books")}</li>'
         f'<li><h3>Tu entrevista</h3><p>Tus respuestas, tu foto, tu web y tus redes.</p>{_ver("entrevista", "Ver un ejemplo")}</li></ul>'
         + _fondo('<p>Todo lo que me mandes de más tiene su sitio:</p>', _lista(
             '<strong>En la ficha del libro:</strong> primer capítulo, booktrailer, lista de canciones, mapa, premios, orden de la saga o curiosidades.',
             '<strong>En tu ficha:</strong> una biografía escrita para la ocasión, tus próximos libros y por cuál empezar a leerte.',
             '<strong>En la de tu editorial:</strong> cómo nació, qué publica y si acepta manuscritos.'),
             '<p>Si se te ocurre un apartado que no existe, propónmelo. Y si prefieres que no publique alguna de estas páginas, dímelo y no se publica.</p>',
             titulo='Qué más puedes añadir')),
        ('inedito', 'Escribe algo nuevo',
         '<p>Mándame textos que no estén ya en otra web. Cuando dos páginas dicen lo mismo, el buscador suele enseñar solo una, y casi nunca es la más reciente.</p>'
         + _fondo('<p>No hace falta escribir mucho, solo escribirlo de otra manera:</p>', _lista(
             'La biografía: cambia el currículum por algo que solo sepas tú. Dónde escribes, qué hacías antes, de dónde viene tu seudónimo.',
             'El libro: cuéntalo como se lo contarías a un amigo, sin copiar la contraportada.',
             'Las respuestas: un detalle concreto vale más que una frase redonda.'),
             '<p>Con lo que yo publique pasa lo mismo: en tu web, cuenta con tus palabras que te he entrevistado, cita una frase y enlaza al resto.</p>')),
        ('con-web', 'Si tienes web',
         '<p>Pon un enlace a tu entrevista y a la ficha de tu libro. El sitio natural es tu página de prensa, la de «Sobre mí» o la del libro. '
         'En el texto del enlace escribe de qué va, en lugar de «pincha aquí».</p>'
         + _codigo(CODIGO_ENLACE, 'Copiar enlace')
         + _fondo('<p>Tres cosas que ayudan a que un buscador entienda quién eres:</p>', _lista(
             '<strong>Firma siempre igual.</strong> El mismo nombre en la portada, en tu web y en tus redes.',
             '<strong>Una página por libro</strong>, con título, portada, ISBN, sinopsis y dónde comprarlo. '
             'Puedes revisarla con el <a href="/herramientas/auditor-pagina-libro/">auditor de páginas de libro</a>.',
             '<strong>Di qué perfiles son tuyos</strong> con unos datos que el lector no ve y el buscador sí. '
             'Se pegan en tu página de inicio o te los prepara el <a href="/herramientas/json-ld-escritores/">generador para escritores</a>.'),
             _codigo(CODIGO_DATOS, 'Copiar datos'),
             '<p>¿Dudas de si tu web está bien? Pásala por el <a href="/herramientas/auditor-web/">auditor web</a>. Es gratis y no pide registro.</p>')),
        ('sin-web', 'Si no tienes web',
         '<p>Tu ficha y tu entrevista pueden hacer de página tuya: tienen una dirección fija que puedes poner en el perfil de Instagram, en la firma del correo o al final del libro.</p>'
         + _fondo('<p>Además, hay sitios gratuitos donde conviene estar:</p>', _lista(
             '<strong>Author Central, de Amazon:</strong> tu página de autor, con foto, biografía y todos tus libros juntos.',
             '<strong>Goodreads:</strong> puedes reclamar tu perfil de autor y contestar a quien te lee.',
             '<strong>Un kit de prensa:</strong> biografía, foto y datos del libro en un solo documento. '
             'Lo puedes montar con el <a href="/herramientas/kit-prensa-escritores/">generador de kit de prensa</a>.'),
             '<p>Si más adelante quieres una web propia, cuéntamelo y te digo por dónde empezaría yo.</p>')),
        ('compartir', 'Cuando se publique, compártela',
         '<p>Tu entrevista lleva botones de WhatsApp, Telegram, X, Facebook y LinkedIn. Al pulsarlos sale sola la imagen con tu foto y tu frase. '
         'Para Instagram te mando la imagen por correo.</p>'
         + _fondo(_lista(
             '<strong>Instagram:</strong> pon la dirección de tu entrevista en el perfil y sube la imagen a una historia con el adhesivo de enlace.',
             '<strong>Menciona a tu editorial</strong> y a quien tradujo, ilustró o narró el libro: suelen compartirlo.',
             '<strong>Vuelve a compartirla</strong> cuando salga tu siguiente libro, en el Día del Libro o cuando firmes en una feria.',
             '<strong>Avísame si cambia algo:</strong> un premio, una edición nueva, otro libro. Actualizo tu ficha.'))),
        ('juntos', '¿Hacemos algo más?',
         '<p>La entrevista puede ser el principio. Si te apetece escribir, aquí tienes sitio, con tu firma y un enlace a tu web o a tus redes.</p>'
         + _lista('<strong>Reseñas:</strong> lees un libro del catálogo y cuentas qué te ha parecido. Sale en su ficha con tu nombre.',
                  '<strong>Tu rincón:</strong> un apartado tuyo dentro de la web para escribir de lo que quieras alrededor de los libros.',
                  '<strong>Tu biblioteca:</strong> cinco libros que te han marcado y qué te llevas de cada uno.',
                  '<strong>Los lugares de tu libro:</strong> de tres a cinco sitios, con tus fotos y lo que pasa en cada uno.',
                  '<strong>Dudas de lectores:</strong> contestas lo que siempre te preguntan sobre tu libro o tu oficio.',
                  '<strong>Otra voz:</strong> me presentas a quien tradujo, ilustró o narró tu libro y le entrevisto.')
         + '<p>¿Tienes otra idea? Cuéntamela aunque te parezca rara.</p>'
         '<a class="solapa-boton" href="/prensa#contacto" data-email-reveal data-email-subject="Tengo una idea">Proponme algo</a>'),
        ('dudas', 'Antes de empezar',
         _fondo('<p>Nada. Ni la entrevista ni las fichas.</p>', titulo='¿Cuánto cuesta?')
         + _fondo('<p>No. Si lo haces, ayuda a que os encuentren, pero la entrevista se publica igual.</p>', titulo='¿Tengo que enlazar tu web?')
         + _fondo('<p>Sí. Escríbeme y lo cambio o lo retiro.</p>', titulo='¿Puedo cambiar algo después de publicarlo?')
         + _fondo('<p>Sí. Lo publicado por tu cuenta también tiene su ficha cuando sale la entrevista.</p>', titulo='¿Vale si he autopublicado?')
         + _fondo('<p>No puedo saberlo. Una ficha completa y bien enlazada ayuda, pero el orden lo decide cada buscador.</p>', titulo='¿Saldré el primero en Google?')
         + _fondo('<p>Una inteligencia artificial me ayuda a preparar las preguntas y a maquetar. Tus respuestas se publican como las escribas.</p>', titulo='¿Usas inteligencia artificial?')),
    )


def guia(pie):
    caps = capitulos()
    indice = ''.join(f'<li><a href="#{ancla}">{titulo}</a></li>' for ancla, titulo, _ in caps)
    cuerpo = ''.join(f'<section class="solapa-capitulo" id="{ancla}"><header><span class="solapa-num" aria-hidden="true">{n:02d}</span><h2>{titulo}</h2></header>'
                     f'<div class="solapa-capitulo__texto">{texto}</div></section>' for n, (ancla, titulo, texto) in enumerate(caps, 1))
    return (cabecera_seccion('p') + '<header class="solapa-guia"><div class="solapa-guia__foto">'
            '<img src="/assets/entrevistas/listado-indice.webp" width="900" height="1125" alt="Libro abierto con las páginas en abanico" fetchpriority="high" decoding="async"></div>'
            f'<div class="solapa-guia__texto"><p class="solapa-etiqueta">Guía para quienes hacen libros</p><h1>{GUIA_TITULO}</h1>'
            '<p>Lo que hago yo cuando te entrevisto y lo que puedes hacer tú, en pocos minutos y sin saber de informática.</p>'
            f'<nav aria-label="Contenido de la guía"><ol>{indice}</ol></nav></div></header>{cuerpo}<div class="solapa-pie">{pie}</div>')


def _campo(c):
    ident = 'c-' + c['clave']
    atributos = f' data-campo="{c["clave"]}" data-pregunta="{escape(c["p"])}"'
    if c.get('si'):
        atributos += f' data-si="{c["si"][0]}" data-si-valor="{escape(c["si"][1])}" hidden'
    if c.get('oficio'):
        atributos += f' data-oficio="{c["oficio"]}" hidden'
    ayuda = f'<p class="solapa-ayuda" id="{ident}-ayuda">{escape(c["ayuda"])}</p>' if c['ayuda'] else ''
    describe = f' aria-describedby="{ident}-ayuda"' if ayuda else ''
    if c['tipo'] in ('opcion', 'varias'):
        entrada = 'radio' if c['tipo'] == 'opcion' else 'checkbox'
        opciones = ''.join(f'<label><input type="{entrada}" name="{c["clave"]}" value="{escape(o)}"><span>{escape(o)}</span></label>' for o in c['opciones'])
        return f'<fieldset class="solapa-campo"{atributos}{describe}><legend>{escape(c["p"])}</legend>{ayuda}<div class="solapa-opciones">{opciones}</div></fieldset>'
    control = (f'<input type="text" id="{ident}" name="{c["clave"]}" autocomplete="off"{describe}>' if c['tipo'] == 'linea'
               else f'<textarea id="{ident}" name="{c["clave"]}" rows="4"{describe}></textarea>')
    return f'<div class="solapa-campo"{atributos}><label for="{ident}">{escape(c["p"])}</label>{ayuda}{control}</div>'


def cuestionario_html():
    pasos = ''
    for n, (clave, titulo, tiempo, texto, campos) in enumerate(cuestionario.PASOS, 1):
        propias = '<div data-propias></div>' if clave == 'entrevista' else ''
        presenta = '<blockquote data-presentacion hidden></blockquote>' if clave == 'ti' else ''
        pasos += (f'<details class="solapa-paso" id="paso-{clave}"{" open" if n == 1 else ""}><summary><span class="solapa-num" aria-hidden="true">{n:02d}</span>'
                  f'<span class="solapa-paso__titulo">{titulo}</span><span class="solapa-paso__estado" data-estado>{tiempo}</span></summary>'
                  f'<div class="solapa-paso__dentro"><p>{texto}</p>{presenta}{"".join(map(_campo, campos))}{propias}</div></details>')
    oficios = ''.join(f'<label><input type="radio" name="oficio" value="{o}"><span>{o}</span></label>' for o in OFICIOS)
    return (cabecera_seccion('p') + '<header class="solapa-saludo"><p class="solapa-etiqueta">Tu cuestionario</p>'
            '<h1 data-saludo>Cuéntame tu libro</h1><p>Se guarda solo en este navegador: puedes cerrarlo y seguir otro día. '
            'Contesta lo que quieras. Para publicar me basta con la entrevista, una foto tuya y tu permiso.</p></header>'
            '<noscript><p class="solapa-aviso">Tu navegador tiene desactivado JavaScript. Contesta directamente a mi correo, que lleva las mismas preguntas.</p></noscript>'
            '<form class="solapa-cuestionario" data-cuestionario autocomplete="off">'
            f'<fieldset class="solapa-campo solapa-campo--oficio"><legend>¿Qué haces?</legend><div class="solapa-opciones">{oficios}</div></fieldset>{pasos}</form>'
            '<section class="solapa-envio" aria-labelledby="envio"><h2 id="envio">Mándamelo</h2><ol>'
            '<li>Copia tus respuestas.</li><li>Contesta a mi correo y pégalas.</li><li>Adjunta tu foto y la portada del libro, en grande. Si quieres, añade la de tu mesa.</li></ol>'
            '<div class="solapa-envio__botones"><button type="button" class="solapa-boton" data-copiar-respuestas>Copiar mis respuestas</button>'
            '<button type="button" class="solapa-boton solapa-boton--claro" data-descargar>Descargarlas</button></div>'
            '<p class="solapa-nota" role="status" data-aviso></p>'
            f'<p class="solapa-nota">¿Tienes dudas? <a href="{GUIA}">Aquí explico qué hago con todo esto</a>. '
            '<button type="button" class="solapa-texto" data-borrar>Borrar lo escrito</button></p></section>')
