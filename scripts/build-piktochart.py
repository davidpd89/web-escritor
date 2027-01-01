#!/usr/bin/env python3
"""Genera /herramientas/piktochart/: guía de Piktochart para escritores con la estética de las entrevistas.

La cabecera y el pie salen de la portada de Herramientas (los mantiene scripts/build-site-shell.py).
Precios y límites comprobados el 01/01/2027; al revisarlos, cambiar REVISADO.

    python scripts/build-piktochart.py [--check]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / 'herramientas' / 'piktochart' / 'index.html'
URL = 'https://davidportodiaz.com/herramientas/piktochart/'
TITULO = 'Piktochart en español: qué es, cómo usarlo, precios y ejemplos'
DESCRIPCION = ('Guía de Piktochart en español: qué es, qué da gratis, precios, inteligencia artificial y cómo hacer paso a paso '
               'carteles, infografías y portadas de libro.')
PUBLICADO, REVISADO, REVISADO_TEXTO = '2027-01-01', '2027-01-01', '1 de enero de 2027'


# Cada botón lleva a la página en español de lo que promete (las demás, a la portada).
DESTINOS = {'cartel': 'formatos/carteles/', 'infografia': 'formatos/infografias/', 'precios': 'precios/'}


def enlace(sitio: str) -> str:
    """Enlace de afiliado (Awin, programa 36542). clickref dice en el panel desde qué botón se pulsó."""
    destino = quote('https://piktochart.com/es/' + DESTINOS.get(sitio, ''), safe='')
    return ('https://www.awin1.com/cread.php?awinmid=36542&awinaffid=3201722'
            f'&clickref={sitio}&ued={destino}')


def boton(sitio: str, texto: str = 'Probar Piktochart gratis') -> str:
    return (f'<a class="solapa-boton" href="{escape(enlace(sitio))}" target="_blank" rel="sponsored nofollow noopener noreferrer" '
            f'data-gc="piktochart-{sitio}">{texto}<span class="sr-only"> (se abre en otra pestaña)</span></a>')


def captura(nombre: str, ancho: int, alto: int, alt: str, pie: str, clase: str = '') -> str:
    return (f'<figure class="pk-captura{clase}"><img src="/assets/piktochart/{nombre}.webp" width="{ancho}" height="{alto}" '
            f'loading="lazy" decoding="async" alt="{escape(alt)}"><figcaption>{pie}</figcaption></figure>')


def tabla(cabeceras: list[str], filas: list[list[str]]) -> str:
    cabeza = ''.join(f'<th scope="col">{c}</th>' for c in cabeceras)
    cuerpo = ''.join('<tr><th scope="row">' + f[0] + '</th>' + ''.join(f'<td>{c}</td>' for c in f[1:]) + '</tr>' for f in filas)
    return f'<div class="pk-tabla" tabindex="0"><table><thead><tr>{cabeza}</tr></thead><tbody>{cuerpo}</tbody></table></div>'


def bloque(ancla: str, titulo: str, cuerpo: str) -> str:
    return f'<section class="solapa-bloque" id="{ancla}"><header><h2>{titulo}</h2></header>{cuerpo}</section>'


VIDEOS = [
    ('gI1weu1Mbws', 'Cómo diseñar el cartel de un evento', '6 min'),
    ('D4SC9NlWr08', 'Cómo diseñar la portada de un libro', '6 min'),
    ('uwV-NxriCGw', 'Cómo hacer un folleto que se lea', '8 min'),
    ('i0aYV9lTas4', 'De un documento a una infografía', '9 min'),
    ('y9jwFZ5heok', 'Primeros pasos con Piktochart', '3 min'),
]

PREGUNTAS = [
    ('¿Qué es Piktochart y para qué sirve?',
     'Es un editor de diseño en el navegador para hacer infografías, carteles, folletos, presentaciones, informes y portadas a '
     'partir de plantillas, sin saber diseñar.'),
    ('¿Piktochart está en español?',
     'A medias. La web comercial tiene versión en español, pero el editor está solo en inglés. Puedes escribir tus textos en '
     'español, con tildes y eñes, usar el traductor del navegador para los menús y pedirle a la inteligencia artificial que '
     'genere el diseño en español.'),
    ('¿Piktochart es gratis?',
     'Tiene un plan gratuito sin caducidad, con 2 descargas en PNG en total (no se renuevan), 100 MB, 1 carpeta, parte de las '
     'plantillas y 10 generaciones con inteligencia artificial al mes. Para descargar sin límite hace falta pagar.'),
    ('¿Hay que instalar algo?',
     'No. Funciona en el navegador del ordenador con una cuenta gratuita. No tiene aplicación para el móvil.'),
    ('¿Piktochart tiene inteligencia artificial?',
     'Sí: genera un diseño a partir de una frase o de un documento, crea imágenes, quita fondos y mejora la resolución. El '
     'plan gratuito incluye 10 generaciones al mes, el Pro 100 y el Business 300.'),
    ('¿Hay descuento para profesores y estudiantes?',
     'Sí, con un correo educativo: 39,99 $ al año. Las entidades sin ánimo de lucro tienen una tarifa de 60 $ al año.'),
    ('¿La descarga gratuita lleva marca de agua?',
     'En nuestra prueba, no: el PNG salió sin logotipo ni marca de agua, a 800 × 1131 píxeles en calidad normal.'),
    ('¿Puedo vender o publicar lo que diseñe?',
     'Según su ayuda, los derechos de los diseños son de quien los crea y se pueden difundir en cualquier medio; revender el '
     'diseño como producto o servicio está reservado a las cuentas de pago.'),
    ('¿Sirve para hacer la portada de un libro en Amazon KDP?',
     'Para la portada de un libro electrónico sí: KDP recomienda una imagen de 1600 × 2560 píxeles, que puedes fijar con un '
     'tamaño de página propio. Para tapa blanda KDP pide un PDF con lomo y contraportada, y en Piktochart el PDF solo está en '
     'el plan Business.'),
    ('¿Puedo cancelar cuando quiera?',
     'Sí, desde los ajustes de la cuenta, y sigues con las funciones de pago hasta que acabe el periodo. Las suscripciones no se '
     'reembolsan y, al volver al plan gratuito, pierdes el acceso a los diseños guardados: descárgalos antes.'),
]


def principal() -> str:
    videos = ''.join(
        f'<details class="solapa-fondo"><summary>{escape(t)} ({d}, en inglés)</summary><div><iframe src="https://www.youtube-nocookie.com/embed/{i}" '
        f'title="{escape(t)}" loading="lazy" allow="encrypted-media; picture-in-picture; fullscreen" '
        'referrerpolicy="strict-origin-when-cross-origin"></iframe></div></details>' for i, t, d in VIDEOS)
    preguntas = ''.join(f'<details class="solapa-fondo"><summary>{escape(p)}</summary><div><p>{escape(r)}</p></div></details>' for p, r in PREGUNTAS)
    indice = ''.join(f'<li><a href="#{a}">{t}</a></li>' for a, t in (
        ('que-es', 'Qué es'), ('antes', 'Antes de empezar'), ('ventajas', 'Ventajas y desventajas'), ('para-que', 'Para qué le sirve a un autor'),
        ('cartel', 'Cartel de presentación'), ('infografia', 'Infografía del libro'), ('portada', 'Portada'),
        ('ia', 'Inteligencia artificial'), ('prensa', 'Hoja de prensa'), ('precios', 'Precios'), ('comparativa', 'Piktochart o Canva'),
        ('opiniones', 'Opiniones'), ('videos', 'Vídeos'), ('preguntas', 'Preguntas')))

    secciones = [
        bloque('que-es', 'Qué es Piktochart', '''
<p>Piktochart es un editor de diseño que funciona en el navegador, sin instalar nada. Eliges una plantilla, cambias los textos y las imágenes y descargas el resultado. Nació en Malasia en 2012 y empezó con las infografías, que siguen siendo su punto fuerte; hoy tiene también carteles, folletos, presentaciones, informes, portadas de libro, entradas, calendarios, trípticos y piezas para redes. La empresa dice que lo usan más de 39 millones de personas.</p>
<p>Además del editor trae herramientas de inteligencia artificial: genera un diseño a partir de una frase o de un documento, crea imágenes, quita fondos y mejora la resolución de una foto.</p>'''),
        bloque('antes', 'Cinco cosas que conviene saber antes', '''
<ul>
<li><strong>El editor está en inglés.</strong> Lo que escribes puede estar en español; los menús, no.</li>
<li><strong>Gratis son 2 descargas en total</strong>, en PNG. Ensaya todo lo que quieras y descarga solo la versión final.</li>
<li><strong>El PDF y el PowerPoint solo salen en el plan Business.</strong> Con el plan gratuito y el Pro descargas PNG.</li>
<li><strong>No hay reembolsos</strong> de las suscripciones.</li>
<li><strong>Al cancelar se pierde el acceso a los diseños guardados.</strong> Descárgalos antes de darte de baja.</li>
</ul>'''),
        bloque('ventajas', 'Ventajas y desventajas de Piktochart', tabla(
            ['A favor', 'En contra'], [
                ['Se aprende en una tarde', 'El editor está en inglés'],
                ['Muy buenas plantillas de infografías', 'Gratis solo deja 2 descargas'],
                ['Gráficos a partir de tus datos', 'El PDF solo está en el plan más caro'],
                ['La prueba gratuita no pide tarjeta', 'No hay aplicación para el móvil'],
            ])),
        bloque('para-que', 'Para qué le sirve a quien escribe', tabla(
            ['Necesitas', 'Qué plantilla usar', 'Para dónde'], [
                ['Anunciar una presentación', 'Carteles de evento o folletos', 'Librería, biblioteca y redes'],
                ['Contar de qué va tu libro de un vistazo', 'Infografías', 'Web, redes y prensa'],
                ['Portada de un libro electrónico o de una guía', 'Portadas de libro', 'KDP, descarga gratuita para lectores'],
                ['Enviar tu libro a medios y librerías', 'Informes o folletos de una hoja', 'Correo y kit de prensa'],
                ['Explicar el orden de una saga o su cronología', 'Infografías de línea de tiempo', 'Web y club de lectura'],
                ['Ir a un colegio o a un club de lectura', 'Presentaciones', 'Proyector'],
                ['Reconocer a quien participa', 'Certificados', 'Concursos y talleres'],
            ])),
        bloque('cartel', 'Cómo hacer el cartel de la presentación de tu libro', '''
<ol>
<li>Crea la cuenta gratuita con tu correo o con Google. No pide tarjeta.</li>
<li>En <em>All Templates</em>, entra en <em>Posters</em> y después en <em>Event</em>. Las que llevan la etiqueta <em>Premium</em> son de pago.</li></ol>'''
            + captura('plantillas-carteles-evento', 1440, 900, 'Galería de plantillas de carteles de evento en Piktochart',
                      'Carteles de evento. La segunda plantilla, de lectura, es gratuita y es la que usamos en el ejemplo.')
            + '''<ol start="3"><li>Pulsa la plantilla y después <em>Edit Template</em>.</li>
<li>Haz doble clic sobre cada texto y escribe el tuyo: título, una frase sobre el acto, lugar, día y hora.</li>
<li>Cambia la foto por la portada de tu libro o una foto tuya desde <em>My Uploads</em>. Usa solo imágenes que tengas derecho a publicar.</li></ol>'''
            + captura('editor-cartel', 1440, 900, 'Editor de Piktochart con un cartel de presentación de libro en español',
                      'El editor: herramientas a la izquierda, el cartel en el centro y el botón de descarga arriba.')
            + '''<ol start="6"><li>Pulsa <em>Download</em>, deja PNG y elige la calidad. Para imprimir, <em>High Quality</em>.</li></ol>'''
            + captura('descargar-png-gratis', 1440, 900, 'Panel de descarga de Piktochart con dos descargas gratuitas disponibles',
                      'Antes de descargar, el panel dice cuántas descargas gratuitas te quedan.')
            + captura('cartel-presentacion-libro', 800, 1131, 'Cartel de presentación de un libro hecho con la versión gratuita de Piktochart',
                      'El resultado, descargado con el plan gratuito: sin marca de agua.', ' pk-captura--estrecha')
            + '''<div class="pk-destacado"><p><strong>Lo que no puede faltar en el cartel:</strong> título del libro, tu nombre, lugar con dirección, día y hora, si la entrada es libre y quién te acompaña.</p>'''
            + f'<p>{boton("cartel", "Hacer mi cartel en Piktochart")}</p></div>'),
        bloque('infografia', 'Una infografía sobre tu libro', '''
<p>Una infografía cuenta en una imagen lo que en redes costaría cinco párrafos. Funcionan bien:</p>
<ul>
<li><strong>El mapa de personajes:</strong> quién es quién y qué los une, sin destripar el final.</li>
<li><strong>La línea de tiempo</strong> de la historia o de la saga, con el orden de lectura.</li>
<li><strong>El libro en cifras:</strong> páginas, años de escritura, escenarios, capítulos.</li>
<li><strong>«Te gustará si te gustó…»</strong>, con tres lecturas parecidas.</li>
<li><strong>El contexto real</strong> de una novela histórica o de un ensayo.</li>
</ul>
<p>Para hacerla: elige en <em>Infographics</em> una plantilla de línea de tiempo, comparación o lista; quédate con una sola idea; escribe frases cortas; usa dos colores de tu portada y termina con el título y dónde conseguir el libro. Si tienes los datos en una hoja de cálculo, los gráficos los dibuja él a partir de un CSV.</p>'''
            + f'<p>{boton("infografia", "Crear mi infografía")}</p>'),
        bloque('portada', 'Portadas de libro', '''
<p>Tiene una categoría de portadas dividida en empresa, relato, revista, educación y diario. Muchas de las primeras que aparecen son de pago, así que filtra antes de encariñarte.</p>'''
            + captura('plantillas-portadas-libro', 1440, 900, 'Plantillas de portadas de libro en Piktochart',
                      'Portadas de libro. La corona y la etiqueta «Premium» marcan las de pago.')
            + '''<p>Le va bien a una guía, un cuaderno, un regalo para suscriptores o un libro electrónico sencillo. Para una novela que quieras vender, un diseñador de portadas sigue notándose. Y para tapa blanda necesitas PDF con lomo: eso es el plan Business.</p>'''),
        bloque('ia', 'La inteligencia artificial de Piktochart', '''
<p>Además del editor, Piktochart puede crear un primer borrador a partir de lo que le pidas. A quien escribe le sirve para salir del folio en blanco:</p>
<ul>
<li><strong>Diseño desde una frase:</strong> «cartel para la presentación de una novela de fantasía el sábado a las siete».</li>
<li><strong>Infografía desde un documento:</strong> subes la sinopsis o un dosier y propone la estructura.</li>
<li><strong>Imágenes:</strong> genera ilustraciones, quita el fondo de tu foto de autor o amplía una imagen pequeña.</li>
</ul>
<p>El plan gratuito da 10 generaciones al mes; el Pro, 100, y el Business, 300. Revisa siempre el texto que proponga: fechas, nombres y tildes.</p>'''
            + f'<p>{boton("ia", "Probar la inteligencia artificial")}</p>'),
        bloque('prensa', 'La hoja de prensa', '''
<p>Periodistas, libreros y bibliotecas agradecen una sola página con todo. Incluye portada, título, autor, editorial, ISBN, fecha de publicación, precio, sinopsis de cinco líneas, biografía de tres, una cita y tu contacto.</p>
<p>Puedes reunir los textos con nuestro <a href="/herramientas/kit-prensa-escritores/">generador de kit de prensa</a>, que es gratuito y no sube tus archivos, y maquetar después la hoja en Piktochart.</p>'''),
        bloque('precios', 'Piktochart: precios y planes', tabla(
            ['', 'Free', 'Pro', 'Business'], [
                ['Al mes', '0 $', '15 $', '20 $'],
                ['Al mes pagando el año', '0 $', '10 $', '17 $'],
                ['Descargas', '2 en total', 'Sin límite', 'Sin límite'],
                ['Formatos', 'PNG', 'PNG', 'PNG, PDF y PowerPoint'],
                ['Espacio', '100 MB', '100 GB', '250 GB'],
                ['Carpetas', '1', 'Sin límite', 'Sin límite'],
                ['Fondo transparente', 'No', 'Sí', 'Sí'],
                ['Tus colores, fuentes y logotipo', 'No', 'No', 'Sí'],
                ['Generaciones con IA al mes', '10', '100', '300'],
            ]) + f'''<p>Precios por persona, revisados el {REVISADO_TEXTO}; pueden cambiar y sumar impuestos al pagar. Tiene tarifas aparte para estudiantes y docentes con correo educativo (39,99 $ al año) y para entidades sin ánimo de lucro (60 $ al año). Se paga con tarjeta, PayPal o transferencia, y admite euros.</p>
<div class="pk-destacado"><p><strong>Cuál elegir:</strong> si presentas un libro al año, el gratuito puede bastarte. Si publicas en redes cada semana, el Pro pagado por meses permite concentrar el trabajo y darte de baja después, descargando antes todo. El Business solo compensa si necesitas PDF.</p><p>{boton("precios", "Ver planes en Piktochart")}</p></div>'''),
        bloque('comparativa', 'Piktochart o Canva', tabla(
            ['Si lo que quieres es…', 'Mejor'], [
                ['Infografías con datos, gráficos o líneas de tiempo', 'Piktochart'],
                ['Menús en español', 'Canva'],
                ['Descargar muchas veces sin pagar', 'Canva'],
                ['Pocas plantillas, ordenadas, y un editor sin ruido', 'Piktochart'],
                ['Piezas para redes a diario', 'Canva'],
            ]) + '''<p>No hay que casarse con ninguna: las dos tienen plan gratuito. Otras opciones parecidas son Visme, Genially (para contenidos interactivos) y Adobe Express.</p>'''),
        bloque('opiniones', 'Qué dicen quienes lo usan', f'''
<p>A {REVISADO_TEXTO}, en <a href="https://www.capterra.es/software/174022/piktochart" rel="nofollow noopener noreferrer" target="_blank">Capterra</a> tenía 4,7 sobre 5 con 198 opiniones y en <a href="https://www.trustpilot.com/review/piktochart.com" rel="nofollow noopener noreferrer" target="_blank">Trustpilot</a> 4,4 con 230.</p>
<ul>
<li><strong>Lo que más se elogia:</strong> es fácil, las plantillas están cuidadas y el soporte responde.</li>
<li><strong>Lo que más se critica:</strong> los límites del plan gratuito, que faltan opciones de tipografía y que no hay aplicación para el móvil.</li>
</ul>'''),
        bloque('videos', 'Vídeos para aprender', f'''<p>Son del canal oficial de Piktochart. El vídeo se carga desde YouTube solo si lo abres.</p><div class="pk-videos">{videos}</div>
<div class="pk-destacado"><p><strong>¿Tienes dudas o necesitas ayuda?</strong> Si te atascas haciendo tu cartel o tu infografía, escríbeme y te echo una mano.</p>
<p><a class="solapa-boton" href="/prensa#contacto" data-email-reveal data-email-label-after="Escríbeme" data-email-subject="Dudas sobre Piktochart">Escríbeme</a></p></div>'''),
        bloque('preguntas', 'Preguntas frecuentes', f'<div class="pk-faq">{preguntas}</div><p class="pk-final">{boton("final")}</p>'),
        bloque('sigue', 'Sigue preparando tu lanzamiento', '''
<ul>
<li><a href="/herramientas/kit-prensa-escritores/">Generador de kit de prensa</a>: biografía, sinopsis y ficha para medios.</li>
<li><a href="/herramientas/eventos-ics/">Evento y calendario</a>: la presentación de tu libro, lista para compartir.</li>
<li><a href="/herramientas/metadatos-libro/">Ficha del libro</a>: cómo se verá en buscadores y redes.</li>
<li><a href="/convocatorias-escritores/">Concursos y convocatorias</a> con el plazo abierto.</li>
</ul>'''),
    ]

    return f'''<main id="contenido" tabindex="-1" class="v1-main solapa">
<nav class="breadcrumb" aria-label="Ruta"><a href="/">Inicio</a> / <a href="/herramientas/">Herramientas</a> / <span aria-current="page">Piktochart</span></nav>
<div class="solapa-cabecera">
<div>
<p class="solapa-etiqueta">Herramientas para escritores</p>
<h1><span class="solapa-nombre">Piktochart en español para escritores</span></h1>
<p class="solapa-frase">El cartel, la infografía y la hoja de prensa de tu libro, sin saber diseñar.</p>
<p class="pk-acciones">{boton("cabecera")}<a class="solapa-boton pk-boton2" href="#precios">Ver precios</a></p>
<p class="solapa-nota">Guía con capturas y una prueba propia de la versión gratuita.</p>
</div>
<figure class="solapa-retrato"><img src="/assets/piktochart/cartel-presentacion-libro.webp" width="800" height="1131" fetchpriority="high" alt="Ejemplo de cartel de presentación de un libro hecho con Piktochart"></figure>
</div>
<div class="solapa-columnas">
<article>
<p class="solapa-entradilla">Terminado el libro, toca anunciarlo: un cartel para la librería, una imagen que cuente de qué va, una hoja para la prensa. Aquí tienes cómo hacerlo con Piktochart, qué te da sin pagar y dónde se queda corto.</p>
{''.join(secciones)}
</article>
<aside class="solapa-lado pk-indice">
<nav class="solapa-lado__sigue" aria-label="En esta guía"><p class="solapa-etiqueta">En esta guía</p><ul>{indice}</ul></nav>
<div class="solapa-lado__participa"><p class="solapa-etiqueta">Pruébalo</p><h2>Empieza gratis</h2><p>Sin tarjeta. Dos descargas para tu primer cartel.</p>{boton("lateral", "Abrir Piktochart")}</div>
</aside>
</div>
</main>'''


def cabeza() -> str:
    datos = [
        {'@context': 'https://schema.org', '@type': 'Article', 'headline': TITULO, 'description': DESCRIPCION, 'url': URL,
         'inLanguage': 'es', 'datePublished': PUBLICADO, 'dateModified': REVISADO,
         'image': 'https://davidportodiaz.com/assets/piktochart/cartel-presentacion-libro.webp',
         'author': {'@type': 'Person', 'name': 'David Porto Díaz', 'url': 'https://davidportodiaz.com/autor'},
         'about': {'@type': 'SoftwareApplication', 'name': 'Piktochart', 'applicationCategory': 'DesignApplication',
                   'operatingSystem': 'Web', 'url': 'https://piktochart.com/'}},
        {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': n, 'name': nombre, 'item': u} for n, (nombre, u) in enumerate((
                ('Inicio', 'https://davidportodiaz.com/'), ('Herramientas', 'https://davidportodiaz.com/herramientas/'),
                ('Piktochart', URL)), 1)]},
        {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': p, 'acceptedAnswer': {'@type': 'Answer', 'text': r}} for p, r in PREGUNTAS]},
    ]
    return ''.join(f'<script type="application/ld+json">{json.dumps(d, ensure_ascii=False)}</script>\n' for d in datos)


def pagina() -> str:
    base = (RAIZ / 'herramientas' / 'index.html').read_text(encoding='utf-8')
    texto = base.replace(' data-herramientas-page', '')
    texto = texto.replace('https://davidportodiaz.com/herramientas/" />', f'{URL}" />')
    texto = re.sub(r'<title>.*?</title>', f'<title>{TITULO}</title>', texto, count=1)
    for clave, valor in (('name="description"', DESCRIPCION), ('property="og:title"', TITULO),
                         ('property="og:description"', DESCRIPCION), ('name="twitter:title"', TITULO),
                         ('name="twitter:description"', DESCRIPCION)):
        texto = re.sub(rf'(<meta {clave} content=")[^"]*(")', lambda m, v=valor: m[1] + escape(v) + m[2], texto, count=1)
    # Los vídeos salen de youtube-nocookie: la página lleva su propia política, que el generador del armazón respeta.
    politica = re.search(r'<!-- site-shell:csp:start[^\n]*\n(<meta[^\n]*)\n<!-- site-shell:csp:end -->', texto)
    texto = texto.replace(politica[0], politica[1].replace("frame-src 'self'", "frame-src 'self' https://www.youtube-nocookie.com"))
    texto = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', '', texto, flags=re.S)
    estilos = ('<link rel="stylesheet" href="/assets/entrevista.css?v=3" />\n'
               '<link rel="stylesheet" href="/assets/piktochart.css?v=3" />\n')
    texto = texto.replace('</head>', estilos + cabeza() + '</head>', 1)
    texto = re.sub(r'<main\b.*?</main>', lambda _: principal(), texto, count=1, flags=re.S)
    return re.sub(r'\s*<script src="/assets/herramientas-hub\.js[^>]*></script>', '', texto)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='falla si la página no está al día')
    args = parser.parse_args()
    nueva = pagina()
    if args.check:
        # El armazón (cabecera y pie) lo vigila build-site-shell.py: aquí solo el contenido propio.
        actual = SALIDA.read_text(encoding='utf-8') if SALIDA.exists() else ''
        if principal() not in actual:
            print('herramientas/piktochart/index.html desactualizada: python scripts/build-piktochart.py', file=sys.stderr)
            return 1
        return 0
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(nueva, encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
