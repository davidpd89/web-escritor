"""Internet en el móvil fuera de la UE para viajes literarios: Saily (Awin 128615). Precios vistos el 01/01/2027."""

SAILY = 'https://saily.com/es/'


def guia(b) -> dict:
    def ir(evento, texto, ruta=''):
        return b.boton(b.awin(128615, evento, SAILY + ruta), texto, evento)

    return {
        'slug': 'internet-movil-en-el-extranjero-esim',
        'miga': 'Internet en tus viajes (eSIM)',
        'etiqueta': 'Guía para lectores viajeros',
        'titulo': 'eSIM para viajar: qué es y cómo tener internet fuera de la UE',
        'h1': 'Internet en el móvil en tu viaje literario',
        'descripcion': ('Qué es una eSIM, cuándo te hace falta fuera de la Unión Europea, cómo se activa y cuánto cuesta, para '
                        'seguir una ruta literaria sin sustos en la factura.'),
        'frase': 'Buenos Aires, Tokio o Edimburgo con mapa en el móvil y sin sorpresas al volver.',
        'retrato': None,
        'acciones': ir('viajes-cabecera', 'Ver planes de Saily') + '<a class="solapa-boton pk-boton2" href="#cuando">¿La necesito?</a>',
        'entradilla': ('Seguir los pasos de un libro por su ciudad necesita mapas, entradas y traductor. Fuera de la Unión Europea, '
                       'la tarifa de casa puede salir cara. Una eSIM de viaje lo resuelve antes de subir al avión.'),
        'secciones': [
            ('que-es', 'Qué es', 'Qué es una eSIM', '''
<p>Es una tarjeta SIM digital que ya va dentro del teléfono. Compras un plan de datos, lo instalas escaneando o desde la aplicación y tienes internet en el país de destino sin cambiar de tarjeta ni perder tu número.</p>'''),
            ('cuando', 'Cuándo hace falta', 'Cuándo te hace falta', '''
<ul>
<li><strong>Dentro de la Unión Europea</strong> puedes usar tu tarifa como en casa, con los límites de tu operador: normalmente no la necesitas.</li>
<li><strong>Fuera de la UE</strong> (Reino Unido, Estados Unidos, Argentina, Japón, Marruecos…) mira lo que cobra tu operador por datos antes de salir.</li>
<li><strong>Tu móvil</strong> tiene que ser compatible con eSIM y estar libre de operador.</li>
</ul>'''),
            ('precios', 'Precios', 'Cuánto cuesta',
             '<p>Saily, de los creadores de NordVPN, vende planes por país, por región y globales en más de 200 destinos. Precios de '
             'partida vistos el 1 de enero de 2027: Japón y Estados Unidos desde 3,10 €, Inglaterra, Marruecos y Perú desde '
             '3,49 €, Argentina desde 4,49 € y Tailandia desde 2,20 €. Son los planes más pequeños y pueden cambiar.</p>'
             f'<p>{ir("viajes-precios", "Buscar mi destino en Saily")}</p>'),
            ('activar', 'Cómo activarla', 'Cómo se activa, paso a paso', '''
<ol>
<li>Comprueba que tu teléfono admite eSIM.</li>
<li>Elige destino, gigas y días.</li>
<li>Instálala con wifi antes de salir de casa.</li>
<li>Al llegar, actívala como línea de datos y deja tu SIM para llamadas si quieres, con la itinerancia de datos desactivada.</li>
</ol>'''
             + f'<p>{ir("viajes-compatibles", "Ver teléfonos compatibles", "esim-supported-devices/")}</p>'),
            ('rutas', 'Ideas de viaje', 'Adónde ir con un libro en la mochila',
             '<p>En el <a href="/atlas-literario/">Atlas literario</a> tienes ciudades, librerías y bibliotecas ligadas a autores y '
             'libros: <a href="/atlas-literario/buenos-aires/">Buenos Aires</a>, <a href="/atlas-literario/kioto/">Kioto</a>, '
             '<a href="/atlas-literario/edimburgo/">Edimburgo</a> o <a href="/atlas-literario/londres/">Londres</a>.</p>'),
        ],
        'preguntas': [
            ('¿Pierdo mi número de WhatsApp con una eSIM de viaje?',
             'No. La eSIM de datos se suma a tu línea: WhatsApp sigue con tu número.'),
            ('¿Necesito eSIM para viajar por Europa?',
             'Dentro de la Unión Europea normalmente no, porque tu tarifa funciona como en casa. Reino Unido y Suiza no son de la UE: pregunta a tu operador.'),
            ('¿Se puede llamar con una eSIM de datos?',
             'Los planes de viaje suelen ser solo de datos; las llamadas por aplicaciones como WhatsApp funcionan con ellos.'),
        ],
        'relacionados': [
            ('/atlas-literario/', 'Atlas literario'),
            ('/recursos/mudanza-erasmus-con-libros/', 'Enviar maletas y cajas de libros'),
            ('/recursos/regalos-para-lectores/', 'Regalos para lectores viajeros'),
        ],
    }
