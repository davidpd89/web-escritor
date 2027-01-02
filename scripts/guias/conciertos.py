"""Conciertos de música de cine y clásica en Madrid: Fundación Excelentia (Awin 105281). Web vista el 02/01/2027."""

TAQUILLA = 'https://fundacionexcelentia.koobin.com/'


def guia(b) -> dict:
    def ir(evento, texto):
        return b.boton(b.awin(105281, evento, TAQUILLA), texto, evento)

    return {
        'slug': 'conciertos-musica-de-cine-madrid',
        'miga': 'Conciertos en Madrid',
        'etiqueta': 'Guía para lectores y cinéfilos',
        'titulo': 'Conciertos de música de cine en Madrid (Auditorio Nacional)',
        'h1': 'Escuchar en directo la música de las historias',
        'descripcion': ('Conciertos de música de cine y clásica en el Auditorio Nacional de Madrid: Morricone, Zimmer, '
                        'Williams o Beethoven, qué sala elegir y cómo sacar las entradas.'),
        'frase': 'Morricone, Zimmer o Williams con orquesta, y los clásicos que suenan en tantas novelas.',
        'retrato': ('conciertos/auditorio', 'Solista y orquesta de Excelentia saludando en el Auditorio Nacional'),
        'acciones': ir('conciertos-cabecera', 'Ver programa y entradas'),
        'entradilla': ('Hay bandas sonoras que se recuerdan tanto como el libro del que salió la película. La Fundación '
                       'Excelentia, sin ánimo de lucro, programa conciertos así en el Auditorio Nacional de Madrid.'),
        'secciones': [
            ('programa', 'Qué programa', 'Qué se puede escuchar', '''
<ul>
<li><strong>Música de cine:</strong> programas dedicados a Ennio Morricone, Hans Zimmer y John Williams.</li>
<li><strong>Grandes clásicos:</strong> Beethoven, Vivaldi, Brahms, Dvorák o <em>Carmina Burana</em>.</li>
<li><strong>Fechas señaladas:</strong> galas de Año Nuevo y de Reyes.</li>
</ul>
<p>El programa cambia cada temporada: las fechas, precios y entradas libres están siempre en su taquilla.</p>'''
             + f'<p>{ir("conciertos-programa", "Consultar la programación")}</p>'),
            ('salas', 'Qué sala', 'Sala Sinfónica o Sala de Cámara', '''
<p>El Auditorio Nacional tiene una <strong>Sala Sinfónica</strong>, grande, para orquesta completa y coro, y una <strong>Sala de Cámara</strong>, más pequeña y cercana. Para bandas sonoras épicas, la primera; para un programa íntimo, la segunda. El Auditorio está en la calle Príncipe de Vergara, 146, junto al metro Cruz del Rayo.</p>'''),
            ('consejos', 'Antes de ir', 'Antes de ir', '''
<ul>
<li>Llega con margen: empezada la obra, no dejan pasar hasta una pausa.</li>
<li>Mira el mapa de la sala al comprar: la vista cambia mucho según la zona.</li>
<li>Si vas con niños, comprueba la edad mínima del concierto.</li>
</ul>'''),
            ('leer', 'Para leer', 'Del concierto al libro',
             '<p>Si la música te lleva a la historia, mira <a href="/recomendaciones/musica/">libros para leer con banda sonora</a> '
             'y <a href="/recomendaciones/en-pantalla/">qué cambia del libro a la pantalla</a>. En el Atlas tienes además el '
             '<a href="/atlas-literario/madrid/">Madrid de los libros</a> para completar el viaje.</p>'),
        ],
        'preguntas': [
            ('¿Dónde son los conciertos?', 'Los que se enlazan aquí, en el Auditorio Nacional de Música de Madrid.'),
            ('¿Dónde se compran las entradas?', 'En la taquilla en línea de la Fundación Excelentia, que es a donde llevan los botones.'),
        ],
        'relacionados': [
            ('/recomendaciones/musica/', 'Leer con banda sonora'),
            ('/atlas-literario/madrid/', 'Madrid literario'),
            ('/recursos/regalos-para-lectores/', 'Regalos para lectores'),
        ],
    }
